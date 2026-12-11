"""Viagem, parada e tentativa de contato do taxi dog — §3.5.4, T-029.

O fornecedor **monta** as viagens (§3.5.4.1: o sistema calcula, não compõe);
aqui ficam só a forma do dado e as travas que não podem falhar:

- **motorista e veículo não estão em duas viagens ao mesmo tempo** — exclusion
  constraints do `docs/arch/concorrencia-agenda.md` §10.2, **NOT DEFERRABLE**: não há
  remanejo de motorista ou veículo no desenho (skill `migration-segura`), e
  adiada a colisão só apareceria no COMMIT;
- **a parada é de um pet**: `agendamento_id`, um por pet. A capacidade conta
  pets (`multiplos-pets.md` §3.2) — é a conta de `services.taxi_dog`;
- **a tentativa de contato** é a prova do G63 (`cancelamentos.md` §4.4) — e a
  evidência da contestação. Por isso é linha própria, uma por ligação: a
  segunda ligação não apaga a primeira.

A exclusion constraint depende de `btree_gist`, que nasce em
`agendamentos/0001_btree_gist` (G34) — mesmo app, a dependência vem pela cadeia.
"""

from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import RangeBoundary, RangeOperators
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q

from nucleo.expressoes import TsTzRange
from nucleo.managers import QuerySetComFornecedorComoDono
from nucleo.models import ModeloBase
from nucleo.tempo import fuso_parede


class SentidoViagem(models.TextChoices):
    IDA = "IDA", "Ida"
    VOLTA = "VOLTA", "Volta"


class ViagemTaxiDog(ModeloBase):
    """§3.5.4 — uma saída do veículo, com um motorista, numa janela.

    `data` é o dia de parede da viagem (o painel do dia filtra por ela); a
    janela é o instante. O `clean` confere que os dois contam o mesmo dia."""

    # PROTECT nos três: a viagem é registro do que aconteceu — quem dirigiu,
    # em que carro — e a prova da busca não realizada (G63) mora nela.
    fornecedor = models.ForeignKey(
        "fornecedores.Fornecedor", on_delete=models.PROTECT, related_name="viagens_taxi_dog"
    )
    veiculo = models.ForeignKey("fornecedores.Veiculo", on_delete=models.PROTECT, related_name="viagens")
    motorista = models.ForeignKey(
        "fornecedores.Profissional", on_delete=models.PROTECT, related_name="viagens_dirigidas"
    )
    data = models.DateField()
    sentido = models.CharField(max_length=5, choices=SentidoViagem.choices)
    janela_inicio = models.DateTimeField()
    janela_fim = models.DateTimeField()
    ordem = models.PositiveSmallIntegerField(default=1)

    objects = QuerySetComFornecedorComoDono.as_manager()

    class Meta:
        verbose_name = "viagem do taxi dog"
        verbose_name_plural = "viagens do taxi dog"
        ordering = ["data", "janela_inicio", "ordem"]
        constraints = [
            # §10.2 — sem WHERE: a viagem não tem estado de cancelada; viagem
            # desfeita é linha apagada pela montagem (T-030), enquanto não tiver
            # parada. NOT DEFERRABLE de propósito (skill migration-segura).
            ExclusionConstraint(
                name="motorista_sem_sobreposicao",
                expressions=[
                    ("motorista", RangeOperators.EQUAL),
                    (TsTzRange("janela_inicio", "janela_fim", RangeBoundary()), RangeOperators.OVERLAPS),
                ],
                violation_error_message="Este motorista já está em outra viagem neste horário.",
            ),
            ExclusionConstraint(
                name="veiculo_sem_sobreposicao",
                expressions=[
                    ("veiculo", RangeOperators.EQUAL),
                    (TsTzRange("janela_inicio", "janela_fim", RangeBoundary()), RangeOperators.OVERLAPS),
                ],
                violation_error_message="Este veículo já está em outra viagem neste horário.",
            ),
            models.CheckConstraint(
                condition=Q(janela_fim__gt=F("janela_inicio")),
                name="viagem_taxi_dog_fim_depois_inicio",
                violation_error_message="O fim da janela vem depois do início.",
            ),
        ]

    def clean(self):
        """O que o banco não enxerga numa linha só: o veículo e o motorista são
        do MESMO fornecedor da viagem (isolamento, `docs/arch/seguranca-lgpd.md`
        §16.1), o motorista é quem DIRIGE (§3.2) e só Pet Shop tem taxi dog."""
        from fornecedores.models import Fornecedor, Profissional

        erros = {}
        if self.fornecedor_id and self.fornecedor.tipo != Fornecedor.Tipo.FIXO:
            erros["fornecedor"] = "Taxi dog é só do Pet Shop."
        if self.veiculo_id and self.veiculo.fornecedor_id != self.fornecedor_id:
            erros["veiculo"] = "O veículo é de outro pet shop."
        if self.motorista_id:
            if self.motorista.fornecedor_id != self.fornecedor_id:
                erros["motorista"] = "O motorista é de outro pet shop."
            elif self.motorista.funcao != Profissional.Funcao.DIRIGE:
                erros["motorista"] = "Só quem dirige pode ser motorista."
        if self.janela_inicio and self.data and self.janela_inicio.astimezone(fuso_parede()).date() != self.data:
            erros["data"] = "A data é o dia em que a janela começa."
        if erros:
            raise ValidationError(erros)

    def __str__(self):
        return f"{self.get_sentido_display()} · {self.data:%d/%m} · {self.veiculo}"


