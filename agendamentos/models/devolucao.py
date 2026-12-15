"""*"Devolvi o Pix"* com o valor que o dono confirmou — T-073 (`docs/arch/telas.md`
§17.11.19 item 23a · `architecture.md` G143 · `agenda-do-dia.html` V1–V8 · Dúvida 1 do
PR #183, fechada pela Thábata em 15/12/2026).

No MVP o Pix vai direto ao pet shop (`architecture.md` §6), e quem devolve é ele, pelo
banco. O app só **registra** que devolveu, e quanto — é o que o *"Movimentado pelo app"*
desconta (regra 1 do item 23a: sem a marcação, nada é descontado).

**A linha "a devolver" não é tabela**: é lida do log e do relógio
(`services.devolucao_pix`), como o *"a devolver"* da `ReservaFechada`. Esta tabela
guarda só o que o log não guarda: **o toque do dono**, com o valor digitado (de R$ 0,01
até o que resta do Pix) e a foto do valor que a escada calculou na hora.

**Uma linha por motivo e por fato** — o que a referência aponta:

| motivo | referência | o fato |
|---|---|---|
| `CANCELAMENTO` | `evento` | o primeiro evento do toque que cancelou (vários pets no mesmo toque = uma linha) |
| `FECHAMENTO` | `reserva_fechada` | o *"Fechar o dia"* (T-035) |
| `NAO_COMPARECIMENTO` | `evento` | a declaração (a transição para `NAO_COMPARECEU`), por pet |
| `CONTESTACAO_ACEITA` | `contestacao` | a contestação aceita pelo admin (T-034), por pet |

As três referências são únicas: o duplo toque não grava duas devoluções do mesmo fato.

**A soma das devoluções do mesmo Pix não passa do total dele** — invariante de dinheiro,
por isso também no banco (§4.19): o trigger da migration `0027` trava a reserva que
recebeu o Pix (`pix_de`) e soma. `pix_de` é a reserva do *"Recebi o Pix"*: a reserva
nova que levou o Pix de uma fechada (`ReservaFechada.reserva_nova`) devolve do Pix da
original — a raiz da cadeia, a mesma do movimentado.

Append-only (`ModeloImutavel`): devolução registrada não se desfaz, como o *"Recebi o
Pix"* (`docs/arch/modelagem-dados.md` §3.7.3).
"""

from django.conf import settings
from django.db import models
from django.db.models import Q

from nucleo.managers import QuerySetComDono
from nucleo.models import ModeloImutavel


class QuerySetDaDevolucaoPix(QuerySetComDono):
    """§16.1 — empresa e fornecedor chegam pela reserva."""

    campo_empresa = "reserva__fornecedor__empresa_id"
    campo_fornecedor = "reserva__fornecedor_id"


class MotivoDevolucao(models.TextChoices):
    CANCELAMENTO = "CANCELAMENTO", "Cancelamento"
    FECHAMENTO = "FECHAMENTO", "Fechar o dia"
    NAO_COMPARECIMENTO = "NAO_COMPARECIMENTO", "Não comparecimento"
    CONTESTACAO_ACEITA = "CONTESTACAO_ACEITA", "Contestação aceita"


class DevolucaoPix(ModeloImutavel):
    """O *"Devolvi o Pix"* de uma linha do cartão — quem, quando e quanto."""

    Motivo = MotivoDevolucao

    # A reserva da linha (onde o fato aconteceu) — o escopo do dono (§16.1).
    reserva = models.ForeignKey("agendamentos.Reserva", on_delete=models.PROTECT, related_name="devolucoes_pix")
    # A reserva que recebeu o Pix (`pix_confirmado_centavos`): a própria, ou a raiz da
    # cadeia do Pix herdado. É sobre ela que a soma ≤ total vale.
    pix_de = models.ForeignKey(
        "agendamentos.Reserva", on_delete=models.PROTECT, related_name="devolucoes_do_pix", verbose_name="Pix de"
    )
    motivo = models.CharField(max_length=20, choices=MotivoDevolucao.choices)
    evento = models.OneToOneField(
        "agendamentos.AgendamentoEvento",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="devolucao_pix",
    )
    reserva_fechada = models.OneToOneField(
        "agendamentos.ReservaFechada",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="devolucao_pix",
    )
    contestacao = models.OneToOneField(
        "agendamentos.ContestacaoNaoComparecimento",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="devolucao_pix",
    )
    # O que o dono confirmou ter devolvido — é o que o movimentado desconta.
    valor_centavos = models.PositiveIntegerField("valor devolvido (centavos)")
    # Foto do valor que a escada calculou e que veio preenchido no campo (§4.17): o
    # "eram R$ X" da linha devolvida (V4), mesmo que o parâmetro mude depois.
    valor_calculado_centavos = models.PositiveIntegerField("valor calculado (centavos)")
    devolvido_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="devolucoes_pix_registradas"
    )

    objects = QuerySetDaDevolucaoPix.as_manager()

    class Meta:
        verbose_name = "devolução do Pix"
        verbose_name_plural = "devoluções do Pix"
        indexes = [models.Index(fields=["pix_de"], name="devolucao_pix_por_pix")]
        constraints = [
            models.CheckConstraint(condition=Q(motivo__in=MotivoDevolucao.values), name="devolucao_pix_motivo_valido"),
            # De R$ 0,01 até o total: o zero não é devolução (V3, "Digite o valor que
            # você devolveu"); o teto é o trigger da soma.
            models.CheckConstraint(
                condition=Q(valor_centavos__gt=0),
                name="devolucao_pix_valor_positivo",
                violation_error_message="Digite o valor que você devolveu.",
            ),
            # Cada motivo aponta para o seu fato, e só para ele.
            models.CheckConstraint(
                condition=Q(
                    motivo__in=[MotivoDevolucao.CANCELAMENTO, MotivoDevolucao.NAO_COMPARECIMENTO],
                    evento__isnull=False,
                    reserva_fechada__isnull=True,
                    contestacao__isnull=True,
                )
                | Q(
                    motivo=MotivoDevolucao.FECHAMENTO,
                    evento__isnull=True,
                    reserva_fechada__isnull=False,
                    contestacao__isnull=True,
                )
                | Q(
                    motivo=MotivoDevolucao.CONTESTACAO_ACEITA,
                    evento__isnull=True,
                    reserva_fechada__isnull=True,
                    contestacao__isnull=False,
                ),
                name="devolucao_pix_referencia_do_motivo",
                violation_error_message="A devolução aponta para o fato do seu motivo, e só para ele.",
            ),
        ]

    def __str__(self):
        return f"{self.get_motivo_display()} · {self.valor_centavos} centavos · {self.reserva}"
