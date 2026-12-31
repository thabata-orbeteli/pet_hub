"""Agenda do dia do pet shop — C6 (T-017, `docs/arch/telas.md` §17.11.5, §17.11.12).

Leitura do painel, por `Membro` (§16.1): toda consulta passa por `.para(membro)`,
e o que o `OPERADOR` não vê (§16.2 — o valor) **não sai daqui**: o cartão dele
nasce sem `pix`, em vez de o template esconder. Sem HTTP (§4.1).

O que entra: os agendamentos do dia LOCAL (§4.3) de cada unidade do membro, menos
os que saíram da agenda — `CANCELADO` e `EXPIRADO` (§3.7.3: *"ao expirar, o cartão
sai da agenda"*). O bloco deles volta a **Livre**. O Pix que passou do prazo e
ainda não é `EXPIRADO` (quem grava é a T-067) **continua na agenda** como
*Pagamento pendente*, sem valor nem botões: ele ainda ocupa o horário na
constraint e na busca (§3.7.3), e "Livre" ali seria um número que vai mudar (§4.18).

A grade (tablet e desktop) é uma linha por início e uma coluna por recurso:
- **Pet Shop** — linha a cada passo de 30 min (§3.5.1), coluna por profissional
  `ATENDE`; *Livre* é o passo dentro da jornada dele (§10.8 D2: a regra própria
  ou a da loja) que nenhum bloqueio nem cartão ocupa; *↳ continua* é o passo
  coberto por um cartão que começou antes.
- **Pet Móvel** — linha por parada (a vaga, §3.5.5), coluna por van; *Livre* são
  as vagas da parada que nenhum cartão ocupa (`vagas − cartões`); as paradas
  seguidas na mesma cidade formam a faixa *"{cidade} · {hora} às {hora}"*.
"""

import dataclasses
import datetime
from collections import defaultdict

from django.db.models import Count, Prefetch, Q

from agendamentos.models import (
    Agendamento,
    AgendamentoEvento,
    Bloqueio,
    PedidoRemarcacao,
    Confirmacao,
    ItemAgendamento,
    ParadaMovel,
    ParadaMovelVan,
    RegraDisponibilidade,
    SentidoViagem,
    StatusAgendamento,
    TipoEvento,
    TransitoPesado,
)
from agendamentos.models.taxi_dog import ViagemTaxiDog
from agendamentos.services import consulta_de_atraso as atraso
from agendamentos.services import equipe_da_van
from agendamentos.services import fila_do_dia as fila
from agendamentos.services.cancelamento import valor_do_pix
from agendamentos.services.deslize_da_fila import (
    chamado_pela_conclusao,
    fila_da_van,
    minutos_de_deslize,
)
from agendamentos.services.disponibilidade import MOTIVO_DO_PERIODO, inicio_da_linha
from agendamentos.services.motorista_taxi_dog import esperando_confirmacao
from agendamentos.services.taxi_dog import STATUS_FORA_DA_VIAGEM, em_outra_volta
from contas.models import Membro
from fornecedores.models import MINUTOS_DA_GRADE, Fornecedor, Profissional, Van
from nucleo.tempo import agora, fuso_parede, hora_parede, instante_local

# §17.11.5 — o rótulo da confirmação, literal à tabela. A chave é a do ícone no
# template. "Não confirmado", nunca "Aguardando" (`marca-identidade.md` §7.2).
ROTULO_DA_CONFIRMACAO = {
    Confirmacao.CONFIRMADO: "Confirmado",
    Confirmacao.AGUARDANDO: "Não confirmado",
    Confirmacao.NAO_RESPONDEU: "Sem resposta",
}
PAGAMENTO_PENDENTE = "Pagamento pendente"

# Saem da agenda: o horário volta a ficar livre (§3.7.3).
_FORA_DA_AGENDA = (StatusAgendamento.CANCELADO, StatusAgendamento.EXPIRADO)


def prazo_do_pix(reserva):
    """Até quando o Pix da reserva pode ser confirmado ou cancelado — o prazo
    CONGELADO na criação (`Reserva.pix_expira_em`, §3.7.3). Fonte única: a tela,
    as duas ações e a varredura conferem pelo mesmo instante."""
    return reserva.pix_expira_em


def pix_no_prazo(reserva, momento=None):
    """Dentro do prazo é ANTES dele: no instante do prazo já expirou — a mesma
    borda do "Pix aguardando" do Painel da equipe."""
    return (momento or agora()) < prazo_do_pix(reserva)


@dataclasses.dataclass(frozen=True, slots=True)
class LinhaDoPix:
    rotulo: str
    valor_centavos: int


@dataclasses.dataclass(frozen=True, slots=True)
class PixDoCartao:
    """Só o DONO recebe (§16.2): o valor e o prazo do Pix da reserva inteira —
    com dois pets, os dois e o taxi dog numa conta só (`agenda-do-dia.html` D1, D2)."""

    reserva_uuid: str
    valor_centavos: int
    expira_em: datetime.datetime
    linhas: list
    pets: list  # o cancelamento é da reserva inteira: a confirmação nomeia todos (D3)


