"""criar_reserva — §3.5.6, §3.6.2, §10.2, §10.5–10.9 (E2.4) · §3.4.9, §10.9-C
substituída (E3.2a).

Uma transação, tudo ou nada (§10.5): `Reserva` + um `Agendamento` por pet, já
em AGUARDANDO_PAGAMENTO e com o recurso atribuído (D1) — o primeiro livre, por
ordem de cadastro — e um evento `CRIADO` por agendamento (§3.7.5, E2.5). Sem
HTTP (§4.1); COMPÕE a duração e o preço de cada pet internamente
(`catalogo.services.compor_atendimento`, §3.4.3) — nenhum parâmetro de
duração ou preço vem de quem chama. A composição roda inteira ANTES do
primeiro `SELECT … FOR UPDATE` (§10.7): leitura de catálogo não entra na
janela do lock.

Ordem de lock (§10.9): Fornecedor → ParadaMovel → Van/Profissional →
Agendamento; recursos em (inicio, id). A reserva não pede FOR UPDATE no
Fornecedor — não mexe no teto —, mas a FK da Reserva o segura em KEY SHARE
desde o primeiro INSERT, e é isso que a mantém na ordem da cadeia (ver
`constraints_imediatas`). A exclusion constraint roda IMMEDIATE (D1) para a
colisão aparecer no INSERT, dentro de um savepoint: o rollback do savepoint
solta o lock do candidato, e o próximo é tentado.

Tudo que sai daqui para a tela é `ErroDeReserva`, com mensagem pronta (§10.6:
nunca "erro interno"). Erro de quem chama — duração fora da grade, móvel sem
duração da vaga, parâmetro desconhecido — estoura como está.
"""

import contextlib
import dataclasses
import datetime
from collections import defaultdict

from django.db import IntegrityError, OperationalError, connection, transaction
from psycopg.errors import DeadlockDetected, ExclusionViolation

from agendamentos.models import STATUS_ATIVOS, Agendamento, ParadaMovel, Reserva
from agendamentos.services.disponibilidade import horarios_livres_fixo
from agendamentos.services.eventos import registrar_criacao
from agendamentos.services.parada_movel import DuracaoDaVagaAusente, vagas_livres_movel
from catalogo.services import compor_atendimento
from fornecedores.models import Fornecedor, Profissional, Van
from nucleo.parametros import parametro
from nucleo.services import ErroDeReserva, ReservaInvalida
from nucleo.tempo import agora, fuso_parede, hora_parede

MENSAGEM_HORARIO_OCUPADO = "Esse horário acabou de ser ocupado."

__all__ = [
    "ErroDeReserva",
    "ReservaInvalida",
    "HorarioIndisponivel",
    "HorarioOcupado",
    "ItemFixo",
    "ItemMovel",
    "criar_reserva",
]


class HorarioIndisponivel(ErroDeReserva):
    """Sem recurso livre para um dos pets — a reserva inteira foi desfeita
    (§10.5). `pet` é quem ficou sem horário."""

    def __init__(self, mensagem, pet):
        super().__init__(mensagem)
        self.pet = pet


class HorarioOcupado(ErroDeReserva):
    """§10.6 — `ExclusionViolation` ou `DeadlockDetected` que escapou: outra
    reserva ganhou a corrida. A tela recarrega a grade, sem o horário."""


@dataclasses.dataclass(frozen=True, slots=True)
class ItemFixo:
    """Um pet no fornecedor FIXO: o cliente escolhe o horário (3.5.6)."""

    pet: object
    inicio: datetime.datetime  # UTC (§4.3), na grade
    servicos: list  # Servico — o carrinho deste pet (§3.4.3); compor_atendimento deriva o resto


@dataclasses.dataclass(frozen=True, slots=True)
class ItemMovel:
    """Um pet no fornecedor MÓVEL: o cliente escolhe a vaga (3.5.5)."""

    pet: object
    parada: ParadaMovel
    servicos: list  # Servico — o carrinho deste pet; só entra na regra B (A ignora a duração)


