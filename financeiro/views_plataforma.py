"""Custos da plataforma — a aba "Custos" do back-office (T-074).

`docs/arch/modelagem-dados.md` §3.9.7 · `docs/arch/telas.md` §17.11.19 item 25 · mock
`painel-equipe.html` P22–P26, T10–T11. **Só a dona**: superusuário com a permissão
"ver custos da plataforma" dada a ela (`contas.acesso.ve_custos_da_plataforma`). Quem
é da equipe e não tem a permissão vê o aviso da P26 (403, sem nenhum número); tutor,
dono e `OPERADOR` levam o 403 de sempre.

As regras moram em `financeiro.services.custos_plataforma` (§4.1); aqui se lê o
formulário, chama e desenha — o mesmo desenho das telas do custo do pet shop
(`financeiro.views`), sem unidade, van nem rateio.
"""

import functools

from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from agendamentos.services import backoffice
from contas.acesso import exige_superusuario, ve_custos_da_plataforma
from nucleo.tempo import agora

from .models import CategoriaCustoPlataforma, CustoPlataforma
from .services import custos_plataforma as servico
from .services.custos import PedeConfirmacao, RespostasFaltando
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
from .views import _reais_no_campo, centavos

# Quantos meses à frente e para trás os seletores de mês oferecem. Sem limite
# inferior na regra (§3.9.7 item 2): para trás vai até o primeiro custo, ou estes
# meses antes de hoje, o que vier antes.
MESES_A_FRENTE = 12
MESES_PARA_TRAS = 24

ABA = "custos"


# ─── Acesso ───


def _contexto(*, atualiza=True, **extra):
    return {
        "aba": ABA,
        "atualizado_em": agora(),
        "sem_atualizar": not atualiza,
        "contagens": backoffice.contagens(),
        **extra,
    }


def exige_custos_da_plataforma(view):
    """O back-office (superusuário) **e** a permissão própria (P26)."""

    @functools.wraps(view)
    @exige_superusuario
    def envolvida(request, *args, **kwargs):
        if not ve_custos_da_plataforma(request.user):
            return render(
                request,
                "equipe/custos_sem_permissao.html",
                _contexto(atualiza=False),
                status=403,
            )
        return view(request, *args, **kwargs)

    return envolvida


# ─── Apoio ───


def _limites(custos=None):
    """(o mês mais antigo, o mais distante) que a tela oferece."""
    atual = mes_atual()
    desde = servico.primeiro_mes_da_plataforma(custos)
    antes = somar_meses(atual, -MESES_PARA_TRAS)
    return (min(desde, antes) if desde else antes), somar_meses(atual, MESES_A_FRENTE)


def _mes_pedido(request, limites):
    mes = (
        ler_mes(request.GET.get("mes") or request.POST.get("mes_da_lista"))
        or mes_atual()
    )
    inicio, fim = limites
    return min(max(mes, inicio), fim)


def _categoria_pedida(request):
    categoria = request.GET.get("categoria") or ""
    return categoria if categoria in CategoriaCustoPlataforma.values else ""


def _url(nome, mes, *args, categoria=""):
    url = f"{reverse(nome, args=args)}?mes={mes:%Y-%m}"
    return f"{url}&categoria={categoria}" if categoria else url


def _custo(custo_uuid):
    custo = (
        CustoPlataforma.objects.filter(uuid=custo_uuid)
        .prefetch_related("trechos")
        .first()
    )
    if custo is None:
        raise Http404
    return custo


def _opcoes_de_mes(desde, ate):
    return [
        (f"{m:%Y-%m}", nome_do_mes(m).capitalize())
        for m in meses_entre(desde, proximo_mes(ate))
    ]


def _confirmacao(meses, titulo):
    return {
        "titulo": titulo,
        "frase": f"Isso muda o resultado de {lista_de_meses(meses)}.",
    }


# ─── A lista (P22, P25, T10) ───


