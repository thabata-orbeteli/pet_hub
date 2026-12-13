"""T-038 — a coordenada da loja: digitada pela dona na aprovação, no back-office,
só para Pet Shop (`docs/arch/telas.md` §17.11.19 A9; `docs/arch/modelagem-dados.md`
§3.8.5). Sem geocodificador (step 2, `architecture.md` §6, 19/11).

As portas que existem hoje: o serviço (`definir_coordenada`, que a tela da T-072
vai chamar), o Admin (porta de emergência) e o banco (os CHECKs). O endereço do
tutor nunca ganha coordenada (`docs/arch/seguranca-lgpd.md` §16.3).
"""

import socket
from decimal import Decimal

import pytest
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.forms.models import model_to_dict
from django.test import RequestFactory
from psycopg.errors import CheckViolation

from contas.admin import EnderecoAdmin, EnderecoInline
from contas.models import Endereco, PerfilCliente
from contas.services import criar_endereco
from fornecedores.models import Fornecedor
from fornecedores.services import (
    MENSAGEM_COORDENADA_SO_PET_SHOP,
    CoordenadaRecusada,
    definir_coordenada,
)
from tests.apoio_agenda import deve_falhar_com

LATITUDE = "-23,663900"
LONGITUDE = "-46,538300"


@pytest.fixture(autouse=True)
def _sem_rede(monkeypatch):
    """Nenhuma chamada de rede (Pronto quando): qualquer conexão nova pelo Python
    falha alto. O banco não passa por aqui — a conexão do psycopg é do libpq, e
    já está aberta."""

    def recusar(*args, **kwargs):
        raise AssertionError("a coordenada não pode ir à rede (sem geocodificador)")

    monkeypatch.setattr(socket.socket, "connect", recusar)
    monkeypatch.setattr(socket, "create_connection", recusar)


@pytest.fixture
def request_de_superuser(db):
    request = RequestFactory().get("/admin/")
    request.user = get_user_model().objects.create_superuser(username="root")  # sem senha: ninguém loga aqui
    return request


def _no_banco(fornecedor):
    return Fornecedor.objects.values_list("endereco_latitude", "endereco_longitude").get(pk=fornecedor.pk)


# ─── O serviço ───


def test_controle_pet_shop_recebe_a_coordenada_digitada_com_virgula(duas_empresas):
    loja = duas_empresas.fornecedor_a_fixo

    definir_coordenada(loja, LATITUDE, LONGITUDE)

    assert _no_banco(loja) == (Decimal("-23.663900"), Decimal("-46.538300"))
    assert (loja.endereco_latitude, loja.endereco_longitude) == (Decimal("-23.663900"), Decimal("-46.538300"))


@pytest.mark.parametrize(
    "latitude, longitude",
    [("90", "180"), ("-90", "-180"), ("0", "0"), (Decimal("-23.5"), Decimal("-46.6")), ("  -23.66  ", "-46.53")],
    ids=["borda-de-cima", "borda-de-baixo", "zero", "decimal", "com-espacos-e-ponto"],
)
def test_controle_dentro_da_faixa_passa(duas_empresas, latitude, longitude):
    definir_coordenada(duas_empresas.fornecedor_a_fixo, latitude, longitude)

    assert _no_banco(duas_empresas.fornecedor_a_fixo)[0] is not None


@pytest.mark.parametrize(
    "latitude, longitude, campo",
    [
        ("90,000001", LONGITUDE, "latitude"),
        ("-90.000001", LONGITUDE, "latitude"),
        (LATITUDE, "180,000001", "longitude"),
        (LATITUDE, "-180.000001", "longitude"),
        # A troca latitude × longitude no Brasil cai dentro da faixa (-46 é latitude
        # válida) — o que a faixa pega é o número absurdo, como o sinal esquecido
        # numa longitude que vira latitude de 3 dígitos.
        ("-465383", LONGITUDE, "latitude"),
        ("1e400", LONGITUDE, "latitude"),
    ],
    ids=["lat-acima", "lat-abaixo", "lng-acima", "lng-abaixo", "sem-virgula", "enorme"],
)
def test_fora_da_faixa_e_recusada_no_campo_e_nada_muda(duas_empresas, latitude, longitude, campo):
    loja = duas_empresas.fornecedor_a_fixo

    with pytest.raises(CoordenadaRecusada) as erro:
        definir_coordenada(loja, latitude, longitude)

    assert erro.value.campo == campo
    assert "vai de" in str(erro.value)
    assert _no_banco(loja) == (None, None)


@pytest.mark.parametrize("valor", ["", "   ", None, "abc", "-23,66,39", "NaN", "Infinity"])
def test_o_que_nao_e_numero_e_recusado_com_exemplo(duas_empresas, valor):
    with pytest.raises(CoordenadaRecusada) as erro:
        definir_coordenada(duas_empresas.fornecedor_a_fixo, valor, LONGITUDE)

    assert erro.value.campo == "latitude"
    assert "por exemplo -23,6639" in str(erro.value)


