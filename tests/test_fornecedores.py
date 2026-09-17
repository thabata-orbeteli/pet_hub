import pytest
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.test import RequestFactory

from fornecedores.admin import AtendimentoRegiaoInline, FornecedorAdmin, FornecedorInline, VanInline, VeiculoInline
from fornecedores.models import AtendimentoRegiao, Empresa, Fornecedor, Profissional, Van, Veiculo
from fornecedores.services import (
    TipoFornecedorInvalido,
    criar_atendimento_regiao,
    criar_van,
    criar_veiculo,
    derivar_regiao_do_endereco,
)

# ─── Isolamento (§16.1) — para CADA model com dono, a empresa A não lê a B ───


@pytest.mark.django_db
def test_fornecedor_isolamento_por_empresa(duas_empresas):
    d = duas_empresas
    visiveis = set(Fornecedor.objects.para(d.membro_dono_a))

    assert visiveis == {d.fornecedor_a_fixo, d.fornecedor_a_movel}


@pytest.mark.django_db
def test_fornecedor_isolamento_por_unidade(duas_empresas):
    d = duas_empresas
    visiveis = set(Fornecedor.objects.para(d.membro_operador_a_fixo))

    assert visiveis == {d.fornecedor_a_fixo}


@pytest.mark.django_db
def test_van_isolamento_por_empresa(duas_empresas):
    d = duas_empresas
    visiveis = set(Van.objects.para(d.membro_dono_a))

    assert visiveis == {d.van_a}


@pytest.mark.django_db
def test_van_isolamento_por_unidade(duas_empresas):
    d = duas_empresas
    # membro preso à unidade FIXA da empresa A — a van é da unidade MÓVEL dela.
    visiveis = set(Van.objects.para(d.membro_operador_a_fixo))

    assert visiveis == set()


@pytest.mark.django_db
def test_veiculo_isolamento_por_empresa(duas_empresas):
    d = duas_empresas
    visiveis = set(Veiculo.objects.para(d.membro_dono_a))

    assert visiveis == {d.veiculo_a}


@pytest.mark.django_db
def test_veiculo_isolamento_por_unidade(duas_empresas):
    d = duas_empresas
    visiveis = set(Veiculo.objects.para(d.membro_operador_a_fixo))

    assert visiveis == {d.veiculo_a}


@pytest.mark.django_db
def test_profissional_isolamento_por_empresa(duas_empresas):
    d = duas_empresas
    visiveis = set(Profissional.objects.para(d.membro_dono_a))

    assert visiveis == {d.profissional_a}


@pytest.mark.django_db
def test_profissional_isolamento_por_unidade(duas_empresas):
    d = duas_empresas
    visiveis = set(Profissional.objects.para(d.membro_operador_a_fixo))

    assert visiveis == {d.profissional_a}


@pytest.mark.django_db
def test_atendimento_regiao_isolamento_por_empresa(duas_empresas):
    d = duas_empresas
    visiveis = set(AtendimentoRegiao.objects.para(d.membro_dono_a))

    assert visiveis == {d.atendimento_a}


@pytest.mark.django_db
def test_atendimento_regiao_isolamento_por_unidade(duas_empresas):
    d = duas_empresas
    # o atendimento é da unidade MÓVEL; o membro está preso à FIXA.
    visiveis = set(AtendimentoRegiao.objects.para(d.membro_operador_a_fixo))

    assert visiveis == set()


# ─── §3.9.2 — Van e Veiculo nunca coexistem no mesmo fornecedor ───


@pytest.mark.django_db
def test_criar_van_falha_em_fornecedor_fixo(duas_empresas):
    with pytest.raises(TipoFornecedorInvalido):
        criar_van(duas_empresas.fornecedor_a_fixo, apelido="Van X", placa="XXX0X00")


@pytest.mark.django_db
def test_criar_veiculo_falha_em_fornecedor_movel(duas_empresas):
    with pytest.raises(TipoFornecedorInvalido):
        criar_veiculo(duas_empresas.fornecedor_a_movel, apelido="Fusca X", placa="XXX1X11", capacidade_pets=2)


@pytest.mark.django_db
def test_criar_van_falha_se_fornecedor_ja_tem_veiculo(duas_empresas):
    d = duas_empresas
    # fornecedor_a_fixo já tem o veiculo_a — trocar o tipo não muda o histórico.
    d.fornecedor_a_fixo.tipo = Fornecedor.Tipo.MOVEL
    d.fornecedor_a_fixo.save()

    with pytest.raises(TipoFornecedorInvalido):
        criar_van(d.fornecedor_a_fixo, apelido="Van Y", placa="YYY0Y00")


