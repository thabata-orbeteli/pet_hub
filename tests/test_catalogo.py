import datetime
from importlib import import_module

import pytest
from django.apps import apps
from django.db import IntegrityError
from django.utils import timezone

from catalogo.admin import ItemCatalogoForm
from catalogo.models import AplicabilidadeServico, ItemCatalogo, PrecoServico, Servico
from catalogo.services import AncoraInvalida, definir_ancora, gerar_matriz, servico_aplicavel, servicos_aplicaveis
from pets.models import PELAGENS_POR_ESPECIE, Especie, Pelagem, Porte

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


# ─── PrecoServico — a célula da matriz (§3.4.1) ───


@pytest.mark.django_db
def test_preco_servico_isolamento_por_empresa(duas_empresas, itens_de_catalogo):
    d = duas_empresas
    preco_a = PrecoServico.objects.create(
        item_catalogo=itens_de_catalogo["item_banho_a"],
        especie=Especie.CAO,
        porte=Porte.MEDIO,
        pelagem=Pelagem.CURTO,
        modo=PrecoServico.Modo.COBRADO,
        preco_centavos=9000,
        duracao_minutos=60,
    )
    PrecoServico.objects.create(
        item_catalogo=itens_de_catalogo["item_banho_b"],
        especie=Especie.CAO,
        porte=Porte.MEDIO,
        pelagem=Pelagem.CURTO,
        modo=PrecoServico.Modo.COBRADO,
        preco_centavos=9000,
        duracao_minutos=60,
    )

    visiveis = set(PrecoServico.objects.para(d.membro_dono_a))

    assert visiveis == {preco_a}


@pytest.mark.django_db
def test_preco_servico_isolamento_por_unidade(duas_empresas, itens_de_catalogo):
    d = duas_empresas
    preco_a = PrecoServico.objects.create(
        item_catalogo=itens_de_catalogo["item_banho_a"],
        especie=Especie.CAO,
        porte=Porte.MEDIO,
        pelagem=Pelagem.CURTO,
        modo=PrecoServico.Modo.COBRADO,
        preco_centavos=9000,
        duracao_minutos=60,
    )

    visiveis = set(PrecoServico.objects.para(d.membro_operador_a_fixo))

    assert visiveis == {preco_a}


def test_preco_servico_nao_tem_fornecedor_id_denormalizado():
    """§3.4.8 — isolamento por join, nunca coluna redundante."""
    nomes_dos_campos = {campo.name for campo in PrecoServico._meta.get_fields()}
    assert "fornecedor" not in nomes_dos_campos
    assert "fornecedor_id" not in nomes_dos_campos


def test_nenhum_campo_multiplicador_persistido():
    """§3.4.4, §5.6 — multiplicadores entram, geram, somem."""
    for modelo in (ItemCatalogo, PrecoServico):
        nomes_dos_campos = {campo.name for campo in modelo._meta.get_fields()}
        assert not any("multiplicador" in nome for nome in nomes_dos_campos)


@pytest.mark.django_db
def test_preco_servico_celula_duplicada_falha(itens_de_catalogo):
    kwargs = dict(
        item_catalogo=itens_de_catalogo["item_banho_a"],
        especie=Especie.CAO,
        porte=Porte.MEDIO,
        pelagem=Pelagem.CURTO,
        modo=PrecoServico.Modo.COBRADO,
        preco_centavos=9000,
        duracao_minutos=60,
    )
    PrecoServico.objects.create(**kwargs)

    with pytest.raises(IntegrityError):
        PrecoServico.objects.create(**kwargs)


@pytest.mark.django_db
@pytest.mark.parametrize("porte_de_cao", [Porte.MINI, Porte.GIGANTE])
def test_c1_gato_com_porte_de_cao_e_recusado_pelo_banco(itens_de_catalogo, porte_de_cao):
    with pytest.raises(IntegrityError):
        PrecoServico.objects.create(
            item_catalogo=itens_de_catalogo["item_banho_a"],
            especie=Especie.GATO,
            porte=porte_de_cao,
            pelagem=Pelagem.CURTO,
            modo=PrecoServico.Modo.COBRADO,
            preco_centavos=9000,
            duracao_minutos=60,
        )


