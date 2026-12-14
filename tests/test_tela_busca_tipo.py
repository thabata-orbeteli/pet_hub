"""Busca: o cartão do Pet Shop com o bairro e o filtro de tipo (T-008).

- O cartão do Pet Shop (fixo) mostra *"{bairro}, {cidade}"* — o bairro é o
  `endereco_bairro_texto` da loja, a cidade é a região buscada; sem km (T-039)
  e sem rua (`marca-identidade.md` §6.6, decisão de 24/11/2026).
- O filtro *Todos · Pet Shop · Pet Móvel* só aparece quando a lista de "Todos"
  tem 2 ou mais tipos (`modelagem-dados.md` §3.8.6). "Pet Shop" é só fixo.
  Valor que não é um dos tipos da lista — inválido, ou de um filtro que nem
  aparece — é ignorado: nunca uma lista vazia sem saída.
- O taxi dog (filtro e linha do cartão) é da T-012: `tests/test_busca_taxi_dog.py`."""

import datetime
import re

import pytest
from django.contrib.auth import get_user_model

from agendamentos.models import BuscaSemResultado
from catalogo.models import ItemCatalogo, PrecoServico, Servico
from contas.models import PerfilCliente
from fornecedores.models import Fornecedor
from pets.models import Raca
from pets.services import criar_pet
from tests.apoio_agenda import endereco_em
from tests.apoio_catalogo import catalogo_minimo

URL = "/busca/"
ESCOLHER_REGIAO = "/busca/regiao/"

@pytest.fixture(autouse=True)
def _fornecedores_com_catalogo(duas_empresas):
    """T-069: a busca só mostra quem tem catálogo — ver `tests/apoio_catalogo.py`."""
    d = duas_empresas
    catalogo_minimo(d.fornecedor_a_fixo, d.fornecedor_a_movel, d.fornecedor_b_fixo, d.fornecedor_b_movel)



@pytest.fixture
def regiao_mista(duas_empresas, relogio):
    """A cidade de `duas_empresas` com os dois móveis (o fixture de base) e o
    fixo da empresa A dentro dela, no bairro "Centro". O fixo da empresa B fica
    fora da cidade."""
    d = duas_empresas
    Fornecedor.objects.filter(pk=d.fornecedor_a_fixo.pk).update(
        endereco_regiao=d.regiao, endereco_bairro_texto="Centro"
    )
    return d


def _visitante_na_cidade(client, regiao):
    client.post(ESCOLHER_REGIAO, {"cidade": str(regiao.uuid)})
    return client


def _html(resposta):
    assert resposta.status_code == 200
    return resposta.content.decode()


def _fornecedores(html):
    return set(re.findall(r'data-fornecedor="([^"]+)"', html))


def _card(html, nome):
    inicio = html.index(f'data-fornecedor="{nome}"')
    fim = html.find('data-fornecedor="', inicio + 1)
    return html[inicio:] if fim == -1 else html[inicio:fim]


def _radio(html, valor):
    """O `<input>` do rádio do tipo `valor` ("" = Todos), ou `""` se não há."""
    achado = re.search(rf'<input[^>]*name="tipo"[^>]*value="{valor}"[^>]*>', html)
    return achado.group(0) if achado else ""


# ─── O filtro só aparece com 2+ tipos ───


@pytest.mark.django_db
def test_regiao_so_com_pet_movel_nao_mostra_o_filtro(duas_empresas, relogio, client):
    html = _html(_visitante_na_cidade(client, duas_empresas.regiao).get(URL))

    assert _fornecedores(html) == {"A Móvel", "B Móvel"}
    assert 'name="tipo"' not in html


@pytest.mark.django_db
def test_regiao_com_pet_shop_e_pet_movel_mostra_o_filtro_sem_taxi_dog_quando_ninguem_oferece(regiao_mista, client):
    html = _html(_visitante_na_cidade(client, regiao_mista.regiao).get(URL))

    assert _fornecedores(html) == {"A Fixo", "A Móvel", "B Móvel"}
    assert "checked" in _radio(html, "")
    assert _radio(html, "FIXO") and _radio(html, "MOVEL")
    assert "Pet Shop" in html and "Pet Móvel" in html
    assert "taxi dog" not in html.lower()  # ninguém oferece: sem a opção


# ─── Filtrar ───


@pytest.mark.django_db
def test_pet_shop_traz_so_o_fixo(regiao_mista, client):
    html = _html(_visitante_na_cidade(client, regiao_mista.regiao).get(URL, {"tipo": "FIXO"}))

    assert _fornecedores(html) == {"A Fixo"}
    assert "checked" in _radio(html, "FIXO")
    assert _radio(html, "") and "checked" not in _radio(html, "")


@pytest.mark.django_db
def test_pet_movel_traz_so_os_moveis(regiao_mista, client):
    html = _html(_visitante_na_cidade(client, regiao_mista.regiao).get(URL, {"tipo": "MOVEL"}))

    assert _fornecedores(html) == {"A Móvel", "B Móvel"}


@pytest.mark.django_db
@pytest.mark.parametrize("valor", ["LOJA", "fixo", "", "²"])
def test_tipo_que_nao_existe_e_ignorado(regiao_mista, client, valor):
    html = _html(_visitante_na_cidade(client, regiao_mista.regiao).get(URL, {"tipo": valor}))

    assert _fornecedores(html) == {"A Fixo", "A Móvel", "B Móvel"}
    assert "checked" in _radio(html, "")


