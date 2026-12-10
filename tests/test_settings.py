import http.client
import importlib
import io
import json
import os
import urllib.request

import pytest
import sentry_sdk
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured
from django.test import Client, override_settings
from sentry_sdk.transport import Transport

from agendamentos import views as views_da_busca
from regioes import viacep

# SENTRY_DSN entra para o reload nunca herdar o DSN de verdade de um `.env` de
# dev: só os testes do Sentry ligam, e com DSN falso e transporte que não envia.
ENV_KEYS = (
    "DJANGO_SECRET_KEY",
    "DJANGO_DEBUG",
    "DJANGO_ALLOWED_HOSTS",
    "SENTRY_DSN",
    "PETHUB_AMBIENTE",
    "SEED_DEMO_BANCO",
    "EMAIL_HOST_PASSWORD",
    "DEFAULT_FROM_EMAIL",
    "EMAIL_PORT",
)

# T-080 — fora do desenvolvimento, o e-mail sem configuração derruba o boot. Os testes
# que não são do e-mail sobem com esta, falsa; os do e-mail tiram o que querem com
# `None` (`tests/test_email.py`).
EMAIL_FALSO = {
    "EMAIL_HOST_PASSWORD": "chave-falsa-de-teste",  # pragma: allowlist secret
    "DEFAULT_FROM_EMAIL": "teste@exemplo.invalid",
    "EMAIL_PORT": "2587",
}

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
    # T-080: só existem fora do console.
    "EMAIL_PORT",
    "EMAIL_HOST",
    "EMAIL_HOST_USER",
    "EMAIL_USE_SSL",
    "EMAIL_USE_TLS",
    "EMAIL_TIMEOUT",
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
        for key, value in {**EMAIL_FALSO, **env_overrides}.items():
            if value is None:
                monkeypatch.delenv(key, raising=False)
            else:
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


# ─── O ambiente (T-005) ───


def test_ambiente_sem_variavel_e_producao(reload_settings):
    """Fail-closed, como o DEBUG: quem esquece a variável cai no ambiente mais
    restrito — o seed recusa e a rota do erro controlado some."""
    fresh = reload_settings({"DJANGO_SECRET_KEY": "chave-de-teste-qualquer"})
    assert fresh.AMBIENTE == "producao"
    assert fresh.SEED_DEMO_BANCO == ""


@pytest.mark.parametrize("valor", ["desenvolvimento", "demonstracao", "producao"])
def test_ambiente_aceita_os_tres_valores(reload_settings, valor):
    """O controle positivo do teste abaixo: os três valores válidos sobem."""
    fresh = reload_settings({"DJANGO_SECRET_KEY": "chave-de-teste-qualquer", "PETHUB_AMBIENTE": valor})
    assert fresh.AMBIENTE == valor


@pytest.mark.parametrize("valor", ["demonstração", "Producao", "prod", ""])
def test_ambiente_invalido_quebra_o_boot(reload_settings, valor):
    """Um erro de digitação não pode virar produção silenciosa, nem o contrário."""
    with pytest.raises(ImproperlyConfigured, match="PETHUB_AMBIENTE"):
        reload_settings({"DJANGO_SECRET_KEY": "chave-de-teste-qualquer", "PETHUB_AMBIENTE": valor})


def test_sentry_marca_o_evento_com_o_ambiente(reload_settings):
    """Demonstração e produção mandam ao mesmo projeto do Sentry; o
    `environment` é o que separa os dois — e o que a conferência do G51 filtra."""
    reload_settings(
        {"DJANGO_SECRET_KEY": "chave-de-teste-qualquer", "SENTRY_DSN": DSN_FALSO, "PETHUB_AMBIENTE": "demonstracao"}
    )
    cliente = sentry_sdk.get_client()
    try:
        assert cliente.is_active()
        assert cliente.options["environment"] == "demonstracao"
    finally:
        cliente.close()
        sentry_sdk.get_global_scope().set_client(None)


def test_dominio_apps_estao_instalados():
    esperados = {
        "nucleo", "contas", "regioes", "fornecedores", "pets",
        "catalogo", "agendamentos", "financeiro", "notificacoes",
    }
    assert esperados.issubset(set(settings.INSTALLED_APPS))


# ─── O CEP não chega ao Sentry (G51, §3.8.7, §16.3) ───
#
# Três caminhos, num erro DENTRO do request em que o CEP foi digitado: (1) o
# corpo do POST, (2) o breadcrumb do `http.client` com a URL do ViaCEP — o path
# é o CEP — e (3) as variáveis locais das frames. O `caplog` dos testes da busca
# não enxerga nenhum dos três; aqui o evento é o que o Sentry MANDARIA.