@pytest.mark.django_db
def test_c2_gato_com_pelagem_duplo_e_recusado_pelo_banco(itens_de_catalogo):
    with pytest.raises(IntegrityError):
        PrecoServico.objects.create(
            item_catalogo=itens_de_catalogo["item_banho_a"],
            especie=Especie.GATO,
            porte=Porte.MEDIO,
            pelagem=Pelagem.DUPLO,
            modo=PrecoServico.Modo.COBRADO,
            preco_centavos=9000,
            duracao_minutos=60,
        )


@pytest.mark.django_db
def test_c3_preco_zero_e_recusado_pelo_banco(itens_de_catalogo):
    with pytest.raises(IntegrityError):
        PrecoServico.objects.create(
            item_catalogo=itens_de_catalogo["item_banho_a"],
            especie=Especie.CAO,
            porte=Porte.MEDIO,
            pelagem=Pelagem.CURTO,
            modo=PrecoServico.Modo.COBRADO,
            preco_centavos=0,
            duracao_minutos=60,
        )


@pytest.mark.django_db
def test_c3_incluso_com_preco_zero_e_recusado_pelo_banco(itens_de_catalogo):
    """§5.2 virando banco — item incluso continua precisando de preço, porque
    pode ser vendido avulso quando o âncora não está no carrinho."""
    with pytest.raises(IntegrityError):
        PrecoServico.objects.create(
            item_catalogo=itens_de_catalogo["item_banho_a"],
            especie=Especie.CAO,
            porte=Porte.MEDIO,
            pelagem=Pelagem.CURTO,
            modo=PrecoServico.Modo.INCLUSO,
            preco_centavos=0,
            duracao_minutos=60,
        )


@pytest.mark.django_db
def test_c4_duracao_zero_e_recusada_pelo_banco(itens_de_catalogo):
    with pytest.raises(IntegrityError):
        PrecoServico.objects.create(
            item_catalogo=itens_de_catalogo["item_banho_a"],
            especie=Especie.CAO,
            porte=Porte.MEDIO,
            pelagem=Pelagem.CURTO,
            modo=PrecoServico.Modo.COBRADO,
            preco_centavos=9000,
            duracao_minutos=0,
        )


# ─── gerar_matriz — função pura (§5.6) ───

TODOS_OS_PORTES_DE_CAO = {Porte.MINI, Porte.PEQUENO, Porte.MEDIO, Porte.GRANDE, Porte.GIGANTE}
TODOS_OS_PORTES_DE_GATO = {Porte.PEQUENO, Porte.MEDIO, Porte.GRANDE}


@pytest.mark.django_db
def test_gerar_matriz_banho_cao_cinco_portes_gera_25_celulas(itens_de_catalogo):
    celulas = gerar_matriz(
        itens_de_catalogo["item_banho_a"],
        Especie.CAO,
        preco_base_centavos=9000,
        duracao_base_minutos=60,
        modo_base=PrecoServico.Modo.COBRADO,
        multiplicadores_porte={},
        multiplicadores_pelagem={},
        portes_atendidos=TODOS_OS_PORTES_DE_CAO,
    )
    assert len(celulas) == 25


@pytest.mark.django_db
def test_gerar_matriz_banho_gato_tres_portes_gera_6_celulas(itens_de_catalogo):
    celulas = gerar_matriz(
        itens_de_catalogo["item_banho_a"],
        Especie.GATO,
        preco_base_centavos=9000,
        duracao_base_minutos=60,
        modo_base=PrecoServico.Modo.COBRADO,
        multiplicadores_porte={},
        multiplicadores_pelagem={},
        portes_atendidos=TODOS_OS_PORTES_DE_GATO,
    )
    assert len(celulas) == 6