@pytest.mark.django_db
def test_tipo_sem_filtro_na_tela_e_ignorado_e_nao_esvazia_a_lista(duas_empresas, relogio, client):
    """Região só de móveis com `?tipo=FIXO` colado na URL: o filtro não aparece,
    então ele não pode filtrar — senão a lista sai vazia sem como desfazer."""
    html = _html(_visitante_na_cidade(client, duas_empresas.regiao).get(URL, {"tipo": "FIXO"}))

    assert _fornecedores(html) == {"A Móvel", "B Móvel"}
    assert 'name="tipo"' not in html
    assert not BuscaSemResultado.objects.exists()


@pytest.fixture
def tutor_com_thor(regiao_mista, client):
    """Tutor logado na cidade mista. O Thor só tem célula nos dois móveis: com
    ele escolhido, o fixo sai da lista e sobra um tipo só."""
    d = regiao_mista
    user = get_user_model().objects.create_user(username="tutor_tipo")
    cliente = PerfilCliente.objects.create(user=user, telefone="11977770000")
    endereco_em(cliente, d.regiao, padrao=True, apelido="Casa")
    thor = criar_pet(
        cliente=cliente,
        nome="Thor",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2020, 1, 1),
    )
    banho = Servico.objects.get(slug="banho")
    for fornecedor in (d.fornecedor_a_movel, d.fornecedor_b_movel):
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
    client.force_login(user)
    return thor


@pytest.mark.django_db
def test_pet_que_tira_o_pet_shop_da_lista_tira_o_filtro_e_o_tipo_escolhido(tutor_com_thor, client):
    """Os 2+ tipos são os da lista de "Todos" da busca atual."""
    sem_pet = _html(client.get(URL, {"tipo": "FIXO"}))
    com_pet = _html(client.get(URL, {"pet": tutor_com_thor.uuid, "tipo": "FIXO"}))

    assert _fornecedores(sem_pet) == {"A Fixo"}  # controle: sem o pet, o filtro vale
    assert _fornecedores(com_pet) == {"A Móvel", "B Móvel"}
    assert 'name="tipo"' not in com_pet


@pytest.mark.django_db
def test_requisicao_htmx_do_tutor_troca_filtro_e_servicos_juntos(tutor_com_thor, client):
    """Trocar o pet sem recarregar: o filtro (que some, com um tipo só) e as
    caixas de serviço chegam os dois por oob."""
    sem_pet = _html(client.get(URL, {"tipo": "FIXO"}, HTTP_HX_REQUEST="true"))
    com_pet = _html(client.get(URL, {"pet": tutor_com_thor.uuid, "tipo": "FIXO"}, HTTP_HX_REQUEST="true"))

    assert re.search(r'id="filtro-tipo"[^>]*hx-swap-oob="true"', sem_pet)
    assert 'name="tipo"' in sem_pet  # controle: sem o pet, dois tipos, filtro presente
    assert re.search(r'id="filtro-tipo"[^>]*hx-swap-oob="true"', com_pet)
    assert re.search(r'id="servicos"[^>]*hx-swap-oob="true"', com_pet)
    assert 'name="tipo"' not in com_pet
    assert 'name="servico"' in com_pet


# ─── O cartão do Pet Shop ───


@pytest.mark.django_db
def test_cartao_do_pet_shop_mostra_bairro_e_cidade_sem_rua_nem_km(regiao_mista, client):
    html = _html(_visitante_na_cidade(client, regiao_mista.regiao).get(URL))

    cartao = _card(html, "A Fixo")
    assert "Centro, Cidade Teste" in cartao
    assert "Rua Teste" not in cartao
    assert "km" not in cartao
    assert "vai até você" not in cartao


@pytest.mark.django_db
def test_pet_shop_sem_bairro_no_endereco_mostra_so_a_cidade(regiao_mista, client):
    Fornecedor.objects.filter(pk=regiao_mista.fornecedor_a_fixo.pk).update(endereco_bairro_texto="")

    cartao = _card(_html(_visitante_na_cidade(client, regiao_mista.regiao).get(URL)), "A Fixo")

    assert "Cidade Teste" in cartao
    assert ", Cidade Teste" not in cartao


@pytest.mark.django_db
def test_cartao_do_pet_movel_nao_mostra_bairro(regiao_mista, client):
    Fornecedor.objects.filter(pk=regiao_mista.fornecedor_a_movel.pk).update(endereco_bairro_texto="Centro")

    cartao = _card(_html(_visitante_na_cidade(client, regiao_mista.regiao).get(URL)), "A Móvel")

    assert "vai até você" in cartao
    assert "Centro" not in cartao


# ─── HTMX e o link do carrinho ───


@pytest.mark.django_db
def test_requisicao_htmx_do_visitante_traz_o_filtro_fora_da_lista_e_nao_as_caixas_de_servico(
    regiao_mista, client
):
    html = _html(
        _visitante_na_cidade(client, regiao_mista.regiao).get(URL, {"tipo": "FIXO"}, HTTP_HX_REQUEST="true")
    )

    assert "<html" not in html
    assert _fornecedores(html) == {"A Fixo"}
    assert re.search(r'id="filtro-tipo"[^>]*hx-swap-oob="true"', html)
    assert 'id="servicos"' not in html  # o visitante não tem o fieldset de serviços


@pytest.mark.django_db
def test_link_do_carrinho_nao_leva_o_tipo(regiao_mista, client):
    html = _html(_visitante_na_cidade(client, regiao_mista.regiao).get(URL, {"tipo": "FIXO"}))

    assert "tipo=" not in _card(html, "A Fixo")
