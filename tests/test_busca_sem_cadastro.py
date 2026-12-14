"""Busca sem cadastro (decidida em 14/11/2026, §3.8.7) — o visitante busca pet
shops sem conta; pet e login só são exigidos no agendamento.

A região vem de dois lugares: botões com as cidades curadas e ativas, ou o CEP
digitado — a nossa faixa (`RegiaoFaixaCep`) decide, e só o CEP que ela cobre vai
ao ViaCEP, pelo servidor, para confirmar que existe.

⚠️ **A escolha é POST, nunca GET.** `/busca/regiao/` é a única porta que grava a
região na sessão: um GET que escrevesse seria seguido por robô e embutível numa
página de terceiros, e numa cidade sem pet shop gravaria `BuscaSemResultado`.

⚠️ **O CEP é o dado mais sensível que o visitante digita** (§16.3): vai no CORPO
de um POST, nunca na URL (o log de acesso do Render grava a URL), e não é gravado
nem logado em lugar nenhum — nem na sessão, nem nos cookies, nem na
`BuscaSemResultado`, nem no log. Os testes de CEP provam a AUSÊNCIA, em todos os
ramos, não só a presença da região no caminho feliz."""

import datetime
import http.client
import json
import logging
import re
import urllib.error
import uuid

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from agendamentos.models import BuscaSemResultado
from agendamentos.regiao_da_busca import CHAVE
from contas.models import PerfilCliente
from fornecedores.models import Fornecedor
from pets.models import Raca
from pets.services import criar_pet
from regioes import viacep
from regioes.models import Regiao, RegiaoFaixaCep
from tests.apoio_agenda import endereco_em
from tests.apoio_catalogo import catalogo_minimo

_ABRIDOR_REAL = viacep._ABRIDOR  # antes de o fixture autouse trocá-lo por um que recusa a rede

BUSCA = "/busca/"
ESCOLHER_REGIAO = "/busca/regiao/"

# Faixa SINTÉTICA: o banco de teste já traz o ABC curado por migration, e um CEP
# real (09010-100, Santo André) cairia na faixa de lá, não na do fixture.
CEP_ATENDIDO = "99990100"
CEP_ATENDIDO_DIGITADO = "99990-100"  # como a pessoa digita: com hífen
CEP_SEM_REGIAO = "01001000"

@pytest.fixture(autouse=True)
def _fornecedores_com_catalogo(duas_empresas):
    """T-069: a busca só mostra quem tem catálogo — ver `tests/apoio_catalogo.py`."""
    d = duas_empresas
    catalogo_minimo(d.fornecedor_a_fixo, d.fornecedor_a_movel, d.fornecedor_b_fixo, d.fornecedor_b_movel)



@pytest.fixture
def cidade(duas_empresas):
    """A cidade de `duas_empresas`, com faixa de CEP e o fixo da empresa A
    dentro dela — o fixture de base só põe os móveis (`AtendimentoRegiao`), e o
    fixo entra pela região do endereço (§3.8.8). O fixo da empresa B fica FORA
    de propósito: é o controle negativo da região."""
    d = duas_empresas
    RegiaoFaixaCep.objects.create(regiao=d.regiao, cep_inicio=99000000, cep_fim=99999999)
    Fornecedor.objects.filter(pk=d.fornecedor_a_fixo.pk).update(endereco_regiao=d.regiao)
    return d


class _SemRede:
    def open(self, *_args, **_kwargs):
        raise AssertionError("Teste tentou falar com o ViaCEP de verdade.")


@pytest.fixture(autouse=True)
def _nenhum_teste_fala_com_a_rede(monkeypatch):
    """Rede de segurança: um teste novo que esquecer de simular o ViaCEP quebra
    em vez de sair para a internet (e levar um CEP junto)."""
    monkeypatch.setattr(viacep, "_ABRIDOR", _SemRede())


