"""Resultado do mês (T-036) — `docs/arch/telas.md` §17.11.15 · `docs/arch/modelagem-dados.md`
§3.9.3, §3.9.5 · mock `resultado-do-mes.html`.

- **Pet Móvel:** por van, a **margem da van** (receita − custos diretos — *decide se a
  van se paga*) separada do **resultado com rateio** (margem − a parte dos custos
  divididos — *só fecha o total*), a linha **"Custos sem divisão"** e o lucro do mês
  (`architecture.md` §4.20). A conta fecha: Σ resultado com rateio − custos sem
  divisão = receita − custos = lucro.
- **Pet Shop:** a loja inteira; o taxi dog numa linha própria só se houver custo
  lançado para ele.
- **Mês sem custo** (R7): só a receita — margem e lucro seriam a receita inteira, um
  número que vai mudar (§4.18).

A receita sai do `Agendamento` (§3.9.3: `GROUP BY van_id`), e a conta do rateio é
pura (`dividir`), para o teste fechar o exemplo do §3.9.5 sem banco.

**A divisão da empresa** (§3.9.5): igual, pelo faturamento ou valor por van, entre as
vans marcadas ou entre **todas as vans ativas no mês** (`vans_do_mes`). *"Pelo
faturamento"* num mês em que nenhuma das vans faturou usa o faturamento do **mês
anterior**; sem ele também, divide igual.
"""

import dataclasses
import datetime

from django.db.models import Min, Q, Sum

from agendamentos.models import Agendamento, Reserva, StatusAgendamento
from fornecedores.models import Fornecedor
from nucleo.tempo import instante_local

from ..models import CustoFornecedor
from .custos import partes_do_trecho, trecho_no_mes
from .meses import proximo_mes, somar_meses

Destino = CustoFornecedor.Destino
Rateio = CustoFornecedor.Rateio


# A coluna do atendimento concluído sem van (§3.9.3: a atribuição precisa refletir
# a realidade — a tela mostra o buraco em vez de sumir com o dinheiro).
SEM_VAN = type("SemVan", (), {"pk": None, "apelido": "Sem van", "ativa": False})()


# ─── A conta pura ───


