"""Busca: "Ordenar por", km e nota na tela (T-039).

`docs/arch/modelagem-dados.md` §3.8.6 · `marca-identidade.md` §6 · `busca.html` 1–3,
10, 11, 14–16 · `busca-tablet-desktop.html` B1–B4.

O que se prova, por risco:
- **a ordem padrão**: Distância com centroide de partida; sem ele, Nota;
- **opção desativada diz por quê** — Distância sem partida (três motivos) e Preço sem pet
  e serviços (quatro motivos) —, e o rádio desativado não envia nada;
- **`?ordem=` que não vale é ignorado**: indisponível ou inválido cai no padrão, nunca
  numa lista em ordem errada nem num erro;
- **a ordem da tela é a do serviço** — inclusive a taxa do taxi dog no preço só com o
  filtro *"Oferece taxi dog"*;
- **o cartão**: *"~N km do seu bairro"* só no Pet Shop com km, a nota com a quantidade,
  a taxa do taxi dog, e o aviso do OpenStreetMap só quando há km;
- *"Distância a partir de"*: o endereço de onde a conta parte, e a troca entre os
  endereços do tutor na cidade.
"""

import datetime
import decimal
import re

import pytest
from django.contrib.auth import get_user_model

from agendamentos.regiao_da_busca import CHAVE, CHAVE_BAIRRO
from agendamentos.services.avaliacao import NotaDoPetShop
from catalogo.models import ItemCatalogo, PrecoServico, Servico
from contas.models import PerfilCliente
from fornecedores.models import AtendimentoRegiao, Fornecedor
from pets.models import Raca
from pets.services import criar_pet
from regioes.models import Regiao
from tests.apoio_agenda import endereco_em
from tests.apoio_catalogo import catalogo_minimo

URL = "/busca/"


@pytest.fixture(autouse=True)
def _fornecedores_com_catalogo(duas_empresas):
    """T-069: a busca só mostra quem tem catálogo — ver `tests/apoio_catalogo.py`."""
    d = duas_empresas
    catalogo_minimo(d.fornecedor_a_fixo, d.fornecedor_a_movel, d.fornecedor_b_fixo, d.fornecedor_b_movel)


@pytest.fixture
def cena(duas_empresas, relogio):
    """A cidade de `duas_empresas`, com o bairro "Centro" (com centroide) e o "Jardim"
    (sem). Dois Pet Shops dentro dela: "A Fixo", no bairro Centro, a ~5,56 km do
    centroide do Centro (→ "~6 km"), e "C Perto", no Jardim, a ~0,56 km (→ "menos de 1
    km"). Os dois Pet Móveis do fixture cobrem a cidade, sem vaga aberta."""
    d = duas_empresas
    d.centro = Regiao.objects.create(
        nome="Centro", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=d.regiao, latitude="-23.000000", longitude="-46.000000"
    )
    d.jardim = Regiao.objects.create(nome="Jardim", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=d.regiao)
    d.perto = Fornecedor.objects.create(
        status=Fornecedor.Status.APROVADO, empresa=d.fornecedor_a_fixo.empresa, tipo=Fornecedor.Tipo.FIXO, nome="C Perto"
    )
    catalogo_minimo(d.perto)
    Fornecedor.objects.filter(pk=d.fornecedor_a_fixo.pk).update(
        endereco_regiao=d.regiao,
        endereco_bairro_texto="Centro",
        endereco_latitude="-23.050000",
        endereco_longitude="-46.000000",
    )
    Fornecedor.objects.filter(pk=d.perto.pk).update(
        endereco_regiao=d.regiao,
        endereco_bairro_texto="Jardim",
        endereco_latitude="-23.005000",
        endereco_longitude="-46.000000",
    )
    return d


