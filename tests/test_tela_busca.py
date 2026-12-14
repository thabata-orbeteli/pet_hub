"""Tela de busca (E3.5 C2, §17.2) — o que só aparece no HTML: preço só com pet E
serviços, nunca 'a partir de', móvel que não some por falta de vaga (§3.5.5.8),
pet e endereço de outro tutor como 404 (§16.1)."""

import datetime
import re
import uuid
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from agendamentos.models import BuscaSemResultado, ParadaMovel
from catalogo.models import ItemCatalogo, PrecoServico, Servico
from catalogo.services import compor_atendimento
from contas.models import PerfilCliente
from fornecedores.models import AtendimentoRegiao, Fornecedor
from nucleo.templatetags.apresentacao import reais
from nucleo.tempo import hoje_parede
from pets.models import Raca
from pets.services import criar_pet
from regioes.models import Regiao
from tests.apoio_agenda import HOJE, endereco_em
from tests.apoio_ids import IDS_INVALIDOS

URL = "/busca/"

# "a partir de R$ 45" é o que nunca aparece (§4.18). "Distância a partir de" (T-039) é
# outra coisa: o endereço de onde o km parte.
A_PARTIR_DE_PRECO = re.compile(r"a partir de\s*(<[^>]+>\s*)*R\$", re.IGNORECASE)


def _tutor(username, telefone):
    user = get_user_model().objects.create_user(username=username)
    return user, PerfilCliente.objects.create(user=user, telefone=telefone)


def _labrador(cliente, nome="Thor"):
    return criar_pet(
        cliente=cliente,
        nome=nome,
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2020, 1, 1),
    )


@pytest.fixture
def tela(duas_empresas, relogio, client):
    """Os dois móveis de `duas_empresas` cobrem `regiao`, com vaga de 60 min.
    Thor (CAO·GRANDE·CURTO) tem célula de banho nos dois, a 90 e a 120 reais —
    preços diferentes para provar que cada card mostra o SEU."""
    d = duas_empresas
    user, cliente = _tutor("tutor_tela", "11977776666")
    pet = _labrador(cliente)
    endereco = endereco_em(cliente, d.regiao, padrao=True, apelido="Casa")
    banho = Servico.objects.get(slug="banho")

    def cadastrar(fornecedor, servico, preco_centavos):
        item, _ = ItemCatalogo.objects.get_or_create(fornecedor=fornecedor, servico=servico)
        return PrecoServico.objects.create(
            item_catalogo=item,
            especie="CAO",
            porte="GRANDE",
            pelagem="CURTO",
            modo=PrecoServico.Modo.COBRADO,
            preco_centavos=preco_centavos,
            duracao_minutos=60,
        )

    cadastrar(d.fornecedor_a_movel, banho, 9000)
    cadastrar(d.fornecedor_b_movel, banho, 12000)
    client.force_login(user)
    return SimpleNamespace(
        **vars(d), client=client, user=user, cliente=cliente, pet=pet, endereco=endereco, banho=banho,
        cadastrar=cadastrar,
    )


def _parada(fornecedor, regiao, dia, hora, vagas=1):
    return ParadaMovel.objects.create(
        fornecedor=fornecedor, regiao=regiao, data=dia, horario_inicio=datetime.time(hora), vagas=vagas
    )


def _html(resposta):
    return resposta.content.decode()


def _card(html, nome):
    """O trecho do card de UM fornecedor — a lista marca cada um com `data-fornecedor`."""
    inicio = html.index(f'data-fornecedor="{nome}"')
    fim = html.find('data-fornecedor="', inicio + 1)
    return html[inicio:] if fim == -1 else html[inicio:fim]


# ─── Preço: só com pet E serviços ───


@pytest.mark.django_db
def test_sem_pet_nao_ha_preco_nem_a_partir_de(tela):
    resposta = tela.client.get(URL)

    assert resposta.status_code == 200
    html = _html(resposta)
    assert "A Móvel" in html and "B Móvel" in html
    assert "R$" not in html
    assert not A_PARTIR_DE_PRECO.search(html)


