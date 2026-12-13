"""Lançar, editar, parar de repetir e apagar os custos do fornecedor (T-036).

`docs/arch/modelagem-dados.md` §3.9.4 · mock `custos-pet-shop.html`. A view lê o
formulário e chama; as regras moram aqui (§4.1):

- **o valor mora nos trechos** (item 6): editar a partir de um mês cria (ou corrige)
  o trecho daquele mês e vale *"até a próxima mudança que já existir"* — nunca apaga
  um trecho posterior;
- **parar de repetir** encerra o custo e remove as mudanças marcadas a partir do mês
  de parada; as anteriores ficam;
- **o passado só muda por ação explícita, com confirmação listando os meses
  afetados** (item 7) — o serviço recusa com `PedeConfirmacao` quando a ação muda um
  mês que já passou e quem chamou não confirmou. Mês aberto (o atual) e os futuros
  não pedem;
- **um custo novo começa, no mais cedo, no mês em que o pet shop entrou na
  plataforma** (item 6) — o `criado_em` da unidade;
- **a divisão da empresa** (§3.9.5): entre **todas as vans ativas** (resolvidas em cada
  mês) ou **as vans marcadas**, **igual**, **pelo faturamento** ou com **valor por
  van** — este só com as vans marcadas, e as partes somam o valor.
"""

import dataclasses
import datetime

from django.db import transaction

from fornecedores.models import Fornecedor
from nucleo.templatetags.apresentacao import reais
from nucleo.tempo import fuso_parede

from ..models import (
    CategoriaCusto,
    CustoFornecedor,
    CustoVan,
    ParteDoTrecho,
    TrechoCusto,
)
from .meses import mes_atual, mes_de, meses_entre, nome_do_mes, proximo_mes

DESCRICAO_MAX = 120
# Teto do campo de valor — um custo de um pet shop não passa de R$ 9.999.999,99. O
# banco aceita mais (`PositiveIntegerField`); isto só segura dígito a mais.
VALOR_MAX_CENTAVOS = 999_999_999

ESCOLHA = "Escolha uma opção."


class RespostasFaltando(Exception):
    """O formulário não fecha — `erros` é {campo: frase}, como o mock 5 mostra."""

    def __init__(self, erros):
        super().__init__(erros)
        self.erros = erros


class PedeConfirmacao(Exception):
    """A ação muda o resultado de um mês que já passou (§3.9.4, item 7). `meses` são
    os que mudam; `removidos`, os trechos que saem junto (parar de repetir)."""

    def __init__(self, meses, removidos=()):
        super().__init__(meses)
        self.meses = list(meses)
        self.removidos = list(removidos)


@dataclasses.dataclass
class DadosDoCusto:
    """O que o dono respondeu. Tudo pode faltar — quem diz o que falta é o serviço.

    `dividir`: `None` (não respondeu), `False` (*"Não dividir"*) ou `True`
    (*"Dividir entre"*); `todas`: `None` (não respondeu), `True` (*"Todas as vans
    ativas"*) ou `False` (*"Só as que eu marcar"* — as `vans`); `rateio` é o
    *"Como?"* do dividido; `partes`: {van_id: centavos} do *"Valor por van"*."""

    descricao: str = ""
    valor_centavos: int | None = None
    frequencia: str | None = None
    mes: datetime.date | None = None
    destino: str | None = None
    vans: list = dataclasses.field(default_factory=list)
    dividir: bool | None = None
    rateio: str | None = None
    categoria: str | None = None
    todas: bool | None = None
    partes: dict = dataclasses.field(default_factory=dict)


@dataclasses.dataclass
class Destinado:
    """Para onde o custo vai, já conferido."""

    destino: str | None
    rateio: str = CustoFornecedor.Rateio.NENHUM
    vans: list = dataclasses.field(default_factory=list)
    todas: bool = False
    partes: dict = dataclasses.field(default_factory=dict)  # {van_id: centavos}


# ─── Leitura ───


def mes_de_entrada(fornecedor):
    """O mês em que o pet shop entrou na plataforma — o limite do começo retroativo
    (§3.9.4, item 6)."""
    return mes_de(fornecedor.criado_em.astimezone(fuso_parede()).date())


def vans_do_formulario(fornecedor):
    """As vans que o formulário oferece: as ativas, na ordem do cadastro."""
    return list(fornecedor.vans.filter(ativa=True).order_by("id"))


