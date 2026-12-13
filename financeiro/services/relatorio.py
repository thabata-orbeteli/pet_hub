"""Relatório básico — T-035 (`docs/arch/telas.md` §17.11.17 · mock
`painel-fechar-relatorio-confiabilidade.html` Ra–Rc, R2a–R2c).

Contagem e soma, não lucro (o lucro é o Resultado do mês, T-036): atendimentos
concluídos, **Vendas**, clientes novos, o corte por profissional (Pet Shop) ou por van
(Pet Móvel) e os serviços mais vendidos.

**Vendas = a Receita do Resultado** no mesmo período: os atendimentos CONCLUÍDOS pelo
horário combinado (§4.17) e, no Pet Shop, o taxi dog uma vez por reserva, no período do
primeiro atendimento concluído dela — as mesmas consultas (`concluidos_entre`,
`reservas_com_taxi_dog_entre`). No corte por profissional, o taxi dog é uma linha
própria, para a tabela fechar com o total (§4.20). Sem *"comissão"* nem *"taxa"*: no
MVP não há (`architecture.md` §6).

Sem HTTP (§4.1).
"""

import dataclasses
import datetime

from django.db.models import Count, Min, Sum

from agendamentos.models import Agendamento, ItemAgendamento, StatusAgendamento
from fornecedores.models import Fornecedor
from nucleo.tempo import hoje_parede, instante_local

from .meses import mes_de, proximo_mes
from .resultado import concluidos_entre, reservas_com_taxi_dog_entre

PERIODOS = {"hoje": "Hoje", "semana": "Esta semana", "mes": "Este mês"}
MAIS_VENDIDOS = 5


@dataclasses.dataclass(frozen=True, slots=True)
class Linha:
    nome: str
    atendimentos: int
    vendas_centavos: int


@dataclasses.dataclass(frozen=True, slots=True)
class Relatorio:
    periodo: str
    inicio: datetime.datetime
    fim: datetime.datetime
    atendimentos: int
    vendas_centavos: int
    clientes_novos: int
    por_recurso: tuple  # `Linha` por profissional ou por van (e a do taxi dog)
    mais_vendidos: tuple  # `Linha` por serviço: vezes e vendas


def janela(periodo, hoje=None):
    """`[inicio, fim)` em UTC do período, em hora de parede: o dia, a semana (de
    segunda a domingo) ou o mês do calendário — o mesmo mês do Resultado."""
    hoje = hoje or hoje_parede()
    if periodo == "hoje":
        de, ate = hoje, hoje + datetime.timedelta(days=1)
    elif periodo == "semana":
        de = hoje - datetime.timedelta(days=hoje.weekday())
        ate = de + datetime.timedelta(days=7)
    else:
        de = mes_de(hoje)
        ate = proximo_mes(de)
    return instante_local(de, datetime.time(0)), instante_local(ate, datetime.time(0))


def relatorio(fornecedor, periodo="mes", hoje=None):
    periodo = periodo if periodo in PERIODOS else "mes"
    inicio, fim = janela(periodo, hoje)
    concluidos = concluidos_entre(fornecedor, inicio, fim)
    servicos = concluidos.aggregate(n=Count("id"), total=Sum("valor_centavos"))
    taxi_dog = reservas_com_taxi_dog_entre(fornecedor, inicio, fim).aggregate(
        n=Count("id"), total=Sum("taxi_dog_valor_centavos")
    )
    vendas = (servicos["total"] or 0) + (taxi_dog["total"] or 0)

    if fornecedor.tipo == Fornecedor.Tipo.MOVEL:
        grupos = concluidos.values("van_id", "van__apelido").annotate(n=Count("id"), total=Sum("valor_centavos"))
        por_recurso = [
            Linha(g["van__apelido"] or "Sem van", g["n"], g["total"] or 0)
            for g in grupos.order_by("van__apelido", "van_id")
        ]
    else:
        grupos = concluidos.values("profissional_id", "profissional__nome").annotate(
            n=Count("id"), total=Sum("valor_centavos")
        )
        por_recurso = [Linha(g["profissional__nome"], g["n"], g["total"] or 0) for g in grupos.order_by("profissional__nome", "profissional_id")]
        if taxi_dog["n"]:
            por_recurso.append(Linha("Taxi dog", taxi_dog["n"], taxi_dog["total"] or 0))
    por_recurso.sort(key=lambda linha: (-linha.vendas_centavos, linha.nome))

    itens = (
        ItemAgendamento.objects.filter(agendamento__in=concluidos)
        .order_by()
        .values("servico_id", "servico__nome")
        .annotate(n=Count("id"), total=Sum("preco_centavos"))
    )
    mais_vendidos = sorted(
        (Linha(i["servico__nome"], i["n"], i["total"] or 0) for i in itens),
        key=lambda linha: (-linha.vendas_centavos, -linha.atendimentos, linha.nome),
    )[:MAIS_VENDIDOS]

    # Cliente novo: o primeiro atendimento concluído dele NESTE pet shop cai no período.
    clientes_novos = (
        Agendamento.objects.filter(reserva__fornecedor=fornecedor, status=StatusAgendamento.CONCLUIDO)
        .order_by()
        .values("reserva__cliente_id")
        .annotate(primeiro=Min("inicio"))
        .filter(primeiro__gte=inicio, primeiro__lt=fim)
        .count()
    )
    return Relatorio(
        periodo=periodo,
        inicio=inicio,
        fim=fim,
        atendimentos=servicos["n"],
        vendas_centavos=vendas,
        clientes_novos=clientes_novos,
        por_recurso=tuple(por_recurso),
        mais_vendidos=tuple(mais_vendidos),
    )
