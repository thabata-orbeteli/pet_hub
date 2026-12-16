"""Resultado do mês e custos do pet shop — as telas do dono (T-036).

`docs/arch/telas.md` §17.11.15 · `docs/arch/modelagem-dados.md` §3.9.4–3.9.6 · mocks
`resultado-do-mes.html` (R1–R7) e `custos-pet-shop.html` (1–21, D1–D3, T1–T2). **Só o
dono** (`docs/arch/seguranca-lgpd.md` §16.2): `unidade_do_dono` dá 403 ao `OPERADOR`.
O custo é buscado pelo `uuid` DENTRO da unidade do dono (§16.1): o de outra empresa
é 404.

As regras moram em `financeiro.services` (§4.1); aqui se lê o formulário, chama e
desenha. O passado pede confirmação (`PedeConfirmacao`): a tela volta com o
formulário preenchido e a janela *"Salvar custo em outubro?"* aberta, e o botão dela
reenvia com `confirmado=sim`.
"""

import re
import uuid
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from contas.acesso import aceite_do_dono, exige_membro, unidade_do_dono
from fornecedores.models import Fornecedor

from .models import CategoriaCusto, CustoFornecedor
from .services.relatorio import PERIODOS as PERIODOS_DO_RELATORIO
from .services.relatorio import relatorio as relatorio_do_periodo
from .services.custos import (
    DadosDoCusto,
    PedeConfirmacao,
    RespostasFaltando,
    apagar_avulso,
    criar_custo,
    editar_avulso,
    editar_mensal,
    efeito_de_parar,
    mes_de_entrada,
    parar_de_repetir,
    pergunta_a_van,
    pergunta_de_onde,
    partes_do_trecho,
    primeiro_mes,
    trecho_no_mes,
    valor_no_mes,
    vans_do_formulario,
)
from .services.lista import lista_do_mes, texto_da_divisao
from .services.meses import (
    ler_mes,
    lista_de_meses,
    mes_atual,
    meses_entre,
    nome_curto,
    nome_do_mes,
    proximo_mes,
    somar_meses,
)
from .services.resultado import resultado_do_mes

# Quantos meses à frente os seletores de mês oferecem.
MESES_A_FRENTE = 12

# *"1.500"*, *"1.500,00"*, *"1500"*, *"49,90"*, *"49.9"*.
_MILHAR = re.compile(r"^\d{1,3}(\.\d{3})+(,\d{1,2})?$")
_SIMPLES = re.compile(r"^\d{1,7}([.,]\d{1,2})?$")


def centavos(texto):
    """O valor que o dono digitou → centavos; vazio ou inválido → `None` (o serviço
    diz *"Digite o valor."*). Aceita o ponto de milhar, que custo tem (*"R$ 1.500"*)."""
    texto = (texto or "").strip().removeprefix("R$").strip()
    if _MILHAR.match(texto):
        texto = texto.replace(".", "")
    elif not _SIMPLES.match(texto):
        return None
    try:
        return int((Decimal(texto.replace(",", ".")) * 100).to_integral_value())
    except InvalidOperation:
        return None


def _uuid(valor):
    try:
        return uuid.UUID(valor or "")
    except ValueError:
        return None


def _mes_pedido(request):
    return ler_mes(request.GET.get("mes") or request.POST.get("mes_da_lista")) or mes_atual()


def _url(nome, fornecedor, mes, *args):
    return f"{reverse(nome, args=args)}?unidade={fornecedor.uuid}&mes={mes:%Y-%m}"


def _custo(fornecedor, custo_uuid):
    custo = (
        CustoFornecedor.objects.filter(fornecedor=fornecedor, uuid=custo_uuid)
        .prefetch_related("trechos", "divisao")
        .first()
    )
    if custo is None:
        raise Http404
    return custo


def _navegacao(fornecedor, mes, nome):
    anterior = somar_meses(mes, -1)
    seguinte = proximo_mes(mes)
    return {
        "mes_anterior": _url(nome, fornecedor, anterior) if anterior >= mes_de_entrada(fornecedor) else "",
        "mes_seguinte": _url(nome, fornecedor, seguinte)
        if seguinte <= somar_meses(mes_atual(), MESES_A_FRENTE)
        else "",
    }