def pergunta_a_van(fornecedor):
    """Pet Móvel com duas vans ou mais pergunta *"De qual van?"*. Com uma van só, o
    custo é lançado direto nela (§3.9.4, item 3); sem van, é da empresa."""
    return fornecedor.tipo == Fornecedor.Tipo.MOVEL and len(vans_do_formulario(fornecedor)) >= 2


def pergunta_de_onde(fornecedor):
    """Pet Shop com taxi dog pergunta *"De onde? Da loja · Do taxi dog"* (item 4)."""
    return fornecedor.tipo == Fornecedor.Tipo.FIXO and fornecedor.taxi_dog_modo != Fornecedor.TaxiDogModo.NAO_OFERECE


def trecho_no_mes(custo, mes, trechos=None):
    """O trecho que vale em `mes`, ou `None` quando o custo não vale ali.

    Mensal: o trecho mais recente que começa até `mes`, antes do encerramento.
    Avulso: o único trecho, só no mês dele. `trechos` evita a consulta quando quem
    chama já carregou (o resultado do mês)."""
    trechos = sorted(
        trechos if trechos is not None else custo.trechos.all(),
        key=lambda t: t.mes_inicio,
    )
    if custo.frequencia == CustoFornecedor.Frequencia.AVULSO:
        return next((t for t in trechos if t.mes_inicio == mes), None)
    if custo.mes_encerramento is not None and mes >= custo.mes_encerramento:
        return None
    vigente = None
    for trecho in trechos:
        if trecho.mes_inicio > mes:
            break
        vigente = trecho
    return vigente


def valor_no_mes(custo, mes, trechos=None):
    """O valor do custo em `mes`, ou `None` quando ele não vale ali."""
    trecho = trecho_no_mes(custo, mes, trechos)
    return trecho.valor_centavos if trecho is not None else None


def partes_do_trecho(trecho):
    """{van_id: centavos} do valor por van — vazio nos outros rateios."""
    return {p.van_id: p.valor_centavos for p in trecho.partes.all()} if trecho is not None else {}


def _passados(meses):
    atual = mes_atual()
    return [m for m in meses if m < atual]


# ─── Validação ───


def _erros_de_texto_e_valor(dados):
    """Descrição, valor e categoria — o que todo formulário de custo tem. Normaliza
    `dados` (descrição sem espaço nas pontas; sem categoria, `OUTRO`)."""
    erros = {}
    dados.descricao = (dados.descricao or "").strip()
    if not dados.descricao:
        erros["descricao"] = "Diga o que é o custo."
    elif len(dados.descricao) > DESCRICAO_MAX:
        erros["descricao"] = f"Use até {DESCRICAO_MAX} letras."
    # Valor zero conta como vazio (mock 5).
    if not dados.valor_centavos:
        erros["valor"] = "Digite o valor."
    elif dados.valor_centavos > VALOR_MAX_CENTAVOS:
        erros["valor"] = "Confira o valor."
    dados.categoria = dados.categoria or CategoriaCusto.OUTRO
    if dados.categoria not in CategoriaCusto.values:
        erros["categoria"] = ESCOLHA
    return erros


def _conferir(fornecedor, dados, *, conferir_entrada=True):
    """Devolve o `Destinado` já resolvido, ou levanta `RespostasFaltando` com cada
    campo que falta. A categoria fica em `dados.categoria`, normalizada."""
    erros = _erros_de_texto_e_valor(dados)

    if dados.frequencia not in CustoFornecedor.Frequencia.values:
        erros["frequencia"] = ESCOLHA
    elif dados.mes is None:
        erros["mes"] = ESCOLHA
    elif conferir_entrada and dados.mes < mes_de_entrada(fornecedor):
        erros["mes"] = (
            f"O pet shop entrou na plataforma em {nome_do_mes(mes_de_entrada(fornecedor))}: "
            "o custo começa a partir dele."
        )

    destinado = _destino(fornecedor, dados, erros)
    if erros:
        raise RespostasFaltando(erros)
    return destinado