@dataclasses.dataclass(frozen=True, slots=True)
class Cartao:
    agendamento: Agendamento
    recurso: object  # a `Van` ou o `Profissional`
    tutor: str  # primeiro nome, sem artigo (`marca-identidade.md` §7.2)
    telefone: str
    servicos: list
    pagamento_pendente: bool
    selo: str  # "Pagamento pendente" ou o rótulo da confirmação
    chave_do_selo: str  # PAGAMENTO_PENDENTE ou o valor de `Confirmacao`
    primeira_vez: bool
    remarcacao_pedida: bool  # T-024 — selo "Remarcação pedida" (§17.11.12)
    endereco: str  # "Rua Itu, 40" — vazio quando ninguém vai até o tutor
    taxi_dog: bool
    pix: PixDoCartao | None  # None para o OPERADOR e para quem não está pendente
    # ─── a fila (T-025, §17.11.12) ───
    status: str | None  # a chave de `fila.ROTULO_DO_STATUS`; None no Pix pendente
    passo: str | None  # o botão grande: `fila.PASSO_*`, ou nenhum
    nao_compareceu: bool  # o botão "Não compareceu" existe agora
    prazo_do_cliente: datetime.datetime
    previsto: (
        object | None
    )  # o recurso de antes do remanejo — "Previsto: Van 2 · Foi: Van 3"
    livres: tuple = ()  # o menu "…": os recursos livres no bloco
    # ─── o deslize (T-026, §3.6.9) ───
    # *"Previsto {hora} · combinado {hora}"*: o `inicio_previsto` quando a fila
    # deslizou ao menos um minuto sobre o combinado; senão, nada a mostrar.
    previsto_fila: datetime.datetime | None = None
    # *"Concluir e chamar o {próximo}"* (G119 (b), T-088): o `Pet` que a conclusão
    # deste atendimento chama no Pet Móvel — o mesmo que o motor de notificações
    # chama (`chamado_pela_conclusao`); `None` diz só *"Concluir"*.
    chama: object | None = None
    # ─── o atraso (T-089, `cancelamentos.md` §7.5, §7.6) ───
    # *"Atrasado"* no lugar de *"Aguardando"*: combinado + 1h, ainda sem chegada.
    atrasado: bool = False
    # *"Perguntar ao tutor"*: o membro pode mandar a consulta à mão, e ela ainda cabe.
    consultar: bool = False
    # A reserva já teve a consulta (automática ou à mão).
    consultado: bool = False
    # ─── a equipe da van (T-090, F14, F18) ───
    # `equipe_da_van.EquipeDoAtendimento` no Pet Móvel, até o dia de hoje; None no
    # Pet Shop (quem atendeu é o profissional do agendamento) e no dia futuro.
    equipe: object | None = None

    @property
    def status_na_tela(self):
        """A chave do status que o cartão mostra — *"Atrasado"* toma o lugar de
        *"Aguardando"*; a fila (`status`, `passo`) não muda por isso."""
        return fila.ATRASADO if self.atrasado else self.status

    @property
    def rotulo_do_status(self):
        return fila.ROTULO_DO_STATUS.get(self.status_na_tela, "")

    @property
    def peso_do_cadastro(self):
        """ "Cadastro: 30 kg" na conclusão (F2) — o peso que decidiu o preço."""
        return self.agendamento.peso_kg

    @property
    def pet(self):
        return self.agendamento.pet

    @property
    def inicio(self):
        return self.agendamento.inicio

    @property
    def fim(self):
        return self.agendamento.fim

    @property
    def leva_a_loja(self):
        return self.agendamento.van_id is None and not self.taxi_dog

    @property
    def observacao(self):
        return self.agendamento.observacao_atendimento


@dataclasses.dataclass(frozen=True, slots=True)
class ViagemNaAgenda:
    """A viagem do taxi dog de quem ATENDE e dirige (G134, T-094 · `agenda-do-dia.html`
    S6–S8, `fila-do-dia.html` F23, F24): na coluna da pessoa, o bloco *"No taxi
    dog"* no lugar de *"Livre"*; na lista, um cartão pela hora, com o nome dela.
    Não é cliente: sem telefone, sem valor, sem botão de próximo passo — a viagem
    anda na tela do motorista. Quem só dirige não tem coluna, e a viagem dele não
    entra aqui."""

    recurso: Profissional
    uuid: str
    sentido: str
    inicio: datetime.datetime  # a janela da viagem, UTC (§4.3)
    fim: datetime.datetime
    veiculo: str
    pets: int  # pets distintos na agenda, como na montagem (`ViagemNaTela.ocupados`)
    # Destes, os que saíram desta volta e o motorista ainda não confirmou: os que mudaram
    # de volta, os remarcados para outro dia (G159 (r)) e os que saíram da agenda e podem
    # estar no carro (G159 (p)).
    esperando: int = 0
    remarcados: int = 0
    fora_do_taxi_dog: int = 0

    eh_viagem = True  # a lista mistura cartões e viagens; o template pergunta

    @property
    def ida(self):
        return self.sentido == SentidoViagem.IDA


@dataclasses.dataclass(frozen=True, slots=True)
class Celula:
    tipo: str  # "cartao" · "livre" · "continua" · "vazio" · "viagem" · "no_taxi_dog" · "fechado"
    cartao: Cartao | None = None
    viagem: ViagemNaAgenda | None = None  # "viagem": o bloco *"No taxi dog"*