@never_cache
@exige_custos_da_plataforma
@require_GET
def custos(request):
    lista = servico.custos_com_trechos()
    limites = _limites(lista)
    mes = _mes_pedido(request, limites)
    categoria = _categoria_pedida(request)
    grupos = servico.lista_do_mes(mes, categoria, custos=lista)
    r = servico.resumo(mes, custos=lista)
    anterior, seguinte = somar_meses(mes, -1), proximo_mes(mes)
    filtros = [("", "Todas"), *CategoriaCustoPlataforma.choices]
    return render(
        request,
        "equipe/custos.html",
        _contexto(
            mes=mes,
            nome_do_mes=nome_do_mes(mes),
            mes_curto=nome_curto(mes),
            mes_passou=mes < mes_atual(),
            grupos=grupos,
            total_filtrado=sum(g.total for g in grupos),
            categoria=categoria,
            nome_da_categoria=dict(CategoriaCustoPlataforma.choices).get(categoria, ""),
            filtros=[
                {
                    "valor": v,
                    "rotulo": r_,
                    "url": _url("equipe_custos", mes, categoria=v),
                    "escolhido": v == categoria,
                }
                for v, r_ in filtros
            ],
            r=r,
            desde=nome_do_mes(r.desde) if r.desde else "",
            algum_custo=bool(lista),
            url_novo=_url("equipe_custo_novo", mes),
            mes_anterior=_url("equipe_custos", anterior, categoria=categoria)
            if anterior >= limites[0]
            else "",
            mes_seguinte=_url("equipe_custos", seguinte, categoria=categoria)
            if seguinte <= limites[1]
            else "",
        ),
    )


# ─── O formulário (P23, P24, T11) ───


def _dados_do_post(post):
    return servico.DadosDoCustoPlataforma(
        descricao=post.get("descricao", ""),
        valor_centavos=centavos(post.get("valor")),
        frequencia=post.get("frequencia") or None,
        mes=ler_mes(post.get("mes")),
        categoria=post.get("categoria") or None,
    )


def _campos_do_post(post):
    return {
        k: post.get(k, "")
        for k in ("descricao", "valor", "frequencia", "mes", "categoria")
    }


def _campos_do_custo(custo, mes_da_lista):
    trechos = sorted(custo.trechos.all(), key=lambda t: t.mes_inicio)
    if custo.frequencia == servico.AVULSO:
        mes = trechos[0].mes_inicio
    else:
        mes = max(mes_da_lista, trechos[0].mes_inicio) if trechos else mes_da_lista
    trecho = servico.trecho_no_mes(custo, mes, trechos) or (
        trechos[-1] if trechos else None
    )
    return {
        "descricao": custo.descricao,
        "valor": _reais_no_campo(trecho.valor_centavos if trecho else None),
        "frequencia": custo.frequencia,
        "mes": f"{mes:%Y-%m}",
        "categoria": custo.categoria,
    }


def _trechos_para_mostrar(custo):
    """*"Valores deste custo"*: cada trecho com os meses que cobre."""
    trechos = sorted(custo.trechos.all(), key=lambda t: t.mes_inicio)
    atual = mes_atual()
    linhas = []
    for i, trecho in enumerate(trechos):
        fim = (
            trechos[i + 1].mes_inicio
            if i + 1 < len(trechos)
            else custo.mes_encerramento
        )
        if fim is None:
            periodo = f"A partir de {nome_do_mes(trecho.mes_inicio)}"
        else:
            meses = meses_entre(trecho.mes_inicio, fim)
            periodo = (
                nome_do_mes(meses[0]).capitalize()
                if len(meses) == 1
                else f"{nome_do_mes(meses[0]).capitalize()} a {nome_do_mes(meses[-1])}"
            )
        linhas.append(
            {
                "periodo": periodo,
                "valor": trecho.valor_centavos,
                "atual": trecho.mes_inicio <= atual and (fim is None or atual < fim),
            }
        )
    return linhas


