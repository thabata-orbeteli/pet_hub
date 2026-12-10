"""Catálogo do painel do dono — T-019 (`docs/arch/telas.md` §17.11.14, G24;
`catalogo.html` G1–G14). Três abas: *"Serviços e preços"* (o lote), *"Tabela
completa"* (a matriz, com o ajuste à mão) e *"O que atendo"* (condições, taxi dog e
*"Onde atende"*). Só o dono: o `OPERADOR` vê agenda, fila e taxi dog
(`seguranca-lgpd.md` §16.2). As regras moram nos serviços; a view lê o formulário,
chama e desenha (§4.1)."""

import uuid

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from contas.acesso import exige_membro
from contas.models import Membro
from fornecedores.models import AtendimentoRegiao, Fornecedor, PoliticaCondicao
from fornecedores.services import (
    CIDADE_INTEIRA,
    SO_ALGUNS_BAIRROS,
    AreaIncompleta,
    TaxiDogDeclarado,
    area_declarada,
    cidades_do_piloto,
    salvar_condicoes,
    salvar_onde_atende,
    salvar_taxi_dog,
)
from pets.models import Especie

from .formularios import CampoInvalido, centavos, minutos
from .models import PrecoServico
from .services import (
    BLOQUEADA,
    AcrescimoPelagem,
    CelulaNaoEditavel,
    LoteInvalido,
    PrecoETempo,
    ServicoDoLote,
    ajustar_celula,
    lote_da_tela,
    salvar_lote,
    tabela_completa,
)

MODOS = [
    (PrecoServico.Modo.COBRADO, "Cobro"),
    (PrecoServico.Modo.INCLUSO, "Incluso no banho"),
    (PrecoServico.Modo.NAO_OFERECE, "Não faço"),
]


MODOS_TAXI = [
    (Fornecedor.TaxiDogModo.NAO_OFERECE, "Não ofereço"),
    (Fornecedor.TaxiDogModo.COM_TAXA, "Ofereço com preço"),
    (Fornecedor.TaxiDogModo.INCLUSO, "Ofereço sem custo"),
]


def _painel(request):
    """O dono e a unidade da tela. `?unidade=<uuid>` escolhe entre as unidades que
    o `Membro` alcança (`.para(membro)`, §16.1); ausente ou de fora, vale a
    primeira — o seletor de unidade é step 2 (`roadmap.md` §8.19)."""
    membro = Membro.objects.select_related("empresa").filter(user=request.user).order_by("id").first()
    if membro is None or membro.papel != Membro.Papel.DONO:
        raise PermissionDenied
    unidades = Fornecedor.objects.para(membro).order_by("id")
    escolhida = request.GET.get("unidade") or request.POST.get("unidade") or ""
    fornecedor = None
    try:
        fornecedor = unidades.filter(uuid=uuid.UUID(escolhida)).first() if escolhida else None
    except ValueError:
        fornecedor = None
    fornecedor = fornecedor or unidades.first()
    if fornecedor is None:
        raise Http404
    return fornecedor


def _especie(request):
    valor = request.GET.get("especie") or request.POST.get("especie") or Especie.CAO
    return valor if valor in Especie.values else Especie.CAO


def _url(nome, fornecedor, **parametros):
    query = "&".join(f"{chave}={valor}" for chave, valor in {"unidade": fornecedor.uuid, **parametros}.items())
    return f"{reverse(nome)}?{query}"


def _contexto(fornecedor, aba, **extra):
    return {
        "fornecedor": fornecedor,
        "movel": fornecedor.tipo == Fornecedor.Tipo.MOVEL,
        "aba": aba,
        **extra,
    }


# ─── Serviços e preços (G1, G4, G5, G11) ───


