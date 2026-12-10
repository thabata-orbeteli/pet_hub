import datetime
from importlib import import_module

import pytest
from django.apps import apps
from django.db import IntegrityError
from django.utils import timezone

from catalogo.admin import ItemCatalogoForm
from catalogo.models import AplicabilidadeServico, ItemCatalogo, PrecoServico, Servico
from catalogo.services import (
    AcrescimoPelagem,
    AncoraInvalida,
    PrecoETempo,
    chave_da_celula,
    definir_ancora,
    gerar_matriz,
    regerar_matriz,
    servico_aplicavel,
    servicos_aplicaveis,
)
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


# ─── gerar_matriz — cadastro em lote sem multiplicadores (§5.6, K6 revisto, L25) ───

TODOS_OS_PORTES_DE_CAO = {Porte.MINI, Porte.PEQUENO, Porte.MEDIO, Porte.GRANDE, Porte.GIGANTE}
TODOS_OS_PORTES_DE_GATO = {Porte.PEQUENO, Porte.MEDIO, Porte.GRANDE}

# A tabela de balcão do mock (`catalogo.html` G1): banho por porte e a pelagem
# como acréscimo.
BANHO_POR_PORTE = {
    Porte.MINI: PrecoETempo(5000, 40),
    Porte.PEQUENO: PrecoETempo(6000, 50),
    Porte.MEDIO: PrecoETempo(8000, 60),
    Porte.GRANDE: PrecoETempo(10000, 80),
    Porte.GIGANTE: PrecoETempo(14000, 100),
}
ACRESCIMO_DO_MOCK = {
    Pelagem.CURTO: AcrescimoPelagem(minutos=0, centavos=0),
    Pelagem.DUPLO: AcrescimoPelagem(minutos=20, centavos=2000),
    Pelagem.LONGO: AcrescimoPelagem(minutos=15, centavos=1500),
    Pelagem.ENCARACOLADO: AcrescimoPelagem(minutos=20, centavos=2000),
    Pelagem.DURO: AcrescimoPelagem(minutos=15, centavos=1500),
}


def _gerar(item, especie=Especie.CAO, *, por_porte=None, acrescimo=None, cobra=True, modo=PrecoServico.Modo.COBRADO):
    if por_porte is None:
        por_porte = BANHO_POR_PORTE if especie == Especie.CAO else {p: PrecoETempo(7000, 50) for p in TODOS_OS_PORTES_DE_GATO}
    return gerar_matriz(
        item,
        especie,
        modo,
        por_porte,
        ACRESCIMO_DO_MOCK if acrescimo is None else acrescimo,
        cobra_por_pelagem=cobra,
    )


def _por_chave(celulas):
    return {(str(c.porte), str(c.pelagem)): c for c in celulas}


@pytest.mark.django_db
def test_gerar_matriz_banho_cao_cinco_portes_gera_25_celulas(itens_de_catalogo):
    assert len(_gerar(itens_de_catalogo["item_banho_a"])) == 25


@pytest.mark.django_db
def test_gerar_matriz_banho_gato_tres_portes_gera_6_celulas(itens_de_catalogo):
    """Gato tem tabela própria: os 3 portes e as 2 pelagens dele (C1, C2)."""
    assert len(_gerar(itens_de_catalogo["item_banho_a"], Especie.GATO, acrescimo={})) == 6


@pytest.mark.django_db
def test_gerar_matriz_celula_e_o_porte_mais_o_acrescimo_da_pelagem(itens_de_catalogo):
    """O mock G1 → G2: banho mini R$ 50 / 40 min; duplo soma 20 min e R$ 20."""
    celulas = _por_chave(_gerar(itens_de_catalogo["item_banho_a"]))

    assert (celulas[("MINI", "CURTO")].preco_centavos, celulas[("MINI", "CURTO")].duracao_minutos) == (5000, 40)
    assert (celulas[("MINI", "DUPLO")].preco_centavos, celulas[("MINI", "DUPLO")].duracao_minutos) == (7000, 60)
    assert (celulas[("GIGANTE", "LONGO")].preco_centavos, celulas[("GIGANTE", "LONGO")].duracao_minutos) == (
        15500,
        115,
    )


@pytest.mark.django_db
def test_gerar_matriz_sem_cobro_a_mais_a_pelagem_soma_so_tempo(itens_de_catalogo):
    """§5.6 — "Cobro a mais por pelagem" desligado: o tempo a mais continua
    (é agenda), o valor a mais não entra."""
    celulas = _por_chave(_gerar(itens_de_catalogo["item_banho_a"], cobra=False))

    assert celulas[("MINI", "DUPLO")].preco_centavos == 5000
    assert celulas[("MINI", "DUPLO")].duracao_minutos == 60
    assert all(c.preco_centavos == BANHO_POR_PORTE[c.porte].preco_centavos for c in celulas.values())