def _destino(fornecedor, dados, erros):
    """Para onde o custo vai e como divide (§3.9.4, itens 3 e 4; §3.9.5)."""
    Destino = CustoFornecedor.Destino
    Rateio = CustoFornecedor.Rateio
    if fornecedor.tipo == Fornecedor.Tipo.FIXO:
        if not pergunta_de_onde(fornecedor):
            return Destinado(Destino.LOJA)
        if dados.destino not in (Destino.LOJA, Destino.TAXI_DOG):
            erros["destino"] = ESCOLHA
            return Destinado(None)
        return Destinado(dados.destino)

    ativas = vans_do_formulario(fornecedor)
    # §16.1 — van de outra unidade nunca entra, mesmo que a view deixe passar; nem a
    # desativada (o formulário só oferece as ativas).
    escolhidas = [v for v in dados.vans if v.fornecedor_id == fornecedor.pk and v.ativa]
    if len(ativas) == 1:
        return Destinado(Destino.VAN, vans=ativas)
    if not ativas:
        return Destinado(Destino.EMPRESA)
    if dados.destino == Destino.VAN:
        if len(escolhidas) != 1:
            erros["destino"] = ESCOLHA
            return Destinado(None)
        return Destinado(Destino.VAN, vans=escolhidas)
    if dados.destino != Destino.EMPRESA:
        erros["destino"] = ESCOLHA
        return Destinado(None)
    if dados.dividir is None:
        erros["dividir"] = ESCOLHA
        return Destinado(Destino.EMPRESA)
    if not dados.dividir:
        return Destinado(Destino.EMPRESA)

    rateio = dados.rateio if dados.rateio in (Rateio.IGUAL, Rateio.POR_FATURAMENTO, Rateio.VALOR_POR_VAN) else None
    if rateio is None:
        erros["rateio"] = ESCOLHA
    if dados.todas is None:
        erros["quem"] = ESCOLHA
        return Destinado(Destino.EMPRESA)
    if dados.todas:
        if rateio == Rateio.VALOR_POR_VAN:
            erros["rateio"] = "Para dar um valor a cada van, escolha “Só as que eu marcar”."
            return Destinado(Destino.EMPRESA)
        return Destinado(Destino.EMPRESA, rateio or Rateio.NENHUM, todas=True)
    if len(escolhidas) < 2:
        erros["vans"] = "Marque duas vans ou mais. Para uma van só, escolha a van em “De qual van?”."
    if rateio != Rateio.VALOR_POR_VAN:
        return Destinado(Destino.EMPRESA, rateio or Rateio.NENHUM, escolhidas)
    partes = _conferir_partes(dados.partes, escolhidas, dados.valor_centavos, erros)
    return Destinado(Destino.EMPRESA, rateio, escolhidas, partes=partes)


def _conferir_partes(partes, vans, total, erros):
    """O valor por van: cada van marcada com o valor dela, e a soma = o valor do
    custo (§3.9.5). Devolve {van_id: centavos} só das vans marcadas."""
    resultado = {v.pk: partes.get(v.pk) for v in vans}
    if not vans:
        return {}
    if any(not valor for valor in resultado.values()):
        erros["partes"] = "Digite o valor de cada van marcada."
    elif any(valor > VALOR_MAX_CENTAVOS for valor in resultado.values()):
        erros["partes"] = "Confira o valor de cada van."
    elif total and sum(resultado.values()) != total:
        erros["partes"] = (
            f"As vans somam {reais(sum(resultado.values()))}, e o valor do custo é {reais(total)}. "
            "A soma tem que bater com o valor."
        )
    return resultado


def _gravar_vans(custo, vans):
    CustoVan.objects.filter(custo=custo).delete()
    CustoVan.objects.bulk_create([CustoVan(custo=custo, van=v) for v in vans])


def _gravar_partes(trecho, partes):
    ParteDoTrecho.objects.filter(trecho=trecho).delete()
    ParteDoTrecho.objects.bulk_create(
        [ParteDoTrecho(trecho=trecho, van_id=van_id, valor_centavos=valor) for van_id, valor in partes.items()]
    )


# ─── Lançar ───


def meses_de_um_custo_novo(frequencia, mes):
    """Os meses que já passaram e que o custo novo muda."""
    if frequencia == CustoFornecedor.Frequencia.AVULSO:
        return _passados([mes])
    return _passados(meses_entre(mes, mes_atual()))


def criar_custo(fornecedor, dados, *, confirmado=False):
    """Lança o custo (mock 3–5, 13–18). Mês passado → `PedeConfirmacao` até o dono
    confirmar (quadros 15 e 16)."""
    d = _conferir(fornecedor, dados)
    afetados = meses_de_um_custo_novo(dados.frequencia, dados.mes)
    if afetados and not confirmado:
        raise PedeConfirmacao(afetados)
    with transaction.atomic():
        custo = CustoFornecedor.objects.create(
            fornecedor=fornecedor,
            descricao=dados.descricao,
            categoria=dados.categoria,
            frequencia=dados.frequencia,
            destino=d.destino,
            rateio=d.rateio,
            todas_as_vans=d.todas,
        )
        trecho = TrechoCusto.objects.create(custo=custo, mes_inicio=dados.mes, valor_centavos=dados.valor_centavos)
        _gravar_vans(custo, d.vans)
        _gravar_partes(trecho, d.partes)
    return custo


