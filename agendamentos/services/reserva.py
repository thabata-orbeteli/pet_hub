"""criar_reserva — §3.5.6, §3.6.2, §10.2, §10.5–10.9 (E2.4) · §3.4.9, §10.9-C
substituída (E3.2a) · snapshot e itens (E3.2b) · endereço do móvel (E3.5) ·
taxi dog (T-011).

Uma transação, tudo ou nada (§10.5): `Reserva` + um `Agendamento` por pet, já
em AGUARDANDO_PAGAMENTO e com o recurso atribuído (D1) — no fixo, o
profissional do plano que a grade ofereceu, conferido exato (G66, T-060); no
móvel, a primeira van livre —, o snapshot do atendimento e as linhas do carrinho
congelados (§3.6.2, §3.6.3), e um evento `CRIADO` por agendamento (§3.7.5,
E2.5). Sem HTTP (§4.1); COMPÕE a duração e o preço de cada pet internamente
(`catalogo.services.compor_atendimento`, §3.4.3) — nenhum parâmetro de
duração ou preço vem de quem chama. A composição roda inteira ANTES do
primeiro `SELECT … FOR UPDATE` (§10.7): leitura de catálogo não entra na
janela do lock.

⚠️ **O congelamento sai da `Composicao`, nunca de uma releitura do `Pet`**
(§3.6.1, §4.7): entre compor e gravar o tutor pode editar o peso, e o que vale
é o que decidiu o preço. É por isso que `_congelar` só recebe a composição.

O endereço segue a mesma regra (§3.6.10, §4.7 — E3.5): no MÓVEL ele é
obrigatório, do tutor e dentro da região de cada parada; é conferido antes de
qualquer lock e copiado para a `Reserva` da MESMA instância que foi conferida,
nunca relido. Cópia, e não FK para o `Endereco`: é dado pessoal, e a E7
anonimiza (§16.4). No PET SHOP com taxi dog (T-011) vale o mesmo, contra a área do
taxi dog; o valor do taxi dog é congelado na `Reserva`, uma vez por reserva, e a
antecedência mínima soma o deslocamento médio (§3.5.7) — a mesma conta da grade.

A observação do atendimento (E3.x4, `catalogo-servicos.md` §6.2) entra no
`ItemFixo`/`ItemMovel`, é conferida contra `OBSERVACAO_MAX_CARACTERES` antes de
qualquer lock (regra de entrada, §4.19 — sem CHECK) e gravada sem as bordas.

Ordem de lock (§10.9): Pet → Fornecedor → ParadaMovel → Van/Profissional →
Agendamento; recursos em (inicio, id). Os `Pet` da reserva vêm primeiro, em
ordem de id (T-013, Dúvida 1): duas reservas do MESMO pet — dois toques em
"Confirmar" — se serializam ali, e a segunda acorda vendo o agendamento da
primeira (`_conferir_pet_livre`). Sem isso, numa parada de 2 vagas com 2 vans,
o Thor entrava na van 1 e de novo na van 2: recursos diferentes, nenhuma
exclusion constraint pega. A reserva não pede FOR UPDATE no
Fornecedor — não mexe no teto —, mas a FK da Reserva o segura em KEY SHARE
desde o primeiro INSERT, e é isso que a mantém na ordem da cadeia (ver
`constraints_imediatas`). O mesmo INSERT segura em KEY SHARE a `Regiao` do
endereço — fora da cadeia, e sem risco: ninguém trava `Regiao` com FOR
UPDATE. A exclusion constraint roda IMMEDIATE (D1) para a
colisão aparecer no INSERT. No MÓVEL ela aparece dentro de um savepoint por
van: as candidatas de cada pet são travadas juntas, em ordem de id (T-028), e
a próxima é tentada. No FIXO não há candidato (T-060): o profissional é o do plano, e a
colisão derruba a reserva inteira — `traduzindo_concorrencia` dá a mensagem.

Tudo que sai daqui para a tela é `ErroDeReserva`, com mensagem pronta (§10.6:
nunca "erro interno"). Erro de quem chama — duração fora da grade, móvel sem
duração da vaga, parâmetro desconhecido — estoura como está.
"""

import contextlib
import dataclasses
import datetime
from collections import defaultdict

from django.contrib.auth import get_user_model
from django.db import IntegrityError, OperationalError, connection, transaction
from psycopg.errors import DeadlockDetected, ExclusionViolation

from agendamentos.models import STATUS_ATIVOS, Agendamento, ItemAgendamento, ParadaMovel, Reserva, VoltaDosPets
from agendamentos.services.disponibilidade import horarios_livres_fixo
from agendamentos.services.eventos import registrar_criacao
from agendamentos.services.parada_movel import DuracaoDaVagaAusente, vagas_livres_movel
from catalogo.services import compor_atendimento
from fornecedores.models import Fornecedor, Profissional, Van
from fornecedores.services import (
    area_de_taxi_dog,
    area_do_movel,
    declara_taxi_dog,
    movel_cobre,
    taxi_dog_cobre,
    valor_do_taxi_dog,
)
from nucleo.parametros import parametro
from nucleo.services import ErroDeReserva, ReservaInvalida
from nucleo.tempo import agora, fuso_parede, hora_parede
from pets.models import Pet
from regioes.services import regiao_esta_em

MENSAGEM_HORARIO_OCUPADO = "Esse horário acabou de ser ocupado."
# T-042 — a conta foi excluída enquanto a reserva esperava os pets.
MENSAGEM_CONTA_EXCLUIDA = "Esta conta foi excluída."

__all__ = [
    "ErroDeReserva",
    "ReservaInvalida",
    "HorarioIndisponivel",
    "HorarioOcupado",
    "PetJaAgendado",
    "ItemFixo",
    "ItemMovel",
    "criar_reserva",
    "ultima_observacao",
]


class HorarioIndisponivel(ErroDeReserva):
    """MÓVEL: sem vaga ou van livre para um dos pets — a reserva inteira foi
    desfeita (§10.5). `pet` é quem ficou sem horário. No fixo o plano é
    conferido exato, e o que não vale mais é `HorarioOcupado` (T-060)."""

    def __init__(self, mensagem, pet):
        super().__init__(mensagem)
        self.pet = pet