@pytest.mark.django_db
def test_gerar_matriz_tosa_maquina_cao_nao_cria_curto_duplo_duro(itens_de_catalogo, duas_empresas):
    tosa_maquina = Servico.objects.get(slug="tosa-maquina")
    item_tosa = ItemCatalogo.objects.create(fornecedor=duas_empresas.fornecedor_a_fixo, servico=tosa_maquina)

    celulas = gerar_matriz(
        item_tosa,
        Especie.CAO,
        preco_base_centavos=9000,
        duracao_base_minutos=60,
        modo_base=PrecoServico.Modo.COBRADO,
        multiplicadores_porte={},
        multiplicadores_pelagem={},
        portes_atendidos=TODOS_OS_PORTES_DE_CAO,
    )

    pelagens_geradas = {c.pelagem for c in celulas}
    assert pelagens_geradas == {Pelagem.LONGO, Pelagem.ENCARACOLADO}
    assert len(celulas) == 10


@pytest.mark.django_db
def test_gerar_matriz_portes_atendidos_parcial_nao_cria_gigante(itens_de_catalogo):
    celulas = gerar_matriz(
        itens_de_catalogo["item_banho_a"],
        Especie.CAO,
        preco_base_centavos=9000,
        duracao_base_minutos=60,
        modo_base=PrecoServico.Modo.COBRADO,
        multiplicadores_porte={},
        multiplicadores_pelagem={},
        portes_atendidos={Porte.MINI, Porte.PEQUENO},
    )

    assert Porte.GIGANTE not in {c.porte for c in celulas}
    assert len(celulas) == 10  # 2 portes × 5 pelagens


@pytest.mark.django_db
@pytest.mark.parametrize("porte_invalido", [Porte.MINI, Porte.GIGANTE])
def test_gerar_matriz_gato_com_porte_de_cao_falha_cedo_com_valueerror(itens_de_catalogo, porte_invalido):
    """C1 na porta da função (§2.2) — gato só aceita PEQUENO, MEDIO, GRANDE."""
    with pytest.raises(ValueError):
        gerar_matriz(
            itens_de_catalogo["item_banho_a"],
            Especie.GATO,
            preco_base_centavos=9000,
            duracao_base_minutos=60,
            modo_base=PrecoServico.Modo.COBRADO,
            multiplicadores_porte={},
            multiplicadores_pelagem={},
            portes_atendidos={porte_invalido},
        )


@pytest.mark.django_db
def test_gerar_matriz_gato_com_porte_invalido_nao_gera_celula_alguma(itens_de_catalogo):
    """A validação falha ANTES de gerar qualquer célula — nunca parcial."""
    with pytest.raises(ValueError):
        gerar_matriz(
            itens_de_catalogo["item_banho_a"],
            Especie.GATO,
            preco_base_centavos=9000,
            duracao_base_minutos=60,
            modo_base=PrecoServico.Modo.COBRADO,
            multiplicadores_porte={},
            multiplicadores_pelagem={},
            portes_atendidos={Porte.MEDIO, Porte.GIGANTE},
        )
    assert PrecoServico.objects.count() == 0


@pytest.mark.django_db
def test_gerar_matriz_nao_persiste(itens_de_catalogo):
    celulas = gerar_matriz(
        itens_de_catalogo["item_banho_a"],
        Especie.CAO,
        preco_base_centavos=9000,
        duracao_base_minutos=60,
        modo_base=PrecoServico.Modo.COBRADO,
        multiplicadores_porte={},
        multiplicadores_pelagem={},
        portes_atendidos=TODOS_OS_PORTES_DE_CAO,
    )

    assert PrecoServico.objects.count() == 0
    assert all(c.pk is None for c in celulas)


