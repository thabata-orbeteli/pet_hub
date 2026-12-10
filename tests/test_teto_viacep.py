"""O teto de consultas ao ViaCEP (T-062; G106 (2), decidido em 08/12/2026).

O ViaCEP bloqueia o IP do servidor que consulta em laço — e o bloqueio derruba as três
portas juntas: o endereço do tutor, o do fornecedor e a busca anônima (G52). Dois
tetos altos na última hora, o por tutor e o global, numa tabela própria SEM o CEP.
Conta só a consulta que sai; passar do teto não bloqueia ninguém: segue como ViaCEP
fora do ar (lista de bairros + rua à mão; na busca anônima, a faixa sozinha).
"""

import datetime
import logging

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache

from contas.models import PerfilCliente
from fornecedores.services import derivar_regiao_do_endereco
from nucleo.parametros import REGISTRO, Parametro, parametro
from regioes.cep import CepInvalido, Motivo, preencher_por_cep
from regioes.models import ConsultaViaCep
from tests.apoio_agenda import AGORA
from tests.apoio_enderecos import CEP_FORA, CEP_SA, bairro, cidade, instalar_viacep
from tests.apoio_celular import celular_unico


def _tutor(nome):
    user = get_user_model().objects.create_user(username=nome)
    return PerfilCliente.objects.create(user=user, telefone=celular_unico())


@pytest.fixture
def tutor(db):
    return _tutor("tutor")


@pytest.fixture(autouse=True)
def _cache_limpo():
    """O aviso do teto é uma vez por janela, guardado no cache: cada teste começa sem ele."""
    cache.clear()
    yield
    cache.clear()


def _teto(monkeypatch, nome, valor):
    monkeypatch.setitem(REGISTRO, nome, Parametro(valor, REGISTRO[nome].secao, REGISTRO[nome].descricao))


def _consultas(cliente=None, n=1):
    ConsultaViaCep.objects.bulk_create(ConsultaViaCep(cliente=cliente) for _ in range(n))


def test_os_dois_tetos_estao_registrados_com_o_valor_de_partida():
    """§4.12 — o valor é ponto de partida, lido por `parametro()`; o global (300) é
    conferido na revisão do PR (G106 (2))."""
    assert parametro("VIACEP_CONSULTAS_POR_TUTOR_POR_HORA") == 20
    assert parametro("VIACEP_CONSULTAS_POR_HORA") == 300


# ─── O teto por tutor ───


@pytest.mark.django_db
def test_abaixo_do_teto_a_consulta_sai_e_conta(tutor, monkeypatch, relogio):
    """Controle."""
    _consultas(tutor, parametro("VIACEP_CONSULTAS_POR_TUTOR_POR_HORA") - 1)
    consultados = instalar_viacep(monkeypatch, bairro="Vila Pires")

    preenchimento = preencher_por_cep(CEP_SA, tutor)

    assert consultados == [CEP_SA]
    assert preenchimento.motivo == Motivo.RECONHECIDO
    assert ConsultaViaCep.objects.filter(cliente=tutor).count() == parametro("VIACEP_CONSULTAS_POR_TUTOR_POR_HORA")


@pytest.mark.django_db
def test_acima_do_teto_a_consulta_nao_sai_e_segue_como_viacep_fora_do_ar(tutor, monkeypatch, relogio, caplog):
    _consultas(tutor, parametro("VIACEP_CONSULTAS_POR_TUTOR_POR_HORA"))
    consultados = instalar_viacep(monkeypatch, bairro="Vila Pires")

    with caplog.at_level(logging.ERROR, logger="regioes.cep"):
        preenchimento = preencher_por_cep(CEP_SA, tutor)

    assert consultados == []
    assert preenchimento.motivo == Motivo.INDISPONIVEL
    assert preenchimento.pede_bairro and preenchimento.pede_rua  # lista de bairros + rua à mão
    assert preenchimento.cidade == cidade("Santo André")
    assert "Teto de consultas ao ViaCEP do tutor" in caplog.text
    assert CEP_SA not in caplog.text and "09111-410" not in caplog.text
    assert ConsultaViaCep.objects.count() == parametro("VIACEP_CONSULTAS_POR_TUTOR_POR_HORA")  # não contou


