"""Meus agendamentos — a leitura do tutor (T-016, `docs/arch/telas.md` §17.11.16).

Só leitura: lista (próximos × anteriores) e detalhe. Cancelar e remarcar moram
em `cancelamento` e `remarcacao` (T-033); avaliar, em `avaliacao` (T-034).

**O escopo é o tutor, não o `Membro`.** Quem consulta é o fluxo do cliente, sem
`.para(membro)` (§16.1 é sobre dado de fornecedor): toda consulta daqui amarra
em `cliente=`, e reserva de outro tutor é a mesma coisa que reserva que não
existe — `None`, que a view transforma em 404.

Próximos × anteriores é **pela data** (a data local do primeiro atendimento),
não pelo instante: a reserva cancelada — de quem quer que seja, inclusive a
expirada sem Pix — fica em "Próximos" com o selo "Cancelada" **até a data
passar** (§17.11.16), e a regra vale igual para todos os status, para não haver
dois comportamentos.
"""

import dataclasses
import datetime

from django.db.models import Min, Prefetch

from agendamentos.models import Agendamento, PedidoRemarcacao, Reserva, ReservaFechada, StatusAgendamento
from agendamentos.services.agenda_do_dia import pix_no_prazo
from agendamentos.services.cancelamento import valor_do_pix
from agendamentos.services.fechamento import ainda_pode_remarcar
from nucleo.parametros import parametro
from nucleo.tempo import agora, fuso_parede, hoje_parede, instante_local
from regioes.models import Regiao

# Os status que ainda dá para cancelar — o aviso "sem custo até" só faz sentido
# neles. `EM_ANDAMENTO` em diante o atendimento já começou.
_CANCELAVEIS = frozenset({StatusAgendamento.AGUARDANDO_PAGAMENTO, StatusAgendamento.AGENDADO})
_ENCERRADOS_SEM_ATENDIMENTO = frozenset({StatusAgendamento.CANCELADO, StatusAgendamento.EXPIRADO})

# O selo do tutor (`marca-identidade.md` §6.2, `tutor-agendamentos.html` A, B, K, La).
# Vocabulário do TUTOR, não o do painel: "Confirmado" aqui é o Pix confirmado
# (status `AGENDADO`), não a resposta à régua — essa é a "confirmação" da agenda
# do dia (§7.2), outro campo (§3.7.1).
CANCELADA = "CANCELADA"
SELO_DO_TUTOR = {
    StatusAgendamento.AGUARDANDO_PAGAMENTO: "Aguardando Pix",
    StatusAgendamento.AGENDADO: "Confirmado",
    StatusAgendamento.EM_ANDAMENTO: StatusAgendamento.EM_ANDAMENTO.label,
    StatusAgendamento.CONCLUIDO: StatusAgendamento.CONCLUIDO.label,
    StatusAgendamento.NAO_COMPARECEU: StatusAgendamento.NAO_COMPARECEU.label,
    StatusAgendamento.CANCELADO: "Cancelada",
    StatusAgendamento.EXPIRADO: "Cancelada",
    CANCELADA: "Cancelada",
}

# Qual status dá o selo da RESERVA quando os pets divergem: o que ainda pede
# alguma coisa do tutor vem primeiro. Cancelado e expirado ficam de fora — só
# dão o selo quando são todos (a reserva inteira foi cancelada).
_PRIORIDADE_DO_SELO = (
    StatusAgendamento.AGUARDANDO_PAGAMENTO,
    StatusAgendamento.EM_ANDAMENTO,
    StatusAgendamento.AGENDADO,
    StatusAgendamento.CONCLUIDO,
    StatusAgendamento.NAO_COMPARECEU,
)


@dataclasses.dataclass(frozen=True, slots=True)
class PetDaReserva:
    agendamento: Agendamento
    em_seguida: bool  # começa depois do primeiro pet da reserva ("Lulu · em seguida")
    selo: str | None  # só quando diverge do selo da reserva


