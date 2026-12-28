"""A conta do tutor (T-014): entrar, criar conta e recuperar a senha.

Regra em `docs/arch/telas.md` §17.11.8 e `docs/arch/seguranca-lgpd.md` §16.6; textos em
`marca-identidade.md` §6.9; telas em `conta-tutor.html` 1–4 e 10–15.

- **A sessão preserva busca e carrinho.** O `login()` do Django troca a chave da sessão
  e mantém os dados quando ela ainda não tinha usuário — é isso que guarda a região
  da busca e o carrinho. Nenhuma view daqui chama `flush()`.
- **Nada de celular ou e-mail na URL** (o log de acesso grava a URL, §16.3): o que
  vai de uma tela para a outra (o celular de *"Entrar com este celular"*, o e-mail de
  *"Confira seu e-mail"*) passa pela sessão.
- **Nenhuma tela revela se o e-mail tem conta** na recuperação: a mesma resposta
  exista ou não, e o e-mail sai pelo `nucleo.email.enviar_email`, que nunca levanta.
"""

from urllib.parse import urlencode, urlsplit

from django.contrib import admin
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth import REDIRECT_FIELD_NAME, login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.urls import Resolver404, resolve, reverse, reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from fornecedores.models import Fornecedor
from nucleo.email import enviar_email
from nucleo.marca import marca

from . import documentos_legais, limites, senha_recente
from .conta_tutor import (
    ContaJaExiste,
    caminho_da_senha_nova,
    criar_conta_tutor,
    dica_da_senha,
    quem_recupera_a_senha,
    usuario_do_link,
)
from .forms import (
    MENSAGEM_JA_TEM_CONTA,
    MENSAGEM_SENHA_INCORRETA,
    FormularioConfirmarSenha,
    FormularioCriarConta,
    FormularioEntrar,
    FormularioPedirLink,
    FormularioSenhaNova,
)
from .views_legais import com_proximo

# Chaves de sessão desta tela — o valor nunca vai para a URL.
SESSAO_ENTRAR_COM = "conta_entrar_com"
SESSAO_LINK_PEDIDO_PARA = "conta_link_pedido_para"

BACKEND = "contas.backends.CelularEmailOuUsuario"


