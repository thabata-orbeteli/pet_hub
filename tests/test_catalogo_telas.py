"""T-019 — as telas do catálogo do dono (`catalogo.html` G1–G3, G9, G11–G14).

A regra mora nos serviços (`test_catalogo_lote.py`); aqui fica o que só a tela
prova: quem entra, o que o formulário grava, o aviso dos ajustes mantidos, o "—"
que não é link, as faltas do "Onde atende" e o isolamento entre empresas na URL.
"""

import pytest
from django.urls import reverse

from catalogo.models import PrecoServico
from fornecedores.models import AtendimentoRegiao, Fornecedor, PoliticaCondicao
from fornecedores.services import criar_politicas_condicao_padrao
from regioes.models import Regiao

URL_SERVICOS = reverse("catalogo_servicos")
URL_TABELA = reverse("catalogo_tabela")
URL_ATENDO = reverse("catalogo_o_que_atendo")
URL_ONDE = reverse("catalogo_onde_atende")

PORTES_DE_CAO = ["MINI", "PEQUENO", "MEDIO", "GRANDE", "GIGANTE"]


def _lote_do_banho(unidade, **extra):
    dados = {"unidade": unidade, "especie": "CAO", "modo_banho": "COBRADO", "cobra_por_pelagem": "sim"}
    for i, porte in enumerate(PORTES_DE_CAO):
        dados[f"preco_banho_{porte}"] = str(50 + 10 * i)
        dados[f"tempo_banho_{porte}"] = str(40 + 10 * i)
    dados["pelagem_DUPLO_min"] = "20"
    dados["pelagem_DUPLO_valor"] = "20"
    dados.update(extra)
    return dados


@pytest.fixture
def dono(client, duas_empresas):
    client.force_login(duas_empresas.membro_dono_a.user)
    return client


@pytest.mark.django_db
@pytest.mark.parametrize("url", [URL_SERVICOS, URL_TABELA, URL_ATENDO])
def test_operador_nao_entra_no_catalogo(client, duas_empresas, url):
    """§16.2 — o `OPERADOR` vê agenda, fila e taxi dog; catálogo é do dono."""
    client.force_login(duas_empresas.membro_operador_a_fixo.user)

    assert client.get(url).status_code == 403


@pytest.mark.django_db
def test_sem_login_vai_para_o_entrar(client):
    resposta = client.get(URL_SERVICOS)

    assert resposta.status_code == 302
    assert reverse("entrar") in resposta["Location"]


@pytest.mark.django_db
@pytest.mark.parametrize("url", [URL_SERVICOS, URL_TABELA, URL_ATENDO])
def test_dono_abre_as_tres_abas(dono, url):
    resposta = dono.get(url)

    assert resposta.status_code == 200
    assert "Serviços e preços" in resposta.text


@pytest.mark.django_db
def test_gerar_tabela_grava_e_leva_a_tabela_completa(dono, duas_empresas):
    loja = duas_empresas.fornecedor_a_fixo

    resposta = dono.post(URL_SERVICOS, _lote_do_banho(loja.uuid), follow=True)

    assert resposta.status_code == 200
    assert "Tabela gerada." in resposta.text
    mini_duplo = PrecoServico.objects.get(item_catalogo__fornecedor=loja, porte="MINI", pelagem="DUPLO")
    assert (mini_duplo.preco_centavos, mini_duplo.duracao_minutos) == (7000, 60)
    # A tela reabre com o que o dono digitou (G1).
    assert 'value="50"' in dono.get(URL_SERVICOS).text