class HorarioOcupado(ErroDeReserva):
    """§10.6 — `ExclusionViolation` ou `DeadlockDetected` que escapou, ou o
    plano do fixo que não vale mais sob o lock (T-060): outra reserva ganhou a
    corrida. A tela recarrega a grade, sem o horário."""


class PetJaAgendado(ReservaInvalida):
    """T-013 (Dúvida 1) — o pet já tem agendamento ativo sobreposto, em
    qualquer pet shop. `existente` é esse agendamento e `inicio` o que esta
    reserva tentou: a view reconhece o segundo toque em "Confirmar" (mesmo
    tutor, mesmo pet shop, mesmo início) e leva à reserva que já deu certo."""

    def __init__(self, mensagem, existente, inicio):
        super().__init__(mensagem)
        self.existente = existente
        self.inicio = inicio


@dataclasses.dataclass(frozen=True, slots=True)
class ItemFixo:
    """Um pet no fornecedor FIXO: o cliente escolhe o horário (3.5.6), e o
    profissional vem do PLANO que a grade ofereceu (`horarios_fixo.Passo`,
    G66 — T-060). `criar_reserva` confere esse plano exato; não reatribui."""

    pet: object
    inicio: datetime.datetime  # UTC (§4.3), na grade
    servicos: list  # Servico — o carrinho deste pet (§3.4.3); compor_atendimento deriva o resto
    profissional: Profissional  # o do plano — nunca escolhido pelo tutor (§3.5.6)
    observacao: str = ""  # catalogo-servicos.md §6.2 — a instrução do tutor para esta vez


@dataclasses.dataclass(frozen=True, slots=True)
class ItemMovel:
    """Um pet no fornecedor MÓVEL: o cliente escolhe a vaga (3.5.5)."""

    pet: object
    parada: ParadaMovel
    servicos: list  # Servico — o carrinho deste pet; só entra na regra B (A ignora a duração)
    observacao: str = ""  # catalogo-servicos.md §6.2 — a instrução do tutor para esta vez


def constraints_imediatas():
    """§10.8 D1, §10.9 — na criação NADA fica para o COMMIT: nem a exclusion
    constraint (a colisão tem que aparecer no INSERT — no móvel, dentro do
    savepoint da van; no fixo, derrubando a reserva com a mensagem), nem
    a FK. A FK do Django é DEFERRABLE INITIALLY DEFERRED, e o lock implícito
    dela — KEY SHARE na linha referenciada — só entraria no COMMIT, fora da
    ordem da cadeia: a reserva já segurando a Van esperaria o Fornecedor, que
    `desativar_van`/`editar_parada` seguram com FOR UPDATE enquanto esperam a
    Van/Parada — deadlock. Imediata, a FK trava o Fornecedor no primeiro
    INSERT (a Reserva), no topo da cadeia."""
    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")


@contextlib.contextmanager
def traduzindo_concorrencia():
    """§10.6 — só a corrida vira mensagem; outra IntegrityError é bug e estoura.
    Público desde a E2.5: o remanejo usa o mesmo tradutor."""
    try:
        yield
    except IntegrityError as erro:
        if isinstance(erro.__cause__, ExclusionViolation):
            raise HorarioOcupado(MENSAGEM_HORARIO_OCUPADO) from erro
        raise
    except OperationalError as erro:
        if isinstance(erro.__cause__, DeadlockDetected):
            raise HorarioOcupado(MENSAGEM_HORARIO_OCUPADO) from erro
        raise


