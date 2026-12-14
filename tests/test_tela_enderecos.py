"""Telas do endereço do tutor (T-062) — `/conta/enderecos/` e o *"Endereço do
atendimento"* do carrinho (`docs/arch/telas.md` §17.11.2 e §17.11.8;
`docs/mocks/carrinho.html` 12–17, 20, 22–24; `conta-tutor.html` 5–9, 29, 30).

O formulário é o mesmo nos dois lugares, em dois passos (CEP, e o resto), e o CEP vai
sempre no corpo de um POST. O ViaCEP é o falso de `tests/apoio_enderecos.py`.
"""

import re
from html import unescape
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model

from catalogo.models import ItemCatalogo, PrecoServico, Servico
from contas.models import Endereco, Membro, PerfilCliente
from contas.services import NAO_ESTA_NA_LISTA
from fornecedores.models import AtendimentoRegiao, Fornecedor
from regioes.models import Regiao
from regioes.viacep import ViaCepIndisponivel
from tests.apoio_agenda import endereco_em
from tests.apoio_enderecos import CEP_FORA, CEP_SA, CEP_SCS, bairro, cidade, instalar_viacep
from tests.apoio_ids import IDS_INVALIDOS
from tests.apoio_taxi_dog import declarar


def _texto(html):
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html))).strip()


@pytest.fixture
def tutor(db, client):
    user = get_user_model().objects.create_user(username="ana")
    perfil = PerfilCliente.objects.create(user=user, telefone="11912345678")
    client.force_login(user)
    return perfil


def _post(client, url, **dados):
    resposta = client.post(url, dados)
    return resposta, resposta.content.decode()


def _salvar(client, url="/conta/enderecos/novo/", cep="09111-410", **dados):
    return client.post(url, {"etapa": "salvar", "cep": cep, "cep_consultado": cep, "numero": "210", **dados})


# ─── Acesso (§16.1) ───

ROTAS_DA_CONTA = ["/conta/", "/conta/enderecos/novo/"]


@pytest.mark.django_db
@pytest.mark.parametrize("url", ROTAS_DA_CONTA)
def test_anonimo_vai_para_o_login(client, url):
    resposta = client.get(url)

    assert resposta.status_code == 302 and resposta["Location"].startswith("/entrar/")


@pytest.mark.django_db
@pytest.mark.parametrize("url", ROTAS_DA_CONTA)
def test_quem_nao_e_tutor_recebe_403(client, duas_empresas, url):
    client.force_login(duas_empresas.membro_dono_a.user)

    assert client.get(url).status_code == 403


@pytest.mark.django_db
def test_endereco_de_outro_tutor_e_404_em_toda_rota(client, tutor, monkeypatch):
    outro = PerfilCliente.objects.create(user=get_user_model().objects.create_user(username="bia"), telefone="1")
    alheio = endereco_em(outro, cidade("Santo André"), apelido="Casa da Bia", padrao=True)

    assert client.get(f"/conta/enderecos/{alheio.uuid}/").status_code == 404
    assert client.post(f"/conta/enderecos/{alheio.uuid}/", {"etapa": "salvar", "numero": "1"}).status_code == 404
    assert client.get(f"/conta/enderecos/{alheio.uuid}/apagar/").status_code == 404
    assert client.post(f"/conta/enderecos/{alheio.uuid}/apagar/").status_code == 404
    assert client.post(f"/conta/enderecos/{alheio.uuid}/padrao/").status_code == 404
    alheio.refresh_from_db()
    assert (alheio.numero, alheio.padrao) == ("10", True)


@pytest.mark.django_db
def test_usar_como_padrao_so_por_post(client, tutor):
    casa = endereco_em(tutor, cidade("Santo André"))

    assert client.get(f"/conta/enderecos/{casa.uuid}/padrao/").status_code == 405


# ─── A lista (conta-tutor.html 5 e 8) — desde a T-086 ela vive em Minha conta, ───
# ─── e os testes dela estão em `tests/test_tela_minha_conta.py`.                ───


