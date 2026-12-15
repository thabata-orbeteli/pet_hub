"""*"Movimentado pelo app"* por fornecedor — T-073 (`docs/arch/telas.md` §17.11.19
item 23 e 23a · `painel-equipe.html` P15, P17, P21, T8).

**Pix confirmado menos devoluções**, com reservas, pets atendidos e ticket médio, em
7 dias, 30 dias e no mês. **Nunca "ganhos"**: é o que passou pelo app, não o que o
pet shop ganhou (a linha da tela diz isso).

As quatro regras (item 23a, Thábata, 13/12/2026):

1. **Devolução é o que o pet shop marcou como devolvido no app.** Sem a marcação,
   nada é descontado — o valor que a escada calcula no cancelamento não conta
   sozinho. Hoje a única marcação que existe é o *"Devolvi o Pix"* do fechamento do
   dia (T-035), que devolve **o valor inteiro** do Pix da reserva fechada
   (`ReservaFechada.valor_centavos`). A marcação com valor digitado, e a do
   cancelamento, do não comparecimento e da contestação aceita, esperam a Dúvida 1
   do PR da T-073 — quando existirem, entram em `_devolvido_por_reserva`, e só ali.
2. **A data que põe o valor no período é a do Pix confirmado** (*"Recebi o Pix"*): a
   transição `AGUARDANDO_PAGAMENTO → AGENDADO` do log (§3.7.5). A devolução desconta
   do período do Pix que ela devolve (a conta é por reserva).
3. **"Reservas" e o ticket médio contam só as reservas com Pix confirmado**; as
   expiradas sem Pix ficam de fora. Ticket médio = movimentado ÷ essas reservas.
4. **"Pets atendidos" são só os `CONCLUIDO`** — das reservas do período.

**O Pix herdado não entra de novo.** A reserva nova que leva o Pix de uma reserva
fechada (T-035) nasce `AGENDADO`, sem a transição do *"Recebi o Pix"*: o dinheiro
já entrou na data do Pix da fechada. O que acontece nela (o pet atendido, uma
devolução se ela for fechada de novo) conta para a reserva que pagou — a raiz da
cadeia `pix_herdado_de`.

**Sem escopo de empresa** — cruza todas, como o resto do back-office. Quem chama é
a view protegida por `exige_superusuario`; nenhuma tela de fornecedor lê daqui
(§16.1, o mesmo lembrete do painel da equipe, T-065).
"""

import dataclasses
import datetime
from collections import defaultdict

from django.db.models import Min

from nucleo.tempo import agora, fuso_parede, instante_local

from ..models import (
    Agendamento,
    AgendamentoEvento,
    Reserva,
    ReservaFechada,
    StatusAgendamento,
    TipoEvento,
)

# O seletor da ficha (P15): a chave da URL → o rótulo. A ordem é a da tela.
PERIODOS = {"7": "7 dias", "30": "30 dias", "mes": "Mês"}
PERIODO_PADRAO = "30"


@dataclasses.dataclass(frozen=True, slots=True)
class Movimentado:
    periodo: str  # a chave de `PERIODOS`
    inicio: datetime.datetime
    fim: datetime.datetime
    pix_centavos: int  # Pix confirmado no período
    devolvido_centavos: int  # o que o pet shop marcou como devolvido, desses Pix
    reservas: int
    pets_atendidos: int

    @property
    def total_centavos(self):
        return self.pix_centavos - self.devolvido_centavos

    @property
    def ticket_medio_centavos(self):
        """Movimentado ÷ reservas, arredondado ao centavo mais próximo (meio sobe).
        Sem reserva, `None` — a tela diz *"Nenhuma reserva confirmada no período."*,
        nunca R$ 0,00 (§17.11.18: zero quer dizer "não aconteceu")."""
        if not self.reservas:
            return None
        return (2 * self.total_centavos + self.reservas) // (2 * self.reservas)

    @property
    def rotulo(self):
        return PERIODOS[self.periodo]


def periodo_da_url(valor):
    """`?movimentado=mes` → `"mes"`. Fora das opções (ou ausente) é o padrão: URL
    editada à mão não vira 500 nem período que a tela não oferece."""
    return valor if valor in PERIODOS else PERIODO_PADRAO


def janela(periodo, momento=None):
    """`[inicio, fim)` em UTC. 7 e 30 dias contam para trás de agora; o mês é o mês
    de PAREDE (§4.3) — do dia 1º, 0h, até agora."""
    momento = momento or agora()
    if periodo == "mes":
        primeiro = momento.astimezone(fuso_parede()).date().replace(day=1)
        return instante_local(primeiro, datetime.time.min), momento
    return momento - datetime.timedelta(days=int(periodo)), momento


