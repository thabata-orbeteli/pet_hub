"""Login, logout e despacho por papel (E3.5 C1, §17) — a porta das telas."""

import re

import pytest
from django.contrib.auth import get_user_model
from django.template.loader import render_to_string
from django.test import RequestFactory

from contas.models import Membro, PerfilCliente
from fornecedores.models import Empresa

SENHA = "senha-de-teste-123"


@pytest.fixture
def usuario(db):
    """Com senha de verdade — é o único teste que passa pelo formulário de login
    (o hasher MD5 do conftest mantém o custo baixo)."""
    return get_user_model().objects.create_user(username="pessoa", password=SENHA)


@pytest.fixture
def membro(usuario):
    empresa = Empresa.objects.create(razao_social="Empresa A", cnpj="11111111000111")
    return Membro.objects.create(user=usuario, empresa=empresa, papel=Membro.Papel.DONO)


@pytest.fixture
def perfil_cliente(usuario):
    return PerfilCliente.objects.create(user=usuario, telefone="11999990000")


def _entrar(client, usuario, next_=None):
    dados = {"username": usuario.username, "password": SENHA}
    if next_:
        dados["next"] = next_
    return client.post("/entrar/", dados)


# ─── anônimo ───


@pytest.mark.django_db
def test_anonimo_que_abre_o_inicio_vai_para_a_busca(client):
    """Decisão de 14/11 (D1, T-056): a busca não pede conta, então a porta de
    entrada do visitante é ela, não o login."""
    resposta = client.get("/")

    assert resposta.status_code == 302
    assert resposta.url == "/busca/"
    assert client.get("/busca/").status_code == 200


def test_anonimo_no_painel_vai_para_o_login_e_volta_depois(client):
    """Controle: o que exige conta continua mandando ao login."""
    resposta = client.get("/painel/agenda/")

    assert resposta.status_code == 302
    assert resposta.url == "/entrar/?next=/painel/agenda/"


def test_pagina_de_login_abre_para_anonimo(client):
    resposta = client.get("/entrar/")

    assert resposta.status_code == 200
    assert b'name="password"' in resposta.content


def test_login_com_senha_errada_avisa_em_portugues(client, usuario):
    resposta = client.post("/entrar/", {"username": usuario.username, "password": "errada"})

    assert resposta.status_code == 200
    assert "senha" in resposta.content.decode().lower()
    assert "Please enter" not in resposta.content.decode()


# ─── despacho por papel: o caminho inteiro, com POST no login ───


def test_membro_cai_na_agenda_do_dia(client, usuario, membro):
    resposta = _entrar(client, usuario)

    assert resposta.status_code == 302
    assert resposta.url == "/"
    assert client.get("/", follow=False).url == "/painel/agenda/"
    assert client.get("/painel/agenda/").status_code == 200


def test_cliente_cai_na_busca(client, usuario, perfil_cliente):
    _entrar(client, usuario)

    assert client.get("/").url == "/busca/"
    assert client.get("/busca/").status_code == 200


def test_quem_e_membro_e_cliente_cai_na_agenda(client, usuario, membro, perfil_cliente):
    """Dono de pet shop que também é tutor: o painel vem primeiro."""
    _entrar(client, usuario)

    assert client.get("/").url == "/painel/agenda/"


def test_staff_sem_papel_cai_no_admin(client, usuario):
    usuario.is_staff = True
    usuario.save()
    _entrar(client, usuario)

    assert client.get("/").url == "/admin/"


def test_usuario_sem_papel_e_sem_staff_recebe_403(client, usuario):
    _entrar(client, usuario)

    resposta = client.get("/")

    assert resposta.status_code == 403
    assert "não tem acesso" in resposta.content.decode()


# ─── cada rota confere o papel ───


def test_cliente_nao_entra_na_agenda_do_fornecedor(client, usuario, perfil_cliente):
    client.force_login(usuario)

    assert client.get("/painel/agenda/").status_code == 403