def criar_reserva(
    cliente,
    fornecedor,
    itens,
    *,
    endereco=None,
    taxi_dog=False,
    volta_dos_pets=VoltaDosPets.JUNTOS,
    originada_de=None,
):
    """`itens`: lista de `ItemFixo` (fornecedor FIXO) ou `ItemMovel` (MOVEL), um
    por pet. `endereco`: o `contas.Endereco` onde a van atende ou o taxi dog busca
    — obrigatório no MOVEL e no FIXO com `taxi_dog`, proibido no FIXO sem ele
    (§3.6.10). `taxi_dog` só no Pet Shop que oferece; o valor é congelado na
    `Reserva`, uma vez por reserva (§3.5.4). `volta_dos_pets` (P5, G58) só vale
    com taxi dog e 2+ pets — onde o carrinho pergunta; fora disso fica o padrão,
    *"juntos"* (`multiplos-pets.md` §3.2.2). `originada_de` (G63, T-032): a reserva
    de que esta nasce — do mesmo tutor e do mesmo pet shop. Devolve a `Reserva` com
    os agendamentos criados, ou levanta `ErroDeReserva` sem deixar nada no banco."""
    with traduzindo_concorrencia(), transaction.atomic():
        constraints_imediatas()
        # T-011 — quem não oferece recusa antes de tudo: a declaração decide, e
        # o móvel nunca oferece (§3.9.2).
        if taxi_dog and not declara_taxi_dog(fornecedor):
            raise ReservaInvalida("Esse pet shop não faz taxi dog.")
        if originada_de is not None and (
            originada_de.cliente_id != cliente.pk or originada_de.fornecedor_id != fornecedor.pk
        ):
            raise ReservaInvalida("A reserva de origem é de outro tutor ou de outro pet shop.")
        _validar(cliente, fornecedor, itens, taxi_dog)
        # E3.5 — também sem lock nenhum: endereço recusado não trava parada.
        _validar_endereco(cliente, fornecedor, itens, endereco, taxi_dog)
        # §3.4.3, §10.7 (E3.2a) — compõe TODOS os itens antes de qualquer
        # FOR UPDATE: leitura de catálogo não entra na janela do lock.
        composicoes = _compor_atendimentos(fornecedor, itens)
        if fornecedor.tipo == Fornecedor.Tipo.MOVEL:
            _validar_vaga_movel(fornecedor, itens, composicoes)
        # G43 (E3.2c) — com os intervalos já compostos e ainda sem nenhum lock
        # aberto (§10.7): a reserva espalhada é recusada antes de o sistema sair
        # procurando recurso para um horário que não pode existir.
        _conferir_contiguidade(
            [(*_intervalo(item, fornecedor, composicoes[id(item)]), item.pet) for item in itens]
        )
        # T-013 (Dúvida 1) — o topo da cadeia (§10.9): os pets, antes do primeiro
        # INSERT. A duplicata espera aqui sem segurar nada do fornecedor.
        _travar_pets(cliente, itens)
        # T-042 — a exclusão de conta trava estes mesmos pets primeiro
        # (`exclusao_de_conta`): a reserva que esperou por eles relê a conta, senão
        # nasceria com o endereço lido antes numa conta já anonimizada (§16.4).
        if not get_user_model().objects.filter(pk=cliente.user_id, is_active=True).exists():
            raise ReservaInvalida(MENSAGEM_CONTA_EXCLUIDA)
        # O PRIMEIRO INSERT: com a FK imediata, é aqui que o Fornecedor entra na
        # cadeia (KEY SHARE) — §10.9.
        reserva = Reserva.objects.create(
            fornecedor=fornecedor,
            cliente=cliente,
            **_campos_do_endereco(endereco),
            **_campos_do_taxi_dog(fornecedor, taxi_dog),
            volta_dos_pets=_volta_dos_pets(taxi_dog, itens, volta_dos_pets),
            originada_de=originada_de,
        )
        # T-069 — `_validar` leu o status da instância recebida, que pode ser de
        # antes de uma pausa. Releitura DEPOIS do INSERT: o KEY SHARE da FK conflita
        # com o FOR UPDATE de `mudar_status`, então ou a pausa já gravou (e esta
        # leitura a vê) ou ela espera esta reserva terminar — que nasceu antes dela.
        if not Fornecedor.objects.filter(pk=fornecedor.pk, status=Fornecedor.Status.APROVADO).exists():
            raise ReservaInvalida("Esse pet shop não está recebendo agendamentos.")
        if fornecedor.tipo == Fornecedor.Tipo.FIXO:
            congelados = _agendar_fixo(reserva, fornecedor, itens, composicoes)
        else:
            # A ignora a duração — fim é a vaga inteira; o snapshot não muda por isso.
            congelados = _agendar_movel(reserva, fornecedor, itens, composicoes, endereco)
        # §3.6.3 — as linhas do carrinho, num INSERT só. No fim, e não dentro
        # dos savepoints por candidato, pelo mesmo motivo do evento abaixo.
        ItemAgendamento.objects.bulk_create(
            [item for agendamento, composicao in congelados for item in _itens_congelados(agendamento, composicao)]
        )
        # §3.7.5 — o log começa no nascimento. No fim, e não dentro dos
        # savepoints por candidato: o rollback de um candidato descartado não
        # pode deixar evento de um agendamento que não existe.
        registrar_criacao(reserva, cliente.user)
        return reserva


def ultima_observacao(pet):
    """`catalogo-servicos.md` §6.2 — "o pedido da última vez", para a caixa do
    carrinho vir pré-preenchida: a observação mais recente COM TEXTO deste pet.
    Vale qualquer status (inclusive `EXPIRADO`) e qualquer fornecedor — é o
    último desejo do tutor, e o tosador que vai ler é quem decide o que fazer
    com ele. `""` quando não há histórico.

    Sem `.para(membro)` (§16.1): é fluxo do cliente, sem `Membro`. Garantir que
    o `pet` é do cliente logado é da view — aqui a chave é o próprio pet."""
    return (
        Agendamento.objects.filter(pet=pet)
        .exclude(observacao_atendimento="")
        .order_by("-criado_em", "-id")
        .values_list("observacao_atendimento", flat=True)
        .first()
        or ""
    )


# ─── O congelamento (§3.6.2, §3.6.3, §4.7) ───


def _campos_do_snapshot(composicao):
    """Os seis campos do §3.6.2 a partir da `Composicao` — e SÓ dela: o `Pet`
    não é relido aqui, senão uma edição de peso entre compor e gravar mudaria o
    snapshot sem mudar o preço que já foi calculado (§3.6.1)."""
    return {
        "valor_centavos": composicao.preco_centavos,
        "porte": composicao.porte,
        "pelagem": composicao.pelagem,
        "peso_kg": composicao.peso_kg,
        "condicoes_aplicadas": [
            {"slug": condicao.slug, "acrescimo_minutos": condicao.acrescimo_minutos}
            for condicao in composicao.condicoes_aplicadas
        ],
        "buffer_minutos": composicao.buffer_minutos,
    }


def _campos_do_endereco(endereco):
    """§3.6.10, §4.7 — as seis colunas do endereço da `Reserva` e a marca do bairro, COPIADAS da
    instância que `_validar_endereco` conferiu: o que vale é o endereço cuja
    região foi aceita, não uma releitura. Sem endereço (fixo sem taxi dog), as
    seis ficam nulas — o ramo "nenhum" do CHECK `reserva_endereco_inteiro_ou_nenhum` — e
    a marca "bairro escolhido pelo tutor" fica `False` (T-062)."""
    if endereco is None:
        return {"endereco_bairro_escolhido_pelo_tutor": False}
    return {
        "endereco_bairro_escolhido_pelo_tutor": endereco.bairro_escolhido_pelo_tutor,
        "endereco_cep": endereco.cep,
        "endereco_logradouro": endereco.logradouro,
        "endereco_numero": endereco.numero,
        "endereco_complemento": endereco.complemento,
        "endereco_bairro_texto": endereco.bairro_texto,
        "endereco_regiao_id": endereco.regiao_id,
    }


def _campos_do_taxi_dog(fornecedor, taxi_dog):
    """§3.5.4, §3.6.2 — o taxi dog da `Reserva`, uma vez por reserva e não por
    pet. O valor é o preço declarado NA INSTÂNCIA recebida (0 no incluso), como a
    composição lê o `Pet` (§3.4.9); o preço novo do pet shop não muda a reserva já
    feita (§3.6.1). Sem taxi dog, os dois no padrão — o ramo "sem" do CHECK
    `reserva_taxi_dog_com_valor`."""
    if not taxi_dog:
        return {}
    return {"taxi_dog": True, "taxi_dog_valor_centavos": valor_do_taxi_dog(fornecedor)}


