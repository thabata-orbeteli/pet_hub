"""*"Dados do pet shop"* e os logins da equipe (`docs/arch/telas.md` §17.11.19 F — T-076).

`dados-do-pet-shop.html` 1–16, D1, T1. **Só o dono**: o `OPERADOR` leva 403
(`contas.acesso.unidade_do_dono`, §16.2). A empresa e a unidade são sempre as do
login, nunca um id da requisição (§16.1); pessoa, van e login entram pelo `uuid`, e
só os da própria unidade ou empresa (de outra, 404). Antes da aprovação, o caminho é
o próprio cadastro (A5): estas telas levam para lá.

Camada HTTP: a regra mora em `fornecedores.dados_do_pet_shop`,
`fornecedores.logins_da_equipe` e `fornecedores.mudancas`.
"""

import functools
import uuid

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from contas.acesso import aceite_do_dono, unidade_do_dono
from contas.models import Membro

from . import dados_do_pet_shop as dados
from . import logins_da_equipe as logins
from . import mudancas
from .cadastro import STATUS_JA_APROVADOS, DadoRecusado, DadosDaEmpresa, EnderecoDaLoja
from .chave_pix import ROTULOS, chave_para_exibir, cnpj_formatado, tipo_da_chave
from .models import AcaoAdministrativa, Fornecedor, Profissional, Van
from .views_cadastro import (
    _cep_formatado,
    _consultar_cep,
    _funcoes,
    _resumo_do_cep,
    _resumo_onde_atende,
    _rotulo_da_funcao,
    _valores_da_pessoa,
)

Mudanca = AcaoAdministrativa.Mudanca


def _do_dono(view):
    """O dono e a unidade dele; antes da aprovação, o cadastro."""

    @functools.wraps(view)
    @never_cache
    @login_required
    @aceite_do_dono  # T-079: dados, equipe e logins ficam fechados sem o novo aceite (A4)
    def envolvida(request, *args, **kwargs):
        fornecedor = unidade_do_dono(request)
        if fornecedor.status not in STATUS_JA_APROVADOS:
            return redirect("cadastro_fornecedor")
        # O dono preso a uma unidade (`Membro.fornecedor`, §16.1) só alcança os
        # logins dela; o sem unidade, os da empresa inteira.
        membro = Membro.objects.filter(user=request.user, papel=Membro.Papel.DONO).order_by("id").first()
        request.unidade_do_login = fornecedor if membro.fornecedor_id else None
        return view(request, fornecedor, *args, **kwargs)

    return envolvida


def _da_unidade(modelo, fornecedor, valor):
    """A pessoa ou a van da PRÓPRIA unidade, pelo `uuid` (§4.2); de outra, 404."""
    try:
        chave = uuid.UUID(str(valor))
    except ValueError:
        raise Http404 from None
    objeto = modelo.objects.filter(fornecedor=fornecedor, uuid=chave).first()
    if objeto is None:
        raise Http404
    return objeto


def _rotulo_da_chave(chave):
    tipo = tipo_da_chave(chave)
    return {"tipo": ROTULOS[tipo], "chave": chave_para_exibir(chave)} if tipo else None


def _recusa(empresa, fornecedor, mudanca, pendente):
    """O motivo da última recusa, quando ela é a última palavra e nada está pendente."""
    if pendente:
        return None
    decisao = mudancas.ultima_decisao(empresa, mudanca)
    if decisao is not None and decisao.acao == AcaoAdministrativa.Acao.RECUSAR_MUDANCA:
        return decisao
    return None


def _endereco_em_texto(endereco, fornecedor=None):
    partes = [f"{endereco.logradouro}, {endereco.numero}"]
    if endereco.complemento:
        partes[0] += f" · {endereco.complemento}"
    if endereco.bairro_texto:
        partes.append(endereco.bairro_texto)
    if fornecedor is not None and fornecedor.endereco_regiao_id:
        regiao = fornecedor.endereco_regiao
        partes.append((regiao.pai if regiao.pai_id else regiao).nome)
    return " · ".join(partes)


def _logins(empresa, unidade):
    return [
        {"uuid": m.user.uuid, "usuario": m.user.username, "em_uso": m.user.is_active}
        for m in logins.logins(empresa, unidade)
    ]