@dataclasses.dataclass(frozen=True, slots=True)
class ReservaDoTutor:
    reserva: Reserva
    pets: tuple[PetDaReserva, ...]
    inicio: datetime.datetime  # o primeiro atendimento combinado (§4.17), UTC
    data: datetime.date  # a data local dele — a régua de próximos × anteriores
    situacao: str  # chave de SELO_DO_TUTOR
    expirada: bool  # todos os pets EXPIRADO — "Reserva expirada" (`marca-identidade.md` §6.2)
    prazo_sem_custo: datetime.datetime | None  # "Você pode cancelar sem custo até …"
    total_centavos: int | None  # "Total da reserva"; None na reserva cancelada (`tutor-agendamentos.html` K)
    # T-024 — o pedido de remarcação que ainda espera resposta (selo "Remarcação
    # pedida" e "Escolher outro horário", `tutor-agendamentos.html` A), ou None.
    pedido_de_remarcacao: object = None
    # T-035 — a `ReservaFechada` quando o pet shop fechou o dia desta reserva: o texto da
    # reserva cancelada sai dela (nunca *"o pet shop não recebeu o Pix"*), e o tutor que
    # pagou escolhe outro horário levando o Pix ou pede a devolução.
    fechada: object = None
    # Pagou, ainda não decidiu e o prazo de remarcar não passou: o botão *"Escolher
    # outro horário"* (levando o Pix) aparece.
    remarcar_levando_o_pix: bool = False
    # T-093 — o primeiro atendimento da reserva que levou o Pix (`REMARCOU`): o horário
    # novo entra na frase do detalhe (`tutor-agendamentos.html` M2, 4).
    horario_novo: datetime.datetime | None = None

    @property
    def selo(self):
        return SELO_DO_TUTOR[self.situacao]

    @property
    def animais(self):
        """Os `Pet` da reserva, na ordem dos atendimentos — "Thor e Lulu"."""
        return [p.agendamento.pet for p in self.pets]

    @property
    def data_nova(self):
        """A data local do horário novo — "quinta, 19/11" (M2, 4)."""
        return self.horario_novo.astimezone(fuso_parede()).date() if self.horario_novo else None

    @property
    def cancelada(self):
        return self.situacao == CANCELADA

    @property
    def cidade(self):
        """A cidade do endereço do atendimento — a região do snapshot sobe ao pai
        quando é bairro. `None` sem endereço (Pet Shop sem taxi dog)."""
        regiao = self.reserva.endereco_regiao
        if regiao is not None and regiao.tipo == Regiao.Tipo.BAIRRO and regiao.pai is not None:
            regiao = regiao.pai
        return regiao.nome if regiao is not None else None


def _consulta(cliente):
    """As reservas do tutor com o que a tela lê, sem N+1: fornecedor, região do
    endereço (e a cidade dela), e os agendamentos com pet e itens. Reserva sem
    agendamento nenhum não é algo que o tutor tenha marcado — fica de fora."""
    agendamentos = Agendamento.objects.select_related("pet").prefetch_related("itens").order_by("inicio", "id")
    return (
        Reserva.objects.filter(cliente=cliente)
        .annotate(primeiro_inicio=Min("agendamentos__inicio"))
        .filter(primeiro_inicio__isnull=False)
        .select_related(
            "fornecedor",
            "endereco_regiao__pai",
            "reserva_fechada__fechamento",
            "reserva_fechada__reserva_nova",
            "reserva_fechada__devolucao_pix",
        )
        .prefetch_related(
            Prefetch("agendamentos", queryset=agendamentos),
            Prefetch(
                "reserva_fechada__reserva_nova__agendamentos",
                queryset=Agendamento.objects.order_by("inicio", "id"),
                to_attr="agendamentos_novos",
            ),
            Prefetch(
                "pedidos_de_remarcacao",
                queryset=PedidoRemarcacao.objects.filter(estado=PedidoRemarcacao.Estado.ABERTO),
                to_attr="pedidos_abertos",
            ),
        )
    )


def reservas_do_tutor(cliente, *, anteriores=False):
    """Próximos (data de hoje em diante, do mais perto ao mais longe) ou
    anteriores (antes de hoje, do mais recente ao mais antigo)."""
    comeco_de_hoje = instante_local(hoje_parede(), datetime.time(0))
    consulta = _consulta(cliente)
    if anteriores:
        consulta = consulta.filter(primeiro_inicio__lt=comeco_de_hoje).order_by("-primeiro_inicio", "-id")
    else:
        consulta = consulta.filter(primeiro_inicio__gte=comeco_de_hoje).order_by("primeiro_inicio", "id")
    return [_montar(reserva) for reserva in consulta]


def reserva_do_tutor(cliente, reserva_uuid):
    """O detalhe de UMA reserva — `None` se ela não existe, não tem agendamento
    ou é de outro tutor: os três são a mesma resposta (§16.1)."""
    reserva = _consulta(cliente).filter(uuid=reserva_uuid).first()
    return _montar(reserva) if reserva is not None else None


