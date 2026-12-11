"""Disponibilidade do fornecedor MÓVEL — §3.5.5, §10.8 D3 (E2.3).

Declarar e editar `ParadaMovel` e o roteiro (`PadraoParadaMovel`), a
validação da declaração (§4.1.1, G39(a)), desativar `Van`, o teto Σ vagas ≤ vans
(3.5.5.6) e a leitura de vagas livres. Sem HTTP (§4.1): o Admin, a E2.4 e o
gerador do horizonte (E4) chamam daqui.

O teto é soma entre linhas — não cabe em constraint (§4.19). Vale sob
concorrência porque TODO caminho que altera um dos lados da desigualdade faz
`SELECT … FOR UPDATE` na linha do Fornecedor ANTES de conferir (D3): duas
declarações simultâneas se serializam nele, e a segunda enxerga o que a
primeira comitou. Ordem de lock (§10.7): Fornecedor → ParadaMovel → Van →
Agendamento.

Cada parada ocupa [início, início + duracao_vaga) — meio-aberto, a mesma
borda '[)' das constraints (§10.2): 15h–16h e 16h–17h não se sobrepõem.

Hand-off para a E2.4: a criação do agendamento no móvel trava a parada (D3b)
antes de contar, insere com `SET CONSTRAINTS … IMMEDIATE` (D1) e trava a `Van`
escolhida — senão corre com `desativar_van`, que só enxerga agendamento já
comitado.
"""

import dataclasses
import datetime
from collections import defaultdict

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Q

from agendamentos.models import STATUS_ATIVOS, Agendamento, ParadaMovel
from fornecedores.models import AtendimentoRegiao, Fornecedor, Van
from fornecedores.services import TipoFornecedorInvalido
from nucleo.tempo import agora, fuso_parede, hoje_parede, hora_parede
from regioes.models import Regiao

# O que `editar_parada` aceita mudar. `fornecedor` nunca — a parada é dele.
CAMPOS_EDITAVEIS = ("vagas", "horario_inicio", "data", "regiao", "ativa")


class TetoDeVansEstourado(Exception):
    """3.5.5.6 — Σ vagas num instante passaria do nº de vans ativas. Bloqueio,
    não alerta (§4.19): quem pagaria o erro é o cliente que agendou e fica
    sem van."""

    def __init__(self, vans, horarios, instante, mensagem):
        super().__init__(mensagem)
        self.vans = vans
        self.horarios = horarios
        self.instante = instante


class ParadaComReserva(Exception):
    """§3.5.3 "agenda livre, reserva travada": com agendamento ativo na parada,
    só `vagas` muda — e nunca abaixo do reservado. Mover ou fechar exige
    remarcar/cancelar antes (`cancelamentos.md` §5.1, fora desta etapa).
    `campo` é onde o Admin mostra a mensagem (None = erro geral do form)."""

    def __init__(self, mensagem, campo=None):
        super().__init__(mensagem)
        self.campo = campo


class VanComAgendamento(Exception):
    """Desativar van com atendimento ativo ainda por terminar — remaneje antes
    (o remanejo é E2.5, §10.9 G)."""


class DuracaoDaVagaAusente(Exception):
    """Móvel sem `duracao_vaga_minutos`: não há como saber quanto cada parada
    ocupa. No caminho de escrita o `clean()` pega antes; aqui é a leitura."""


# ─── Apoio ───


def _travar(fornecedor_id):
    """D3 — o lock que serializa todo caminho que mexe no teto: FOR UPDATE na
    linha do Fornecedor. Quem chega depois espera, e lê o que foi comitado."""
    return Fornecedor.objects.select_for_update().get(pk=fornecedor_id)