def _equipe(fornecedor):
    return [
        {"obj": p, "funcao": _rotulo_da_funcao(fornecedor, p)}
        for p in Profissional.objects.filter(fornecedor=fornecedor, ativo=True).order_by("nome", "id")
    ]


@require_http_methods(["GET", "POST"])
@_do_dono
def dados_do_pet_shop(request, fornecedor):
    """Quadros 1, 2, 5–7, 11, D1, T1 — uma seção por assunto, com o resumo e "Editar"."""
    empresa = fornecedor.empresa
    if request.method == "POST":
        acao = request.POST.get("acao")
        if acao == "cancelar_cnpj":
            # O CNPJ é da empresa inteira: quem está preso a uma unidade não o troca
            # (`dados_empresa`) nem cancela a troca pedida (§16.1).
            if request.unidade_do_login is not None:
                raise PermissionDenied
            mudancas.cancelar_troca_da_empresa(empresa, Mudanca.CNPJ)
            messages.success(request, "Troca cancelada. O CNPJ atual continua valendo.")
        elif acao == "cancelar_endereco" and fornecedor.tipo == Fornecedor.Tipo.FIXO:
            mudancas.cancelar_troca_de_endereco(fornecedor)
            messages.success(request, "Troca cancelada. O endereço atual continua valendo.")
        else:
            raise Http404
        return redirect("dados_do_pet_shop")
    endereco_novo = mudancas.endereco_pendente(fornecedor) if fornecedor.tipo == Fornecedor.Tipo.FIXO else None
    dono = request.user
    return render(
        request,
        "painel/dados/inicio.html",
        {
            "fornecedor": fornecedor,
            "empresa": empresa,
            "loja": fornecedor.tipo == Fornecedor.Tipo.FIXO,
            "cnpj": cnpj_formatado(empresa.cnpj),
            "cnpj_novo": cnpj_formatado(empresa.cnpj_novo) if empresa.cnpj_novo else "",
            "acao_cnpj": "cancelar_cnpj" if request.unidade_do_login is None else "",
            "recusa_cnpj": _recusa(empresa, fornecedor, Mudanca.CNPJ, empresa.cnpj_novo),
            "endereco": _resumo_onde_atende(fornecedor) if fornecedor.tipo == Fornecedor.Tipo.FIXO else "",
            "endereco_novo": _endereco_em_texto(endereco_novo) if endereco_novo else "",
            "recusa_endereco": (
                _recusa(empresa, fornecedor, Mudanca.ENDERECO, endereco_novo)
                if fornecedor.tipo == Fornecedor.Tipo.FIXO
                else None
            ),
            "onde_atende": _resumo_onde_atende(fornecedor).split(" · ") if fornecedor.tipo == Fornecedor.Tipo.MOVEL else [],
            "taxi_dog": fornecedor.get_taxi_dog_modo_display() if fornecedor.tipo == Fornecedor.Tipo.FIXO else "",
            "equipe": _equipe(fornecedor),
            "vans": list(Van.objects.filter(fornecedor=fornecedor).order_by("-ativa", "apelido", "id")),
            "chave": _rotulo_da_chave(empresa.chave_pix),
            "pode_trocar_chave": request.unidade_do_login is None,
            "chave_nova": bool(empresa.chave_pix_nova),
            "responsavel": dono.email or dono.get_username(),
            "logins": _logins(empresa, request.unidade_do_login),
            "prefixo": empresa.prefixo_login or logins.sugerir_prefixo(fornecedor.nome),
        },
    )


# ─── Empresa ───