@pytest.mark.django_db
def test_gerar_matriz_pelagem_sem_acrescimo_declarado_soma_zero(itens_de_catalogo):
    celulas = _por_chave(_gerar(itens_de_catalogo["item_banho_a"], acrescimo={}))

    assert all(
        (c.preco_centavos, c.duracao_minutos)
        == (BANHO_POR_PORTE[c.porte].preco_centavos, BANHO_POR_PORTE[c.porte].duracao_minutos)
        for c in celulas.values()
    )


@pytest.mark.django_db
def test_gerar_matriz_tosa_maquina_cao_nao_cria_curto_duplo_duro(itens_de_catalogo, duas_empresas):
    """O bloqueio da plataforma (§5.7) nunca vira célula: na tela é "—"."""
    tosa_maquina = Servico.objects.get(slug="tosa-maquina")
    item_tosa = ItemCatalogo.objects.create(fornecedor=duas_empresas.fornecedor_a_fixo, servico=tosa_maquina)

    celulas = _gerar(item_tosa)

    assert {c.pelagem for c in celulas} == {Pelagem.LONGO, Pelagem.ENCARACOLADO}
    assert len(celulas) == 10
    # O mock G2: tosa na máquina mini R$ 70 / 50 min + longo (15 min, R$ 15).
    mini_longo = _por_chave(_gerar(item_tosa, por_porte={Porte.MINI: PrecoETempo(7000, 50)}))[("MINI", "LONGO")]
    assert (mini_longo.preco_centavos, mini_longo.duracao_minutos) == (8500, 65)


@pytest.mark.django_db
def test_gerar_matriz_porte_fora_do_lote_nao_gera_celula(itens_de_catalogo):
    por_porte = {Porte.MINI: PrecoETempo(5000, 40), Porte.PEQUENO: PrecoETempo(6000, 50)}

    celulas = _gerar(itens_de_catalogo["item_banho_a"], por_porte=por_porte)

    assert Porte.GIGANTE not in {c.porte for c in celulas}
    assert len(celulas) == 10  # 2 portes × 5 pelagens


@pytest.mark.django_db
@pytest.mark.parametrize("porte_invalido", [Porte.MINI, Porte.GIGANTE])
def test_gerar_matriz_gato_com_porte_de_cao_falha_cedo_com_valueerror(itens_de_catalogo, porte_invalido):
    """C1 na porta da função (§2.2) — gato só aceita PEQUENO, MEDIO, GRANDE."""
    with pytest.raises(ValueError):
        _gerar(itens_de_catalogo["item_banho_a"], Especie.GATO, por_porte={porte_invalido: PrecoETempo(7000, 50)})


@pytest.mark.django_db
def test_gerar_matriz_gato_com_acrescimo_de_pelagem_de_cao_falha(itens_de_catalogo):
    """C2 (§3.6) — gato só tem CURTO e LONGO; acréscimo de DUPLO para gato é erro
    de quem chama, não um valor ignorado em silêncio."""
    with pytest.raises(ValueError):
        _gerar(
            itens_de_catalogo["item_banho_a"],
            Especie.GATO,
            acrescimo={Pelagem.DUPLO: AcrescimoPelagem(minutos=10)},
        )


@pytest.mark.django_db
@pytest.mark.parametrize("valor", [PrecoETempo(0, 40), PrecoETempo(5000, 0)])
def test_gerar_matriz_recusa_preco_ou_tempo_zero_no_porte(itens_de_catalogo, valor):
    """C3 e C4 na porta — o banco recusaria depois, no meio da gravação."""
    with pytest.raises(ValueError):
        _gerar(itens_de_catalogo["item_banho_a"], por_porte={Porte.MINI: valor})


@pytest.mark.django_db
@pytest.mark.parametrize("acrescimo", [AcrescimoPelagem(minutos=-5), AcrescimoPelagem(centavos=-100)])
def test_gerar_matriz_recusa_acrescimo_negativo(itens_de_catalogo, acrescimo):
    with pytest.raises(ValueError):
        _gerar(itens_de_catalogo["item_banho_a"], acrescimo={Pelagem.LONGO: acrescimo})


@pytest.mark.django_db
def test_gerar_matriz_gato_com_porte_invalido_nao_gera_celula_alguma(itens_de_catalogo):
    """A validação falha ANTES de gerar qualquer célula — nunca parcial."""
    with pytest.raises(ValueError):
        _gerar(
            itens_de_catalogo["item_banho_a"],
            Especie.GATO,
            por_porte={Porte.MEDIO: PrecoETempo(7000, 50), Porte.GIGANTE: PrecoETempo(9000, 70)},
        )
    assert PrecoServico.objects.count() == 0