def _tutor(client, *regioes, com_pet=True):
    """Tutor logado com um endereço em cada região dada (o primeiro é o padrão) e,
    com `com_pet`, o Thor (Labrador, 30 kg: GRANDE de pelo CURTO)."""
    user = get_user_model().objects.create_user(username="tutor_ordem")
    cliente = PerfilCliente.objects.create(user=user, telefone="11977770002")
    apelidos = ["Casa", "Trabalho", "Mãe"]
    enderecos = [
        endereco_em(cliente, regiao, padrao=indice == 0, apelido=apelidos[indice]) for indice, regiao in enumerate(regioes)
    ]
    thor = None
    if com_pet:
        thor = criar_pet(
            cliente=cliente,
            nome="Thor",
            especie="CAO",
            raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
            peso_kg="30.00",
            data_nascimento=datetime.date(2022, 1, 1),
        )
    client.force_login(user)
    return thor, enderecos


def _visitante(client, cidade, bairro=None):
    """A escolha que `escolher_regiao` grava — a cidade e, com o CEP, o bairro."""
    sessao = client.session
    sessao[CHAVE] = cidade.pk
    if bairro is not None:
        sessao[CHAVE_BAIRRO] = bairro.pk
    sessao.save()
    return client


def _banho(*precos_por_fornecedor):
    """Banho para o Thor (GRANDE, CURTO) em cada `(fornecedor, centavos)`."""
    banho = Servico.objects.get(slug="banho")
    for fornecedor, centavos in precos_por_fornecedor:
        item = ItemCatalogo.objects.create(fornecedor=fornecedor, servico=banho)
        PrecoServico.objects.create(
            item_catalogo=item,
            especie="CAO",
            porte="GRANDE",
            pelagem="CURTO",
            modo=PrecoServico.Modo.COBRADO,
            preco_centavos=centavos,
            duracao_minutos=60,
        )
    return banho


def _html(resposta):
    assert resposta.status_code == 200
    return resposta.content.decode()


def _ordem_dos_cartoes(html):
    return re.findall(r'data-fornecedor="([^"]+)"', html)


def _card(html, nome):
    inicio = html.index(f'data-fornecedor="{nome}"')
    fim = html.find('data-fornecedor="', inicio + 1)
    return html[inicio:] if fim == -1 else html[inicio:fim]


def _radio(html, valor):
    """O `<input>` do rádio `ordem` de `valor`, ou `""` se não há."""
    achado = re.search(rf'<input[^>]*name="ordem"[^>]*value="{valor}"[^>]*>', html)
    return achado.group(0) if achado else ""


def _marcada(html):
    marcadas = [v for v in ("distancia", "preco", "nota") if " checked" in _radio(html, v)]
    assert len(marcadas) == 1, marcadas
    return marcadas[0]


def _desativadas(html):
    return {v for v in ("distancia", "preco", "nota") if " disabled" in _radio(html, v)}


AVISO_OSM = "colaboradores do OpenStreetMap"
MOTIVO_CEP = "Digite o CEP para ordenar por distância."
MOTIVO_ENDERECO_SEM_BAIRRO = "Sem o bairro do endereço, não dá para ordenar por distância."
MOTIVO_PRECO_VISITANTE = "O preço aparece quando você entra e escolhe o pet: ele depende do peso e da pelagem."


# ─── A ordem padrão e o km ───


@pytest.mark.django_db
def test_tutor_com_bairro_abre_em_distancia_moveis_no_topo_e_km_no_pet_shop(cena, client):
    _tutor(client, cena.centro)
    html = _html(client.get(URL))

    assert _marcada(html) == "distancia"
    assert _desativadas(html) == {"preco"}  # sem pet escolhido
    assert _ordem_dos_cartoes(html) == ["A Móvel", "B Móvel", "C Perto", "A Fixo"]
    assert "Jardim, Cidade Teste · menos de 1 km do seu bairro" in _card(html, "C Perto")
    assert "Centro, Cidade Teste · ~6 km do seu bairro" in _card(html, "A Fixo")
    assert "km" not in _card(html, "A Móvel")
    assert AVISO_OSM in html
    assert "https://www.openstreetmap.org/copyright" in html