@pytest.mark.django_db
def test_usar_como_padrao_troca_e_volta_a_lista(client, tutor):
    casa = endereco_em(tutor, cidade("Santo André"), apelido="Casa", padrao=True)
    trabalho = endereco_em(tutor, cidade("Santo André"), apelido="Trabalho")

    resposta = client.post(f"/conta/enderecos/{trabalho.uuid}/padrao/")

    assert resposta.status_code == 302 and resposta["Location"] == "/conta/#enderecos"
    casa.refresh_from_db(), trabalho.refresh_from_db()
    assert (casa.padrao, trabalho.padrao) == (False, True)


@pytest.mark.django_db
def test_apagar_pede_confirmacao_e_so_o_post_apaga(client, tutor):
    trabalho = endereco_em(tutor, cidade("Santo André"), apelido="Trabalho", logradouro="Av. Industrial")

    html = client.get(f"/conta/enderecos/{trabalho.uuid}/apagar/").content.decode()
    assert "Apagar o endereço Trabalho?" in html
    assert "As reservas já marcadas continuam com este endereço" in html
    assert Endereco.objects.filter(pk=trabalho.pk).exists()

    resposta = client.post(f"/conta/enderecos/{trabalho.uuid}/apagar/")
    assert resposta.status_code == 302 and not Endereco.objects.filter(pk=trabalho.pk).exists()


# ─── Adicionar: o CEP (carrinho.html 13–15; conta-tutor.html 9) ───


@pytest.mark.django_db
def test_o_formulario_comeca_so_com_o_cep_e_tudo_e_post(client, tutor):
    html = client.get("/conta/enderecos/novo/").content.decode()

    assert 'name="cep"' in html and 'name="numero"' not in html
    assert re.search(r'<form method="post" action="/conta/enderecos/novo/"', html)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("cep", "viacep", "mensagem"),
    [
        ("123", {}, "Digite um CEP com 8 números."),
        (CEP_FORA, {}, "Ainda não atendemos aqui."),
        ("09111-410", {"inexistente": True}, "CEP não encontrado. Confira os números."),
    ],
    ids=["invalido", "fora-das-regioes", "inexistente"],
)
def test_cep_que_nao_serve_e_recusado_e_nada_e_salvo(client, tutor, monkeypatch, cep, viacep, mensagem):
    instalar_viacep(monkeypatch, **viacep)

    for etapa in ("cep", "salvar"):
        _resposta, html = _post(client, "/conta/enderecos/novo/", etapa=etapa, cep=cep, cep_consultado=cep, numero="1")
        assert mensagem in html
    assert not Endereco.objects.exists()


@pytest.mark.django_db
def test_cep_reconhecido_mostra_rua_bairro_e_cidade_sem_lista(client, tutor, monkeypatch):
    consultados = instalar_viacep(monkeypatch, bairro="Vila Pires", logradouro="Rua Xingu")

    _resposta, html = _post(client, "/conta/enderecos/novo/", etapa="cep", cep="09111-410")

    assert "Rua Xingu · Vila Pires · Santo André (SP)" in _texto(html)
    assert "Não encontramos seu bairro" not in html and 'name="bairro"' not in html
    assert 'name="logradouro"' not in html
    assert "Sem número? Use S/N." in html and "Salvar endereço" in html
    assert consultados == [CEP_SA]  # normalizado, pelo servidor


@pytest.mark.django_db
def test_novo_endereco_pelo_cep_salva_com_apelido_e_o_primeiro_vira_padrao(client, tutor, monkeypatch):
    instalar_viacep(monkeypatch, bairro="Vila Pires")

    resposta = _salvar(client, salvar_como="casa", complemento=" apto 32 ")
    _salvar(client, salvar_como="outro", nome="Casa da Bia")

    assert resposta.status_code == 302 and resposta["Location"] == "/conta/#enderecos"
    casa, bia = tutor.enderecos.order_by("id")
    assert (casa.apelido, casa.complemento, casa.padrao, casa.cep) == ("Casa", "apto 32", True, CEP_SA)
    assert (bia.apelido, bia.padrao) == ("Casa da Bia", False)
    assert casa.regiao == bairro("Santo André", "Vila Pires")