@pytest.fixture
def viacep_responde(monkeypatch):
    """Simula `consultar_cep` na borda da view. Devolve a lista de CEPs que o
    servidor tentou consultar — o que prova quem foi, ou não foi, ao terceiro."""

    def configurar(resultado):
        chamadas = []

        def falso(cep):
            chamadas.append(cep)
            if isinstance(resultado, Exception):
                raise resultado
            return resultado

        monkeypatch.setattr("regioes.cep.consultar_cep", falso)
        return chamadas

    return configurar


def _dados(cep=CEP_ATENDIDO):
    return viacep.DadosCep(cep=cep, logradouro="Rua X", bairro="", cidade="Cidade Teste", uf="SP")


def _html(resposta):
    return resposta.content.decode()


def _escolher(client, regiao):
    """O botão da cidade: um POST com o uuid público."""
    return client.post(ESCOLHER_REGIAO, {"cidade": str(regiao.uuid)})


def _tutor(username="tutor_busca", senha="senha-de-teste-1"):
    user = get_user_model().objects.create_user(username=username, password=senha)
    perfil = PerfilCliente.objects.create(user=user, telefone="11955554444")
    return user, senha, perfil


def _pet(perfil, nome="Rex"):
    return criar_pet(
        cliente=perfil,
        nome=nome,
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2020, 1, 1),
    )


def _nada_do_cep_ficou(client, resposta, *pedacos):
    """O CEP não está na URL de nenhum redirecionamento, no HTML, na sessão nem
    nos cookies (a `messages` pode cair em cookie)."""
    urls = [url for url, _status in getattr(resposta, "redirect_chain", [])]
    sessao = json.dumps(dict(client.session.items()), default=str)
    cookies = " ".join(str(morsel.value) for morsel in client.cookies.values())
    onde = {"url": " ".join(urls), "html": _html(resposta), "sessão": sessao, "cookies": cookies}
    for pedaco in pedacos:
        for lugar, texto in onde.items():
            assert pedaco not in texto, f"{pedaco!r} apareceu em {lugar}"


# ─── O visitante busca sem conta ───


@pytest.mark.django_db
def test_visitante_abre_a_busca_sem_login(client, cidade):
    assert client.get(BUSCA).status_code == 200


@pytest.mark.django_db
def test_sem_regiao_a_busca_mostra_so_a_escolha_de_onde(client, cidade):
    html = _html(client.get(BUSCA))

    assert "A Móvel" not in html and "A Fixo" not in html
    assert 'name="cep"' in html and "Escolha a cidade" in html
    assert "Cidade Teste" in html  # o botão da cidade


@pytest.mark.django_db
def test_botoes_so_com_cidades_curadas_e_ativas_e_pelo_uuid(client, cidade):
    Regiao.objects.create(nome="Cidade Apagada", uf="SP", tipo=Regiao.Tipo.CIDADE, ativa=False)
    Regiao.objects.create(nome="Bairro Qualquer", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=cidade.regiao)

    html = _html(client.get(BUSCA))

    assert f'value="{cidade.regiao.uuid}"' in html
    assert "Cidade Apagada" not in html and "Bairro Qualquer" not in html
    # a PK sequencial de uma região não vai a anônimo (§4.2)
    assert f'value="{cidade.regiao.pk}"' not in html and "?cidade=" not in html


@pytest.mark.django_db
def test_visitante_escolhe_pelo_botao_e_ve_fixo_e_movel_da_regiao(client, cidade):
    resposta = _escolher(client, cidade.regiao)

    assert resposta.status_code == 302 and resposta.url == BUSCA
    html = _html(client.get(BUSCA))
    assert "A Fixo" in html and "A Móvel" in html and "B Móvel" in html
    assert "B Fixo" not in html  # controle negativo: o fixo de fora da cidade não entra
    assert "vai até você" in html  # só o móvel leva o selo
    assert "R$" not in html  # sem pet, sem preço (§4.18)


