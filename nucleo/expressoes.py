from django.contrib.postgres.fields import DateTimeRangeField
from django.db import models


class TsTzRange(models.Func):
    """`tstzrange(inicio, fim, '[)')` — a faixa do agendamento como o Postgres
    a enxerga. É o mesmo Func do exemplo de `ExclusionConstraint` na
    documentação do Django; mora aqui, e não junto do `Agendamento`, porque as
    quatro constraints do §10.2 usam (profissional, van, motorista, veículo) e
    porque a migration importa este caminho — ele precisa ser estável.
    """

    function = "tstzrange"
    output_field = DateTimeRangeField()


class NumNonNulls(models.Func):
    """`num_nonnulls(a, b, …)` — quantos argumentos não são nulos. É o que
    expressa "exatamente um recurso" no CHECK `agendamento_um_recurso`
    (§10.2, §10.8 D1): `profissional_id WITH =` não compara nulo com nada, e
    sem o CHECK um agendamento sem recurso escaparia da trava.
    """

    function = "num_nonnulls"
    output_field = models.IntegerField()
