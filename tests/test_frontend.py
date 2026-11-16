from pathlib import Path

import pytest
from django.conf import settings


def test_login_retorna_200_e_referencia_css_e_htmx(client):
    response = client.get("/entrar/")

    assert response.status_code == 200
    assert b"css/output.css" in response.content
    assert b"js/htmx.min.js" in response.content


@pytest.mark.parametrize(
    "classe",
    [
        # Botão de `registration/login.html` (E3.5 C1).
        ".bg-teal-700",
        # Selo "vai até você" de `busca/_resultados.html` (E3.5 C2) — só ali usa `-100`.
        ".bg-amber-100",
    ],
)
def test_output_css_foi_gerado_com_a_classe_do_template(classe):
    """Uma classe distintiva por leva de template NOVO, sob `templates/`. Pega
    `@source` mal configurado (§13.9) e CSS desatualizado esquecido antes do
    commit — o `output.css` versionado é o que vai ao ar."""
    output_css = Path(settings.BASE_DIR) / "static" / "css" / "output.css"

    assert output_css.exists(), "rode `npm run build` antes de commitar"
    assert classe.encode() in output_css.read_bytes()