def _ler_lote(post, tela):
    """O formulário do G1 → a entrada de `salvar_lote`. Erros de digitação voltam
    todos juntos, cada um com o nome do campo."""
    erros = []
    cobra = post.get("cobra_por_pelagem") == "sim"
    acrescimos = {}
    for pelagem in tela.pelagens:
        rotulo = pelagem.label
        try:
            mais_min = minutos(post.get(f"pelagem_{pelagem}_min"), f"{rotulo}, tempo a mais") or 0
            mais_valor = centavos(post.get(f"pelagem_{pelagem}_valor"), f"{rotulo}, valor a mais") or 0
        except CampoInvalido as erro:
            erros.append(str(erro))
            continue
        acrescimos[pelagem] = AcrescimoPelagem(minutos=mais_min, centavos=mais_valor)
    linhas = []
    for linha in tela.linhas:
        servico = linha.servico
        modo = post.get(f"modo_{servico.slug}", PrecoServico.Modo.NAO_OFERECE)
        if modo not in PrecoServico.Modo.values:
            modo = PrecoServico.Modo.NAO_OFERECE
        por_porte = {}
        for porte in tela.portes:
            try:
                preco = centavos(post.get(f"preco_{servico.slug}_{porte}"), f"{servico.nome}, {porte.label}, preço")
                tempo = minutos(post.get(f"tempo_{servico.slug}_{porte}"), f"{servico.nome}, {porte.label}, tempo")
            except CampoInvalido as erro:
                erros.append(str(erro))
                continue
            if preco is None and tempo is None:
                continue
            if modo != PrecoServico.Modo.NAO_OFERECE and (not preco or not tempo):
                erros.append(f"{servico.nome}, {porte.label}: falta o preço ou o tempo.")
                continue
            if preco and tempo:
                por_porte[porte] = PrecoETempo(preco, tempo)
        linhas.append(ServicoDoLote(servico, modo, por_porte))
    return cobra, acrescimos, linhas, erros


@require_http_methods(["GET", "POST"])
@exige_membro
def servicos_e_precos(request):
    fornecedor = _painel(request)
    especie = _especie(request)
    tela = lote_da_tela(fornecedor, especie)
    erros = []
    if request.method == "POST":
        if request.POST.get("recalcular") == "sim":
            # *"Recalcular esses também"* (G11): o lote gravado, de novo, sem manter
            # os ajustes à mão.
            linhas = [ServicoDoLote(linha.servico, linha.modo, linha.por_porte) for linha in tela.linhas]
            try:
                salvar_lote(
                    fornecedor, especie, tela.cobra_por_pelagem, tela.acrescimos, linhas, recalcular_ajustadas=True
                )
            except LoteInvalido as erro:
                messages.error(request, str(erro))
            else:
                messages.success(request, "Tabela recalculada. Os valores ajustados à mão foram substituídos.")
            return redirect(_url("catalogo_tabela", fornecedor, especie=especie))
        cobra, acrescimos, linhas, erros = _ler_lote(request.POST, tela)
        if not erros:
            try:
                mantidas = salvar_lote(fornecedor, especie, cobra, acrescimos, linhas)
            except LoteInvalido as erro:
                erros.append(str(erro))
            else:
                request.session["catalogo_mantidas"] = mantidas
                return redirect(_url("catalogo_tabela", fornecedor, especie=especie, gerada="sim"))
    return render(
        request,
        "catalogo/servicos_e_precos.html",
        _contexto(
            fornecedor,
            "servicos",
            campos=_campos_da_tela(tela, request.POST if erros else None),
            especie=especie,
            modos=MODOS,
            modos_banho=[m for m in MODOS if m[0] != PrecoServico.Modo.INCLUSO],
            erros=erros,
        ),
    )


def _reais(valor_centavos):
    """5000 → "50"; 4990 → "49,90" — o número como o dono digitaria."""
    if valor_centavos is None:
        return ""
    reais, resto = divmod(valor_centavos, 100)
    return f"{reais}" if resto == 0 else f"{reais},{resto:02d}"