def _volta_dos_pets(taxi_dog, itens, volta_dos_pets):
    """P5 — a preferência só é guardada onde foi perguntada (taxi dog e 2+ pets);
    valor fora das opções é bug de quem chama, não escolha do tutor."""
    if volta_dos_pets not in VoltaDosPets.values:
        raise ValueError(f"volta_dos_pets desconhecida: {volta_dos_pets!r}")
    if not taxi_dog or len(itens) < 2:
        return VoltaDosPets.JUNTOS
    return volta_dos_pets


def _itens_congelados(agendamento, composicao):
    """Uma linha por serviço, na ordem do carrinho. `modo` e `preco_centavos`
    são o EFETIVO que `compor()` resolveu (§3.4.9) — o CHECK
    `item_agendamento_incluso_e_preco_zero` é o backstop disso."""
    return [
        ItemAgendamento(
            agendamento=agendamento,
            servico_id=linha.servico_id,
            nome=linha.nome,
            preco_centavos=linha.preco_centavos,
            duracao_minutos=linha.duracao_minutos,
            modo=linha.modo,
        )
        for linha in composicao.linhas
    ]


# ─── Validação (§4.19: regra com mensagem amigável) ───


def _validar(cliente, fornecedor, itens, taxi_dog=False):
    if not itens:
        raise ReservaInvalida("Escolha pelo menos um pet.")
    # §17.11.19 A6, D18 (T-069): só `APROVADO` recebe reserva nova. Pausado
    # continua atendendo o que já tem — nada aqui toca reserva existente.
    if not fornecedor.aprovado:
        raise ReservaInvalida("Esse pet shop não está recebendo agendamentos.")
    tipo_item = ItemFixo if fornecedor.tipo == Fornecedor.Tipo.FIXO else ItemMovel
    if any(not isinstance(item, tipo_item) for item in itens):
        raise ReservaInvalida("Pet shop fixo agenda por horário; pet móvel, por vaga — o item não bate com o pet shop.")
    pets = [item.pet for item in itens]
    if len({pet.pk for pet in pets}) != len(pets):
        raise ReservaInvalida("Cada pet entra uma vez na reserva.")
    for pet in pets:
        if pet.cliente_id != cliente.pk:
            raise ReservaInvalida(f"{pet.nome} não é um pet seu.")
    _conferir_observacoes(itens)
    if fornecedor.tipo == Fornecedor.Tipo.FIXO:
        # T-060 — o plano nomeia o profissional: antes de qualquer lock, ele é
        # DESTE pet shop. Nunca se trava linha de outra empresa (§16.1).
        if any(item.profissional is None or item.profissional.fornecedor_id != fornecedor.pk for item in itens):
            raise ReservaInvalida("Esse horário não está mais aberto.")
    if fornecedor.tipo == Fornecedor.Tipo.MOVEL:
        if fornecedor.duracao_vaga_minutos is None:  # erro de cadastro, não do cliente — como na E2.3
            raise DuracaoDaVagaAusente("Fornecedor móvel sem duração da vaga — é ela que dá o teto (§3.5.5.6).")
        for item in itens:
            if item.parada.fornecedor_id != fornecedor.pk or not item.parada.ativa:
                raise ReservaInvalida("Esse horário não está mais aberto.")
    inicios = [_inicio(item, fornecedor) for item in itens]
    if len({inicio.astimezone(fuso_parede()).date() for inicio in inicios}) > 1:
        raise ReservaInvalida("Uma reserva é uma ida só — todos os pets no mesmo dia.")
    # §3.5.7 — com taxi dog, a mínima soma o deslocamento: a mesma conta da grade.
    _conferir_antecedencia(inicios, fornecedor, taxi_dog=taxi_dog)


def _observacao_do(item):
    """O texto que se confere e se grava: sem as bordas, o mesmo nos dois
    lugares — o que passa no limite é exatamente o que fica no banco."""
    return item.observacao.strip()


def _conferir_observacoes(itens):
    """catalogo-servicos.md §6.2, §4.19 — regra de ENTRADA, com mensagem pronta
    para a tela: fica aqui, e não num CHECK, porque o limite é parâmetro
    (§4.12) e uma coluna `text` não tem teto. Roda antes de qualquer lock; a
    primeira observação grande, por ordem do carrinho, nomeia o pet."""
    limite = parametro("OBSERVACAO_MAX_CARACTERES")
    for item in itens:
        tamanho = len(_observacao_do(item))
        if tamanho > limite:
            raise ReservaInvalida(f"A observação de {item.pet.nome} tem {tamanho} caracteres; o máximo é {limite}.")


def _validar_endereco(cliente, fornecedor, itens, endereco, taxi_dog=False):
    """§3.6.10 — endereço obrigatório ⟺ taxi dog OU móvel, e sempre do tutor.

    - **Móvel:** cai na região da parada de cada pet. Roda antes de qualquer
      lock, com a parada que o chamador trouxe; a reconferência contra a parada
      TRAVADA é o passo 1b de `_agendar_movel`. E cai na área do Pet Móvel —
      a cidade inteira ou só alguns bairros (T-082).
    - **Pet Shop com taxi dog (T-011):** cai na área do taxi dog — bairro ATIVO
      declarado, a regra de `fornecedores.services` que a busca e o carrinho usam.
      Endereço sem bairro (a cidade) ou fora das regiões curadas não é buscado.
    - **Pet Shop sem taxi dog:** ninguém vai até o cliente — endereço é erro de
      programação, e não se guarda dado pessoal à toa (§16.3)."""
    if fornecedor.tipo == Fornecedor.Tipo.FIXO and not taxi_dog:
        if endereco is not None:
            raise ValueError(
                "Fornecedor fixo sem taxi dog não recebe endereço — ninguém vai até o cliente, "
                "e não se guarda dado pessoal à toa (§3.6.10, §16.3)."
            )
        return
    if endereco is None:
        if taxi_dog:
            raise ReservaInvalida("Escolha o endereço onde o taxi dog vai buscar.")
        raise ReservaInvalida("Escolha o endereço onde a van vai atender.")
    if endereco.cliente_id != cliente.pk:
        raise ReservaInvalida("Esse endereço não é seu.")
    if taxi_dog:
        if not taxi_dog_cobre(area_de_taxi_dog(fornecedor), endereco.regiao):
            raise ReservaInvalida("O taxi dog deste pet shop não busca no endereço escolhido.")
        return
    _conferir_regiao_do_endereco(endereco, [(item.pet, item.parada) for item in itens])
    _conferir_area_do_movel(fornecedor, endereco)


