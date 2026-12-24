"""Minha conta do tutor (T-086) — `docs/arch/telas.md` §17.11.8, textos em
`marca-identidade.md` §6.9, telas em `conta-tutor.html` 5 e 8 e
`conta-tutor-tablet-desktop.html` K3, K6 e K12.

Meus dados (cada um na própria tela), Meus endereços (a lista da T-062, que vivia em
`/conta/enderecos/`), Meus pets e, no fim, *"Sair"*. Camada HTTP: a regra de trocar os
dados — senha atual antes da unicidade — é de `contas.conta_tutor`. Tudo sai do
`PerfilCliente` do tutor logado, nunca de um id da requisição (§16.1).
"""

from django.contrib import messages
from django.contrib.auth import logout, update_session_auth_hash
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from agendamentos.services import exclusao_de_conta
from nucleo.templatetags.apresentacao import telefone

from . import conta_tutor, limites
from .acesso import exige_cliente, perfil_do_tutor
from .forms import (
    MENSAGEM_ALTERACOES_SALVAS,
    MENSAGEM_JA_TEM_CONTA,
    MENSAGEM_SENHA_ATUAL_INCORRETA,
    MENSAGEM_SENHA_INCORRETA,
    FormularioCelular,
    FormularioEmail,
    FormularioExcluirConta,
    FormularioNome,
    FormularioTrocarSenha,
)



@never_cache
@exige_cliente
@require_GET
def minha_conta(request):
    """Quadros 5 e 8: os quatro dados, os endereços (o padrão primeiro) e os pets; no
    fim, o *"Histórico"* dos pets que faleceram, com *"Desfazer"* (T-063, quadro 20)."""
    perfil = perfil_do_tutor(request)
    return render(
        request,
        "contas/minha_conta.html",
        {
            "perfil": perfil,
            "enderecos": perfil.enderecos.select_related("regiao__pai").order_by("-padrao", "criado_em", "id"),
            "pets": perfil.pets.vivos().select_related("raca").order_by("criado_em", "id"),
            "historico": perfil.pets.falecidos().select_related("raca").order_by("-falecido_em", "-id"),
        },
    )


# Como cada campo aparece (`contas/_campo.html` e `_campo_senha.html`).
_APARENCIA = {
    "nome": {"autocomplete": "name"},
    "celular": {
        "tipo": "tel",
        "autocomplete": "tel-national",
        "inputmode": "tel",
        "dica": "É por aqui que chegam a confirmação e os lembretes do banho.",
    },
    "email": {"tipo": "email", "autocomplete": "email", "inputmode": "email", "dica": "Para recuperar a senha, se precisar."},
    "senha_atual": {"senha": True, "autocomplete": "current-password"},
    "senha_nova": {"senha": True, "autocomplete": "new-password", "dica": conta_tutor.dica_da_senha},
}


def _tela_do_dado(request, formulario, titulo, minutos=None):
    """As quatro telas de dado são a mesma: o título, os campos do formulário e
    *"Salvar alterações"*. O `action` é a própria rota. Com `minutos`, a linha do
    limite de tentativas e o status 429 (T-041)."""
    campos = []
    for nome in formulario.fields:
        aparencia = dict(_APARENCIA[nome])
        if callable(aparencia.get("dica")):
            aparencia["dica"] = aparencia["dica"]()
        campos.append({"campo": formulario[nome], **aparencia})
    contexto = {"form": formulario, "titulo": titulo, "campos": campos}
    if minutos is None:
        return render(request, "contas/editar_dado.html", contexto)
    contexto["muitas_tentativas"] = limites.mensagem(minutos)
    return render(request, "contas/editar_dado.html", contexto, status=429)


def _passou_do_limite(request):
    """Celular, e-mail e senha somam no mesmo limite, por login, e TODO POST conta
    (§16.6, T-041): com a própria senha, qualquer um testaria por aqui quantos e-mails
    e celulares quisesse (*"Este e-mail já tem conta."*), e com a sessão de alguém,
    quantas senhas quisesse. Minutos até destravar, ou `None`."""
    if request.method != "POST":
        return None
    return limites.contar_tentativa(limites.Rota.MINHA_CONTA, usuario=str(request.user.uuid))


def _salvo(request):
    messages.success(request, MENSAGEM_ALTERACOES_SALVAS)
    return redirect("minha_conta")


@never_cache
@exige_cliente
@require_http_methods(["GET", "POST"])
def editar_nome(request):
    usuario = request.user
    formulario = FormularioNome(request.POST or None, initial={"nome": usuario.get_full_name()})
    if request.method == "POST" and formulario.is_valid():
        conta_tutor.trocar_nome(usuario, formulario.cleaned_data["nome"])
        return _salvo(request)
    return _tela_do_dado(request, formulario, "Nome")


def _trocar_com_a_senha(request, formulario, campo, trocar):
    """Celular e e-mail: o formato é do formulário; a senha atual e a unicidade, do
    serviço — e a senha vem antes, então a tela só fala de *"já tem conta"* para
    quem sabe a senha (§16.6). `True` quando salvou."""
    if request.method != "POST" or not formulario.is_valid():
        return False
    try:
        trocar(request.user, formulario.cleaned_data["senha_atual"], formulario.cleaned_data[campo])
    except conta_tutor.SenhaAtualIncorreta:
        formulario.add_error("senha_atual", MENSAGEM_SENHA_ATUAL_INCORRETA)
    except conta_tutor.ContaJaExiste as erro:
        formulario.add_error(erro.campo, MENSAGEM_JA_TEM_CONTA[erro.campo])
    else:
        return True
    return False