# ─── Resultado do mês ───


@exige_membro
@aceite_do_dono
def resultado(request):
    fornecedor = unidade_do_dono(request)
    mes = _mes_pedido(request)
    return render(
        request,
        "financeiro/resultado.html",
        {
            "fornecedor": fornecedor,
            "movel": fornecedor.tipo == Fornecedor.Tipo.MOVEL,
            "mes": mes,
            "nome_do_mes": nome_do_mes(mes),
            "mes_curto": nome_curto(mes),
            "r": resultado_do_mes(fornecedor, mes),
            "url_custos": _url("custos", fornecedor, mes),
            "url_relatorio": f"{reverse('relatorio')}?unidade={fornecedor.uuid}",
            **_navegacao(fornecedor, mes, "resultado_do_mes"),
        },
    )


# ─── Relatório (T-035) ───


@exige_membro
@aceite_do_dono
def relatorio(request):
    """Ra–Rc, R2a–R2c — `?periodo=hoje|semana|mes`. Só o dono (§16.2): o OPERADOR
    não vê dinheiro."""
    fornecedor = unidade_do_dono(request)
    r = relatorio_do_periodo(fornecedor, request.GET.get("periodo", "mes"))
    return render(
        request,
        "financeiro/relatorio.html",
        {
            "fornecedor": fornecedor,
            "movel": fornecedor.tipo == Fornecedor.Tipo.MOVEL,
            "r": r,
            "periodos": PERIODOS_DO_RELATORIO.items(),
            "url_resultado": f"{reverse('resultado_do_mes')}?unidade={fornecedor.uuid}",
        },
    )


# ─── A lista de custos ───


@exige_membro
@aceite_do_dono
def custos(request):
    fornecedor = unidade_do_dono(request)
    mes = _mes_pedido(request)
    grupos = lista_do_mes(fornecedor, mes)
    return render(
        request,
        "financeiro/custos.html",
        {
            "fornecedor": fornecedor,
            "mes": mes,
            "nome_do_mes": nome_do_mes(mes),
            "mes_curto": nome_curto(mes),
            "mes_passou": mes < mes_atual(),
            "grupos": grupos,
            "total": sum(g.total for g in grupos),
            "url_novo": _url("custo_novo", fornecedor, mes),
            "url_resultado": _url("resultado_do_mes", fornecedor, mes),
            **_navegacao(fornecedor, mes, "custos"),
        },
    )


# ─── O formulário ───


def _opcoes_de_mes(desde, ate):
    return [(f"{m:%Y-%m}", nome_do_mes(m).capitalize()) for m in meses_entre(desde, proximo_mes(ate))]


def _partes_do_post(vans, post):
    """*"Valor por van"*: o campo `parte_<uuid da van>` de cada van → {van_id: centavos}."""
    return {v.pk: centavos(post.get(f"parte_{v.uuid}")) for v in vans}


def _dados_do_post(fornecedor, post):
    """*"De qual van?"* chega como `onde`: o uuid de uma van (direto nela) ou
    `EMPRESA`. Van de outra unidade não é achada (§16.1). No Pet Shop, `destino`.
    *"Entre quais vans?"* chega como `quem`: `todas` ou `marcadas` (as `vans`)."""
    unidade = fornecedor.vans.all()
    onde = post.get("onde") or ""
    destino = post.get("destino") or None
    vans = []
    if onde == CustoFornecedor.Destino.EMPRESA:
        destino = CustoFornecedor.Destino.EMPRESA
        pedidas = {u for u in (_uuid(v) for v in post.getlist("vans")) if u is not None}
        vans = list(unidade.filter(uuid__in=pedidas).order_by("id")) if pedidas else []
    elif _uuid(onde) is not None:
        destino = CustoFornecedor.Destino.VAN
        vans = list(unidade.filter(uuid=_uuid(onde)))
    dividir = {"sim": True, "nao": False}.get(post.get("dividir"))
    todas = {"todas": True, "marcadas": False}.get(post.get("quem"))
    return DadosDoCusto(
        descricao=post.get("descricao", ""),
        valor_centavos=centavos(post.get("valor")),
        frequencia=post.get("frequencia") or None,
        mes=ler_mes(post.get("mes")),
        destino=destino,
        vans=vans,
        dividir=dividir,
        rateio=post.get("rateio") or None,
        categoria=post.get("categoria") or None,
        todas=todas,
        partes=_partes_do_post(vans, post),
    )


