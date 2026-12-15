"""Os custos da plataforma — lançar, editar, parar de repetir, apagar e somar (T-074).

`docs/arch/modelagem-dados.md` §3.9.7 · mock `painel-equipe.html` P22–P26. A mesma
regra no tempo do custo do pet shop (`financeiro.services.custos`, §3.9.4 itens 6 e 7),
sem van, loja nem rateio:

- **o valor mora nos trechos**: editar o mensal a partir de um mês cria (ou corrige) o
  trecho daquele mês e vale *"até a próxima mudança que já existir"* — nunca apaga um
  trecho posterior;
- **parar de repetir** grava o mês de encerramento e remove só as mudanças marcadas a
  partir dele; o histórico fica;
- **o avulso** vale no mês em que é lançado; edita e apaga livremente;
- **o passado só muda por ação explícita**, com confirmação listando os meses afetados
  (`PedeConfirmacao`); não existe "mês fechado";
- **sem limite inferior** (§3.9.7 item 2): o domínio e o advogado de antes do
  lançamento são custo da Pet Hub. O **acumulado** começa no mês do primeiro custo.

Quem pode chamar é a view (`contas.acesso.exige_custos_da_plataforma`). Nenhuma função
daqui recebe um membro de fornecedor, e nenhuma tela de fornecedor importa este módulo
(cerca em `tests/test_custos_da_plataforma.py`).
"""

import dataclasses
import datetime

from django.db import transaction

from ..models import CategoriaCustoPlataforma, CustoPlataforma, TrechoCustoPlataforma
from .custos import (
    ESCOLHA,
    VALOR_MAX_CENTAVOS,
    PedeConfirmacao,
    RespostasFaltando,
    trecho_no_mes,
    valor_no_mes,
)
from .meses import mes_atual, meses_entre, nome_curto, nome_do_mes, proximo_mes

DESCRICAO_MAX = 120
MENSAL = "MENSAL"
AVULSO = "AVULSO"


@dataclasses.dataclass
class DadosDoCustoPlataforma:
    """O que a dona respondeu. Tudo pode faltar — quem diz o que falta é o serviço."""

    descricao: str = ""
    valor_centavos: int | None = None
    frequencia: str | None = None
    mes: datetime.date | None = None
    categoria: str | None = None


# ─── Leitura ───


def _passados(meses):
    atual = mes_atual()
    return [m for m in meses if m < atual]


def _trechos(custo):
    return sorted(custo.trechos.all(), key=lambda t: t.mes_inicio)


def primeiro_mes(custo):
    trechos = _trechos(custo)
    return trechos[0].mes_inicio if trechos else None


def custos_com_trechos():
    return list(
        CustoPlataforma.objects.prefetch_related("trechos").order_by(
            "categoria", "descricao", "id"
        )
    )


def primeiro_mes_da_plataforma(custos=None):
    """O mês do primeiro custo lançado — onde o acumulado começa (§3.9.7 item 2)."""
    if custos is None:
        trecho = TrechoCustoPlataforma.objects.order_by("mes_inicio").first()
        return trecho.mes_inicio if trecho else None
    meses = [primeiro_mes(c) for c in custos]
    meses = [m for m in meses if m is not None]
    return min(meses) if meses else None


@dataclasses.dataclass
class LinhaDaPlataforma:
    custo: CustoPlataforma
    valor_centavos: int
    frequencia: str  # *"Todo mês"* · *"Só em novembro"*


@dataclasses.dataclass
class GrupoDaPlataforma:
    categoria: str
    titulo: str
    linhas: list

    @property
    def total(self):
        return sum(linha.valor_centavos for linha in self.linhas)


def total_no_mes(custos, mes):
    return sum(
        v for v in (valor_no_mes(c, mes, _trechos(c)) for c in custos) if v is not None
    )


def lista_do_mes(mes, categoria=None, custos=None):
    """Os custos que valem em `mes`, agrupados por categoria na ordem da lista (P22).
    `categoria` filtra; categoria sem custo no mês não aparece."""
    custos = custos_com_trechos() if custos is None else custos
    grupos = []
    for valor, rotulo in CategoriaCustoPlataforma.choices:
        if categoria and valor != categoria:
            continue
        linhas = []
        for custo in custos:
            if custo.categoria != valor:
                continue
            centavos = valor_no_mes(custo, mes, _trechos(custo))
            if centavos is None:
                continue
            frequencia = (
                "Todo mês" if custo.frequencia == MENSAL else f"Só em {nome_curto(mes)}"
            )
            linhas.append(LinhaDaPlataforma(custo, centavos, frequencia))
        if linhas:
            grupos.append(GrupoDaPlataforma(valor, rotulo, linhas))
    return grupos


