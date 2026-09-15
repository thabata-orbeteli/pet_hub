from importlib import import_module

import pytest
from django.apps import apps
from django.db import IntegrityError

from catalogo.models import AplicabilidadeServico, Servico
from catalogo.services import servico_aplicavel, servicos_aplicaveis
from pets.models import Especie, Pelagem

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


# ─── AplicabilidadeServico — §5.7 virando código ───


@pytest.mark.django_db
def test_aplicabilidade_tem_exatamente_seis_bloqueios():
    assert AplicabilidadeServico.objects.count() == 6


@pytest.mark.django_db
def test_gato_pelo_longo_nao_bloqueia_nada():
    """§5.7 — quem não oferece trimming em gato é o fornecedor, não a plataforma."""
    assert servicos_aplicaveis(Especie.GATO, Pelagem.LONGO).count() == 11


@pytest.mark.django_db
def test_trimming_e_stripping_aplicaveis_em_cao_pelo_duplo():
    """§1.7, §1.8 — são os dois serviços que removem subpelo."""
    assert servico_aplicavel(Servico.objects.get(slug="trimming"), Especie.CAO, Pelagem.DUPLO)
    assert servico_aplicavel(Servico.objects.get(slug="stripping"), Especie.CAO, Pelagem.DUPLO)


@pytest.mark.django_db
def test_tosa_tesoura_e_aplicavel_em_cao_pelo_duplo():
    """§1.4 — é o ursinho do Spitz, não bloqueado."""
    assert servico_aplicavel(Servico.objects.get(slug="tosa-tesoura"), Especie.CAO, Pelagem.DUPLO)


@pytest.mark.django_db
def test_tosa_maquina_e_bloqueada_em_cao_pelo_duplo():
    """§5.7 — corta na raiz, atinge o subpelo, prejudica a termorregulação."""
    assert not servico_aplicavel(Servico.objects.get(slug="tosa-maquina"), Especie.CAO, Pelagem.DUPLO)


@pytest.mark.django_db
def test_cao_pelo_curto_bloqueia_tosa_maquina_e_tosa_tesoura():
    assert servicos_aplicaveis(Especie.CAO, Pelagem.CURTO).count() == 9


@pytest.mark.django_db
def test_banho_aplicavel_nas_sete_combinacoes_de_especie_e_pelagem():
    banho = Servico.objects.get(slug="banho")
    combinacoes = [
        (Especie.CAO, Pelagem.CURTO),
        (Especie.CAO, Pelagem.DUPLO),
        (Especie.CAO, Pelagem.LONGO),
        (Especie.CAO, Pelagem.ENCARACOLADO),
        (Especie.CAO, Pelagem.DURO),
        (Especie.GATO, Pelagem.CURTO),
        (Especie.GATO, Pelagem.LONGO),
    ]
    for especie, pelagem in combinacoes:
        assert servico_aplicavel(banho, especie, pelagem)
