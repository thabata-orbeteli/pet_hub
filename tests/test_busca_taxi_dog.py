"""Busca: quem oferece taxi dog, se cobre o bairro do endereço, e o filtro (T-012, G57).

`modelagem-dados.md` §3.8.6: "Oferece taxi dog" traz quem OFERECE, mesmo sem cobrir o
endereço; o cartão diz *"busca no seu bairro"* ou avisa *"Taxi dog fora do seu
bairro"*. Só bairro ATIVO conta (§3.6.10). Visitante só com a cidade não vê a
linha — sem endereço não há bairro a conferir."""

import datetime
import re

import pytest
from django.contrib.auth import get_user_model

from agendamentos.services.busca import buscar_fornecedores
from catalogo.models import ItemCatalogo, PrecoServico, Servico
from contas.models import PerfilCliente
from fornecedores.models import AtendimentoRegiao, Fornecedor
from pets.models import Pet, Raca, Sexo
from regioes.models import Regiao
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
def cidade(duas_empresas, relogio):
    """A cidade de `duas_empresas` com dois bairros e três pet shops fixos dentro dela:
    "A Fixo" (taxi dog nos DOIS bairros), "Fixo Vizinho" (taxi dog só no Jardim) e
    "Fixo Sem Taxi" (nenhum). Os móveis do fixture seguem na cidade."""
    d = duas_empresas
    d.centro = Regiao.objects.create(nome="Centro", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=d.regiao)
    d.jardim = Regiao.objects.create(nome="Jardim", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=d.regiao)
    d.vizinho = Fornecedor.objects.create(
        status=Fornecedor.Status.APROVADO,
        empresa=d.fornecedor_a_fixo.empresa, tipo=Fornecedor.Tipo.FIXO, nome="Fixo Vizinho"
    )
    d.sem_taxi = Fornecedor.objects.create(
        status=Fornecedor.Status.APROVADO,
        empresa=d.fornecedor_a_fixo.empresa, tipo=Fornecedor.Tipo.FIXO, nome="Fixo Sem Taxi"
    )
    for f in (d.fornecedor_a_fixo, d.vizinho, d.sem_taxi):
        Fornecedor.objects.filter(pk=f.pk).update(endereco_regiao=d.regiao)
    catalogo_minimo(d.vizinho, d.sem_taxi)
    _taxi_dog(d.fornecedor_a_fixo, d.centro, d.jardim)
    _taxi_dog(d.vizinho, d.jardim)
    return d


def _taxi_dog(fornecedor, *bairros):
    """Oferecer é a declaração no `Fornecedor` (T-011) mais a área em bairros."""
    Fornecedor.objects.filter(pk=fornecedor.pk).update(
        taxi_dog_modo=Fornecedor.TaxiDogModo.COM_TAXA, taxi_dog_preco_centavos=4000, deslocamento_medio_minutos=20
    )
    for bairro in bairros:
        AtendimentoRegiao.objects.create(
            fornecedor=fornecedor, regiao=bairro, tipo=AtendimentoRegiao.Tipo.TAXI_DOG
        )


def _linha(resultados, nome):
    return next(r for r in resultados if r.fornecedor.nome == nome)


def _tutor_no_bairro(client, regiao_do_endereco):
    user = get_user_model().objects.create_user(username="tutor_taxi")
    cliente = PerfilCliente.objects.create(user=user, telefone="11977770001")
    endereco_em(cliente, regiao_do_endereco, padrao=True, apelido="Casa")
    client.force_login(user)
    return client


def _html(resposta):
    assert resposta.status_code == 200
    return resposta.content.decode()


def _card(html, nome):
    inicio = html.index(f'data-fornecedor="{nome}"')
    fim = html.find('data-fornecedor="', inicio + 1)
    return html[inicio:] if fim == -1 else html[inicio:fim]


def _fornecedores(html):
    return set(re.findall(r'data-fornecedor="([^"]+)"', html))


# ─── O serviço: oferece e cobre ───


@pytest.mark.django_db
def test_oferece_e_cobre_o_bairro_do_endereco(cidade):
    r = buscar_fornecedores(cidade.regiao, regiao_do_endereco=cidade.centro)

    assert _linha(r, "A Fixo").oferece_taxi_dog is True
    assert _linha(r, "A Fixo").taxi_dog_cobre_o_bairro is True


