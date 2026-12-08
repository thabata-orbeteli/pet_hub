"""Os endereços do tutor (T-062) — `/conta/enderecos/` enquanto Minha conta não
existe (decisão de 08/12/2026; a T-014 liga a lista em Minha conta).

Camada HTTP: a regra está em `contas.services` (padrão, bairro da lista, número
`S/N`) e em `regioes.cep` (o preenchimento pelo CEP, com o teto de consultas). O
CEP entra sempre no CORPO de um POST, nunca na URL — o log de acesso do Render grava
a URL (§16.3). Endereço de outro tutor é 404, nunca 403 (§16.1); o identificador na
rota é o `uuid` (§4.2, regra da T-081).
"""

import dataclasses
import uuid

from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from regioes.cep import CepInvalido, Motivo, preencher_por_cep
from regioes.services import normalizar_cep

from .acesso import exige_cliente
from .forms import SALVAR_COMO, FormularioEndereco, salvar_como_do_apelido
from .models import Endereco, PerfilCliente
from .services import (
    NAO_ESTA_NA_LISTA,
    DadosDoEndereco,
    EnderecoRecusado,
    apagar_endereco,
    salvar_endereco,
    usar_como_padrao,
)

# `marca-identidade.md` §6.7 e §6.9 — as recusas do CEP; nos três casos nada é salvo.
MENSAGEM_CEP_INVALIDO = "Digite um CEP com 8 números."
MENSAGEM_CEP_FORA_DAS_REGIOES = "Ainda não atendemos aqui."
MENSAGEM_CEP_NAO_ENCONTRADO = "CEP não encontrado. Confira os números."


def _perfil(request):
    return PerfilCliente.objects.get(user=request.user)


def _cep_formatado(cep):
    return f"{cep[:5]}-{cep[5:]}" if len(cep) == 8 else cep


def _consultar(cep, cliente, recusar):
    """`(preenchimento, None)` ou `(None, mensagem)`. `recusar(preenchimento)` é a
    recusa de quem chama (o carrinho: a cidade que o fornecedor não atende)."""
    try:
        preenchimento = preencher_por_cep(cep, cliente)
    except CepInvalido:
        return None, MENSAGEM_CEP_INVALIDO
    if preenchimento.motivo == Motivo.FORA_DAS_FAIXAS:
        return None, MENSAGEM_CEP_FORA_DAS_REGIOES
    if preenchimento.motivo == Motivo.INEXISTENTE:
        return None, MENSAGEM_CEP_NAO_ENCONTRADO
    mensagem = recusar(preenchimento) if recusar else None
    return (None, mensagem) if mensagem else (preenchimento, None)


@dataclasses.dataclass(frozen=True)
class Resumo:
    """A linha "Rua · Bairro · Cidade (UF)" que o CEP preencheu."""

    rua: str
    bairro: str
    cidade: str
    uf: str


def _resumo_do_preenchimento(preenchimento):
    cidade = preenchimento.cidade
    bairro = preenchimento.regiao.nome if preenchimento.motivo == Motivo.RECONHECIDO else ""
    return Resumo(preenchimento.logradouro, bairro, cidade.nome if cidade else "", cidade.uf if cidade else "")


def _resumo_do_endereco(endereco):
    cidade = endereco.cidade
    bairro = endereco.regiao.nome if endereco.regiao and endereco.regiao.pai_id else endereco.bairro_texto
    return Resumo(endereco.logradouro, bairro, cidade.nome if cidade else "", cidade.uf if cidade else "")


def _valores_do_endereco(endereco):
    if endereco is None:
        return {}
    salvar_como, nome = salvar_como_do_apelido(endereco.apelido)
    return {"numero": endereco.numero, "complemento": endereco.complemento, "salvar_como": salvar_como, "nome": nome}


def _tela_cep(cep="", erro=None):
    return {"etapa": "cep", "cep": cep, "erro_cep": erro}


def _tela_completa(cep, preenchimento, endereco, valores, erros=None):
    """O formulário inteiro. `preenchimento=None` é a edição sem trocar o CEP: o
    resumo é o do endereço gravado, sem lista e sem rua."""
    contexto = {
        "etapa": "completo",
        "cep": _cep_formatado(cep),
        "valores": valores,
        "erros": erros or {},
        "salvar_como_opcoes": SALVAR_COMO,
        "nao_esta_na_lista": NAO_ESTA_NA_LISTA,
    }
    if preenchimento is None:
        contexto.update(resumo=_resumo_do_endereco(endereco), pede_rua=False, pede_bairro=False)
    else:
        contexto.update(
            resumo=_resumo_do_preenchimento(preenchimento),
            pede_rua=preenchimento.pede_rua,
            pede_bairro=preenchimento.pede_bairro,
            bairros=list(preenchimento.bairros()),
        )
    return contexto


