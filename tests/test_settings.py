import importlib
import os

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured

ENV_KEYS = ("DJANGO_SECRET_KEY", "DJANGO_DEBUG", "DJANGO_ALLOWED_HOSTS")


@pytest.fixture
def reload_settings(monkeypatch):
    """Recarrega config.settings sob um ambiente controlado pelo teste. No
    teardown, restaura o ambiente original e recarrega de volta ao estado
    bom — mesmo se o teste tiver levantado exceção no meio do caminho,
    porque importlib.reload() reaproveita o mesmo objeto de módulo em
    sys.modules em vez de recriá-lo do zero, e um reload que aborta na
    metade deixa atributos de gerações diferentes misturados no mesmo
    objeto."""
    import config.settings as settings_module

    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: None)
    original = {key: os.environ.get(key) for key in ENV_KEYS}

    def _reload(env_overrides):
        for key in ENV_KEYS:
            monkeypatch.delenv(key, raising=False)
        for key, value in env_overrides.items():
            monkeypatch.setenv(key, value)
        return importlib.reload(settings_module)

    try:
        yield _reload
    finally:
        for key, value in original.items():
            if value is None:
                monkeypatch.delenv(key, raising=False)
            else:
                monkeypatch.setenv(key, value)
        importlib.reload(settings_module)


def test_auth_user_model_is_contas_usuario():
    assert settings.AUTH_USER_MODEL == "contas.Usuario"
    usuario_model = get_user_model()
    assert usuario_model.__name__ == "Usuario"
    assert usuario_model._meta.app_label == "contas"


def test_settings_fail_closed_without_secret_key(reload_settings):
    with pytest.raises(ImproperlyConfigured):
        reload_settings({"DJANGO_DEBUG": "False"})


def test_settings_debug_defaults_to_false_without_env_flag(reload_settings):
    fresh = reload_settings({"DJANGO_SECRET_KEY": "chave-de-teste-qualquer"})
    assert fresh.DEBUG is False


def test_dominio_apps_estao_instalados():
    esperados = {
        "nucleo", "contas", "regioes", "fornecedores", "pets",
        "catalogo", "agendamentos", "financeiro", "notificacoes",
    }
    assert esperados.issubset(set(settings.INSTALLED_APPS))
