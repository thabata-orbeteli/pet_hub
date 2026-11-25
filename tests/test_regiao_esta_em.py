"""G47 (T-010) — a regra "a região é ela ou um bairro filho dela", nas duas formas.

`regiao_esta_em` (Python) e `q_regiao_esta_em` (`Q`) são a mesma regra: a MESMA
tabela de casos passa pelas duas, e as duas têm de dar a resposta esperada. Quem
chama: `busca.cobre_a_cidade` (forma `Q`, endereço do fixo), a reserva do móvel
(forma Python, endereço do tutor × parada) e `views._sem_grade`, pela busca.

`ativa` não entra na regra — é de quem chama (a busca exige a região do endereço do
fixo ativa; a reserva, não). O caso do bairro inativo prova isso."""

import pytest
from django.contrib.auth import get_user_model

from contas.models import Endereco, PerfilCliente
from regioes.models import Regiao
from regioes.services import q_regiao_esta_em, regiao_esta_em


@pytest.fixture
def mapa(db):
    cidade = Regiao.objects.create(nome="Cidade A", uf="SP", tipo=Regiao.Tipo.CIDADE)
    outra = Regiao.objects.create(nome="Cidade B", uf="SP", tipo=Regiao.Tipo.CIDADE)
    return {
        "cidade": cidade,
        "outra": outra,
        "bairro": Regiao.objects.create(nome="Centro", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=cidade),
        "bairro_inativo": Regiao.objects.create(
            nome="Jardim", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=cidade, ativa=False
        ),
        "bairro_da_outra": Regiao.objects.create(nome="Centro", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=outra),
    }


@pytest.fixture
def tutor(db):
    user = get_user_model().objects.create_user(username="tutor-regra-unica")
    return PerfilCliente.objects.create(user=user, telefone="11999990002")


# (região do endereço, região-alvo, esperado)
CASOS = [
    ("cidade", "cidade", True),
    ("bairro", "cidade", True),
    ("bairro_inativo", "cidade", True),
    ("bairro_da_outra", "cidade", False),
    ("outra", "cidade", False),
    ("cidade", "bairro", False),
    ("bairro", "bairro", True),
    ("bairro_da_outra", "bairro", False),
    (None, "cidade", False),
]


def _pela_forma_q(tutor, regiao, alvo):
    endereco = Endereco.objects.create(
        cliente=tutor, regiao=regiao, cep="09000000", logradouro="Rua do Tutor", numero="10"
    )
    return Endereco.objects.filter(q_regiao_esta_em("regiao", alvo), pk=endereco.pk).exists()


@pytest.mark.django_db
@pytest.mark.parametrize("nome_regiao, nome_alvo, esperado", CASOS)
def test_a_mesma_tabela_da_o_mesmo_resultado_nas_duas_formas(mapa, tutor, nome_regiao, nome_alvo, esperado):
    regiao = mapa[nome_regiao] if nome_regiao else None
    alvo = mapa[nome_alvo]

    assert regiao_esta_em(regiao, alvo.pk) is esperado
    assert _pela_forma_q(tutor, regiao, alvo) is esperado


@pytest.mark.django_db
def test_alvo_nulo_e_erro_de_programacao_nas_duas_formas(mapa):
    """Sem a guarda, `None in (pk, pai_id)` seria verdade para toda cidade (o
    `pai_id` dela é nulo), e o `Q` viraria `IS NULL` — "qualquer cidade cobre"."""
    with pytest.raises(ValueError):
        regiao_esta_em(mapa["cidade"], None)
    with pytest.raises(ValueError):
        q_regiao_esta_em("regiao", None)