# ─── Editar o mensal ───


def _trechos(custo):
    return list(custo.trechos.prefetch_related("partes").order_by("mes_inicio"))


def meses_da_edicao_mensal(custo, a_partir_de, valor_centavos, partes=None):
    """Os meses passados cujo valor muda: de `a_partir_de` até a próxima mudança que
    já existe (ou o encerramento), onde o valor de hoje — ou, no valor por van, a
    parte de alguma van — é outro (mock 19, 20)."""
    trechos = _trechos(custo)
    proximo = next((t.mes_inicio for t in trechos if t.mes_inicio > a_partir_de), None)
    fim = min(m for m in (proximo, custo.mes_encerramento, mes_atual()) if m is not None)
    novo = (valor_centavos, partes or {})

    def hoje(m):
        trecho = trecho_no_mes(custo, m, trechos)
        return (
            trecho.valor_centavos if trecho else None,
            partes_do_trecho(trecho) if partes else {},
        )

    return [m for m in meses_entre(a_partir_de, fim) if hoje(m) != novo]


def primeiro_mes(custo):
    trecho = custo.trechos.order_by("mes_inicio").first()
    return trecho.mes_inicio if trecho else None


def editar_mensal(
    custo,
    *,
    descricao,
    categoria,
    valor_centavos,
    a_partir_de,
    partes=None,
    confirmado=False,
):
    """Mock 7, 19, 20: o valor novo vale de `a_partir_de` até a próxima mudança que
    já existir; descrição e categoria valem para o custo inteiro (não mudam o
    resultado). Para onde o custo vai não muda aqui — ver o Plano da T-036. No valor
    por van, `partes` ({van_id: centavos}) são as partes das vans do custo a partir do
    mesmo mês, e somam o valor."""
    if custo.frequencia != CustoFornecedor.Frequencia.MENSAL:
        raise ValueError("Só o custo que repete é editado a partir de um mês.")
    dados = DadosDoCusto(
        descricao=descricao,
        valor_centavos=valor_centavos,
        frequencia=custo.frequencia,
        mes=a_partir_de,
        categoria=categoria,
    )
    erros = _erros_de_texto_e_valor(dados)
    inicio = primeiro_mes(custo)
    if a_partir_de is None:
        erros["mes"] = ESCOLHA
    elif inicio is not None and a_partir_de < inicio:
        erros["mes"] = f"Este custo começou em {nome_do_mes(inicio)}: escolha um mês a partir dele."
    elif custo.mes_encerramento is not None and a_partir_de >= custo.mes_encerramento:
        erros["mes"] = "Este custo parou de repetir antes deste mês. Para voltar a ter o custo, crie um novo."
    por_van = custo.rateio == CustoFornecedor.Rateio.VALOR_POR_VAN
    if por_van:
        vans = list(custo.vans.order_by("id"))
        if not vans:
            erros["partes"] = "Este custo perdeu as vans dele. Pare de repetir e crie de novo."
        partes = _conferir_partes(partes or {}, vans, dados.valor_centavos, erros)
    else:
        partes = {}
    if erros:
        raise RespostasFaltando(erros)
    afetados = _passados(meses_da_edicao_mensal(custo, a_partir_de, dados.valor_centavos, partes))
    if afetados and not confirmado:
        raise PedeConfirmacao(afetados)
    with transaction.atomic():
        custo.descricao = dados.descricao
        custo.categoria = dados.categoria
        custo.save(update_fields=["descricao", "categoria", "atualizado_em"])
        trecho, _ = TrechoCusto.objects.update_or_create(
            custo=custo,
            mes_inicio=a_partir_de,
            defaults={"valor_centavos": dados.valor_centavos},
        )
        if por_van:
            _gravar_partes(trecho, partes)
    return custo


# ─── Parar de repetir ───


def efeito_de_parar(custo, a_partir_de):
    """`(meses passados que perdem o custo, trechos que saem junto)` — mock 8, 21."""
    fim = min(m for m in (custo.mes_encerramento, mes_atual()) if m is not None)
    trechos = _trechos(custo)
    perdem = [m for m in meses_entre(a_partir_de, fim) if valor_no_mes(custo, m, trechos) is not None]
    removidos = [t for t in trechos if t.mes_inicio >= a_partir_de]
    return perdem, removidos