@dataclasses.dataclass
class Resumo:
    """O topo da tela (P22): o mês, o acumulado e de quando a quando."""

    total_do_mes: int
    acumulado: int
    desde: datetime.date | None


def resumo(mes, custos=None):
    """Total do mês e acumulado desde o primeiro custo até `mes` (inclusive)."""
    custos = custos_com_trechos() if custos is None else custos
    desde = primeiro_mes_da_plataforma(custos)
    acumulado = 0
    if desde is not None and desde <= mes:
        acumulado = sum(
            total_no_mes(custos, m) for m in meses_entre(desde, proximo_mes(mes))
        )
    return Resumo(
        total_do_mes=total_no_mes(custos, mes), acumulado=acumulado, desde=desde
    )


# ─── Validação ───


def _erros(dados, *, pede_frequencia=True):
    """Normaliza `dados` (descrição sem espaço nas pontas) e devolve {campo: frase}."""
    erros = {}
    dados.descricao = (dados.descricao or "").strip()
    if not dados.descricao:
        erros["descricao"] = "Diga o que é o custo."
    elif len(dados.descricao) > DESCRICAO_MAX:
        erros["descricao"] = f"Use até {DESCRICAO_MAX} letras."
    if not dados.valor_centavos:
        erros["valor"] = "Digite o valor."
    elif dados.valor_centavos > VALOR_MAX_CENTAVOS:
        erros["valor"] = "Confira o valor."
    # Obrigatória, sem nada marcado (P23).
    if dados.categoria not in CategoriaCustoPlataforma.values:
        erros["categoria"] = "Escolha uma categoria."
    if pede_frequencia and dados.frequencia not in (MENSAL, AVULSO):
        erros["frequencia"] = ESCOLHA
    if dados.mes is None:
        erros["mes"] = ESCOLHA
    return erros


def _travar(custo):
    """O custo, travado até o fim da transação: duas edições ao mesmo tempo não
    calculam os meses afetados sobre trechos que a outra está mudando."""
    return CustoPlataforma.objects.select_for_update().get(pk=custo.pk)


# ─── Lançar ───


def meses_de_um_custo_novo(frequencia, mes):
    if frequencia == AVULSO:
        return _passados([mes])
    return _passados(meses_entre(mes, mes_atual()))


def criar(dados, *, confirmado=False):
    """P23: lança o custo. Mês passado → `PedeConfirmacao` até a dona confirmar."""
    erros = _erros(dados)
    if erros:
        raise RespostasFaltando(erros)
    afetados = meses_de_um_custo_novo(dados.frequencia, dados.mes)
    if afetados and not confirmado:
        raise PedeConfirmacao(afetados)
    with transaction.atomic():
        custo = CustoPlataforma.objects.create(
            descricao=dados.descricao,
            categoria=dados.categoria,
            frequencia=dados.frequencia,
        )
        TrechoCustoPlataforma.objects.create(
            custo=custo, mes_inicio=dados.mes, valor_centavos=dados.valor_centavos
        )
    return custo


# ─── Editar o mensal (P24) ───


def meses_da_edicao_mensal(custo, a_partir_de, valor_centavos):
    """Os meses cujo valor muda: de `a_partir_de` até a próxima mudança que já existe
    (ou o encerramento, ou hoje), onde o valor de hoje é outro."""
    trechos = _trechos(custo)
    proximo = next((t.mes_inicio for t in trechos if t.mes_inicio > a_partir_de), None)
    fim = min(
        m for m in (proximo, custo.mes_encerramento, mes_atual()) if m is not None
    )
    return [
        m
        for m in meses_entre(a_partir_de, fim)
        if valor_no_mes(custo, m, trechos) != valor_centavos
    ]


def editar_mensal(custo, dados, *, confirmado=False):
    """O valor novo vale de `dados.mes` até a próxima mudança que já existir;
    descrição e categoria valem para o custo inteiro (não mudam os totais de um mês,
    só onde o custo aparece). Mês que já passou e muda → `PedeConfirmacao`."""
    if custo.frequencia != MENSAL:
        raise ValueError("Só o custo que repete é editado a partir de um mês.")
    erros = _erros(dados, pede_frequencia=False)
    with transaction.atomic():
        custo = _travar(custo)
        inicio = primeiro_mes(custo)
        if "mes" not in erros:
            if inicio is not None and dados.mes < inicio:
                erros["mes"] = (
                    f"Este custo começou em {nome_do_mes(inicio)}: escolha um mês a partir dele."
                )
            elif (
                custo.mes_encerramento is not None
                and dados.mes >= custo.mes_encerramento
            ):
                erros["mes"] = (
                    "Este custo parou de repetir antes deste mês. Para voltar a ter o custo, crie um novo."
                )
        if erros:
            raise RespostasFaltando(erros)
        afetados = _passados(
            meses_da_edicao_mensal(custo, dados.mes, dados.valor_centavos)
        )
        if afetados and not confirmado:
            raise PedeConfirmacao(afetados)
        custo.descricao = dados.descricao
        custo.categoria = dados.categoria
        custo.save(update_fields=["descricao", "categoria", "atualizado_em"])
        TrechoCustoPlataforma.objects.update_or_create(
            custo=custo,
            mes_inicio=dados.mes,
            defaults={"valor_centavos": dados.valor_centavos},
        )
    return custo


