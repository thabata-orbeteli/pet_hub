"""ParadaMovel e PadraoParadaMovel — §3.5.5, §10.8 D3 (E2.3).

No móvel a vaga É a disponibilidade (3.5.5.1): não há RegraDisponibilidade, e
"não declarou vaga num dia" = "não há agenda nesse dia". A parada declara ONDE
(regiao — cidade no MVP), QUANDO (data + horario_inicio, hora de PAREDE como a
RegraDisponibilidade, §4.3) e QUANTOS (vagas — declarado, não derivado, §4.22).
Nunca a van: ela entra no Agendamento (3.5.5.4).

O teto Σ vagas ≤ vans (3.5.5.6) é soma entre linhas — não cabe em constraint
(§4.19): mora em `agendamentos.services.parada_movel`, com o lock da D3. Aqui
ficam só os CHECKs de uma linha. A validação entre tabelas
(`validar_declaracao_movel` — tipo do fornecedor, duração da vaga, região
coberta) consulta outras linhas e por isso mora no serviço também (§4.1.1,
G39(a), T-018): o serviço e o form do Admin chamam a mesma função.
"""

import datetime

from django.db import models
from django.db.models import Q, Value
from django.db.models.functions import Mod
from django.db.models.lookups import Exact

from fornecedores.models import MINUTOS_DA_GRADE
from nucleo.expressoes import SegundosDoDia
from nucleo.managers import QuerySetComDono, QuerySetComFornecedorComoDono
from nucleo.models import ModeloBase
from nucleo.tempo import instante_local

from .disponibilidade import DiaSemana


def _na_grade(nome):
    """§3.5.1 — o mesmo CHECK de `regra_disponibilidade_na_grade`: minuto em
    {0, 30} e segundo zero, com fração (ver `SegundosDoDia`)."""
    return models.CheckConstraint(
        condition=Q(Exact(Mod(SegundosDoDia("horario_inicio"), Value(MINUTOS_DA_GRADE * 60)), Value(0))),
        name=nome,
        violation_error_message="Horários caem na grade de 30 minutos (:00 ou :30).",
    )


class PadraoParadaMovel(ModeloBase):
    """§3.5.5.5 — o roteiro semanal: "segunda, São Bernardo, 15h — 3 horários".
    Sexta ocorrência de §4.14: o padrão gera as instâncias (`ParadaMovel`) para o
    horizonte rolante, e O DADO CONTINUA SENDO A VAGA CONCRETA — editar uma
    semana não mexe nas outras. O gerador e o alerta de horizonte curto
    (§4.23.1 caso 4) são `agendamentos.services.horizonte` (T-018). O teto não
    é conferido aqui: é conferido em cada parada gerada, com o lock da D3.
    """

    # CASCADE: declaração, não histórico (como RegraDisponibilidade).
    fornecedor = models.ForeignKey(
        "fornecedores.Fornecedor", on_delete=models.CASCADE, related_name="padroes_parada_movel"
    )
    # PROTECT: região é dado curado (§3.8.2) — não some com roteiro apontando.
    regiao = models.ForeignKey("regioes.Regiao", on_delete=models.PROTECT, related_name="padroes_parada_movel")
    dia_semana = models.PositiveSmallIntegerField(choices=DiaSemana.choices)
    horario_inicio = models.TimeField()
    vagas = models.PositiveSmallIntegerField()
    ativo = models.BooleanField(default=True)

    objects = QuerySetComFornecedorComoDono.as_manager()

    class Meta:
        verbose_name = "padrão de parada do móvel"
        verbose_name_plural = "padrões de parada do móvel"
        constraints = [
            models.CheckConstraint(
                condition=Q(vagas__gt=0),
                name="padrao_parada_movel_vagas_positiva",
                violation_error_message="Abra pelo menos um horário.",
            ),
            _na_grade("padrao_parada_movel_na_grade"),
            # `choices` não é enforçado pelo banco.
            models.CheckConstraint(
                condition=Q(dia_semana__lte=DiaSemana.DOMINGO),
                name="padrao_parada_movel_dia_semana_valido",
            ),
            models.UniqueConstraint(
                fields=["fornecedor", "regiao", "dia_semana", "horario_inicio"],
                name="padrao_parada_movel_unico",
                violation_error_message="Já existe essa linha no roteiro — ajuste as vagas dela.",
            ),
        ]

    def __str__(self):
        return f"{self.regiao} · {self.get_dia_semana_display()} {self.horario_inicio:%H:%M} · {self.vagas} horários"


