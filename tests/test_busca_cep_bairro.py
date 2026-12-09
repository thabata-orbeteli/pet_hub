"""Visitante com CEP: a busca sabe o bairro (T-084, decisão de 08/12/2026).

O CEP digitado na busca sem conta resolve o bairro pelo serviço de CEP de `regioes`
(`preencher_por_cep`, o mesmo do endereço do tutor — T-062), e a sessão guarda o id
do bairro ao lado do da cidade. A busca usa esse bairro como usa o do endereço salvo
(`regiao_esta_em`): o Pet Móvel que atende só alguns bairros aparece se cobre e some
se não cobre, sem *"Atende alguns bairros de {cidade}"*; o taxi dog idem. Bairro não
reconhecido, cidade divergente ou ViaCEP fora do ar/teto: só a cidade, e a linha volta.

`docs/mocks/busca.html` quadro 19 · `docs/arch/modelagem-dados.md` §3.8.3, §3.8.7 ·
`docs/arch/seguranca-lgpd.md` §16.3 (o CEP nunca fica) · G106 (o teto do ViaCEP).
"""

import json
import logging

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache

from agendamentos.regiao_da_busca import CHAVE, CHAVE_BAIRRO
from contas.models import PerfilCliente
from fornecedores.models import AtendimentoRegiao, Fornecedor
from nucleo.parametros import REGISTRO, Parametro
from regioes import viacep
from regioes.models import ConsultaViaCep, Regiao, RegiaoFaixaCep
from tests.apoio_agenda import endereco_em
from tests.apoio_enderecos import instalar_viacep
from tests.apoio_catalogo import catalogo_minimo

BUSCA = "/busca/"
ESCOLHER_REGIAO = "/busca/regiao/"
# Faixa SINTÉTICA, como em `test_busca_sem_cadastro`: o ABC curado por migration
# tem as faixas reais.
CEP = "99990100"
CEP_DIGITADO = "99990-100"
LINHA = "Atende alguns bairros de Cidade Teste"

@pytest.fixture(autouse=True)
def _fornecedores_com_catalogo(duas_empresas):
    """T-069: a busca só mostra quem tem catálogo — ver `tests/apoio_catalogo.py`."""
    d = duas_empresas
    catalogo_minimo(d.fornecedor_a_fixo, d.fornecedor_a_movel, d.fornecedor_b_fixo, d.fornecedor_b_movel)



@pytest.fixture(autouse=True)
def _cache_limpo():
    """O aviso do teto é uma vez por janela, guardado no cache."""
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def cidade(duas_empresas, relogio):
    """A cidade de `duas_empresas` com faixa de CEP e dois bairros ativos, Centro e
    Vila. O A Móvel passa a atender só o Centro; o B Móvel segue com a cidade
    inteira (o controle). O A Fixo fica na cidade, com taxi dog só no Centro."""
    d = duas_empresas
    RegiaoFaixaCep.objects.create(regiao=d.regiao, cep_inicio=99000000, cep_fim=99999999)
    d.centro = Regiao.objects.create(nome="Centro", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=d.regiao)
    d.vila = Regiao.objects.create(nome="Vila", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=d.regiao)
    d.atendimento_a.delete()
    AtendimentoRegiao.objects.create(
        fornecedor=d.fornecedor_a_movel, regiao=d.centro, tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL
    )
    Fornecedor.objects.filter(pk=d.fornecedor_a_fixo.pk).update(
        endereco_regiao=d.regiao,
        taxi_dog_modo=Fornecedor.TaxiDogModo.COM_TAXA,
        taxi_dog_preco_centavos=4000,
        deslocamento_medio_minutos=20,
    )
    AtendimentoRegiao.objects.create(
        fornecedor=d.fornecedor_a_fixo, regiao=d.centro, tipo=AtendimentoRegiao.Tipo.TAXI_DOG
    )
    return d


def _viacep(monkeypatch, bairro="", **kwargs):
    return instalar_viacep(monkeypatch, bairro=bairro, cidade_viacep="Cidade Teste", **kwargs)


def _cep(client):
    return client.post(ESCOLHER_REGIAO, {"cep": CEP_DIGITADO})


def _html(client):
    resposta = client.get(BUSCA)
    assert resposta.status_code == 200
    return resposta.content.decode()


def _card(html, nome):
    inicio = html.index(f'data-fornecedor="{nome}"')
    fim = html.find('data-fornecedor="', inicio + 1)
    return html[inicio:] if fim == -1 else html[inicio:fim]