@pytest.mark.django_db
def test_com_pet_sem_servicos_nao_ha_preco(tela):
    html = _html(tela.client.get(URL, {"pet": tela.pet.uuid}))

    assert "A Móvel" in html
    assert "R$" not in html
    assert not A_PARTIR_DE_PRECO.search(html)


@pytest.mark.django_db
def test_com_pet_e_servicos_o_preco_e_o_da_composicao_de_cada_fornecedor(tela):
    html = _html(tela.client.get(URL, {"pet": tela.pet.uuid, "servico": [tela.banho.pk]}))

    for fornecedor in (tela.fornecedor_a_movel, tela.fornecedor_b_movel):
        esperado = compor_atendimento(fornecedor, tela.pet, [tela.banho], hoje_parede()).preco_centavos
        assert reais(esperado) in _card(html, fornecedor.nome)
    assert reais(9000) not in _card(html, "B Móvel")
    assert not A_PARTIR_DE_PRECO.search(html)


@pytest.mark.django_db
def test_servico_bloqueado_para_o_pet_e_descartado_sem_quebrar_a_tela(tela):
    """§5.7 — tosa na máquina é bloqueada em cão de pelo curto. Um id colado na
    URL (ou sobrado de outro pet) não vira 500 nem preço: a busca roda sem ele."""
    bloqueado = Servico.objects.get(slug="tosa-maquina")

    resposta = tela.client.get(URL, {"pet": tela.pet.uuid, "servico": [bloqueado.pk]})

    html = _html(resposta)
    assert resposta.status_code == 200
    # Repassado à busca, ninguém compõe tosa na máquina para cão de pelo curto e a lista
    # esvaziaria — os dois continuarem aqui prova que o id foi descartado antes.
    assert "A Móvel" in html and "B Móvel" in html
    assert "R$" not in html


@pytest.mark.django_db
def test_servicos_da_url_sao_ignorados_sem_pet(tela):
    resposta = tela.client.get(URL, {"servico": [tela.banho.pk]})

    html = _html(resposta)
    assert resposta.status_code == 200
    assert "A Móvel" in html
    assert "R$" not in html


@pytest.mark.django_db
@pytest.mark.parametrize("como", IDS_INVALIDOS)
def test_id_de_servico_que_nao_e_numero_ascii_e_ignorado_sem_500(tela, como):
    """T-053 — "²", o pk do banho escrito em outro alfabeto e um id de 5.000 dígitos:
    a busca roda sem o filtro. Sem serviço não há preço, então "R$" ausente prova que
    nem o pk que os dígitos de outro alfabeto apontam foi aplicado."""
    resposta = tela.client.get(URL, {"pet": tela.pet.uuid, "servico": [IDS_INVALIDOS[como](tela.banho.pk)]})

    html = _html(resposta)
    assert resposta.status_code == 200
    assert "A Móvel" in html and "B Móvel" in html
    assert "R$" not in html


@pytest.mark.django_db
def test_id_de_servico_ascii_continua_filtrando(tela):
    """Controle do anterior: o mesmo pk, em dígitos ASCII, põe o preço na tela."""
    html = _html(tela.client.get(URL, {"pet": tela.pet.uuid, "servico": [str(tela.banho.pk)]}))

    assert reais(9000) in _card(html, "A Móvel")


@pytest.mark.django_db
@pytest.mark.parametrize("como", IDS_INVALIDOS)
def test_id_invalido_ao_lado_de_um_valido_nao_derruba_o_valido(tela, como):
    """Link colado com dois `servico`, um corrompido: só ele sai — descartar a lista
    inteira também passaria nos testes acima."""
    servicos = [IDS_INVALIDOS[como](tela.banho.pk), str(tela.banho.pk)]

    html = _html(tela.client.get(URL, {"pet": tela.pet.uuid, "servico": servicos}))

    assert reais(9000) in _card(html, "A Móvel")


# ─── Móvel: nunca some por falta de vaga ───


@pytest.mark.django_db
def test_movel_sem_vaga_aparece_com_o_selo_e_sem_vaga_aberta_ainda(tela):
    assert not ParadaMovel.objects.exists()

    card = _card(_html(tela.client.get(URL)), "A Móvel")

    assert "vai até você" in card
    assert "sem vaga aberta ainda" in card


