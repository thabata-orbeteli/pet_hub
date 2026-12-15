"""Fechar o dia com clientes — T-035 (`cancelamentos.md` §5.1–§5.3 · `docs/arch/telas.md`
§17.11.17 · `docs/arch/modelagem-dados.md` §3.7 · mock `painel-fechar-relatorio-confiabilidade.html`).

O dono cancela de uma vez os clientes de um dia (ou de um período do dia). Cada
agendamento vai a `CANCELADO` pelo `transicionar` (ator e origem `FORNECEDOR`, o motivo
da lista fechada C7) — o log continua sendo o `AgendamentoEvento`. Estas duas tabelas
guardam o que o log não guarda:

- **`FechamentoAgenda`** — o ato: o período, o motivo e quem fechou, uma linha por toque
  em *"Cancelar e avisar"*. É o *"Seus cancelamentos"* da confiabilidade (§8) e a página
  do fechamento.
- **`ReservaFechada`** — o que ficou para resolver em cada reserva atingida. No MVP o Pix
  vai direto ao pet shop (`architecture.md` §6): quem já pagou escolhe outro horário
  **levando o Pix** (uma reserva nova, já confirmada, sem Pix novo) até `remarcar_ate`,
  ou recebe o valor inteiro de volta **pelo pet shop, pelo Pix, em até 24 horas** —
  decisão da Thábata, 13/12/2026. A reserva que ainda aguardava o Pix é cancelada sem
  nada a devolver (`SEM_PIX`).

**"A devolver" não é estado**: é lido do relógio e do desfecho — pago, não remarcou, sem
devolução registrada, e o tutor recusou ou `remarcar_ate` passou (§4.2, como o pedido de
remarcação "vencido"). Sem worker: o prazo congelado na criação é a âncora (§4.17).
"""

import datetime

from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.db import models
from django.db.models import F, Q

from nucleo.managers import QuerySetComDono, QuerySetComFornecedorComoDono
from nucleo.models import ModeloBase
from nucleo.parametros import parametro
from nucleo.tempo import agora

from .eventos import MotivoCancelamento


