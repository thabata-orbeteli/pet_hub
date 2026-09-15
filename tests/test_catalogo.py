from importlib import import_module

import pytest
from django.apps import apps
from django.db import IntegrityError

from catalogo.models import AplicabilidadeServico, ItemCatalogo, Servico
from catalogo.services import AncoraInvalida, definir_ancora, servico_aplicavel, servicos_aplicaveis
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


# ─── ItemCatalogo — declaração de oferta do fornecedor (§3.4.1) ───


@pytest.fixture
def itens_de_catalogo(duas_empresas):
    """Um ItemCatalogo de banho por fornecedor — base para os testes de
    isolamento e de definir_ancora."""
    banho = Servico.objects.get(slug="banho")
    corte_unhas = Servico.objects.get(slug="corte-unhas")

    item_banho_a = ItemCatalogo.objects.create(fornecedor=duas_empresas.fornecedor_a_fixo, servico=banho)
    item_corte_unhas_a = ItemCatalogo.objects.create(
        fornecedor=duas_empresas.fornecedor_a_fixo, servico=corte_unhas
    )
    item_banho_b = ItemCatalogo.objects.create(fornecedor=duas_empresas.fornecedor_b_fixo, servico=banho)

    return {
        "banho": banho,
        "corte_unhas": corte_unhas,
        "item_banho_a": item_banho_a,
        "item_corte_unhas_a": item_corte_unhas_a,
        "item_banho_b": item_banho_b,
    }


@pytest.mark.django_db
def test_item_catalogo_isolamento_por_empresa(duas_empresas, itens_de_catalogo):
    d = duas_empresas
    visiveis = set(ItemCatalogo.objects.para(d.membro_dono_a))

    assert visiveis == {itens_de_catalogo["item_banho_a"], itens_de_catalogo["item_corte_unhas_a"]}


@pytest.mark.django_db
def test_item_catalogo_isolamento_por_unidade(duas_empresas, itens_de_catalogo):
    d = duas_empresas
    # membro preso à unidade FIXA da empresa A — os itens do fixture são dela.
    visiveis = set(ItemCatalogo.objects.para(d.membro_operador_a_fixo))

    assert visiveis == {itens_de_catalogo["item_banho_a"], itens_de_catalogo["item_corte_unhas_a"]}


@pytest.mark.django_db
def test_item_catalogo_unique_barra_mesmo_servico_duas_vezes_no_fornecedor(duas_empresas, itens_de_catalogo):
    with pytest.raises(IntegrityError):
        ItemCatalogo.objects.create(fornecedor=duas_empresas.fornecedor_a_fixo, servico=itens_de_catalogo["banho"])


@pytest.mark.django_db
def test_item_catalogo_mesmo_servico_em_dois_fornecedores_e_permitido(itens_de_catalogo):
    # item_banho_a e item_banho_b já existem no fixture, em fornecedores diferentes.
    assert itens_de_catalogo["item_banho_a"].servico == itens_de_catalogo["item_banho_b"].servico
    assert itens_de_catalogo["item_banho_a"].fornecedor_id != itens_de_catalogo["item_banho_b"].fornecedor_id


@pytest.mark.django_db
def test_definir_ancora_recusa_ancora_que_fornecedor_nao_oferece(duas_empresas, itens_de_catalogo):
    hidratacao = Servico.objects.get(slug="hidratacao")
    with pytest.raises(AncoraInvalida):
        definir_ancora(itens_de_catalogo["item_corte_unhas_a"], hidratacao)


@pytest.mark.django_db
def test_definir_ancora_recusa_proprio_servico_como_ancora(itens_de_catalogo):
    with pytest.raises(AncoraInvalida):
        definir_ancora(itens_de_catalogo["item_banho_a"], itens_de_catalogo["banho"])


@pytest.mark.django_db
def test_definir_ancora_grava_incluido_em_no_caminho_feliz(itens_de_catalogo):
    item = definir_ancora(itens_de_catalogo["item_corte_unhas_a"], itens_de_catalogo["banho"])

    item.refresh_from_db()
    assert item.incluido_em == itens_de_catalogo["banho"]


@pytest.mark.django_db
def test_incluido_em_igual_ao_servico_e_recusado_pelo_banco(duas_empresas, itens_de_catalogo):
    with pytest.raises(IntegrityError):
        ItemCatalogo.objects.create(
            fornecedor=duas_empresas.fornecedor_a_movel,
            servico=itens_de_catalogo["banho"],
            incluido_em=itens_de_catalogo["banho"],
        )


@pytest.mark.django_db
def test_vigencia_nasce_nula(itens_de_catalogo):
    item = itens_de_catalogo["item_banho_a"]
    assert item.vigencia_inicio is None
    assert item.vigencia_fim is None