def _campos_do_custo(custo, mes_da_lista):
    """O formulário preenchido com o custo salvo (editar)."""
    trechos = sorted(custo.trechos.all(), key=lambda t: t.mes_inicio)
    ids = {d.van_id for d in custo.divisao.all()}
    mes = trechos[0].mes_inicio if custo.frequencia == CustoFornecedor.Frequencia.AVULSO else mes_da_lista
    trecho = trecho_no_mes(custo, mes, trechos) or (trechos[-1] if trechos else None)
    valor = trecho.valor_centavos if trecho else None
    partes = partes_do_trecho(trecho)
    dividido = custo.rateio != CustoFornecedor.Rateio.NENHUM
    return {
        "descricao": custo.descricao,
        "valor": _reais_no_campo(valor),
        "frequencia": custo.frequencia,
        "mes": f"{mes:%Y-%m}",
        "destino": custo.destino,
        "onde": _onde(custo),
        "vans": {str(v.uuid) for v in custo.vans.all() if v.pk in ids},
        "dividir": ""
        if custo.destino != CustoFornecedor.Destino.EMPRESA
        else ("nao" if custo.rateio == "NENHUM" else "sim"),
        "rateio": custo.rateio if custo.rateio != "NENHUM" else "",
        "quem": ("todas" if custo.todas_as_vans else "marcadas") if dividido else "",
        "partes": {str(v.uuid): _reais_no_campo(partes[v.pk]) for v in custo.vans.all() if v.pk in partes},
        "categoria": custo.categoria,
    }


def _onde(custo):
    if custo.destino == CustoFornecedor.Destino.EMPRESA:
        return CustoFornecedor.Destino.EMPRESA
    if custo.destino == CustoFornecedor.Destino.VAN:
        van = custo.vans.first()
        return str(van.uuid) if van else ""
    return ""


def _reais_no_campo(valor):
    if not valor:
        return ""
    inteiros, resto = divmod(valor, 100)
    return f"{inteiros:,}".replace(",", ".") + (f",{resto:02d}" if resto else "")


def _campos_do_post(post):
    return {
        "descricao": post.get("descricao", ""),
        "valor": post.get("valor", ""),
        "frequencia": post.get("frequencia", ""),
        "mes": post.get("mes", ""),
        "destino": post.get("destino", ""),
        "onde": post.get("onde", ""),
        "vans": set(post.getlist("vans")),
        "dividir": post.get("dividir", ""),
        "rateio": post.get("rateio", ""),
        "quem": post.get("quem", ""),
        "partes": {k.removeprefix("parte_"): v for k, v in post.items() if k.startswith("parte_")},
        "categoria": post.get("categoria", ""),
    }


