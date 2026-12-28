"""A equipe da plataforma confirma a senha de novo no Admin e nas ações do back-office
(24/12/2026, `docs/arch/seguranca-lgpd.md` §16.6).

A sessão dura 14 dias. Sem isto, um computador logado bastaria para tomar a conta de
qualquer tutor, criar um dono em qualquer empresa ou aprovar uma chave Pix.

Entrar já confirma. Cada uso das telas protegidas renova o prazo; parado por mais de
`SENHA_DA_EQUIPE_VALE_MINUTOS`, a próxima tela protegida leva a `equipe_confirmar_senha`.
Ler o Painel da equipe não pede nem renova — ele se atualiza sozinho a cada minuto.

O relógio é o do sistema (`time.time`), e não o `agora()` do negócio: é o prazo de uma
sessão, como o do próprio Django.
"""

import datetime
import functools
import time

from django.conf import settings
from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver
from django.shortcuts import redirect

from nucleo.parametros import parametro

SESSAO_SENHA_CONFIRMADA_EM = "equipe_senha_confirmada_em"

# De quanto em quanto tempo o uso regrava a sessão no banco, em segundos.
_RENOVA_A_CADA = 60


def e_da_equipe(usuario):
    return usuario.is_active and (usuario.is_staff or usuario.is_superuser)


def confirmar(request):
    request.session[SESSAO_SENHA_CONFIRMADA_EM] = int(time.time())


def confirmada(request):
    """A senha foi digitada, ou uma tela protegida foi usada, dentro do prazo. Se sim,
    renova."""
    em = request.session.get(SESSAO_SENHA_CONFIRMADA_EM)
    if em is None:
        return False
    parado = time.time() - em
    if parado >= parametro("SENHA_DA_EQUIPE_VALE_MINUTOS") * 60:
        return False
    if parado >= _RENOVA_A_CADA:
        confirmar(request)
    return True


def exige_senha_recente(view):
    """Vai por dentro do `exige_superusuario`: quem não é da equipe leva 403, não a
    tela da senha. O formulário enviado depois do prazo não age: a pessoa confirma a
    senha e volta à mesma página, para preencher de novo."""

    @functools.wraps(view)
    def envolvida(request, *args, **kwargs):
        if not confirmada(request):
            # Aqui dentro: `views_legais` importa os models, e este módulo carrega no `ready()`.
            from .views_legais import com_proximo

            return redirect(com_proximo("equipe_confirmar_senha", request.get_full_path()))
        return view(request, *args, **kwargs)

    return envolvida


@receiver(user_logged_in, dispatch_uid="equipe_senha_confirmada")
def _entrar_confirma(sender, request, user, **kwargs):
    if request is not None and e_da_equipe(user):
        confirmar(request)
        # Fim fixo, contado do login: cada renovação da marca grava a sessão, e sem isto
        # o Django recomeçaria os 14 dias a cada uma — a sessão em uso nunca venceria.
        fim = time.time() + settings.SESSION_COOKIE_AGE
        request.session.set_expiry(datetime.datetime.fromtimestamp(fim, datetime.UTC))