@never_cache
@exige_cliente
@require_http_methods(["GET", "POST"])
def editar_celular(request):
    perfil = perfil_do_tutor(request)
    inicial = {"celular": telefone(perfil.telefone)}
    if (minutos := _passou_do_limite(request)) is not None:
        return _tela_do_dado(request, FormularioCelular(initial=inicial), "Celular com WhatsApp", minutos)
    formulario = FormularioCelular(request.POST or None, initial=inicial)
    if _trocar_com_a_senha(request, formulario, "celular", conta_tutor.trocar_celular):
        return _salvo(request)
    return _tela_do_dado(request, formulario, "Celular com WhatsApp")


@never_cache
@exige_cliente
@require_http_methods(["GET", "POST"])
def editar_email(request):
    if (minutos := _passou_do_limite(request)) is not None:
        return _tela_do_dado(request, FormularioEmail(initial={"email": request.user.email}), "E-mail", minutos)
    formulario = FormularioEmail(request.POST or None, initial={"email": request.user.email})
    if _trocar_com_a_senha(request, formulario, "email", conta_tutor.trocar_email):
        return _salvo(request)
    return _tela_do_dado(request, formulario, "E-mail")


@never_cache
@exige_cliente
@require_http_methods(["GET", "POST"])
def trocar_senha(request):
    """Salva e mantém ESTA sessão (`update_session_auth_hash`); as outras sessões do
    tutor caem, porque o hash da senha está nelas."""
    if (minutos := _passou_do_limite(request)) is not None:
        return _tela_do_dado(request, FormularioTrocarSenha(), "Trocar senha", minutos)
    formulario = FormularioTrocarSenha(request.POST or None)
    if request.method == "POST" and formulario.is_valid():
        usuario = request.user
        try:
            conta_tutor.trocar_senha(usuario, formulario.cleaned_data["senha_atual"], formulario.cleaned_data["senha_nova"])
        except conta_tutor.SenhaAtualIncorreta:
            formulario.add_error("senha_atual", MENSAGEM_SENHA_ATUAL_INCORRETA)
        except ValidationError as erro:
            formulario.add_error("senha_nova", erro)
        else:
            update_session_auth_hash(request, usuario)
            return _salvo(request)
    return _tela_do_dado(request, formulario, "Trocar senha")


# T-042 (`conta-tutor.html` 27): a tela inicial, já fora da conta, diz isto.
MENSAGEM_CONTA_EXCLUIDA = "Sua conta foi excluída."


@never_cache
@exige_cliente
@require_http_methods(["GET", "POST"])
def excluir_conta(request):
    """*"Excluir conta"*, no fim de Minha conta (`docs/arch/seguranca-lgpd.md` §16.4.1).
    Sem reserva futura ativa: a confirmação com a senha (quadros 23 e 24, K20). Com ela:
    a lista das reservas que impedem, cada uma com a saída dela (quadros 25 e 26, K21), e
    as do Pix a devolver ou sem decisão (T-097) — nada é excluído. Excluída, a pessoa sai da conta na hora e cai na tela inicial
    (quadro 27). A regra inteira é do serviço; aqui só a camada HTTP.

    A senha daqui soma no mesmo limite de celular, e-mail e senha (`_passou_do_limite`;
    `/code-review` da E4, A95): com a sessão de alguém, testaria quantas quisesse."""
    perfil = perfil_do_tutor(request)
    if exclusao_de_conta.conta_da_equipe(request.user):
        return render(request, "contas/excluir_conta.html", {"da_equipe": True})
    if (minutos := _passou_do_limite(request)) is not None:
        contexto = _tela_de_excluir(FormularioExcluirConta(), exclusao_de_conta.o_que_impede(perfil))
        contexto["muitas_tentativas"] = limites.mensagem(minutos)
        return render(request, "contas/excluir_conta.html", contexto, status=429)
    formulario = FormularioExcluirConta(request.POST or None)
    impedimentos = exclusao_de_conta.o_que_impede(perfil)
    if request.method == "POST" and not impedimentos and formulario.is_valid():
        try:
            exclusao_de_conta.excluir_conta(perfil, formulario.cleaned_data["senha"])
        except exclusao_de_conta.SenhaIncorreta:
            formulario.add_error("senha", MENSAGEM_SENHA_INCORRETA)
        except exclusao_de_conta.ContaComPendencia as recusa:
            impedimentos = recusa.impedimentos  # nasceu um entre a tela e o toque
        except exclusao_de_conta.ContaDaEquipe:
            return render(request, "contas/excluir_conta.html", {"da_equipe": True})
        else:
            logout(request)
            messages.success(request, MENSAGEM_CONTA_EXCLUIDA)
            return redirect("inicio")
    return render(request, "contas/excluir_conta.html", _tela_de_excluir(formulario, impedimentos))


def _tela_de_excluir(formulario, impedimentos):
    """O atendimento de hoje (A94) e as reservas marcadas têm, cada um, a sua linha no
    topo da recusa: o primeiro espera a meia-noite, as outras se cancelam. O Pix
    (T-097) tem as listas dele: a escolha do tutor no dia fechado, a contestação que
    espera a equipe, e a devolução que espera o pet shop ou o fim do prazo."""
    reservas = impedimentos.reservas
    return {
        "form": formulario,
        "impede": bool(impedimentos),
        "reservas": reservas,
        "contestacoes": impedimentos.contestacoes,
        "fechadas": impedimentos.fechadas,
        "devolucoes": impedimentos.devolucoes,
        "atendimento_de_hoje": any(r.de_hoje for r in reservas),
        "reservas_marcadas": sum(1 for r in reservas if not r.de_hoje),
    }