def formulario_de_endereco(request, cliente, *, endereco=None, recusar=None):
    """O formulário de endereço em dois passos, o mesmo no carrinho e na conta.
    Devolve `(endereco_salvo, None)` ou `(None, contexto da tela)`.

    `etapa=cep`: consulta o CEP (pelo teto) e abre o resto. `etapa=salvar`: consulta
    de novo — o servidor decide a região, nunca o navegador — e grava. Na edição sem
    trocar o CEP, não consulta. A consulta acontece aqui, FORA de qualquer
    `transaction.atomic` (G80): `salvar_endereco` só abre a transação depois."""
    if request.method != "POST":
        if endereco is None:
            return None, _tela_cep()
        return None, _tela_completa(endereco.cep, None, endereco, _valores_do_endereco(endereco))

    etapa = request.POST.get("etapa")
    cep_digitado = request.POST.get("cep", "")[:32]
    # O tutor mudou o CEP e apertou "salvar": o que está na tela é de outro CEP, e o
    # endereço não é gravado com dados que ele não viu — consulta e mostra.
    trocou_o_cep = normalizar_cep(cep_digitado) != normalizar_cep(request.POST.get("cep_consultado", "")[:32])
    if etapa != "salvar" or trocou_o_cep:
        if endereco is not None and normalizar_cep(cep_digitado) == endereco.cep:
            return None, _tela_completa(endereco.cep, None, endereco, _valores_do_endereco(endereco))
        preenchimento, erro = _consultar(cep_digitado, cliente, recusar)
        if erro:
            return None, _tela_cep(cep_digitado, erro)
        return None, _tela_completa(preenchimento.cep, preenchimento, endereco, _valores_do_endereco(endereco))

    form = FormularioEndereco(request.POST)
    valido = form.is_valid()
    valores = {campo: request.POST.get(campo, "") for campo in form.fields}
    cep = normalizar_cep(cep_digitado)
    preenchimento = None
    if endereco is None or cep != endereco.cep:
        preenchimento, erro = _consultar(cep_digitado, cliente, recusar)
        if erro:
            return None, _tela_cep(cep_digitado, erro)
    if not valido:
        erros = {campo: lista[0] for campo, lista in form.errors.items()}
        return None, _tela_completa(cep, preenchimento, endereco, valores, erros)

    dados = DadosDoEndereco(
        numero=form.cleaned_data["numero"],
        complemento=form.cleaned_data["complemento"],
        apelido=form.apelido,
        logradouro=form.cleaned_data["logradouro"],
        bairro=form.cleaned_data["bairro"],
    )
    try:
        return salvar_endereco(cliente, preenchimento, dados, endereco=endereco), None
    except EnderecoRecusado as recusa:
        return None, _tela_completa(cep, preenchimento, endereco, valores, recusa.erros)


def _endereco_do_tutor(perfil, endereco_uuid):
    return get_object_or_404(Endereco.objects.select_related("regiao__pai"), uuid=endereco_uuid, cliente=perfil)


@exige_cliente
@require_GET
def enderecos(request):
    """*"Meus endereços"* (`conta-tutor.html` 5 e 8): o padrão com o selo, os outros
    com *"Usar como padrão"*, editar, apagar e *"Adicionar endereço"*."""
    perfil = _perfil(request)
    lista = perfil.enderecos.select_related("regiao__pai").order_by("-padrao", "criado_em", "id")
    return render(request, "contas/enderecos.html", {"enderecos": lista})


@exige_cliente
@require_http_methods(["GET", "POST"])
def endereco_novo(request):
    """*"Adicionar endereço"* (`conta-tutor.html` 9, 29, 30). Salvar volta à lista."""
    perfil = _perfil(request)
    salvo, contexto = formulario_de_endereco(request, perfil)
    if salvo is not None:
        return redirect("enderecos")
    return render(request, "contas/endereco_formulario.html", {**contexto, "titulo": "Adicionar endereço"})


@exige_cliente
@require_http_methods(["GET", "POST"])
def endereco_editar(request, endereco_uuid):
    """*"Editar endereço"* (`conta-tutor.html` 6): o mesmo formulário, já preenchido.
    Trocar o CEP refaz a consulta; salvar não mexe nas reservas (snapshot, §3.6.10)."""
    perfil = _perfil(request)
    endereco = _endereco_do_tutor(perfil, endereco_uuid)
    salvo, contexto = formulario_de_endereco(request, perfil, endereco=endereco)
    if salvo is not None:
        return redirect("enderecos")
    return render(
        request, "contas/endereco_formulario.html", {**contexto, "titulo": "Editar endereço", "endereco": endereco}
    )


@exige_cliente
@require_http_methods(["GET", "POST"])
def endereco_apagar(request, endereco_uuid):
    """Apagar pede confirmação, porque não tem desfazer (`conta-tutor.html` 7)."""
    perfil = _perfil(request)
    endereco = _endereco_do_tutor(perfil, endereco_uuid)
    if request.method == "POST":
        apagar_endereco(perfil, endereco)
        return redirect("enderecos")
    return render(request, "contas/endereco_apagar.html", {"endereco": endereco})


@exige_cliente
@require_POST
def endereco_padrao(request, endereco_uuid):
    """*"Usar como padrão"* — a única porta que troca o padrão."""
    perfil = _perfil(request)
    usar_como_padrao(perfil, _endereco_do_tutor(perfil, endereco_uuid))
    return redirect("enderecos")


def endereco_ou_404(perfil, valor):
    """O endereço do tutor pelo `uuid` que veio num formulário (o rádio do carrinho).
    Valor que não é uuid, ou de outro tutor: 404 (§16.1)."""
    try:
        codigo = uuid.UUID(str(valor))
    except ValueError:
        raise Http404 from None
    return _endereco_do_tutor(perfil, codigo)
