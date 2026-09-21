"""Reserva, Agendamento, ItemAgendamento — §3.6.

E2.1: só o esqueleto e as travas do banco; E2.3 trouxe `parada_movel`.
Snapshots (porte, preço, condições, buffer), `confirmacao`, `ordem_fila`,
dinheiro e endereço da `Reserva` e o `ItemAgendamento` entram nas sessões
seguintes — cada coluna chega junto com a funcionalidade que a preenche.
"""

from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import RangeBoundary, RangeOperators
from django.db import models
from django.db.models import Deferrable, F, Q, Value
from django.db.models.lookups import Exact, IsNull

from nucleo.expressoes import NumNonNulls, TsTzRange
from nucleo.managers import QuerySetComDono, QuerySetComFornecedorComoDono
from nucleo.models import ModeloBase


class Reserva(ModeloBase):
    """§3.6.2 — o dinheiro e a ida: uma reserva é uma ida a um pet shop só
    (§3.6.4), e agrupa N `Agendamento`, um por pet. O `criada_em` do §3.6.2 é
    o `criado_em` herdado do `ModeloBase`.
    """

    # PROTECT nos dois: a reserva é registro financeiro e permanece (§16.4) —
    # o PerfilCliente é anonimizado, nunca apagado, e o fornecedor é
    # desativado, nunca apagado.
    fornecedor = models.ForeignKey("fornecedores.Fornecedor", on_delete=models.PROTECT, related_name="reservas")
    cliente = models.ForeignKey("contas.PerfilCliente", on_delete=models.PROTECT, related_name="reservas")

    objects = QuerySetComFornecedorComoDono.as_manager()

    class Meta:
        verbose_name = "reserva"
        verbose_name_plural = "reservas"

    def __str__(self):
        return f"Reserva {self.uuid} · {self.fornecedor}"


class StatusAgendamento(models.TextChoices):
    """§3.7.2 — a máquina de estados. `NAO_COMPARECEU` não é `CANCELADO`:
    consequência financeira própria. Nível de módulo, como `Especie` e `Porte`
    em `pets.models`, porque o `Meta` do `Agendamento` (classe aninhada) não
    enxerga nome do corpo da classe — e porque financeiro e notificações vão
    ler daqui."""

    AGUARDANDO_PAGAMENTO = "AGUARDANDO_PAGAMENTO", "Aguardando pagamento"
    AGENDADO = "AGENDADO", "Agendado"
    EM_ANDAMENTO = "EM_ANDAMENTO", "Em andamento"
    CONCLUIDO = "CONCLUIDO", "Concluído"
    CANCELADO = "CANCELADO", "Cancelado"
    EXPIRADO = "EXPIRADO", "Expirado"
    NAO_COMPARECEU = "NAO_COMPARECEU", "Não compareceu"


class Confirmacao(models.TextChoices):
    """§3.7.1 — status e confirmação são campos DIFERENTES: o primeiro diz onde
    o atendimento está, o segundo se o cliente respondeu à régua (M2/M4).

    **A confirmação é termômetro, não portão** — o caso que quebra é comum: o
    cliente não responde e aparece normalmente. Por isso ela não participa de
    nenhuma transição do §3.7.2.

    `NAO_RESPONDEU` é MATERIALIZADO, não derivado. Quem escreve aqui é o motor
    de notificações (E6, §15); a E2.5 só dá o default (§10.10, decisão 5).
    """

    AGUARDANDO = "AGUARDANDO", "Aguardando"
    CONFIRMADO = "CONFIRMADO", "Confirmado"
    NAO_RESPONDEU = "NAO_RESPONDEU", "Não respondeu"


# §10.2 — os três status que OCUPAM o recurso. `AGUARDANDO_PAGAMENTO` entra: é
# o que trava o slot durante os 20 min da janela de pagamento (§10.8 D1). Fonte
# única da condição das duas exclusion constraints e, adiante, do cálculo de
# disponibilidade.
STATUS_ATIVOS = [
    StatusAgendamento.AGUARDANDO_PAGAMENTO,
    StatusAgendamento.AGENDADO,
    StatusAgendamento.EM_ANDAMENTO,
]


class QuerySetDoAgendamento(QuerySetComDono):
    """`Agendamento` só tem `reserva_id` — empresa e fornecedor chegam por
    join, sem `fornecedor_id` denormalizado (mesmo desenho de `PrecoServico`,
    §3.4.8)."""

    campo_empresa = "reserva__fornecedor__empresa_id"
    campo_fornecedor = "reserva__fornecedor_id"