def _contexto_do_form(mes_da_lista, campos, *, custo=None, erros=None, confirmar=None):
    inicio, fim = _limites()
    contexto = _contexto(
        atualiza=False,
        custo=custo,
        mes_da_lista=mes_da_lista,
        nome_do_mes=nome_do_mes(mes_da_lista),
        campos=campos,
        erros=erros or {},
        faltas=len(erros or {}),
        confirmar=confirmar,
        mensal_salvo=custo is not None and custo.frequencia == servico.MENSAL,
        frequencias=CustoPlataforma._meta.get_field("frequencia").choices,
        categorias=CategoriaCustoPlataforma.choices,
        meses=_opcoes_de_mes(inicio, fim),
        url_lista=_url("equipe_custos", mes_da_lista),
    )
    if contexto["mensal_salvo"]:
        primeiro = servico.primeiro_mes(custo) or inicio
        ultimo = (
            somar_meses(custo.mes_encerramento, -1) if custo.mes_encerramento else fim
        )
        contexto["meses_da_edicao"] = _opcoes_de_mes(primeiro, max(ultimo, primeiro))
        contexto["desde"] = nome_do_mes(primeiro)
        contexto["trechos"] = _trechos_para_mostrar(custo)
    return contexto


@never_cache
@exige_custos_da_plataforma
@require_http_methods(["GET", "POST"])
def custo_novo(request):
    mes_da_lista = _mes_pedido(request, _limites())
    if request.method == "GET":
        campos = {"mes": f"{mes_da_lista:%Y-%m}"}
        return render(
            request, "equipe/custo_form.html", _contexto_do_form(mes_da_lista, campos)
        )
    dados = _dados_do_post(request.POST)
    try:
        custo = servico.criar(dados, confirmado=request.POST.get("confirmado") == "sim")
    except RespostasFaltando as e:
        contexto = _contexto_do_form(
            mes_da_lista, _campos_do_post(request.POST), erros=e.erros
        )
        return render(request, "equipe/custo_form.html", contexto)
    except PedeConfirmacao as e:
        quando = (
            f"em {nome_do_mes(dados.mes)}"
            if dados.frequencia == servico.AVULSO
            else f"a partir de {nome_do_mes(dados.mes)}"
        )
        confirmar = _confirmacao(e.meses, f"Salvar custo {quando}?")
        if dados.frequencia == servico.MENSAL:
            confirmar["depois"] = (
                f"De {nome_do_mes(mes_atual())} em diante, repete todo mês."
            )
        contexto = _contexto_do_form(
            mes_da_lista, _campos_do_post(request.POST), confirmar=confirmar
        )
        return render(request, "equipe/custo_form.html", contexto)
    mes = (
        dados.mes
        if custo.frequencia == servico.AVULSO or dados.mes > mes_da_lista
        else mes_da_lista
    )
    messages.success(
        request, f"Custo salvo. Já entra nos custos de {nome_do_mes(dados.mes)}."
    )
    return redirect(_url("equipe_custos", mes))


@never_cache
@exige_custos_da_plataforma
@require_http_methods(["GET", "POST"])
def custo_editar(request, custo_uuid):
    custo = _custo(custo_uuid)
    mes_da_lista = _mes_pedido(request, _limites())
    mensal = custo.frequencia == servico.MENSAL
    if request.method == "GET":
        campos = _campos_do_custo(custo, mes_da_lista)
        return render(
            request,
            "equipe/custo_form.html",
            _contexto_do_form(mes_da_lista, campos, custo=custo),
        )
    dados = _dados_do_post(request.POST)
    confirmado = request.POST.get("confirmado") == "sim"
    campos = _campos_do_post(request.POST)
    campos["frequencia"] = custo.frequencia
    try:
        if mensal:
            servico.editar_mensal(custo, dados, confirmado=confirmado)
        else:
            servico.editar_avulso(custo, dados, confirmado=confirmado)
    except RespostasFaltando as e:
        contexto = _contexto_do_form(mes_da_lista, campos, custo=custo, erros=e.erros)
        return render(request, "equipe/custo_form.html", contexto)
    except PedeConfirmacao as e:
        if mensal:
            titulo = f"Salvar R$ {_reais_no_campo(dados.valor_centavos)} a partir de {nome_do_mes(dados.mes)}?"
        else:
            titulo = "Salvar as mudanças?"
        contexto = _contexto_do_form(
            mes_da_lista, campos, custo=custo, confirmar=_confirmacao(e.meses, titulo)
        )
        return render(request, "equipe/custo_form.html", contexto)
    messages.success(
        request, f"Custo salvo. Já entra nos custos de {nome_do_mes(dados.mes)}."
    )
    return redirect(_url("equipe_custos", mes_da_lista))