@pytest.mark.django_db
def test_gerar_matriz_modo_base_aplicado_em_toda_celula(itens_de_catalogo):
    celulas = gerar_matriz(
        itens_de_catalogo["item_banho_a"],
        Especie.CAO,
        preco_base_centavos=9000,
        duracao_base_minutos=60,
        modo_base=PrecoServico.Modo.INCLUSO,
        multiplicadores_porte={},
        multiplicadores_pelagem={},
        portes_atendidos=TODOS_OS_PORTES_DE_CAO,
    )

    assert all(c.modo == PrecoServico.Modo.INCLUSO for c in celulas)


@pytest.mark.django_db
def test_gerar_matriz_arredonda_preco_para_cima_na_dezena_de_centavos(itens_de_catalogo):
    celulas = gerar_matriz(
        itens_de_catalogo["item_banho_a"],
        Especie.CAO,
        preco_base_centavos=9000,
        duracao_base_minutos=60,
        modo_base=PrecoServico.Modo.COBRADO,
        multiplicadores_porte={Porte.GIGANTE: 1.111},  # 9000 × 1,111 = 9999
        multiplicadores_pelagem={},
        portes_atendidos={Porte.GIGANTE},
    )

    assert all(c.preco_centavos == 10000 for c in celulas)


@pytest.mark.django_db
def test_gerar_matriz_preco_exato_na_dezena_nao_sobe(itens_de_catalogo):
    celulas = gerar_matriz(
        itens_de_catalogo["item_banho_a"],
        Especie.CAO,
        preco_base_centavos=9000,
        duracao_base_minutos=60,
        modo_base=PrecoServico.Modo.COBRADO,
        multiplicadores_porte={},
        multiplicadores_pelagem={},
        portes_atendidos={Porte.MEDIO},
    )

    assert all(c.preco_centavos == 9000 for c in celulas)


@pytest.mark.django_db
def test_gerar_matriz_arredonda_duracao_para_multiplo_de_5_mais_proximo(itens_de_catalogo):
    celulas = gerar_matriz(
        itens_de_catalogo["item_banho_a"],
        Especie.CAO,
        preco_base_centavos=9000,
        duracao_base_minutos=45,
        modo_base=PrecoServico.Modo.COBRADO,
        multiplicadores_porte={Porte.GIGANTE: 1.5},  # 45 × 1,5 = 67,5 → 70 (empate sobe)
        multiplicadores_pelagem={},
        portes_atendidos={Porte.GIGANTE},
    )

    assert all(c.duracao_minutos == 70 for c in celulas)


@pytest.mark.django_db
def test_gerar_matriz_arredonda_duracao_para_baixo_quando_mais_proximo(itens_de_catalogo):
    celulas = gerar_matriz(
        itens_de_catalogo["item_banho_a"],
        Especie.CAO,
        preco_base_centavos=9000,
        duracao_base_minutos=60,
        modo_base=PrecoServico.Modo.COBRADO,
        multiplicadores_porte={Porte.MEDIO: 1.11},  # 60 × 1,11 = 66,6 → 65
        multiplicadores_pelagem={},
        portes_atendidos={Porte.MEDIO},
    )

    assert all(c.duracao_minutos == 65 for c in celulas)


@pytest.mark.django_db
def test_gerar_matriz_duracao_nunca_cai_a_zero(itens_de_catalogo):
    """Protege a C4 — base pequena com fator fracionário não pode zerar."""
    celulas = gerar_matriz(
        itens_de_catalogo["item_banho_a"],
        Especie.CAO,
        preco_base_centavos=9000,
        duracao_base_minutos=10,
        modo_base=PrecoServico.Modo.COBRADO,
        multiplicadores_porte={Porte.MINI: 0.1},  # 10 × 0,1 = 1 → pisa em 5
        multiplicadores_pelagem={},
        portes_atendidos={Porte.MINI},
    )

    assert all(c.duracao_minutos == 5 for c in celulas)


# ─── Achados do ultrareview — regressão ───