def test_float_nao_e_aceito(duas_empresas):
    """A tela entrega texto; o `float` arredondaria a 6ª casa no binário."""
    with pytest.raises(TypeError):
        definir_coordenada(duas_empresas.fornecedor_a_fixo, -23.6639, -46.5383)


def test_mais_de_seis_casas_e_arredondado_na_precisao_da_coluna(duas_empresas):
    loja = duas_empresas.fornecedor_a_fixo

    definir_coordenada(loja, "-23,66390049", "-46,53830051")

    assert _no_banco(loja) == (Decimal("-23.663900"), Decimal("-46.538301"))


def test_pet_movel_nao_recebe_coordenada(duas_empresas):
    movel = duas_empresas.fornecedor_a_movel

    with pytest.raises(CoordenadaRecusada, match=MENSAGEM_COORDENADA_SO_PET_SHOP) as erro:
        definir_coordenada(movel, LATITUDE, LONGITUDE)

    assert erro.value.campo is None
    assert _no_banco(movel) == (None, None)


def test_o_tipo_vem_do_banco_e_nao_da_instancia_em_memoria(duas_empresas):
    """Quem chama com uma instância velha (o fornecedor virou móvel depois de lido)
    não grava coordenada num Pet Móvel."""
    movel = duas_empresas.fornecedor_a_movel
    movel.tipo = Fornecedor.Tipo.FIXO  # só em memória

    with pytest.raises(CoordenadaRecusada):
        definir_coordenada(movel, LATITUDE, LONGITUDE)

    assert _no_banco(movel) == (None, None)


def test_gravar_a_coordenada_nao_regrava_o_status_lido_antes(duas_empresas):
    """G111 (c): só as duas colunas — uma pausa feita depois da leitura continua."""
    loja = duas_empresas.fornecedor_a_fixo
    Fornecedor.objects.filter(pk=loja.pk).update(status=Fornecedor.Status.PAUSADO)

    definir_coordenada(loja, LATITUDE, LONGITUDE)

    assert Fornecedor.objects.get(pk=loja.pk).status == Fornecedor.Status.PAUSADO


# ─── O banco ───


@pytest.mark.parametrize(
    "campos",
    [
        {"endereco_latitude": Decimal("91"), "endereco_longitude": Decimal("-46.5")},
        {"endereco_latitude": Decimal("-23.6"), "endereco_longitude": Decimal("-181")},
        {"endereco_latitude": Decimal("-23.6")},
        {"endereco_longitude": Decimal("-46.5")},
    ],
    ids=["latitude-fora", "longitude-fora", "so-latitude", "so-longitude"],
)
def test_o_banco_recusa_coordenada_fora_da_faixa_ou_pela_metade(duas_empresas, campos):
    with deve_falhar_com(CheckViolation, "fornecedor_coordenada_inteira_e_na_faixa"):
        Fornecedor.objects.filter(pk=duas_empresas.fornecedor_a_fixo.pk).update(**campos)


def test_o_banco_recusa_coordenada_no_pet_movel(duas_empresas):
    with deve_falhar_com(CheckViolation, "fornecedor_coordenada_so_no_pet_shop"):
        Fornecedor.objects.filter(pk=duas_empresas.fornecedor_a_movel.pk).update(
            endereco_latitude=Decimal("-23.6"), endereco_longitude=Decimal("-46.5")
        )


def test_o_banco_recusa_virar_pet_movel_com_coordenada(duas_empresas):
    loja = duas_empresas.fornecedor_a_fixo
    definir_coordenada(loja, LATITUDE, LONGITUDE)

    with deve_falhar_com(CheckViolation, "fornecedor_coordenada_so_no_pet_shop"):
        Fornecedor.objects.filter(pk=loja.pk).update(tipo=Fornecedor.Tipo.MOVEL, duracao_vaga_minutos=60)


# ─── O Admin (porta de emergência) ───


def _dados_do_fornecedor(fornecedor, **mudancas):
    """O POST do formulário do Admin com o que está no banco, mais as mudanças —
    `None` vira campo vazio, como o navegador manda."""
    dados = {**model_to_dict(fornecedor), **mudancas}
    dados.pop("id", None)
    return {campo: ("" if valor is None else valor) for campo, valor in dados.items()}


