"""T-077 — páginas de erro (`docs/arch/telas.md` §17.11.20 · `docs/mocks/erros.html` E1–E7).

404 por papel; a 500 renderiza sem banco; nenhum detalhe técnico com `DEBUG` desligado."""

import re

import pytest
from django.contrib.auth import get_user_model
from django.test import Client, RequestFactory

from contas.models import PerfilCliente
from nucleo import views as nucleo_views
from tests.apoio_celular import celular_unico
from tests.urls_paginas_de_erro import DETALHE_TECNICO, MENSAGEM_DO_404

pytestmark = pytest.mark.urls("tests.urls_paginas_de_erro")

ENDERECO_INEXISTENTE = "/nao-existe-mesmo-xyz/"


@pytest.fixture(autouse=True)
def _sem_debug(settings):
    settings.DEBUG = False


def _cliente(usuario=None):
    cliente = Client(raise_request_exception=False)
    if usuario is not None:
        cliente.force_login(usuario)
    return cliente


def _texto_visivel(html):
    """Só o texto da tela: sem tags e sem atributos (a URL da fonte tem "500" no peso)."""
    return re.sub(r"<[^>]*>", " ", html)


def _saida(resposta):
    html = resposta.content.decode()
    return [s for s in ("agenda", "backoffice", "busca") if f'data-saida="{s}"' in html]


# --- 404 por papel -------------------------------------------------------------------


@pytest.mark.django_db
def test_404_do_visitante_vai_para_a_busca():
    resposta = _cliente().get(ENDERECO_INEXISTENTE)

    assert resposta.status_code == 404
    assert "Não encontramos essa página." in resposta.content.decode()
    assert _saida(resposta) == ["busca"]
    assert 'href="/busca/"' in resposta.content.decode()


@pytest.mark.django_db
def test_404_do_tutor_vai_para_a_busca():
    usuario = get_user_model().objects.create_user(username="tutor_404")
    PerfilCliente.objects.create(user=usuario, telefone=celular_unico())

    resposta = _cliente(usuario).get(ENDERECO_INEXISTENTE)

    assert resposta.status_code == 404
    assert _saida(resposta) == ["busca"]


@pytest.mark.django_db
@pytest.mark.parametrize("membro", ["membro_dono_a", "membro_operador_a_fixo"])
def test_404_do_dono_e_do_operador_vai_para_a_agenda_do_dia(duas_empresas, membro):
    usuario = getattr(duas_empresas, membro).user

    resposta = _cliente(usuario).get(ENDERECO_INEXISTENTE)

    assert resposta.status_code == 404
    assert _saida(resposta) == ["agenda"]
    assert 'href="/painel/agenda/"' in resposta.content.decode()
    # A página não usa o nome do pet shop nem da pessoa (E2).
    assert duas_empresas.empresa_a.razao_social not in resposta.content.decode()
    assert duas_empresas.fornecedor_a_fixo.nome not in resposta.content.decode()


@pytest.mark.django_db
def test_404_da_equipe_vai_para_o_back_office():
    equipe = get_user_model().objects.create_superuser("equipe_404", "equipe@pethub.test", None)

    resposta = _cliente(equipe).get(ENDERECO_INEXISTENTE)

    assert resposta.status_code == 404
    assert _saida(resposta) == ["backoffice"]
    assert 'href="/equipe/"' in resposta.content.decode()


@pytest.mark.django_db
def test_404_de_quem_e_so_staff_sem_back_office_vai_para_a_busca():
    """O back-office é só do superusuário (`exige_superusuario`): mandar o `is_staff`
    comum para lá seria trocar a 404 por um 403."""
    staff = get_user_model().objects.create_user(username="staff_404", is_staff=True)

    resposta = _cliente(staff).get(ENDERECO_INEXISTENTE)

    assert _saida(resposta) == ["busca"]


@pytest.mark.django_db
def test_404_de_membro_que_tambem_e_tutor_vai_para_a_agenda(duas_empresas):
    """A mesma ordem do `inicio`: membro primeiro."""
    usuario = duas_empresas.membro_dono_a.user
    PerfilCliente.objects.create(user=usuario, telefone=celular_unico())

    assert _saida(_cliente(usuario).get(ENDERECO_INEXISTENTE)) == ["agenda"]


@pytest.mark.django_db
def test_404_sem_banco_cai_na_busca_e_continua_404(monkeypatch):
    """O botão nunca transforma a 404 numa 500."""
    from django.db import DatabaseError

    usuario = get_user_model().objects.create_user(username="sem_banco_404")

    def quebra(*args, **kwargs):
        raise DatabaseError("banco fora")

    monkeypatch.setattr(nucleo_views.Membro.objects, "filter", quebra)
    resposta = _cliente(usuario).get(ENDERECO_INEXISTENTE)

    assert resposta.status_code == 404
    assert _saida(resposta) == ["busca"]