def _contexto_do_form(fornecedor, mes_da_lista, campos, *, custo=None, erros=None, confirmar=None):
    entrada = mes_de_entrada(fornecedor)
    limite = somar_meses(mes_atual(), MESES_A_FRENTE)
    vans = vans_do_formulario(fornecedor)
    contexto = {
        "fornecedor": fornecedor,
        "custo": custo,
        "mes_da_lista": mes_da_lista,
        "nome_do_mes": nome_do_mes(mes_da_lista),
        "campos": campos,
        "erros": erros or {},
        "faltas": len(erros or {}),
        "confirmar": confirmar,
        "mensal_salvo": custo is not None and custo.frequencia == CustoFornecedor.Frequencia.MENSAL,
        "frequencias": CustoFornecedor.Frequencia.choices,
        "opcoes_dividir": [("nao", "Não dividir"), ("sim", "Dividir entre")],
        "opcoes_quem": [
            ("todas", "Todas as vans ativas"),
            ("marcadas", "Só as que eu marcar"),
        ],
        "opcoes_rateio": [
            (CustoFornecedor.Rateio.IGUAL, "Igual"),
            (CustoFornecedor.Rateio.POR_FATURAMENTO, "Pelo faturamento"),
            (CustoFornecedor.Rateio.VALOR_POR_VAN, "Valor por van"),
        ],
        "opcoes_de_onde": [
            (CustoFornecedor.Destino.LOJA, "Da loja"),
            (CustoFornecedor.Destino.TAXI_DOG, "Do taxi dog"),
        ],
        "categorias": CategoriaCusto.choices,
        "pergunta_a_van": pergunta_a_van(fornecedor),
        "pergunta_de_onde": pergunta_de_onde(fornecedor),
        "vans": vans,
        "meses": _opcoes_de_mes(entrada, limite),
        "url_lista": _url("custos", fornecedor, mes_da_lista),
    }
    if custo is not None and custo.frequencia == CustoFornecedor.Frequencia.MENSAL:
        inicio = primeiro_mes(custo) or entrada
        fim = somar_meses(custo.mes_encerramento, -1) if custo.mes_encerramento else limite
        contexto["meses_da_edicao"] = _opcoes_de_mes(inicio, max(fim, inicio))
        contexto["meses_para_parar"] = _opcoes_de_mes(inicio, max(fim, inicio))
        contexto["desde"] = nome_do_mes(inicio)
        contexto["trechos"] = _trechos_para_mostrar(custo)
        contexto["texto_do_destino"] = _texto_do_destino(custo)
        if custo.rateio == CustoFornecedor.Rateio.VALOR_POR_VAN:
            # No valor por van, a edição pede a parte de cada van do custo.
            contexto["vans_das_partes"] = list(custo.vans.order_by("id"))
    return contexto


def _texto_do_destino(custo):
    vans = list(custo.vans.order_by("id"))
    if custo.destino == CustoFornecedor.Destino.VAN:
        return vans[0].apelido if vans else "Da van"
    if custo.destino == CustoFornecedor.Destino.EMPRESA:
        if custo.rateio == CustoFornecedor.Rateio.VALOR_POR_VAN:
            # As partes mudam por mês: aqui só quem divide; os valores estão no formulário.
            return f"Da empresa · {', '.join(v.apelido for v in vans)} · valor por van"
        return f"Da empresa · {texto_da_divisao(custo, vans)}"
    return custo.get_destino_display()


def _trechos_para_mostrar(custo):
    """*"Valores deste custo"* (mock 19): cada trecho com os meses que cobre."""
    trechos = sorted(custo.trechos.all(), key=lambda t: t.mes_inicio)
    atual = mes_atual()
    linhas = []
    for i, trecho in enumerate(trechos):
        fim = trechos[i + 1].mes_inicio if i + 1 < len(trechos) else custo.mes_encerramento
        if fim is None:
            periodo = f"A partir de {nome_do_mes(trecho.mes_inicio)}"
        else:
            meses = meses_entre(trecho.mes_inicio, fim)
            periodo = (
                nome_do_mes(meses[0]).capitalize()
                if len(meses) == 1
                else (f"{nome_do_mes(meses[0]).capitalize()} a {nome_do_mes(meses[-1])}")
            )
        e_atual = trecho.mes_inicio <= atual and (fim is None or atual < fim)
        linhas.append({"periodo": periodo, "valor": trecho.valor_centavos, "atual": e_atual})
    return linhas


def _confirmacao_de_salvar(meses, titulo):
    return {
        "titulo": titulo,
        "frase": f"Isso muda o resultado de {lista_de_meses(meses)}.",
    }


