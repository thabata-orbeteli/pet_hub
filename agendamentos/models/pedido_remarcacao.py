"""PedidoRemarcacao — o dono mudou o horário ou o roteiro e a mudança atinge um
cliente agendado (T-024, `docs/arch/telas.md` §17.11.11, `cancelamentos.md` §5.5,
`notificacoes.md` N13). Decisão da Thábata, 11/12/2026: tabela própria, uma linha
por reserva atingida.

**Não é cancelamento**: o agendamento continua valendo e, sem resposta, o horário
antigo fica de pé. O tutor escolhe uma das 2 sugestões (ou outro horário) ou
cancela com estorno integral — as duas saídas com origem
`MUDANCA_AGENDA_FORNECEDOR` (G61, §3.7.4). As sugestões **não ficam reservadas**:
são guardadas como foram na mensagem, e o horário é conferido de novo no toque.

"Vencido" não é estado: o pedido ABERTO cujo horário já passou não tem mais o que
responder — é lido do horário, nunca gravado (§4.2).
"""

from django.conf import settings
from django.db import models
from django.db.models import Q

from nucleo.managers import QuerySetComDono
from nucleo.models import ModeloBase


class QuerySetDoPedido(QuerySetComDono):
    """§16.1 (T-042): a empresa chega pela reserva."""

    campo_empresa = "reserva__fornecedor__empresa_id"
    campo_fornecedor = "reserva__fornecedor_id"


class PedidoRemarcacao(ModeloBase):
    class Alcance(models.TextChoices):
        PARA_SEMPRE = "PARA_SEMPRE", "Para sempre"
        PERIODO = "PERIODO", "Só por um período"

    class Estado(models.TextChoices):
        ABERTO = "ABERTO", "Aguardando o cliente"
        REMARCADO = "REMARCADO", "Remarcado pelo cliente"
        CANCELADO = "CANCELADO", "Cancelado pelo cliente"
        # O dono desfez a mudança (a linha do roteiro voltou) antes da resposta.
        SEM_EFEITO = "SEM_EFEITO", "Sem efeito: o pet shop desfez a mudança"

    reserva = models.ForeignKey(
        "agendamentos.Reserva", on_delete=models.PROTECT, related_name="pedidos_de_remarcacao"
    )
    # Quem salvou a mudança (o dono). PROTECT, como o log: conta se anonimiza (§16.4).
    pedido_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="pedidos_de_remarcacao"
    )
    alcance = models.CharField(max_length=12, choices=Alcance.choices)
    periodo_de = models.DateField(null=True, blank=True)
    periodo_ate = models.DateField(null=True, blank=True)
    # O que a mensagem disse, para a página repetir: a frase da mudança
    # (*"não atende mais Santo André às segundas, 17h"*) e as sugestões, cada uma
    # `{"inicio": ISO UTC}` (+ `"parada": uuid` no móvel). Foto, não reserva.
    mudanca = models.CharField(max_length=200)
    sugestoes = models.JSONField(default=list, blank=True)
    # O horário combinado que a mudança atingiu (o 1º pet ativo). Se a reserva
    # já não está nele — o tutor remarcou por outro caminho, o dono remanejou —,
    # o pedido não vale mais: senão daria uma remarcação de origem
    # MUDANCA_AGENDA_FORNECEDOR sobre um horário que a mudança não tocou.
    inicio_atingido = models.DateTimeField()
    # "Só por um período" no Pet Shop: os pedaços `{profissional, inicio, fim}`
    # (ISO UTC) que ficaram abertos só por este cliente e fecham quando ele sai.
    fechar_ao_sair = models.JSONField(default=list, blank=True)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.ABERTO)
    respondido_em = models.DateTimeField(null=True, blank=True)

    objects = QuerySetDoPedido.as_manager()

    class Meta:
        verbose_name = "pedido de remarcação"
        verbose_name_plural = "pedidos de remarcação"
        constraints = [
            # Um pedido aberto por reserva: a segunda mudança atualiza o aberto.
            models.UniqueConstraint(
                fields=["reserva"],
                condition=Q(estado="ABERTO"),
                name="pedido_remarcacao_um_aberto_por_reserva",
            ),
            # "Só por um período" sempre tem as duas datas, em ordem; "Para sempre", nenhuma.
            models.CheckConstraint(
                condition=(
                    Q(alcance="PARA_SEMPRE", periodo_de__isnull=True, periodo_ate__isnull=True)
                    | Q(
                        alcance="PERIODO",
                        periodo_de__isnull=False,
                        periodo_ate__isnull=False,
                        periodo_ate__gte=models.F("periodo_de"),
                    )
                ),
                name="pedido_remarcacao_periodo_coerente",
            ),
            # Respondido tem quando; aberto, não.
            models.CheckConstraint(
                condition=(Q(estado="ABERTO", respondido_em__isnull=True) | (~Q(estado="ABERTO") & Q(respondido_em__isnull=False))),
                name="pedido_remarcacao_resposta_coerente",
            ),
        ]

    def __str__(self):
        return f"Pedido de remarcação · {self.get_estado_display()}"