@dataclasses.dataclass(frozen=True, slots=True)
class Linha:
    inicio: datetime.datetime  # UTC (§4.3)
    celulas: list  # uma por recurso, na ordem de `AgendaDaUnidade.recursos`
    faixa: str = (
        ""  # Pet Móvel: "{cidade} · {hora} às {hora}" na primeira linha da cidade
    )

    @property
    def livres(self):
        return sum(1 for celula in self.celulas if celula.tipo == "livre")


@dataclasses.dataclass(frozen=True, slots=True)
class AgendaDaUnidade:
    fornecedor: Fornecedor
    recursos: list  # vans (Pet Móvel) ou profissionais (Pet Shop), por cadastro
    cartoes: list  # pela hora — a lista do celular e a de um recurso só
    linhas: list  # a grade do tablet e do desktop
    vagas_abertas: int  # Pet Móvel: vagas livres no dia, para o "dia sem agendamento"
    cidades: list  # Pet Móvel: as cidades das paradas do dia
    # Pet Móvel: as vans com *"Trânsito pesado hoje"* ligado no dia (T-026, §7.1).
    transito: frozenset = frozenset()
    # O aviso de 1h de atraso (C8, T-089), pela hora combinada.
    avisos: tuple = ()
    # Pet Shop: as viagens de quem atende e dirige (T-094), pela hora.
    viagens: tuple = ()
    # Pet Móvel, até hoje: a equipe de cada van (`equipe_da_van.EquipeDoDia`), na
    # ordem de `recursos` (T-090). Vazio no Pet Shop e no dia futuro.
    equipes: tuple = ()

    @property
    def movel(self):
        return self.fornecedor.tipo == Fornecedor.Tipo.MOVEL

    @property
    def taxi_dog_hoje(self):
        """A faixa *"Taxi dog hoje"* (§17.11.12): os cartões com taxi dog, pela hora.
        As viagens montadas (ida, volta, veículo) moram na tela da montagem (T-030),
        que o dono abre por aqui."""
        return [cartao for cartao in self.cartoes if cartao.taxi_dog]

    @property
    def confirmados(self):
        return sum(1 for c in self.cartoes if c.chave_do_selo == Confirmacao.CONFIRMADO)

    @property
    def sem_resposta(self):
        return sum(
            1 for c in self.cartoes if c.chave_do_selo == Confirmacao.NAO_RESPONDEU
        )

    @property
    def prontos(self):
        return sum(1 for c in self.cartoes if c.status == fila.PRONTO)

    @property
    def atrasados(self):
        return sum(1 for c in self.cartoes if c.atrasado)

    def avisos_do(self, cartoes):
        """Os avisos de 1h dos cartões na tela — com um recurso escolhido, só os dele."""
        pks = {cartao.agendamento.pk for cartao in cartoes}
        return [aviso for aviso in self.avisos if aviso.agendamento.pk in pks]

    def equipe_da(self, van):
        return next((equipe for equipe in self.equipes if equipe.van == van), None)

    def do_recurso(self, recurso):
        return [cartao for cartao in self.cartoes if cartao.recurso == recurso]

    def itens(self, recurso=None):
        """A lista do celular (ou de um recurso só): os cartões e as viagens de
        quem atende e dirige, pela hora — a viagem antes do cartão no mesmo
        horário (S7: *"13h · No taxi dog"* depois do *"13h · Thor"* é de outra
        pessoa; na mesma pessoa os dois não coexistem, a trava do banco)."""
        cartoes = self.do_recurso(recurso) if recurso is not None else self.cartoes
        viagens = [v for v in self.viagens if recurso is None or v.recurso == recurso]
        return sorted(
            [*cartoes, *viagens],
            key=lambda item: (
                item.inicio,
                1 if isinstance(item, ViagemNaAgenda) else 0,
            ),
        )

    def proximo_do_recurso(self, recurso):
        """O próximo cliente da van — o primeiro que ela ainda não alcançou. É a
        quem o *"Vai atrasar no trajeto?"* soma (`marca-identidade.md` §7.1)."""
        return next(
            (c for c in self.do_recurso(recurso) if c.status == fila.AGUARDANDO), None
        )


def unidades_do_membro(membro):
    """As unidades que o membro enxerga (§16.1) — todas da empresa, ou a dele.
    Pela ordem de cadastro: o seletor de unidade é step 2 (`roadmap.md` §8.19)."""
    return list(Fornecedor.objects.para(membro).order_by("id"))


def agenda_do_dia(membro, dia, momento=None):
    """Uma `AgendaDaUnidade` por unidade do membro, no dia LOCAL `dia`."""
    momento = momento or agora()
    return [
        _agenda_da_unidade(membro, fornecedor, dia, momento)
        for fornecedor in unidades_do_membro(membro)
    ]


