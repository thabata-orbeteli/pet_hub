"""Frontend estático: build do Tailwind, tokens da marca e alvo de toque.

Cor é token do `@theme`, nunca classe crua do Tailwind (`marca-identidade.md` §2);
todo controle clicável tem o alvo mínimo de toque, 48 px no tutor e 56 px no balcão
(§3.4) — `min-h-toque`, cujo valor o `data-registro` do `<body>` decide (T-003).
"""

import re
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model

from contas.models import Membro
from fornecedores.models import Empresa

RAIZ = Path(settings.BASE_DIR)
OUTPUT_CSS = RAIZ / "static" / "css" / "output.css"


def test_login_retorna_200_e_referencia_css_e_htmx(client):
    response = client.get("/entrar/")

    assert response.status_code == 200
    assert b"css/output.css" in response.content
    assert b"js/htmx.min.js" in response.content


@pytest.mark.parametrize(
    "classe",
    [
        # Botão de `registration/login.html` (E3.5 C1).
        ".bg-brand-primary",
        # Aviso de `busca/_resultados.html` (E3.5 C2).
        ".bg-warning-bg",
        # Alvo de toque de todo controle (T-003).
        ".min-h-toque",
    ],
)
def test_output_css_foi_gerado_com_a_classe_do_template(classe):
    """Uma classe distintiva por leva de template, sob `templates/`. Pega
    `@source` mal configurado (§13.9) e CSS desatualizado esquecido antes do
    commit — o `output.css` versionado é o que vai ao ar."""
    assert OUTPUT_CSS.exists(), "rode `npm run build` antes de commitar"
    assert classe.encode() in OUTPUT_CSS.read_bytes()


def test_output_css_tem_o_toque_do_balcao():
    """O 56 px do balcão é a variável trocada sob `data-registro="balcao"`; sem a
    regra no CSS buildado, o painel cai nos 48 px do tutor em silêncio."""
    css = OUTPUT_CSS.read_text()

    assert "--spacing-toque-balcao" in css
    assert re.search(r'\[data-registro="?balcao"?\]\s*\{[^}]*--spacing-toque:\s*var\(--spacing-toque-balcao\)', css)


# ─── nenhuma cor crua do Tailwind ───

PALETA = (
    "slate|gray|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky"
    "|blue|indigo|violet|purple|fuchsia|pink|rose"
)
PREFIXOS = (
    "bg|text|border(?:-[trblxy])?|ring|ring-offset|outline|divide|from|via|to|fill|stroke"
    "|accent|caret|decoration|placeholder|shadow"
)
COR_CRUA = re.compile(
    rf"(?<![\w-])(?:[\w-]+:)*(?:{PREFIXOS})-(?:(?:{PALETA})-\d{{2,3}}|white|black)(?:/\d+)?(?![\w-])"
)


def _arquivos_varridos():
    """Templates e o Python de `nucleo/` — o `@source` do `input.css` lê os dois."""
    yield from (RAIZ / "templates").rglob("*.html")
    yield from (RAIZ / "nucleo").rglob("*.py")


def test_a_regex_de_cor_crua_pega_as_formas_conhecidas():
    """Controle positivo: se a regex não pegasse nada, a varredura passaria vazia."""
    for classe in ["bg-teal-700", "hover:text-white", "border-slate-300", "bg-amber-100/50", "md:ring-red-50"]:
        assert COR_CRUA.search(f'class="px-4 {classe} rounded"'), classe

    for token in ["bg-brand-primary", "text-text-muted", "border-border", "bg-warning-bg", "text-sm"]:
        assert not COR_CRUA.search(f'class="{token}"'), token


def test_nenhuma_cor_crua_do_tailwind():
    arquivos = list(_arquivos_varridos())
    assert len(arquivos) > 10, "a varredura não está enxergando os arquivos"

    achados = [
        f"{caminho.relative_to(RAIZ)}:{n}: {m.group(0)}"
        for caminho in arquivos
        for n, linha in enumerate(caminho.read_text().splitlines(), 1)
        for m in COR_CRUA.finditer(linha)
    ]

    assert achados == []


# ─── alvo de toque ───

TAG_CONTROLE = re.compile(r"<(a|button|select|input)\b[^>]*>", re.S)
LABEL_COM_CHECKBOX = re.compile(r"<label\b[^>]*>\s*<input\b[^>]*type=\"(checkbox|radio)\"", re.S)
NAO_CLICAVEL = re.compile(r'type="(hidden|checkbox|radio)"')


def _sem_alvo(html):
    """As tags de controle de `html` que não têm `min-h-toque`."""
    faltando = []
    for m in TAG_CONTROLE.finditer(html):
        tag = m.group(0)
        if m.group(1) == "input" and NAO_CLICAVEL.search(tag):
            continue  # checkbox e rádio medem pelo <label> que os envolve
        if "min-h-toque" not in tag:
            faltando.append(tag)
    for m in LABEL_COM_CHECKBOX.finditer(html):
        if "min-h-toque" not in m.group(0).split(">")[0]:
            faltando.append(m.group(0))
    return faltando


def test_o_verificador_de_toque_acusa_controle_pequeno():
    """Controle positivo: cada forma de controle pequeno é acusada, e a grande não."""
    assert _sem_alvo('<a href="#" class="text-sm underline">Voltar</a>')
    assert _sem_alvo('<button type="submit" class="px-4 py-2">Usar</button>')
    assert _sem_alvo('<input type="text" name="cep" class="px-3 py-2">')
    assert _sem_alvo('<select name="pet" class="px-3">')
    assert _sem_alvo('<label class="flex gap-2">\n    <input type="checkbox" name="servico">')
    assert _sem_alvo('<label class="flex gap-2">\n    <input type="radio" name="tipo" class="sr-only">')

    assert not _sem_alvo('<a href="#" class="inline-flex min-h-toque items-center">Voltar</a>')
    assert not _sem_alvo('<input type="hidden" name="pet" value="1">')
    assert not _sem_alvo('<label class="flex min-h-toque gap-2">\n    <input type="checkbox" class="size-5">')
    assert not _sem_alvo('<label class="flex min-h-toque gap-2">\n    <input type="radio" class="sr-only">')


def test_todo_controle_clicavel_tem_o_alvo_de_toque():
    templates = list((RAIZ / "templates").rglob("*.html"))
    assert len(templates) > 10, "a varredura não está enxergando os templates"

    achados = [
        f"{caminho.relative_to(RAIZ)}: {tag}"
        for caminho in templates
        for tag in _sem_alvo(caminho.read_text())
    ]

    assert achados == []


@pytest.fixture
def membro(db):
    usuario = get_user_model().objects.create_user(username="dono")
    empresa = Empresa.objects.create(razao_social="Empresa A", cnpj="11111111000111")
    Membro.objects.create(user=usuario, empresa=empresa, papel=Membro.Papel.DONO)
    return usuario


def test_o_painel_e_registro_balcao(client, membro):
    """56 px no balcão: o painel declara o registro, e o token faz o resto."""
    client.force_login(membro)

    html = client.get("/painel/agenda/").content.decode()

    assert 'data-registro="balcao"' in html


def test_a_tela_do_tutor_e_registro_tutor(client, db):
    html = client.get("/entrar/").content.decode()

    assert 'data-registro="tutor"' in html