@pytest.mark.django_db
def test_o_cep_nunca_vai_na_url(client, tutor, monkeypatch):
    """§16.3 — o log de acesso do Render grava a URL."""
    instalar_viacep(monkeypatch, bairro="Vila Pires")

    _resposta, html = _post(client, "/conta/enderecos/novo/", etapa="cep", cep="09111-410")
    resposta = _salvar(client)

    assert all("09111" not in acao for acao in re.findall(r'action="([^"]*)"', html))
    assert "09111" not in resposta["Location"]


@pytest.mark.django_db
def test_trocar_o_cep_e_salvar_sem_ver_consulta_e_nao_grava(client, tutor, monkeypatch):
    """O que está na tela é de outro CEP: o endereço não é gravado com dados que o
    tutor não viu."""
    instalar_viacep(monkeypatch, bairro="Fundação", cidade_viacep="São Caetano do Sul")

    resposta = client.post(
        "/conta/enderecos/novo/", {"etapa": "salvar", "cep": "09520-100", "cep_consultado": "09111-410", "numero": "1"}
    )

    assert resposta.status_code == 200
    assert "Fundação · São Caetano do Sul (SP)" in _texto(resposta.content.decode())
    assert not Endereco.objects.exists()


# ─── Bairro não reconhecido: escolher na lista (carrinho.html 22–24; conta-tutor.html 29, 30) ───

SEM_BAIRRO_CURADO = pytest.mark.parametrize(
    "viacep",
    [{"bairro": "Bairro Que Não Existe"}, {"bairro": ""}, {"erro": ViaCepIndisponivel("fora")}],
    ids=["fora-da-lista", "vazio", "viacep-fora-do-ar"],
)


@pytest.mark.django_db
@SEM_BAIRRO_CURADO
def test_sem_bairro_curado_a_tela_mostra_a_lista_da_cidade_do_cep(client, tutor, monkeypatch, viacep):
    Regiao.objects.filter(pk=bairro("Santo André", "Vila Palmares").pk).update(ativa=False)
    instalar_viacep(monkeypatch, **viacep)

    _resposta, html = _post(client, "/conta/enderecos/novo/", etapa="cep", cep="09111-410")

    assert "Não encontramos seu bairro. Escolha na lista:" in html
    assert f'value="{bairro("Santo André", "Vila Pires").uuid}"' in html
    assert f'value="{bairro("São Caetano do Sul", "Fundação").uuid}"' not in html  # outra cidade
    assert f'value="{bairro("Santo André", "Vila Palmares").uuid}"' not in html  # inativo
    assert f'value="{NAO_ESTA_NA_LISTA}"' in html and "Meu bairro não está na lista" in html
    assert "Buscar bairro de Santo André" in html
    assert " checked" not in html.split('id="bairros"')[1].split("</fieldset>")[0]  # nada vem marcado


@pytest.mark.django_db
def test_viacep_fora_do_ar_pede_a_rua_e_nao_fala_de_falha(client, tutor, monkeypatch):
    instalar_viacep(monkeypatch, erro=ViaCepIndisponivel("fora"))

    _resposta, html = _post(client, "/conta/enderecos/novo/", etapa="cep", cep="09111-410")

    assert 'name="logradouro"' in html and ">Rua</label>" in html
    assert "Santo André (SP)" in _texto(html)
    assert "ViaCEP" not in html and "fora do ar" not in html


@pytest.mark.django_db
def test_bairro_vazio_com_rua_nao_pede_a_rua(client, tutor, monkeypatch):
    instalar_viacep(monkeypatch, bairro="")

    _resposta, html = _post(client, "/conta/enderecos/novo/", etapa="cep", cep="09111-410")

    assert 'name="logradouro"' not in html and 'name="bairro"' in html


@pytest.mark.django_db
@SEM_BAIRRO_CURADO
def test_sem_escolher_o_bairro_volta_dizendo_o_que_falta(client, tutor, monkeypatch, viacep):
    instalar_viacep(monkeypatch, **viacep)

    resposta = _salvar(client, logradouro="Rua Xingu")

    assert resposta.status_code == 200
    assert "Falta escolher o bairro." in resposta.content.decode()
    assert not Endereco.objects.exists()