@pytest.mark.django_db
def test_oferece_mas_nao_cobre_o_bairro_do_endereco(cidade):
    linha = _linha(buscar_fornecedores(cidade.regiao, regiao_do_endereco=cidade.centro), "Fixo Vizinho")

    assert linha.oferece_taxi_dog is True
    assert linha.taxi_dog_cobre_o_bairro is False


@pytest.mark.django_db
def test_visitante_so_com_a_cidade_nao_tem_cobertura_a_conferir(cidade):
    linha = _linha(buscar_fornecedores(cidade.regiao), "A Fixo")

    assert linha.oferece_taxi_dog is True
    assert linha.taxi_dog_cobre_o_bairro is None


@pytest.mark.django_db
def test_fixo_sem_taxi_dog_e_movel_nao_oferecem_nem_tem_cobertura(cidade):
    r = buscar_fornecedores(cidade.regiao, regiao_do_endereco=cidade.centro)

    for nome in ("Fixo Sem Taxi", "A Móvel", "B Móvel"):
        assert _linha(r, nome).oferece_taxi_dog is False
        assert _linha(r, nome).taxi_dog_cobre_o_bairro is None


@pytest.mark.django_db
def test_area_sem_a_declaracao_nao_faz_oferecer(cidade):
    """G99: a área em bairros sobrou, mas o Pet Shop declara que não oferece — a busca
    não pode prometer o que o carrinho não vai deixar escolher. Controle: o Fixo
    Vizinho, com a declaração, continua oferecendo."""
    Fornecedor.objects.filter(pk=cidade.fornecedor_a_fixo.pk).update(
        taxi_dog_modo=Fornecedor.TaxiDogModo.NAO_OFERECE, taxi_dog_preco_centavos=None
    )

    r = buscar_fornecedores(cidade.regiao, regiao_do_endereco=cidade.centro)

    assert _linha(r, "A Fixo").oferece_taxi_dog is False
    assert _linha(r, "A Fixo").taxi_dog_cobre_o_bairro is None
    assert _linha(r, "Fixo Vizinho").oferece_taxi_dog is True


@pytest.mark.django_db
def test_bairro_inativo_na_area_nao_cobre_nem_faz_oferecer(cidade):
    """Só bairro ativo conta. O endereço ainda no bairro desativado não é coberto, e o
    fornecedor cuja área inteira está inativa deixou de oferecer."""
    Regiao.objects.filter(pk=cidade.centro.pk).update(ativa=False)
    cidade.centro.refresh_from_db()
    Regiao.objects.filter(pk=cidade.jardim.pk).update(ativa=False)

    r = buscar_fornecedores(cidade.regiao, regiao_do_endereco=cidade.centro)

    assert _linha(r, "A Fixo").oferece_taxi_dog is False
    assert _linha(r, "Fixo Vizinho").oferece_taxi_dog is False

    Regiao.objects.filter(pk=cidade.jardim.pk).update(ativa=True)
    r = buscar_fornecedores(cidade.regiao, regiao_do_endereco=cidade.centro)
    assert _linha(r, "A Fixo").oferece_taxi_dog is True  # Jardim ainda ativo
    assert _linha(r, "A Fixo").taxi_dog_cobre_o_bairro is False  # Centro inativo: não cobre


@pytest.mark.django_db
def test_endereco_sem_bairro_na_cidade_nunca_e_coberto(cidade):
    """"Meu bairro não está na lista" (T-062): a região do endereço é a cidade."""
    r = buscar_fornecedores(cidade.regiao, regiao_do_endereco=cidade.regiao)

    assert _linha(r, "A Fixo").oferece_taxi_dog is True
    assert _linha(r, "A Fixo").taxi_dog_cobre_o_bairro is False


@pytest.mark.django_db
def test_area_de_outro_fornecedor_nunca_conta(cidade):
    """Isolamento: o bairro da área de um fornecedor não cobre o outro."""
    r = buscar_fornecedores(cidade.regiao, regiao_do_endereco=cidade.centro)

    assert _linha(r, "A Fixo").taxi_dog_cobre_o_bairro is True
    assert _linha(r, "Fixo Vizinho").taxi_dog_cobre_o_bairro is False
    assert _linha(r, "Fixo Sem Taxi").taxi_dog_cobre_o_bairro is None