class ParadaTaxiDog(ModeloBase):
    """§3.5.4 — um pet numa viagem. O mesmo agendamento pode aparecer duas
    vezes na mesma viagem: na volta, *"Ninguém em casa"* manda o pet para o
    fim da rota como nova tentativa (`taxi-dog.html` X7). Por isso não há
    `unique (viagem, agendamento)` — e a capacidade conta agendamentos
    distintos, não paradas.

    `chegada_real` e `saida_real` são coluna porque vão ser calculadas em
    massa (§3.7.7); quem marcou fica no log de eventos."""

    viagem = models.ForeignKey(ViagemTaxiDog, on_delete=models.PROTECT, related_name="paradas")
    ordem = models.PositiveSmallIntegerField()
    agendamento = models.ForeignKey(
        "agendamentos.Agendamento", on_delete=models.PROTECT, related_name="paradas_taxi_dog"
    )
    janela_inicio = models.DateTimeField()
    janela_fim = models.DateTimeField()
    chegada_real = models.DateTimeField(null=True, blank=True)
    saida_real = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "parada do taxi dog"
        verbose_name_plural = "paradas do taxi dog"
        ordering = ["viagem", "ordem"]
        constraints = [
            models.CheckConstraint(
                condition=Q(janela_fim__gt=F("janela_inicio")),
                name="parada_taxi_dog_fim_depois_inicio",
                violation_error_message="O fim da janela vem depois do início.",
            ),
            # Saída sem chegada, ou antes dela, é horário real que mente (§3.7.7).
            models.CheckConstraint(
                condition=Q(saida_real__isnull=True)
                | Q(chegada_real__isnull=False, saida_real__gte=F("chegada_real")),
                name="parada_taxi_dog_saida_depois_chegada",
                violation_error_message="A saída vem depois da chegada.",
            ),
        ]

    def clean(self):
        """O pet é de uma reserva COM taxi dog, do mesmo pet shop da viagem."""
        erros = {}
        if self.viagem_id and self.agendamento_id:
            reserva = self.agendamento.reserva
            if reserva.fornecedor_id != self.viagem.fornecedor_id:
                erros["agendamento"] = "O agendamento é de outro pet shop."
            elif not reserva.taxi_dog:
                erros["agendamento"] = "A reserva deste pet não tem taxi dog."
        if erros:
            raise ValidationError(erros)

    def __str__(self):
        return f"Parada {self.ordem} · {self.viagem}"


class ResultadoContato(models.TextChoices):
    """A pergunta do `taxi-dog.html` X5: *"Conseguiu falar?"*."""

    ATENDEU = "ATENDEU", "Conseguiu falar"
    NAO_ATENDEU = "NAO_ATENDEU", "Não atendeu"


class TentativaContato(ModeloBase):
    """G63 — a ligação ao tutor que não desceu: uma das quatro provas da
    busca não realizada (`cancelamentos.md` §4.4) e evidência da contestação.

    Nasce quando o pet shop liga (`ligou_em`); a resposta à *"Conseguiu
    falar?"* chega depois, com o horário dela (`taxi-dog.html` X5: *"A resposta
    fica registrada com o horário"*). Os dois andam juntos — CHECK."""

    parada = models.ForeignKey(ParadaTaxiDog, on_delete=models.PROTECT, related_name="tentativas_contato")
    ligou_em = models.DateTimeField()
    resultado = models.CharField(max_length=11, choices=ResultadoContato.choices, null=True, blank=True)
    resultado_em = models.DateTimeField(null=True, blank=True)
    # Quem registrou — o login da empresa (OPERADOR ou DONO). SET_NULL: a prova
    # sobrevive à conta apagada (`docs/arch/seguranca-lgpd.md` §16).
    registrada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tentativas_contato_registradas",
    )

    class Meta:
        verbose_name = "tentativa de contato"
        verbose_name_plural = "tentativas de contato"
        ordering = ["parada", "ligou_em"]
        constraints = [
            models.CheckConstraint(
                condition=Q(resultado__isnull=True, resultado_em__isnull=True)
                | Q(resultado__isnull=False, resultado_em__isnull=False, resultado_em__gte=F("ligou_em")),
                name="tentativa_contato_resultado_com_horario",
                violation_error_message="A resposta tem horário, e vem depois da ligação.",
            ),
        ]

    def __str__(self):
        return f"Ligação · {self.parada}"