def _campos_da_tela(tela, post=None):
    """O lote pronto para o template: cada campo com o nome e o texto a mostrar —
    o gravado, ou, na volta com erro, o que o dono digitou (nunca o perde)."""

    def valor(nome, gravado):
        return post.get(nome, "") if post is not None else gravado

    pelagens = []
    for pelagem in tela.pelagens:
        acrescimo = tela.acrescimos.get(pelagem, AcrescimoPelagem())
        pelagens.append(
            {
                "label": pelagem.label,
                "nome_min": f"pelagem_{pelagem}_min",
                "min": valor(f"pelagem_{pelagem}_min", str(acrescimo.minutos)),
                "nome_valor": f"pelagem_{pelagem}_valor",
                "valor": valor(f"pelagem_{pelagem}_valor", _reais(acrescimo.centavos)),
            }
        )
    linhas = []
    for linha in tela.linhas:
        slug = linha.servico.slug
        portes = []
        for porte in tela.portes:
            gravado = linha.por_porte.get(porte)
            portes.append(
                {
                    "label": porte.label,
                    "nome_preco": f"preco_{slug}_{porte}",
                    "preco": valor(f"preco_{slug}_{porte}", _reais(gravado.preco_centavos) if gravado else ""),
                    "nome_tempo": f"tempo_{slug}_{porte}",
                    "tempo": valor(f"tempo_{slug}_{porte}", str(gravado.duracao_minutos) if gravado else ""),
                }
            )
        linhas.append(
            {
                "servico": linha.servico,
                "nome_modo": f"modo_{slug}",
                "modo": valor(f"modo_{slug}", linha.modo),
                "portes": portes,
                "incluso_possivel": slug != "banho",
            }
        )
    cobra = (post.get("cobra_por_pelagem") == "sim") if post is not None else tela.cobra_por_pelagem
    return {"portes": [p.label for p in tela.portes], "pelagens": pelagens, "linhas": linhas, "cobra": cobra}


# ─── Tabela completa (G2, G6, G8, G11) ───


@require_http_methods(["GET", "POST"])
@exige_membro
def tabela(request):
    fornecedor = _painel(request)
    especie = _especie(request)
    erro = ""
    editar = request.GET.get("editar") or request.POST.get("celula") or ""
    if request.method == "POST":
        try:
            preco = centavos(request.POST.get("preco"), "Preço")
            tempo = minutos(request.POST.get("tempo"), "Tempo")
            ajustar_celula(fornecedor, uuid.UUID(editar), preco or 0, tempo or 0)
        except (CampoInvalido, LoteInvalido, CelulaNaoEditavel) as falha:
            erro = str(falha)
        except (ValueError, PrecoServico.DoesNotExist):
            raise Http404 from None
        else:
            messages.success(request, "Valor ajustado. Ele fica mantido quando você gerar a tabela de novo.")
            return redirect(_url("catalogo_tabela", fornecedor, especie=especie))
    mantidas = None
    if request.GET.get("gerada") == "sim":
        mantidas = request.session.pop("catalogo_mantidas", 0)
    tabelas = tabela_completa(fornecedor, especie)
    em_edicao = None
    if editar:
        for t in tabelas:
            for _pelagem, entradas in t.linhas:
                for entrada in entradas:
                    if entrada not in (None, BLOQUEADA) and str(entrada.uuid) == editar:
                        em_edicao = entrada
        if em_edicao is None:
            raise Http404
    return render(
        request,
        "catalogo/tabela.html",
        _contexto(
            fornecedor,
            "tabela",
            tabelas=tabelas,
            portes=lote_da_tela(fornecedor, especie).portes,
            especie=especie,
            mantidas=mantidas,
            em_edicao=em_edicao,
            preco_inicial=request.POST.get("preco", _reais(em_edicao.preco_centavos) if em_edicao else ""),
            tempo_inicial=request.POST.get("tempo", str(em_edicao.duracao_minutos) if em_edicao else ""),
            erro=erro,
            bloqueada=BLOQUEADA,
        ),
    )