def _agenda_da_unidade(membro, fornecedor, dia, momento):
    janela_inicio = instante_local(dia, datetime.time.min)
    janela_fim = instante_local(dia + datetime.timedelta(days=1), datetime.time.min)
    agendamentos = [
        agendamento
        for agendamento in (
            Agendamento.objects.para(membro)
            .filter(
                reserva__fornecedor=fornecedor,
                inicio__lt=janela_fim,
                fim__gt=janela_inicio,
            )
            .exclude(status__in=_FORA_DA_AGENDA)
            .select_related(
                "reserva",
                "reserva__cliente__user",
                "pet__raca",
                "van",
                "profissional",
                "parada_movel",
            )
            .prefetch_related(
                Prefetch("itens", queryset=ItemAgendamento.objects.order_by("id"))
            )
            .order_by("inicio", "id")
        )
    ]
    ja_atendidos = set(
        Agendamento.objects.para(membro)
        .filter(
            reserva__fornecedor=fornecedor,
            status=StatusAgendamento.CONCLUIDO,
            inicio__lt=janela_inicio,
        )
        .values_list("reserva__cliente_id", flat=True)
    )
    dono = membro.papel == Membro.Papel.DONO
    pix_das_reservas = _pix_das_reservas(membro, agendamentos, momento) if dono else {}
    previstos = _previstos(membro, fornecedor, agendamentos)
    # T-028 — a van escolhida na vaga é a previsão (3.5.5.4): divergiu, ela ganha
    # do remanejo como "Previsto".
    previstos.update(_previstos_da_escolha(membro, agendamentos))
    # T-024 — selo "Remarcação pedida": a reserva tem pedido de remarcação esperando o tutor.
    com_pedido = set(
        PedidoRemarcacao.objects.filter(
            reserva_id__in={a.reserva_id for a in agendamentos},
            estado=PedidoRemarcacao.Estado.ABERTO,
        ).values_list("reserva_id", flat=True)
    )
    cartoes = [
        _cartao(a, ja_atendidos, pix_das_reservas, momento, previstos, com_pedido)
        for a in agendamentos
    ]
    cartoes, avisos = _com_atraso(membro, cartoes, momento)

    if fornecedor.tipo == Fornecedor.Tipo.MOVEL:
        recursos = _recursos(
            Van.objects.para(membro).filter(fornecedor=fornecedor, ativa=True), cartoes
        )
    else:
        profissionais = Profissional.objects.para(membro).filter(
            fornecedor=fornecedor, ativo=True, atende=True
        )
        recursos = _recursos(profissionais, cartoes)
    # G134 — quem atende e dirige não é "livre" na janela de uma viagem dele.
    viagens = _viagens_de_quem_atende(
        membro, fornecedor, recursos, janela_inicio, janela_fim
    )
    dirigindo = defaultdict(list)
    for viagem in viagens:
        dirigindo[viagem.recurso.pk].append((viagem.inicio, viagem.fim))
    # O menu "…" de cada cartão, antes da grade — ela repete os mesmos cartões.
    cartoes = [
        dataclasses.replace(
            cartao,
            livres=tuple(fila.recursos_livres(cartao, cartoes, recursos, dirigindo)),
        )
        for cartao in cartoes
    ]
    transito = frozenset()
    equipes = ()
    if fornecedor.tipo == Fornecedor.Tipo.MOVEL:
        cartoes = _com_chamada(cartoes, dia)
        # T-090 — a equipe se informa no dia, ou depois para corrigir; o dia
        # futuro não tem equipe nem cartão concluído.
        if dia <= momento.astimezone(fuso_parede()).date():
            equipes, registros = equipe_da_van.equipes_da_agenda(
                membro, fornecedor, dia, recursos, cartoes, momento
            )
            equipes = tuple(equipes)
            cartoes = [
                dataclasses.replace(c, equipe=registros.get(c.agendamento.pk))
                for c in cartoes
            ]
        linhas, vagas_abertas, cidades = _grade_movel(
            membro, fornecedor, dia, recursos, cartoes
        )
        transito = frozenset(
            TransitoPesado.objects.para(membro)
            .filter(van__fornecedor=fornecedor, data=dia)
            .values_list("van_id", flat=True)
        )
    else:
        linhas = _grade_fixo(membro, fornecedor, dia, recursos, cartoes, viagens)
        vagas_abertas, cidades = 0, []
    return AgendaDaUnidade(
        fornecedor,
        recursos,
        cartoes,
        linhas,
        vagas_abertas,
        cidades,
        transito,
        tuple(avisos),
        viagens=tuple(viagens),
        equipes=equipes,
    )