@pytest.mark.django_db
def test_get_com_cidade_na_url_nao_escolhe_nem_escreve_nada(client, cidade):
    """Escolher a cidade é POST. Um GET que gravasse sessão (e `BuscaSemResultado`
    numa cidade sem pet shop) seria seguido por robô e embutível por terceiros."""
    vazia = Regiao.objects.create(nome="Cidade Vazia", uf="SP", tipo=Regiao.Tipo.CIDADE)

    for valor in (vazia.uuid, vazia.pk):
        html = _html(client.get(BUSCA, {"cidade": valor}))
        assert "Escolha a cidade" in html and "Nenhum pet shop" not in html

    assert CHAVE not in client.session
    assert not BuscaSemResultado.objects.exists()


@pytest.mark.django_db
def test_escolha_de_cidade_hostil_nao_quebra_e_mantem_a_regiao_guardada(client, cidade):
    inativa = Regiao.objects.create(nome="Cidade Apagada", uf="SP", tipo=Regiao.Tipo.CIDADE, ativa=False)
    bairro = Regiao.objects.create(nome="Bairro Curado", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=cidade.regiao)
    _escolher(client, cidade.regiao)

    hostis = [
        "", "abc", "999999", "99999999999", "٣", "-1", cidade.regiao.pk, str(uuid.uuid4()),
        str(inativa.uuid), str(bairro.uuid),
    ]  # fmt: skip
    for valor in hostis:
        resposta = client.post(ESCOLHER_REGIAO, {"cidade": valor}, follow=True)
        assert resposta.status_code == 200
        assert "Essa cidade não está disponível" in _html(resposta)
        assert "A Móvel" in _html(resposta)  # a escolha anterior continua valendo

    assert client.session[CHAVE] == cidade.regiao.pk
    assert not BuscaSemResultado.objects.exists()


@pytest.mark.django_db
def test_a_escolha_vive_na_sessao_e_pode_ser_trocada(client, cidade):
    outra = Regiao.objects.create(nome="Outra Cidade", uf="SP", tipo=Regiao.Tipo.CIDADE)

    _escolher(client, cidade.regiao)
    assert "A Móvel" in _html(client.get(BUSCA))  # sem parâmetro algum: a sessão lembra

    _escolher(client, outra)
    assert "A Móvel" not in _html(client.get(BUSCA))  # a troca também ficou


@pytest.mark.django_db
def test_cidade_desativada_depois_de_escolhida_e_esquecida_sem_gravar_busca_vazia(client, cidade):
    _escolher(client, cidade.regiao)
    Regiao.objects.filter(pk=cidade.regiao.pk).update(ativa=False)

    html = _html(client.get(BUSCA))

    assert "Escolha a cidade" in html and "Nenhum pet shop" not in html
    assert CHAVE not in client.session
    assert not BuscaSemResultado.objects.exists()


@pytest.mark.django_db
def test_visitante_nao_tem_filtro_de_pet_e_pet_e_endereco_de_tutor_sao_ignorados(client, cidade):
    """O risco real: `?pet=` de um pet que EXISTE e é de outra pessoa. Para o
    visitante o parâmetro é ignorado — nem filtro, nem preço, nem o nome (§16.1)."""
    _user, _senha, perfil = _tutor()
    pet = _pet(perfil, nome="Rex Secreto")
    endereco = endereco_em(perfil, cidade.regiao, logradouro="Rua Secreta")
    _escolher(client, cidade.regiao)

    resposta = client.get(BUSCA, {"pet": pet.uuid, "endereco": endereco.uuid, "servico": "1"})

    assert resposta.status_code == 200
    html = _html(resposta)
    assert 'name="pet"' not in html and "Rex Secreto" not in html and "Rua Secreta" not in html
    assert "A Móvel" in html and "R$" not in html


@pytest.mark.django_db
def test_tutor_logado_continua_com_o_filtro_de_pet(client, cidade):
    user, _senha, perfil = _tutor()
    _pet(perfil)
    client.force_login(user)
    _escolher(client, cidade.regiao)

    html = _html(client.get(BUSCA))

    assert 'name="pet"' in html and "Rex" in html
    assert "A Móvel" in html


