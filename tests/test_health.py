import pytest
from django.db import OperationalError, connection


@pytest.mark.django_db
def test_health_retorna_200_quando_banco_responde(client):
    response = client.get("/health/")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_retorna_503_quando_banco_falha(client, monkeypatch):
    def cursor_com_falha(*args, **kwargs):
        raise OperationalError("banco fora do ar")

    monkeypatch.setattr(connection, "cursor", cursor_com_falha)

    response = client.get("/health/")

    assert response.status_code == 503
    assert response.json()["status"] == "erro"
