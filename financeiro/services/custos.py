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
  plataforma** (item 6) — o `criado_em` da unidade.
"""

import dataclasses
import datetime

from django.db import transaction

from fornecedores.models import Fornecedor
from nucleo.tempo import fuso_parede

from ..models import CategoriaCusto, CustoFornecedor, CustoVan, TrechoCusto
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
    (*"Dividir entre"*); `rateio` é o *"Como?"* do dividido."""

    descricao: str = ""
    valor_centavos: int | None = None
    frequencia: str | None = None
    mes: datetime.date | None = None
    destino: str | None = None
    vans: list = dataclasses.field(default_factory=list)
    dividir: bool | None = None
    rateio: str | None = None
    categoria: str | None = None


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
    return (
        fornecedor.tipo == Fornecedor.Tipo.FIXO
        and fornecedor.taxi_dog_modo != Fornecedor.TaxiDogModo.NAO_OFERECE
    )


def valor_no_mes(custo, mes, trechos=None):
    """O valor do custo em `mes`, ou `None` quando ele não vale ali.

    Mensal: o trecho mais recente que começa até `mes`, antes do encerramento.
    Avulso: o único trecho, só no mês dele. `trechos` evita a consulta quando quem
    chama já carregou (o resultado do mês)."""
    trechos = sorted(trechos if trechos is not None else custo.trechos.all(), key=lambda t: t.mes_inicio)
    if custo.frequencia == CustoFornecedor.Frequencia.AVULSO:
        return next((t.valor_centavos for t in trechos if t.mes_inicio == mes), None)
    if custo.mes_encerramento is not None and mes >= custo.mes_encerramento:
        return None
    valor = None
    for trecho in trechos:
        if trecho.mes_inicio > mes:
            break
        valor = trecho.valor_centavos
    return valor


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
    """Devolve `(destino, rateio, vans, categoria)` já resolvidos, ou levanta
    `RespostasFaltando` com cada campo que falta."""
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

    destino, rateio, vans = _destino(fornecedor, dados, erros)
    if erros:
        raise RespostasFaltando(erros)
    return destino, rateio, vans, dados.categoria


def _destino(fornecedor, dados, erros):
    """Para onde o custo vai e entre quais vans divide (§3.9.4, itens 3 e 4)."""
    nenhum = CustoFornecedor.Rateio.NENHUM
    Destino = CustoFornecedor.Destino
    if fornecedor.tipo == Fornecedor.Tipo.FIXO:
        if not pergunta_de_onde(fornecedor):
            return Destino.LOJA, nenhum, []
        if dados.destino not in (Destino.LOJA, Destino.TAXI_DOG):
            erros["destino"] = ESCOLHA
            return None, nenhum, []
        return dados.destino, nenhum, []

    ativas = vans_do_formulario(fornecedor)
    # §16.1 — van de outra unidade nunca entra, mesmo que a view deixe passar.
    escolhidas = [v for v in dados.vans if v.fornecedor_id == fornecedor.pk]
    if len(ativas) == 1:
        return Destino.VAN, nenhum, ativas
    if not ativas:
        return Destino.EMPRESA, nenhum, []
    if dados.destino == Destino.VAN:
        if len(escolhidas) != 1:
            erros["destino"] = ESCOLHA
            return None, nenhum, []
        return Destino.VAN, nenhum, escolhidas
    if dados.destino != Destino.EMPRESA:
        erros["destino"] = ESCOLHA
        return None, nenhum, []
    if dados.dividir is None:
        erros["dividir"] = ESCOLHA
        return Destino.EMPRESA, nenhum, []
    if not dados.dividir:
        return Destino.EMPRESA, nenhum, []
    if len(escolhidas) < 2:
        erros["vans"] = "Marque duas vans ou mais. Para uma van só, escolha a van em “De qual van?”."
    if dados.rateio not in (CustoFornecedor.Rateio.IGUAL, CustoFornecedor.Rateio.POR_FATURAMENTO):
        erros["rateio"] = ESCOLHA
        return Destino.EMPRESA, nenhum, escolhidas
    return Destino.EMPRESA, dados.rateio, escolhidas