def _pix_confirmados_entre(fornecedor, inicio, fim):
    """As reservas cujo *"Recebi o Pix"* caiu em `[inicio, fim)` — a primeira
    transição `AGUARDANDO_PAGAMENTO → AGENDADO` de cada reserva (o *"Recebi o Pix"*
    confirma todos os pets da reserva de uma vez; o `Min` é a defesa contra um log
    com dois)."""
    return set(
        AgendamentoEvento.objects.filter(
            agendamento__reserva__fornecedor=fornecedor,
            tipo=TipoEvento.TRANSICAO,
            de_status=StatusAgendamento.AGUARDANDO_PAGAMENTO,
            para_status=StatusAgendamento.AGENDADO,
        )
        .values("agendamento__reserva_id")
        .annotate(em=Min("criado_em"))
        .filter(em__gte=inicio, em__lt=fim)
        .order_by()
        .values_list("agendamento__reserva_id", flat=True)
    )


def _valor_dos_pix(reserva_ids):
    """`{reserva_id: centavos}` — o que o Pix confirmado pagou: os pets confirmados
    no *"Recebi o Pix"* + o taxi dog da reserva (`cancelamento.valor_do_pix` no
    instante da confirmação: quem já tinha saído antes do Pix não está nele)."""
    confirmados = AgendamentoEvento.objects.filter(
        agendamento__reserva_id__in=reserva_ids,
        tipo=TipoEvento.TRANSICAO,
        de_status=StatusAgendamento.AGUARDANDO_PAGAMENTO,
        para_status=StatusAgendamento.AGENDADO,
    ).values_list("agendamento_id", flat=True)
    valores = defaultdict(int)
    for reserva_id, valor in Agendamento.objects.filter(id__in=confirmados).values_list(
        "reserva_id", "valor_centavos"
    ):
        valores[reserva_id] += valor
    for reserva_id, taxi_dog, taxi_dog_valor in Reserva.objects.filter(id__in=valores).values_list(
        "id", "taxi_dog", "taxi_dog_valor_centavos"
    ):
        if taxi_dog:
            valores[reserva_id] += taxi_dog_valor or 0
    return valores


def _raizes(fornecedor):
    """`{reserva_id: reserva que pagou}` para as reservas que levaram o Pix de uma
    fechada (`ReservaFechada.reserva_nova`) — seguindo a cadeia até a que tem o
    *"Recebi o Pix"*. As outras são a própria raiz."""
    pai = dict(
        ReservaFechada.objects.filter(
            fechamento__fornecedor=fornecedor, reserva_nova__isnull=False
        ).values_list("reserva_nova_id", "reserva_id")
    )

    def raiz(reserva_id):
        vistos = set()
        while reserva_id in pai and reserva_id not in vistos:
            vistos.add(reserva_id)
            reserva_id = pai[reserva_id]
        return reserva_id

    return {reserva_id: raiz(reserva_id) for reserva_id in pai}


def _devolvido_por_reserva(fornecedor, raizes):
    """`{reserva que pagou: centavos devolvidos}` — só o que o pet shop marcou
    (regra 1). Hoje: o *"Devolvi o Pix"* do fechamento do dia, que devolve o valor
    inteiro do Pix da reserva fechada (T-035)."""
    devolvido = defaultdict(int)
    for reserva_id, valor in ReservaFechada.objects.filter(
        fechamento__fornecedor=fornecedor, pago=True, devolvido_em__isnull=False
    ).values_list("reserva_id", "valor_centavos"):
        devolvido[raizes.get(reserva_id, reserva_id)] += valor
    return devolvido


def movimentado(fornecedor, periodo=PERIODO_PADRAO, momento=None):
    """O bloco *"Movimentado pelo app"* da ficha do fornecedor (P15)."""
    inicio, fim = janela(periodo, momento)
    no_periodo = _pix_confirmados_entre(fornecedor, inicio, fim)
    raizes = _raizes(fornecedor)
    devolvido = _devolvido_por_reserva(fornecedor, raizes)

    # Pets atendidos: os CONCLUIDO das reservas do período e das que levaram o Pix
    # delas (o banho feito na reserva nova foi pago pelo Pix da fechada).
    da_familia = no_periodo | {filha for filha, raiz in raizes.items() if raiz in no_periodo}
    pets_atendidos = Agendamento.objects.filter(
        reserva_id__in=da_familia, status=StatusAgendamento.CONCLUIDO
    ).count()

    return Movimentado(
        periodo=periodo,
        inicio=inicio,
        fim=fim,
        pix_centavos=sum(_valor_dos_pix(no_periodo).values()),
        devolvido_centavos=sum(devolvido[reserva_id] for reserva_id in no_periodo),
        reservas=len(no_periodo),
        pets_atendidos=pets_atendidos,
    )