@exige_membro
@require_http_methods(["GET", "POST"])
@aceite_do_dono
def custo_novo(request):
    fornecedor = unidade_do_dono(request)
    mes_da_lista = _mes_pedido(request)
    if request.method == "GET":
        campos = {"mes": f"{mes_da_lista:%Y-%m}", "vans": set()}
        return render(
            request,
            "financeiro/custo_form.html",
            _contexto_do_form(fornecedor, mes_da_lista, campos),
        )
    dados = _dados_do_post(fornecedor, request.POST)
    try:
        custo = criar_custo(fornecedor, dados, confirmado=request.POST.get("confirmado") == "sim")
    except RespostasFaltando as e:
        contexto = _contexto_do_form(fornecedor, mes_da_lista, _campos_do_post(request.POST), erros=e.erros)
        return render(request, "financeiro/custo_form.html", contexto)
    except PedeConfirmacao as e:
        quando = (
            f"em {nome_do_mes(dados.mes)}" if dados.frequencia == "AVULSO" else f"a partir de {nome_do_mes(dados.mes)}"
        )
        confirmar = _confirmacao_de_salvar(e.meses, f"Salvar custo {quando}?")
        if dados.frequencia == "MENSAL":
            confirmar["depois"] = f"De {nome_do_mes(mes_atual())} em diante, repete todo mês."
        contexto = _contexto_do_form(fornecedor, mes_da_lista, _campos_do_post(request.POST), confirmar=confirmar)
        return render(request, "financeiro/custo_form.html", contexto)
    mes = dados.mes if dados.mes > mes_da_lista or custo.frequencia == "AVULSO" else mes_da_lista
    messages.success(request, f"Custo salvo. Já entra no resultado de {nome_do_mes(dados.mes)}.")
    return redirect(_url("custos", fornecedor, mes))


@exige_membro
@require_http_methods(["GET", "POST"])
@aceite_do_dono
def custo_editar(request, custo_uuid):
    fornecedor = unidade_do_dono(request)
    custo = _custo(fornecedor, custo_uuid)
    mes_da_lista = _mes_pedido(request)
    mensal = custo.frequencia == CustoFornecedor.Frequencia.MENSAL
    if request.method == "GET":
        campos = _campos_do_custo(custo, mes_da_lista)
        if mensal:
            campos["mes"] = f"{max(mes_da_lista, primeiro_mes(custo) or mes_da_lista):%Y-%m}"
        return render(
            request,
            "financeiro/custo_form.html",
            _contexto_do_form(fornecedor, mes_da_lista, campos, custo=custo),
        )

    confirmado = request.POST.get("confirmado") == "sim"
    campos = _campos_do_post(request.POST)
    try:
        if mensal:
            a_partir_de = ler_mes(request.POST.get("mes"))
            editar_mensal(
                custo,
                descricao=request.POST.get("descricao", ""),
                categoria=request.POST.get("categoria") or None,
                valor_centavos=centavos(request.POST.get("valor")),
                a_partir_de=a_partir_de,
                partes=_partes_do_post(custo.vans.all(), request.POST),
                confirmado=confirmado,
            )
            mes_salvo = a_partir_de
        else:
            dados = _dados_do_post(fornecedor, request.POST)
            editar_avulso(custo, dados, confirmado=confirmado)
            mes_salvo = dados.mes
    except RespostasFaltando as e:
        contexto = _contexto_do_form(fornecedor, mes_da_lista, campos, custo=custo, erros=e.erros)
        return render(request, "financeiro/custo_form.html", contexto)
    except PedeConfirmacao as e:
        mes = ler_mes(request.POST.get("mes"))
        valor = centavos(request.POST.get("valor"))
        if mensal:
            titulo = f"Salvar R$ {_reais_no_campo(valor)} a partir de {nome_do_mes(mes)}?"
        else:
            titulo = "Salvar as mudanças?"
        confirmar = _confirmacao_de_salvar(e.meses, titulo)
        contexto = _contexto_do_form(fornecedor, mes_da_lista, campos, custo=custo, confirmar=confirmar)
        return render(request, "financeiro/custo_form.html", contexto)
    messages.success(request, f"Custo salvo. Já entra no resultado de {nome_do_mes(mes_salvo)}.")
    return redirect(_url("custos", fornecedor, mes_da_lista))