@pytest.mark.django_db
def test_visitante_so_com_a_cidade_tem_nota_marcada_e_o_resto_desativado_com_o_motivo(cena, client):
    html = _html(_visitante(client, cena.regiao).get(URL))

    assert _marcada(html) == "nota"
    assert _desativadas(html) == {"distancia", "preco"}
    # Cada opção desativada aponta só para o motivo dela — o leitor de tela não ouve os dois juntos.
    assert 'aria-describedby="motivo-ordem-distancia"' in _radio(html, "distancia")
    assert 'aria-describedby="motivo-ordem-preco"' in _radio(html, "preco")
    assert f'<li id="motivo-ordem-distancia">{MOTIVO_CEP}</li>' in html
    assert f'<li id="motivo-ordem-preco">{MOTIVO_PRECO_VISITANTE}</li>' in html
    assert "km do seu bairro" not in html
    assert AVISO_OSM not in html  # o aviso vai com o km, e aqui não há km
    # Ninguém com nota: a ordem é a de distância sem km — móveis, depois Pet Shops por nome.
    assert _ordem_dos_cartoes(html) == ["A Móvel", "B Móvel", "A Fixo", "C Perto"]


@pytest.mark.django_db
def test_visitante_com_o_bairro_do_cep_tem_distancia(cena, client):
    html = _html(_visitante(client, cena.regiao, cena.centro).get(URL))

    assert _marcada(html) == "distancia"
    assert _desativadas(html) == {"preco"}
    assert "menos de 1 km do seu bairro" in _card(html, "C Perto")
    assert re.search(r"Distância a partir de\s*<strong[^>]*>Centro</strong>", html)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("onde", "motivo"),
    [
        ("cidade", MOTIVO_ENDERECO_SEM_BAIRRO),
        ("jardim", "Ainda não sabemos a distância a partir de Jardim."),
    ],
)
def test_endereco_sem_centroide_de_partida_desativa_distancia_com_o_motivo(cena, client, onde, motivo):
    _tutor(client, {"cidade": cena.regiao, "jardim": cena.jardim}[onde])
    html = _html(client.get(URL))

    assert _marcada(html) == "nota"
    assert _desativadas(html) == {"distancia", "preco"}
    assert motivo in html
    assert MOTIVO_CEP not in html  # digitar o CEP não ajuda: o endereço salvo vale primeiro
    assert "km do seu bairro" not in html


@pytest.mark.django_db
def test_endereco_salvo_vale_antes_do_bairro_do_cep(cena, client):
    """Tutor com endereço no Jardim (sem centroide) e o CEP da busca no Centro (com): a
    partida é o endereço — o que vai ao carrinho —, nunca o bairro do CEP."""
    _tutor(client, cena.jardim)
    html = _html(_visitante(client, cena.regiao, cena.centro).get(URL))

    assert "Ainda não sabemos a distância a partir de Jardim." in html
    assert "km do seu bairro" not in html


@pytest.mark.django_db
def test_endereco_de_outra_cidade_nao_e_ponto_de_partida(cena, client):
    """Tutor com endereço no Centro (com centroide) buscando outra cidade, onde não tem
    endereço: o km não parte do Centro até as lojas de lá."""
    outra = Regiao.objects.create(nome="Outra Cidade", uf="SP", tipo=Regiao.Tipo.CIDADE)
    loja = Fornecedor.objects.create(
        status=Fornecedor.Status.APROVADO,
        empresa=cena.fornecedor_a_fixo.empresa,
        tipo=Fornecedor.Tipo.FIXO,
        nome="Loja de Lá",
        endereco_regiao=outra,
        endereco_bairro_texto="Vila",
        endereco_latitude="-23.010000",
        endereco_longitude="-46.000000",
    )
    catalogo_minimo(loja)
    _tutor(client, cena.centro)

    html = _html(_visitante(client, outra).get(URL))

    assert _ordem_dos_cartoes(html) == ["Loja de Lá"]  # controle: a lista da outra cidade
    assert _marcada(html) == "nota"
    assert MOTIVO_CEP in html
    assert "km do seu bairro" not in html
    assert AVISO_OSM not in html


# ─── Preço ───


