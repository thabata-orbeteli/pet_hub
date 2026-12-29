"""Contestar o não comparecimento — 24 horas corridas, o admin resolve (T-034).

`cancelamentos.md` §4.2 (item 5), §6.3 · `docs/arch/telas.md` §17.11.16 ·
`marca-identidade.md` §6.3 · `tutor-agendamentos.html` G.

- **A janela** é de `CONTESTACAO_HORAS` horas **corridas** — fim de semana e
  feriado contam, porque há pet shop que abre sábado e domingo (decisão da
  Thábata, 12/12/2026) —, contadas **da declaração**: o
  `AgendamentoEvento` da transição para `NAO_COMPARECEU`, que tem horário e ator
  (§4.2 item 3). Fora dela, o serviço recusa — não só a tela.
- **Uma contestação por pet** (OneToOne): o duplo toque não abre duas.
- **A tela começa pelo total** (§4.20): *"Do total de R$ {total}, R$ {retido}
  ({percentual}%) ficam com o pet shop e o {pet shop} devolve R$ {estorno} pelo
  Pix."* — `ValoresDoNaoComparecimento`. Com o taxi dog na conta, *"Do total de R$
  {total}, com o taxi dog, …"*; o número é o do cartão *"Devolver pelo Pix"* (T-095).
- **Quem resolve é o admin** (Admin, no MVP). O agendamento não muda de status.

O escopo é o tutor (`cliente=`): agendamento de outro tutor é `None`, o 404.
"""

import dataclasses
import datetime
import logging

from django.db import IntegrityError, transaction

from agendamentos.models import (
    Agendamento,
    AgendamentoEvento,
    ContestacaoNaoComparecimento,
    StatusAgendamento,
    TipoEvento,
)
from nucleo.parametros import parametro
from nucleo.tempo import agora
from nucleo.texto import normalizar_quebras

logger = logging.getLogger(__name__)


class ContestacaoInvalida(Exception):
    """O texto vai para a tela como está."""


@dataclasses.dataclass(frozen=True, slots=True)
class ValoresDoNaoComparecimento:
    """O dinheiro do pet declarado ausente, em centavos. O total é o valor do
    pet (os serviços congelados no `Agendamento`) e, quando é esta declaração que
    leva o taxi dog (P6), o taxi dog também — `com_taxi_dog` (T-095, A102; a conta é
    a do cartão, `devolucao_pix.valores_da_declaracao`). O retido arredonda **para
    baixo** — o centavo ímpar fica com o tutor —, e `retido + devolvido == total`."""

    total_centavos: int
    percentual: int
    retido_centavos: int
    devolvido_centavos: int
    com_taxi_dog: bool = False


def percentual_da_declaracao(agendamento):
    """O percentual que a declaração gravou (`dados.retencao_percentual`, desde a
    T-073) — nunca o parâmetro de hoje (§4.17). Declaração anterior, sem o número:
    o parâmetro."""
    if agendamento.pk is not None:
        evento = (
            AgendamentoEvento.objects.filter(
                agendamento=agendamento, tipo=TipoEvento.TRANSICAO, para_status=StatusAgendamento.NAO_COMPARECEU
            )
            .order_by("-criado_em", "-id")
            .first()
        )
        if evento is not None and "retencao_percentual" in (evento.dados or {}):
            return evento.dados["retencao_percentual"]
    return parametro("RETENCAO_NAO_COMPARECEU_PERCENTUAL")


def valores_do_nao_comparecimento(agendamento):
    total = agendamento.valor_centavos
    percentual = percentual_da_declaracao(agendamento)
    retido = total * percentual // 100
    return ValoresDoNaoComparecimento(
        total_centavos=total, percentual=percentual, retido_centavos=retido, devolvido_centavos=total - retido
    )


def declarado_em(agendamento):
    """Quando o pet shop declarou a ausência — o evento da transição. `None` se o
    log não tem a declaração (agendamento posto em `NAO_COMPARECEU` por fora do
    serviço): falha barulhenta no log, e a tela não oferece contestar (§4.23)."""
    evento = (
        AgendamentoEvento.objects.filter(
            agendamento=agendamento, tipo=TipoEvento.TRANSICAO, para_status=StatusAgendamento.NAO_COMPARECEU
        )
        .order_by("-criado_em", "-id")
        .first()
    )
    if evento is None:
        logger.error("Agendamento %s em NAO_COMPARECEU sem o evento da declaração.", agendamento.uuid)
        return None
    return evento.criado_em