@pytest.mark.django_db
def test_busca_e_publica_e_o_membro_a_ve_como_visitante(client, usuario, membro):
    """Desde 14/11/2026 a busca não exige conta (§3.8.7) — é dado público. Quem
    é do pet shop e abre a busca é um visitante: sem filtro de pet, sem 403."""
    client.force_login(usuario)

    resposta = client.get("/busca/")

    assert resposta.status_code == 200
    assert b'name="pet"' not in resposta.content


@pytest.mark.django_db
def test_agendar_continua_exigindo_conta_de_cliente(client, usuario, membro):
    """O que a busca soltou fica solto só na busca: o carrinho segue 403 para quem
    não é tutor, e redireciona o anônimo (`test_busca_sem_cadastro.py`)."""
    client.force_login(usuario)

    assert client.get("/fornecedores/00000000-0000-4000-8000-000000000001/carrinho/").status_code == 403


# ─── logout ───


def test_sair_encerra_a_sessao(client, usuario, membro):
    client.force_login(usuario)

    resposta = client.post("/sair/")

    assert resposta.status_code == 302
    assert resposta.url == "/entrar/"
    assert client.get("/painel/agenda/").status_code == 302


# ─── base.html ───


def _cabecalho(html):
    return re.search(r"<header.*?</header>", html, re.S).group(0)


def _principal(html):
    return re.search(r"<main.*?</main>", html, re.S).group(0)


LINK_BUSCAR = re.compile(r'<a href="/busca/"[^>]*>\s*Buscar\s*</a>')


@pytest.mark.django_db
def test_login_leva_a_busca_no_cabecalho_e_no_corpo(client):
    """T-056: o visitante que caiu no login chega à busca sem digitar a URL."""
    html = client.get("/entrar/").content.decode()

    assert LINK_BUSCAR.search(_cabecalho(html))
    assert LINK_BUSCAR.search(_principal(html))
    assert "aria-current" not in _cabecalho(html), "fora da busca o link não é a página atual"


@pytest.mark.django_db
def test_busca_marca_o_proprio_link_no_cabecalho(client):
    cabecalho = _cabecalho(client.get("/busca/").content.decode())

    assert re.search(r'<a href="/busca/"[^>]*aria-current="page"', cabecalho)


LINK_AGENDAMENTOS = re.compile(r'<a href="/meus-agendamentos/"[^>]*>\s*Agendamentos\s*</a>')
LINK_MINHA_CONTA = re.compile(r'<a href="/conta/"[^>]*>\s*Minha conta\s*</a>')


def test_tutor_logado_navega_pelo_cabecalho_e_sai_em_minha_conta(client, usuario, perfil_cliente):
    """T-086 (decisão de 10/12/2026): o tutor logado tem *"Buscar"*, *"Agendamentos"* e
    *"Minha conta"* no cabeçalho; *"Sair"* fica no fim de Minha conta."""
    client.force_login(usuario)

    cabecalho = _cabecalho(client.get("/busca/").content.decode())

    assert LINK_BUSCAR.search(cabecalho)
    assert LINK_AGENDAMENTOS.search(cabecalho)
    assert LINK_MINHA_CONTA.search(cabecalho)
    assert "Sair" not in cabecalho and "/sair/" not in cabecalho
    assert "/sair/" in _principal(client.get("/conta/").content.decode())


@pytest.mark.parametrize(("url", "link"), [("/meus-agendamentos/", "/meus-agendamentos/"), ("/conta/", "/conta/")])
def test_o_link_da_pagina_atual_e_marcado(client, usuario, perfil_cliente, url, link):
    client.force_login(usuario)

    cabecalho = _cabecalho(client.get(url).content.decode())

    assert re.search(rf'<a href="{link}"[^>]*aria-current="page"', cabecalho)
    assert not re.search(r'<a href="/busca/"[^>]*aria-current', cabecalho)


