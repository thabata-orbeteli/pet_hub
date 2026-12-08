"""ParadaMovel e PadraoParadaMovel — §3.5.5, §10.8 D3 (E2.3).

No móvel a vaga É a disponibilidade (3.5.5.1): não há RegraDisponibilidade, e
"não declarou vaga num dia" = "não há agenda nesse dia". A parada declara ONDE
(regiao — cidade no MVP), QUANDO (data + horario_inicio, hora de PAREDE como a
RegraDisponibilidade, §4.3) e QUANTOS (vagas — declarado, não derivado, §4.22).
Nunca a van: ela entra no Agendamento (3.5.5.4).

O teto Σ vagas ≤ vans (3.5.5.6) é soma entre linhas — não cabe em constraint
(§4.19): mora em `agendamentos.services.parada_movel`, com o lock da D3. Aqui
ficam os CHECKs de uma linha só e a validação entre tabelas no `clean()`, que o
serviço dispara via `full_clean()` e o ModelForm do Admin sozinho.
"""

import datetime

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q, Value
from django.db.models.functions import Mod
from django.db.models.lookups import Exact

from fornecedores.models import MINUTOS_DA_GRADE, AtendimentoRegiao, Fornecedor
from nucleo.expressoes import SegundosDoDia
from nucleo.managers import QuerySetComFornecedorComoDono
from nucleo.models import ModeloBase
from nucleo.tempo import instante_local
from regioes.models import Regiao

from .disponibilidade import DiaSemana


def _declarou_a_cidade(fornecedor, cidade):
    """T-082 — a cidade inteira ou algum bairro ATIVO dela na área
    (`AtendimentoRegiao` ATENDIMENTO_MOVEL). A vaga continua por cidade (§3.8.3).
    Diferente do primeiro corte da busca (`busca.cobre_a_cidade`), a linha na
    própria cidade não olha `ativa` — é o comportamento de antes da T-082, e a
    busca nem roda em cidade inativa."""
    return AtendimentoRegiao.objects.filter(
        Q(regiao=cidade) | Q(regiao__pai=cidade, regiao__ativa=True),
        fornecedor=fornecedor,
        tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL,
    ).exists()


def validar_declaracao_movel(fornecedor, regiao):
    """Comum à parada e ao padrão: só fornecedor MOVEL, com `duracao_vaga_minutos`
    (o teto precisa dela, 3.5.5.6), e a região é uma CIDADE declarada em
    `AtendimentoRegiao` ATENDIMENTO_MOVEL — inteira ou por algum bairro ativo dela
    (T-082) —: cobertura vem antes da agenda (3.5.5.8). Regra entre tabelas: não
    cabe em CHECK (§4.19). Erros por campo, para o Admin devolver no lugar certo."""
    if fornecedor.tipo != Fornecedor.Tipo.MOVEL:
        raise ValidationError(
            {
                "fornecedor": "Parada e roteiro só existem em fornecedor móvel — "
                "no fixo a agenda é a regra de disponibilidade (§3.5.5.1)."
            }
        )
    erros = {}
    if fornecedor.duracao_vaga_minutos is None:
        erros["fornecedor"] = (
            "Informe a duração da vaga do fornecedor antes de abrir horários — é ela que dá o teto (§3.5.5.6)."
        )
    if regiao is not None and regiao.tipo != Regiao.Tipo.CIDADE:
        erros["regiao"] = "A vaga do Pet Móvel é por cidade (§3.8.3) — escolha a cidade, não o bairro."
    elif regiao is not None and not _declarou_a_cidade(fornecedor, regiao):
        erros["regiao"] = (
            "O fornecedor não declarou atender essa região (§3.8.3) — cobertura vem antes da agenda (3.5.5.8)."
        )
    if erros:
        raise ValidationError(erros)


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
    semana não mexe nas outras. Na E2.3 é só o model (3.5.5.9); o gerador e o
    alerta de horizonte curto são E4 (§4.23.1 caso 4). O teto não é conferido
    aqui: é conferido em cada parada gerada, com o lock da D3.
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

    def clean(self):
        super().clean()
        if self.fornecedor_id is not None:
            validar_declaracao_movel(self.fornecedor, self.regiao if self.regiao_id is not None else None)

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

    objects = QuerySetComFornecedorComoDono.as_manager()

    class Meta:
        verbose_name = "parada do móvel"
        verbose_name_plural = "paradas do móvel"
        constraints = [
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

    def clean(self):
        super().clean()
        if self.fornecedor_id is not None:
            validar_declaracao_movel(self.fornecedor, self.regiao if self.regiao_id is not None else None)

    def intervalo(self, duracao_minutos):
        """`[inicio, fim)` em UTC — derivado (§4.5) da hora de parede."""
        inicio = instante_local(self.data, self.horario_inicio)
        return inicio, inicio + datetime.timedelta(minutes=duracao_minutos)

    def __str__(self):
        return f"{self.regiao} · {self.data:%d/%m} {self.horario_inicio:%H:%M} · {self.vagas} horários"