def _teto(monkeypatch, nome, valor):
    monkeypatch.setitem(REGISTRO, nome, Parametro(valor, REGISTRO[nome].secao, REGISTRO[nome].descricao))


# ─── O bairro reconhecido decide ───


@pytest.mark.django_db
def test_cep_de_bairro_coberto_mostra_o_movel_sem_a_linha_e_o_taxi_dog_busca(client, cidade, monkeypatch):
    _viacep(monkeypatch, bairro="Centro")

    _cep(client)
    html = _html(client)

    assert client.session[CHAVE] == cidade.regiao.pk
    assert client.session[CHAVE_BAIRRO] == cidade.centro.pk
    assert "A Móvel" in html and "B Móvel" in html
    assert LINHA not in html
    assert "Taxi dog · busca no seu bairro" in _card(html, "A Fixo")


@pytest.mark.django_db
def test_cep_de_bairro_fora_da_area_tira_o_movel_e_avisa_o_taxi_dog(client, cidade, monkeypatch):
    """O controle do anterior: o mesmo fixture, outro bairro da mesma cidade. O B
    Móvel, que declarou a cidade inteira, continua — quem some é só o A."""
    _viacep(monkeypatch, bairro="Vila")

    _cep(client)
    html = _html(client)

    assert client.session[CHAVE_BAIRRO] == cidade.vila.pk
    assert "A Móvel" not in html and "B Móvel" in html
    assert LINHA not in html
    assert "Taxi dog fora do seu bairro" in _card(html, "A Fixo")


@pytest.mark.django_db
def test_o_bairro_casa_pelo_nome_sem_acento_nem_caixa(client, cidade, monkeypatch):
    """O casamento é o de `regioes.bairros.casar_bairro` — o mesmo do endereço."""
    _viacep(monkeypatch, bairro="CENTRO")

    _cep(client)

    assert client.session[CHAVE_BAIRRO] == cidade.centro.pk


# ─── Sem bairro: só a cidade, e a linha volta ───


@pytest.mark.django_db
@pytest.mark.parametrize(
    "viacep_diz",
    [
        {"bairro": "Bairro Que Não Existe"},
        {"bairro": ""},
        {"bairro": "Centro", "cidade_viacep": "Outra Cidade"},  # divergente (G20)
        {"erro": viacep.ViaCepIndisponivel("fora do ar")},
    ],
    ids=["nao-reconhecido", "vazio", "cidade-divergente", "viacep-fora-do-ar"],
)
def test_sem_bairro_reconhecido_segue_so_com_a_cidade_e_a_linha_volta(
    client, cidade, monkeypatch, viacep_diz, caplog
):
    instalar_viacep(monkeypatch, **{"cidade_viacep": "Cidade Teste", **viacep_diz})

    with caplog.at_level(logging.DEBUG):
        _cep(client)
    html = _html(client)

    assert "99990" not in caplog.text  # nenhum ramo loga o CEP (§16.3)

    assert client.session[CHAVE] == cidade.regiao.pk
    assert CHAVE_BAIRRO not in client.session
    assert "A Móvel" in html and LINHA in _card(html, "A Móvel")
    assert LINHA not in _card(html, "B Móvel")
    card_fixo = _card(html, "A Fixo")
    assert "busca no seu bairro" not in card_fixo and "fora do seu bairro" not in card_fixo


@pytest.mark.django_db
def test_viacep_fora_do_ar_nao_e_silencioso(client, cidade, monkeypatch, caplog):
    """§4.23: a busca segue só com a cidade, mas a queda vira `logger.error`."""
    _viacep(monkeypatch, erro=viacep.ViaCepIndisponivel("timeout"))

    with caplog.at_level(logging.WARNING):
        _cep(client)

    alarmes = [r for r in caplog.records if r.levelno >= logging.ERROR and "ViaCEP indisponível" in r.getMessage()]
    assert len(alarmes) == 1


@pytest.mark.django_db
def test_cidade_divergente_alarma_uma_vez_por_janela(client, cidade, monkeypatch, caplog):
    """A porta anônima passa pelo ramo da divergência (G20): o POST repetido não
    repete o evento — mesma regra do aviso do teto."""
    instalar_viacep(monkeypatch, bairro="Centro", cidade_viacep="Outra Cidade")

    with caplog.at_level(logging.ERROR, logger="regioes.cep"):
        for _ in range(3):
            _cep(client)

    assert caplog.text.count("A cidade do ViaCEP não é a da nossa faixa") == 1
    assert CHAVE_BAIRRO not in client.session


