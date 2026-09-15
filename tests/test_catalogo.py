from importlib import import_module

import pytest
from django.apps import apps
from django.db import IntegrityError

from catalogo.models import Servico

seed = import_module("catalogo.migrations.0002_seed_servicos").seed

SLUGS = {
    "banho",
    "tosa-higienica",
    "tosa-maquina",
    "tosa-tesoura",
    "hidratacao",
    "desembolo",
    "trimming",
    "stripping",
    "corte-unhas",
    "limpeza-ouvido",
    "escovacao-dentes",
}


@pytest.mark.django_db
def test_seed_cria_os_onze_servicos():
    assert set(Servico.objects.values_list("slug", flat=True)) == SLUGS


@pytest.mark.django_db
def test_slug_e_unico():
    with pytest.raises(IntegrityError):
        Servico.objects.create(slug="banho", nome="Banho outra vez", ordem=999)


@pytest.mark.django_db
def test_seed_rodado_duas_vezes_nao_duplica():
    seed(apps, None)
    assert Servico.objects.count() == 11


@pytest.mark.django_db
def test_rotulos_travados_sao_os_cosmeticos():
    """§1.4 e §1.11 — "tosa da raça" foi renomeado em 14/09, e "limpeza dental"
    faria o tutor entender remoção de tártaro, que é procedimento veterinário."""
    assert Servico.objects.get(slug="tosa-tesoura").nome == "Tosa na tesoura"
    assert Servico.objects.get(slug="escovacao-dentes").nome == "Escovação de dentes"

    nomes = " ".join(Servico.objects.values_list("nome", flat=True)).lower()
    for proibido in ("tosa da raça", "limpeza dental", "higiene bucal"):
        assert proibido not in nomes