@pytest.mark.django_db
def test_movel_com_vaga_mostra_a_proxima_com_dia_e_data(tela):
    dia = HOJE + datetime.timedelta(days=1)  # quinta, 17/09/2026
    _parada(tela.fornecedor_a_movel, tela.regiao, dia, 11)

    html = _html(tela.client.get(URL))

    assert "próxima vaga: quinta, 17/09, 11h" in _card(html, "A Móvel")
    assert "sem vaga aberta ainda" in _card(html, "B Móvel")


@pytest.mark.django_db
def test_sem_a_amostra_minima_nao_ha_nota_so_sem_avaliacoes_ainda(tela):
    """C10 (`cancelamentos.md` §8.1): abaixo de 10 avaliações a nota não aparece. A
    nota com 10+ e a ordem por ela estão em `test_tela_busca_ordem.py` (T-039)."""
    html = _html(tela.client.get(URL))

    assert "★" not in html
    assert "sem avaliações ainda" in _card(html, "A Móvel")
    assert "sem avaliações ainda" in _card(html, "B Móvel")


# ─── Isolamento (§16.1) ───


@pytest.mark.django_db
def test_pet_de_outro_tutor_e_404(tela):
    _, outro = _tutor("outro_tutor", "11966665555")
    pet_alheio = _labrador(outro, nome="Rex")

    assert tela.client.get(URL, {"pet": pet_alheio.uuid}).status_code == 404


@pytest.mark.django_db
def test_endereco_de_outro_tutor_e_404(tela):
    _, outro = _tutor("outro_tutor", "11966665555")
    endereco_alheio = endereco_em(outro, tela.regiao)

    assert tela.client.get(URL, {"endereco": endereco_alheio.uuid}).status_code == 404


@pytest.mark.django_db
@pytest.mark.parametrize("parametro", ["pet", "endereco"])
@pytest.mark.parametrize(
    "valor",
    ["abc", "²", "1" * 5000, "9" * 25],  # "²" e 5.000 dígitos quebram o int(); 25 dígitos passam do bigint
    ids=["letras", "sobrescrito", "5000-digitos", "acima-do-bigint"],
)
def test_id_que_nao_e_numero_e_404(tela, parametro, valor):
    assert tela.client.get(URL, {parametro: valor}).status_code == 404


# ─── Endereço ───


@pytest.mark.django_db
def test_endereco_sem_regiao_avisa_e_nao_chama_a_busca(tela, monkeypatch):
    def nao_deveria_ser_chamada(*args, **kwargs):
        raise AssertionError("buscar_fornecedores não pode rodar sem região")

    monkeypatch.setattr("agendamentos.views.buscar_fornecedores", nao_deveria_ser_chamada)
    sem_regiao = endereco_em(tela.cliente, None, apelido="Sítio")

    resposta = tela.client.get(URL, {"endereco": sem_regiao.uuid})

    assert resposta.status_code == 200
    assert "Ainda não atendemos esse endereço." in _html(resposta)
    assert not BuscaSemResultado.objects.exists()


@pytest.mark.django_db
def test_endereco_padrao_define_a_regiao_quando_nada_foi_escolhido_e_o_parametro_escolhe_o_outro(tela):
    """Desde 14/11 a região vem de botão, CEP ou sessão (§3.8.7); o endereço
    padrão é só a conveniência de quem já tem cadastro, e `?endereco=` segue
    valendo. O seletor de endereço de todas as cidades saiu da tela — ele reenviava
    o endereço a cada mudança de pet e desfazia a cidade escolhida por botão. O
    *"Distância a partir de"* (T-039) leva só endereço da cidade buscada: reenviá-lo
    não troca a cidade."""
    cidade_vazia = Regiao.objects.create(nome="Cidade Vazia", uf="SP", tipo=Regiao.Tipo.CIDADE)
    praia = endereco_em(tela.cliente, cidade_vazia, apelido="Praia")

    padrao = _html(tela.client.get(URL))
    escolhido = _html(tela.client.get(URL, {"endereco": praia.uuid}))

    assert "A Móvel" in padrao
    assert "A Móvel" not in escolhido and "Nenhum pet shop atende Cidade Vazia" in escolhido
    assert re.findall(r'name="endereco" value="([^"]+)"', padrao) == [str(tela.endereco.uuid)]
    assert str(praia.uuid) not in padrao


