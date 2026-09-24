from types import SimpleNamespace

import pytest
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction

from contas.admin import EnderecoAdmin, EnderecoInline
from contas.models import Endereco, Membro, PerfilCliente
from contas.services import NumeroObrigatorio, criar_endereco, dados_da_empresa_para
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


# ─── Endereco sem número é S/N (§3.8.4) — as duas portas ───

NUMEROS_VAZIOS = pytest.mark.parametrize("numero", ["", "   "], ids=["vazio", "so-espacos"])


@pytest.mark.django_db
@NUMEROS_VAZIOS
def test_criar_endereco_recusa_numero_vazio_orientando_s_n(cliente, numero):
    """A recusa vem aqui, com a mensagem pronta — e não lá na frente, no CHECK
    do snapshot da reserva, que só pega o `''` e nem vê o só-espaços."""
    with pytest.raises(NumeroObrigatorio, match="S/N"):
        criar_endereco(cliente, cep="09010-000", logradouro="Rua do Tutor", numero=numero)

    assert not Endereco.objects.exists()


@pytest.mark.django_db
def test_criar_endereco_aceita_s_n(cliente):
    """O controle: a convenção que a mensagem ensina passa."""
    endereco = criar_endereco(cliente, cep="09010-000", logradouro="Rua do Tutor", numero="S/N")

    assert endereco.numero == "S/N"


# `get_form`/`get_formset` montam os widgets de relação e perguntam a permissão
# ao request — daí o usuário falso que responde "pode" a tudo, o mesmo de
# `test_parada_movel.py`. O que está sob teste é o campo, não a permissão.
REQUEST_FALSO = SimpleNamespace(user=SimpleNamespace(has_perm=lambda *a, **k: True))


def _campos_do_endereco(numero):
    return {
        "cep": "09010-000",
        "logradouro": "Rua do Tutor",
        "numero": numero,
        "complemento": "",
        "bairro_texto": "",
        "regiao": "",
        "apelido": "casa",
        "latitude": "",
        "longitude": "",
    }


def _erros_no_admin_do_endereco(cliente, numero):
    """A tela do `Endereco` no Admin — pelo `get_form` do ModelAdmin, que é o
    form que a tela monta de verdade."""
    Form = EnderecoAdmin(Endereco, admin.site).get_form(REQUEST_FALSO)
    form = Form(data={"cliente": cliente.pk, **_campos_do_endereco(numero)})
    form.is_valid()
    return form.errors


def _erros_no_inline_do_cliente(cliente, numero):
    """O inline de endereços na tela do cliente: o POST chega como formset,
    com uma linha nova."""
    FormSet = EnderecoInline(PerfilCliente, admin.site).get_formset(REQUEST_FALSO, cliente)
    prefixo = FormSet.get_default_prefix()
    dados = {
        f"{prefixo}-TOTAL_FORMS": "1",
        f"{prefixo}-INITIAL_FORMS": "0",
        f"{prefixo}-MIN_NUM_FORMS": "0",
        f"{prefixo}-MAX_NUM_FORMS": "1000",
        f"{prefixo}-0-cliente": str(cliente.pk),
    }
    dados |= {f"{prefixo}-0-{campo}": valor for campo, valor in _campos_do_endereco(numero).items()}
    formset = FormSet(dados, instance=cliente)
    formset.is_valid()
    return formset.errors[0]


PORTAS_DO_ADMIN = pytest.mark.parametrize(
    "erros_na_porta",
    [_erros_no_admin_do_endereco, _erros_no_inline_do_cliente],
    ids=["admin-do-endereco", "inline-do-cliente"],
)


@pytest.mark.django_db
@PORTAS_DO_ADMIN
def test_admin_aceita_numero_s_n(cliente, erros_na_porta):
    """O controle: se este falhasse por campo mal preenchido, os de baixo
    "passariam" pelo motivo errado."""
    assert erros_na_porta(cliente, "S/N") == {}


@pytest.mark.django_db
@PORTAS_DO_ADMIN
@NUMEROS_VAZIOS
def test_admin_recusa_numero_vazio_orientando_s_n(cliente, erros_na_porta, numero):
    """Hoje a única porta de edição do `Endereco` é o Admin — e ela ensina a
    mesma convenção que o serviço."""
    erros = erros_na_porta(cliente, numero)

    assert list(erros) == ["numero"]
    assert "S/N" in erros["numero"][0]