def dividir(total, pesos):
    """Divide `total` centavos entre as chaves de `pesos` ({chave: peso}),
    proporcional ao peso, e **fecha com o total**: os centavos que sobram do
    arredondamento vão, um a um, para as maiores sobras (empate: a ordem das
    chaves). Pesos todos zero → partes iguais (*"Pelo faturamento"* num mês em que
    nenhuma das vans escolhidas faturou)."""
    chaves = list(pesos)
    if not chaves:
        return {}
    soma = sum(pesos.values())
    if soma <= 0:
        pesos = {c: 1 for c in chaves}
        soma = len(chaves)
    partes = {c: total * pesos[c] // soma for c in chaves}
    sobra = total - sum(partes.values())
    ordem = sorted(chaves, key=lambda c: (-(total * pesos[c] % soma), chaves.index(c)))
    for c in ordem[:sobra]:
        partes[c] += 1
    return partes


@dataclasses.dataclass
class LinhaDoMes:
    """Um custo no mês: o valor e, no da empresa dividido, as vans que dividem —
    as marcadas, ou as ativas no mês (*"Todas as vans ativas"*). `partes`: o valor
    por van ({van_id: centavos})."""

    custo: CustoFornecedor
    valor_centavos: int
    vans: list  # ids
    partes: dict = dataclasses.field(default_factory=dict)


@dataclasses.dataclass
class ColunaDaVan:
    van: object
    receita: int = 0
    custos_da_van: int = 0
    parte_dividida: int = 0

    @property
    def margem(self):
        return self.receita - self.custos_da_van

    @property
    def resultado_com_rateio(self):
        return self.margem - self.parte_dividida


@dataclasses.dataclass
class ResultadoMovel:
    mes: datetime.date
    colunas: list
    sem_divisao: list  # LinhaDoMes
    tem_custo: bool

    @property
    def receita(self):
        return sum(c.receita for c in self.colunas)

    @property
    def custos_sem_divisao(self):
        return sum(linha.valor_centavos for linha in self.sem_divisao)

    @property
    def lucro(self):
        return sum(c.resultado_com_rateio for c in self.colunas) - self.custos_sem_divisao

    @property
    def tem_divisao(self):
        return any(c.parte_dividida for c in self.colunas)


@dataclasses.dataclass
class ResultadoLoja:
    mes: datetime.date
    receita: int
    custos_da_loja: int
    custos_do_taxi_dog: int
    tem_custo_de_taxi_dog: bool
    tem_custo: bool

    @property
    def lucro(self):
        return self.receita - self.custos_da_loja - self.custos_do_taxi_dog


def pesos_do_rateio(rateio, vans, receita_por_van, receita_anterior):
    """{van_id: peso} da divisão. Pelo faturamento: a receita do mês entre as vans
    que dividem; se nenhuma faturou, a do mês anterior; sem ela, `dividir` cai em
    partes iguais."""
    if rateio != Rateio.POR_FATURAMENTO:
        return {v: 1 for v in vans}
    pesos = {v: receita_por_van.get(v, 0) for v in vans}
    if sum(pesos.values()) <= 0:
        pesos = {v: (receita_anterior or {}).get(v, 0) for v in vans}
    return pesos


def montar_movel(mes, vans, receita_por_van, linhas, receita_anterior=None):
    """A tabela do Pet Móvel a partir da receita e dos custos do mês — sem banco.

    `vans`: as colunas, na ordem; `receita_por_van`: {van_id: centavos} — a chave
    `None` é o atendimento concluído sem van, que vira a coluna *"Sem van"*;
    `linhas`: os custos que valem no mês; `receita_anterior`: a do mês anterior, para
    *"Pelo faturamento"* num mês sem faturamento. A van que tem receita ou custo e
    não está em `vans` entra também (desativada no meio do mês): o total nunca perde
    dinheiro."""
    colunas = {v.pk: ColunaDaVan(van=v) for v in vans}
    sem_divisao = []

    def coluna(van_id):
        if van_id not in colunas:
            colunas[van_id] = ColunaDaVan(van=None)
        return colunas[van_id]

    for van_id, receita in receita_por_van.items():
        coluna(van_id).receita += receita
    for linha in linhas:
        custo = linha.custo
        # Custo sem a van que devia ter (linha de `CustoVan` faltando) cai em
        # "sem divisão": nunca some do lucro (§4.23). O serviço não grava assim.
        if custo.destino == Destino.VAN and linha.vans:
            coluna(linha.vans[0]).custos_da_van += linha.valor_centavos
        elif custo.rateio == Rateio.NENHUM or not linha.vans:
            sem_divisao.append(linha)
        elif custo.rateio == Rateio.VALOR_POR_VAN:
            # As partes somam o valor (o serviço não grava diferente). Se não
            # somarem, o custo inteiro fica sem divisão — nunca some nem dobra.
            if sum(linha.partes.values()) != linha.valor_centavos:
                sem_divisao.append(linha)
                continue
            for van_id, parte in linha.partes.items():
                coluna(van_id).parte_dividida += parte
        else:
            pesos = pesos_do_rateio(custo.rateio, linha.vans, receita_por_van, receita_anterior)
            for van_id, parte in dividir(linha.valor_centavos, pesos).items():
                coluna(van_id).parte_dividida += parte
    return ResultadoMovel(
        mes=mes,
        colunas=list(colunas.values()),
        sem_divisao=sem_divisao,
        tem_custo=bool(linhas),
    )


def montar_loja(mes, receita, linhas):
    loja = sum(linha.valor_centavos for linha in linhas if linha.custo.destino != Destino.TAXI_DOG)
    taxi = [linha for linha in linhas if linha.custo.destino == Destino.TAXI_DOG]
    return ResultadoLoja(
        mes=mes,
        receita=receita,
        custos_da_loja=loja,
        custos_do_taxi_dog=sum(linha.valor_centavos for linha in taxi),
        tem_custo_de_taxi_dog=bool(taxi),
        tem_custo=bool(linhas),
    )


# ─── O banco ───


def _janela(mes):
    """O mês em hora de parede → o intervalo em UTC (§4.3)."""
    return instante_local(mes, datetime.time(0)), instante_local(proximo_mes(mes), datetime.time(0))


def concluidos_entre(fornecedor, inicio, fim):
    """Os atendimentos CONCLUÍDOS com o horário combinado (§4.17) em `[inicio, fim)` —
    a mesma régua do Resultado e do Relatório (T-035), para as Vendas de um fecharem
    com a Receita do outro."""
    return Agendamento.objects.filter(
        reserva__fornecedor=fornecedor,
        status=StatusAgendamento.CONCLUIDO,
        inicio__gte=inicio,
        inicio__lt=fim,
    )


def _concluidos(fornecedor, mes):
    return concluidos_entre(fornecedor, *_janela(mes))


def reservas_com_taxi_dog_entre(fornecedor, inicio, fim):
    """As reservas com taxi dog cujo PRIMEIRO atendimento concluído cai em
    `[inicio, fim)` — o taxi dog entra uma vez, no período desse atendimento."""
    return (
        Reserva.objects.filter(fornecedor=fornecedor, taxi_dog=True)
        .annotate(
            primeiro=Min(
                "agendamentos__inicio",
                filter=Q(agendamentos__status=StatusAgendamento.CONCLUIDO),
            )
        )
        .filter(primeiro__gte=inicio, primeiro__lt=fim)
    )


def receita_por_van(fornecedor, mes):
    """§3.9.3 — a soma dos atendimentos CONCLUÍDOS do mês, pela van que atendeu. O
    mês é o do horário combinado (`inicio`, §4.17), em hora de parede."""
    linhas = _concluidos(fornecedor, mes).values("van_id").annotate(total=Sum("valor_centavos")).order_by("van_id")
    # Atendimento de móvel sem van fica na chave `None` (coluna "Sem van"): o banco
    # não exige van no móvel, e descartar seria falha silenciosa (§4.23).
    return {linha["van_id"]: linha["total"] for linha in linhas}


def receita_da_loja(fornecedor, mes):
    """Pet Shop: os atendimentos concluídos do mês mais o taxi dog das reservas que
    os tiveram. O taxi dog é por reserva e entra UMA vez, no mês do primeiro
    atendimento concluído dela — a reserva com um pet às 23h30 de 31/10 e outro à
    meia-noite não conta o taxi dog em outubro e em novembro."""
    inicio, fim = _janela(mes)
    servicos = _concluidos(fornecedor, mes).aggregate(total=Sum("valor_centavos"))["total"] or 0
    taxi = (
        reservas_com_taxi_dog_entre(fornecedor, inicio, fim).aggregate(total=Sum("taxi_dog_valor_centavos"))["total"]
        or 0
    )
    return servicos + taxi


def vans_do_mes(fornecedor, mes, receitas):
    """As vans **ativas no mês** — quem divide o custo de *"Todas as vans ativas"*:
    a van cadastrada até o fim do mês que está ativa, mais a que faturou no mês
    (desativada depois). A van nova entra sozinha a partir do mês do cadastro.

    `Van` não guarda quando foi desativada: a desativada que NÃO faturou num mês
    passado sai da divisão dele (Dúvida da T-036)."""
    _, fim = _janela(mes)
    return [v.pk for v in fornecedor.vans.filter(criado_em__lt=fim).order_by("id") if v.ativa or v.pk in receitas]


def linhas_do_mes(fornecedor, mes, receitas=None):
    """Os custos que valem em `mes`, com o valor do mês e as vans que dividem.
    `receitas` (de `receita_por_van`) evita a consulta quando quem chama já tem."""
    custos = (
        CustoFornecedor.objects.filter(fornecedor=fornecedor)
        .prefetch_related("trechos__partes", "divisao")
        .order_by("id")
    )
    linhas = []
    ativas_no_mes = None
    for custo in custos:
        trecho = trecho_no_mes(custo, mes, list(custo.trechos.all()))
        if trecho is None:
            continue
        if custo.todas_as_vans:
            if ativas_no_mes is None:
                receitas = receitas if receitas is not None else receita_por_van(fornecedor, mes)
                ativas_no_mes = vans_do_mes(fornecedor, mes, receitas)
            vans = list(ativas_no_mes)
        else:
            vans = sorted(d.van_id for d in custo.divisao.all())
        linhas.append(
            LinhaDoMes(
                custo=custo,
                valor_centavos=trecho.valor_centavos,
                vans=vans,
                partes=partes_do_trecho(trecho),
            )
        )
    return linhas


def resultado_do_mes(fornecedor, mes):
    if fornecedor.tipo == Fornecedor.Tipo.FIXO:
        return montar_loja(mes, receita_da_loja(fornecedor, mes), linhas_do_mes(fornecedor, mes))
    receitas = receita_por_van(fornecedor, mes)
    linhas = linhas_do_mes(fornecedor, mes, receitas)
    com_dado = set(receitas) | {v for linha in linhas for v in [*linha.vans, *linha.partes]}
    vans = [v for v in fornecedor.vans.order_by("id") if v.ativa or v.pk in com_dado]
    if None in receitas:
        vans.append(SEM_VAN)
    anterior = None
    if any(linha.custo.rateio == Rateio.POR_FATURAMENTO for linha in linhas):
        anterior = receita_por_van(fornecedor, somar_meses(mes, -1))
    return montar_movel(mes, vans, receitas, linhas, anterior)