# ─── A tela: cartão e filtro ───


@pytest.mark.django_db
def test_cartao_diz_busca_no_seu_bairro_ou_avisa_fora_do_bairro(cidade, client):
    html = _html(_tutor_no_bairro(client, cidade.centro).get(URL))

    assert "Taxi dog · busca no seu bairro" in _card(html, "A Fixo")
    vizinho = _card(html, "Fixo Vizinho")
    assert "Taxi dog fora do seu bairro. Dá para agendar levando seu pet até lá." in vizinho
    assert "taxi dog" not in _card(html, "Fixo Sem Taxi").lower()
    assert "taxi dog" not in _card(html, "A Móvel").lower()


@pytest.mark.django_db
def test_visitante_so_com_a_cidade_nao_ve_a_linha_do_taxi_dog(cidade, client):
    client.post(ESCOLHER_REGIAO, {"cidade": str(cidade.regiao.uuid)})
    html = _html(client.get(URL))

    assert "bairro" not in _card(html, "A Fixo").lower().replace("endereco_bairro", "")
    assert "busca no seu bairro" not in html
    assert "fora do seu bairro" not in html


@pytest.mark.django_db
def test_filtro_taxi_dog_traz_quem_oferece_mesmo_sem_cobrir_o_endereco(cidade, client):
    html = _html(_tutor_no_bairro(client, cidade.centro).get(URL, {"tipo": "TAXI_DOG"}))

    assert _fornecedores(html) == {"A Fixo", "Fixo Vizinho"}
    assert "Taxi dog fora do seu bairro" in html
    assert re.search(r'<input[^>]*name="tipo"[^>]*value="TAXI_DOG"[^>]*checked', html)


@pytest.mark.django_db
def test_filtro_ganha_a_opcao_taxi_dog_so_quando_alguem_oferece(cidade, client):
    html = _html(_tutor_no_bairro(client, cidade.centro).get(URL))
    assert 'value="TAXI_DOG"' in html

    AtendimentoRegiao.objects.filter(tipo=AtendimentoRegiao.Tipo.TAXI_DOG).delete()
    html = _html(client.get(URL))
    assert 'value="TAXI_DOG"' not in html
    assert 'value="FIXO"' in html and 'value="MOVEL"' in html


@pytest.mark.django_db
def test_taxi_dog_colado_na_url_sem_ninguem_oferecendo_e_ignorado(cidade, client):
    AtendimentoRegiao.objects.filter(tipo=AtendimentoRegiao.Tipo.TAXI_DOG).delete()
    html = _html(_tutor_no_bairro(client, cidade.centro).get(URL, {"tipo": "TAXI_DOG"}))

    assert _fornecedores(html) == {"A Fixo", "Fixo Vizinho", "Fixo Sem Taxi", "A Móvel", "B Móvel"}


@pytest.mark.django_db
def test_endereco_sem_bairro_na_lista_avisa_fora_do_bairro(cidade, client):
    html = _html(_tutor_no_bairro(client, cidade.regiao).get(URL))

    assert "Taxi dog fora do seu bairro" in _card(html, "A Fixo")
    assert "busca no seu bairro" not in html


@pytest.mark.django_db
def test_filtro_pet_shop_continua_trazendo_os_fixos_inclusive_com_taxi_dog(cidade, client):
    html = _html(_tutor_no_bairro(client, cidade.centro).get(URL, {"tipo": "FIXO"}))

    assert _fornecedores(html) == {"A Fixo", "Fixo Vizinho", "Fixo Sem Taxi"}


@pytest.mark.django_db
@pytest.mark.parametrize("endereco", ["centro", "regiao"])
def test_linha_de_area_na_cidade_nao_vale_para_o_taxi_dog(cidade, endereco):
    """G98: o taxi dog se declara por bairro. Linha antiga em nível de cidade não
    faz oferecer nem cobrir — nem quem tem bairro, nem quem não tem."""
    _taxi_dog(cidade.sem_taxi, cidade.regiao)

    r = buscar_fornecedores(cidade.regiao, regiao_do_endereco=getattr(cidade, endereco))

    assert _linha(r, "Fixo Sem Taxi").oferece_taxi_dog is False
    assert _linha(r, "Fixo Sem Taxi").taxi_dog_cobre_o_bairro is None