class Agendamento(ModeloBase):
    """§3.6.2 — um por pet. `profissional` e `van` são o mesmo papel em tipos
    diferentes de fornecedor (§3.5.5.4): exatamente um dos dois, garantido
    pelo CHECK `agendamento_um_recurso`.

    `inicio`/`fim` é o COMBINADO — congelado, só muda por ato explícito
    (agendamento e remarcação). A fila escreve `inicio_previsto`/`fim_previsto`
    (§3.6.9); o atraso mede contra `inicio`, e as exclusion constraints valem
    sobre o combinado.
    """

    # PROTECT em todas: histórico financeiro (§16.4) e eixo do relatório de
    # custo por van (§3.9.3) — nada aqui é apagado em produção.
    reserva = models.ForeignKey(Reserva, on_delete=models.PROTECT, related_name="agendamentos")
    pet = models.ForeignKey("pets.Pet", on_delete=models.PROTECT, related_name="agendamentos")
    # NULO em fornecedor MOVEL.
    profissional = models.ForeignKey(
        "fornecedores.Profissional",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="agendamentos",
    )
    # NULO em fornecedor FIXO.
    van = models.ForeignKey(
        "fornecedores.Van",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="agendamentos",
    )
    # NULO em fornecedor FIXO — anda junto com `van` (CHECK agendamento_van_com_parada,
    # §10.2). PROTECT: a parada é a origem do horário reservado; some só com o agendamento.
    parada_movel = models.ForeignKey(
        "agendamentos.ParadaMovel",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="agendamentos",
    )
    inicio = models.DateTimeField()
    fim = models.DateTimeField()
    inicio_previsto = models.DateTimeField(null=True, blank=True)
    fim_previsto = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=StatusAgendamento.choices,
        default=StatusAgendamento.AGUARDANDO_PAGAMENTO,
    )
    # §3.7.1 — nasce AGUARDANDO; quem escreve depois é a E6 (§10.10, decisão 5).
    confirmacao = models.CharField(
        max_length=13,
        choices=Confirmacao.choices,
        default=Confirmacao.AGUARDANDO,
    )

    objects = QuerySetDoAgendamento.as_manager()

    class Meta:
        verbose_name = "agendamento"
        verbose_name_plural = "agendamentos"
        constraints = [
            # §10.2 — índice PARCIAL: só agendamento ativo ocupa recurso.
            # DEFERRABLE INITIALLY DEFERRED porque o recurso é remanejável: a
            # troca de dois profissionais (ou duas vans) passa por um estado
            # intermediário sobreposto dentro da mesma transação. Na CRIAÇÃO o
            # serviço roda `SET CONSTRAINTS ALL IMMEDIATE` (§10.8 D1, §10.9);
            # os nomes são explícitos porque o remanejo (E2.5) e os testes
            # os usam.
            ExclusionConstraint(
                name="profissional_sem_sobreposicao",
                expressions=[
                    ("profissional", RangeOperators.EQUAL),
                    (TsTzRange("inicio", "fim", RangeBoundary()), RangeOperators.OVERLAPS),
                ],
                condition=Q(status__in=STATUS_ATIVOS),
                deferrable=Deferrable.DEFERRED,
            ),
            ExclusionConstraint(
                name="van_sem_sobreposicao",
                expressions=[
                    ("van", RangeOperators.EQUAL),
                    (TsTzRange("inicio", "fim", RangeBoundary()), RangeOperators.OVERLAPS),
                ],
                condition=Q(status__in=STATUS_ATIVOS),
                deferrable=Deferrable.DEFERRED,
            ),
            # §10.8 D1 — fecha o furo do nulo: `WITH =` não compara NULL.
            models.CheckConstraint(
                condition=Exact(NumNonNulls("profissional", "van"), Value(1)),
                name="agendamento_um_recurso",
            ),
            # §10.2 — a parada anda com a van: nula no fixo, preenchida no móvel.
            # Renderiza `(van_id IS NULL) = (parada_movel_id IS NULL)`, literalmente.
            models.CheckConstraint(
                condition=Exact(IsNull(F("van"), True), IsNull(F("parada_movel"), True)),
                name="agendamento_van_com_parada",
                violation_error_message="Agendamento de móvel tem van e parada; de fixo não tem nenhuma das duas.",
            ),
            models.CheckConstraint(
                condition=Q(fim__gt=F("inicio")),
                name="agendamento_fim_depois_inicio",
            ),
        ]

    def __str__(self):
        return f"{self.pet} · {self.inicio:%d/%m %H:%M} ({self.get_status_display()})"