def _viagens_de_quem_atende(membro, fornecedor, recursos, janela_inicio, janela_fim):
    """As viagens do dia cujo motorista tem coluna (quem atende). Só Pet Shop —
    o móvel não tem taxi dog. Uma consulta, com os pets contados como na
    montagem: agendamentos distintos que seguem na agenda, cada um só na volta que
    vale."""
    if fornecedor.tipo != Fornecedor.Tipo.FIXO:
        return []
    por_pk = {recurso.pk: recurso for recurso in recursos}
    viagens = (
        ViagemTaxiDog.objects.para(membro)
        .filter(
            fornecedor=fornecedor,
            janela_inicio__lt=janela_fim,
            janela_fim__gt=janela_inicio,
        )
        .select_related("veiculo")
        .annotate(
            pets=Count(
                "paradas__agendamento",
                filter=~Q(paradas__agendamento__status__in=STATUS_FORA_DA_VIAGEM)
                # G132 (b): remarcou sem taxi dog — a parada fica só como prova.
                & Q(paradas__agendamento__reserva__taxi_dog_encerrado_em__isnull=True)
                & ~(Q(paradas__ninguem_em_casa_em__isnull=False) & Q(em_outra_volta("paradas__"))),
                distinct=True,
            )
        )
        .order_by("janela_inicio", "id")
    )
    viagens = [viagem for viagem in viagens if viagem.motorista_id in por_pk]
    # Nenhum destes está no `Count`: ele só conta quem segue na volta (G159 (m)).
    esperando = esperando_confirmacao(membro, viagens)
    remarcados = {pk: sum(m.remarcado_para is not None for m in pets) for pk, pets in esperando.items()}
    fora = {pk: sum(m.fora_do_taxi_dog and not m.remarcado_para for m in pets) for pk, pets in esperando.items()}
    return [
        ViagemNaAgenda(
            recurso=por_pk[viagem.motorista_id],
            uuid=str(viagem.uuid),
            sentido=viagem.sentido,
            inicio=viagem.janela_inicio,
            fim=viagem.janela_fim,
            veiculo=viagem.veiculo.apelido,
            pets=viagem.pets + len(esperando.get(viagem.pk, ())),
            esperando=len(esperando.get(viagem.pk, ())) - remarcados.get(viagem.pk, 0) - fora.get(viagem.pk, 0),
            remarcados=remarcados.get(viagem.pk, 0),
            fora_do_taxi_dog=fora.get(viagem.pk, 0),
        )
        for viagem in viagens
    ]


def _com_atraso(membro, cartoes, momento):
    """T-089 — *"Atrasado"*, o aviso de 1h e o *"Perguntar ao tutor"*, todos pela
    hora COMBINADA (§7.2). Uma consulta para as reservas já consultadas da agenda.

    O botão aparece para quem o membro pode mandar (o dono; o `OPERADOR` com a
    liberação) no atendimento que já se sabe atrasado: o combinado passou, ou a
    fila deslizou (*"Previsto {hora} · combinado {hora}"*) — e some quando a
    reserva já foi consultada."""
    consultadas = atraso.reservas_consultadas(
        {c.agendamento.reserva_id for c in cartoes}
    )
    pode = atraso.pode_consultar(membro)
    novos, avisos = [], []
    for cartao in cartoes:
        agendamento = cartao.agendamento
        consultado = agendamento.reserva_id in consultadas
        esperando = agendamento.status == StatusAgendamento.AGENDADO and fila.no_dia(
            agendamento, momento
        )
        sabido = momento >= agendamento.inicio or cartao.previsto_fila is not None
        novos.append(
            dataclasses.replace(
                cartao,
                atrasado=atraso.atrasado(agendamento, momento),
                consultar=pode and esperando and sabido and not consultado,
                consultado=consultado,
            )
        )
        if atraso.avisa_no_painel(agendamento, consultadas, momento):
            avisos.append(
                atraso.AvisoDeAtraso(
                    agendamento, cartao.recurso, atraso.momento_da_consulta(agendamento)
                )
            )
    return novos, avisos


def _com_chamada(cartoes, dia):
    """*"Concluir e chamar o {próximo}"* (G119 (b)): na folha do atendimento no
    banho, o pet que a conclusão chama. A fila é a MESMA consulta do motor
    (`fila_da_van`, uma por van que tem alguém no banho) e quem decide é a mesma
    regra (`chamado_pela_conclusao`): o botão e a mensagem leem o mesmo estado.
    A van é a do cartão, já no escopo do membro (§16.1); o pet vem do cartão,
    que já o trouxe."""
    pets = {cartao.agendamento.pk: cartao.pet for cartao in cartoes}
    filas = {}
    com_chamada = []
    for cartao in cartoes:
        agendamento = cartao.agendamento
        chamado = None
        if cartao.passo == fila.PASSO_PRONTO and agendamento.van_id is not None:
            if agendamento.van_id not in filas:
                filas[agendamento.van_id] = fila_da_van(agendamento.van_id, dia)
            chamado = chamado_pela_conclusao(filas[agendamento.van_id], agendamento)
        if chamado is None:
            com_chamada.append(cartao)
        else:
            com_chamada.append(
                dataclasses.replace(cartao, chama=pets.get(chamado.pk) or chamado.pet)
            )
    return com_chamada


def _recursos(ativos, cartoes):
    """Os ativos, mais o recurso inativo que ainda tem cartão no dia — a coluna
    não some com o atendimento dentro."""
    recursos = {recurso.pk: recurso for recurso in ativos}
    for cartao in cartoes:
        recursos.setdefault(cartao.recurso.pk, cartao.recurso)
    return [recursos[pk] for pk in sorted(recursos)]