@pytest.mark.django_db
@pytest.mark.parametrize("endereco", ["centro", "regiao"])
def test_linha_antiga_na_cidade_nao_estende_a_area_de_quem_tem_bairro(cidade, endereco):
    """O estado de um banco semeado antes: bairro declarado e a cidade sobrando."""
    _taxi_dog(cidade.vizinho, cidade.regiao)  # a área dele é o Jardim

    r = buscar_fornecedores(cidade.regiao, regiao_do_endereco=getattr(cidade, endereco))

    assert _linha(r, "Fixo Vizinho").oferece_taxi_dog is True
    assert _linha(r, "Fixo Vizinho").taxi_dog_cobre_o_bairro is False


@pytest.mark.django_db
def test_tutor_escolhe_o_endereco_na_url_e_vale_o_bairro_dele(cidade, client):
    """O padrão é o Jardim; o `?endereco=` do Centro é o que a busca confere."""
    user = get_user_model().objects.create_user(username="tutor_dois")
    cliente = PerfilCliente.objects.create(user=user, telefone="11977770002")
    endereco_em(cliente, cidade.jardim, padrao=True, apelido="Casa")
    centro = endereco_em(cliente, cidade.centro, apelido="Trabalho")
    client.force_login(user)

    padrao = _html(client.get(URL))
    assert "busca no seu bairro" in _card(padrao, "Fixo Vizinho")
    escolhido = _html(client.get(URL, {"endereco": centro.uuid}))
    assert "Taxi dog fora do seu bairro" in _card(escolhido, "Fixo Vizinho")
    assert "busca no seu bairro" in _card(escolhido, "A Fixo")


# ─── O rótulo e o artigo do pet ───


@pytest.mark.django_db
def test_o_filtro_se_chama_oferece_taxi_dog(cidade, client):
    client.post(ESCOLHER_REGIAO, {"cidade": str(cidade.regiao.uuid)})

    html = _html(client.get(URL))

    rotulo = re.search(r'value="TAXI_DOG".*?</label>', html, re.DOTALL).group(0)
    assert "Oferece taxi dog" in rotulo


@pytest.mark.django_db
@pytest.mark.parametrize(
    "sexo, como_chama",
    [(Sexo.MACHO, "o Bidu"), (Sexo.FEMEA, "a Bidu"), (None, "Bidu")],
)
def test_o_aviso_fora_do_bairro_usa_o_artigo_do_cadastro(cidade, client, sexo, como_chama):
    """`marca-identidade.md` §5.2.1: sem sexo, sem artigo — nunca um palpite."""
    _tutor_no_bairro(client, cidade.centro)
    pet = Pet.objects.create(
        cliente=PerfilCliente.objects.get(user__username="tutor_taxi"),
        nome="Bidu",
        especie="CAO",
        sexo=sexo,
        pelagem="CURTO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2024, 1, 1),  # adulto: idoso sairia da lista
    )

    # Com pet na busca, só aparece quem tem célula de preço para o perfil dele (§3.4.7).
    item = ItemCatalogo.objects.create(fornecedor=cidade.vizinho, servico=Servico.objects.get(slug="banho"))
    PrecoServico.objects.create(
        item_catalogo=item,
        especie="CAO",
        porte="GRANDE",
        pelagem="CURTO",
        modo=PrecoServico.Modo.COBRADO,
        preco_centavos=9000,
        duracao_minutos=60,
    )

    html = _html(client.get(URL, {"pet": pet.uuid}))

    assert f"Dá para agendar levando {como_chama} até lá." in _card(html, "Fixo Vizinho")


@pytest.mark.django_db
def test_o_filtro_segue_a_ordem_dos_documentos(cidade, client):
    """`modelagem-dados.md` §3.8.6: Todos · Pet Shop · Pet Móvel · Oferece taxi dog."""
    client.post(ESCOLHER_REGIAO, {"cidade": str(cidade.regiao.uuid)})

    html = _html(client.get(URL))

    assert re.findall(r'<input[^>]*name="tipo"[^>]*value="([^"]*)"', html) == ["", "FIXO", "MOVEL", "TAXI_DOG"]