MENSAGEM_MOVEL_FORA_DA_AREA = "Fora da área. Esse lugar não atende {regiao}."


def mensagem_movel_fora_da_area(regiao):
    """O texto da T-037 (`docs/arch/telas.md` §17.11.2). `{regiao}` é a região do
    endereço: o bairro, ou a cidade quando o tutor escolheu *"Meu bairro não está
    na lista"*."""
    return MENSAGEM_MOVEL_FORA_DA_AREA.format(regiao=regiao.nome)


def _conferir_area_do_movel(fornecedor, endereco):
    """T-082, §3.8.3 — a vaga é por cidade, mas a área do Pet Móvel pode ser só
    alguns bairros dela: o endereço cai na área (`movel_cobre`, a mesma regra da
    busca). Roda depois de `_conferir_regiao_do_endereco`, então o endereço já
    está na cidade da parada e tem região. Leitura sem lock: tirar bairro da área
    vale para reservas novas (`docs/arch/telas.md` §17.11.19, item 28), e a área
    não decide vaga nem van."""
    if not movel_cobre(area_do_movel(fornecedor), endereco.regiao):
        raise ReservaInvalida(mensagem_movel_fora_da_area(endereco.regiao))


def _conferir_regiao_do_endereco(endereco, pares):
    """§3.6.10 — o endereço cai na região da parada de TODOS os pets: é ela, ou
    um bairro filho dela — a regra única `regiao_esta_em` (G47), a mesma da busca.
    Endereço sem região (CEP fora das regiões curadas) não cai em lugar nenhum
    (§3.8.2). `pares` é uma lista de `(pet, parada)`: a parada é a do chamador em
    `_validar_endereco` e a travada no passo 1b de `_agendar_movel`."""
    for pet, parada in pares:
        if not regiao_esta_em(endereco.regiao, parada.regiao_id):
            raise ReservaInvalida(
                f"A vaga de {pet.nome} é em {parada.regiao.nome}, e o endereço escolhido fica fora de lá."
            )


def _inicio(item, fornecedor):
    if isinstance(item, ItemFixo):
        return item.inicio
    return item.parada.intervalo(fornecedor.duracao_vaga_minutos)[0]


def _intervalo(item, fornecedor, composicao):
    """`[inicio, fim)` do atendimento deste pet, para a contiguidade.

    No FIXO o fim é a duração COMPOSTA; no MÓVEL é a vaga inteira (regra A,
    §10.9) — o que prende o tutor é o bloco que a van fica ali, não o serviço.
    """
    if isinstance(item, ItemFixo):
        return item.inicio, item.inicio + datetime.timedelta(minutes=composicao.duracao_minutos)
    return item.parada.intervalo(fornecedor.duracao_vaga_minutos)


def _conferir_contiguidade(intervalos):
    """G43 · `multiplos-pets.md` §3.3 — a união dos `[inicio, fim)` da reserva
    tem que ser UM intervalo contínuo: os pets são atendidos ao mesmo tempo ou
    em seguida, nunca espalhados pelo dia. O tutor precisa estar disponível uma
    vez, não duas.

    `intervalos` é uma lista de `(inicio, fim, pet)`. Cobre paralelo (mesmo
    início), sequencial (encostado) e misto sem caso especial; com um pet só, o
    laço não tem par para comparar e passa sempre.

    ⚠️ Carrega o MAIOR fim já visto, nunca o fim do vizinho imediato. Três pets
    em 9h30–12h, 10h–11h e 11h30–12h30 formam uma união contínua — comparar o
    terceiro com o segundo acusaria um buraco que não existe, porque o primeiro
    ainda está sendo atendido.

    É §4.19 camada de SERVIÇO, não constraint: a regra cruza N linhas da mesma
    reserva, e o banco não a expressa numa tabela só.
    """
    tolerancia = datetime.timedelta(minutes=parametro("INTERVALO_MAXIMO_ENTRE_PETS_MINUTOS"))
    maior_fim = None
    for inicio, fim, pet in sorted(intervalos, key=lambda intervalo: (intervalo[0], intervalo[1])):
        if maior_fim is not None and inicio > maior_fim + tolerancia:
            raise ReservaInvalida(
                f"Numa mesma reserva os pets são atendidos juntos ou em seguida: "
                f"o anterior termina às {hora_parede(maior_fim)} e {pet.nome} só começaria "
                f"às {hora_parede(inicio)}. Agende {pet.nome} em outra reserva."
            )
        maior_fim = fim if maior_fim is None else max(maior_fim, fim)


def _compor_atendimentos(fornecedor, itens):
    """§3.4.3, §10.7 (E3.2a — substitui §10.9-C) — compõe duração e preço de
    CADA pet, ainda sem nenhum lock: leitura de catálogo não entra na janela
    do FOR UPDATE. `data_atendimento` é a data LOCAL do início daquele item
    (R4, §3.4.9) — nunca hoje; o mesmo `_inicio` que a antecedência usa, com
    a parada AINDA sem lock. Se a parada travada mudou de dia, `_agendar_movel`
    recompõe aquele item com a data dela (`_recompor_na_data_travada`)."""
    fuso = fuso_parede()
    return {
        id(item): compor_atendimento(
            fornecedor, item.pet, item.servicos, _inicio(item, fornecedor).astimezone(fuso).date()
        )
        for item in itens
    }


def cabe_na_vaga(fornecedor, duracao_minutos):
    """B (§10.9-B) — o atendimento composto cabe na vaga do móvel. Pública
    porque a busca antecipa a mesma regra (E3.3b): um predicado só, para a
    listagem e o checkout nunca discordarem sobre quem cabe."""
    return duracao_minutos <= fornecedor.duracao_vaga_minutos