def prazo_para_contestar(agendamento):
    momento = declarado_em(agendamento)
    if momento is None:
        return None
    return momento + datetime.timedelta(hours=parametro("CONTESTACAO_HORAS"))


@dataclasses.dataclass(frozen=True, slots=True)
class SituacaoDaContestacao:
    agendamento: Agendamento
    valores: ValoresDoNaoComparecimento
    prazo: datetime.datetime | None
    contestacao: ContestacaoNaoComparecimento | None

    @property
    def no_prazo(self):
        return self.prazo is not None and agora() <= self.prazo

    @property
    def pode_contestar(self):
        return self.contestacao is None and self.no_prazo


def situacao_da_contestacao(cliente, agendamento_uuid):
    """A página *"Não comparecimento"* de UM pet do tutor, ou `None` (404) se o
    agendamento não é dele ou não foi declarado ausente."""
    agendamento = (
        Agendamento.objects.filter(
            reserva__cliente=cliente, uuid=agendamento_uuid, status=StatusAgendamento.NAO_COMPARECEU
        )
        .select_related("pet", "reserva__fornecedor")
        .first()
    )
    if agendamento is None:
        return None
    # A conta do cartão do dono, com o taxi dog quando ele sai com esta declaração:
    # o mesmo número nas duas telas (T-095, A102). Import local: `devolucao_pix`
    # importa daqui.
    from agendamentos.services.devolucao_pix import valores_do_pet_ausente

    return SituacaoDaContestacao(
        agendamento=agendamento,
        valores=valores_do_pet_ausente(agendamento),
        prazo=prazo_para_contestar(agendamento),
        contestacao=ContestacaoNaoComparecimento.objects.filter(agendamento=agendamento).first(),
    )


def contestar(cliente, agendamento_uuid, texto):
    """Abre a contestação. `None` se o agendamento não é do tutor ou não foi
    declarado ausente; `ContestacaoInvalida` com o motivo, para a tela. O prazo
    se confere aqui, no ato — a página pode ter sido aberta dentro dele."""
    situacao = situacao_da_contestacao(cliente, agendamento_uuid)
    if situacao is None:
        return None
    if situacao.contestacao is not None:
        raise ContestacaoInvalida("Você já contestou. A equipe analisa e responde pelo WhatsApp.")
    if not situacao.no_prazo:
        raise ContestacaoInvalida("O prazo para contestar já terminou.")
    texto = normalizar_quebras(texto or "")
    if not texto:
        raise ContestacaoInvalida("Conte o que houve.")
    teto = parametro("CONTESTACAO_TEXTO_MAX_CARACTERES")
    if len(texto) > teto:
        raise ContestacaoInvalida(f"O texto pode ter até {teto} caracteres.")
    try:
        with transaction.atomic():
            return ContestacaoNaoComparecimento.objects.create(agendamento=situacao.agendamento, texto=texto)
    except IntegrityError:
        raise ContestacaoInvalida("Você já contestou. A equipe analisa e responde pelo WhatsApp.") from None


def decidir(contestacao_id, estado, *, decidida_por, resposta=""):
    """A equipe aceita ou recusa (§6.3) — no MVP, pelo Admin. Decide uma vez só:
    a linha é travada e a contestação já decidida fica como está (`False`).
    O agendamento não muda de status, e a devolução é do pet shop, pelo Pix."""
    if estado not in (ContestacaoNaoComparecimento.Estado.ACEITA, ContestacaoNaoComparecimento.Estado.RECUSADA):
        raise ValueError(f"Decisão inválida: {estado!r}.")
    with transaction.atomic():
        contestacao = ContestacaoNaoComparecimento.objects.select_for_update().get(pk=contestacao_id)
        if contestacao.estado != ContestacaoNaoComparecimento.Estado.ABERTA:
            return False
        contestacao.estado = estado
        contestacao.decidida_em = agora()
        contestacao.decidida_por = decidida_por
        contestacao.resposta = resposta
        contestacao.save(update_fields=["estado", "decidida_em", "decidida_por", "resposta", "atualizado_em"])
    return True