@pytest.mark.django_db
def test_preco_desativado_diz_o_que_falta(cena, client):
    _tutor(client, cena.centro, com_pet=False)
    assert "Cadastre o pet para ordenar por preço." in _html(client.get(URL))


@pytest.mark.django_db
def test_preco_pede_o_pet_e_depois_os_servicos(cena, client):
    thor, _ = _tutor(client, cena.centro)
    _banho((cena.fornecedor_a_fixo, 9000), (cena.perto, 12000))

    sem_pet = _html(client.get(URL))
    sem_servico = _html(client.get(URL, {"pet": thor.uuid}))

    assert "Escolha o pet e os serviços para ordenar por preço." in sem_pet
    assert "Escolha os serviços para ordenar por preço." in sem_servico
    assert "preco" in _desativadas(sem_servico)


@pytest.mark.django_db
def test_com_pet_e_servico_ordena_pelo_preco(cena, client):
    thor, _ = _tutor(client, cena.centro)
    banho = _banho((cena.fornecedor_a_fixo, 9000), (cena.perto, 12000))
    consulta = {"pet": thor.uuid, "servico": banho.pk}

    por_distancia = _html(client.get(URL, consulta))
    por_preco = _html(client.get(URL, {**consulta, "ordem": "preco"}))

    assert _ordem_dos_cartoes(por_distancia) == ["C Perto", "A Fixo"]  # controle: o mais perto primeiro
    assert _desativadas(por_preco) == set()
    assert _marcada(por_preco) == "preco"
    assert "ordenar por preço" not in por_preco
    assert _ordem_dos_cartoes(por_preco) == ["A Fixo", "C Perto"]


@pytest.mark.django_db
def test_preco_com_o_filtro_de_taxi_dog_soma_a_taxa_e_o_cartao_a_mostra(cena, client):
    thor, _ = _tutor(client, cena.centro)
    banho = _banho((cena.fornecedor_a_fixo, 9000), (cena.perto, 12000))
    Fornecedor.objects.filter(pk=cena.fornecedor_a_fixo.pk).update(
        taxi_dog_modo=Fornecedor.TaxiDogModo.COM_TAXA, taxi_dog_preco_centavos=4000, deslocamento_medio_minutos=20
    )
    Fornecedor.objects.filter(pk=cena.perto.pk).update(
        taxi_dog_modo=Fornecedor.TaxiDogModo.INCLUSO, deslocamento_medio_minutos=20
    )
    for fornecedor in (cena.fornecedor_a_fixo, cena.perto):
        AtendimentoRegiao.objects.create(fornecedor=fornecedor, regiao=cena.centro, tipo=AtendimentoRegiao.Tipo.TAXI_DOG)
    consulta = {"pet": thor.uuid, "servico": banho.pk, "ordem": "preco"}

    todos = _html(client.get(URL, consulta))
    com_taxi_dog = _html(client.get(URL, {**consulta, "tipo": "TAXI_DOG"}))

    assert _ordem_dos_cartoes(todos) == ["A Fixo", "C Perto"]  # 90 < 120: sem o filtro a taxa não entra
    assert _ordem_dos_cartoes(com_taxi_dog) == ["C Perto", "A Fixo"]  # 120 + incluso < 90 + 40
    assert "Taxi dog · busca no seu bairro · R$ 40,00" in _card(com_taxi_dog, "A Fixo")
    assert "Taxi dog · busca no seu bairro · Incluso" in _card(com_taxi_dog, "C Perto")


# ─── `?ordem=` que não vale ───


@pytest.mark.django_db
@pytest.mark.parametrize("valor", ["preco", "qualquer", ""])
def test_ordem_indisponivel_ou_invalida_cai_no_padrao(cena, client, valor):
    _tutor(client, cena.centro)
    html = _html(client.get(URL, {"ordem": valor}))

    assert _marcada(html) == "distancia"
    assert _ordem_dos_cartoes(html) == ["A Móvel", "B Móvel", "C Perto", "A Fixo"]


@pytest.mark.django_db
def test_distancia_pedida_sem_partida_cai_na_nota(cena, client):
    html = _html(_visitante(client, cena.regiao).get(URL, {"ordem": "distancia"}))
    assert _marcada(html) == "nota"