def _validar_vaga_movel(fornecedor, itens, composicoes):
    """B (§10.9-B), agora com a duração COMPOSTA em vez de recebida pronta."""
    for item in itens:
        duracao = composicoes[id(item)].duracao_minutos
        if not cabe_na_vaga(fornecedor, duracao):
            raise ReservaInvalida(
                f"O serviço de {item.pet.nome} leva {duracao} min e a vaga desse pet móvel "
                f"é de {fornecedor.duracao_vaga_minutos} min."
            )


def antecedencia_minima_minutos(fornecedor=None, *, taxi_dog=False):
    """3.5.7 — 30 min (§4.12) e, com taxi dog, mais o deslocamento médio do pet
    shop: o motorista precisa chegar ao tutor antes do horário (T-011). Taxi dog
    sem o deslocamento é bug de quem chama — o CHECK
    `fornecedor_taxi_dog_so_no_fixo_com_deslocamento` garante o campo em quem oferece."""
    minutos = parametro("ANTECEDENCIA_MINIMA_MINUTOS")
    if taxi_dog:
        if fornecedor is None or fornecedor.deslocamento_medio_minutos is None:
            raise ValueError("Antecedência com taxi dog precisa do deslocamento médio do pet shop (§3.5.7).")
        minutos += fornecedor.deslocamento_medio_minutos
    return minutos


def janela_de_antecedencia(fornecedor=None, *, taxi_dog=False):
    """3.5.7, §10.9 D — `(primeiro, ultimo)`: o primeiro e o último início
    que dá para reservar agora, OS DOIS INCLUSIVOS, contra `agora()` e com os
    parâmetros do §4.12. Pública porque a próxima vaga da busca (E3.3b) e a grade
    do fixo usam a mesma janela: uma vaga que o checkout recusaria não é "próxima
    vaga", e um horário que ele recusaria não está na grade (§4.18). Com
    `taxi_dog`, o primeiro soma o deslocamento do `fornecedor`; o último não muda."""
    momento = agora()
    return (
        momento + datetime.timedelta(minutes=antecedencia_minima_minutos(fornecedor, taxi_dog=taxi_dog)),
        momento + datetime.timedelta(days=parametro("ANTECEDENCIA_MAXIMA_DIAS")),
    )


def _conferir_antecedencia(inicios, fornecedor=None, *, taxi_dog=False):
    """3.5.7, §10.9 D — todos os inícios dentro de `janela_de_antecedencia()`."""
    primeiro, ultimo = janela_de_antecedencia(fornecedor, taxi_dog=taxi_dog)
    if min(inicios) < primeiro:
        minutos = antecedencia_minima_minutos(fornecedor, taxi_dog=taxi_dog)
        if taxi_dog:
            raise ReservaInvalida(
                f"O agendamento com taxi dog precisa de pelo menos {minutos} minutos de antecedência."
            )
        raise ReservaInvalida(f"O agendamento precisa de pelo menos {minutos} minutos de antecedência.")
    if max(inicios) > ultimo:
        dias = parametro("ANTECEDENCIA_MAXIMA_DIAS")
        raise ReservaInvalida(f"Só dá para agendar até {dias} dias à frente.")


# ─── O pet não está em dois lugares (T-013, Dúvida 1) ───


def _travar_pets(cliente, itens):
    """O topo da cadeia do §10.9: `FOR UPDATE` nos `Pet` da reserva, em ordem de
    id — duas reservas com pets em comum travam na mesma ordem, sem deadlock
    entre elas. Escopado no tutor (`_validar` já recusou pet alheio; o filtro
    garante que o lock nunca alcança linha de outro tutor).

    Fora da reserva ninguém trava `Pet`: a edição do pet pega a linha só no
    UPDATE e não segura nada da agenda. O INSERT do `Agendamento` (FK imediata)
    pega KEY SHARE no pet — a mesma linha que esta transação já travou.
    ⚠️ Toda porta nova que gravar `inicio`/`fim` de um `Agendamento` ou
    reativar um (remarcação, pedido de remarcação) trava o pet e chama
    `_conferir_pet_livre` — §10.9."""
    ids = sorted(item.pet.pk for item in itens)
    travados = list(
        Pet.objects.select_for_update()
        .vivos()  # o pet que faleceu não entra em reserva (T-063)
        .filter(pk__in=ids, cliente_id=cliente.pk)
        .order_by("pk")
        .values_list("pk", flat=True)
    )
    if travados != ids:  # apagado entre o carrinho e o confirmar
        raise ReservaInvalida("Um dos pets não está mais na sua conta.")


def _conferir_pet_livre(pet, inicio, fim):
    """§4.19, camada de serviço — o mesmo pet não tem dois agendamentos ativos
    sobrepostos, em pet shop nenhum. Roda com o pet travado (`_travar_pets`):
    a reserva concorrente do mesmo pet já comitou ou ainda não começou. O
    intervalo é o que vai ser gravado — no móvel, a vaga inteira (A). Sem
    constraint no banco: a exclusion por pet é a alternativa registrada, se o
    serviço um dia não bastar."""
    existente = (
        Agendamento.objects.filter(pet_id=pet.pk, status__in=STATUS_ATIVOS, inicio__lt=fim, fim__gt=inicio)
        .select_related("reserva")
        .order_by("inicio", "id")
        .first()
    )
    if existente is not None:
        raise PetJaAgendado(
            f"{pet.nome} já tem um agendamento às {hora_parede(existente.inicio)} nesse dia. "
            "Confira em Meus agendamentos.",
            existente,
            inicio,
        )


# ─── FIXO — D1, D2, E ───


def _travar_profissional(profissional, fornecedor):
    """A linha FRESCA do profissional do plano, travada — escopada no
    fornecedor (§16.1): o `FOR UPDATE` só alcança linha deste pet shop, mesmo
    que o objeto de quem chama esteja desatualizado. `None` se ele não existe
    mais aqui (apagado ou movido entre a grade e o checkout): o plano não vale."""
    return Profissional.objects.select_for_update().filter(pk=profissional.pk, fornecedor_id=fornecedor.pk).first()