@pytest.mark.django_db
def test_o_endereco_que_vai_ao_carrinho_e_o_da_regiao_buscada(tela):
    cidade_vazia = Regiao.objects.create(nome="Cidade Vazia", uf="SP", tipo=Regiao.Tipo.CIDADE)
    praia = endereco_em(tela.cliente, cidade_vazia, apelido="Praia", padrao=False)
    tela.client.post("/busca/regiao/", {"cidade": str(tela.regiao.uuid)})

    html = _html(tela.client.get(URL))

    assert f"endereco={tela.endereco.uuid}" in html  # o da cidade buscada, não o da Praia
    assert f"endereco={praia.uuid}" not in html


@pytest.mark.django_db
def test_tutor_sem_endereco_na_cidade_buscada_vai_ao_carrinho_sem_endereco_de_outra_cidade(tela):
    """O móvel precisa de um endereço (§3.6.10), mas nunca o de outra cidade: o
    link sai sem `endereco=` e a tela de horário pede um (`_sem_grade`)."""
    cidade_vazia = Regiao.objects.create(nome="Cidade Vazia", uf="SP", tipo=Regiao.Tipo.CIDADE)
    tela.cliente.enderecos.all().delete()
    praia = endereco_em(tela.cliente, cidade_vazia, apelido="Praia")
    tela.client.post("/busca/regiao/", {"cidade": str(tela.regiao.uuid)})

    html = _html(tela.client.get(URL))

    assert "A Móvel" in html and "/carrinho/" in html
    assert f"endereco={praia.uuid}" not in html and "endereco=" not in html


@pytest.mark.django_db
def test_cidade_escolhida_por_botao_vence_o_endereco_padrao_e_nao_e_desfeita_ao_trocar_de_pet(tela):
    cidade_vazia = Regiao.objects.create(nome="Cidade Vazia", uf="SP", tipo=Regiao.Tipo.CIDADE)

    tela.client.post("/busca/regiao/", {"cidade": str(cidade_vazia.uuid)})
    depois_de_trocar_o_pet = _html(tela.client.get(URL, {"pet": tela.pet.uuid}))

    assert "Nenhum pet shop atende Cidade Vazia" in depois_de_trocar_o_pet


@pytest.mark.django_db
def test_endereco_em_cidade_desativada_nao_busca_nem_grava_busca_vazia(tela):
    """Os três caminhos de região descartam cidade desativada — o do endereço
    também, senão cada visita gravaria uma `BuscaSemResultado` (§3.8.2)."""
    cidade_apagada = Regiao.objects.create(nome="Cidade Apagada", uf="SP", tipo=Regiao.Tipo.CIDADE, ativa=False)
    tela.cliente.enderecos.all().delete()
    endereco_em(tela.cliente, cidade_apagada, padrao=True)

    html = _html(tela.client.get(URL))

    assert "Escolha a cidade" in html and "Nenhum pet shop atende" not in html
    assert not BuscaSemResultado.objects.exists()


@pytest.mark.django_db
def test_tutor_sem_endereco_busca_por_cidade_ou_cep(tela):
    tela.cliente.enderecos.all().delete()

    resposta = tela.client.get(URL)

    assert resposta.status_code == 200
    html = _html(resposta)
    assert 'name="cep"' in html and "Escolha a cidade" in html
    assert "ainda não tem endereço" not in html


# ─── Lista vazia ───


@pytest.mark.django_db
def test_lista_vazia_diz_claramente_e_a_busca_grava(tela):
    cidade_vazia = Regiao.objects.create(nome="Cidade Vazia", uf="SP", tipo=Regiao.Tipo.CIDADE)
    endereco = endereco_em(tela.cliente, cidade_vazia, apelido="Praia")

    html = _html(tela.client.get(URL, {"endereco": endereco.uuid}))

    assert "Nenhum pet shop atende Cidade Vazia" in html
    assert BuscaSemResultado.objects.filter(regiao=cidade_vazia).count() == 1