@pytest.mark.django_db
@SEM_BAIRRO_CURADO
def test_o_bairro_escolhido_grava_a_regiao_e_a_marca(client, tutor, monkeypatch, viacep):
    instalar_viacep(monkeypatch, **viacep)
    vila_pires = bairro("Santo André", "Vila Pires")

    _salvar(client, logradouro="Rua Xingu", bairro=str(vila_pires.uuid))

    endereco = tutor.enderecos.get()
    assert (endereco.regiao, endereco.bairro_escolhido_pelo_tutor) == (vila_pires, True)


@pytest.mark.django_db
def test_bairro_de_outra_cidade_forjado_e_recusado(client, tutor, monkeypatch):
    instalar_viacep(monkeypatch, bairro="")

    resposta = _salvar(client, bairro=str(bairro("São Caetano do Sul", "Fundação").uuid))

    assert "Falta escolher o bairro." in resposta.content.decode()
    assert not Endereco.objects.exists()


# ─── Editar (conta-tutor.html 6) ───


@pytest.mark.django_db
def test_editar_abre_preenchido_e_salvar_sem_trocar_o_cep_nao_consulta(client, tutor, monkeypatch):
    consultados = instalar_viacep(monkeypatch, bairro="Centro")
    casa = endereco_em(
        tutor, bairro("Santo André", "Vila Pires"), cep=CEP_SA, logradouro="Rua Xingu", apelido="Trabalho", padrao=True
    )

    html = client.get(f"/conta/enderecos/{casa.uuid}/").content.decode()
    assert "Rua Xingu · Vila Pires · Santo André (SP)" in _texto(html)
    assert 'value="09111-410"' in html and 'name="salvar_como" value="trabalho" checked' in html
    assert "Salvar alterações" in html and "Apagar este endereço" in html

    resposta = _salvar(client, url=f"/conta/enderecos/{casa.uuid}/", numero="S/N", salvar_como="outro", nome="Escritório")

    assert resposta.status_code == 302
    casa.refresh_from_db()
    assert (casa.numero, casa.apelido, casa.padrao) == ("S/N", "Escritório", True)
    assert casa.regiao == bairro("Santo André", "Vila Pires")
    assert consultados == []


@pytest.mark.django_db
def test_editar_trocando_o_cep_refaz_a_consulta(client, tutor, monkeypatch):
    instalar_viacep(monkeypatch, bairro="Fundação", cidade_viacep="São Caetano do Sul", logradouro="Rua Nova")
    casa = endereco_em(tutor, bairro("Santo André", "Vila Pires"), cep=CEP_SA, logradouro="Rua Xingu")

    resposta = _salvar(client, url=f"/conta/enderecos/{casa.uuid}/", cep="09520-100")

    assert resposta.status_code == 302
    casa.refresh_from_db()
    assert (casa.cep, casa.logradouro, casa.regiao) == (CEP_SCS, "Rua Nova", bairro("São Caetano do Sul", "Fundação"))


# ─── O carrinho (carrinho.html 12–17, 20) ───


@pytest.fixture
def carrinho(agenda, relogio, client):
    """O A Móvel da `agenda` atendendo Santo André inteira, com banho para o Thor; e
    o A Fixo, Pet Shop sem taxi dog. O tutor entra logado e sem endereço."""
    a = agenda
    santo_andre = cidade("Santo André")
    AtendimentoRegiao.objects.create(
        fornecedor=a.fornecedor_a_movel, regiao=santo_andre, tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL
    )
    banho = Servico.objects.get(slug="banho")
    for fornecedor in (a.fornecedor_a_movel, a.fornecedor_a_fixo):
        item = ItemCatalogo.objects.create(fornecedor=fornecedor, servico=banho)
        PrecoServico.objects.create(
            item_catalogo=item,
            especie="CAO",
            porte="GRANDE",
            pelagem="CURTO",
            modo=PrecoServico.Modo.COBRADO,
            preco_centavos=9000,
            duracao_minutos=60,
        )
    a.cliente.enderecos.all().delete()
    client.force_login(a.cliente.user)
    return SimpleNamespace(**vars(a), client=client, banho=banho, santo_andre=santo_andre, movel=a.fornecedor_a_movel)


def _url(fornecedor, sufixo=""):
    return f"/fornecedores/{fornecedor.uuid}/carrinho/{sufixo}"


