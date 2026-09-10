from pathlib import Path

from django.conf import settings


def test_home_retorna_200_e_referencia_output_css(client):
    response = client.get("/")

    assert response.status_code == 200
    assert b"css/output.css" in response.content


def test_output_css_foi_gerado_com_a_classe_do_template():
    output_css = Path(settings.BASE_DIR) / "static" / "css" / "output.css"

    assert output_css.exists(), "rode `npm run build` antes de commitar"
    assert b".bg-fuchsia-700" in output_css.read_bytes()