def _profissionais_livres(fornecedor, data_local, inicio, duracao_minutos):
    """Os candidatos num início, já por ordem de cadastro (D1). Vazio = ninguém."""
    for horario in horarios_livres_fixo(fornecedor, data_local, duracao_minutos):
        if horario.inicio == inicio:
            return horario.profissionais
    return []


def _agendar_fixo(reserva, fornecedor, itens, composicoes):
    """G66 — T-060: confere o PLANO exato, sem reatribuir. Cada pet fica com o
    profissional do `ItemFixo`, ou a reserva inteira cai com *"Esse horário
    acabou de ser ocupado"* (§10.6) — mesmo que outro profissional esteja
    livre: o plano que o tutor escolheu não vale mais, e a tela relê a grade.

    Itens em `(inicio, profissional, pet)` — o D4 literal, `(inicio,
    recurso_id)` nas inserções. Por item: trava o profissional (§10.9 E),
    reconfere pelo MESMO cálculo da E2.2 — ativo, regra, bloqueio,
    agendamentos, inclusive os que esta reserva acabou de inserir — e insere.
    A sobreposição que escapar à releitura fica com a constraint IMMEDIATE,
    e `traduzindo_concorrencia` a transforma na mesma mensagem.

    Devolve os pares `(agendamento, composicao)` — é deles que saem as linhas
    do carrinho, depois que todos os pets couberam (§10.5)."""
    fuso = fuso_parede()
    congelados = []
    for item in sorted(itens, key=lambda i: (i.inicio, i.profissional.pk, i.pet.pk)):  # D4
        data_local = item.inicio.astimezone(fuso).date()
        composicao = composicoes[id(item)]
        # T-013 — o pet antes do recurso: no segundo toque o profissional também
        # está ocupado, e é o pet que diz à view que a reserva já existe.
        _conferir_pet_livre(item.pet, item.inicio, item.inicio + datetime.timedelta(minutes=composicao.duracao_minutos))
        profissional = _travar_profissional(item.profissional, fornecedor)
        livres = _profissionais_livres(fornecedor, data_local, item.inicio, composicao.duracao_minutos)
        if profissional is None or profissional not in livres:
            raise HorarioOcupado(MENSAGEM_HORARIO_OCUPADO)
        agendamento = Agendamento.objects.create(
            reserva=reserva,
            pet=item.pet,
            profissional=profissional,
            inicio=item.inicio,
            fim=item.inicio + datetime.timedelta(minutes=composicao.duracao_minutos),
            observacao_atendimento=_observacao_do(item),
            **_campos_do_snapshot(composicao),
        )
        congelados.append((agendamento, composicao))
    return congelados


# ─── MÓVEL — D3b, F, A ───


def _travar_parada(parada):
    """D3b — o lock que serializa "vagas ocupadas ≤ vagas da parada"."""
    return ParadaMovel.objects.select_for_update().get(pk=parada.pk)


def _conferir_vagas(parada, pets):
    """D3b — com a parada travada: reservados + N ≤ vagas, os N de uma vez.
    `pets` são os desta reserva nessa parada; quem "ficou sem" é o primeiro
    que não cabe, por ordem de cadastro."""
    reservados = parada.agendamentos.filter(status__in=STATUS_ATIVOS).count()
    # G122 (b), T-024 — a parada que o dono tirou ou mudou fica só para quem já está.
    restantes = 0 if parada.so_quem_ja_esta else parada.vagas - reservados
    if len(pets) <= restantes:
        return
    sem_vaga = sorted(pets, key=lambda pet: pet.pk)[max(restantes, 0)]
    hora = hora_parede(parada.intervalo(parada.fornecedor.duracao_vaga_minutos)[0])
    if restantes > 0:
        mensagem = f"Às {hora} só há vaga para {restantes} de {len(pets)} pets — {sem_vaga.nome} ficou sem."
    else:
        mensagem = f"Não há mais horário às {hora} para {sem_vaga.nome}."
    raise HorarioIndisponivel(mensagem, sem_vaga)


def _recompor_na_data_travada(fornecedor, itens, travadas, composicoes):
    """R4, §3.4.9 — a composição de cada pet valendo para a data da parada
    TRAVADA. Só recompõe o item cuja parada mudou de dia: no caminho feliz a
    data é a mesma, nada é relido, e a leitura de catálogo continua fora da
    janela do lock (§10.7). Devolve um dicionário novo, no formato do de
    `_compor_atendimentos`."""
    recompostas = dict(composicoes)
    for item in itens:
        data = travadas[item.parada.pk].data
        if data != item.parada.data:
            recompostas[id(item)] = compor_atendimento(fornecedor, item.pet, item.servicos, data)
    return recompostas


def _plano_movel(fornecedor, travadas):
    """3.5.5.10, fase 1 — o PLANO, sem lock de van: para cada parada travada, a
    leitura da E2.3 (`vagas_livres_movel`), com as vans livres já na ordem de
    preferência da van escolhida. Uma leitura por (região, dia), não uma por
    pet. `None` na parada sem vaga OU sem van livre."""
    plano = {}
    for regiao_id, data in {(p.regiao_id, p.data) for p in travadas.values()}:
        for vaga in vagas_livres_movel(fornecedor, regiao_id, data):
            if vaga.parada.pk in travadas:
                plano[vaga.parada.pk] = vaga
    return plano


def _candidatas(vaga, van_anterior, usadas):
    """A ordem de tentativa de um pet: a do plano, com a van do pet anterior na
    frente (§10.9 F — a van que já está no endereço ganha da escolha da vaga),
    sem as vans que esta mesma reserva já ocupou no intervalo (o pet de antes
    na mesma parada): elas cairiam na constraint, à toa."""
    if vaga is None:
        return []
    candidatas = [
        van
        for van in vaga.vans_livres
        if not any(u_van == van.pk and u_inicio < vaga.fim and u_fim > vaga.inicio for u_van, u_inicio, u_fim in usadas)
    ]
    if van_anterior in candidatas:
        candidatas.remove(van_anterior)
        candidatas.insert(0, van_anterior)
    return candidatas