# ─── Por CEP: no corpo do POST, nunca na URL ───


@pytest.mark.django_db
def test_cep_digitado_resolve_a_regiao_e_redireciona_para_a_busca_limpa(client, cidade, viacep_responde):
    viacep_responde(_dados())

    resposta = client.post(ESCOLHER_REGIAO, {"cep": CEP_ATENDIDO_DIGITADO})

    assert resposta.status_code == 302
    assert resposta.url == BUSCA  # exatamente: nem querystring, nem fragmento
    html = _html(client.get(resposta.url))
    assert "A Fixo" in html and "A Móvel" in html


@pytest.mark.django_db
def test_o_cep_chega_normalizado_ao_viacep(client, cidade, viacep_responde):
    chamadas = viacep_responde(_dados())

    client.post(ESCOLHER_REGIAO, {"cep": CEP_ATENDIDO_DIGITADO})

    assert chamadas == [CEP_ATENDIDO]


@pytest.mark.django_db
def test_get_com_cep_na_url_e_ignorado_e_nao_e_ecoado(client, cidade, viacep_responde):
    chamadas = viacep_responde(_dados())

    resposta = client.get(BUSCA, {"cep": CEP_ATENDIDO})

    assert resposta.status_code == 200
    assert chamadas == []  # CEP na URL nunca é consultado
    assert "A Móvel" not in _html(resposta) and CEP_ATENDIDO not in _html(resposta)


@pytest.mark.django_db
def test_escolher_regiao_so_aceita_post(client, cidade):
    assert client.get(ESCOLHER_REGIAO).status_code == 405


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("ramo", "digitado", "pedacos"),
    [
        ("coberto", CEP_ATENDIDO_DIGITADO, (CEP_ATENDIDO, "99990-100", "99990")),
        ("fora da faixa", "01001-000", ("01001000", "01001-000", "01001")),
        ("malformado", "99991-23", ("99991", "9999123")),
    ],
)
def test_o_cep_nao_fica_em_url_html_sessao_nem_cookie_em_nenhum_ramo(
    client, cidade, viacep_responde, ramo, digitado, pedacos
):
    viacep_responde(_dados())

    resposta = client.post(ESCOLHER_REGIAO, {"cep": digitado}, follow=True)
    _nada_do_cep_ficou(client, resposta, *pedacos)  # na URL de cada redirecionamento e na página da mensagem
    _nada_do_cep_ficou(client, client.get(BUSCA), *pedacos)  # e na seguinte, com a mensagem já consumida


@pytest.mark.django_db
def test_o_cep_nao_fica_na_resposta_do_proprio_post(client, cidade, viacep_responde):
    viacep_responde(None)

    resposta = client.post(ESCOLHER_REGIAO, {"cep": CEP_ATENDIDO_DIGITADO}, follow=True)

    _nada_do_cep_ficou(client, resposta, CEP_ATENDIDO, "99990-100")


@pytest.mark.django_db
def test_nada_e_logado_com_o_cep_nem_quando_o_viacep_cai(client, cidade, viacep_responde, caplog):
    chamadas = viacep_responde(viacep.ViaCepIndisponivel("fora do ar"))
    with caplog.at_level(logging.DEBUG):
        client.post(ESCOLHER_REGIAO, {"cep": CEP_ATENDIDO_DIGITADO})
        client.post(ESCOLHER_REGIAO, {"cep": "123"})
        client.post(ESCOLHER_REGIAO, {"cep": "01001-000"})

    assert chamadas == [CEP_ATENDIDO]  # o controle: o ramo que falha FOI exercitado
    for pedaco in ("99990", "01001"):
        assert pedaco not in caplog.text