def _pix_das_reservas(membro, agendamentos, momento):
    """O Pix de cada reserva pendente DENTRO do prazo: TODOS os pets dela, inclusive
    o que cai em outro dia ou recurso, e o taxi dog — é o Pix que o tutor deve (D2).
    Fora do prazo não há confirmação nem cancelamento (§3.7.3): sem `pix`, o
    cartão fica só com o selo."""
    reservas = {
        a.reserva_id: a.reserva
        for a in agendamentos
        if a.status == StatusAgendamento.AGUARDANDO_PAGAMENTO
        and pix_no_prazo(a.reserva, momento)
    }
    if not reservas:
        return {}
    por_reserva = defaultdict(list)
    for agendamento in (
        Agendamento.objects.para(membro)
        .filter(reserva_id__in=reservas)
        .exclude(status__in=_FORA_DA_AGENDA)
        .select_related("pet")
        .prefetch_related(
            Prefetch("itens", queryset=ItemAgendamento.objects.order_by("id"))
        )
        .order_by("inicio", "id")
    ):
        por_reserva[agendamento.reserva_id].append(agendamento)
    pix = {}
    for reserva_id, reserva in reservas.items():
        linhas = [
            LinhaDoPix(_rotulo_do_pet(a), a.valor_centavos)
            for a in por_reserva[reserva_id]
        ]
        if reserva.taxi_dog:
            linhas.append(LinhaDoPix("Taxi dog", reserva.taxi_dog_valor_centavos))
        pix[reserva_id] = PixDoCartao(
            reserva_uuid=str(reserva.uuid),
            # A36 (T-033): a conta única do valor do Pix, a mesma das outras portas.
            valor_centavos=valor_do_pix(reserva, por_reserva[reserva_id]),
            expira_em=prazo_do_pix(reserva),
            linhas=linhas,
            pets=[a.pet.nome for a in por_reserva[reserva_id]],
        )
    return pix


def _rotulo_do_pet(agendamento):
    """ "Lulu · banho, tosa na tesoura" (D1)."""
    servicos = ", ".join(item.nome.lower() for item in agendamento.itens.all())
    return f"{agendamento.pet.nome} · {servicos}" if servicos else agendamento.pet.nome


def _previstos(membro, fornecedor, agendamentos):
    """O recurso de ANTES do primeiro remanejo de cada agendamento — o
    *"Previsto"* do *"Previsto: Van 2 · Foi: Van 3"* (F4, F5). Uma consulta para
    os eventos e uma para os recursos, nunca uma por cartão."""
    primeiro = {}
    for evento in (
        AgendamentoEvento.objects.para(membro)
        .filter(
            agendamento__in=[a.pk for a in agendamentos], tipo=TipoEvento.REMANEJADO
        )
        .order_by("criado_em", "id")
        .only("agendamento_id", "dados")
    ):
        primeiro.setdefault(evento.agendamento_id, evento.dados.get("de"))
    if not primeiro:
        return {}
    modelo = Van if fornecedor.tipo == Fornecedor.Tipo.MOVEL else Profissional
    recursos = modelo.objects.para(membro).in_bulk(
        [pk for pk in primeiro.values() if pk]
    )
    return {agendamento_id: recursos.get(pk) for agendamento_id, pk in primeiro.items()}


def _previstos_da_escolha(membro, agendamentos):
    """3.5.5.4, G59 — *"Previsto: Van X · Foi: Van Y"* quando a parada tem van
    escolhida e o atendimento foi em outra (a escolhida estava ocupada na hora
    da reserva, o pet seguiu a van do pet anterior — §10.9 F —, ou o dono
    remanejou). O previsto é a escolhida que nenhum outro atendimento da mesma
    parada usou; se todas foram usadas, todas — *"Van 1 ou Van 2"*. Uma consulta
    para a agenda inteira. Texto (`str`), como o recurso que o cartão mostra."""
    paradas = {
        a.parada_movel_id for a in agendamentos if a.parada_movel_id and a.van_id
    }
    if not paradas:
        return {}
    por_parada = defaultdict(list)
    for escolha in (
        ParadaMovelVan.objects.para(membro)
        .filter(parada_id__in=paradas)
        .select_related("van")
        .order_by("van_id")
    ):
        por_parada[escolha.parada_id].append(escolha.van)
    usadas = defaultdict(set)
    for agendamento in agendamentos:
        usadas[agendamento.parada_movel_id].add(agendamento.van_id)
    previstos = {}
    for agendamento in agendamentos:
        escolhidas = por_parada.get(agendamento.parada_movel_id)
        if not escolhidas or agendamento.van_id in {van.pk for van in escolhidas}:
            continue
        livres = [
            van
            for van in escolhidas
            if van.pk not in usadas[agendamento.parada_movel_id]
        ]
        previstos[agendamento.pk] = " ou ".join(
            van.apelido for van in (livres or escolhidas)
        )
    return previstos


def _cartao(
    agendamento,
    ja_atendidos,
    pix_das_reservas,
    momento,
    previstos,
    com_pedido=frozenset(),
):
    reserva = agendamento.reserva
    pendente = agendamento.status == StatusAgendamento.AGUARDANDO_PAGAMENTO
    if pendente:
        selo, chave = PAGAMENTO_PENDENTE, PAGAMENTO_PENDENTE
    else:
        selo, chave = (
            ROTULO_DA_CONFIRMACAO[agendamento.confirmacao],
            agendamento.confirmacao,
        )
    usuario = reserva.cliente.user
    endereco = (
        f"{reserva.endereco_logradouro}, {reserva.endereco_numero}"
        if reserva.endereco_logradouro
        else ""
    )
    return Cartao(
        agendamento=agendamento,
        recurso=agendamento.van or agendamento.profissional,
        tutor=usuario.primeiro_nome_de_exibicao(),
        telefone=reserva.cliente.telefone,
        servicos=[item.nome for item in agendamento.itens.all()],
        pagamento_pendente=pendente,
        selo=selo,
        chave_do_selo=chave,
        primeira_vez=reserva.cliente_id not in ja_atendidos,
        remarcacao_pedida=reserva.pk in com_pedido,
        endereco=endereco,
        taxi_dog=reserva.taxi_dog_vale,
        pix=pix_das_reservas.get(reserva.pk) if pendente else None,
        status=fila.status_do_atendimento(agendamento),
        passo=fila.proximo_passo(agendamento, momento),
        nao_compareceu=fila.pode_declarar_nao_comparecimento(agendamento, momento),
        prazo_do_cliente=fila.prazo_do_cliente(agendamento),
        previsto=_previsto(agendamento, previstos),
        previsto_fila=_previsto_da_fila(agendamento),
    )