def test_membro_na_busca_nao_tem_a_navegacao_do_tutor(client, usuario, membro):
    """Controle: quem é só do pet shop, na busca, segue com *"Buscar"* e *"Sair"* — sem
    Minha conta nem Agendamentos, que são do tutor (403 para ele)."""
    client.force_login(usuario)

    cabecalho = _cabecalho(client.get("/busca/").content.decode())

    assert LINK_BUSCAR.search(cabecalho) and "Sair" in cabecalho
    assert "/conta/" not in cabecalho and "/meus-agendamentos/" not in cabecalho


@pytest.mark.django_db
def test_visitante_nao_tem_a_navegacao_do_tutor(client):
    cabecalho = _cabecalho(client.get("/busca/").content.decode())

    assert LINK_BUSCAR.search(cabecalho) and "Entrar" in cabecalho
    assert "/conta/" not in cabecalho and "/meus-agendamentos/" not in cabecalho and "Sair" not in cabecalho


def test_agenda_do_dono_nao_tem_buscar_no_cabecalho(client, usuario, membro):
    """O painel é a tela do dono; a navegação dele é outra (T-075): o "Sair" do dono
    fica no menu — no "Mais" do celular e no pé da barra lateral (N2, N6, N8)."""
    client.force_login(usuario)

    html = client.get("/painel/agenda/").content.decode()

    assert "/busca/" not in html
    assert html.count('data-sair') == 2


def test_quem_e_membro_e_tutor_tem_sair_no_painel(client, usuario, membro, perfil_cliente):
    """O *"Sair"* do tutor foi para Minha conta, mas no painel ele continua à vista —
    no menu do painel (T-075, N2, N9) —, inclusive para quem também é tutor, que não
    tem Minha conta ali: a volta ao lado do tutor é a troca *"Meus pets"*."""
    client.force_login(usuario)

    html = client.get("/painel/agenda/").content.decode()

    assert html.count('data-sair') == 2 and 'action="/sair/"' in html
    assert "/conta/" not in html


def test_pagina_logada_manda_o_csrf_em_todo_pedido_htmx(client, usuario, membro):
    client.force_login(usuario)

    html = client.get("/painel/agenda/").content.decode()

    assert re.search(r"""hx-headers='\{"X-CSRFToken": "[A-Za-z0-9]{32,}"\}'""", html), "token ausente ou vazio"


def test_base_mostra_as_mensagens_do_django(usuario):
    from django.contrib.messages.storage.fallback import FallbackStorage
    from django.contrib import messages

    request = RequestFactory().get("/")
    request.user = usuario
    request.session = {}
    request._messages = FallbackStorage(request)
    messages.success(request, "Deu certo.")
    messages.error(request, "Deu errado.")

    html = render_to_string("registration/login.html", {"form": None}, request=request)

    assert "Deu certo." in html
    assert "Deu errado." in html


@pytest.mark.parametrize(
    "url",
    [
        "/painel/catalogo/",
        "/painel/catalogo/tabela/",
        "/painel/catalogo/o-que-atendo/",
        "/painel/catalogo/o-que-atendo/onde-atende/",
    ],
)
def test_as_telas_do_catalogo_tem_o_sair_do_menu(client, duas_empresas, url):
    """Toda tela do painel herda o menu (T-075), e com ele o *"Sair"* (T-086) — sem ele,
    o dono ficaria sem sair dali. *"Onde atende"* é só do Pet Móvel: a unidade vai na URL."""
    client.force_login(duas_empresas.membro_dono_a.user)

    resposta = client.get(url, {"unidade": str(duas_empresas.fornecedor_a_movel.uuid)})

    assert resposta.status_code == 200
    html = resposta.content.decode()
    assert html.count("data-sair") == 2 and 'action="/sair/"' in html and "/busca/" not in html


@pytest.mark.django_db
def test_o_painel_da_equipe_tem_sair_no_cabecalho(client):
    client.force_login(get_user_model().objects.create_superuser(username="equipe", password=SENHA))

    cabecalho = _cabecalho(client.get("/equipe/").content.decode())

    assert "Painel da equipe" in cabecalho and 'action="/sair/"' in cabecalho