@pytest.mark.django_db
@pytest.mark.parametrize(
    "preco_base_centavos,fator,esperado",
    [
        (3000, 1.1, 3300),  # 3000 × 1.1 = 3300.0000000000005 em float
        (6000, 1.1, 6600),  # 6000 × 1.1 = 6600.000000000001 em float
        (9000, 1.111, 10000),  # não-exato de verdade continua subindo
    ],
)
def test_gerar_matriz_preco_nao_sobe_por_ruido_de_ponto_flutuante(
    itens_de_catalogo, preco_base_centavos, fator, esperado
):
    """9000 × 1.1 vira 9900.000000000002 em Python — sem normalizar para
    inteiro antes do módulo por 10, isso empurrava o preço uma dezena
    inteira além do que a base × fator realmente valem."""
    celulas = gerar_matriz(
        itens_de_catalogo["item_banho_a"],
        Especie.CAO,
        preco_base_centavos=preco_base_centavos,
        duracao_base_minutos=60,
        modo_base=PrecoServico.Modo.COBRADO,
        multiplicadores_porte={Porte.GRANDE: fator},
        multiplicadores_pelagem={},
        portes_atendidos={Porte.GRANDE},
    )

    assert all(c.preco_centavos == esperado for c in celulas)


@pytest.mark.django_db
def test_definir_ancora_atualiza_atualizado_em(itens_de_catalogo):
    """`save(update_fields=[...])` só atualiza campos `auto_now` listados —
    sem incluir `atualizado_em`, o timestamp de auditoria ficava parado."""
    item = itens_de_catalogo["item_corte_unhas_a"]
    passado = timezone.now() - datetime.timedelta(days=1)
    ItemCatalogo.objects.filter(pk=item.pk).update(atualizado_em=passado)
    item.refresh_from_db()
    assert item.atualizado_em == passado

    definir_ancora(item, itens_de_catalogo["banho"])

    item.refresh_from_db()
    assert item.atualizado_em > passado


@pytest.mark.django_db
def test_item_catalogo_form_recusa_ancora_que_fornecedor_nao_oferece(itens_de_catalogo):
    """O Admin edita `incluido_em` fora de `definir_ancora` — sem validação
    própria no form, ele contornava a regra que o §5.4 diz morar só ali."""
    item = itens_de_catalogo["item_corte_unhas_a"]
    hidratacao = Servico.objects.get(slug="hidratacao")

    form = ItemCatalogoForm(
        data={
            "fornecedor": item.fornecedor_id,
            "servico": item.servico_id,
            "incluido_em": hidratacao.id,
            "ativo": True,
        },
        instance=item,
    )

    assert not form.is_valid()
    assert "incluido_em" in form.errors


@pytest.mark.django_db
def test_item_catalogo_form_aceita_ancora_valida(itens_de_catalogo):
    item = itens_de_catalogo["item_corte_unhas_a"]

    form = ItemCatalogoForm(
        data={
            "fornecedor": item.fornecedor_id,
            "servico": item.servico_id,
            "incluido_em": itens_de_catalogo["banho"].id,
            "ativo": True,
        },
        instance=item,
    )

    assert form.is_valid(), form.errors


@pytest.mark.django_db
def test_gerar_matriz_consulta_aplicabilidade_uma_vez_por_pelagem(itens_de_catalogo, django_assert_max_num_queries):
    """§5.7 só varia por pelagem, nunca por porte — reconsultar a cada célula
    gerava até 25 queries (5 portes × 5 pelagens) para uma resposta que só
    tem 5 valores possíveis."""
    with django_assert_max_num_queries(len(PELAGENS_POR_ESPECIE[Especie.CAO])):
        gerar_matriz(
            itens_de_catalogo["item_banho_a"],
            Especie.CAO,
            preco_base_centavos=9000,
            duracao_base_minutos=60,
            modo_base=PrecoServico.Modo.COBRADO,
            multiplicadores_porte={},
            multiplicadores_pelagem={},
            portes_atendidos=TODOS_OS_PORTES_DE_CAO,
        )