@pytest.mark.django_db
def test_o_aviso_do_teto_vai_ao_logger_uma_vez_por_janela(tutor, monkeypatch, relogio, caplog):
    """Quem passou do teto repete o POST; um evento por tentativa gastaria a cota do
    Sentry e esconderia os erros de verdade (§4.23)."""
    _consultas(tutor, parametro("VIACEP_CONSULTAS_POR_TUTOR_POR_HORA"))
    instalar_viacep(monkeypatch, bairro="Vila Pires")

    with caplog.at_level(logging.ERROR, logger="regioes.cep"):
        for _ in range(5):
            preencher_por_cep(CEP_SA, tutor)

    assert caplog.text.count("Teto de consultas ao ViaCEP do tutor") == 1


@pytest.mark.django_db
def test_acima_do_teto_o_endereco_ainda_e_gravado(tutor, client, monkeypatch, relogio):
    """Passar do teto não bloqueia o tutor: o formulário segue com a lista e a rua."""
    _consultas(tutor, parametro("VIACEP_CONSULTAS_POR_TUTOR_POR_HORA"))
    consultados = instalar_viacep(monkeypatch, bairro="Vila Pires")
    client.force_login(tutor.user)
    vila_pires = bairro("Santo André", "Vila Pires")

    tela = client.post("/conta/enderecos/novo/", {"etapa": "cep", "cep": "09111-410"}).content.decode()
    assert "Não encontramos seu bairro. Escolha na lista:" in tela and 'name="logradouro"' in tela

    resposta = client.post(
        "/conta/enderecos/novo/",
        {
            "etapa": "salvar",
            "cep": "09111-410",
            "cep_consultado": "09111-410",
            "logradouro": "Rua Xingu",
            "bairro": str(vila_pires.uuid),
            "numero": "210",
        },
    )

    assert resposta.status_code == 302
    endereco = tutor.enderecos.get()
    assert (endereco.regiao, endereco.logradouro, endereco.bairro_escolhido_pelo_tutor) == (vila_pires, "Rua Xingu", True)
    assert consultados == []


@pytest.mark.django_db
def test_o_teto_de_um_tutor_nao_afeta_outro(tutor, monkeypatch, relogio):
    _consultas(tutor, parametro("VIACEP_CONSULTAS_POR_TUTOR_POR_HORA"))
    consultados = instalar_viacep(monkeypatch, bairro="Vila Pires")

    preenchimento = preencher_por_cep(CEP_SA, _tutor("outro"))

    assert consultados == [CEP_SA]
    assert preenchimento.motivo == Motivo.RECONHECIDO


@pytest.mark.django_db
def test_consulta_de_mais_de_uma_hora_nao_conta(tutor, monkeypatch, relogio):
    _consultas(tutor, parametro("VIACEP_CONSULTAS_POR_TUTOR_POR_HORA"))
    relogio.momento = AGORA + datetime.timedelta(hours=1, seconds=1)
    consultados = instalar_viacep(monkeypatch, bairro="Vila Pires")

    preencher_por_cep(CEP_SA, tutor)

    assert consultados == [CEP_SA]


# ─── O teto global — as três portas ───


@pytest.mark.django_db
def test_o_teto_global_vale_para_o_tutor(tutor, monkeypatch, relogio, caplog):
    _teto(monkeypatch, "VIACEP_CONSULTAS_POR_HORA", 3)
    _consultas(None, 3)  # de ninguém: a busca anônima e o fornecedor
    consultados = instalar_viacep(monkeypatch, bairro="Vila Pires")

    with caplog.at_level(logging.ERROR, logger="regioes.cep"):
        preenchimento = preencher_por_cep(CEP_SA, tutor)

    assert consultados == [] and preenchimento.motivo == Motivo.INDISPONIVEL
    assert "Teto global de consultas ao ViaCEP" in caplog.text