class _Proximo(Exception):
    """Sinal interno: desfaz o savepoint (e solta o lock) e tenta o próximo candidato."""


def constraints_imediatas():
    """§10.8 D1, §10.9 — na criação NADA fica para o COMMIT: nem a exclusion
    constraint (a colisão tem que aparecer no INSERT, dentro do savepoint), nem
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


def criar_reserva(cliente, fornecedor, itens):
    """`itens`: lista de `ItemFixo` (fornecedor FIXO) ou `ItemMovel` (MOVEL), um
    por pet. Devolve a `Reserva` com os agendamentos criados, ou levanta
    `ErroDeReserva` sem deixar nada no banco."""
    with traduzindo_concorrencia(), transaction.atomic():
        constraints_imediatas()
        _validar(cliente, fornecedor, itens)
        # §3.4.3, §10.7 (E3.2a) — compõe TODOS os itens antes de qualquer
        # FOR UPDATE: leitura de catálogo não entra na janela do lock.
        composicoes = _compor_atendimentos(fornecedor, itens)
        if fornecedor.tipo == Fornecedor.Tipo.MOVEL:
            _validar_vaga_movel(fornecedor, itens, composicoes)
        # O PRIMEIRO INSERT, antes de qualquer lock explícito: com a FK imediata,
        # é aqui que o Fornecedor entra na cadeia (KEY SHARE) — §10.9.
        reserva = Reserva.objects.create(fornecedor=fornecedor, cliente=cliente)
        if fornecedor.tipo == Fornecedor.Tipo.FIXO:
            _agendar_fixo(reserva, fornecedor, itens, composicoes)
        else:
            _agendar_movel(reserva, fornecedor, itens)  # A ignora a duração — fim é a vaga inteira
        # §3.7.5 — o log começa no nascimento. No fim, e não dentro dos
        # savepoints por candidato: o rollback de um candidato descartado não
        # pode deixar evento de um agendamento que não existe.
        registrar_criacao(reserva, cliente.user)
        return reserva


# ─── Validação (§4.19: regra com mensagem amigável) ───


def _validar(cliente, fornecedor, itens):
    if not itens:
        raise ReservaInvalida("Escolha pelo menos um pet.")
    if not fornecedor.ativo:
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
    if fornecedor.tipo == Fornecedor.Tipo.MOVEL:
        if fornecedor.duracao_vaga_minutos is None:  # erro de cadastro, não do cliente — como na E2.3
            raise DuracaoDaVagaAusente("Fornecedor móvel sem duração da vaga — é ela que dá o teto (§3.5.5.6).")
        for item in itens:
            if item.parada.fornecedor_id != fornecedor.pk or not item.parada.ativa:
                raise ReservaInvalida("Esse horário não está mais aberto.")
    inicios = [_inicio(item, fornecedor) for item in itens]
    if len({inicio.astimezone(fuso_parede()).date() for inicio in inicios}) > 1:
        raise ReservaInvalida("Uma reserva é uma ida só — todos os pets no mesmo dia.")
    _conferir_antecedencia(inicios)


def _inicio(item, fornecedor):
    if isinstance(item, ItemFixo):
        return item.inicio
    return item.parada.intervalo(fornecedor.duracao_vaga_minutos)[0]


def _compor_atendimentos(fornecedor, itens):
    """§3.4.3, §10.7 (E3.2a — substitui §10.9-C) — compõe duração e preço de
    CADA pet, ainda sem nenhum lock: leitura de catálogo não entra na janela
    do FOR UPDATE. `data_atendimento` é a data LOCAL do início daquele item
    (R4, §3.4.9) — nunca hoje; o mesmo `_inicio` que a antecedência usa, com
    a parada AINDA sem lock (a reconferência sob lock continua em
    `_agendar_movel`, inalterada — a duração composta não muda com ela)."""
    fuso = fuso_parede()
    return {
        id(item): compor_atendimento(
            fornecedor, item.pet, item.servicos, _inicio(item, fornecedor).astimezone(fuso).date()
        )
        for item in itens
    }


def _validar_vaga_movel(fornecedor, itens, composicoes):
    """B (§10.9-B), agora com a duração COMPOSTA em vez de recebida pronta."""
    for item in itens:
        duracao = composicoes[id(item)].duracao_minutos
        if duracao > fornecedor.duracao_vaga_minutos:
            raise ReservaInvalida(
                f"O serviço de {item.pet.nome} leva {duracao} min e a vaga desse pet móvel "
                f"é de {fornecedor.duracao_vaga_minutos} min."
            )


def _conferir_antecedencia(inicios):
    """3.5.7, §10.9 D — contra `agora()`, com os parâmetros do §4.12."""
    minutos = parametro("ANTECEDENCIA_MINIMA_MINUTOS")
    dias = parametro("ANTECEDENCIA_MAXIMA_DIAS")
    momento = agora()
    if min(inicios) < momento + datetime.timedelta(minutes=minutos):
        raise ReservaInvalida(f"O agendamento precisa de pelo menos {minutos} minutos de antecedência.")
    if max(inicios) > momento + datetime.timedelta(days=dias):
        raise ReservaInvalida(f"Só dá para agendar até {dias} dias à frente.")


# ─── FIXO — D1, D2, E ───


def _travar_profissional(profissional):
    return Profissional.objects.select_for_update().get(pk=profissional.pk)


def _profissionais_livres(fornecedor, data_local, inicio, duracao_minutos):
    """Os candidatos num início, já por ordem de cadastro (D1). Vazio = ninguém."""
    for horario in horarios_livres_fixo(fornecedor, data_local, duracao_minutos):
        if horario.inicio == inicio:
            return horario.profissionais
    return []


def _agendar_fixo(reserva, fornecedor, itens, composicoes):
    fuso = fuso_parede()
    for item in sorted(itens, key=lambda i: (i.inicio, i.pet.pk)):  # D4: (inicio, id)
        data_local = item.inicio.astimezone(fuso).date()
        duracao = composicoes[id(item)].duracao_minutos
        fim = item.inicio + datetime.timedelta(minutes=duracao)
        for candidato in _profissionais_livres(fornecedor, data_local, item.inicio, duracao):
            if _tentar_profissional(reserva, item, fim, candidato, data_local, duracao):
                break
        else:
            hora = hora_parede(item.inicio)
            raise HorarioIndisponivel(f"Não há mais horário às {hora} para {item.pet.nome}.", item.pet)


def _tentar_profissional(reserva, item, fim, candidato, data_local, duracao):
    """Um savepoint por candidato: trava (§10.9 E), reconfere pelo MESMO cálculo
    da E2.2 — ativo, regra, bloqueio, agendamentos — e insere. O rollback do
    savepoint solta o lock: o próximo candidato não fica preso ao anterior."""
    try:
        with transaction.atomic():
            profissional = _travar_profissional(candidato)
            livres = _profissionais_livres(reserva.fornecedor, data_local, item.inicio, duracao)
            if profissional not in livres:
                raise _Proximo
            Agendamento.objects.create(
                reserva=reserva, pet=item.pet, profissional=profissional, inicio=item.inicio, fim=fim
            )
    except _Proximo:
        return False
    except IntegrityError as erro:
        if isinstance(erro.__cause__, ExclusionViolation):
            return False
        raise
    return True


# ─── MÓVEL — D3b, F, A ───


def _travar_parada(parada):
    """D3b — o lock que serializa "vagas ocupadas ≤ vagas da parada"."""
    return ParadaMovel.objects.select_for_update().get(pk=parada.pk)


def _travar_van(van):
    return Van.objects.select_for_update().get(pk=van.pk)


def _conferir_vagas(parada, pets):
    """D3b — com a parada travada: reservados + N ≤ vagas, os N de uma vez.
    `pets` são os desta reserva nessa parada; quem "ficou sem" é o primeiro
    que não cabe, por ordem de cadastro."""
    reservados = parada.agendamentos.filter(status__in=STATUS_ATIVOS).count()
    restantes = parada.vagas - reservados
    if len(pets) <= restantes:
        return
    sem_vaga = sorted(pets, key=lambda pet: pet.pk)[max(restantes, 0)]
    hora = hora_parede(parada.intervalo(parada.fornecedor.duracao_vaga_minutos)[0])
    if restantes > 0:
        mensagem = f"Às {hora} só há vaga para {restantes} de {len(pets)} pets — {sem_vaga.nome} ficou sem."
    else:
        mensagem = f"Não há mais horário às {hora} para {sem_vaga.nome}."
    raise HorarioIndisponivel(mensagem, sem_vaga)


def _vaga_da_parada(fornecedor, parada):
    """A leitura da E2.3, filtrada na parada — None se não sobra vaga OU van livre."""
    for vaga in vagas_livres_movel(fornecedor, parada.regiao_id, parada.data):
        if vaga.parada.pk == parada.pk:
            return vaga
    return None


def _agendar_movel(reserva, fornecedor, itens):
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
    # 1b. §3.5.7, §4.23 — `_validar` conferiu antecedência e "uma ida só" contra
    # a parada que o chamador trouxe, buscada antes da transação e sem lock. É a
    # linha TRAVADA que vira `inicio`/`fim`, e ela pode ter sido movida no
    # intervalo (`editar_parada` só recusa mover depois que há reserva). Sem
    # reconferir, o agendamento nasce fora da regra e nada estoura.
    inicios = [travadas[item.parada.pk].intervalo(minutos)[0] for item in itens]
    if len({inicio.astimezone(fuso_parede()).date() for inicio in inicios}) > 1:
        raise ReservaInvalida("Uma reserva é uma ida só — todos os pets no mesmo dia.")
    _conferir_antecedencia(inicios)
    # 2. Conta +N de uma vez (D3b): multi-pet na mesma parada não entra pela metade.
    pets_por_parada = defaultdict(list)
    for item in itens:
        pets_por_parada[item.parada.pk].append(item.pet)
    for pk, pets in pets_por_parada.items():
        _conferir_vagas(travadas[pk], pets)
    # 3. Itens em (inicio, pet.id); a van do pet anterior tenta primeiro (F).
    van_anterior = None
    for item in sorted(itens, key=lambda i: (travadas[i.parada.pk].intervalo(minutos)[0], i.pet.pk)):
        parada = travadas[item.parada.pk]
        vaga = _vaga_da_parada(fornecedor, parada)
        candidatas = [] if vaga is None else list(vaga.vans_livres)
        if van_anterior in candidatas:
            candidatas.remove(van_anterior)
            candidatas.insert(0, van_anterior)
        for van in candidatas:
            atribuida = _tentar_van(reserva, item, parada, vaga.inicio, vaga.fim, van)  # A: fim = início + vaga
            if atribuida is not None:
                van_anterior = atribuida
                break
        else:
            hora = hora_parede(parada.intervalo(minutos)[0])
            raise HorarioIndisponivel(f"Não há mais horário às {hora} para {item.pet.nome}.", item.pet)


def _tentar_van(reserva, item, parada, inicio, fim, van):
    """Um savepoint por van: trava (corre com `desativar_van`, que também a
    trava), reconfere `ativa` na linha fresca e insere; a sobreposição fica
    por conta da constraint IMMEDIATE — ExclusionViolation é "próxima van"."""
    try:
        with transaction.atomic():
            travada = _travar_van(van)
            if not travada.ativa:
                raise _Proximo
            Agendamento.objects.create(
                reserva=reserva, pet=item.pet, van=travada, parada_movel=parada, inicio=inicio, fim=fim
            )
    except _Proximo:
        return None
    except IntegrityError as erro:
        if isinstance(erro.__cause__, ExclusionViolation):
            return None
        raise
    return travada
