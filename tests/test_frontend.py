from pathlib import Path

from django.conf import settings


def test_login_retorna_200_e_referencia_css_e_htmx(client):
    response = client.get("/entrar/")

    assert response.status_code == 200
    assert b"css/output.css" in response.content
    assert b"js/htmx.min.js" in response.content


def test_output_css_foi_gerado_com_a_classe_do_template():
    """`.bg-teal-700` é o botão de `registration/login.html` — um template NOVO da
    E3.5 C1, sob `templates/`. Pega `@source` mal configurado (§13.9) e CSS
    desatualizado esquecido antes do commit."""
    output_css = Path(settings.BASE_DIR) / "static" / "css" / "output.css"

    assert output_css.exists(), "rode `npm run build` antes de commitar"
    assert b".bg-teal-700" in output_css.read_bytes()