@pytest.mark.django_db
def test_o_teto_global_vale_para_a_busca_anonima_e_a_faixa_decide_sozinha(client, monkeypatch, relogio):
    _teto(monkeypatch, "VIACEP_CONSULTAS_POR_HORA", 3)
    _consultas(None, 3)
    consultados = instalar_viacep(monkeypatch, bairro="Vila Pires")

    resposta = client.post("/busca/regiao/", {"cep": "09111-410"})

    assert resposta.status_code == 302
    assert consultados == []
    assert client.session.get("busca_regiao_id") == cidade("Santo André").pk


@pytest.mark.django_db
def test_a_busca_anonima_abaixo_do_teto_consulta_e_conta_sem_tutor(client, monkeypatch, relogio):
    """Controle da porta anônima: a consulta sai, e a linha não leva tutor."""
    consultados = instalar_viacep(monkeypatch, bairro="Vila Pires")

    client.post("/busca/regiao/", {"cep": "09111-410"})

    assert consultados == [CEP_SA]
    assert list(ConsultaViaCep.objects.values_list("cliente", flat=True)) == [None]


@pytest.mark.django_db
def test_o_teto_global_vale_para_o_endereco_do_fornecedor(duas_empresas, monkeypatch, relogio):
    _teto(monkeypatch, "VIACEP_CONSULTAS_POR_HORA", 3)
    _consultas(None, 3)
    consultados = instalar_viacep(monkeypatch, bairro="Vila Pires")
    fornecedor = duas_empresas.fornecedor_a_fixo
    fornecedor.endereco_cep = CEP_SA

    assert derivar_regiao_do_endereco(fornecedor) == cidade("Santo André")  # a faixa decide sozinha
    assert consultados == []


@pytest.mark.django_db
def test_o_teto_global_conta_as_consultas_de_todos_os_tutores(tutor, monkeypatch, relogio):
    _teto(monkeypatch, "VIACEP_CONSULTAS_POR_HORA", 3)
    _consultas(_tutor("a"), 2)
    _consultas(_tutor("b"), 1)
    consultados = instalar_viacep(monkeypatch, bairro="Vila Pires")

    preencher_por_cep(CEP_SA, tutor)

    assert consultados == []


# ─── Só conta o que sai ───


@pytest.mark.django_db
@pytest.mark.parametrize("cep", ["123", "", "abcdefgh", "0911141０"])
def test_cep_invalido_nao_sai_nem_conta(tutor, monkeypatch, cep):
    consultados = instalar_viacep(monkeypatch)

    with pytest.raises(CepInvalido):
        preencher_por_cep(cep, tutor)

    assert consultados == [] and not ConsultaViaCep.objects.exists()


@pytest.mark.django_db
def test_cep_fora_das_faixas_nao_sai_nem_conta(tutor, client, monkeypatch):
    consultados = instalar_viacep(monkeypatch)

    assert preencher_por_cep(CEP_FORA, tutor).motivo == Motivo.FORA_DAS_FAIXAS
    client.post("/busca/regiao/", {"cep": CEP_FORA})

    assert consultados == [] and not ConsultaViaCep.objects.exists()


@pytest.mark.django_db
def test_viacep_que_falha_conta_porque_saiu(tutor, monkeypatch):
    """Timeout e erro saíram do nosso IP: contam para o teto."""
    from regioes.viacep import ViaCepIndisponivel

    instalar_viacep(monkeypatch, erro=ViaCepIndisponivel("fora"))

    preencher_por_cep(CEP_SA, tutor)

    assert ConsultaViaCep.objects.filter(cliente=tutor).count() == 1


def test_a_tabela_nao_guarda_o_cep():
    """§16.3 — só quem consultou e quando."""
    campos = {campo.name for campo in ConsultaViaCep._meta.get_fields()}

    assert campos == {"id", "uuid", "criado_em", "cliente"}