@pytest.mark.django_db
def test_gerar_matriz_nao_persiste(itens_de_catalogo):
    celulas = _gerar(itens_de_catalogo["item_banho_a"])

    assert PrecoServico.objects.count() == 0
    assert all(c.pk is None for c in celulas)


@pytest.mark.django_db
def test_gerar_matriz_modo_aplicado_em_toda_celula(itens_de_catalogo):
    """"Incluso no banho" também tem preço e tempo por porte — o preço avulso (§5.2)."""
    celulas = _gerar(itens_de_catalogo["item_banho_a"], modo=PrecoServico.Modo.INCLUSO)

    assert all(c.modo == PrecoServico.Modo.INCLUSO for c in celulas)
    assert all(c.preco_centavos > 0 for c in celulas)


# ─── regerar_matriz — gerar de novo mantém os ajustes à mão (§5.6, G11) ───


def _gravar(celulas):
    PrecoServico.objects.bulk_create(celulas)


def _do_banco(item):
    return list(PrecoServico.objects.filter(item_catalogo=item))


@pytest.mark.django_db
def test_regerar_mantem_a_celula_ajustada_e_avisa_quantas(itens_de_catalogo):
    """gerar → ajustar uma célula → gerar de novo (o dono mudou o preço do
    gigante): a ajustada fica como estava, as outras seguem o lote novo, e o
    aviso conta 1."""
    item = itens_de_catalogo["item_banho_a"]
    _gravar(_gerar(item))
    PrecoServico.objects.filter(item_catalogo=item, porte="GIGANTE", pelagem="DUPLO").update(
        preco_centavos=16000, duracao_minutos=120
    )
    ajustadas = {("CAO", "GIGANTE", "DUPLO")}
    novo_lote = {**BANHO_POR_PORTE, Porte.GIGANTE: PrecoETempo(15000, 110)}

    resultado = regerar_matriz(_do_banco(item), _gerar(item, por_porte=novo_lote), ajustadas)
    PrecoServico.objects.bulk_update(resultado.celulas, ["modo", "preco_centavos", "duracao_minutos"])

    assert resultado.mantidas == 1
    celulas = _por_chave(_do_banco(item))
    assert (celulas[("GIGANTE", "DUPLO")].preco_centavos, celulas[("GIGANTE", "DUPLO")].duracao_minutos) == (16000, 120)
    assert (celulas[("GIGANTE", "LONGO")].preco_centavos, celulas[("GIGANTE", "LONGO")].duracao_minutos) == (16500, 125)
    assert len(celulas) == 25


@pytest.mark.django_db
def test_regerar_com_recalcular_esses_tambem_sobrescreve_a_ajustada(itens_de_catalogo):
    item = itens_de_catalogo["item_banho_a"]
    _gravar(_gerar(item))
    PrecoServico.objects.filter(item_catalogo=item, porte="GIGANTE", pelagem="DUPLO").update(preco_centavos=99000)

    resultado = regerar_matriz(
        _do_banco(item), _gerar(item), {("CAO", "GIGANTE", "DUPLO")}, recalcular_ajustadas=True
    )
    PrecoServico.objects.bulk_update(resultado.celulas, ["modo", "preco_centavos", "duracao_minutos"])

    assert resultado.mantidas == 0
    gigante_duplo = _por_chave(_do_banco(item))[("GIGANTE", "DUPLO")]
    assert (gigante_duplo.modo, gigante_duplo.preco_centavos, gigante_duplo.duracao_minutos) == (
        PrecoServico.Modo.COBRADO,
        14000 + 2000,
        100 + 20,
    )


@pytest.mark.django_db
def test_regerar_cria_a_celula_do_porte_novo_e_nao_toca_a_que_ficou_de_fora(itens_de_catalogo):
    """Porte novo no lote = células novas (sem `pk`). A célula que a geração não
    alcança não é apagada nem mudada por regerar — tirar porte é outra decisão."""
    item = itens_de_catalogo["item_banho_a"]
    _gravar(_gerar(item, por_porte={Porte.MINI: PrecoETempo(5000, 40), Porte.PEQUENO: PrecoETempo(6000, 50)}))

    resultado = regerar_matriz(
        _do_banco(item), _gerar(item, por_porte={Porte.MINI: PrecoETempo(5500, 40), Porte.MEDIO: PrecoETempo(8000, 60)}), set()
    )

    novas = [c for c in resultado.celulas if c.pk is None]
    assert {c.porte for c in novas} == {Porte.MEDIO}
    assert len(novas) == 5
    assert not any(c.porte == "PEQUENO" for c in resultado.celulas)
    mini = {str(c.pelagem): (c.preco_centavos, c.duracao_minutos) for c in resultado.celulas if c.porte == "MINI"}
    assert mini == {
        str(pelagem): (5500 + acrescimo.centavos, 40 + acrescimo.minutos) for pelagem, acrescimo in ACRESCIMO_DO_MOCK.items()
    }
    PrecoServico.objects.bulk_update([c for c in resultado.celulas if c.pk], ["modo", "preco_centavos", "duracao_minutos"])
    assert {(c.preco_centavos, c.duracao_minutos) for c in _do_banco(item) if c.porte == "PEQUENO" and c.pelagem == "CURTO"} == {
        (6000, 50)
    }