class ParadaMovel(ModeloBase):
    """§3.5.5 — a vaga concreta: "21/09, São Bernardo, 15h — 3 horários". É a
    agenda do móvel (3.5.5.1). `vagas` é DECLARADO (§4.22): o deslocamento entre
    clientes é invisível ao sistema. O teto Σ vagas ≤ vans ativas (3.5.5.6) e
    "agendamentos ativos ≤ vagas" (D3b) moram no serviço, com lock.

    `data` + `horario_inicio` são hora de PAREDE (§4.3); o intervalo
    [início, início + duracao_vaga) é DERIVADO na hora (§4.5), nunca guardado.
    `ativa=False` é "fechar horário livre" (§3.5.3) — só sem reserva dentro; com
    reserva é fechar o dia (`cancelamentos.md` §5.1), que não é desta etapa.
    """

    fornecedor = models.ForeignKey("fornecedores.Fornecedor", on_delete=models.CASCADE, related_name="paradas_movel")
    regiao = models.ForeignKey("regioes.Regiao", on_delete=models.PROTECT, related_name="paradas_movel")
    data = models.DateField()
    horario_inicio = models.TimeField()
    vagas = models.PositiveSmallIntegerField()
    ativa = models.BooleanField(default=True)
    # SET_NULL: a parada sobrevive à linha do roteiro que a gerou (3.5.5.5 — o
    # dado é a vaga concreta).
    origem_padrao = models.ForeignKey(
        PadraoParadaMovel, on_delete=models.SET_NULL, null=True, blank=True, related_name="paradas"
    )
    # Fechada porque o dono tirou a linha do roteiro — e não à mão (o feriado).
    # A linha que volta reabre só estas (decisão da Thábata, 11/12/2026: abrir e
    # fechar onde atende não é "big deal"). `db_default`: INSERT fora do ORM.
    fechada_pelo_roteiro = models.BooleanField(default=False, db_default=False)
    # G122 (b), T-024 (decisão da Thábata, 11/12/2026): a parada que o dono tirou
    # ou mudou e que só continua aberta porque tem cliente (Pix pendente ou pago).
    # Fica de pé para quem já está, mas SAI DA VENDA na hora, e fecha sozinha
    # quando o último cliente sai (`pedido_remarcacao.fechar_esvaziadas`).
    so_quem_ja_esta = models.BooleanField("só para quem já está", default=False, db_default=False)

    objects = QuerySetComFornecedorComoDono.as_manager()

    class Meta:
        verbose_name = "parada do móvel"
        verbose_name_plural = "paradas do móvel"
        constraints = [
            # Reabrir apaga o marcador: uma parada aberta nunca está "fechada pelo roteiro".
            models.CheckConstraint(
                condition=Q(fechada_pelo_roteiro=False) | Q(ativa=False),
                name="parada_movel_fechada_pelo_roteiro_so_fechada",
            ),
            # A marca é de parada aberta: fechada, já não vende para ninguém.
            models.CheckConstraint(
                condition=Q(so_quem_ja_esta=False) | Q(ativa=True),
                name="parada_movel_so_quem_ja_esta_so_aberta",
            ),
            models.CheckConstraint(
                condition=Q(vagas__gt=0),
                name="parada_movel_vagas_positiva",
                violation_error_message="Abra pelo menos um horário.",
            ),
            _na_grade("parada_movel_na_grade"),
            models.UniqueConstraint(
                fields=["fornecedor", "regiao", "data", "horario_inicio"],
                name="parada_movel_unica",
                violation_error_message="Já existe parada nessa região, dia e horário — ajuste as vagas dela ou reative-a.",
            ),
        ]

    def intervalo(self, duracao_minutos):
        """`[inicio, fim)` em UTC — derivado (§4.5) da hora de parede."""
        inicio = instante_local(self.data, self.horario_inicio)
        return inicio, inicio + datetime.timedelta(minutes=duracao_minutos)

    def __str__(self):
        return f"{self.regiao} · {self.data:%d/%m} {self.horario_inicio:%H:%M} · {self.vagas} horários"


class QuerySetDaVanEscolhida(QuerySetComDono):
    """A escolha é dado do fornecedor da van (§16.1) — a mesma unidade da parada
    e do padrão, conferida no serviço (`parada_movel._conferir_vans`)."""

    campo_empresa = "van__fornecedor__empresa_id"
    campo_fornecedor = "van__fornecedor_id"


class PadraoParadaMovelVan(ModeloBase):
    """§3.5.5.10 — *"Qual van vai? · opcional"* na linha do roteiro. Vazio =
    *"Qualquer van"*. É preferência de rota, não contrato: o gerador do horizonte
    copia para cada parada que a linha cria, e a escolha que não cabe (van em
    outro lugar, van inativa) fica de fora sem parar a geração (§4.23.1 caso 4).
    Nº de linhas ≤ `vagas` e a van do mesmo fornecedor: no serviço."""

    # CASCADE: declaração, como o próprio padrão.
    padrao = models.ForeignKey(PadraoParadaMovel, on_delete=models.CASCADE, related_name="vans_escolhidas")
    # PROTECT: van não se apaga, se desativa (`desativar_van` tira a escolha).
    van = models.ForeignKey("fornecedores.Van", on_delete=models.PROTECT, related_name="padroes_escolhidos")

    objects = QuerySetDaVanEscolhida.as_manager()

    class Meta:
        verbose_name = "van escolhida no roteiro"
        verbose_name_plural = "vans escolhidas no roteiro"
        constraints = [
            models.UniqueConstraint(fields=["padrao", "van"], name="padrao_parada_movel_van_unica"),
        ]

    def __str__(self):
        return f"{self.padrao} · {self.van}"


class ParadaMovelVan(ModeloBase):
    """§3.5.5.10 — a van escolhida numa vaga concreta. É a PREVISÃO; a van que
    foi continua sendo `Agendamento.van` (3.5.5.4), e o painel mostra
    *"Previsto: Van X · Foi: Van Y"* quando divergem (G59). Sem exclusion
    constraint: a sobreposição depende da `duracao_vaga` do fornecedor e do
    horário da parada, que não moram aqui (§4.19) — a trava é
    `parada_movel.conferir_parada`, sob o `FOR UPDATE` do `Fornecedor`."""

    # CASCADE: a parada não se apaga (fecha-se com `ativa=False`); se um dia
    # apagar, a escolha não tem sentido sem ela.
    parada = models.ForeignKey(ParadaMovel, on_delete=models.CASCADE, related_name="vans_escolhidas")
    van = models.ForeignKey("fornecedores.Van", on_delete=models.PROTECT, related_name="paradas_escolhidas")

    objects = QuerySetDaVanEscolhida.as_manager()

    class Meta:
        verbose_name = "van escolhida na vaga"
        verbose_name_plural = "vans escolhidas na vaga"
        constraints = [
            models.UniqueConstraint(fields=["parada", "van"], name="parada_movel_van_unica"),
        ]

    def __str__(self):
        return f"{self.parada} · {self.van}"
