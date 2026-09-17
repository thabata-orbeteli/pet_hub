"""RegraDisponibilidade e Bloqueio — §3.5.3. ViagemTaxiDog e ParadaTaxiDog
(§3.5.4) entram na sessão do taxi dog; ParadaMovel mora em `parada_movel.py`.

Só existem para fornecedor FIXO — no móvel a `ParadaMovel` faz esse papel
(§3.5.5.1). A regra cruza com `Fornecedor.tipo`, não cabe em CHECK (§4.19):
mora em `agendamentos.services.disponibilidade`.
"""

from django.db import models
from django.db.models import F, Q, Value
from django.db.models.functions import Mod
from django.db.models.lookups import Exact

from nucleo.expressoes import SegundosDoDia
from nucleo.managers import QuerySetComFornecedorComoDono
from nucleo.models import ModeloBase

# §3.5.1 — passo da grade, em segundos. Estrutura da grade, não parâmetro de
# negócio (§4.12): é o mesmo 30 do arredondamento da duração (§3.4.3).
SEGUNDOS_DA_GRADE = 30 * 60


class DiaSemana(models.IntegerChoices):
    """Mesma convenção de `date.weekday()` — o cálculo indexa por ela."""

    SEGUNDA = 0, "Segunda"
    TERCA = 1, "Terça"
    QUARTA = 2, "Quarta"
    QUINTA = 3, "Quinta"
    SEXTA = 4, "Sexta"
    SABADO = 5, "Sábado"
    DOMINGO = 6, "Domingo"


class RegraDisponibilidade(ModeloBase):
    """§3.5.3 — jornada por dia da semana, da loja (`profissional` nulo) ou de
    um profissional. Hora de PAREDE no fuso do projeto (`nucleo.tempo.fuso_parede`),
    não UTC: "abro às 9h" é o que o dono declara, e o cálculo converte no fim
    (§4.3). §10.8 D2: quem tem regra própria no dia usa só a sua; quem não tem
    usa a da loja. No MVP a regra por profissional entra pelo Admin.
    """

    # CASCADE: declaração, não histórico — some com o dono (como AtendimentoRegiao).
    fornecedor = models.ForeignKey(
        "fornecedores.Fornecedor", on_delete=models.CASCADE, related_name="regras_disponibilidade"
    )
    profissional = models.ForeignKey(
        "fornecedores.Profissional",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="regras_disponibilidade",
    )
    dia_semana = models.PositiveSmallIntegerField(choices=DiaSemana.choices)
    hora_inicio = models.TimeField()
    hora_fim = models.TimeField()

    objects = QuerySetComFornecedorComoDono.as_manager()

    class Meta:
        verbose_name = "regra de disponibilidade"
        verbose_name_plural = "regras de disponibilidade"
        constraints = [
            models.CheckConstraint(
                condition=Q(hora_fim__gt=F("hora_inicio")),
                name="regra_disponibilidade_fim_depois_inicio",
                violation_error_message="A hora final precisa ser depois da inicial.",
            ),
            # §3.5.1 — inícios e fins em :00 ou :30, segundo zero (com fração).
            models.CheckConstraint(
                condition=Q(
                    Exact(Mod(SegundosDoDia("hora_inicio"), Value(SEGUNDOS_DA_GRADE)), Value(0)),
                    Exact(Mod(SegundosDoDia("hora_fim"), Value(SEGUNDOS_DA_GRADE)), Value(0)),
                ),
                name="regra_disponibilidade_na_grade",
                violation_error_message="Horários caem na grade de 30 minutos (:00 ou :30).",
            ),
            # `choices` não é enforçado pelo banco.
            models.CheckConstraint(
                condition=Q(dia_semana__lte=DiaSemana.DOMINGO),
                name="regra_disponibilidade_dia_semana_valido",
            ),
        ]

    def __str__(self):
        dono = self.profissional or "loja"
        return f"{dono} · {self.get_dia_semana_display()} {self.hora_inicio:%H:%M}–{self.hora_fim:%H:%M}"


class Bloqueio(ModeloBase):
    """§3.5.3 — ausência pontual, da loja inteira (`profissional` nulo) ou de
    um profissional. Instantes em UTC (§4.3); não precisa cair na grade — o
    cálculo desconta por sobreposição `[)`. Jornada fixa é regra, não bloqueio
    repetido.
    """

    fornecedor = models.ForeignKey("fornecedores.Fornecedor", on_delete=models.CASCADE, related_name="bloqueios")
    profissional = models.ForeignKey(
        "fornecedores.Profissional", on_delete=models.CASCADE, null=True, blank=True, related_name="bloqueios"
    )
    inicio = models.DateTimeField()
    fim = models.DateTimeField()
    motivo = models.CharField(max_length=200, blank=True)

    objects = QuerySetComFornecedorComoDono.as_manager()

    class Meta:
        verbose_name = "bloqueio"
        verbose_name_plural = "bloqueios"
        constraints = [
            models.CheckConstraint(
                condition=Q(fim__gt=F("inicio")),
                name="bloqueio_fim_depois_inicio",
                violation_error_message="O fim precisa ser depois do início.",
            ),
        ]

    def __str__(self):
        dono = self.profissional or "loja"
        return f"{dono} · {self.inicio:%d/%m %H:%M}–{self.fim:%d/%m %H:%M}"