# ─── Parar de repetir ───


def efeito_de_parar(custo, a_partir_de):
    """`(meses passados que perdem o custo, trechos que saem junto)`."""
    fim = min(m for m in (custo.mes_encerramento, mes_atual()) if m is not None)
    trechos = _trechos(custo)
    perdem = [
        m
        for m in meses_entre(a_partir_de, fim)
        if valor_no_mes(custo, m, trechos) is not None
    ]
    removidos = [t for t in trechos if t.mes_inicio >= a_partir_de]
    return perdem, removidos


def parar_de_repetir(custo, a_partir_de, *, confirmado=False):
    """Encerra o mensal a partir de `a_partir_de` (o primeiro mês sem o custo). Pede
    confirmação SEMPRE, como no pet shop (mock `custos-pet-shop.html` 8)."""
    if custo.frequencia != MENSAL:
        raise ValueError("Só o custo que repete para de repetir.")
    if a_partir_de is None:
        raise RespostasFaltando({"mes": ESCOLHA})
    with transaction.atomic():
        custo = _travar(custo)
        inicio = primeiro_mes(custo)
        if inicio is not None and a_partir_de < inicio:
            raise RespostasFaltando(
                {"mes": f"Este custo começou em {nome_do_mes(inicio)}."}
            )
        if custo.mes_encerramento is not None and a_partir_de >= custo.mes_encerramento:
            raise RespostasFaltando({"mes": "Este custo já não repete neste mês."})
        perdem, removidos = efeito_de_parar(custo, a_partir_de)
        if not confirmado:
            raise PedeConfirmacao(perdem, removidos)
        # Encerrar não apaga: só as mudanças marcadas a partir do encerramento saem.
        TrechoCustoPlataforma.objects.filter(
            custo=custo, mes_inicio__gte=a_partir_de
        ).delete()
        custo.mes_encerramento = a_partir_de
        custo.save(update_fields=["mes_encerramento", "atualizado_em"])
    return custo


# ─── O avulso: editar e apagar ───


def editar_avulso(custo, dados, *, confirmado=False):
    """No custo de um mês só tudo é editável, inclusive o mês. Pede confirmação quando
    o mês antigo ou o novo já passou e o valor ou o mês muda."""
    if custo.frequencia != AVULSO:
        raise ValueError("Só o custo de um mês só é editado inteiro.")
    erros = _erros(dados, pede_frequencia=False)
    if erros:
        raise RespostasFaltando(erros)
    with transaction.atomic():
        custo = _travar(custo)
        trecho = custo.trechos.get()
        muda = (trecho.mes_inicio, trecho.valor_centavos) != (
            dados.mes,
            dados.valor_centavos,
        )
        afetados = _passados(sorted({trecho.mes_inicio, dados.mes})) if muda else []
        if afetados and not confirmado:
            raise PedeConfirmacao(afetados)
        custo.descricao = dados.descricao
        custo.categoria = dados.categoria
        custo.save(update_fields=["descricao", "categoria", "atualizado_em"])
        trecho.mes_inicio = dados.mes
        trecho.valor_centavos = dados.valor_centavos
        trecho.save(update_fields=["mes_inicio", "valor_centavos", "atualizado_em"])
    return custo


def apagar_avulso(custo, *, confirmado=False):
    """Apagar pede confirmação sempre, com o valor e o mês."""
    if custo.frequencia != AVULSO:
        raise ValueError("O custo que repete para de repetir; não se apaga.")
    if not confirmado:
        raise PedeConfirmacao(_passados([primeiro_mes(custo)]))
    custo.delete()


__all__ = [
    "DadosDoCustoPlataforma",
    "PedeConfirmacao",
    "RespostasFaltando",
    "apagar_avulso",
    "criar",
    "editar_avulso",
    "editar_mensal",
    "efeito_de_parar",
    "lista_do_mes",
    "parar_de_repetir",
    "primeiro_mes",
    "primeiro_mes_da_plataforma",
    "resumo",
    "trecho_no_mes",
    "valor_no_mes",
]