@never_cache
@exige_custos_da_plataforma
@require_http_methods(["GET", "POST"])
def custo_parar(request, custo_uuid):
    """*"Parar a partir de qual mês?"* e a confirmação, que diz até quando o custo fica
    e quais mudanças marcadas saem junto (a mesma do pet shop, quadro 8)."""
    custo = _custo(custo_uuid)
    if custo.frequencia != servico.MENSAL:
        raise Http404
    mes_da_lista = _mes_pedido(request, _limites())
    a_partir_de = ler_mes(
        request.GET.get("a_partir_de") or request.POST.get("a_partir_de")
    ) or proximo_mes(mes_atual())
    erro = ""
    if request.method == "POST":
        try:
            servico.parar_de_repetir(
                custo, a_partir_de, confirmado=request.POST.get("confirmado") == "sim"
            )
        except RespostasFaltando as e:
            erro = e.erros.get("mes", "")
        except PedeConfirmacao:
            pass
        else:
            messages.success(
                request,
                f"“{custo.descricao}” parou de repetir a partir de {nome_do_mes(a_partir_de)}.",
            )
            return redirect(_url("equipe_custos", mes_da_lista))
    inicio = servico.primeiro_mes(custo) or mes_atual()
    perdem, removidos = (
        servico.efeito_de_parar(custo, a_partir_de)
        if a_partir_de >= inicio
        else ([], [])
    )
    ultimo = somar_meses(a_partir_de, -1)
    return render(
        request,
        "equipe/custo_parar.html",
        _contexto(
            atualiza=False,
            custo=custo,
            mes_da_lista=mes_da_lista,
            a_partir_de=f"{a_partir_de:%Y-%m}",
            meses=_opcoes_de_mes(inicio, somar_meses(mes_atual(), MESES_A_FRENTE)),
            ate=nome_do_mes(ultimo) if ultimo >= inicio else "",
            valor_ate=servico.valor_no_mes(custo, ultimo) if ultimo >= inicio else None,
            perdem=lista_de_meses(perdem),
            removidos=[
                (nome_do_mes(t.mes_inicio), t.valor_centavos)
                for t in removidos
                if t.mes_inicio >= mes_atual()
            ],
            erro=erro,
            url_voltar=_url("equipe_custo_editar", mes_da_lista, custo.uuid),
        ),
    )


@never_cache
@exige_custos_da_plataforma
@require_http_methods(["GET", "POST"])
def custo_apagar(request, custo_uuid):
    """Confirmação com o valor e o mês; num mês que já passou, a frase diz que muda o
    resultado dele. Só o avulso se apaga."""
    custo = _custo(custo_uuid)
    if custo.frequencia != servico.AVULSO:
        raise Http404
    mes_da_lista = _mes_pedido(request, _limites())
    trecho = custo.trechos.get()
    if request.method == "POST" and request.POST.get("confirmado") == "sim":
        servico.apagar_avulso(custo, confirmado=True)
        messages.success(request, f"“{custo.descricao}” foi apagado.")
        return redirect(_url("equipe_custos", mes_da_lista))
    return render(
        request,
        "equipe/custo_apagar.html",
        _contexto(
            atualiza=False,
            custo=custo,
            mes_da_lista=mes_da_lista,
            valor=trecho.valor_centavos,
            mes_curto=nome_curto(trecho.mes_inicio),
            passou=trecho.mes_inicio < mes_atual(),
            url_voltar=_url("equipe_custo_editar", mes_da_lista, custo.uuid),
        ),
    )