# ─── HTMX: só o fragmento ───


@pytest.mark.django_db
def test_requisicao_htmx_devolve_so_o_fragmento_da_lista(tela):
    resposta = tela.client.get(URL, {"pet": tela.pet.uuid}, HTTP_HX_REQUEST="true")

    html = _html(resposta)
    assert "<html" not in html
    assert "A Móvel" in html
    assert 'hx-swap-oob="true"' in html  # as caixas de serviço acompanham o pet
    assert 'name="servico"' in html
    assert "HX-Request" in resposta["Vary"]


@pytest.mark.django_db
def test_requisicao_htmx_sem_pet_esvazia_as_caixas_de_servico(tela):
    html = _html(tela.client.get(URL, HTTP_HX_REQUEST="true"))

    assert 'hx-swap-oob="true"' in html
    assert 'name="servico"' not in html


@pytest.mark.django_db
def test_navegador_sem_htmx_recebe_a_pagina_inteira(tela):
    resposta = tela.client.get(URL)

    assert "<html" in _html(resposta)
    assert 'hx-swap-oob' not in _html(resposta)
    assert "HX-Request" in resposta["Vary"]


@pytest.mark.django_db
def test_restauracao_de_historico_do_htmx_recebe_a_pagina_inteira(tela):
    """Voltar no navegador re-pede a URL com `HX-Request` E
    `HX-History-Restore-Request` — o fragmento sozinho quebraria a página."""
    resposta = tela.client.get(
        URL, HTTP_HX_REQUEST="true", HTTP_HX_HISTORY_RESTORE_REQUEST="true"
    )

    assert "<html" in _html(resposta)


# ─── Link para o carrinho (a tela é de `test_tela_carrinho.py`) ───


@pytest.mark.django_db
def test_card_leva_ao_carrinho_do_fornecedor_com_a_query_atual(tela):
    html = _html(tela.client.get(URL, {"pet": tela.pet.uuid, "servico": [tela.banho.pk]}))

    link = f"/fornecedores/{tela.fornecedor_a_movel.uuid}/carrinho/?"
    assert link in _card(html, "A Móvel")
    assert f"pet={tela.pet.uuid}" in _card(html, "A Móvel")


@pytest.mark.django_db
def test_carrinho_abre_para_o_cliente(tela):
    resposta = tela.client.get(f"/fornecedores/{tela.fornecedor_a_movel.uuid}/carrinho/")

    assert resposta.status_code == 200
    assert "A Móvel" in _html(resposta)


@pytest.mark.django_db
def test_rotas_do_fornecedor_abrem_pelo_uuid_e_a_pk_ou_uuid_alheio_e_404(tela):
    """O identificador público é o `uuid` (§4.2): a PK sequencial deixou de ser
    rota, e um `uuid` que não é de nenhum fornecedor também é 404."""
    fornecedor = tela.fornecedor_a_movel
    assert tela.client.get(f"/fornecedores/{fornecedor.uuid}/carrinho/").status_code == 200  # controle

    for chave in (fornecedor.pk, uuid.uuid4(), "nao-e-uuid"):
        base = f"/fornecedores/{chave}"
        assert tela.client.get(f"{base}/carrinho/").status_code == 404, chave
        assert tela.client.post(f"{base}/carrinho/pets/", {"pet": tela.pet.uuid}).status_code == 404, chave
        assert tela.client.post(f"{base}/carrinho/pets/{tela.pet.uuid}/").status_code == 404, chave
        assert tela.client.post(f"{base}/carrinho/pets/{tela.pet.uuid}/remover/").status_code == 404, chave
        assert tela.client.get(f"{base}/horario/").status_code == 404, chave
        assert tela.client.post(f"{base}/horario/", {"pet": tela.pet.uuid}).status_code == 404, chave
        assert tela.client.get(f"{base}/confirmar/").status_code == 404, chave