@require_http_methods(["GET", "POST"])
@_do_dono
def dados_empresa(request, fornecedor):
    """Quadros 3, 3b e 4 — o formulário do cadastro; o CNPJ novo pede confirmação.
    Razão social e CNPJ são da empresa inteira: o dono preso a uma unidade não os
    edita (§16.1)."""
    if request.unidade_do_login is not None:
        raise PermissionDenied
    empresa = fornecedor.empresa
    valores = {
        "nome": fornecedor.nome,
        "razao_social": empresa.razao_social,
        "cnpj": cnpj_formatado(empresa.cnpj),
        "telefone": fornecedor.telefone_contato,
    }
    erros = {}
    confirmar = False
    if request.method == "POST":
        valores = {campo: request.POST.get(campo, "")[:220] for campo in valores}
        empresa_dados = DadosDaEmpresa(tipo=fornecedor.tipo, **valores)
        try:
            foi_para_analise = dados.salvar_empresa(
                fornecedor, empresa_dados, confirmou_cnpj=request.POST.get("confirmo_cnpj") == "sim"
            )
        except dados.ConfirmarCnpj:
            confirmar = True
        except DadoRecusado as recusa:
            erros = recusa.erros
        except mudancas.MudancaRecusada:
            return redirect("cadastro_fornecedor")
        else:
            messages.success(
                request, "CNPJ novo enviado para análise." if foi_para_analise else "Dados da empresa salvos."
            )
            return redirect("dados_do_pet_shop")
    return render(
        request,
        "painel/dados/empresa.html",
        {"fornecedor": fornecedor, "valores": valores, "erros": erros, "confirmar": confirmar, "cnpj_atual": empresa.cnpj},
    )


# ─── Endereço da loja (Pet Shop) ───


@require_http_methods(["GET", "POST"])
@_do_dono
def dados_endereco(request, fornecedor):
    """Quadro 7 — o endereço novo pelo CEP, como no cadastro (dois passos), e vira
    mudança pendente (C16). O CEP vai no corpo do POST, nunca na URL (§16.3)."""
    if fornecedor.tipo != Fornecedor.Tipo.FIXO:
        raise Http404
    if mudancas.endereco_pendente(fornecedor) is not None:
        return redirect("dados_do_pet_shop")
    contexto = {"fornecedor": fornecedor, "erros": {}, "etapa_cep": True, "cep": ""}
    if request.method == "POST":
        cep = request.POST.get("cep", "")[:32]
        preenchimento, erro = _consultar_cep(cep)
        if erro:
            contexto.update(cep=cep, erro_cep=erro)
        else:
            valores = {campo: request.POST.get(campo, "")[:300] for campo in ("logradouro", "numero", "complemento")}
            if preenchimento.logradouro and not valores["logradouro"]:
                valores["logradouro"] = preenchimento.logradouro
            contexto.update(
                etapa_cep=False,
                cep=_cep_formatado(preenchimento.cep),
                resumo=_resumo_do_cep(preenchimento),
                pede_rua=preenchimento.pede_rua,
                valores=valores,
            )
            consultado = request.POST.get("cep_consultado", "")[:32]
            if request.POST.get("passo") == "salvar" and consultado and _cep_formatado(preenchimento.cep) == consultado:
                endereco = EnderecoDaLoja(
                    cep=preenchimento.cep,
                    logradouro=preenchimento.logradouro or valores["logradouro"],
                    numero=valores["numero"],
                    complemento=valores["complemento"],
                    bairro_texto=preenchimento.bairro_viacep,
                )
                try:
                    mudancas.pedir_troca_de_endereco(fornecedor, endereco)
                except DadoRecusado as recusa:
                    contexto["erros"] = recusa.erros
                except mudancas.MudancaRecusada:
                    return redirect("cadastro_fornecedor")
                else:
                    messages.success(request, "Endereço novo enviado para análise.")
                    return redirect("dados_do_pet_shop")
    return render(request, "painel/dados/endereco.html", contexto)


# ─── Equipe ───