def _no_carrinho(c, fornecedor):
    c.client.post(_url(fornecedor, "pets/"), {"pet": c.pet.uuid})
    c.client.post(_url(fornecedor, f"pets/{c.pet.uuid}/"), {"servico": [c.banho.pk]})
    resposta = c.client.get(_url(fornecedor))
    assert resposta.status_code == 200
    return resposta.content.decode()


def _bloco_do_endereco(html):
    inicio = html.index('id="endereco-do-atendimento"')
    return html[inicio : html.index("</section>", inicio)]


@pytest.mark.django_db
def test_pet_shop_sem_taxi_dog_nao_pede_endereco(carrinho):
    """Controle — §3.6.10: no balcão a reserva não guarda endereço."""
    html = _no_carrinho(carrinho, carrinho.fornecedor_a_fixo)

    assert "Endereço do atendimento" not in html and "Adicionar endereço" not in html
    assert carrinho.client.get(_url(carrinho.fornecedor_a_fixo, "endereco/novo/")).status_code == 404
    assert carrinho.client.post(_url(carrinho.fornecedor_a_fixo, "endereco/"), {"endereco": "x"}).status_code == 404


@pytest.mark.django_db
def test_pet_movel_sem_endereco_mostra_o_cep_e_o_botao_desativado(carrinho):
    html = _no_carrinho(carrinho, carrinho.movel)

    bloco = _bloco_do_endereco(html)
    assert "A van vai até este endereço." in bloco and 'name="cep"' in bloco
    assert f'action="{_url(carrinho.movel, "endereco/novo/")}"' in bloco
    assert "Falta o endereço do atendimento." in html
    assert 'disabled class="' in html and "Escolher horário" in html


@pytest.mark.django_db
def test_tutor_com_dois_enderecos_escolhe_qualquer_um(carrinho):
    casa = endereco_em(carrinho.cliente, carrinho.santo_andre, apelido="Casa", padrao=True, logradouro="Rua das Flores")
    trabalho = endereco_em(carrinho.cliente, carrinho.santo_andre, apelido="Trabalho", logradouro="Av. Industrial")

    html = _no_carrinho(carrinho, carrinho.movel)
    assert f'value="{casa.uuid}" checked' in html  # o padrão vem marcado
    assert f'value="{trabalho.uuid}"' in html

    for escolhido in (trabalho, casa):
        resposta = carrinho.client.post(_url(carrinho.movel, "endereco/"), {"endereco": str(escolhido.uuid)})
        assert resposta.status_code == 302
        assert f'value="{escolhido.uuid}" checked' in carrinho.client.get(_url(carrinho.movel)).content.decode()
    casa.refresh_from_db(), trabalho.refresh_from_db()
    assert (casa.padrao, trabalho.padrao) == (True, False)  # escolher no carrinho não muda o padrão


@pytest.mark.django_db
@pytest.mark.parametrize("valor", ["outro", "", "não-é-uuid", *IDS_INVALIDOS])
def test_endereco_de_outro_tutor_ou_lixo_no_carrinho_e_404(carrinho, valor):
    outro = PerfilCliente.objects.create(user=get_user_model().objects.create_user(username="bia"), telefone="1")
    alheio = endereco_em(outro, carrinho.santo_andre)
    _no_carrinho(carrinho, carrinho.movel)

    resposta = carrinho.client.post(
        _url(carrinho.movel, "endereco/"), {"endereco": str(alheio.uuid) if valor == "outro" else valor}
    )

    assert resposta.status_code == 404
    assert "endereco" not in carrinho.client.session.get(f"carrinho:{carrinho.movel.uuid}", {})


@pytest.mark.django_db
def test_adicionar_no_carrinho_salva_na_conta_e_fica_escolhido(carrinho, monkeypatch):
    instalar_viacep(monkeypatch, bairro="Vila Pires")
    casa = endereco_em(carrinho.cliente, carrinho.santo_andre, apelido="Casa", padrao=True)
    _no_carrinho(carrinho, carrinho.movel)

    tela = carrinho.client.post(_url(carrinho.movel, "endereco/novo/"), {"etapa": "cep", "cep": "09111-410"})
    assert "Usar este endereço" in tela.content.decode()
    resposta = _salvar(carrinho.client, url=_url(carrinho.movel, "endereco/novo/"), salvar_como="trabalho")

    assert resposta.status_code == 302 and resposta["Location"].startswith(_url(carrinho.movel))
    novo = carrinho.cliente.enderecos.get(apelido="Trabalho")
    assert f'value="{novo.uuid}" checked' in carrinho.client.get(_url(carrinho.movel)).content.decode()
    casa.refresh_from_db(), novo.refresh_from_db()
    assert (casa.padrao, novo.padrao) == (True, False)


