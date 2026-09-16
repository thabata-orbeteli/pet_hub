# ⚠️ Migrations importam este caminho: `nucleo.expressoes.TsTzRange` e
# `nucleo.expressoes.NumNonNulls` ficam serializados em
# `agendamentos/migrations/*` (e `SegundosDoDia` a partir da 0003). Não
# renomear nem mover o arquivo nem as classes — quebraria toda migration já
# aplicada, em todo ambiente.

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


class SegundosDoDia(models.Func):
    """`EXTRACT(EPOCH FROM hora)` — segundos desde a meia-noite de um `time`,
    COM fração. Sustenta o CHECK `regra_disponibilidade_na_grade` (§3.5.1):
    `MOD(SegundosDoDia, 1800) = 0` é "minuto em {0, 30} e segundo zero" numa
    expressão só — e pega `09:00:00.5`, que o `__second` do Django deixaria
    passar (ele compila com `DATE_TRUNC('second', …)`, truncando a fração).
    """

    template = "EXTRACT(EPOCH FROM %(expressions)s)"
    output_field = models.DecimalField()