# ─── A nota ───


@pytest.mark.django_db
def test_nota_no_cartao_e_ordem_por_nota(cena, client, monkeypatch):
    """A conta da nota (amostra mínima, uma consulta) é provada no serviço, em
    `test_busca_distancia_ordem.py`; aqui só o que a tela faz com ela."""
    nota = NotaDoPetShop(media=decimal.Decimal("4.6"), quantidade=10)
    monkeypatch.setattr(
        "agendamentos.services.busca.notas_dos_pet_shops", lambda fornecedores: {cena.fornecedor_a_fixo.pk: nota}
    )
    _tutor(client, cena.centro)

    por_nota = _html(client.get(URL, {"ordem": "nota"}))

    assert "★ 4,6 · 10 avaliações" in _card(por_nota, "A Fixo")
    assert "sem avaliações ainda" in _card(por_nota, "C Perto")
    assert "sem avaliações ainda" in _card(por_nota, "A Móvel")
    assert _ordem_dos_cartoes(por_nota) == ["A Fixo", "A Móvel", "B Móvel", "C Perto"]


# ─── HTMX, link do carrinho e lista vazia ───


@pytest.mark.django_db
def test_requisicao_htmx_traz_o_ordenar_por_fora_da_lista(cena, client):
    thor, _ = _tutor(client, cena.centro)
    _banho((cena.fornecedor_a_fixo, 9000))  # o Thor precisa de quem o atenda para haver lista
    html = _html(client.get(URL, {"pet": thor.uuid}, HTTP_HX_REQUEST="true"))

    assert re.search(r'id="ordenar-por"[^>]*hx-swap-oob="true"', html)
    assert "Escolha os serviços para ordenar por preço." in html


@pytest.mark.django_db
def test_link_do_carrinho_nao_leva_a_ordem(cena, client):
    _tutor(client, cena.centro)
    html = _html(client.get(URL, {"ordem": "nota"}))

    links = re.findall(r'href="(/fornecedores/[^"]+/carrinho/[^"]*)"', html)
    assert links  # controle: os cartões têm o link
    assert not any("ordem" in link for link in links)


@pytest.mark.django_db
def test_sem_resultado_nao_ha_ordenar_por(cena, client):
    vazia = Regiao.objects.create(nome="Cidade Vazia", uf="SP", tipo=Regiao.Tipo.CIDADE)
    html = _html(_visitante(client, vazia).get(URL))

    assert _ordem_dos_cartoes(html) == []
    assert 'name="ordem"' not in html


# ─── "Distância a partir de" ───


@pytest.mark.django_db
def test_distancia_a_partir_de_troca_entre_os_enderecos_da_cidade(cena, client):
    outra = Regiao.objects.create(nome="Outra Cidade", uf="SP", tipo=Regiao.Tipo.CIDADE)
    _, (casa, trabalho, _mae) = _tutor(client, cena.centro, cena.jardim, outra)

    html = _html(client.get(URL))
    no_trabalho = _html(client.get(URL, {"endereco": trabalho.uuid}))

    select = re.search(r'<select[^>]*name="endereco".*?</select>', html, re.S).group(0)
    assert re.findall(r"<option[^>]*>([^<]+)</option>", select) == ["Casa · Centro", "Trabalho · Jardim"]
    assert re.search(rf'<option value="{casa.uuid}" selected', select)
    assert "Ainda não sabemos a distância a partir de Jardim." in no_trabalho
    assert re.search(rf'<option value="{trabalho.uuid}" selected', no_trabalho)


@pytest.mark.django_db
def test_um_endereco_so_e_o_texto_e_vai_junto_no_formulario(cena, client):
    _, (casa,) = _tutor(client, cena.centro)
    html = _html(client.get(URL))

    assert re.search(r"Distância a partir de\s*<strong[^>]*>Casa · Centro</strong>", html)
    assert re.search(rf'<input type="hidden" name="endereco" value="{casa.uuid}">', html)
    assert '<select name="endereco"' not in html