def _agendar_movel(reserva, fornecedor, itens, composicoes, endereco):
    """Como `_agendar_fixo`, devolve os pares `(agendamento, composicao)`."""
    minutos = fornecedor.duracao_vaga_minutos
    # 1. Trava cada parada envolvida uma vez, em (inicio, id) — §10.7, D4.
    distintas = {item.parada.pk: item.parada for item in itens}.values()
    travadas = {}
    for parada in sorted(distintas, key=lambda p: (p.intervalo(minutos)[0], p.pk)):
        travada = _travar_parada(parada)
        if travada.fornecedor_id != fornecedor.pk or not travada.ativa:  # a linha fresca, depois do lock
            raise ReservaInvalida("Esse horário não está mais aberto.")
        travada.fornecedor = fornecedor
        travadas[parada.pk] = travada
    # 1b. §3.5.7, §4.23 — `_validar` conferiu antecedência, "uma ida só" e a
    # contiguidade (G43) contra a parada que o chamador trouxe, buscada antes da
    # transação e sem lock. É a linha TRAVADA que vira `inicio`/`fim`, e ela pode
    # ter sido movida no intervalo (`editar_parada` só recusa mover depois que há
    # reserva). Sem reconferir, o agendamento nasce fora da regra e nada estoura.
    intervalos = [(*travadas[item.parada.pk].intervalo(minutos), item.pet) for item in itens]
    inicios = [inicio for inicio, _, _ in intervalos]
    if len({inicio.astimezone(fuso_parede()).date() for inicio in inicios}) > 1:
        raise ReservaInvalida("Uma reserva é uma ida só — todos os pets no mesmo dia.")
    _conferir_antecedencia(inicios)
    _conferir_contiguidade(intervalos)
    # E3.5 — o mesmo furo na região: `editar_parada` também troca a cidade de
    # uma parada sem reserva, e a van iria a um endereço fora da vaga. No
    # caminho feliz é só comparação de ids — `endereco.regiao` já veio da
    # primeira conferência.
    _conferir_regiao_do_endereco(endereco, [(item.pet, travadas[item.parada.pk]) for item in itens])
    # 1c. R4 — e na composição: `IDOSO` foi derivado na data da parada do
    # chamador. Se a travada mudou de dia, a condição pode ter mudado junto, e
    # com ela a política e a duração — que a vaga (B) precisa reconferir.
    composicoes = _recompor_na_data_travada(fornecedor, itens, travadas, composicoes)
    _validar_vaga_movel(fornecedor, itens, composicoes)
    # 1d. T-013 — o pet antes da vaga: no segundo toque a parada de 1 vaga já
    # está cheia, e é o pet que diz à view que a reserva já existe. O intervalo
    # é o da parada TRAVADA, a vaga inteira (A) — o que vai ser gravado.
    for item in itens:
        _conferir_pet_livre(item.pet, *travadas[item.parada.pk].intervalo(minutos))
    # 2. Conta +N de uma vez (D3b): multi-pet na mesma parada não entra pela metade.
    pets_por_parada = defaultdict(list)
    for item in itens:
        pets_por_parada[item.parada.pk].append(item.pet)
    for pk, pets in pets_por_parada.items():
        _conferir_vagas(travadas[pk], pets)
    # 3. Duas fases (3.5.5.10). Fase 1, o plano: a ordem de preferência das
    # vans em cada parada, lida sem lock de van.
    plano = _plano_movel(fornecedor, travadas)
    # Fase 2, a execução: itens em (inicio, pet.id). As candidatas de cada pet
    # são travadas JUNTAS, em ordem de id (D4: `(inicio, id)` entre os pets) —
    # travar na ordem de preferência cruzaria duas reservas em paradas
    # sobrepostas com escolhas cruzadas (Van 2 → Van 1 × Van 1 → Van 2), um
    # deadlock que a ordem de cadastro de antes não tinha (revisor-de-agenda).
    # Com o lock na mão, a van sai na ordem de preferência; a inserção vive num
    # savepoint e a constraint IMMEDIATE recusa a ocupada. A van do pet anterior
    # tenta primeiro (F).
    congelados = []
    van_anterior = None
    usadas = []
    for item in sorted(itens, key=lambda i: (travadas[i.parada.pk].intervalo(minutos)[0], i.pet.pk)):
        parada = travadas[item.parada.pk]
        composicao = composicoes[id(item)]
        vaga = plano.get(parada.pk)
        candidatas = _candidatas(vaga, van_anterior, usadas)
        ativas = _travar_vans(candidatas)
        for van in (v for v in candidatas if v.pk in ativas):
            # A: fim = início + vaga, e não a duração composta.
            agendamento = _tentar_van(reserva, item, parada, vaga.inicio, vaga.fim, van, composicao)
            if agendamento is not None:
                van_anterior = agendamento.van
                usadas.append((agendamento.van_id, agendamento.inicio, agendamento.fim))
                congelados.append((agendamento, composicao))
                break
        else:
            hora = hora_parede(parada.intervalo(minutos)[0])
            raise HorarioIndisponivel(f"Não há mais horário às {hora} para {item.pet.nome}.", item.pet)
    return congelados


def _travar_vans(vans):
    """FOR UPDATE nas candidatas de um pet, em ordem de id (D4) — corre com
    `desativar_van`, que trava a mesma linha. Devolve os ids das que seguem
    ATIVAS na linha fresca."""
    if not vans:
        return set()
    return {
        van.pk
        for van in Van.objects.select_for_update().filter(pk__in=[v.pk for v in vans]).order_by("id")
        if van.ativa
    }


def _tentar_van(reserva, item, parada, inicio, fim, van, composicao):
    """Um savepoint por van, já travada e conferida ativa (`_travar_vans`): a
    sobreposição fica por conta da constraint IMMEDIATE — ExclusionViolation é
    "próxima van". Devolve o `Agendamento` criado, ou `None` para "tenta a
    próxima"."""
    try:
        with transaction.atomic():
            agendamento = Agendamento.objects.create(
                reserva=reserva,
                pet=item.pet,
                van=van,
                parada_movel=parada,
                inicio=inicio,
                fim=fim,
                observacao_atendimento=_observacao_do(item),
                **_campos_do_snapshot(composicao),
            )
    except IntegrityError as erro:
        if isinstance(erro.__cause__, ExclusionViolation):
            return None
        raise
    return agendamento
