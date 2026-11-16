"""Marca é configuração, nunca texto fixo (`docs/marca-identidade.md` §2, T-002).

"Pet Hub" segue como nome INTERNO (repositório, apps, banco); o nome que a tela
mostra vem de `settings.BRAND`, com a concordância derivada do gênero da marca.
"""

import ast
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured

from nucleo.marca import marca

RAIZ = Path(settings.BASE_DIR)
FORA_DA_VARREDURA = {"tests", "migrations", ".venv", "node_modules", "staticfiles", "docs", "claude"}

PET_HUB_MASCULINO = {
    "name": "Pet Hub",
    "genero": "masculino",
    "tagline": "",
    "support_whatsapp": "",
    "logo": "",
}


def _docstrings(arvore):
    """Os nós de docstring — falar do nome interno num docstring é permitido."""
    nos = set()
    for no in ast.walk(arvore):
        if isinstance(no, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            corpo = no.body
            if corpo and isinstance(corpo[0], ast.Expr) and isinstance(corpo[0].value, ast.Constant):
                nos.add(id(corpo[0].value))
    return nos


def _py_de_app():
    for caminho in RAIZ.rglob("*.py"):
        partes = set(caminho.relative_to(RAIZ).parts)
        if partes & FORA_DA_VARREDURA:
            continue
        yield caminho


# ─── nenhum "Pet Hub" de tela escrito à mão ───


def test_nenhum_template_escreve_o_nome_a_mao():
    achados = [
        f"{caminho.relative_to(RAIZ)}:{n}"
        for caminho in (RAIZ / "templates").rglob("*.html")
        for n, linha in enumerate(caminho.read_text().splitlines(), 1)
        if "Pet Hub" in linha
    ]

    assert achados == []


def test_nenhum_texto_de_tela_em_python_escreve_o_nome_a_mao():
    achados = []
    for caminho in _py_de_app():
        arvore = ast.parse(caminho.read_text())
        docstrings = _docstrings(arvore)
        for no in ast.walk(arvore):
            if (
                isinstance(no, ast.Constant)
                and isinstance(no.value, str)
                and "Pet Hub" in no.value
                and id(no) not in docstrings
            ):
                achados.append(f"{caminho.relative_to(RAIZ)}:{no.lineno}")

    assert achados == []


def test_as_varreduras_enxergam_os_arquivos():
    """Controle: se o filtro engolisse tudo, os dois testes acima passariam vazios."""
    py = {str(c.relative_to(RAIZ)) for c in _py_de_app()}
    html = {str(c.relative_to(RAIZ)) for c in (RAIZ / "templates").rglob("*.html")}

    assert "agendamentos/views.py" in py
    assert "config/settings.py" in py
    assert "templates/base.html" in html
    assert "templates/403.html" in html


# ─── concordância vem do gênero da marca ───


def test_marca_feminina_concorda_com_a_auzza():
    m = marca()

    assert m["name"] == "Auzza"
    assert m["de"] == "da Auzza"
    assert m["por"] == "pela Auzza"
    assert m["em"] == "na Auzza"


def test_marca_masculina_concorda_pela_configuracao(settings):
    """Controle: trocar `BRAND` muda o texto — prova que não está cravado."""
    settings.BRAND = PET_HUB_MASCULINO

    m = marca()

    assert m["de"] == "do Pet Hub"
    assert m["por"] == "pelo Pet Hub"
    assert m["em"] == "no Pet Hub"


@pytest.mark.parametrize(
    "brand",
    [
        {**PET_HUB_MASCULINO, "genero": "neutro"},
        {k: v for k, v in PET_HUB_MASCULINO.items() if k != "name"},
    ],
    ids=["genero-desconhecido", "sem-nome"],
)
def test_brand_mal_configurado_falha_alto(settings, brand):
    settings.BRAND = brand

    with pytest.raises(ImproperlyConfigured):
        marca()


# ─── o context processor leva a marca para toda tela ───


def test_login_mostra_a_marca_no_titulo_e_no_logo(client):
    html = client.get("/entrar/").content.decode()

    assert "<title>Entrar · Auzza</title>" in html
    assert 'data-logo>Auzza</span>' in html


def test_trocar_brand_troca_a_tela(client, settings):
    settings.BRAND = PET_HUB_MASCULINO

    html = client.get("/entrar/").content.decode()

    assert "<title>Entrar · Pet Hub</title>" in html
    assert "Auzza" not in html


def test_403_fala_com_a_equipe_da_auzza(client, db):
    usuario = get_user_model().objects.create_user(username="sem-papel")
    client.force_login(usuario)

    resposta = client.get("/")

    assert resposta.status_code == 403
    assert "fale com a equipe da Auzza" in resposta.content.decode()


def test_logo_em_arquivo_quando_configurado(client, settings):
    settings.BRAND = {**settings.BRAND, "logo": "img/logo.svg"}

    html = client.get("/entrar/").content.decode()

    assert '<img src="/static/img/logo.svg" alt="Auzza"' in html
    assert "data-logo>" not in html


# ─── a fonte e os tokens chegam à página ───


def test_base_carrega_a_fonte_da_marca(client):
    html = client.get("/entrar/").content.decode()

    assert "fonts.googleapis.com/css2?family=Manrope" in html
    assert "font-body" in html


@pytest.mark.parametrize(
    "trecho",
    [
        "--color-brand-primary:",
        "--color-danger-bg:",
        "--text-titulo:",
        "--text-titulo-pagina:",
        ".text-brand-primary",
        ".font-display",
        ".font-body",
    ],
)
def test_output_css_traz_os_tokens_da_marca(trecho):
    output_css = RAIZ / "static" / "css" / "output.css"

    assert trecho.encode() in output_css.read_bytes()
