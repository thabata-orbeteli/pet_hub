"""Entrar com celular, e-mail ou usuário da equipe (T-014, `docs/arch/seguranca-lgpd.md` §16.6).

Um campo só: o servidor descobre o que foi digitado (`conta_tutor.usuario_do_identificador`).
Herda do `ModelBackend` — hashing, `is_active` e permissões continuam os do Django.
"""

from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend

from .conta_tutor import usuario_do_identificador


class CelularEmailOuUsuario(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None:
            username = kwargs.get(get_user_model().USERNAME_FIELD)
        if username is None or password is None:
            return None
        usuario = usuario_do_identificador(username)
        if usuario is None:
            # O mesmo custo de quem existe: o tempo de resposta não revela quem tem conta
            # (o `ModelBackend` faz igual).
            get_user_model()().set_password(password)
            return None
        if usuario.check_password(password) and self.user_can_authenticate(usuario):
            return usuario
        return None