def _status_visto(agendamento, reserva, momento):
    """O status que o tutor lê. Pix vencido ainda em `AGUARDANDO_PAGAMENTO` já é
    *"Reserva expirada"*, pelo relógio, sem esperar a varredura (T-067, A25;
    decisão da Thábata, 11/12/2026): é o que ele leria um minuto depois, e a
    chave Pix não aparece com o prazo vencido (§4.18). O banco não muda aqui —
    quem leva a `EXPIRADO` é o motor (`expiracao_pix`)."""
    if agendamento.status == StatusAgendamento.AGUARDANDO_PAGAMENTO and not pix_no_prazo(reserva, momento):
        return StatusAgendamento.EXPIRADO
    return agendamento.status


def _situacao(status_por_agendamento):
    status = set(status_por_agendamento)
    if status <= _ENCERRADOS_SEM_ATENDIMENTO:
        return CANCELADA
    return next(s for s in _PRIORIDADE_DO_SELO if s in status)


def prazo_sem_custo(agendamentos):
    """O fim do cancelamento sem custo: o primeiro atendimento ainda cancelável
    menos `CANCELAMENTO_SEM_CUSTO_HORAS` (`cancelamentos.md` §3), medido contra o
    COMBINADO (§4.17). `None` quando nada é cancelável ou o prazo já passou — a
    tela não promete o que não vale mais (§4.18)."""
    inicios = [a.inicio for a in agendamentos if a.status in _CANCELAVEIS]
    if not inicios:
        return None
    prazo = min(inicios) - datetime.timedelta(hours=parametro("CANCELAMENTO_SEM_CUSTO_HORAS"))
    return prazo if prazo > agora() else None


def _montar(reserva):
    agendamentos = list(reserva.agendamentos.all())
    momento = agora()
    vistos = [(a, _status_visto(a, reserva, momento)) for a in agendamentos]
    situacao = _situacao(status for _, status in vistos)
    # O horário do cartão é o do primeiro pet que ainda vale; o cancelado só manda
    # quando a reserva inteira foi cancelada ("era entre …"). A data é a mesma —
    # os pets de uma reserva são contíguos (`multiplos-pets.md` §3.3).
    valendo = [a for a, status in vistos if status not in _ENCERRADOS_SEM_ATENDIMENTO]
    inicio = (valendo or agendamentos)[0].inicio
    selo_da_reserva = SELO_DO_TUTOR[situacao]
    pets = tuple(
        PetDaReserva(
            agendamento=a,
            em_seguida=a.inicio > inicio,
            selo=None if SELO_DO_TUTOR[status] == selo_da_reserva else SELO_DO_TUTOR[status],
        )
        for a, status in vistos
    )
    fechada = _fechada(reserva)
    total = None
    if situacao != CANCELADA:
        # A36 (T-033): a conta única do valor do Pix — o pet cancelado sai do total.
        total = valor_do_pix(reserva, agendamentos)
    return ReservaDoTutor(
        reserva=reserva,
        pets=pets,
        inicio=inicio,
        data=inicio.astimezone(fuso_parede()).date(),
        situacao=situacao,
        expirada=all(status == StatusAgendamento.EXPIRADO for _, status in vistos),
        # O Pix vencido já não é cancelável para o tutor (expirou pelo relógio).
        prazo_sem_custo=prazo_sem_custo([a for a, status in vistos if status == a.status]),
        total_centavos=total,
        # Aberto e ainda antes do horário: depois dele, não há o que responder.
        pedido_de_remarcacao=next(
            (p for p in getattr(reserva, "pedidos_abertos", []) if valendo and inicio > momento), None
        ),
        fechada=fechada,
        remarcar_levando_o_pix=fechada is not None and ainda_pode_remarcar(fechada, momento),
        horario_novo=_horario_novo(fechada),
    )


def _horario_novo(fechada):
    if fechada is None or fechada.reserva_nova is None:
        return None
    novos = getattr(fechada.reserva_nova, "agendamentos_novos", None)
    if novos is None:  # sem o prefetch (a reserva veio de outra consulta)
        novos = list(fechada.reserva_nova.agendamentos.order_by("inicio", "id"))
    return novos[0].inicio if novos else None


def _fechada(reserva):
    try:
        return reserva.reserva_fechada  # já veio no `select_related`
    except ReservaFechada.DoesNotExist:
        return None
