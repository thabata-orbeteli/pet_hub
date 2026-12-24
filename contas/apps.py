from django.apps import AppConfig


class ContasConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'contas'

    def ready(self):
        from . import (
            checks,  # noqa: F401 — registra os system checks dos textos legais
            senha_recente,  # noqa: F401 — entrar confirma a senha da equipe
        )
