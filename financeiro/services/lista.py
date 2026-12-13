"""A lista de custos de um mês, agrupada como o resultado (mock `custos-pet-shop.html`
1, 12, D1, D3): uma caixa por van e uma *"Da empresa"* no Pet Móvel; *"Da loja"* e
*"Do taxi dog"* no Pet Shop. Cada linha diz se repete, de onde vem e, no mensal com
mudanças de valor, o histórico (*"R$ 1.380 desde outubro · antes R$ 1.200"*) e a
próxima mudança (*"R$ 1.250 a partir de dezembro"*)."""

import dataclasses

from fornecedores.models import Fornecedor
from nucleo.templatetags.apresentacao import reais

from ..models import CustoFornecedor
from .custos import pergunta_de_onde
from .meses import nome_curto
from .resultado import linhas_do_mes

Destino = CustoFornecedor.Destino
Rateio = CustoFornecedor.Rateio


@dataclasses.dataclass
class LinhaDaLista:
    custo: CustoFornecedor
    valor_centavos: int
    frequencia: str
    divisao: str  # só no da empresa
    trecho_atual: object
    trecho_anterior: object
    proximo_trecho: object


@dataclasses.dataclass
class Grupo:
    titulo: str
    linhas: list

    @property
    def total(self):
        return sum(linha.valor_centavos for linha in self.linhas)


def _nomes(vans):
    nomes = [v.apelido for v in vans]
    if len(nomes) == 1:
        return nomes[0]
    return ", ".join(nomes[:-1]) + " e " + nomes[-1]


_COMO = {
    Rateio.IGUAL: "igual",
    Rateio.POR_FATURAMENTO: "pelo faturamento",
    Rateio.VALOR_POR_VAN: "valor por van",
}


def texto_da_divisao(custo, vans_do_custo, partes=None):
    """*"Não dividido"* · *"Todas as vans ativas · igual"* · *"Van 1 e Van 3 · pelo
    faturamento"* · *"Van 1 R$ 300,00 · Van 2 R$ 200,00"*. *"Todas as vans ativas"*
    só no custo que se resolve no mês: marcar todas as vans de hoje não é o mesmo
    (a van nova não entra)."""
    if custo.rateio == Rateio.NENHUM:
        return "Não dividido"
    if custo.todas_as_vans:
        return f"Todas as vans ativas · {_COMO[custo.rateio]}"
    if custo.rateio == Rateio.VALOR_POR_VAN and partes:
        return " · ".join(f"{v.apelido} {reais(partes[v.pk])}" for v in vans_do_custo if v.pk in partes)
    return f"{_nomes(vans_do_custo)} · {_COMO[custo.rateio]}"


def _trechos_em_volta(trechos, mes):
    atual = anterior = proximo = None
    for trecho in trechos:
        if trecho.mes_inicio <= mes:
            anterior, atual = atual, trecho
        elif proximo is None:
            proximo = trecho
    return atual, anterior, proximo


def lista_do_mes(fornecedor, mes):
    linhas = linhas_do_mes(fornecedor, mes)
    vans = {v.pk: v for v in fornecedor.vans.order_by("id")}
    ativas = [v for v in vans.values() if v.ativa]
    movel = fornecedor.tipo == Fornecedor.Tipo.MOVEL

    if movel:
        grupos = {v.pk: Grupo(titulo=v.apelido, linhas=[]) for v in ativas}
        da_empresa = Grupo(titulo="Da empresa", linhas=[])
    else:
        da_loja = Grupo(titulo="Da loja", linhas=[])
        do_taxi = Grupo(titulo="Do taxi dog", linhas=[])

    for linha in linhas:
        custo = linha.custo
        trechos = sorted(custo.trechos.all(), key=lambda t: t.mes_inicio)
        atual, anterior, proximo = _trechos_em_volta(trechos, mes)
        if custo.frequencia == CustoFornecedor.Frequencia.AVULSO:
            frequencia = f"Só em {nome_curto(mes)}"
            atual = anterior = proximo = None
        else:
            frequencia = "Todo mês"
        vans_do_custo = [vans[i] for i in linha.vans if i in vans]
        item = LinhaDaLista(
            custo=custo,
            valor_centavos=linha.valor_centavos,
            frequencia=frequencia,
            divisao=texto_da_divisao(custo, vans_do_custo, linha.partes) if custo.destino == Destino.EMPRESA else "",
            trecho_atual=atual,
            trecho_anterior=anterior,
            proximo_trecho=proximo,
        )
        if not movel:
            (do_taxi if custo.destino == Destino.TAXI_DOG else da_loja).linhas.append(item)
        elif custo.destino == Destino.VAN and linha.vans:
            van = vans[linha.vans[0]]
            grupos.setdefault(van.pk, Grupo(titulo=van.apelido, linhas=[])).linhas.append(item)
        else:
            da_empresa.linhas.append(item)

    if movel:
        resultado = list(grupos.values())
        if len(ativas) != 1 or da_empresa.linhas:
            resultado.append(da_empresa)
        return [g for g in resultado if g.linhas]
    resultado = [da_loja]
    if pergunta_de_onde(fornecedor) or do_taxi.linhas:
        resultado.append(do_taxi)
    return [g for g in resultado if g.linhas]