@pytest.mark.django_db
@pytest.mark.parametrize(
    "digitado", ["", "123", "abcdefgh", "090101000", "0901010", "٩٩٩٩٠١٠٠", "９９９９０１００", "99990 10"]
)
def test_cep_malformado_nem_chega_ao_viacep(client, cidade, viacep_responde, digitado):
    """Inclui dígito de outro alfabeto: o regex `\\d` o aceitaria, e o CEP vai
    numa URL do ViaCEP — onde um não-ASCII viraria `UnicodeEncodeError` (500)."""
    chamadas = viacep_responde(_dados())

    resposta = client.post(ESCOLHER_REGIAO, {"cep": digitado}, follow=True)

    assert chamadas == []
    assert resposta.status_code == 200 and "CEP com 8 números" in _html(resposta)


@pytest.mark.django_db
def test_cep_que_a_nossa_faixa_nao_cobre_nem_sai_para_o_viacep(client, cidade, viacep_responde):
    """Menos dado de visitante fora do servidor (§16), menos chamada externa
    por POST anônimo (G52): o que não atendemos nem é perguntado ao terceiro."""
    chamadas = viacep_responde(_dados(CEP_SEM_REGIAO))

    resposta = client.post(ESCOLHER_REGIAO, {"cep": CEP_SEM_REGIAO}, follow=True)

    assert chamadas == []
    assert "Ainda não atendemos aqui" in _html(resposta) and "A Móvel" not in _html(resposta)


@pytest.mark.django_db
def test_cep_coberto_que_o_viacep_nao_conhece_diz_isso_e_nao_muda_a_regiao(client, cidade, viacep_responde):
    chamadas = viacep_responde(None)
    _escolher(client, cidade.regiao)

    resposta = client.post(ESCOLHER_REGIAO, {"cep": CEP_ATENDIDO}, follow=True)

    assert chamadas == [CEP_ATENDIDO]
    assert "Não encontramos esse CEP" in _html(resposta)
    assert "A Móvel" in _html(resposta)  # a escolha anterior continua valendo


@pytest.mark.django_db
def test_viacep_fora_do_ar_nao_derruba_a_busca_e_o_alarme_dispara(client, cidade, viacep_responde, caplog):
    """A faixa é nossa: o CEP que ela cobre não depende do terceiro. Mas a queda
    não pode ser silenciosa (§4.23) — é `logger.error`, que vira evento no Sentry."""
    viacep_responde(viacep.ViaCepIndisponivel("timeout"))

    with caplog.at_level(logging.WARNING):
        resposta = client.post(ESCOLHER_REGIAO, {"cep": CEP_ATENDIDO_DIGITADO}, follow=True)

    html = _html(resposta)
    assert "A Móvel" in html and "A Fixo" in html
    alarmes = [r for r in caplog.records if r.levelno >= logging.ERROR and "ViaCEP" in r.getMessage()]
    assert len(alarmes) == 1


# ─── CEP fora das cidades atendidas ───


@pytest.mark.django_db
def test_cep_fora_das_cidades_atendidas_nao_quebra_sem_regiao_para_registrar(client, cidade, viacep_responde):
    """Sem `Regiao` não há o que gravar: `BuscaSemResultado.regiao` é NOT NULL
    (§8.20) e ninguém decidiu mudar isso — ver `docs/status.md`."""
    viacep_responde(_dados(CEP_SEM_REGIAO))

    client.post(ESCOLHER_REGIAO, {"cep": CEP_SEM_REGIAO})

    assert not BuscaSemResultado.objects.exists()


@pytest.mark.django_db
def test_cidade_atendida_sem_pet_shop_grava_busca_sem_resultado_so_com_a_regiao(client, duas_empresas, viacep_responde):
    """A cidade é curada e ativa, mas nenhum fornecedor a cobre: lista vazia, e a
    linha de `BuscaSemResultado` leva a REGIÃO — nunca o CEP (§3.8.8)."""
    vazia = Regiao.objects.create(nome="Cidade Vazia", uf="SP", tipo=Regiao.Tipo.CIDADE)
    RegiaoFaixaCep.objects.create(regiao=vazia, cep_inicio=1000000, cep_fim=1999999)
    viacep_responde(_dados(CEP_SEM_REGIAO))

    resposta = client.post(ESCOLHER_REGIAO, {"cep": CEP_SEM_REGIAO}, follow=True)

    assert "Nenhum pet shop atende Cidade Vazia" in _html(resposta)
    linha = BuscaSemResultado.objects.get()
    assert linha.regiao == vazia
    assert (linha.especie, linha.porte, linha.pelagem, linha.servicos) == (None, None, None, [])
    campos = {campo.name for campo in BuscaSemResultado._meta.get_fields()}
    assert not any("cep" in nome for nome in campos)  # a tabela não tem onde guardar CEP