@require_http_methods(["GET", "POST"])
@_do_dono
def dados_pessoa(request, fornecedor, pessoa_uuid=None):
    """O "Editar" da Equipe (quadro 8b): as duas caixas, "Atende" e "Dirige". Sem
    `uuid`, uma pessoa nova."""
    pessoa = _da_unidade(Profissional, fornecedor, pessoa_uuid) if pessoa_uuid else None
    if pessoa is not None and not pessoa.ativo:
        raise Http404
    valores = {"nome": pessoa.nome, "atende": pessoa.atende, "dirige": pessoa.dirige} if pessoa else {}
    erros = {}
    if request.method == "POST":
        valores = _valores_da_pessoa(request.POST)
        try:
            salva = dados.salvar_pessoa(
                fornecedor, pessoa, valores["nome"], atende=valores["atende"], dirige=valores["dirige"]
            )
        except DadoRecusado as recusa:
            erros = recusa.erros
            if pessoa is not None:
                pessoa.refresh_from_db()
        else:
            messages.success(request, f"{salva.nome} salvo na equipe." if pessoa else f"{salva.nome} entrou na equipe.")
            return redirect("dados_do_pet_shop")
    return render(
        request,
        "painel/dados/pessoa.html",
        {
            "fornecedor": fornecedor,
            "pessoa": pessoa,
            "valores": valores,
            "erros": erros,
            "funcoes": _funcoes(fornecedor, valores),
        },
    )


@require_http_methods(["GET", "POST"])
@_do_dono
def dados_remover_pessoa(request, fornecedor, pessoa_uuid):
    """Quadros 8 e 8c — com banho ou viagem por terminar, a lista do que segura
    ("Remanejar", "Trocar motorista"); a última que dirige, as duas saídas. Sem nada,
    só a confirmação."""
    pessoa = _da_unidade(Profissional, fornecedor, pessoa_uuid)
    if not pessoa.ativo:
        raise Http404
    erro = ""
    if request.method == "POST":
        try:
            dados.remover_pessoa(fornecedor, pessoa)
        except DadoRecusado as recusa:
            erro = " ".join(recusa.erros.values())
        else:
            messages.success(request, f"{pessoa.nome} saiu da equipe.")
            return redirect("dados_do_pet_shop")
    compromissos = dados.compromissos_da_pessoa(pessoa)
    return render(
        request,
        "painel/dados/remover.html",
        {
            "fornecedor": fornecedor,
            "nome": pessoa.nome,
            "compromissos": compromissos,
            "frase": dados.frase_do_bloqueio(pessoa.nome, compromissos) if compromissos else "",
            "ultima_que_dirige": dados.ultima_que_dirige(fornecedor, pessoa) if not compromissos else "",
            "erro": erro,
        },
    )


# ─── Vans (Pet Móvel) ───


@require_http_methods(["GET", "POST"])
@_do_dono
def dados_van(request, fornecedor, van_uuid=None):
    if fornecedor.tipo != Fornecedor.Tipo.MOVEL:
        raise Http404
    van = _da_unidade(Van, fornecedor, van_uuid) if van_uuid else None
    if van is not None and not van.ativa:
        raise Http404
    valores = {"apelido": van.apelido, "placa": van.placa} if van else {"apelido": "", "placa": ""}
    erros = {}
    if request.method == "POST":
        valores = {"apelido": request.POST.get("apelido", "")[:200], "placa": request.POST.get("placa", "")[:20]}
        try:
            salva = dados.salvar_van(fornecedor, van, valores["apelido"], valores["placa"])
        except DadoRecusado as recusa:
            erros = recusa.erros
        else:
            messages.success(request, f"{salva.apelido} salva.")
            return redirect("dados_do_pet_shop")
    return render(request, "painel/dados/van.html", {"fornecedor": fornecedor, "van": van, "valores": valores, "erros": erros})


@require_http_methods(["GET", "POST"])
@_do_dono
def dados_remover_van(request, fornecedor, van_uuid):
    """"Vale igual para van" (quadro 8): com atendimento por terminar, a lista."""
    if fornecedor.tipo != Fornecedor.Tipo.MOVEL:
        raise Http404
    van = _da_unidade(Van, fornecedor, van_uuid)
    if not van.ativa:
        raise Http404
    erro = ""
    if request.method == "POST":
        try:
            dados.remover_van(fornecedor, van)
        except DadoRecusado as recusa:
            erro = " ".join(recusa.erros.values())
        else:
            messages.success(request, f"{van.apelido} removida.")
            return redirect("dados_do_pet_shop")
    compromissos = dados.Compromissos(banhos=dados.compromissos_da_van(van), viagens=[])
    return render(
        request,
        "painel/dados/remover.html",
        {
            "fornecedor": fornecedor,
            "nome": van.apelido,
            "compromissos": compromissos,
            "frase": dados.frase_do_bloqueio(van.apelido, compromissos, van=True) if compromissos else "",
            "van": True,
            "erro": erro,
        },
    )