@pytest.mark.django_db
def test_gerar_de_novo_avisa_os_ajustes_mantidos_e_recalcular_sobrescreve(dono, duas_empresas):
    loja = duas_empresas.fornecedor_a_fixo
    dono.post(URL_SERVICOS, _lote_do_banho(loja.uuid))
    celula = PrecoServico.objects.get(item_catalogo__fornecedor=loja, porte="GIGANTE", pelagem="CURTO")
    dono.post(URL_TABELA, {"unidade": loja.uuid, "especie": "CAO", "celula": celula.uuid, "preco": "155", "tempo": "85"})

    resposta = dono.post(URL_SERVICOS, _lote_do_banho(loja.uuid, preco_banho_GIGANTE="150"), follow=True)

    assert "1 valor ajustado à mão foi mantido." in resposta.text
    assert "Recalcular esses também" in resposta.text
    assert "data-ajustada" in resposta.text
    celula.refresh_from_db()
    assert (celula.preco_centavos, celula.ajustado_a_mao) == (15500, True)

    dono.post(URL_SERVICOS, {"unidade": loja.uuid, "especie": "CAO", "recalcular": "sim"})

    celula.refresh_from_db()
    assert (celula.preco_centavos, celula.duracao_minutos, celula.ajustado_a_mao) == (15000, 80, False)


@pytest.mark.django_db
def test_erro_de_digitacao_volta_com_o_que_foi_digitado_e_nao_grava(dono, duas_empresas):
    loja = duas_empresas.fornecedor_a_fixo

    resposta = dono.post(URL_SERVICOS, _lote_do_banho(loja.uuid, preco_banho_MINI="cinquenta"))

    assert resposta.status_code == 200
    assert "escreva só o valor em reais" in resposta.text
    assert 'value="cinquenta"' in resposta.text
    assert not PrecoServico.objects.filter(item_catalogo__fornecedor=loja).exists()


@pytest.mark.django_db
def test_bloqueio_da_plataforma_e_traco_sem_link(dono, duas_empresas):
    loja = duas_empresas.fornecedor_a_fixo
    dados = {"unidade": loja.uuid, "especie": "CAO", "modo_tosa-maquina": "COBRADO"}
    dados["preco_tosa-maquina_MINI"] = "70"
    dados["tempo_tosa-maquina_MINI"] = "50"
    dono.post(URL_SERVICOS, dados)

    texto = dono.get(URL_TABELA, {"unidade": loja.uuid}).text

    assert texto.count("data-bloqueada") == 15  # curto, duplo e duro × 5 portes
    assert "Bloqueado pela plataforma" in texto


@pytest.mark.django_db
def test_celula_de_outra_empresa_nao_se_edita_pela_url(dono, duas_empresas):
    from catalogo.services import PrecoETempo, ServicoDoLote, salvar_lote
    from catalogo.models import Servico

    alheia_loja = duas_empresas.fornecedor_b_fixo
    salvar_lote(
        alheia_loja, "CAO", False, {}, [ServicoDoLote(Servico.objects.get(slug="banho"), "COBRADO", {"MINI": PrecoETempo(5000, 40)})]
    )
    alheia = PrecoServico.objects.get(item_catalogo__fornecedor=alheia_loja, porte="MINI", pelagem="CURTO")

    assert dono.get(URL_TABELA, {"editar": alheia.uuid}).status_code == 404
    resposta = dono.post(URL_TABELA, {"celula": alheia.uuid, "preco": "1", "tempo": "5", "unidade": alheia_loja.uuid})
    assert resposta.status_code == 404
    alheia.refresh_from_db()
    assert alheia.preco_centavos == 5000


@pytest.mark.django_db
def test_unidade_de_outra_empresa_na_url_cai_na_propria(dono, duas_empresas):
    resposta = dono.get(URL_ATENDO, {"unidade": duas_empresas.fornecedor_b_movel.uuid})

    assert duas_empresas.fornecedor_b_movel.nome not in resposta.text
    assert duas_empresas.fornecedor_a_fixo.nome in resposta.text


@pytest.mark.django_db
def test_pet_movel_ve_onde_atende_e_nao_ve_taxi_dog(dono, duas_empresas):
    resposta = dono.get(URL_ATENDO, {"unidade": duas_empresas.fornecedor_a_movel.uuid})

    assert "data-onde-atende" in resposta.text
    assert "data-taxi-dog" not in resposta.text
    assert "Cidade inteira" in resposta.text


