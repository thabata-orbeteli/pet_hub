"""Envio de e-mail que não derruba a tela (T-080, `docs/arch/hospedagem.md` §13.1).

Sem domínio verificado (G82), o Resend recusa qualquer destinatário que não seja o
e-mail da conta dona da chave: a recusa é esperada no teste, e a tela que pediu o
envio (recuperação de senha, aviso de cadastro) segue com a mesma mensagem. A falha
não some: vira evento no Sentry (§4.23, falha silenciosa é pior que barulhenta).

O evento leva só a classe do erro e o código SMTP — nunca o destinatário nem o texto
do servidor, que repete o endereço (`docs/arch/seguranca-lgpd.md` §16.3).
"""

import logging

import sentry_sdk
from django.core.mail import EmailMultiAlternatives

logger = logging.getLogger(__name__)


def enviar_email(assunto, texto, para, html=None):
    """Manda um e-mail a um destinatário. Devolve `True` se o servidor aceitou e
    `False` se falhou — quem chama decide o que dizer, mas nunca recebe exceção."""
    mensagem = EmailMultiAlternatives(subject=assunto, body=texto, to=[para])
    if html is not None:
        mensagem.attach_alternative(html, "text/html")
    try:
        mensagem.send()
    except Exception as erro:  # noqa: BLE001 — qualquer falha de envio vira alerta, não 500
        codigo = getattr(erro, "smtp_code", None)
        resumo = f"e-mail não saiu: {type(erro).__name__}" + (f" (SMTP {codigo})" if codigo else "")
        logger.warning(resumo)
        sentry_sdk.capture_message(resumo, level="error")
        return False
    return True