@pytest.mark.django_db
def test_no_carrinho_cep_de_cidade_que_o_pet_movel_nao_atende_e_recusado(carrinho, monkeypatch):
    consultados = instalar_viacep(monkeypatch, bairro="Fundação", cidade_viacep="São Caetano do Sul")

    resposta = carrinho.client.post(_url(carrinho.movel, "endereco/novo/"), {"etapa": "cep", "cep": "09550-100"})

    assert "A Móvel não atende São Caetano do Sul." in resposta.content.decode()
    assert consultados  # a cidade só é conhecida pela faixa; o CEP existir é o ViaCEP que diz
    assert not Endereco.objects.exists()


@pytest.mark.django_db
def test_sem_padrao_nada_vem_marcado_e_o_botao_diz_o_que_falta(carrinho):
    endereco_em(carrinho.cliente, carrinho.santo_andre, apelido="Trabalho")
    endereco_em(carrinho.cliente, carrinho.santo_andre, apelido="Casa da praia")

    html = _no_carrinho(carrinho, carrinho.movel)

    assert "Escolha onde a van vai." in html
    assert " checked" not in _bloco_do_endereco(html)
    assert "Falta escolher o endereço do atendimento." in html


@pytest.mark.django_db
def test_endereco_fora_da_cidade_do_pet_movel_e_texto_com_o_motivo(carrinho):
    endereco_em(carrinho.cliente, carrinho.santo_andre, apelido="Casa", padrao=True, logradouro="Rua das Flores")
    mae = endereco_em(carrinho.cliente, cidade("São Caetano do Sul"), apelido="Casa da mãe", logradouro="Rua Oriente", numero="55")

    bloco = _bloco_do_endereco(_no_carrinho(carrinho, carrinho.movel))

    assert f'value="{mae.uuid}"' not in bloco  # nunca opção, nem desativada
    assert "Casa da mãe · Rua Oriente, 55 · São Caetano do Sul Fora da área. Esse lugar não atende São Caetano do Sul." in _texto(bloco)


# ─── "Meu bairro não está na lista": a cidade, sem bairro (§3.8.1) ───


def _sem_bairro_salvo(c, monkeypatch):
    """O endereço gravado pelo formulário com *"Meu bairro não está na lista"*."""
    instalar_viacep(monkeypatch, bairro="Bairro Que Não Existe")
    _salvar(c.client, bairro=NAO_ESTA_NA_LISTA)
    endereco = c.cliente.enderecos.get()
    assert (endereco.regiao, endereco.bairro_escolhido_pelo_tutor, endereco.padrao) == (c.santo_andre, False, True)
    return endereco


@pytest.mark.django_db
def test_sem_bairro_o_pet_movel_que_atende_a_cidade_inteira_atende(carrinho, monkeypatch):
    endereco = _sem_bairro_salvo(carrinho, monkeypatch)

    html = _no_carrinho(carrinho, carrinho.movel)

    assert f'value="{endereco.uuid}" checked' in html
    assert "Fora da área" not in html


@pytest.mark.django_db
def test_sem_bairro_o_pet_movel_so_com_alguns_bairros_diz_fora_da_area(carrinho, monkeypatch):
    endereco = _sem_bairro_salvo(carrinho, monkeypatch)
    AtendimentoRegiao.objects.filter(fornecedor=carrinho.movel, regiao=carrinho.santo_andre).update(
        regiao=bairro("Santo André", "Vila Pires")
    )

    bloco = _bloco_do_endereco(_no_carrinho(carrinho, carrinho.movel))

    assert f'value="{endereco.uuid}"' not in bloco
    assert "Fora da área. Esse lugar não atende Santo André." in _texto(bloco)