def _previsto_da_fila(agendamento):
    """Só para quem ainda está na fila — o concluído já tem o horário real."""
    na_fila = agendamento.status in (
        StatusAgendamento.AGENDADO,
        StatusAgendamento.EM_ANDAMENTO,
    )
    return (
        agendamento.inicio_previsto
        if na_fila and minutos_de_deslize(agendamento) >= 1
        else None
    )


def _previsto(agendamento, previstos):
    """Só quando o recurso de hoje é outro: remanejar e voltar não deixa rastro na
    tela. A previsão da van escolhida (T-028) já vem como texto, só quando divergiu."""
    previsto = previstos.get(agendamento.pk)
    if isinstance(previsto, str):
        return previsto
    atual_id = agendamento.van_id or agendamento.profissional_id
    return previsto if previsto is not None and previsto.pk != atual_id else None


# ─── a grade ───


def _celulas(recursos, inicio, fim, cartoes_do, livre, *, parada=None, ocupacao=None):
    """Uma célula por recurso para a linha `[inicio, fim)`. No Pet Móvel o cartão é
    da PARADA dele, nunca só do horário: duas paradas no mesmo horário em cidades
    diferentes existem (unicidade por região, §3.5.5.6). `ocupacao` (Pet Shop,
    T-094): a célula do que não é cliente e tira a pessoa do *"Livre"* — a viagem
    do taxi dog e o horário fechado só dela —, ou `None`."""
    celulas = []
    for recurso in recursos:
        if parada is None:
            comeca = next(
                (c for c in cartoes_do[recurso.pk] if inicio <= c.inicio < fim), None
            )
        else:
            comeca = next(
                (
                    c
                    for c in cartoes_do[recurso.pk]
                    if c.agendamento.parada_movel_id == parada.pk
                ),
                None,
            )
        if comeca is not None:
            celulas.append(Celula("cartao", comeca))
        elif any(c.inicio < inicio < c.fim for c in cartoes_do[recurso.pk]):
            celulas.append(Celula("continua"))
        elif ocupacao is not None and (celula := ocupacao(recurso)) is not None:
            celulas.append(celula)
        elif livre(recurso):
            celulas.append(Celula("livre"))
        else:
            celulas.append(Celula("vazio"))
    return celulas


def _por_recurso(cartoes):
    cartoes_do = defaultdict(list)
    for cartao in cartoes:
        cartoes_do[cartao.recurso.pk].append(cartao)
    return cartoes_do