# ─── O que atendo (G3, G7, G9, G10, G13) ───


def _ler_bairros(post, prefixo):
    """`{cidade_id: CIDADE_INTEIRA | conjunto de bairros | None}` das cidades
    marcadas. A cidade desmarcada some (e a escolha dela, 8c)."""
    escolhas = {}
    for cidade_id in post.getlist(f"{prefixo}_cidade"):
        if not cidade_id.isdigit():
            continue
        cidade_id = int(cidade_id)
        modo = post.get(f"{prefixo}_{cidade_id}_modo")
        bairros = {int(b) for b in post.getlist(f"{prefixo}_{cidade_id}_bairro") if b.isdigit()}
        if modo == CIDADE_INTEIRA:
            escolhas[cidade_id] = CIDADE_INTEIRA
        elif modo == SO_ALGUNS_BAIRROS:
            escolhas[cidade_id] = bairros
        else:
            escolhas[cidade_id] = bairros or None
    return escolhas


def _cidades_com_escolha(area):
    """As cidades do piloto com o que está escolhido em cada uma, para o resumo e
    o formulário."""
    linhas = []
    for cidade in cidades_do_piloto():
        escolha = area.get(cidade.pk)
        linhas.append(
            {
                "cidade": cidade,
                # Marcada sem resposta (`None`) continua marcada: é a falta do 8c.
                "marcada": cidade.pk in area,
                "inteira": escolha == CIDADE_INTEIRA,
                "so_alguns": escolha is not None and escolha != CIDADE_INTEIRA,
                "bairros": set(escolha) if escolha not in (None, CIDADE_INTEIRA) else set(),
            }
        )
    return linhas


def _avisar_reservas(request, continuam):
    for aviso in continuam:
        if aviso.quantas == 1:
            texto = f"A reserva já marcada em {aviso.lugar} continua valendo."
        else:
            texto = f"As {aviso.quantas} reservas já marcadas em {aviso.lugar} continuam valendo."
        messages.info(request, f"Tirar um bairro ou uma cidade vale para as reservas novas. {texto}")