def _gravar_vans(custo, vans):
    CustoVan.objects.filter(custo=custo).delete()
    CustoVan.objects.bulk_create([CustoVan(custo=custo, van=v) for v in vans])


# ─── Lançar ───


def meses_de_um_custo_novo(frequencia, mes):
    """Os meses que já passaram e que o custo novo muda."""
    if frequencia == CustoFornecedor.Frequencia.AVULSO:
        return _passados([mes])
    return _passados(meses_entre(mes, mes_atual()))


def criar_custo(fornecedor, dados, *, confirmado=False):
    """Lança o custo (mock 3–5, 13–18). Mês passado → `PedeConfirmacao` até o dono
    confirmar (quadros 15 e 16)."""
    destino, rateio, vans, categoria = _conferir(fornecedor, dados)
    afetados = meses_de_um_custo_novo(dados.frequencia, dados.mes)
    if afetados and not confirmado:
        raise PedeConfirmacao(afetados)
    with transaction.atomic():
        custo = CustoFornecedor.objects.create(
            fornecedor=fornecedor,
            descricao=dados.descricao,
            categoria=categoria,
            frequencia=dados.frequencia,
            destino=destino,
            rateio=rateio,
        )
        TrechoCusto.objects.create(custo=custo, mes_inicio=dados.mes, valor_centavos=dados.valor_centavos)
        _gravar_vans(custo, vans)
    return custo


# ─── Editar o mensal ───


def _trechos(custo):
    return list(custo.trechos.order_by("mes_inicio"))


def meses_da_edicao_mensal(custo, a_partir_de, valor_centavos):
    """Os meses passados cujo valor muda: de `a_partir_de` até a próxima mudança que
    já existe (ou o encerramento), onde o valor de hoje é outro (mock 19, 20)."""
    trechos = _trechos(custo)
    proximo = next((t.mes_inicio for t in trechos if t.mes_inicio > a_partir_de), None)
    fim = min(m for m in (proximo, custo.mes_encerramento, mes_atual()) if m is not None)
    return [m for m in meses_entre(a_partir_de, fim) if valor_no_mes(custo, m, trechos) != valor_centavos]


def primeiro_mes(custo):
    trecho = custo.trechos.order_by("mes_inicio").first()
    return trecho.mes_inicio if trecho else None


def editar_mensal(custo, *, descricao, categoria, valor_centavos, a_partir_de, confirmado=False):
    """Mock 7, 19, 20: o valor novo vale de `a_partir_de` até a próxima mudança que
    já existir; descrição e categoria valem para o custo inteiro (não mudam o
    resultado). Para onde o custo vai não muda aqui — ver o Plano da T-036."""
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
    if erros:
        raise RespostasFaltando(erros)
    afetados = _passados(meses_da_edicao_mensal(custo, a_partir_de, dados.valor_centavos))
    if afetados and not confirmado:
        raise PedeConfirmacao(afetados)
    with transaction.atomic():
        custo.descricao = dados.descricao
        custo.categoria = dados.categoria
        custo.save(update_fields=["descricao", "categoria", "atualizado_em"])
        TrechoCusto.objects.update_or_create(
            custo=custo, mes_inicio=a_partir_de, defaults={"valor_centavos": dados.valor_centavos}
        )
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
    destino, rateio, vans, categoria = _conferir(
        custo.fornecedor, dados, conferir_entrada=dados.mes != antigo_mes
    )
    antes = (antigo_mes, custo.trechos.get().valor_centavos, custo.destino, custo.rateio, _ids_das_vans(custo))
    depois = (dados.mes, dados.valor_centavos, destino, rateio, sorted(v.pk for v in vans))
    afetados = _passados(sorted({antigo_mes, dados.mes})) if antes != depois else []
    if afetados and not confirmado:
        raise PedeConfirmacao(afetados)
    with transaction.atomic():
        custo.descricao = dados.descricao
        custo.categoria = categoria
        custo.destino = destino
        custo.rateio = rateio
        custo.save()
        custo.trechos.update(mes_inicio=dados.mes, valor_centavos=dados.valor_centavos)
        _gravar_vans(custo, vans)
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
    "proximo_mes",
    "valor_no_mes",
]
