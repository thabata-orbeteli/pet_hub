import pytest

from regioes.models import Regiao, RegiaoApelido
from regioes.services import resolver_regiao_por_cep


@pytest.mark.django_db
@pytest.mark.parametrize(
    "cep, nome_esperado",
    [
        ("09010-000", "Santo André"),
        ("09550-000", "São Caetano do Sul"),
        ("09700-000", "São Bernardo do Campo"),
    ],
)
def test_cep_de_cada_cidade_do_piloto_resolve_para_a_regiao_certa(cep, nome_esperado):
    regiao = resolver_regiao_por_cep(cep)

    assert regiao is not None
    assert regiao.nome == nome_esperado


@pytest.mark.django_db
def test_cep_de_sao_paulo_capital_nao_resolve():
    # Av. Paulista — fora das três cidades curadas.
    assert resolver_regiao_por_cep("01310-100") is None


@pytest.mark.django_db
@pytest.mark.parametrize(
    "cep, cidade_vizinha",
    [
        ("09900-000", "Diadema"),
        ("09300-000", "Mauá"),
        ("09400-000", "Ribeirão Pires"),
    ],
)
def test_cep_de_cidade_vizinha_do_abc_fora_do_piloto_nao_resolve(cep, cidade_vizinha):
    """Pega justamente o erro de faixa larga demais: essas três cidades são
    vizinhas do ABC e ficam no mesmo bloco de CEP dos Correios, mas não estão
    no piloto — seedar a faixa combinada faria uma van ser chamada para lá."""
    assert resolver_regiao_por_cep(cep) is None, (
        f"CEP de {cidade_vizinha} resolveu para uma região do piloto — "
        "a faixa seedada está larga demais."
    )


@pytest.mark.django_db
@pytest.mark.parametrize(
    "cep_com_hifen, cep_sem_hifen, cep_com_espaco",
    [("09010-000", "09010000", "09010 000")],
)
def test_cep_com_ou_sem_hifen_e_com_espaco_resolvem_igual(
    cep_com_hifen, cep_sem_hifen, cep_com_espaco
):
    regiao_hifen = resolver_regiao_por_cep(cep_com_hifen)
    regiao_sem_hifen = resolver_regiao_por_cep(cep_sem_hifen)
    regiao_espaco = resolver_regiao_por_cep(cep_com_espaco)

    assert regiao_hifen == regiao_sem_hifen == regiao_espaco
    assert regiao_hifen is not None


@pytest.mark.django_db
def test_apelido_cadastrado_nao_interfere_na_resolucao():
    regiao = Regiao.objects.get(nome="Santo André")
    RegiaoApelido.objects.create(regiao=regiao, nome="Jd. Teste")

    assert resolver_regiao_por_cep("09010-000") == regiao