@pytest.mark.django_db
def test_faixa_que_aponta_para_bairro_busca_pela_cidade_pai(client, cidade, viacep_responde):
    bairro = Regiao.objects.create(nome="Bairro Curado", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=cidade.regiao)
    RegiaoFaixaCep.objects.create(regiao=bairro, cep_inicio=8000000, cep_fim=8000999)
    viacep_responde(_dados("08000500"))

    resposta = client.post(ESCOLHER_REGIAO, {"cep": "08000500"}, follow=True)

    assert "A Móvel" in _html(resposta)


@pytest.mark.django_db
def test_faixa_de_cidade_inativa_ou_de_bairro_sem_pai_ativo_nao_atende(client, cidade, viacep_responde):
    inativa = Regiao.objects.create(nome="Cidade Apagada", uf="SP", tipo=Regiao.Tipo.CIDADE, ativa=False)
    RegiaoFaixaCep.objects.create(regiao=inativa, cep_inicio=7000000, cep_fim=7000999)
    bairro_orfao = Regiao.objects.create(nome="Bairro Órfão", uf="SP", tipo=Regiao.Tipo.BAIRRO)
    RegiaoFaixaCep.objects.create(regiao=bairro_orfao, cep_inicio=7100000, cep_fim=7100999)
    bairro_de_inativa = Regiao.objects.create(nome="Bairro Filho", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=inativa)
    RegiaoFaixaCep.objects.create(regiao=bairro_de_inativa, cep_inicio=7200000, cep_fim=7200999)
    chamadas = viacep_responde(_dados())

    for cep in ("07000500", "07100500", "07200500"):
        resposta = client.post(ESCOLHER_REGIAO, {"cep": cep}, follow=True)
        assert "Ainda não atendemos aqui" in _html(resposta)

    assert chamadas == [] and CHAVE not in client.session


# ─── O formulário: a fiação que os POSTs diretos não exercitam ───


@pytest.mark.django_db
def test_o_formulario_do_cep_e_post_para_a_rota_certa_com_csrf(client, cidade):
    html = _html(client.get(BUSCA))

    antes_do_campo = html[: html.index('name="cep"')]
    formulario = antes_do_campo[antes_do_campo.rindex("<form") :]
    assert 'method="post"' in formulario and 'action="/busca/regiao/"' in formulario
    assert "csrfmiddlewaretoken" in formulario  # o CEP nunca iria numa querystring
    assert 'method="get"' not in formulario


@pytest.mark.django_db
def test_os_botoes_de_cidade_tambem_sao_post_com_csrf(client, cidade):
    html = _html(client.get(BUSCA))

    antes_do_botao = html[: html.index('name="cidade"')]
    formulario = antes_do_botao[antes_do_botao.rindex("<form") :]
    assert 'method="post"' in formulario and "csrfmiddlewaretoken" in formulario


@pytest.mark.django_db
def test_post_anonimo_sem_token_csrf_e_recusado_e_com_token_funciona(cidade, viacep_responde):
    viacep_responde(_dados())
    exigente = Client(enforce_csrf_checks=True)

    assert exigente.post(ESCOLHER_REGIAO, {"cep": CEP_ATENDIDO}).status_code == 403

    pagina = exigente.get(BUSCA).content.decode()
    token = pagina.split('name="csrfmiddlewaretoken" value="')[1].split('"')[0]
    resposta = exigente.post(ESCOLHER_REGIAO, {"cep": CEP_ATENDIDO, "csrfmiddlewaretoken": token})
    assert resposta.status_code == 302 and resposta.url == BUSCA


