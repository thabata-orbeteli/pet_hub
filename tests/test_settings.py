import importlib
import os

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured

ENV_KEYS = ("DJANGO_SECRET_KEY", "DJANGO_DEBUG", "DJANGO_ALLOWED_HOSTS")

# §16.6 — settei condicionais: `if not DEBUG:` do settings.py só os atribui
# quando entra no bloco. `importlib.reload` reexecuta o módulo do topo, mas
# NÃO apaga atributo que uma rodada anterior deixou e a rodada atual não
# reatribuiu — o `DEBUG=True` de uma chamada não desfaz o `SECURE_SSL_REDIRECT
# = True` que uma chamada `DEBUG=False` anterior gravou no mesmo objeto de
# módulo. Mesma família de risco que o docstring da fixture já registra para
# reload abortado; aqui a causa é o branch pulado, não a exceção. Por isso
# cada reload apaga estes primeiro — cada rodada decide os cinco de novo, do
# zero, exatamente como um `import` faria.
SETTEIS_CONDICIONAIS_DE_DEBUG = (
    "SECURE_SSL_REDIRECT",
    "SECURE_HSTS_SECONDS",
    "SESSION_COOKIE_SECURE",
    "CSRF_COOKIE_SECURE",
    "SECURE_PROXY_SSL_HEADER",
)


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

    def _reload_limpo():
        for nome in SETTEIS_CONDICIONAIS_DE_DEBUG:
            if hasattr(settings_module, nome):
                monkeypatch.delattr(settings_module, nome)
        return importlib.reload(settings_module)

    def _reload(env_overrides):
        for key in ENV_KEYS:
            monkeypatch.delenv(key, raising=False)
        for key, value in env_overrides.items():
            monkeypatch.setenv(key, value)
        return _reload_limpo()

    try:
        yield _reload
    finally:
        for key, value in original.items():
            if value is None:
                monkeypatch.delenv(key, raising=False)
            else:
                monkeypatch.setenv(key, value)
        _reload_limpo()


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


def test_secure_ssl_redirect_liga_com_debug_false(reload_settings):
    """§16.6 — é o que protege produção: sem `DJANGO_DEBUG=True` explícito, o
    HTTPS é forçado. `tests/conftest.py` desliga este mesmo setting para o
    test client (que fala HTTP puro) não levar 301 em toda view — aqui é
    quem garante que a config de produção continua ligada por trás disso."""
    fresh = reload_settings({"DJANGO_SECRET_KEY": "chave-de-teste-qualquer"})
    assert fresh.DEBUG is False
    assert fresh.SECURE_SSL_REDIRECT is True


def test_secure_ssl_redirect_desliga_com_debug_true(reload_settings):
    """O controle: em dev (`DJANGO_DEBUG=True`) ninguém fala HTTPS local, e o
    setting nem é definido — `getattr` com default `False` é o que
    `SecurityMiddleware` usa quando o atributo não existe."""
    fresh = reload_settings({"DJANGO_SECRET_KEY": "chave-de-teste-qualquer", "DJANGO_DEBUG": "True"})
    assert fresh.DEBUG is True
    assert getattr(fresh, "SECURE_SSL_REDIRECT", False) is False


def test_dominio_apps_estao_instalados():
    esperados = {
        "nucleo", "contas", "regioes", "fornecedores", "pets",
        "catalogo", "agendamentos", "financeiro", "notificacoes",
    }
    assert esperados.issubset(set(settings.INSTALLED_APPS))