# CEP real de Santo André: o banco de teste já traz o ABC curado por migration,
# então ele cai numa faixa nossa e a busca vai ao ViaCEP.
CEP = "09010100"
CEP_DIGITADO = "09010-100"
DSN_FALSO = "https://chave-falsa@o0.ingest.sentry.io/0"


class _TransporteQueGuarda(Transport):
    """No lugar do HTTP do Sentry: guarda o evento em vez de mandar."""

    def __init__(self):
        super().__init__()
        self.eventos = []

    def capture_envelope(self, envelope):
        evento = envelope.get_event()
        if evento is not None:
            self.eventos.append(evento)


@pytest.fixture
def eventos_do_sentry(reload_settings):
    """Liga o Sentry pelo `sentry_sdk.init` do PRÓPRIO settings.py (é ele que
    está sob teste) e troca só o transporte. O `isolation_scope` impede que um
    breadcrumb de um teste apareça no evento de outro."""
    reload_settings({"DJANGO_SECRET_KEY": "chave-de-teste-qualquer", "SENTRY_DSN": DSN_FALSO})
    cliente = sentry_sdk.get_client()
    assert cliente.is_active()  # o controle: o settings.py ligou o Sentry
    cliente.transport.kill()
    transporte = _TransporteQueGuarda()
    cliente.transport = transporte
    try:
        with sentry_sdk.isolation_scope():
            yield transporte.eventos
    finally:
        cliente.close()
        sentry_sdk.get_global_scope().set_client(None)


def _onde_aparece(valor, *pedacos, caminho="evento"):
    """Os caminhos do evento em que algum dos pedaços aparece — a falha diz por
    onde o CEP vazou, não só que vazou."""
    if isinstance(valor, dict):
        return [
            achado
            for chave, filho in valor.items()
            for achado in _onde_aparece(filho, *pedacos, caminho=f"{caminho}.{chave}")
        ]
    if isinstance(valor, (list, tuple)):
        return [
            achado
            for indice, filho in enumerate(valor)
            for achado in _onde_aparece(filho, *pedacos, caminho=f"{caminho}[{indice}]")
        ]
    texto = str(valor)
    return [f"{caminho} = {texto[:120]!r}" for pedaco in pedacos if pedaco in texto][:1]


class _SocketDoViaCepCaido:
    """O ViaCEP responde 500 pelo `http.client` de verdade — é ele que a
    integração do Sentry instrumenta — sem sair para a rede."""

    def sendall(self, _dados):
        pass

    def makefile(self, *_args, **_kwargs):
        return io.BytesIO(b"HTTP/1.1 500 Internal Server Error\r\nContent-Length: 0\r\n\r\n")

    def close(self):
        pass


def _viacep_cai_no_meio_da_busca(eventos, monkeypatch):
    """Caminhos (1) e (2): o `logger.error` da queda do ViaCEP (§4.23) É o
    evento, e ele nasce no request que tem o CEP."""
    conexoes = []

    def conectar(self):
        conexoes.append(self.host)
        self.sock = _SocketDoViaCepCaido()

    monkeypatch.setattr(http.client.HTTPSConnection, "connect", conectar)
    # O abridor do ViaCEP é montado no import e lê `HTTPS_PROXY` do ambiente: numa VM
    # com proxy a conexão iria para o proxy, não para o host. O teste não depende do ambiente.
    monkeypatch.setattr(
        viacep,
        "_ABRIDOR",
        urllib.request.build_opener(urllib.request.ProxyHandler({}), viacep._SemRedirecionamento),
    )

    # O `conftest` troca a ligação de `regioes.cep` por um falso; aqui a chamada é a de verdade.
    monkeypatch.setattr("regioes.cep.consultar_cep", viacep.consultar_cep)

    resposta = Client().post("/busca/regiao/", {"cep": CEP_DIGITADO})

    assert resposta.status_code == 302
    assert conexoes == ["viacep.com.br"]  # a chamada ao ViaCEP saiu pelo http.client
    assert len(eventos) == 1
    assert "ViaCEP indisponível" in json.dumps(eventos[0], ensure_ascii=False)  # o alarme chegou


def _banco_cai_no_meio_da_busca(eventos, monkeypatch):
    """Caminho (3), e o (1) de novo: qualquer exceção não tratada depois de o
    CEP ser lido leva as variáveis da frame — `cep` em `escolher_regiao`."""

    def banco_caiu(_cep):
        raise RuntimeError("o banco caiu")

    monkeypatch.setattr(views_da_busca, "resolver_cidade_por_cep", banco_caiu)

    resposta = Client(raise_request_exception=False).post("/busca/regiao/", {"cep": CEP_DIGITADO})

    assert resposta.status_code == 500
    assert any("o banco caiu" in json.dumps(evento) for evento in eventos)  # o 500 chegou