class FechamentoAgenda(ModeloBase):
    """Um *"Fechar o dia"*: `[inicio, fim)` em UTC (§4.3), dentro de um dia de parede."""

    # PROTECT: o fechamento é o registro da confiabilidade (§8) — o fornecedor é
    # desativado, nunca apagado.
    fornecedor = models.ForeignKey(
        "fornecedores.Fornecedor", on_delete=models.PROTECT, related_name="fechamentos_de_agenda"
    )
    inicio = models.DateTimeField()
    fim = models.DateTimeField()
    # O dono escolheu "dia todo" (e não um período): é o que a lista diz
    # (*"17/11 · dia todo · 6 pets"*), mesmo quando o começo já passou.
    dia_todo = models.BooleanField()
    motivo = models.CharField(max_length=30, choices=MotivoCancelamento.choices)
    # Obrigatório com `OUTRO` (C7, `cancelamentos.md` §5.2) — o CHECK abaixo.
    motivo_texto = models.CharField(max_length=200, blank=True, default="")
    # PROTECT, como o log: conta se anonimiza, não se apaga (§16.4).
    feito_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="fechamentos_de_agenda"
    )
    # Até quando quem já pagou escolhe outro horário levando o Pix — congelado na
    # criação (`FECHAR_DIA_REMARCAR_HORAS`): o tutor leu *"até qua, 18/11, 9h"* e é
    # isso que vale, mesmo que o parâmetro mude depois (§4.17, como `pix_expira_em`).
    remarcar_ate = models.DateTimeField("remarcar até", editable=False)
    # Em quantas horas o pet shop devolve o Pix — congelado na criação
    # (`FECHAR_DIA_DEVOLUCAO_HORAS`), pela mesma razão: o *"em até 24 horas"* que o
    # tutor leu é a promessa (§4.17). O prazo é contado da recusa ou de `remarcar_ate`.
    devolucao_horas = models.PositiveSmallIntegerField("devolução em até (horas)", editable=False)
    # Pet Shop: os pedaços do período em que ficou cliente (`[{"profissional", "inicio",
    # "fim"}]`, ISO em UTC) — o bloqueio não cabia com ele lá. Fecham quando ele sai, pela
    # mesma rede do `PedidoRemarcacao.fechar_ao_sair` (`fechar_buracos_do_periodo`).
    fechar_ao_sair = models.JSONField(default=list, blank=True, editable=False)

    objects = QuerySetComFornecedorComoDono.as_manager()

    class Meta:
        verbose_name = "fechamento de agenda"
        verbose_name_plural = "fechamentos de agenda"
        constraints = [
            models.CheckConstraint(
                condition=Q(fim__gt=F("inicio")),
                name="fechamento_agenda_fim_depois_inicio",
                violation_error_message="O fim precisa ser depois do início.",
            ),
            # C7 — `OUTRO` sem texto devolveria a lista fechada ao texto livre.
            models.CheckConstraint(
                condition=~Q(motivo=MotivoCancelamento.OUTRO) | ~Q(motivo_texto=""),
                name="fechamento_agenda_outro_com_texto",
                violation_error_message="Escolhendo 'Outro', descreva o motivo.",
            ),
            # `choices` não é enforçado pelo banco — e é o motivo que separa
            # imprevisto de descaso na confiabilidade (§5.2).
            models.CheckConstraint(
                condition=Q(motivo__in=MotivoCancelamento.values),
                name="fechamento_agenda_motivo_valido",
            ),
            models.CheckConstraint(
                condition=Q(remarcar_ate__gt=F("criado_em")),
                name="fechamento_agenda_remarcar_depois_da_criacao",
            ),
            models.CheckConstraint(
                condition=Q(devolucao_horas__gt=0),
                name="fechamento_agenda_devolucao_com_prazo",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.remarcar_ate is None:
            self.remarcar_ate = agora() + datetime.timedelta(hours=parametro("FECHAR_DIA_REMARCAR_HORAS"))
        if self.devolucao_horas is None:
            self.devolucao_horas = parametro("FECHAR_DIA_DEVOLUCAO_HORAS")
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Fechamento {self.inicio:%d/%m %H:%M}–{self.fim:%H:%M} · {self.fornecedor}"


class QuerySetDaReservaFechada(QuerySetComDono):
    """§16.1 — empresa e fornecedor chegam pelo fechamento."""

    campo_empresa = "fechamento__fornecedor__empresa_id"
    campo_fornecedor = "fechamento__fornecedor_id"


class Desfecho(models.TextChoices):
    """Nível de módulo, como `StatusAgendamento`: o `Meta` (classe aninhada) não
    enxerga nome do corpo da classe."""

    # Aguardava o Pix: cancelada sem nada a devolver (`notificacoes.md` §10).
    SEM_PIX = "SEM_PIX", "Não tinha pago"
    # Pagou: pode escolher outro horário levando o Pix até `remarcar_ate`.
    AGUARDANDO = "AGUARDANDO", "Aguardando o cliente"
    REMARCOU = "REMARCOU", "Remarcou levando o Pix"
    # O tutor tocou *"Prefiro a devolução"* antes do prazo.
    DEVOLUCAO_PEDIDA = "DEVOLUCAO_PEDIDA", "Pediu a devolução"


class ReservaFechada(ModeloBase):
    """Uma reserva atingida por um fechamento — o que ainda falta resolver nela."""

    Desfecho = Desfecho

    fechamento = models.ForeignKey(FechamentoAgenda, on_delete=models.PROTECT, related_name="reservas")
    # Uma reserva é fechada uma vez: o fechamento cancela todos os pets dela que
    # ainda não chegaram, e o que chegou não é atingido de novo.
    reserva = models.OneToOneField(
        "agendamentos.Reserva", on_delete=models.PROTECT, related_name="reserva_fechada"
    )
    # Tinha o Pix confirmado (`AGENDADO`) na hora do fechamento.
    pago = models.BooleanField()
    # O valor do Pix da reserva no fechamento (`cancelamento.valor_do_pix`, antes de
    # cancelar) — o número que a tela do dono mostrou e o que o pet shop devolve se o
    # tutor não remarcar (§4.18). Snapshot: a reserva cancelada não tem mais valor vivo.
    # Quem não pagou tem 0 (CHECK): a tela mostra *"Aguardando Pix"*, nunca um número, e
    # uma soma futura sem o filtro de `pago` não conta dinheiro que nunca entrou.
    valor_centavos = models.PositiveIntegerField()
    desfecho = models.CharField(max_length=16, choices=Desfecho.choices)
    # A reserva nova, já confirmada, que levou o Pix desta (`originada_de` aponta de
    # volta). Um-para-um: uma reserva nova herda o Pix de uma só.
    reserva_nova = models.OneToOneField(
        "agendamentos.Reserva",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="pix_herdado_de",
    )
    # Quando o tutor remarcou ou pediu a devolução.
    decidido_em = models.DateTimeField(null=True, blank=True)
    # O dono tocou *"Devolvi o Pix"* — some do cartão da agenda. Sem desfazer, como o
    # *"Recebi o Pix"* (`docs/arch/modelagem-dados.md` §3.7.3).
    devolvido_em = models.DateTimeField(null=True, blank=True)
    devolvido_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="devolucoes_registradas",
    )

    objects = QuerySetDaReservaFechada.as_manager()

    class Meta:
        verbose_name = "reserva fechada"
        verbose_name_plural = "reservas fechadas"
        constraints = [
            models.CheckConstraint(
                condition=Q(desfecho__in=Desfecho.values),
                name="reserva_fechada_desfecho_valido",
            ),
            models.CheckConstraint(
                condition=Q(pago=True) | Q(valor_centavos=0),
                name="reserva_fechada_sem_pix_sem_valor",
                violation_error_message="A reserva que não tinha pago não tem valor a devolver.",
            ),
            # Sem Pix ⇔ nada a resolver: o desfecho de quem não pagou é só um.
            models.CheckConstraint(
                condition=Q(pago=False, desfecho=Desfecho.SEM_PIX) | (Q(pago=True) & ~Q(desfecho=Desfecho.SEM_PIX)),
                name="reserva_fechada_sem_pix_coerente",
                violation_error_message="Só a reserva que não tinha pago fica sem Pix a resolver.",
            ),
            # Remarcou ⇔ existe a reserva nova que levou o Pix.
            models.CheckConstraint(
                condition=Q(desfecho=Desfecho.REMARCOU, reserva_nova__isnull=False)
                | (~Q(desfecho=Desfecho.REMARCOU) & Q(reserva_nova__isnull=True)),
                name="reserva_fechada_remarcou_com_reserva_nova",
                violation_error_message="Remarcar levando o Pix cria a reserva nova; sem ela, não remarcou.",
            ),
            # Decidido tem quando; o que ainda espera, não.
            models.CheckConstraint(
                condition=Q(desfecho__in=[Desfecho.SEM_PIX, Desfecho.AGUARDANDO], decidido_em__isnull=True)
                | Q(desfecho__in=[Desfecho.REMARCOU, Desfecho.DEVOLUCAO_PEDIDA], decidido_em__isnull=False),
                name="reserva_fechada_decisao_coerente",
            ),
            # O dinheiro devolvido nunca convive com o Pix levado para a reserva nova
            # (seria pagar duas vezes ao tutor) nem com reserva que não pagou.
            models.CheckConstraint(
                condition=Q(devolvido_em__isnull=True, devolvido_por__isnull=True)
                | Q(
                    devolvido_em__isnull=False,
                    devolvido_por__isnull=False,
                    pago=True,
                    desfecho__in=[Desfecho.AGUARDANDO, Desfecho.DEVOLUCAO_PEDIDA],
                ),
                name="reserva_fechada_devolucao_coerente",
                violation_error_message="Devolução só de reserva paga que não remarcou.",
            ),
        ]

    @property
    def valor_devolvido_centavos(self):
        """O que o pet shop confirmou no *"Devolvi o Pix"* (T-073: o campo que ele
        corrige) — é o que o tutor lê depois da devolução (`tutor-agendamentos.html`
        M2, 3). Sem a `DevolucaoPix`, o Pix inteiro da reserva."""
        try:
            return self.devolucao_pix.valor_centavos
        except ObjectDoesNotExist:
            return self.valor_centavos

    @property
    def devolucao_horas(self):
        """O *"em até N horas"* que o tutor lê — o do fechamento, congelado."""
        return self.fechamento.devolucao_horas

    def __str__(self):
        return f"{self.reserva} · {self.get_desfecho_display()}"