@pytest.mark.django_db
def test_faixa_de_bairro_decide_o_bairro_mesmo_com_o_viacep_fora_do_ar(client, cidade, monkeypatch):
    """A faixa curada à mão que aponta para o bairro (§3.8.1) decide sozinha — a
    mesma regra do endereço do tutor (`preencher_por_cep`)."""
    RegiaoFaixaCep.objects.create(regiao=cidade.vila, cep_inicio=int(CEP), cep_fim=int(CEP))
    RegiaoFaixaCep.objects.filter(regiao=cidade.regiao).update(cep_inicio=99000000, cep_fim=int(CEP) - 1)
    _viacep(monkeypatch, erro=viacep.ViaCepIndisponivel("timeout"))

    _cep(client)
    html = _html(client)

    assert client.session[CHAVE] == cidade.regiao.pk
    assert client.session[CHAVE_BAIRRO] == cidade.vila.pk
    assert "A Móvel" not in html and "B Móvel" in html


@pytest.mark.django_db
def test_um_cep_sem_bairro_apaga_o_bairro_de_antes(client, cidade, monkeypatch):
    """A escolha anterior era a Vila; o CEP novo cai com o ViaCEP fora do ar. O
    bairro velho não pode ficar decidindo a busca de um CEP que não o confirma."""
    _viacep(monkeypatch, bairro="Vila")
    _cep(client)
    assert client.session[CHAVE_BAIRRO] == cidade.vila.pk

    _viacep(monkeypatch, erro=viacep.ViaCepIndisponivel("timeout"))
    _cep(client)

    assert CHAVE_BAIRRO not in client.session
    assert LINHA in _card(_html(client), "A Móvel")


@pytest.mark.django_db
def test_cep_que_o_viacep_nao_conhece_nao_mexe_na_escolha_anterior(client, cidade, monkeypatch):
    """"Não encontramos esse CEP" não troca nada: a cidade e o bairro de antes ficam."""
    _viacep(monkeypatch, bairro="Centro")
    _cep(client)

    _viacep(monkeypatch, inexistente=True)
    resposta = client.post(ESCOLHER_REGIAO, {"cep": CEP_DIGITADO}, follow=True)

    assert "Não encontramos esse CEP" in resposta.content.decode()
    assert client.session[CHAVE_BAIRRO] == cidade.centro.pk


# ─── Trocar de cidade limpa o bairro ───


@pytest.mark.django_db
def test_o_botao_de_cidade_limpa_o_bairro(client, cidade, monkeypatch):
    outra = Regiao.objects.create(nome="Outra Cidade", uf="SP", tipo=Regiao.Tipo.CIDADE)
    _viacep(monkeypatch, bairro="Centro")
    _cep(client)

    client.post(ESCOLHER_REGIAO, {"cidade": str(outra.uuid)})

    assert client.session[CHAVE] == outra.pk
    assert CHAVE_BAIRRO not in client.session


@pytest.mark.django_db
def test_cep_de_outra_cidade_sem_bairro_reconhecido_limpa_o_bairro(client, cidade, monkeypatch):
    outra = Regiao.objects.create(nome="Outra Cidade", uf="SP", tipo=Regiao.Tipo.CIDADE)
    RegiaoFaixaCep.objects.create(regiao=outra, cep_inicio=88000000, cep_fim=88999999)
    _viacep(monkeypatch, bairro="Centro")
    _cep(client)

    instalar_viacep(monkeypatch, bairro="Centro", cidade_viacep="Outra Cidade")  # "Centro" só existe na Cidade Teste
    client.post(ESCOLHER_REGIAO, {"cep": "88880-100"})

    assert client.session[CHAVE] == outra.pk
    assert CHAVE_BAIRRO not in client.session


@pytest.mark.django_db
def test_voltar_a_mesma_cidade_pelo_botao_tambem_limpa_o_bairro(client, cidade, monkeypatch):
    """O botão diz só a cidade: a busca volta a ser a do visitante sem CEP."""
    _viacep(monkeypatch, bairro="Vila")
    _cep(client)

    client.post(ESCOLHER_REGIAO, {"cidade": str(cidade.regiao.uuid)})
    html = _html(client)

    assert CHAVE_BAIRRO not in client.session
    assert "A Móvel" in html and LINHA in _card(html, "A Móvel")


