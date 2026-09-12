import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction

from contas.models import Endereco, Membro, PerfilCliente
from contas.services import criar_endereco, dados_da_empresa_para
from fornecedores.models import Empresa


@pytest.fixture
def cliente(db):
    Usuario = get_user_model()
    user = Usuario.objects.create_user(username="tutor", password="x")
    return PerfilCliente.objects.create(user=user, telefone="11999990000")


# ─── Isolamento (§16.1) — Membro ───


@pytest.mark.django_db
def test_membro_isolamento_por_empresa(duas_empresas):
    d = duas_empresas
    visiveis = set(Membro.objects.para(d.membro_dono_a))

    assert visiveis == {d.membro_dono_a, d.membro_operador_a_fixo}


@pytest.mark.django_db
def test_membro_isolamento_por_unidade(duas_empresas):
    d = duas_empresas
    # semântica literal (decisão aprovada): erra para o lado de mostrar menos
    # — o dono (fornecedor_id nulo) não aparece para quem está preso à unidade.
    visiveis = set(Membro.objects.para(d.membro_operador_a_fixo))

    assert visiveis == {d.membro_operador_a_fixo}


# ─── §16.2 — o OPERADOR não vê dado financeiro ───


@pytest.mark.django_db
def test_operador_nao_ve_subconta_gateway(duas_empresas):
    d = duas_empresas
    d.empresa_a.subconta_gateway_id = "gw_12345"
    d.empresa_a.save()

    dados = dados_da_empresa_para(d.membro_operador_a_fixo)

    assert "subconta_gateway_id" not in dados
    assert dados["razao_social"] == d.empresa_a.razao_social


@pytest.mark.django_db
def test_dono_ve_subconta_gateway(duas_empresas):
    d = duas_empresas
    d.empresa_a.subconta_gateway_id = "gw_12345"
    d.empresa_a.save()

    dados = dados_da_empresa_para(d.membro_dono_a)

    assert dados["subconta_gateway_id"] == "gw_12345"


# ─── Endereco — derivação de região e índice parcial de padrão ───


@pytest.mark.django_db
def test_criar_endereco_deriva_regiao_do_cep(cliente):
    endereco = criar_endereco(cliente, cep="09550-000", logradouro="Rua X", numero="10")

    assert endereco.regiao is not None
    assert endereco.regiao.nome == "São Caetano do Sul"


@pytest.mark.django_db
def test_criar_endereco_regiao_none_fora_do_piloto(cliente):
    endereco = criar_endereco(cliente, cep="01310-100", logradouro="Av. Paulista", numero="1000")

    assert endereco.regiao is None


@pytest.mark.django_db
def test_apenas_um_endereco_padrao_por_cliente(cliente):
    criar_endereco(cliente, cep="09000-000", logradouro="Casa", numero="1", padrao=True)

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            criar_endereco(cliente, cep="09600-000", logradouro="Trabalho", numero="2", padrao=True)


@pytest.mark.django_db
def test_dois_enderecos_nao_padrao_convivem(cliente):
    criar_endereco(cliente, cep="09000-000", logradouro="Casa", numero="1", padrao=False)
    criar_endereco(cliente, cep="09600-000", logradouro="Trabalho", numero="2", padrao=False)

    assert Endereco.objects.filter(cliente=cliente).count() == 2