@pytest.mark.django_db
def test_viacep_fora_do_ar_vira_evento_no_sentry_sem_o_cep(eventos_do_sentry, monkeypatch):
    """É o caso comum, não o raro: toda queda do ViaCEP durante uma busca."""
    _viacep_cai_no_meio_da_busca(eventos_do_sentry, monkeypatch)

    assert _onde_aparece(eventos_do_sentry, CEP, CEP_DIGITADO) == []


class _SocketDoViaCepQueResponde(_SocketDoViaCepCaido):
    """O ViaCEP responde 200 com o endereço — a chamada dá certo e deixa o
    breadcrumb com a URL, como no ambiente de demonstração."""

    def makefile(self, *_args, **_kwargs):
        corpo = json.dumps({"cep": CEP_DIGITADO, "localidade": "Santo André", "uf": "SP"}).encode()
        cabecalho = f"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {len(corpo)}\r\n\r\n"
        return io.BytesIO(cabecalho.encode() + corpo)


def _erro_controlado_na_demonstracao(eventos, monkeypatch):
    """T-005: o mesmo erro que a conferência do G51 provoca na demonstração —
    os três caminhos no mesmo evento: corpo do POST, breadcrumb do ViaCEP e a
    variável local `cep`."""

    def conectar(self):
        self.sock = _SocketDoViaCepQueResponde()

    monkeypatch.setattr(http.client.HTTPSConnection, "connect", conectar)
    admin = get_user_model().objects.create_superuser("admin@pethub.test", "admin@pethub.test", None)
    cliente = Client(raise_request_exception=False)
    cliente.force_login(admin)

    with override_settings(AMBIENTE="demonstracao"):
        resposta = cliente.post("/demonstracao/erro/", {"cep": CEP_DIGITADO})

    assert resposta.status_code == 500
    assert any("Erro controlado do G51" in json.dumps(evento) for evento in eventos)  # o 500 chegou


@pytest.mark.django_db
def test_erro_controlado_da_demonstracao_vai_ao_sentry_sem_o_cep(eventos_do_sentry, monkeypatch):
    _erro_controlado_na_demonstracao(eventos_do_sentry, monkeypatch)

    assert _onde_aparece(eventos_do_sentry, CEP, CEP_DIGITADO) == []


@pytest.mark.django_db
def test_erro_500_na_busca_por_cep_vai_ao_sentry_sem_o_cep(eventos_do_sentry, monkeypatch):
    _banco_cai_no_meio_da_busca(eventos_do_sentry, monkeypatch)

    assert _onde_aparece(eventos_do_sentry, CEP, CEP_DIGITADO) == []


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("cenario", "onde_o_cep_vaza"),
    [
        (_viacep_cai_no_meio_da_busca, {"request.data.cep", "breadcrumbs", "data.url"}),
        (_banco_cai_no_meio_da_busca, {"request.data.cep", "vars.cep"}),
        (_erro_controlado_na_demonstracao, {"request.data.cep", "breadcrumbs", "vars.cep"}),
    ],
)
def test_sem_as_tres_opcoes_o_cep_vaza_pelos_tres_caminhos(eventos_do_sentry, monkeypatch, cenario, onde_o_cep_vaza):
    """Controle positivo dos dois testes acima: com as opções do G51 desfeitas
    (os padrões do SDK), os mesmos cenários LEVAM o CEP ao evento — prova que o
    detector acha o vazamento e que a ausência dele vem da configuração."""
    opcoes = sentry_sdk.get_client().options
    monkeypatch.setitem(opcoes, "max_request_body_size", "medium")
    monkeypatch.setitem(opcoes, "include_local_variables", True)
    monkeypatch.setitem(opcoes, "before_breadcrumb", None)

    cenario(eventos_do_sentry, monkeypatch)

    achados = " ".join(_onde_aparece(eventos_do_sentry, CEP, CEP_DIGITADO))
    for trecho in onde_o_cep_vaza:
        assert trecho in achados