@pytest.mark.django_db
def test_regerar_nunca_cria_celula_bloqueada_pela_plataforma(itens_de_catalogo, duas_empresas):
    """O bloqueio (§5.7) não é editável: nem uma chave "ajustada" que aponte
    para a pelagem bloqueada faz a célula nascer."""
    tosa_maquina = Servico.objects.get(slug="tosa-maquina")
    item = ItemCatalogo.objects.create(fornecedor=duas_empresas.fornecedor_a_fixo, servico=tosa_maquina)

    # Uma célula bloqueada herdada (dado antigo, anterior ao bloqueio) e marcada
    # como ajustada: regerar não a devolve para gravar, nem recalculada.
    herdada = PrecoServico(
        item_catalogo=item,
        especie=Especie.CAO,
        porte=Porte.MINI,
        pelagem=Pelagem.CURTO,
        modo=PrecoServico.Modo.COBRADO,
        preco_centavos=7000,
        duracao_minutos=50,
    )

    resultado = regerar_matriz([herdada], _gerar(item), {("CAO", "MINI", "CURTO")}, recalcular_ajustadas=True)

    assert {c.pelagem for c in resultado.celulas} == {Pelagem.LONGO, Pelagem.ENCARACOLADO}
    assert herdada not in resultado.celulas


@pytest.mark.django_db
def test_regerar_duas_vezes_da_o_mesmo_resultado_sem_celula_nova(itens_de_catalogo):
    item = itens_de_catalogo["item_banho_a"]
    _gravar(_gerar(item))
    ajustadas = {("CAO", "MINI", "CURTO")}
    PrecoServico.objects.filter(item_catalogo=item, porte="MINI", pelagem="CURTO").update(preco_centavos=5200)

    for _ in range(2):
        resultado = regerar_matriz(_do_banco(item), _gerar(item), ajustadas)
        assert all(c.pk is not None for c in resultado.celulas)
        PrecoServico.objects.bulk_update(resultado.celulas, ["modo", "preco_centavos", "duracao_minutos"])
        assert resultado.mantidas == 1

    assert PrecoServico.objects.filter(item_catalogo=item).count() == 25
    assert _por_chave(_do_banco(item))[("MINI", "CURTO")].preco_centavos == 5200


@pytest.mark.django_db
def test_regerar_nao_toca_o_banco(itens_de_catalogo, django_assert_num_queries):
    item = itens_de_catalogo["item_banho_a"]
    _gravar(_gerar(item))
    existentes = _do_banco(item)
    geradas = _gerar(item, por_porte={**BANHO_POR_PORTE, Porte.MINI: PrecoETempo(5500, 45)})

    with django_assert_num_queries(0):
        regerar_matriz(existentes, geradas, set())


def test_chave_da_celula_casa_enum_e_str():
    """O que sai do banco é `str`; o que sai de `gerar_matriz` é o membro do enum."""
    do_banco = PrecoServico(especie="CAO", porte="MINI", pelagem="CURTO")
    gerada = PrecoServico(especie=Especie.CAO, porte=Porte.MINI, pelagem=Pelagem.CURTO)

    assert chave_da_celula(do_banco) == chave_da_celula(gerada) == ("CAO", "MINI", "CURTO")


# ─── A receita do seed — fator só na demonstração (§3.4.4) ───


@pytest.mark.parametrize(
    "preco_centavos,esperado",
    [
        (3000 * 1.1, 3300),  # 3300.0000000000005 em float
        (6000 * 1.1, 6600),  # 6600.000000000001 em float
        (9000 * 1.111, 10000),  # não-exato de verdade continua subindo
        (9000, 9000),
    ],
)
def test_receita_do_seed_preco_nao_sobe_por_ruido_de_ponto_flutuante(preco_centavos, esperado):
    seed_demo = import_module("nucleo.management.commands.seed_demo")
    assert seed_demo._preco_da_receita(preco_centavos) == esperado


@pytest.mark.parametrize("duracao,esperado", [(67.5, 70), (66.6, 65), (1, 5)])
def test_receita_do_seed_duracao_no_multiplo_de_5_com_piso(duracao, esperado):
    seed_demo = import_module("nucleo.management.commands.seed_demo")
    assert seed_demo._duracao_da_receita(duracao) == esperado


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
        _gerar(itens_de_catalogo["item_banho_a"])