@pytest.mark.django_db
def test_carrinho_de_fornecedor_inativo_e_404_pelo_uuid(tela):
    Fornecedor.objects.filter(pk=tela.fornecedor_a_movel.pk).update(status=Fornecedor.Status.PAUSADO)

    assert tela.client.get(f"/fornecedores/{tela.fornecedor_a_movel.uuid}/carrinho/").status_code == 404


@pytest.mark.django_db
def test_carrinho_exige_cliente(tela, client):
    from contas.models import Membro

    Membro.objects.create(user=tela.user, empresa=tela.empresa_a, papel=Membro.Papel.DONO)
    tela.cliente.delete()

    assert client.get(f"/fornecedores/{tela.fornecedor_a_movel.uuid}/carrinho/").status_code == 403


# ─── Demanda, não requisição (T-057) ───


def _tela_vazia(tela):
    """Duas cidades sem pet shop e o tutor com endereço em cada."""
    a = Regiao.objects.create(nome="Cidade Vazia A", uf="SP", tipo=Regiao.Tipo.CIDADE)
    b = Regiao.objects.create(nome="Cidade Vazia B", uf="SP", tipo=Regiao.Tipo.CIDADE)
    return a, endereco_em(tela.cliente, a, apelido="A"), b, endereco_em(tela.cliente, b, apelido="B")


@pytest.mark.django_db
def test_recarregar_e_trocar_filtro_nao_criam_linha_nova(tela):
    a, end_a, _, _ = _tela_vazia(tela)

    tela.client.get(URL, {"endereco": end_a.uuid})
    tela.client.get(URL, {"endereco": end_a.uuid})  # recarga
    tela.client.get(URL, {"endereco": end_a.uuid, "pet": tela.pet.uuid}, HTTP_HX_REQUEST="true")  # filtro por HTMX
    tela.client.get(URL, {"endereco": end_a.uuid, "pet": tela.pet.uuid, "servico": tela.banho.pk}, HTTP_HX_REQUEST="true")

    assert BuscaSemResultado.objects.filter(regiao=a).count() == 1


@pytest.mark.django_db
def test_outra_regiao_e_outro_dia_criam_linha(tela, relogio):
    """Controle: a trava é por região + dia, não um 'já gravou alguma vez'."""
    a, end_a, b, end_b = _tela_vazia(tela)

    tela.client.get(URL, {"endereco": end_a.uuid})
    tela.client.get(URL, {"endereco": end_b.uuid})
    assert BuscaSemResultado.objects.filter(regiao=a).count() == 1
    assert BuscaSemResultado.objects.filter(regiao=b).count() == 1

    relogio.momento += datetime.timedelta(days=1)
    tela.client.get(URL, {"endereco": end_a.uuid})
    assert BuscaSemResultado.objects.filter(regiao=a).count() == 2


@pytest.mark.django_db
def test_outro_visitante_conta_a_sua_demanda(tela, client):
    """Controle: dois visitantes na mesma região e dia são duas linhas."""
    a, end_a, _, _ = _tela_vazia(tela)
    tela.client.get(URL, {"endereco": end_a.uuid})

    outro = client.__class__()
    outro.force_login(tela.user)
    outro.get(URL, {"endereco": end_a.uuid})

    assert BuscaSemResultado.objects.filter(regiao=a).count() == 2


@pytest.mark.django_db
def test_get_de_carrinho_e_de_escolher_horario_nao_cria_linha_no_banco(tela):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    base = f"/fornecedores/{tela.fornecedor_a_movel.uuid}"
    with CaptureQueriesContext(connection) as consultas:
        tela.client.get(f"{base}/carrinho/")
        tela.client.get(f"{base}/horario/")
    escritas = [
        c["sql"] for c in consultas
        if c["sql"].lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE"))
        and "django_session" not in c["sql"]
    ]
    assert escritas == []
    assert not BuscaSemResultado.objects.exists()