@pytest.mark.django_db
def test_criar_veiculo_falha_se_fornecedor_ja_tem_van(duas_empresas):
    d = duas_empresas
    d.fornecedor_a_movel.tipo = Fornecedor.Tipo.FIXO
    d.fornecedor_a_movel.save()

    with pytest.raises(TipoFornecedorInvalido):
        criar_veiculo(d.fornecedor_a_movel, apelido="Fusca Y", placa="YYY1Y11", capacidade_pets=2)


@pytest.mark.django_db
def test_criar_atendimento_regiao_taxi_dog_exige_fixo(duas_empresas):
    d = duas_empresas
    with pytest.raises(TipoFornecedorInvalido):
        criar_atendimento_regiao(d.fornecedor_a_movel, d.regiao, AtendimentoRegiao.Tipo.TAXI_DOG)


@pytest.mark.django_db
def test_criar_atendimento_regiao_movel_exige_movel(duas_empresas):
    d = duas_empresas
    with pytest.raises(TipoFornecedorInvalido):
        criar_atendimento_regiao(d.fornecedor_a_fixo, d.regiao, AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL)


# ─── Derivação de região do endereço inline (§3.8.1) ───


@pytest.mark.django_db
def test_derivar_regiao_do_endereco_encontra_regiao_curada(duas_empresas):
    d = duas_empresas
    fornecedor = d.fornecedor_a_fixo
    fornecedor.endereco_cep = "09010-000"  # Santo André (sessão 2)

    regiao = derivar_regiao_do_endereco(fornecedor)

    assert regiao is not None
    assert regiao.nome == "Santo André"
    assert fornecedor.endereco_regiao == regiao
    # CEP com hífen normalizado antes de gravar — senão estoura o
    # CharField(max_length=8) na hora do save().
    assert fornecedor.endereco_cep == "09010000"


@pytest.mark.django_db
def test_derivar_regiao_do_endereco_none_fora_do_piloto(duas_empresas):
    d = duas_empresas
    fornecedor = d.fornecedor_a_fixo
    fornecedor.endereco_cep = "01310-100"  # Av. Paulista — fora do piloto

    regiao = derivar_regiao_do_endereco(fornecedor)

    assert regiao is None
    assert fornecedor.endereco_regiao is None


# ─── Admin: o que se desativa não se apaga, e o que se apaga é apagado de verdade ───


@pytest.fixture
def request_de_superuser(db):
    """`get_formset` decide `can_delete` cruzando a opção do inline com a
    permissão de quem pede — com superuser, o que sobra é só a opção."""
    Usuario = get_user_model()
    request = RequestFactory().get("/admin/")
    request.user = Usuario.objects.create_superuser(username="root")  # sem senha: ninguém loga aqui
    return request


@pytest.mark.django_db
def test_formset_do_admin_nao_oferece_apagar_van_nem_fornecedor(request_de_superuser):
    """Van e Fornecedor se desativam (§3.9.3, §13.8) — `Agendamento.van_id` e
    `Reserva.fornecedor` são PROTECT, é histórico. O controle (Veiculo) prova
    que o "não" vem da opção do inline, não de falta de permissão."""
    assert VanInline(Fornecedor, admin.site).get_formset(request_de_superuser).can_delete is False
    assert FornecedorInline(Empresa, admin.site).get_formset(request_de_superuser).can_delete is False

    assert VeiculoInline(Fornecedor, admin.site).get_formset(request_de_superuser).can_delete is True


@pytest.mark.django_db
def test_save_formset_do_fornecedor_apaga_o_que_foi_marcado_para_apagar(duas_empresas, request_de_superuser):
    """`formset.save(commit=False)` deixa a exclusão por conta de quem chama —
    sem tratar `deleted_objects`, marcar "apagar" não apagava nada, em silêncio."""
    d = duas_empresas
    fornecedor = d.fornecedor_a_movel
    inline = AtendimentoRegiaoInline(Fornecedor, admin.site)
    FormSet = inline.get_formset(request_de_superuser, fornecedor)
    prefixo = FormSet.get_default_prefix()
    formset = FormSet(
        {
            f"{prefixo}-TOTAL_FORMS": "1",
            f"{prefixo}-INITIAL_FORMS": "1",
            f"{prefixo}-MIN_NUM_FORMS": "0",
            f"{prefixo}-MAX_NUM_FORMS": "1000",
            f"{prefixo}-0-id": str(d.atendimento_a.pk),
            f"{prefixo}-0-fornecedor": str(fornecedor.pk),
            f"{prefixo}-0-regiao": str(d.regiao.pk),
            f"{prefixo}-0-tipo": AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL,
            f"{prefixo}-0-DELETE": "on",
        },
        instance=fornecedor,
    )
    assert formset.is_valid(), formset.errors

    FornecedorAdmin(Fornecedor, admin.site).save_formset(request_de_superuser, None, formset, change=True)

    assert not AtendimentoRegiao.objects.filter(pk=d.atendimento_a.pk).exists()