def _grade_fixo(membro, fornecedor, dia, recursos, cartoes, viagens=()):
    """Passos de 30 min da primeira jornada (ou cartão, ou viagem) à última. Uma
    query para as regras do dia e outra para os bloqueios; o resto é Python (§2.3).

    T-094 (S6, S8): na coluna de quem também dirige, a primeira linha que a janela
    da viagem pega é o bloco *"No taxi dog"*, e as seguintes, *"↳ no taxi dog"*. O
    horário fechado SÓ para a pessoa (o *"De quem"* de Horários) é *"Fechado"*,
    com cadeado, dentro da jornada dela; o fechamento da loja inteira segue sem
    célula, como antes."""
    fuso = fuso_parede()
    passo = datetime.timedelta(minutes=MINUTOS_DA_GRADE)
    regras_do = defaultdict(list)  # None = a loja
    for regra in RegraDisponibilidade.objects.para(membro).filter(
        fornecedor=fornecedor, dia_semana=dia.weekday()
    ):
        regras_do[regra.profissional_id].append(
            (
                datetime.datetime.combine(
                    dia, regra.hora_inicio, tzinfo=fuso
                ).astimezone(datetime.UTC),
                datetime.datetime.combine(dia, regra.hora_fim, tzinfo=fuso).astimezone(
                    datetime.UTC
                ),
            )
        )
    janela_inicio = instante_local(dia, datetime.time.min)
    janela_fim = instante_local(dia + datetime.timedelta(days=1), datetime.time.min)
    bloqueios_do = defaultdict(list)  # None = a loja inteira
    for bloqueio in Bloqueio.objects.para(membro).filter(
        fornecedor=fornecedor, inicio__lt=janela_fim, fim__gt=janela_inicio
    ):
        bloqueios_do[bloqueio.profissional_id].append((bloqueio.inicio, bloqueio.fim))
    # *"Fechado"* é o que o dono fechou para a pessoa (*"De quem"*); os de uma pessoa
    # que o *"Só por um período"* cria são a mecânica do horário novo, não um
    # fechamento — como em Próximas semanas, ficam sem célula.
    fechados_do = defaultdict(list)
    for bloqueio in (
        Bloqueio.objects.para(membro)
        .filter(
            fornecedor=fornecedor,
            profissional__isnull=False,
            inicio__lt=janela_fim,
            fim__gt=janela_inicio,
        )
        .exclude(motivo=MOTIVO_DO_PERIODO)
    ):
        fechados_do[bloqueio.profissional_id].append((bloqueio.inicio, bloqueio.fim))

    jornada_do = {
        r.pk: regras_do.get(r.pk) or regras_do.get(None, []) for r in recursos
    }
    limites = [
        i
        for intervalos in jornada_do.values()
        for intervalo in intervalos
        for i in intervalo
    ]
    limites += [c.inicio for c in cartoes] + [c.fim for c in cartoes]
    limites += [v.inicio for v in viagens] + [v.fim for v in viagens]
    if not limites:
        return []
    # A janela da viagem é livre (8h10): a grade abre na linha que a contém, para os
    # passos seguirem em :00 e :30 com a jornada. O fim não precisa: o laço cobre a
    # última linha que `ultimo` pega.
    primeiro = max(inicio_da_linha(min(limites)), janela_inicio)
    ultimo = min(max(limites), janela_fim)
    cartoes_do = _por_recurso(cartoes)
    viagens_do = defaultdict(list)
    for viagem in viagens:
        viagens_do[viagem.recurso.pk].append(viagem)
    mostradas = set()  # a viagem já tem o bloco numa linha de cima

    linhas = []
    inicio = primeiro
    while inicio < ultimo:
        fim = inicio + passo

        def livre(recurso, inicio=inicio, fim=fim):
            dentro = any(
                j_inicio <= inicio and fim <= j_fim
                for j_inicio, j_fim in jornada_do[recurso.pk]
            )
            ocupado = bloqueios_do.get(None, []) + bloqueios_do.get(recurso.pk, [])
            return dentro and not any(
                o_inicio < fim and o_fim > inicio for o_inicio, o_fim in ocupado
            )

        def ocupacao(recurso, inicio=inicio, fim=fim):
            viagem = next(
                (
                    v
                    for v in viagens_do[recurso.pk]
                    if v.inicio < fim and v.fim > inicio
                ),
                None,
            )
            if viagem is not None:
                if viagem.uuid in mostradas:
                    return Celula("no_taxi_dog", viagem=viagem)
                mostradas.add(viagem.uuid)
                return Celula("viagem", viagem=viagem)
            dentro = any(
                j_inicio <= inicio and fim <= j_fim
                for j_inicio, j_fim in jornada_do[recurso.pk]
            )
            fechado = any(
                o_inicio < fim and o_fim > inicio
                for o_inicio, o_fim in fechados_do.get(recurso.pk, [])
            )
            loja_fechada = any(
                o_inicio < fim and o_fim > inicio
                for o_inicio, o_fim in bloqueios_do.get(None, [])
            )
            return (
                Celula("fechado") if dentro and fechado and not loja_fechada else None
            )

        linhas.append(
            Linha(
                inicio,
                _celulas(recursos, inicio, fim, cartoes_do, livre, ocupacao=ocupacao),
            )
        )
        inicio = fim
    return linhas


def _grade_movel(membro, fornecedor, dia, recursos, cartoes):
    """Uma linha por parada do dia — a ativa, e a inativa que ainda tem cartão."""
    minutos = fornecedor.duracao_vaga_minutos or MINUTOS_DA_GRADE
    com_cartao = {c.agendamento.parada_movel_id for c in cartoes}
    paradas = [
        parada
        for parada in ParadaMovel.objects.para(membro)
        .filter(fornecedor=fornecedor, data=dia)
        .select_related("regiao")
        .order_by("horario_inicio", "regiao__nome", "id")
        if parada.ativa or parada.pk in com_cartao
    ]
    cartoes_do = _por_recurso(cartoes)
    linhas, vagas_abertas, cidades = [], 0, []
    grupo = []  # paradas seguidas na mesma cidade, para a faixa

    def fechar_faixa():
        if grupo:
            regiao, primeira, ultima = grupo[0][0], grupo[0][1], grupo[-1][2]
            linhas[len(linhas) - len(grupo)] = dataclasses.replace(
                linhas[len(linhas) - len(grupo)],
                faixa=f"{regiao.nome} · {hora_parede(primeira)} às {hora_parede(ultima)}",
            )
            grupo.clear()

    for parada in paradas:
        inicio, fim = parada.intervalo(minutos)
        ocupadas = sum(1 for c in cartoes if c.agendamento.parada_movel_id == parada.pk)
        sobrando = [max(parada.vagas - ocupadas, 0) if parada.ativa else 0]
        vagas_abertas += sobrando[0]

        def livre(recurso, sobrando=sobrando):
            if sobrando[0] <= 0:
                return False
            sobrando[0] -= 1
            return True

        if grupo and grupo[-1][0] != parada.regiao:
            fechar_faixa()
        if parada.regiao.nome not in cidades:
            cidades.append(parada.regiao.nome)
        linhas.append(
            Linha(
                inicio,
                _celulas(recursos, inicio, fim, cartoes_do, livre, parada=parada),
            )
        )
        grupo.append((parada.regiao, inicio, fim))
    fechar_faixa()
    return linhas, vagas_abertas, cidades