@pytest.mark.django_db
def test_404_nao_mostra_o_endereco_digitado_nem_a_mensagem_do_http404():
    resposta = _cliente().get("/teste/nao-acha/")
    html = resposta.content.decode()

    assert resposta.status_code == 404
    assert MENSAGEM_DO_404 not in html
    assert "nao-acha" not in html
    assert "404" not in _texto_visivel(html)  # sem código de erro na tela (E1)

    html_inexistente = _cliente().get(ENDERECO_INEXISTENTE).content.decode()
    assert "nao-existe-mesmo-xyz" not in html_inexistente


# --- 500 -----------------------------------------------------------------------------


def test_500_renderiza_sem_banco():
    """Sem `django_db`: qualquer consulta aqui levanta erro do pytest-django. A 500 é
    estática — nada de usuário, sessão ou banco."""
    resposta = nucleo_views.erro_do_servidor(RequestFactory().get("/qualquer/"))
    html = resposta.content.decode()

    assert resposta.status_code == 500
    assert "Algo deu errado do nosso lado." in html
    assert "Tente de novo em instantes." in html
    assert "Tentar de novo" in html
    assert 'href="/" data-voltar-ao-inicio' in html
    assert "Auzza" in html  # a marca vem da configuração


def test_500_sem_banco_mesmo_com_usuario_logado_na_requisicao():
    """O `request.user` preguiçoso consultaria o banco no primeiro acesso: a 500 não
    toca nele."""

    class UsuarioQueNaoPodeSerLido:
        def __getattr__(self, nome):
            raise AssertionError("a 500 leu o usuário")

    requisicao = RequestFactory().get("/qualquer/")
    requisicao.user = UsuarioQueNaoPodeSerLido()

    assert nucleo_views.erro_do_servidor(requisicao).status_code == 500


def test_500_com_o_contato_da_equipe(settings):
    settings.EQUIPE_WHATSAPP = "+55 (11) 99999-0000"
    settings.EQUIPE_EMAIL = "equipe@exemplo.test"

    html = nucleo_views.erro_do_servidor(RequestFactory().get("/")).content.decode()

    assert 'href="https://wa.me/5511999990000"' in html
    assert "WhatsApp da equipe Auzza" in html
    assert 'href="mailto:equipe@exemplo.test"' in html
    assert "data-contato-sem-configuracao" not in html


def test_500_sem_contato_configurado_nao_inventa_numero(settings):
    settings.EQUIPE_WHATSAPP = ""
    settings.EQUIPE_EMAIL = ""

    html = nucleo_views.erro_do_servidor(RequestFactory().get("/")).content.decode()

    assert "Se continuar, fale com a equipe da Auzza." in html
    assert "wa.me" not in html
    assert "mailto:" not in html


def test_500_que_nao_renderiza_cai_na_pagina_minima(monkeypatch):
    """A 500 nunca vira outro 500: se até o template quebrar, sai o texto puro."""

    def quebra(*args, **kwargs):
        raise ValueError("Missing staticfiles manifest entry for 'css/output.css'")

    monkeypatch.setattr(nucleo_views.loader, "render_to_string", quebra)
    resposta = nucleo_views.erro_do_servidor(RequestFactory().get("/"))
    html = resposta.content.decode()

    assert resposta.status_code == 500
    assert "Algo deu errado do nosso lado." in html
    assert 'href="/"' in html
    assert "manifest" not in html


@pytest.mark.django_db
def test_500_de_verdade_nao_mostra_detalhe_tecnico_com_debug_desligado():
    resposta = _cliente().get("/teste/explode/")
    html = resposta.content.decode()

    assert resposta.status_code == 500
    assert "Algo deu errado do nosso lado." in html
    assert DETALHE_TECNICO not in html
    assert "RuntimeError" not in html
    assert "Traceback" not in html
    assert "/teste/explode/" not in html
    assert "500" not in _texto_visivel(html)  # sem código de erro na tela


@pytest.mark.django_db
def test_500_de_verdade_de_quem_esta_logado_e_a_mesma_pagina(duas_empresas):
    """Genérica para todo mundo: nem o nome do pet shop, nem a agenda."""
    html = _cliente(duas_empresas.membro_dono_a.user).get("/teste/explode/").content.decode()

    assert "Algo deu errado do nosso lado." in html
    assert duas_empresas.empresa_a.razao_social not in html
    assert "/painel/agenda/" not in html