def _duracao(fornecedor):
    """Minutos que cada parada ocupa (3.5.5.6)."""
    if fornecedor.tipo != Fornecedor.Tipo.MOVEL:
        raise TipoFornecedorInvalido(
            "Parada e vaga são do fornecedor móvel; no fixo a agenda é a regra de disponibilidade (§3.5.5.1)."
        )
    if fornecedor.duracao_vaga_minutos is None:
        raise DuracaoDaVagaAusente("Fornecedor móvel sem duração da vaga — é ela que dá o teto (§3.5.5.6).")
    return fornecedor.duracao_vaga_minutos


def _plural(n, singular, plural):
    return f"{n} {singular if n == 1 else plural}"


@dataclasses.dataclass(frozen=True, slots=True)
class _Bloco:
    """Uma parada como o teto a enxerga: `[inicio, fim)` em UTC e as vagas."""

    inicio: datetime.datetime
    fim: datetime.datetime
    vagas: int


def _bloco(parada, minutos):
    return _Bloco(*parada.intervalo(minutos), parada.vagas)


def _pico_de_vagas(fornecedor, candidata=None):
    """Maior Σ vagas entre paradas ativas do fornecedor, e o instante em que
    acontece — `(instante, soma)`, ou None se não há o que somar. A cobertura
    de intervalos só sobe no início de algum deles, então basta olhar os
    inícios.

    Com `candidata` (parada nova, ou editada e ainda não salva): só os
    instantes que ela cobre podem mudar de soma — entram as paradas sobrepostas
    a ela mais ela mesma, nos inícios dentro do intervalo dela; a versão dela
    já no banco sai da conta. Sem `candidata` (desativar van muda o teto
    inteiro): tudo de hoje em diante que ainda não terminou.
    """
    ativas = ParadaMovel.objects.filter(fornecedor=fornecedor, ativa=True)
    if candidata is not None:
        minutos = _duracao(fornecedor)
        inicio, fim = candidata.intervalo(minutos)
        # Janela de datas larga o bastante para pegar parada que atravessa a
        # meia-noite; a sobreposição de verdade é conferida em instantes.
        folga = datetime.timedelta(days=minutos // 1440 + 1)
        ativas = ativas.filter(data__gte=candidata.data - folga, data__lte=candidata.data + folga)
        if candidata.pk is not None:
            ativas = ativas.exclude(pk=candidata.pk)
        blocos = [b for b in (_bloco(p, minutos) for p in ativas) if b.inicio < fim and b.fim > inicio]
        blocos.append(_Bloco(inicio, fim, candidata.vagas))
        instantes = {inicio} | {b.inicio for b in blocos if inicio <= b.inicio < fim}
    else:
        paradas = list(ativas.filter(data__gte=hoje_parede() - datetime.timedelta(days=1)))
        if not paradas:
            return None
        minutos = _duracao(fornecedor)
        limite = agora()
        blocos = [b for b in (_bloco(p, minutos) for p in paradas) if b.fim > limite]
        instantes = {b.inicio for b in blocos}
    if not instantes:
        return None
    somas = ((t, sum(b.vagas for b in blocos if b.inicio <= t < b.fim)) for t in sorted(instantes))
    return max(somas, key=lambda par: par[1])


# ─── A declaração: só móvel, com duração, na região coberta (§4.1.1) ───


def _declarou_a_cidade(fornecedor, cidade):
    """T-082 — a cidade inteira ou algum bairro ATIVO dela na área
    (`AtendimentoRegiao` ATENDIMENTO_MOVEL). A vaga continua por cidade (§3.8.3).
    Diferente do primeiro corte da busca (`busca.cobre_a_cidade`), a linha na
    própria cidade não olha `ativa` — é o comportamento de antes da T-082, e a
    busca nem roda em cidade inativa."""
    return AtendimentoRegiao.objects.filter(
        Q(regiao=cidade) | Q(regiao__pai=cidade, regiao__ativa=True),
        fornecedor=fornecedor,
        tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL,
    ).exists()


def validar_declaracao_movel(fornecedor, regiao, *, cobertura=True):
    """Comum à parada e ao padrão: só fornecedor MOVEL, com `duracao_vaga_minutos`
    (o teto precisa dela, 3.5.5.6), e a região é uma CIDADE declarada em
    `AtendimentoRegiao` ATENDIMENTO_MOVEL — inteira ou por algum bairro ativo dela
    (T-082) —: cobertura vem antes da agenda (3.5.5.8). Regra entre tabelas: não
    cabe em CHECK (§4.19) e, por consultar outras linhas, mora no serviço, não no
    `Model.clean()` (§4.1.1, G39(a), T-018) — `conferir_parada`, `conferir_padrao`
    e o form do Admin do padrão chamam daqui. Erros por campo, para o Admin
    devolver no lugar certo.

    `cobertura=False` é FECHAR (G122 (a), T-024): fechar não confere a cobertura
    — a cidade que saiu de *"Onde atende"* precisa poder fechar o que deixou
    aberto. Abrir de novo confere."""
    if fornecedor.tipo != Fornecedor.Tipo.MOVEL:
        raise ValidationError(
            {
                "fornecedor": "Parada e roteiro só existem em fornecedor móvel — "
                "no fixo a agenda é a regra de disponibilidade (§3.5.5.1)."
            }
        )
    erros = {}
    if fornecedor.duracao_vaga_minutos is None:
        erros["fornecedor"] = (
            "Informe a duração da vaga do fornecedor antes de abrir horários — é ela que dá o teto (§3.5.5.6)."
        )
    if regiao is not None and regiao.tipo != Regiao.Tipo.CIDADE:
        erros["regiao"] = "A vaga do Pet Móvel é por cidade (§3.8.3) — escolha a cidade, não o bairro."
    elif regiao is not None and cobertura and not _declarou_a_cidade(fornecedor, regiao):
        erros["regiao"] = (
            "O fornecedor não declarou atender essa região (§3.8.3) — cobertura vem antes da agenda (3.5.5.8)."
        )
    if erros:
        raise ValidationError(erros)


# ─── O teto (3.5.5.6) ───


def _conferir_pico(vans, pico):
    """A desigualdade e a mensagem, uma vez só — quem chama já escolheu QUAL
    pico está conferindo (o da candidata, ou o do fornecedor inteiro)."""
    if pico is None:
        return
    instante, soma = pico
    if soma <= vans:
        return
    if vans == 0:
        mensagem = (
            f"Cadastre as vans antes de abrir horários — você está abrindo "
            f"{_plural(soma, 'horário', 'horários')} às {hora_parede(instante)} e não tem nenhuma van ativa (§3.9.2)."
        )
    else:
        mensagem = f"Você tem {_plural(vans, 'van', 'vans')}, e está abrindo {soma} horários às {hora_parede(instante)}."
    raise TetoDeVansEstourado(vans, soma, instante, mensagem)


def conferir_teto(fornecedor, candidata):
    """Σ vagas ≤ vans ativas em todo instante que a candidata cobre.

    ⚠️ Pressupõe o Fornecedor TRAVADO por quem chama (D3). Sem o lock, duas
    conferências simultâneas passam e o teto estoura em silêncio — é o que
    `tests/test_parada_movel.py` demonstra. Por isso `declarar_parada`,
    `editar_parada` e o form do Admin passam por `conferir_parada`, nunca
    por aqui direto.
    """
    _conferir_pico(fornecedor.vans.filter(ativa=True).count(), _pico_de_vagas(fornecedor, candidata))


@transaction.atomic
def conferir_duracao_vaga(fornecedor):
    """3.5.5.6 — a duração da vaga é a LARGURA de toda parada ativa, lida ao
    vivo por `_duracao` e nunca congelada na parada. Alargá-la cria sobreposição
    entre paradas que antes só se encostavam, e Σ vagas sobe em instantes que
    ninguém tocou: é um lado da desigualdade tanto quanto abrir vaga ou
    desativar van, e entra na mesma disciplina (D3).

    Sem candidata, como `conferir_desativacao_van`: a mudança vale para o teto
    inteiro, não para uma parada. Confere contra a duração da INSTÂNCIA
    recebida — é o valor novo que se quer validar —, com a linha travada para
    serializar com quem mexe nos outros dois lados.

    No fornecedor FIXO não há o que conferir: ele não tem parada nem van.
    """
    travado = _travar(fornecedor.pk)
    if travado.tipo != Fornecedor.Tipo.MOVEL:
        return fornecedor
    _conferir_pico(travado.vans.filter(ativa=True).count(), _pico_de_vagas(fornecedor))
    return fornecedor


@transaction.atomic
def salvar_duracao_vaga(fornecedor):
    """Conferir + salvar, com o lock valendo entre os dois — o par de
    `desativar_van`. O Admin salva por aqui, nunca por `save()` direto."""
    conferir_duracao_vaga(fornecedor)
    fornecedor.save()
    return fornecedor


def _conferir_reservas(parada, atual):
    """§3.5.3 "agenda livre, reserva travada" (3.5.5.9): `atual` é a linha do
    banco, travada; `parada` é o que se quer salvar."""
    reservados = atual.agendamentos.filter(status__in=STATUS_ATIVOS).count()
    if not reservados:
        return
    moveu = (parada.data, parada.horario_inicio, parada.regiao_id) != (atual.data, atual.horario_inicio, atual.regiao_id)
    if moveu or not parada.ativa:
        raise ParadaComReserva(
            f"Essa parada tem {_plural(reservados, 'atendimento marcado', 'atendimentos marcados')} — "
            "remarque ou cancele antes de mover ou fechar o horário."
        )
    if parada.vagas < reservados:
        raise ParadaComReserva(
            f"Essa parada já tem {_plural(reservados, 'atendimento marcado', 'atendimentos marcados')} — "
            "não dá para abrir menos horários que isso.",
            campo="vagas",
        )


MENSAGEM_GERADA_FORA_DA_SEMANA = "Para mudar de semana, feche esta vaga e abra outra no dia novo."


def _conferir_semana_da_gerada(parada, atual):
    """Parada gerada pelo roteiro (`origem_padrao`) muda de dia só dentro da
    semana ISO dela (T-018, Dúvida 1 — opção 1, decidida em 10/12/2026). O
    gerador do horizonte sabe que uma data do roteiro está coberta pela semana
    da parada gerada; movida para outra semana, a data antiga renasceria e a
    semana de destino ficaria sem geração, sem o alarme ver. A comparação é com
    a data da linha travada no banco, nunca com a da memória."""
    if atual.origem_padrao_id is None:
        return
    if parada.data.isocalendar()[:2] != atual.data.isocalendar()[:2]:
        raise ValidationError({"data": MENSAGEM_GERADA_FORA_DA_SEMANA})


@transaction.atomic
def conferir_parada(parada):
    """Tudo que decide se `parada` pode ser salva assim, SEM salvar: trava o
    Fornecedor (D3) e, se ela já existe, a própria linha (§10.7); compara com o
    que está no banco (reservas, dono); `full_clean()` — CHECKs e UNIQUE —,
    `validar_declaracao_movel` (MOVEL, duração, região coberta) e, se ativa, o
    teto.
    `declarar_parada`/`editar_parada` são isto + save; o form do Admin chama
    só isto, dentro da transação da view, e o lock vale até o commit."""
    fornecedor = _travar(parada.fornecedor_id)
    parada.fornecedor = fornecedor  # a instância travada, com a duração fresca
    if parada.pk is not None:
        atual = ParadaMovel.objects.select_for_update().get(pk=parada.pk)
        if atual.fornecedor_id != fornecedor.pk:
            raise ValueError("A parada não muda de fornecedor.")
        _conferir_reservas(parada, atual)
        _conferir_semana_da_gerada(parada, atual)
    parada.full_clean()
    validar_declaracao_movel(
        fornecedor, parada.regiao if parada.regiao_id is not None else None, cobertura=parada.ativa
    )
    if parada.ativa:
        conferir_teto(fornecedor, parada)
    return parada


@transaction.atomic
def declarar_parada(parada):
    """`parada` é uma `ParadaMovel` ainda não salva."""
    if parada.pk is not None:
        raise ValueError("declarar_parada é para parada nova; para uma existente, editar_parada.")
    conferir_parada(parada)
    parada.save()
    return parada


@transaction.atomic
def editar_parada(parada, **mudancas):
    """`mudancas` em `CAMPOS_EDITAVEIS` — ou a instância já alterada, sem
    kwargs (é como o Admin chama). O que decide "o que mudou" e "o que já está
    reservado" é a linha do banco, travada — nunca o estado em memória."""
    if parada.pk is None:
        raise ValueError("editar_parada é para parada existente; para uma nova, declarar_parada.")
    for campo, valor in mudancas.items():
        if campo not in CAMPOS_EDITAVEIS:
            raise ValueError(f"'{campo}' não é editável — só {', '.join(CAMPOS_EDITAVEIS)}.")
        setattr(parada, campo, valor)
    antes = ParadaMovel.objects.filter(pk=parada.pk).values("data", "horario_inicio", "regiao_id").first()
    mudou_de_lugar = antes is not None and (antes["data"], antes["horario_inicio"], antes["regiao_id"]) != (
        parada.data,
        parada.horario_inicio,
        parada.regiao_id,
    )
    if not parada.ativa or mudou_de_lugar:
        # A marca do G122 (b) é da parada que ficou de pé só para quem já
        # estava NAQUELE lugar: fechada ou mudada de lugar, ela deixa de valer
        # (e o CHECK do model só a aceita aberta).
        parada.so_quem_ja_esta = False
    if parada.ativa:
        # Reaberta (pela tela, pelo Admin ou pela linha que volta): já não é a
        # fechada pelo "Tirar do roteiro" — o CHECK do model exige.
        parada.fechada_pelo_roteiro = False
    conferir_parada(parada)
    parada.save()
    return parada


# ─── O roteiro semanal (3.5.5.5) ───


def conferir_padrao(padrao):
    """Tudo que decide se `padrao` pode ser salvo, SEM salvar: `full_clean()`
    (CHECKs e UNIQUE) e `validar_declaracao_movel`. Sem lock: o teto não é
    conferido no padrão — é conferido em cada parada que o gerador cria a
    partir dele, com o lock da D3 (3.5.5.9)."""
    padrao.full_clean()
    validar_declaracao_movel(padrao.fornecedor, padrao.regiao if padrao.regiao_id is not None else None)
    return padrao


@transaction.atomic
def salvar_padrao(padrao):
    """Conferir + salvar. O Admin salva por aqui, nunca por `save()` direto."""
    conferir_padrao(padrao)
    padrao.save()
    return padrao


# ─── Desativar van (§3.9.2, D3) ───


@transaction.atomic
def conferir_desativacao_van(van):
    """Sem salvar: trava Fornecedor → Van (§10.7). Van já inativa não tem o
    que conferir. Recusa se ela tem atendimento ativo ainda por terminar
    (`fim > agora()` — inclui o que está em andamento) ou se as paradas de hoje
    em diante não cabem nas vans que sobram."""
    fornecedor = _travar(van.fornecedor_id)
    atual = Van.objects.select_for_update().get(pk=van.pk)
    if not atual.ativa:
        return
    if Agendamento.objects.filter(van=atual, status__in=STATUS_ATIVOS, fim__gt=agora()).exists():
        raise VanComAgendamento(f"A {atual.apelido} tem atendimento marcado — remaneje antes de desativar.")
    restantes = fornecedor.vans.filter(ativa=True).exclude(pk=atual.pk).count()
    pico = _pico_de_vagas(fornecedor)
    if pico is not None and pico[1] > restantes:
        instante, soma = pico
        raise TetoDeVansEstourado(
            restantes,
            soma,
            instante,
            f"Sem a {atual.apelido} você fica com {_plural(restantes, 'van', 'vans')}, e já tem {soma} horários "
            f"abertos às {hora_parede(instante)} de {instante.astimezone(fuso_parede()):%d/%m}.",
        )


@transaction.atomic
def desativar_van(van):
    """Salva a instância recebida com `ativa=False` (o Admin já pôs nela os
    outros campos editados). Idempotente."""
    conferir_desativacao_van(van)
    van.ativa = False
    van.save()
    return van


# ─── Leitura: vagas livres (sem lock) ───


@dataclasses.dataclass(frozen=True, slots=True)
class VagaLivre:
    """Uma parada com pelo menos uma vaga E uma van livres — o que a E2.4
    consome: trava a parada (D3b), conta de novo, e pega `vans_livres[0]`,
    o primeiro por ordem de cadastro (D1)."""

    parada: ParadaMovel
    inicio: datetime.datetime  # UTC (§4.3)
    fim: datetime.datetime
    vagas_restantes: int
    vans_livres: list[Van]

    @property
    def disponiveis(self):
        """Quantos pets cabem de fato. Uma van pode estar presa a um
        atendimento mais longo que a vaga, de outra parada — por isso o mínimo
        entre os dois."""
        return min(self.vagas_restantes, len(self.vans_livres))


def vagas_livres_movel(fornecedor, regiao, data_local, *, ignorar=()):
    """Cada parada ATIVA de (fornecedor, região, dia local) que ainda tem vaga
    (vagas − agendamentos em STATUS_ATIVOS) e pelo menos uma van ativa livre
    em [início, início + duração) — sobreposição '[)', a mesma da constraint
    `van_sem_sobreposicao`. Por `horario_inicio`; vans por ordem de cadastro.

    Leitura sem lock: quem garante é a E2.4, com o FOR UPDATE da parada
    (D3b). Três queries; o resto é Python (§2.3).

    `ignorar`: ids de `Agendamento` que não ocupam vaga nem van neste cálculo —
    os que a remarcação está movendo (T-027).
    """
    minutos = _duracao(fornecedor)
    paradas = list(
        # `so_quem_ja_esta` (G122 (b), T-024): de pé só para quem já tem horário nela.
        ParadaMovel.objects.filter(
            fornecedor=fornecedor, regiao=regiao, data=data_local, ativa=True, so_quem_ja_esta=False
        )
        .annotate(
            reservados=Count(
                "agendamentos",
                filter=Q(agendamentos__status__in=STATUS_ATIVOS) & ~Q(agendamentos__pk__in=ignorar),
            )
        )
        .order_by("horario_inicio")
    )
    if not paradas:
        return []
    vans = list(fornecedor.vans.filter(ativa=True).order_by("id"))
    janela_inicio = paradas[0].intervalo(minutos)[0]
    janela_fim = paradas[-1].intervalo(minutos)[1]
    ocupacoes = Agendamento.objects.filter(
        van__in=vans, status__in=STATUS_ATIVOS, inicio__lt=janela_fim, fim__gt=janela_inicio
    ).exclude(pk__in=ignorar).only("van_id", "inicio", "fim")
    por_van = defaultdict(list)
    for ocupacao in ocupacoes:
        por_van[ocupacao.van_id].append((ocupacao.inicio, ocupacao.fim))

    resultado = []
    for parada in paradas:
        inicio, fim = parada.intervalo(minutos)
        restantes = parada.vagas - parada.reservados
        livres = [
            van for van in vans if not any(o_inicio < fim and o_fim > inicio for o_inicio, o_fim in por_van[van.id])
        ]
        if restantes > 0 and livres:
            resultado.append(VagaLivre(parada, inicio, fim, restantes, livres))
    return resultado