def test_o_filtro_de_breadcrumb_so_descarta_o_viacep(reload_settings):
    """O filtro não pode engolir todo breadcrumb HTTP — os das outras chamadas
    são o que explica um erro. `url.full` é a chave do modo de spans em stream
    (`trace_lifecycle="stream"`), que troca a `url` do modo antigo."""
    fresh = reload_settings({"DJANGO_SECRET_KEY": "chave-de-teste-qualquer"})
    filtro = fresh._sem_breadcrumb_do_viacep
    url_do_viacep = viacep.URL.format(cep=CEP)

    do_viacep = {"category": "httplib", "data": {"url": url_do_viacep}}
    do_viacep_em_stream = {"category": "httplib", "data": {"url.full": url_do_viacep}}
    de_outro = {"category": "httplib", "data": {"url": "https://api.exemplo.com/ws/1/json/"}}
    de_log = {"category": "agendamentos.views", "message": "qualquer coisa"}
    sem_data = {"category": "httplib", "data": None}

    assert filtro(do_viacep, {}) is None
    assert filtro(do_viacep_em_stream, {}) is None
    assert filtro(de_outro, {}) == de_outro
    assert filtro(de_log, {}) == de_log
    assert filtro(sem_data, {}) == sem_data


# ─── A21: o erro do Postgres não leva celular nem e-mail ao Sentry (T-014) ───

CELULAR_DUPLICADO = "11912345678"


def _unicidade_escapa_como_500(eventos, monkeypatch):
    """O pior caso: um `IntegrityError` de unicidade que nenhum código tratou sobe
    do request — o texto do psycopg traz `DETAIL: Key (telefone)=(…)`."""
    from contas import views_conta
    from contas.models import PerfilCliente

    Usuario = get_user_model()
    PerfilCliente.objects.create(user=Usuario.objects.create_user("ana"), telefone=CELULAR_DUPLICADO)

    def cadastro_sem_tratar(*_args, **_kwargs):
        PerfilCliente.objects.create(user=Usuario.objects.create_user("bia"), telefone=CELULAR_DUPLICADO)

    monkeypatch.setattr(views_conta, "criar_conta_tutor", cadastro_sem_tratar)
    dados = {"nome": "Bia", "celular": CELULAR_DUPLICADO, "email": "bia@email.com", "senha": "cachorro-feliz-2026"}

    resposta = Client(raise_request_exception=False).post("/criar-conta/", dados)

    assert resposta.status_code == 500
    assert any("perfil_cliente_telefone_unico" in json.dumps(evento) for evento in eventos)  # o 500 chegou


@pytest.mark.django_db
def test_unicidade_que_escapa_vai_ao_sentry_sem_o_celular(eventos_do_sentry, monkeypatch):
    _unicidade_escapa_como_500(eventos_do_sentry, monkeypatch)

    assert _onde_aparece(eventos_do_sentry, CELULAR_DUPLICADO) == []


@pytest.mark.django_db
def test_sem_o_filtro_o_celular_vaza_pelo_texto_da_excecao(eventos_do_sentry, monkeypatch):
    """Controle positivo: sem o `before_send`, o mesmo cenário leva o celular no
    `value` da exceção — a ausência acima vem do filtro."""
    monkeypatch.setitem(sentry_sdk.get_client().options, "before_send", None)

    _unicidade_escapa_como_500(eventos_do_sentry, monkeypatch)

    assert "exception" in " ".join(_onde_aparece(eventos_do_sentry, CELULAR_DUPLICADO))


def test_o_filtro_do_postgres_corta_so_o_detail(reload_settings):
    fresh = reload_settings({"DJANGO_SECRET_KEY": "chave-de-teste-qualquer"})
    evento = {
        "exception": {
            "values": [
                {"type": "UniqueViolation", "value": 'duplicate key value violates unique constraint "x"\nDETAIL:  Key (telefone)=(11912345678) already exists.'},
                {"type": "IntegrityError", "value": 'new row violates check constraint "y"\nDETAIL:  Failing row contains (Rua A, 10).'},
                {"type": "UniqueViolation", "value": 'duplicar valor da chave viola a restrição de unicidade "x"\nDETALHE:  Chave (telefone)=(11912345678) já existe.'},
                {"type": "RuntimeError", "value": "o banco caiu"},
            ]
        },
        "logentry": {"message": 'erro: viola "x"\nDETAIL:  Key (email)=(ana@email.com) already exists.'},
    }

    filtrado = fresh._sem_detalhe_do_postgres(evento, {})
    valores = [e["value"] for e in filtrado["exception"]["values"]]

    assert valores == [
        'duplicate key value violates unique constraint "x"',
        'new row violates check constraint "y"',
        'duplicar valor da chave viola a restrição de unicidade "x"',
        "o banco caiu",
    ]
    assert filtrado["logentry"]["message"] == 'erro: viola "x"'
    assert fresh._sem_detalhe_do_postgres({"message": "sem exceção"}, {}) == {"message": "sem exceção"}