@pytest.mark.django_db
def test_virada_do_dia_e_a_de_parede(tela, relogio):
    """23:59 e 00:01 de São Paulo são dias diferentes, ainda que 02:59 UTC seja o mesmo dia UTC."""
    from tests.apoio_agenda import instante_local

    a, end_a, _, _ = _tela_vazia(tela)
    relogio.momento = instante_local(HOJE, datetime.time(23, 59))
    tela.client.get(URL, {"endereco": end_a.uuid})
    assert BuscaSemResultado.objects.filter(regiao=a).count() == 1
    relogio.momento = instante_local(HOJE + datetime.timedelta(days=1), datetime.time(0, 1))
    tela.client.get(URL, {"endereco": end_a.uuid})
    assert BuscaSemResultado.objects.filter(regiao=a).count() == 2


@pytest.mark.django_db
def test_servico_sem_sessao_grava_sempre(tela):
    from agendamentos.services.busca import buscar_fornecedores

    a, _, _, _ = _tela_vazia(tela)
    buscar_fornecedores(a)
    buscar_fornecedores(a)
    assert BuscaSemResultado.objects.filter(regiao=a).count() == 2


# ─── Pet Móvel por bairro — §3.8.3, pendência 35 (b) (T-082) ───

ALGUNS_BAIRROS = "Atende alguns bairros de Cidade Teste"


def _so_alguns_bairros(tela):
    """O A Móvel troca a cidade inteira pelo Centro; o B continua com a cidade
    inteira. A Vila é da mesma cidade e fica fora da área do A."""
    centro = Regiao.objects.create(nome="Centro", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=tela.regiao)
    vila = Regiao.objects.create(nome="Vila", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=tela.regiao)
    tela.atendimento_a.delete()
    AtendimentoRegiao.objects.create(
        fornecedor=tela.fornecedor_a_movel, regiao=centro, tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL
    )
    return centro, vila


@pytest.mark.django_db
def test_visitante_so_com_a_cidade_ve_atende_alguns_bairros_so_no_cartao_de_quem_atende_alguns(tela):
    """Quadro 19 e B7/B8: a linha fica no cartão do Pet Móvel que declarou só
    alguns bairros; o que atende a cidade inteira não ganha linha nenhuma."""
    _so_alguns_bairros(tela)
    visitante = Client()
    visitante.post("/busca/regiao/", {"cidade": str(tela.regiao.uuid)})

    html = _html(visitante.get(URL))

    assert ALGUNS_BAIRROS in _card(html, "A Móvel")
    assert ALGUNS_BAIRROS not in _card(html, "B Móvel")


@pytest.mark.django_db
def test_com_endereco_o_movel_por_bairro_aparece_sem_a_linha_ou_nao_aparece(tela):
    """Busca com endereço: no bairro declarado o A aparece, sem a linha; na Vila
    ele some. O B (cidade inteira) aparece nos dois."""
    centro, vila = _so_alguns_bairros(tela)
    no_centro = endereco_em(tela.cliente, centro, apelido="Centro")
    na_vila = endereco_em(tela.cliente, vila, apelido="Vila")

    html_centro = _html(tela.client.get(URL, {"endereco": no_centro.uuid}))
    html_vila = _html(tela.client.get(URL, {"endereco": na_vila.uuid}))

    assert 'data-fornecedor="A Móvel"' in html_centro and 'data-fornecedor="B Móvel"' in html_centro
    assert ALGUNS_BAIRROS not in html_centro
    assert 'data-fornecedor="A Móvel"' not in html_vila and 'data-fornecedor="B Móvel"' in html_vila


# ─── T-037 / G54 — o artigo do pet nos textos da busca ───


@pytest.mark.django_db
@pytest.mark.parametrize(("sexo", "artigo"), [("MACHO", "o "), ("FEMEA", "a "), (None, "")])
def test_busca_escreve_o_artigo_do_sexo_do_pet(tela, sexo, artigo):
    from pets.models import Pet

    Pet.objects.filter(pk=tela.pet.pk).update(sexo=sexo)

    html = _html(tela.client.get(URL, {"pet": tela.pet.uuid, "servico": tela.banho.pk}))
    texto = " ".join(re.sub(r"<[^>]+>", " ", html).split())

    assert f"Para {artigo}Thor: R$ 90,00" in texto
    assert f"O que {artigo}Thor precisa?" in texto