@pytest.mark.django_db
def test_pet_shop_ve_taxi_dog_e_nao_abre_onde_atende(dono, duas_empresas):
    resposta = dono.get(URL_ATENDO, {"unidade": duas_empresas.fornecedor_a_fixo.uuid})

    assert "data-taxi-dog" in resposta.text
    assert dono.get(URL_ONDE, {"unidade": duas_empresas.fornecedor_a_fixo.uuid}).status_code == 404


@pytest.mark.django_db
def test_onde_atende_com_falta_mostra_o_que_falta_e_nao_grava(dono, duas_empresas):
    movel = duas_empresas.fornecedor_a_movel
    cidade = duas_empresas.regiao

    resposta = dono.post(
        URL_ONDE, {"unidade": movel.uuid, "movel_cidade": [cidade.pk], f"movel_{cidade.pk}_modo": "SO_ALGUNS_BAIRROS"}
    )

    assert resposta.status_code == 200
    assert "Falta escolher os bairros de Cidade Teste." in resposta.text
    assert list(AtendimentoRegiao.objects.filter(fornecedor=movel).values_list("regiao_id", "tipo")) == [
        (cidade.pk, "ATENDIMENTO_MOVEL")
    ]


@pytest.mark.django_db
def test_onde_atende_grava_so_alguns_bairros(dono, duas_empresas):
    movel = duas_empresas.fornecedor_a_movel
    cidade = duas_empresas.regiao
    bairro = Regiao.objects.create(nome="Vila Gilda", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=cidade)

    resposta = dono.post(
        URL_ONDE,
        {
            "unidade": movel.uuid,
            "movel_cidade": [cidade.pk],
            f"movel_{cidade.pk}_modo": "SO_ALGUNS_BAIRROS",
            f"movel_{cidade.pk}_bairro": [bairro.pk],
        },
        follow=True,
    )

    assert "Onde atende salvo." in resposta.text
    assert "1 bairro" in resposta.text
    assert set(
        AtendimentoRegiao.objects.filter(fornecedor=movel, tipo="ATENDIMENTO_MOVEL").values_list("regiao_id", flat=True)
    ) == {bairro.pk}


@pytest.mark.django_db
def test_taxi_dog_com_falta_volta_com_o_digitado(dono, duas_empresas):
    loja = duas_empresas.fornecedor_a_fixo

    resposta = dono.post(
        URL_ATENDO, {"unidade": loja.uuid, "bloco": "taxi_dog", "taxi_dog_modo": "COM_TAXA", "teto": "240", "deslocamento": "20"}
    )

    assert "Falta o preço do taxi dog." in resposta.text
    assert 'value="240"' in resposta.text
    loja.refresh_from_db()
    assert loja.taxi_dog_modo == Fornecedor.TaxiDogModo.NAO_OFERECE


@pytest.mark.django_db
def test_post_com_unidade_de_outra_empresa_nunca_grava_nela(dono, duas_empresas):
    """§16.1 — a `unidade` da URL só escolhe entre as unidades do próprio dono. O
    POST com a de outra empresa cai na dele, e a outra fica intacta."""
    alheio_fixo = duas_empresas.fornecedor_b_fixo
    alheio_movel = duas_empresas.fornecedor_b_movel
    cidade = duas_empresas.regiao
    area_antes = set(AtendimentoRegiao.objects.filter(fornecedor=alheio_movel).values_list("regiao_id", flat=True))

    dono.post(URL_SERVICOS, _lote_do_banho(alheio_fixo.uuid))
    dono.post(URL_ONDE, {"unidade": alheio_movel.uuid, "movel_cidade": [cidade.pk], f"movel_{cidade.pk}_modo": "CIDADE_INTEIRA"})
    dono.post(
        URL_ATENDO,
        {"unidade": alheio_fixo.uuid, "bloco": "taxi_dog", "taxi_dog_modo": "INCLUSO", "teto": "240", "deslocamento": "20"},
    )

    assert not PrecoServico.objects.filter(item_catalogo__fornecedor=alheio_fixo).exists()
    assert set(AtendimentoRegiao.objects.filter(fornecedor=alheio_movel).values_list("regiao_id", flat=True)) == area_antes
    alheio_fixo.refresh_from_db()
    assert alheio_fixo.taxi_dog_modo == Fornecedor.TaxiDogModo.NAO_OFERECE
    assert PrecoServico.objects.filter(item_catalogo__fornecedor=duas_empresas.fornecedor_a_fixo).exists()