# ─── Agendar exige conta: login e volta ───


def _rotas_do_agendamento(fornecedor):
    base = f"/fornecedores/{fornecedor.uuid}"
    return [
        ("get", f"{base}/carrinho/"),
        ("post", f"{base}/carrinho/pets/"),
        ("post", f"{base}/carrinho/pets/{uuid.uuid4()}/"),
        ("post", f"{base}/carrinho/pets/{uuid.uuid4()}/remover/"),
        ("post", f"{base}/carrinho/ida-e-volta/"),
        ("get", f"{base}/horario/"),
        ("post", f"{base}/horario/"),
        ("get", f"{base}/confirmar/"),
    ]


@pytest.mark.django_db
def test_todo_passo_do_agendamento_manda_o_anonimo_para_o_login_com_volta(client, cidade):
    """A busca soltou o portão da LISTA; o resto continua fechado. Sem
    `exige_cliente` o anônimo viraria 500 em `PerfilCliente.objects.get`."""
    for metodo, rota in _rotas_do_agendamento(cidade.fornecedor_a_movel):
        resposta = getattr(client, metodo)(rota)
        assert resposta.status_code == 302, rota
        assert resposta.url == f"/entrar/?next={rota}", rota


@pytest.mark.django_db
def test_depois_do_login_volta_ao_carrinho_com_a_regiao_da_busca_preservada(client, cidade):
    user, senha, _perfil = _tutor()
    _escolher(client, cidade.regiao)
    carrinho = f"/fornecedores/{cidade.fornecedor_a_movel.uuid}/carrinho/"

    resposta = client.post("/entrar/", {"username": user.username, "password": senha, "next": carrinho})

    assert resposta.status_code == 302 and resposta.url == carrinho
    assert client.get(carrinho).status_code == 200
    assert "A Móvel" in _html(client.get(BUSCA))  # a busca não se perdeu no login


@pytest.mark.django_db
def test_o_card_do_visitante_leva_ao_carrinho_pelo_uuid_e_nao_expoe_a_pk(client, cidade):
    """A PK sequencial do fornecedor não vai a HTML de anônimo (§4.2, §3.8.7):
    o link do card usa o `uuid` público, como os botões de cidade."""
    _escolher(client, cidade.regiao)

    html = _html(client.get(BUSCA))

    assert f"/fornecedores/{cidade.fornecedor_a_movel.uuid}/carrinho/" in html  # controle: o card está lá
    assert f"/fornecedores/{cidade.fornecedor_a_movel.pk}/" not in html
    caminhos = re.findall(r"/fornecedores/([^/\"?]+)/", html)
    assert caminhos and all(_e_uuid(c) for c in caminhos), caminhos
    card = html[html.index('data-fornecedor="A Móvel"') :]
    card = card[: card.index("</li>")]
    assert f'="{cidade.fornecedor_a_movel.pk}"' not in card  # nem em atributo (data-*, value, hx-vals)


def _e_uuid(valor):
    try:
        uuid.UUID(valor)
    except ValueError:
        return False
    return True


# ─── O cliente do ViaCEP ───


class _Resposta:
    def __init__(self, corpo):
        self._corpo = corpo

    def read(self, *_):
        return self._corpo

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class _Abridor:
    def __init__(self, corpo=b"", erro=None):
        self.corpo, self.erro, self.chamadas = corpo, erro, []

    def open(self, url, timeout=None):
        self.chamadas.append((url, timeout))
        if self.erro:
            raise self.erro
        return _Resposta(self.corpo)


def _abridor(monkeypatch, corpo=b"", erro=None):
    falso = _Abridor(corpo, erro)
    monkeypatch.setattr(viacep, "_ABRIDOR", falso)
    return falso