@pytest.mark.django_db
def test_sem_bairro_o_taxi_dog_diz_fora_da_area_e_eu_levo_continua(carrinho, monkeypatch):
    _sem_bairro_salvo(carrinho, monkeypatch)
    loja = carrinho.fornecedor_a_fixo
    AtendimentoRegiao.objects.create(
        fornecedor=loja, regiao=bairro("Santo André", "Vila Pires"), tipo=AtendimentoRegiao.Tipo.TAXI_DOG
    )
    declarar(loja, Fornecedor.TaxiDogModo.COM_TAXA, 4000)

    texto = _texto(_no_carrinho(carrinho, loja))

    assert "Fora da área." in texto and "está sem bairro" in texto
    assert "Eu levo até a loja" in texto


@pytest.mark.django_db
def test_taxi_dog_escolhido_oferece_adicionar_endereco_e_recusa_cidade_sem_bairro_na_area(carrinho, monkeypatch):
    loja = carrinho.fornecedor_a_fixo
    AtendimentoRegiao.objects.create(
        fornecedor=loja, regiao=bairro("Santo André", "Vila Pires"), tipo=AtendimentoRegiao.Tipo.TAXI_DOG
    )
    declarar(loja, Fornecedor.TaxiDogModo.COM_TAXA, 4000)
    _no_carrinho(carrinho, loja)
    carrinho.client.post(_url(loja, "ida-e-volta/"), {"taxi_dog": "1"})

    html = carrinho.client.get(_url(loja)).content.decode()
    assert f'href="{_url(loja, "endereco/novo/")}"' in html
    assert "Falta o endereço do atendimento." in html

    instalar_viacep(monkeypatch, bairro="Fundação", cidade_viacep="São Caetano do Sul")
    resposta = carrinho.client.post(_url(loja, "endereco/novo/"), {"etapa": "cep", "cep": "09550-100"})
    assert "O taxi dog deste pet shop não busca em São Caetano do Sul." in resposta.content.decode()


@pytest.mark.django_db
def test_taxi_dog_desativado_leva_a_adicionar_endereco_e_o_novo_na_area_libera(carrinho, monkeypatch):
    """Decisão de 10/12/2026: sem endereço na área, o taxi dog aparece desativado e
    oferece *"Adicionar endereço"* — para finalizar, o tutor preenche o endereço onde
    quer o atendimento. O novo, num bairro da área, libera a opção."""
    loja = carrinho.fornecedor_a_fixo
    AtendimentoRegiao.objects.create(
        fornecedor=loja, regiao=bairro("Santo André", "Vila Pires"), tipo=AtendimentoRegiao.Tipo.TAXI_DOG
    )
    declarar(loja, Fornecedor.TaxiDogModo.COM_TAXA, 4000)
    endereco_em(carrinho.cliente, carrinho.santo_andre, apelido="Casa", padrao=True)  # sem bairro: fora da área

    html = _no_carrinho(carrinho, loja)
    assert "data-taxi-dog-desativado" in html
    assert f'href="{_url(loja, "endereco/novo/")}"' in html

    instalar_viacep(monkeypatch, bairro="Vila Pires")
    resposta = _salvar(carrinho.client, url=_url(loja, "endereco/novo/"), salvar_como="trabalho")
    assert resposta.status_code == 302 and resposta["Location"].startswith(_url(loja))

    html = carrinho.client.get(_url(loja)).content.decode()
    assert "data-taxi-dog-desativado" not in html
    assert re.search(r'<input[^>]*name="taxi_dog"[^>]*value="1"(?![^>]*disabled)[^>]*>', html)


@pytest.mark.django_db
def test_tutor_que_e_so_membro_nao_tem_carrinho(client, duas_empresas):
    """Controle de acesso das rotas novas do carrinho (`exige_cliente`)."""
    assert Membro.objects.filter(user=duas_empresas.membro_dono_a.user).exists()
    client.force_login(duas_empresas.membro_dono_a.user)

    assert client.get(_url(duas_empresas.fornecedor_a_movel, "endereco/novo/")).status_code == 403
    assert client.post(_url(duas_empresas.fornecedor_a_movel, "endereco/"), {"endereco": "x"}).status_code == 403