@pytest.mark.parametrize(
    "texto,esperado",
    [("50", 5000), ("49,9", 4990), ("49,90", 4990), ("R$ 50", 5000), ("50.5", 5050), ("", None), ("  ", None)],
)
def test_centavos_le_o_valor_como_o_dono_digita(texto, esperado):
    from catalogo.formularios import centavos

    assert centavos(texto, "Preço") == esperado


@pytest.mark.parametrize("texto", ["-5", "0,005", "1.000,00", "cinquenta", "50,"])
def test_centavos_recusa_o_que_nao_e_valor_em_reais(texto):
    from catalogo.formularios import CampoInvalido, centavos

    with pytest.raises(CampoInvalido):
        centavos(texto, "Preço")


# ─── Minutos que não cabem: a tela volta com o digitado, nunca 500 (G124 (b)) ───


@pytest.mark.django_db
def test_servicos_e_precos_com_minutos_demais_volta_com_o_digitado(dono, duas_empresas):
    loja = duas_empresas.fornecedor_a_fixo

    resposta = dono.post(
        URL_SERVICOS,
        {"unidade": loja.uuid, "modo_banho": "COBRADO", "preco_banho_MINI": "50", "tempo_banho_MINI": "40000"},
    )

    assert resposta.status_code == 200
    assert "Banho, Mini, tempo: o tempo cabe em até 32767 minutos." in resposta.text
    assert 'value="40000"' in resposta.text
    assert not PrecoServico.objects.filter(item_catalogo__fornecedor=loja).exists()


@pytest.mark.django_db
def test_condicoes_com_minutos_demais_voltam_com_o_digitado_e_nada_e_gravado(dono, duas_empresas):
    loja = duas_empresas.fornecedor_a_fixo
    if not PoliticaCondicao.objects.filter(fornecedor=loja).exists():
        criar_politicas_condicao_padrao(loja)
    antes = set(PoliticaCondicao.objects.filter(fornecedor=loja).values_list("pk", "atende", "acrescimo_minutos"))

    resposta = dono.post(
        URL_ATENDO,
        {
            "unidade": loja.uuid,
            "bloco": "condicoes",
            "condicao_AGRESSIVO": "atendo",
            "condicao_AGRESSIVO_min": "99999999999",
            "condicao_IDOSO": "atendo",
            "condicao_IDOSO_min": "17",
        },
    )

    assert resposta.status_code == 200
    assert "minutos a mais: o tempo cabe em até 32767 minutos." in resposta.text
    assert 'value="99999999999"' in resposta.text and 'value="17"' in resposta.text
    assert set(PoliticaCondicao.objects.filter(fornecedor=loja).values_list("pk", "atende", "acrescimo_minutos")) == antes


@pytest.mark.django_db
@pytest.mark.parametrize("campo, rotulo", [("teto", "Teto de tempo fora de casa"), ("deslocamento", "Deslocamento médio")])
def test_taxi_dog_com_minutos_demais_volta_com_o_digitado(dono, duas_empresas, campo, rotulo):
    loja = duas_empresas.fornecedor_a_fixo
    dados = {"unidade": loja.uuid, "bloco": "taxi_dog", "taxi_dog_modo": "NAO_OFERECE", campo: "99999999999"}

    resposta = dono.post(URL_ATENDO, dados)

    assert resposta.status_code == 200
    assert f"{rotulo}: o tempo cabe em até 32767 minutos." in resposta.text
    assert 'value="99999999999"' in resposta.text