def parar_de_repetir(custo, a_partir_de, *, confirmado=False):
    """Encerra o mensal a partir de `a_partir_de` (o primeiro mês sem o custo).
    Pede confirmação SEMPRE (mock 8, 21): o botão é vermelho e a frase diz até quando
    o custo fica e quais mudanças marcadas saem. Não existe "retomar"."""
    if custo.frequencia != CustoFornecedor.Frequencia.MENSAL:
        raise ValueError("Só o custo que repete para de repetir.")
    inicio = primeiro_mes(custo)
    if a_partir_de is None:
        raise RespostasFaltando({"mes": ESCOLHA})
    if inicio is not None and a_partir_de < inicio:
        raise RespostasFaltando({"mes": f"Este custo começou em {nome_do_mes(inicio)}."})
    if custo.mes_encerramento is not None and a_partir_de >= custo.mes_encerramento:
        raise RespostasFaltando({"mes": "Este custo já não repete neste mês."})
    perdem, removidos = efeito_de_parar(custo, a_partir_de)
    if not confirmado:
        raise PedeConfirmacao(perdem, removidos)
    with transaction.atomic():
        TrechoCusto.objects.filter(custo=custo, mes_inicio__gte=a_partir_de).delete()
        custo.mes_encerramento = a_partir_de
        custo.save(update_fields=["mes_encerramento", "atualizado_em"])
    return custo


# ─── O avulso: editar e apagar ───


def mes_do_avulso(custo):
    return primeiro_mes(custo)


def editar_avulso(custo, dados, *, confirmado=False):
    """Mock 9: no custo de um mês só tudo é editável, inclusive o mês e a van. Pede
    confirmação quando o mês antigo ou o novo já passou e o resultado muda."""
    if custo.frequencia != CustoFornecedor.Frequencia.AVULSO:
        raise ValueError("Só o custo de um mês só é editado inteiro.")
    dados.frequencia = CustoFornecedor.Frequencia.AVULSO
    antigo_mes = mes_do_avulso(custo)
    # O limite da entrada vale para o mês novo; o mês que já estava lançado segue.
    d = _conferir(custo.fornecedor, dados, conferir_entrada=dados.mes != antigo_mes)
    trecho = custo.trechos.prefetch_related("partes").get()
    antes = (
        antigo_mes,
        trecho.valor_centavos,
        custo.destino,
        custo.rateio,
        custo.todas_as_vans,
        _ids_das_vans(custo),
        partes_do_trecho(trecho),
    )
    depois = (
        dados.mes,
        dados.valor_centavos,
        d.destino,
        d.rateio,
        d.todas,
        sorted(v.pk for v in d.vans),
        d.partes,
    )
    afetados = _passados(sorted({antigo_mes, dados.mes})) if antes != depois else []
    if afetados and not confirmado:
        raise PedeConfirmacao(afetados)
    with transaction.atomic():
        custo.descricao = dados.descricao
        custo.categoria = dados.categoria
        custo.destino = d.destino
        custo.rateio = d.rateio
        custo.todas_as_vans = d.todas
        custo.save()
        custo.trechos.update(mes_inicio=dados.mes, valor_centavos=dados.valor_centavos)
        _gravar_vans(custo, d.vans)
        _gravar_partes(trecho, d.partes)
    return custo


def _ids_das_vans(custo):
    return sorted(custo.divisao.values_list("van_id", flat=True))


def apagar_avulso(custo, *, confirmado=False):
    """Mock 10: apagar pede confirmação sempre, com o valor e o mês; num mês que já
    passou a frase diz que muda o resultado dele."""
    if custo.frequencia != CustoFornecedor.Frequencia.AVULSO:
        raise ValueError("O custo que repete para de repetir; não se apaga.")
    if not confirmado:
        raise PedeConfirmacao(_passados([mes_do_avulso(custo)]))
    custo.delete()


__all__ = [
    "DadosDoCusto",
    "PedeConfirmacao",
    "RespostasFaltando",
    "apagar_avulso",
    "criar_custo",
    "editar_avulso",
    "editar_mensal",
    "efeito_de_parar",
    "mes_de_entrada",
    "parar_de_repetir",
    "partes_do_trecho",
    "proximo_mes",
    "trecho_no_mes",
    "valor_no_mes",
]