@exige_membro
@require_http_methods(["GET", "POST"])
@aceite_do_dono
def custo_parar(request, custo_uuid):
    """Mock 8, 21: *"Parar a partir de qual mês?"* e a confirmação, que diz até quando
    o custo fica e quais mudanças marcadas saem junto."""
    fornecedor = unidade_do_dono(request)
    custo = _custo(fornecedor, custo_uuid)
    if custo.frequencia != CustoFornecedor.Frequencia.MENSAL:
        raise Http404
    mes_da_lista = _mes_pedido(request)
    a_partir_de = ler_mes(request.GET.get("a_partir_de") or request.POST.get("a_partir_de")) or proximo_mes(mes_atual())
    erro = ""
    if request.method == "POST":
        try:
            parar_de_repetir(custo, a_partir_de, confirmado=request.POST.get("confirmado") == "sim")
        except RespostasFaltando as e:
            erro = e.erros.get("mes", "")
        except PedeConfirmacao:
            pass
        else:
            messages.success(
                request,
                f"“{custo.descricao}” parou de repetir a partir de {nome_do_mes(a_partir_de)}.",
            )
            return redirect(_url("custos", fornecedor, mes_da_lista))
    inicio = primeiro_mes(custo) or mes_de_entrada(fornecedor)
    perdem, removidos = efeito_de_parar(custo, a_partir_de) if a_partir_de >= inicio else ([], [])
    ultimo = somar_meses(a_partir_de, -1)
    return render(
        request,
        "financeiro/custo_parar.html",
        {
            "fornecedor": fornecedor,
            "custo": custo,
            "mes_da_lista": mes_da_lista,
            "a_partir_de": f"{a_partir_de:%Y-%m}",
            "meses": _opcoes_de_mes(inicio, somar_meses(mes_atual(), MESES_A_FRENTE)),
            "ate": nome_do_mes(ultimo) if ultimo >= inicio else "",
            "valor_ate": valor_no_mes(custo, ultimo) if ultimo >= inicio else None,
            "perdem": lista_de_meses(perdem),
            "removidos": [
                (nome_do_mes(t.mes_inicio), t.valor_centavos) for t in removidos if t.mes_inicio > mes_atual()
            ],
            "erro": erro,
            "url_voltar": _url("custo_editar", fornecedor, mes_da_lista, custo.uuid),
            "url_lista": _url("custos", fornecedor, mes_da_lista),
        },
    )


@exige_membro
@require_http_methods(["GET", "POST"])
@aceite_do_dono
def custo_apagar(request, custo_uuid):
    """Mock 10: confirmação com o valor e o mês; num mês que já passou, a frase diz
    que muda o resultado dele. Só o avulso se apaga."""
    fornecedor = unidade_do_dono(request)
    custo = _custo(fornecedor, custo_uuid)
    if custo.frequencia != CustoFornecedor.Frequencia.AVULSO:
        raise Http404
    mes_da_lista = _mes_pedido(request)
    trecho = custo.trechos.get()
    if request.method == "POST" and request.POST.get("confirmado") == "sim":
        apagar_avulso(custo, confirmado=True)
        messages.success(request, f"“{custo.descricao}” foi apagado.")
        return redirect(_url("custos", fornecedor, mes_da_lista))
    return render(
        request,
        "financeiro/custo_apagar.html",
        {
            "fornecedor": fornecedor,
            "custo": custo,
            "mes_da_lista": mes_da_lista,
            "valor": trecho.valor_centavos,
            "mes": nome_do_mes(trecho.mes_inicio),
            "mes_curto": nome_curto(trecho.mes_inicio),
            "passou": trecho.mes_inicio < mes_atual(),
            "url_voltar": _url("custo_editar", fornecedor, mes_da_lista, custo.uuid),
        },
    )