# ─── Logins da equipe ───


def _login_da_empresa(request, fornecedor, usuario_uuid):
    """O login da equipe da empresa (e da unidade do dono preso a uma), pelo `uuid`;
    de fora, ou conta que não é só login de equipe, 404 (§16.1)."""
    try:
        return logins._login(fornecedor.empresa, uuid.UUID(str(usuario_uuid)), request.unidade_do_login)
    except (ValueError, logins.LoginNaoEncontrado):
        raise Http404 from None


@require_http_methods(["GET", "POST"])
@_do_dono
def login_novo(request, fornecedor):
    """Quadro 9 — `{empresa}.{posto}`, com o começo fixo; o dono define a senha."""
    empresa = fornecedor.empresa
    valores = {"posto": ""}
    erros = {}
    if request.method == "POST":
        valores = {"posto": request.POST.get("posto", "")[:60]}
        try:
            usuario = logins.criar_login(empresa, fornecedor, valores["posto"], request.POST.get("senha", "")[:128])
        except DadoRecusado as recusa:
            erros = recusa.erros
        else:
            messages.success(request, f"Login {usuario.username} criado.")
            return redirect("dados_do_pet_shop")
    return render(
        request,
        "painel/dados/login.html",
        {
            "fornecedor": fornecedor,
            "modo": "novo",
            "prefixo": empresa.prefixo_login or logins.sugerir_prefixo(fornecedor.nome),
            "valores": valores,
            "erros": erros,
        },
    )


@require_http_methods(["GET", "POST"])
@_do_dono
def login_senha(request, fornecedor, usuario_uuid):
    """Quadro 10 — trocar a senha encerra as sessões abertas do login."""
    usuario = _login_da_empresa(request, fornecedor, usuario_uuid)
    if not usuario.is_active:
        return redirect("dados_login_reativar", usuario_uuid=usuario.uuid)
    erros = {}
    if request.method == "POST":
        try:
            logins.trocar_senha(fornecedor.empresa, usuario.uuid, request.POST.get("senha", "")[:128], request.unidade_do_login)
        except DadoRecusado as recusa:
            erros = recusa.erros
        except logins.LoginNaoEncontrado:
            raise Http404 from None
        else:
            messages.success(request, f"Senha de {usuario.username} trocada.")
            return redirect("dados_do_pet_shop")
    return render(request, "painel/dados/login.html", {"fornecedor": fornecedor, "modo": "senha", "usuario": usuario, "erros": erros})


@require_http_methods(["GET", "POST"])
@_do_dono
def login_desativar(request, fornecedor, usuario_uuid):
    """Quadro 11 — a confirmação; quem estiver usando sai na hora."""
    usuario = _login_da_empresa(request, fornecedor, usuario_uuid)
    if request.method == "POST":
        logins.desativar(fornecedor.empresa, usuario.uuid, request.unidade_do_login)
        messages.success(request, f"Login {usuario.username} desativado.")
        return redirect("dados_do_pet_shop")
    return render(request, "painel/dados/login.html", {"fornecedor": fornecedor, "modo": "desativar", "usuario": usuario, "erros": {}})


@require_http_methods(["GET", "POST"])
@_do_dono
def login_reativar(request, fornecedor, usuario_uuid):
    """Quadro 15 — reativar exige senha nova."""
    usuario = _login_da_empresa(request, fornecedor, usuario_uuid)
    if usuario.is_active:
        return redirect("dados_do_pet_shop")
    erros = {}
    if request.method == "POST":
        try:
            logins.reativar(fornecedor.empresa, usuario.uuid, request.POST.get("senha", "")[:128], request.unidade_do_login)
        except DadoRecusado as recusa:
            erros = recusa.erros
        else:
            messages.success(request, f"Login {usuario.username} reativado.")
            return redirect("dados_do_pet_shop")
    return render(request, "painel/dados/login.html", {"fornecedor": fornecedor, "modo": "reativar", "usuario": usuario, "erros": erros})