def _proximo(request):
    """O `next` seguro (mesmo host), ou vazio."""
    proximo = request.POST.get("next") or request.GET.get("next") or ""
    if proximo and url_has_allowed_host_and_scheme(proximo, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return proximo
    return ""


def _carrinho_guardado(proximo):
    """O nome do pet shop quando o tutor chegou aqui no meio do agendamento: *"Seu
    carrinho no {pet shop} continua guardado."* — pelo `uuid` da rota (§4.2)."""
    if not proximo:
        return None
    try:
        rota = resolve(urlsplit(proximo).path)
    except Resolver404:
        return None
    fornecedor_uuid = rota.kwargs.get("fornecedor_uuid")
    if fornecedor_uuid is None:
        return None
    # Só quem o tutor pode agendar (T-041, A50): um pet shop em rascunho, em análise ou
    # pausado não tem o nome mostrado a quem digitou o uuid dele no `next`.
    return (
        Fornecedor.objects.filter(uuid=fornecedor_uuid, status=Fornecedor.Status.APROVADO)
        .values_list("nome", flat=True)
        .first()
    )


def muitas_tentativas(request, template, contexto, minutos):
    """A tela que recusou, com a linha do limite e o status 429 (T-041)."""
    return render(request, template, {**contexto, "muitas_tentativas": limites.mensagem(minutos)}, status=429)


def limite_do_entrar(request):
    """O limite do *"Entrar"* — o do site e o do `/admin/login/` somam no mesmo
    contador (o mesmo backend aceita celular, e-mail e usuário nos dois). Minutos
    até destravar, ou `None`."""
    return limites.contar_tentativa(
        limites.Rota.ENTRAR,
        ip=limites.ip_do_cliente(request),
        identificador=limites.identificador_canonico(request.POST.get("username", "")),
    )


class Entrar(auth_views.LoginView):
    form_class = FormularioEntrar
    template_name = "registration/login.html"

    def get_initial(self):
        inicial = super().get_initial()
        if self.request.method == "GET" and (preenchido := self.request.session.pop(SESSAO_ENTRAR_COM, None)):
            inicial["username"] = preenchido
        return inicial

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["carrinho_guardado"] = _carrinho_guardado(_proximo(self.request))
        return contexto

    def post(self, request, *args, **kwargs):
        # Antes de olhar a senha: passou do limite, nem autentica (§16.6, T-041).
        if (minutos := limite_do_entrar(request)) is not None:
            formulario = self.form_class(request)  # vazio: a recusa não diz nada do que foi digitado
            formulario.initial["username"] = request.POST.get("username", "")
            return muitas_tentativas(request, self.template_name, self.get_context_data(form=formulario), minutos)
        return super().post(request, *args, **kwargs)

    def get_success_url(self):
        # T-079 (A1): versão nova de um documento aparece no próximo acesso, antes de
        # qualquer outra tela — e o "Aceitar e continuar" segue para onde a pessoa ia.
        destino = super().get_success_url()
        if documentos_legais.pendencias(self.request.user):
            return com_proximo("novo_aceite", destino)
        return destino


@require_http_methods(["GET", "POST"])
def criar_conta(request):
    """Quadros 2 e 4. Criada, a conta já entra e segue para o cadastro do pet."""
    if request.user.is_authenticated:
        return redirect("inicio")
    proximo = _proximo(request)
    formulario = FormularioCriarConta(request.POST or None)
    ja_tem_conta = None
    if request.method == "POST" and (
        minutos := limites.contar_tentativa(limites.Rota.CRIAR_CONTA, ip=limites.ip_do_cliente(request))
    ) is not None:
        contexto = {"form": FormularioCriarConta(initial={c: request.POST.get(c, "") for c in ("nome", "celular", "email")}), "next": proximo, "dica_senha": dica_da_senha()}
        contexto["carrinho_guardado"] = _carrinho_guardado(proximo)
        return muitas_tentativas(request, "contas/criar_conta.html", contexto, minutos)
    if request.method == "POST" and formulario.is_valid():
        dados = formulario.cleaned_data
        try:
            usuario = criar_conta_tutor(dados["nome"], dados["celular"], dados["email"], dados["senha"])
        except ContaJaExiste as erro:
            ja_tem_conta = erro.campo
            # *"Entrar com este celular"*, já preenchido — pela sessão, não pela URL.
            request.session[SESSAO_ENTRAR_COM] = dados[erro.campo]
            formulario.add_error(erro.campo, MENSAGEM_JA_TEM_CONTA[erro.campo])
        else:
            # T-079: "Ao continuar, você aceita os termos de uso e a política de
            # privacidade." — o botão é o aceite (§17.11.21 item 4).
            documentos_legais.aceitar_na_criacao_da_conta(usuario)
            login(request, usuario, backend=BACKEND)
            return redirect("cadastro_pet")
    return render(
        request,
        "contas/criar_conta.html",
        {
            "form": formulario,
            "next": proximo,
            "ja_tem_conta": ja_tem_conta,
            "carrinho_guardado": _carrinho_guardado(proximo),
            "dica_senha": dica_da_senha(),
        },
    )


def _mandar_link(request, email):
    """O e-mail do quadro 15 para quem pode recuperar a senha com esse e-mail
    (`conta_tutor.quem_recupera_a_senha`). Ninguém: nada sai, e a tela é a mesma."""
    for usuario in quem_recupera_a_senha(email):
        caminho = caminho_da_senha_nova(usuario)
        contexto = {
            "BRAND": marca(),
            "primeiro_nome": usuario.first_name or "",
            "link": request.build_absolute_uri(caminho),
        }
        assunto = f"Crie uma senha nova {marca()['em']}"
        enviar_email(
            assunto,
            render_to_string("contas/email_senha_nova.txt", contexto),
            usuario.email,
            html=render_to_string("contas/email_senha_nova.html", contexto),
        )


@require_http_methods(["GET", "POST"])
def esqueci_a_senha(request):
    """Quadro 10. Só e-mail; e-mail mal escrito e usuário da equipe respondem pelo
    formato. O resto vai para *"Confira seu e-mail"*, exista ou não a conta."""
    proximo = _proximo(request)
    formulario = FormularioPedirLink(request.POST or None)
    if request.method == "POST":
        # O e-mail como foi digitado, normalizado: o *"Mandar de novo"* para a mesma caixa
        # conta junto, de qualquer IP. Um texto que não é e-mail conta só no IP.
        digitado = request.POST.get("email", "")
        minutos = limites.contar_tentativa(
            limites.Rota.LINK_SENHA,
            ip=limites.ip_do_cliente(request),
            identificador=limites.identificador_canonico(digitado) if "@" in digitado else None,
        )
        if minutos is not None:
            contexto = {"form": FormularioPedirLink(initial={"email": digitado}), "next": proximo}
            contexto["carrinho_guardado"] = _carrinho_guardado(proximo)
            return muitas_tentativas(request, "contas/esqueci_a_senha.html", contexto, minutos)
    if request.method == "POST" and formulario.is_valid():
        email = formulario.cleaned_data["email"]
        _mandar_link(request, email)
        request.session[SESSAO_LINK_PEDIDO_PARA] = email
        destino = reverse("link_enviado")
        return redirect(f"{destino}?{urlencode({'next': proximo})}" if proximo else destino)
    return render(
        request,
        "contas/esqueci_a_senha.html",
        {"form": formulario, "next": proximo, "carrinho_guardado": _carrinho_guardado(proximo)},
    )


@require_GET
def link_enviado(request):
    """Quadro 11 — a mesma tela para e-mail com e sem conta. *"Mandar de novo"* é um
    POST para o pedido, com o mesmo e-mail."""
    email = request.session.get(SESSAO_LINK_PEDIDO_PARA)
    if not email:
        return redirect("esqueci_a_senha")
    proximo = _proximo(request)
    return render(request, "contas/link_enviado.html", {"email": email, "next": proximo})


class SenhaNova(auth_views.PasswordResetConfirmView):
    """Quadros 12 e 14. O token do Django vale `PASSWORD_RESET_TIMEOUT` (1 hora) e
    morre quando a senha muda — o link funciona uma vez só. Vencido, usado ou
    adulterado: a mesma saída, *"Este link não vale mais"*. Não entra sozinho
    (`post_reset_login = False`, o padrão): o tutor entra de novo com a senha nova."""

    form_class = FormularioSenhaNova
    template_name = "contas/senha_nova.html"
    success_url = reverse_lazy("senha_nova_salva")

    def get_user(self, uidb64):
        # O parâmetro da rota se chama `uidb64` porque o `PasswordResetConfirmView` exige
        # esse nome, mas leva o `Usuario.uuid` (`_mandar_link`). A mesma guarda do envio
        # vale aqui: um link de antes de uma conta virar equipe também não vale mais.
        return usuario_do_link(uidb64)

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        if contexto.get("validlink"):
            contexto["conta_de"] = self.user.email
        return contexto


class SenhaNovaSalva(auth_views.PasswordResetCompleteView):
    template_name = "contas/senha_nova_salva.html"


def entrar_no_admin(request, extra_context=None):
    """O `/admin/login/` com o limite do *"Entrar"* (T-041, A29): o Admin aceita celular
    e e-mail pelo mesmo backend desde a T-014, e sem isto tentar senhas contra o e-mail
    de um superusuário ficava sem limite. Dentro do limite, é o login do próprio Admin.

    Fora dele, a mesma `LoginView` que o `AdminSite.login` monta, com um formulário que
    recusa ANTES de autenticar — a senha nem é conferida — e o status 429.

    Quem já entrou e só passou do prazo da senha vai à tela que pede só ela."""
    if request.method == "GET" and senha_recente.e_da_equipe(request.user) and not senha_recente.confirmada(request):
        return redirect(com_proximo("equipe_confirmar_senha", _proximo(request) or reverse("admin:index")))
    if request.method != "POST" or (minutos := limite_do_entrar(request)) is None:
        return admin.site.login(request, extra_context)
    mensagem = limites.mensagem(minutos)

    class _Travado(AdminAuthenticationForm):
        def clean(self):
            raise ValidationError(mensagem, code="muitas_tentativas")

    contexto = {
        **admin.site.each_context(request),
        "title": "Entrar",
        "subtitle": None,
        "app_path": request.get_full_path(),
        "username": request.user.get_username(),
    }
    if REDIRECT_FIELD_NAME not in request.GET and REDIRECT_FIELD_NAME not in request.POST:
        contexto[REDIRECT_FIELD_NAME] = reverse("admin:index", current_app=admin.site.name)
    request.current_app = admin.site.name
    resposta = auth_views.LoginView.as_view(
        authentication_form=_Travado,
        template_name=admin.site.login_template or "admin/login.html",
        extra_context=contexto,
    )(request)
    resposta.status_code = 429
    return resposta


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def confirmar_senha_da_equipe(request):
    """A senha de quem está na sessão, para o Admin e as ações do back-office
    (`contas.senha_recente`). Soma no limite de Minha conta, por login (§16.6): com a
    sessão de alguém, testaria quantas senhas quisesse."""
    if not senha_recente.e_da_equipe(request.user):
        raise PermissionDenied
    proximo = _proximo(request)
    contexto = {"form": FormularioConfirmarSenha(), "next": proximo}
    if request.method == "POST":
        minutos = limites.contar_tentativa(limites.Rota.MINHA_CONTA, usuario=str(request.user.uuid))
        if minutos is not None:
            return muitas_tentativas(request, "contas/confirmar_senha_da_equipe.html", contexto, minutos)
        formulario = contexto["form"] = FormularioConfirmarSenha(request.POST)
        if formulario.is_valid():
            if request.user.check_password(formulario.cleaned_data["senha"]):
                senha_recente.confirmar(request)
                return redirect(proximo or ("equipe" if request.user.is_superuser else "admin:index"))
            formulario.add_error("senha", MENSAGEM_SENHA_INCORRETA)
    return render(request, "contas/confirmar_senha_da_equipe.html", contexto)