def test_viacep_interpreta_a_resposta(monkeypatch):
    corpo = json.dumps(
        {"cep": "09010-100", "logradouro": "Rua X", "bairro": "", "localidade": "Santo André", "uf": "SP"}
    ).encode()
    abridor = _abridor(monkeypatch, corpo)

    dados = viacep.consultar_cep("09010100")

    assert (dados.cidade, dados.uf, dados.bairro) == ("Santo André", "SP", "")
    url, timeout = abridor.chamadas[0]
    assert url.startswith("https://viacep.com.br/ws/09010100/")
    assert timeout and timeout <= 5  # terceiro lento não pode prender o worker


@pytest.mark.parametrize("corpo", [b'{"erro": true}', b'{"erro": "true"}'])  # a variante antiga, em string
def test_viacep_devolve_none_quando_o_cep_nao_existe(monkeypatch, corpo):
    _abridor(monkeypatch, corpo)

    assert viacep.consultar_cep("01001000") is None


def test_viacep_400_e_cep_que_nao_existe_e_nao_indisponibilidade(monkeypatch):
    """O ViaCEP chama de 400 o CEP sem formato de CEP: é `None`, não alarme — o 500
    (em `test_viacep_indisponivel_e_um_erro_proprio`) é que vira `ViaCepIndisponivel`."""
    _abridor(monkeypatch, erro=urllib.error.HTTPError("u", 400, "Bad Request", {}, None))

    assert viacep.consultar_cep("01001000") is None


@pytest.mark.parametrize(
    "falha",
    [
        urllib.error.URLError("sem rede"),
        TimeoutError(),
        urllib.error.HTTPError("u", 500, "x", {}, None),
        urllib.error.HTTPError("u", 302, "redirecionou", {}, None),  # sem `redirect_request`: 3xx vira erro
        http.client.BadStatusLine("x"),
        http.client.IncompleteRead(b"par"),
    ],
)
def test_viacep_indisponivel_e_um_erro_proprio(monkeypatch, falha):
    _abridor(monkeypatch, erro=falha)

    with pytest.raises(viacep.ViaCepIndisponivel):
        viacep.consultar_cep("09010100")


@pytest.mark.parametrize("corpo", [b"<html>manutencao</html>", b"[1, 2]", b"[" * 100000])
def test_viacep_resposta_que_nao_e_um_objeto_json_e_indisponivel(monkeypatch, corpo):
    _abridor(monkeypatch, corpo)

    with pytest.raises(viacep.ViaCepIndisponivel):
        viacep.consultar_cep("09010100")


def test_viacep_nao_segue_redirecionamento():
    """O 3xx do ViaCEP não pode virar um GET do nosso servidor em outro lugar."""
    assert viacep._SemRedirecionamento().redirect_request(None, None, 302, "x", {}, "http://interno/") is None
    assert any(isinstance(h, viacep._SemRedirecionamento) for h in _ABRIDOR_REAL.handlers)


@pytest.mark.parametrize("cep", ["0901", "٩٩٩٩٠١٠٠", "９９９９０１００", "090101000", ""])
def test_viacep_recusa_cep_que_nao_e_de_8_digitos_ascii_sem_ir_a_rede(monkeypatch, cep):
    abridor = _abridor(monkeypatch, b"{}")

    with pytest.raises(ValueError):
        viacep.consultar_cep(cep)
    assert abridor.chamadas == []


def test_viacep_nao_vaza_o_cep_na_excecao_nem_na_cadeia(monkeypatch, caplog):
    """A exceção original traz a URL, e a URL leva o CEP: `from None` corta a
    cadeia para o CEP não chegar ao traceback (nem ao Sentry por ele)."""
    _abridor(monkeypatch, erro=urllib.error.URLError("falha em https://viacep.com.br/ws/09010100/json/"))

    with caplog.at_level(logging.DEBUG), pytest.raises(viacep.ViaCepIndisponivel) as erro:
        viacep.consultar_cep("09010100")

    assert "09010100" not in str(erro.value) and "09010100" not in caplog.text
    assert erro.value.__cause__ is None
    assert erro.value.__suppress_context__ is True