def _form_do_admin(fornecedor, request, **mudancas):
    Form = admin.site._registry[Fornecedor].get_form(request, fornecedor)
    return Form(_dados_do_fornecedor(fornecedor, **mudancas), instance=fornecedor)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "latitude, longitude, campo",
    [
        ("90.000001", "-46.5", "endereco_latitude"),
        ("-91", "-46.5", "endereco_latitude"),
        ("-23.6", "180.5", "endereco_longitude"),
        ("-23.6", "-181", "endereco_longitude"),
        ("-23.6", None, "endereco_longitude"),
        (None, "-46.5", "endereco_latitude"),
    ],
    ids=["lat-acima", "lat-abaixo", "lng-acima", "lng-abaixo", "sem-longitude", "sem-latitude"],
)
def test_admin_acusa_a_coordenada_no_campo(duas_empresas, request_de_superuser, latitude, longitude, campo):
    form = _form_do_admin(
        duas_empresas.fornecedor_a_fixo,
        request_de_superuser,
        endereco_latitude=latitude,
        endereco_longitude=longitude,
    )

    assert not form.is_valid()
    assert campo in form.errors, form.errors


@pytest.mark.django_db
def test_controle_admin_grava_a_coordenada_valida(duas_empresas, request_de_superuser):
    loja = duas_empresas.fornecedor_a_fixo
    tela = admin.site._registry[Fornecedor]
    form = _form_do_admin(loja, request_de_superuser, endereco_latitude="-23.6639", endereco_longitude="-46.5383")
    assert form.is_valid(), form.errors

    tela.save_model(request_de_superuser, form.save(commit=False), form, change=True)

    assert _no_banco(loja) == (Decimal("-23.663900"), Decimal("-46.538300"))


@pytest.mark.django_db
def test_admin_acusa_pet_movel_com_coordenada_no_tipo(duas_empresas, request_de_superuser):
    """No `tipo`, como o taxi dog: é o campo que as duas telas do Admin mostram."""
    movel = duas_empresas.fornecedor_a_movel
    form = _form_do_admin(
        movel,
        request_de_superuser,
        deslocamento_medio_minutos=20,
        endereco_latitude="-23.6639",
        endereco_longitude="-46.5383",
    )

    assert not form.is_valid()
    assert "tipo" in form.errors, form.errors
    assert _no_banco(movel) == (None, None)


@pytest.mark.django_db
def test_admin_acusa_virar_pet_movel_com_coordenada(duas_empresas, request_de_superuser):
    loja = duas_empresas.fornecedor_a_fixo
    definir_coordenada(loja, LATITUDE, LONGITUDE)
    loja.refresh_from_db()

    form = _form_do_admin(
        loja, request_de_superuser, tipo=Fornecedor.Tipo.MOVEL, duracao_vaga_minutos=60, deslocamento_medio_minutos=20
    )

    assert not form.is_valid()
    assert "tipo" in form.errors, form.errors


def test_full_clean_do_pet_movel_com_coordenada_fala_no_tipo(duas_empresas):
    """O seed e qualquer porta que monte a instância passam pelo `full_clean()`."""
    movel = duas_empresas.fornecedor_a_movel
    movel.deslocamento_medio_minutos = 20
    movel.endereco_latitude = Decimal("-23.6")
    movel.endereco_longitude = Decimal("-46.5")

    with pytest.raises(ValidationError) as erro:
        movel.full_clean()

    assert "tipo" in erro.value.message_dict


# ─── O endereço do tutor nunca ganha coordenada (§16.3) ───


@pytest.fixture
def cliente(db):
    user = get_user_model().objects.create_user(username="tutor@coordenada.test")
    return PerfilCliente.objects.create(user=user)


def test_criar_endereco_nao_guarda_coordenada(cliente):
    endereco = criar_endereco(cliente, cep="09010-000", logradouro="Rua do Tutor", numero="10")

    assert Endereco.objects.values_list("latitude", "longitude").get(pk=endereco.pk) == (None, None)


def test_admin_do_endereco_nao_tem_campo_de_coordenada(request_de_superuser):
    """As duas telas do Admin: a do endereço e o inline na tela do cliente."""
    na_tela_do_endereco = EnderecoAdmin(Endereco, admin.site).get_form(request_de_superuser).base_fields
    no_inline = EnderecoInline(PerfilCliente, admin.site).get_formset(request_de_superuser).form.base_fields

    for campos in (na_tela_do_endereco, no_inline):
        assert "latitude" not in campos
        assert "longitude" not in campos


def test_coordenada_no_post_do_admin_do_endereco_e_ignorada(cliente, request_de_superuser):
    Form = EnderecoAdmin(Endereco, admin.site).get_form(request_de_superuser)
    form = Form(
        data={
            "cliente": cliente.pk,
            "cep": "09010-000",
            "logradouro": "Rua do Tutor",
            "numero": "10",
            "complemento": "",
            "bairro_texto": "",
            "regiao": "",
            "apelido": "casa",
            "latitude": "-23.6639",
            "longitude": "-46.5383",
        }
    )
    assert form.is_valid(), form.errors

    endereco = form.save()

    assert Endereco.objects.values_list("latitude", "longitude").get(pk=endereco.pk) == (None, None)