@pytest.mark.django_db
def test_bairro_desativado_depois_da_escolha_e_esquecido(client, cidade, monkeypatch):
    _viacep(monkeypatch, bairro="Vila")
    _cep(client)
    Regiao.objects.filter(pk=cidade.vila.pk).update(ativa=False)

    html = _html(client)

    assert CHAVE_BAIRRO not in client.session
    assert "A Móvel" in html and LINHA in _card(html, "A Móvel")


@pytest.mark.django_db
def test_bairro_de_outra_cidade_na_sessao_nao_vale(client, cidade):
    """Só o bairro filho da cidade da busca conta: um id de outra cidade (sessão
    adulterada, ou a cidade que mudou por outro caminho) é esquecido."""
    outra = Regiao.objects.create(nome="Outra Cidade", uf="SP", tipo=Regiao.Tipo.CIDADE)
    de_fora = Regiao.objects.create(nome="Vila", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=outra)
    sessao = client.session
    sessao[CHAVE] = cidade.regiao.pk
    sessao[CHAVE_BAIRRO] = de_fora.pk
    sessao.save()

    html = _html(client)

    assert CHAVE_BAIRRO not in client.session
    assert "A Móvel" in html and LINHA in _card(html, "A Móvel")


# ─── O teto do ViaCEP (G106) e o CEP que não fica ───


@pytest.mark.django_db
def test_a_consulta_do_bairro_conta_no_teto_sem_tutor(client, cidade, monkeypatch):
    consultados = _viacep(monkeypatch, bairro="Centro")

    _cep(client)

    assert consultados == [CEP]
    assert list(ConsultaViaCep.objects.values_list("cliente", flat=True)) == [None]


@pytest.mark.django_db
def test_um_abaixo_do_teto_a_consulta_ainda_sai_e_o_bairro_vale(client, cidade, monkeypatch):
    """O controle do próximo: a fronteira do teto, para um `>=` trocado por `>`."""
    _teto(monkeypatch, "VIACEP_CONSULTAS_POR_HORA", 2)
    ConsultaViaCep.objects.create()
    consultados = _viacep(monkeypatch, bairro="Centro")

    _cep(client)

    assert consultados == [CEP]
    assert client.session[CHAVE_BAIRRO] == cidade.centro.pk


@pytest.mark.django_db
def test_acima_do_teto_a_consulta_nao_sai_e_a_busca_segue_so_com_a_cidade(client, cidade, monkeypatch):
    _teto(monkeypatch, "VIACEP_CONSULTAS_POR_HORA", 2)
    ConsultaViaCep.objects.bulk_create([ConsultaViaCep(), ConsultaViaCep()])
    consultados = _viacep(monkeypatch, bairro="Centro")

    _cep(client)

    assert consultados == []
    assert client.session[CHAVE] == cidade.regiao.pk and CHAVE_BAIRRO not in client.session
    assert LINHA in _card(_html(client), "A Móvel")


@pytest.mark.django_db
def test_o_cep_nao_fica_na_sessao_so_os_ids(client, cidade, monkeypatch):
    _viacep(monkeypatch, bairro="Centro")

    _cep(client)

    sessao = json.dumps(dict(client.session.items()), default=str)
    assert "99990" not in sessao
    assert client.session[CHAVE_BAIRRO] == cidade.centro.pk


# ─── O tutor logado ───


@pytest.mark.django_db
def test_tutor_com_endereco_na_cidade_continua_pelo_endereco(client, cidade, monkeypatch):
    """O endereço salvo na cidade é o que vai ao carrinho: ele decide o bairro, não o
    CEP digitado na busca. Aqui o endereço é na Vila e o CEP diz Centro — o A Móvel
    não aparece."""
    user = get_user_model().objects.create_user(username="tutor_cep_bairro")
    perfil = PerfilCliente.objects.create(user=user, telefone="11977770084")
    endereco_em(perfil, cidade.vila, padrao=True, apelido="Casa")
    client.force_login(user)
    _viacep(monkeypatch, bairro="Centro")

    _cep(client)
    html = _html(client)

    assert "A Móvel" not in html and "B Móvel" in html


@pytest.mark.django_db
def test_tutor_sem_endereco_na_cidade_usa_o_bairro_do_cep(client, cidade, monkeypatch):
    user = get_user_model().objects.create_user(username="tutor_sem_endereco")
    PerfilCliente.objects.create(user=user, telefone="11977770085")
    client.force_login(user)
    _viacep(monkeypatch, bairro="Vila")

    _cep(client)
    html = _html(client)

    assert "A Móvel" not in html and "B Móvel" in html and LINHA not in html