@require_http_methods(["GET", "POST"])
@exige_membro
def o_que_atendo(request):
    fornecedor = _painel(request)
    faltas = []
    taxi = {
        "modo": fornecedor.taxi_dog_modo,
        "preco": _reais(fornecedor.taxi_dog_preco_centavos),
        "teto": "" if fornecedor.teto_tempo_fora_minutos is None else str(fornecedor.teto_tempo_fora_minutos),
        "deslocamento": "" if fornecedor.deslocamento_medio_minutos is None else str(fornecedor.deslocamento_medio_minutos),
        "area": area_declarada(fornecedor, AtendimentoRegiao.Tipo.TAXI_DOG),
    }
    if request.method == "POST":
        bloco = request.POST.get("bloco")
        if bloco == "condicoes":
            escolhas = {}
            for politica in PoliticaCondicao.objects.filter(fornecedor=fornecedor).select_related("condicao"):
                slug = politica.condicao.slug
                atende = request.POST.get(f"condicao_{slug}") == "atendo"
                try:
                    mais = minutos(request.POST.get(f"condicao_{slug}_min"), f"{politica.condicao.nome}, minutos a mais")
                except CampoInvalido as erro:
                    faltas.append(str(erro))
                    continue
                escolhas[slug] = (atende, mais or 0)
            if not faltas:
                salvar_condicoes(fornecedor, escolhas)
                messages.success(request, "Condições do pet salvas.")
                return redirect(_url("catalogo_o_que_atendo", fornecedor))
        elif bloco == "taxi_dog" and fornecedor.tipo == Fornecedor.Tipo.FIXO:
            try:
                declarado = TaxiDogDeclarado(
                    modo=request.POST.get("taxi_dog_modo", Fornecedor.TaxiDogModo.NAO_OFERECE),
                    preco_centavos=centavos(request.POST.get("taxi_dog_preco"), "Preço por reserva"),
                    deslocamento_medio_minutos=minutos(request.POST.get("deslocamento"), "Deslocamento médio"),
                    teto_tempo_fora_minutos=minutos(request.POST.get("teto"), "Teto de tempo fora de casa"),
                    bairros=_ler_bairros(request.POST, "taxi"),
                )
                if declarado.modo not in Fornecedor.TaxiDogModo.values:
                    raise CampoInvalido("Escolha como oferece o taxi dog.")
                continuam = salvar_taxi_dog(fornecedor, declarado)
            except CampoInvalido as erro:
                faltas.append(str(erro))
            except AreaIncompleta as erro:
                faltas += erro.faltas
            if faltas:
                # Volta com o que o dono digitou, nunca com o gravado.
                taxi = {
                    "modo": request.POST.get("taxi_dog_modo", ""),
                    "preco": request.POST.get("taxi_dog_preco", ""),
                    "teto": request.POST.get("teto", ""),
                    "deslocamento": request.POST.get("deslocamento", ""),
                    "area": _ler_bairros(request.POST, "taxi"),
                }
            else:
                messages.success(request, "Taxi dog salvo.")
                _avisar_reservas(request, continuam)
                return redirect(_url("catalogo_o_que_atendo", fornecedor))
        else:
            raise Http404
    tela = lote_da_tela(fornecedor, Especie.CAO)
    tela_gato = lote_da_tela(fornecedor, Especie.GATO)
    return render(
        request,
        "catalogo/o_que_atendo.html",
        _contexto(
            fornecedor,
            "o_que_atendo",
            faltas=faltas,
            especies=_especies_atendidas(tela, tela_gato),
            politicas=PoliticaCondicao.objects.filter(fornecedor=fornecedor).select_related("condicao").order_by("condicao_id"),
            cidades_movel=_cidades_com_escolha(area_declarada(fornecedor, AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL)),
            cidades_taxi=_cidades_com_escolha(taxi["area"]),
            taxi=taxi,
            modos_taxi=MODOS_TAXI,
            opcoes_condicao=[("nao", "Não atendo"), ("atendo", "Atendo")],
        ),
    )


def _especies_atendidas(tela_cao, tela_gato):
    """Espécies e portes vêm do lote (§3.4.7: atender um porte é ter preço nele) —
    aqui é resumo; muda-se em *"Serviços e preços"*."""
    resumo = []
    for nome, tela in (("Cão", tela_cao), ("Gato", tela_gato)):
        portes = []
        for porte in tela.portes:
            if any(porte in linha.por_porte for linha in tela.linhas if linha.modo != PrecoServico.Modo.NAO_OFERECE):
                portes.append(porte.label)
        resumo.append({"nome": nome, "portes": portes})
    return resumo


@require_http_methods(["GET", "POST"])
@exige_membro
def onde_atende(request):
    """G12–G14 — o formulário do cadastro (`cadastro-fornecedor.html` 8–8c), com o
    que já está salvo. Só o Pet Móvel."""
    fornecedor = _painel(request)
    if fornecedor.tipo != Fornecedor.Tipo.MOVEL:
        raise Http404
    faltas = []
    area = area_declarada(fornecedor, AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL)
    if request.method == "POST":
        escolhas = _ler_bairros(request.POST, "movel")
        try:
            continuam = salvar_onde_atende(fornecedor, escolhas)
        except AreaIncompleta as erro:
            faltas = erro.faltas
            area = escolhas
        else:
            messages.success(request, "Onde atende salvo.")
            _avisar_reservas(request, continuam)
            return redirect(_url("catalogo_o_que_atendo", fornecedor))
    return render(
        request,
        "catalogo/onde_atende.html",
        _contexto(fornecedor, "o_que_atendo", faltas=faltas, cidades=_cidades_com_escolha(area)),
    )
