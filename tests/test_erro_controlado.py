"""`/demonstracao/erro/` (T-005) — o erro provocado de propósito para conferir o
G51 num evento real do Sentry, no ambiente de demonstração. A rota só existe ali
e só para superusuário; em qualquer outro ambiente é 404 para todo mundo, sem
redirecionar ao login — senão o redirecionamento revelaria que ela existe.

Que o evento não leva o CEP está em `tests/test_settings.py` (G51)."""

import pytest
from django.contrib.auth import get_user_model

from nucleo import views as views_do_nucleo
from nucleo.views import ErroControlado

URL = "/demonstracao/erro/"


@pytest.fixture
def superusuario(db):
    return get_user_model().objects.create_superuser("admin@pethub.test", "admin@pethub.test", None)


@pytest.fixture
def na_demonstracao(settings):
    settings.AMBIENTE = "demonstracao"


@pytest.mark.parametrize("ambiente", ["producao", "desenvolvimento"])
@pytest.mark.parametrize("metodo", ["get", "post"])
def test_fora_da_demonstracao_e_404_ate_para_superusuario(client, settings, superusuario, ambiente, metodo):
    settings.AMBIENTE = ambiente
    client.force_login(superusuario)

    resposta = getattr(client, metodo)(URL, {"cep": "09010-100"})

    assert resposta.status_code == 404


@pytest.mark.parametrize("ambiente", ["producao", "demonstracao"])
def test_anonimo_recebe_404_sem_redirecionar_ao_login(client, db, settings, ambiente):
    settings.AMBIENTE = ambiente

    assert client.get(URL).status_code == 404


def test_na_demonstracao_quem_nao_e_superusuario_recebe_404(client, na_demonstracao, db):
    staff = get_user_model().objects.create_user("equipe@pethub.test", "equipe@pethub.test", None, is_staff=True)
    client.force_login(staff)

    assert client.get(URL).status_code == 404
    assert client.post(URL, {"cep": "09010-100"}).status_code == 404


def test_na_demonstracao_o_superusuario_ve_o_formulario(client, na_demonstracao, superusuario):
    """O controle positivo dos 404 acima: mesma rota, as duas condições valendo."""
    client.force_login(superusuario)

    resposta = client.get(URL)

    assert resposta.status_code == 200
    assert 'name="cep"' in resposta.content.decode()


def test_o_post_consulta_o_viacep_e_levanta(client, na_demonstracao, superusuario, monkeypatch):
    consultados = []
    monkeypatch.setattr(views_do_nucleo, "consultar_cep", consultados.append)
    client.force_login(superusuario)

    with pytest.raises(ErroControlado) as erro:
        client.post(URL, {"cep": "09010-100"})

    assert consultados == ["09010100"]  # normalizado, como a busca faz
    assert "09010" not in str(erro.value)  # a mensagem não leva o CEP


def test_cep_invalido_volta_ao_formulario_sem_sair_para_a_rede(client, na_demonstracao, superusuario, monkeypatch):
    consultados = []
    monkeypatch.setattr(views_do_nucleo, "consultar_cep", consultados.append)
    client.force_login(superusuario)

    resposta = client.post(URL, {"cep": "123"})

    assert resposta.status_code == 200
    assert consultados == []
