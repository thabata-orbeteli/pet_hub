"""T-081 — a PK sequencial da parada do Pet Móvel, do pet e do endereço do tutor não sai
mais no HTML nem nas rotas da busca, do carrinho e do horário: no lugar vai o `uuid`
público (`ModeloBase.uuid`), como o `Fornecedor` desde a T-052 (`architecture.md`
§4.2). O dono já era conferido (§16.1); o risco é a sequência revelar o tamanho da
plataforma.

O que se prova aqui: (1) o HTML de cada tela não leva identificador desses três
que não seja uuid; (2) cada porta recusa a PK com 404 e aceita o uuid (controle);
(3) o carrinho e a escolha que já estavam na sessão — que guarda a PK, do lado do
servidor — continuam valendo. O dono alheio pelo uuid tem os testes de cada tela
(`test_tela_carrinho`, `test_tela_horario`, `test_tela_horario_fixo`,
`test_tela_busca`, `test_tela_taxi_dog`)."""

import datetime
import re
import uuid

import pytest

from nucleo.tempo import fuso_parede
from tests import test_tela_busca, test_tela_horario, test_tela_horario_fixo, test_tela_taxi_dog

# As fixtures de cada tela, reaproveitadas: o cenário é o mesmo que os testes dela usam.
tela = test_tela_busca.tela
horario = test_tela_horario.horario
abertas = test_tela_horario.abertas
fixo = test_tela_horario_fixo.fixo
loja = test_tela_taxi_dog.loja
URL_BUSCA = test_tela_busca.URL

SEGUNDA = datetime.date(2026, 9, 21)  # o relógio da `agenda` está em 16/09 (quarta)


def _base(fornecedor):
    return f"/fornecedores/{fornecedor.uuid}"


def _carrinho(fornecedor):
    return f"{_base(fornecedor)}/carrinho/"


def _horario(fornecedor):
    return f"{_base(fornecedor)}/horario/"


def _pronto(ns, *pets):
    for pet in pets:
        ns.client.post(f"{_carrinho(ns.fornecedor)}pets/", {"pet": pet.uuid})
        ns.client.post(f"{_carrinho(ns.fornecedor)}pets/{pet.uuid}/", {"servico": [ns.banho.pk]})


def _html(resposta):
    assert resposta.status_code == 200
    return resposta.content.decode()


# Todo lugar do HTML do tutor onde pet, endereço ou parada aparecem por identificador.
PADROES = (
    r'name="(?:pet|endereco|parada)" value="([^"]*)"',
    r'data-parada="([^"]*)"',
    r"/carrinho/pets/([^/\"]+)/",
    r'(?:id|for)="(?:bloco|preview|observacao)-([^"]*)"',
    r'hx-target="#preview-([^"]*)"',
    r"[?&](?:amp;)?(?:pet|endereco)=([^&\"]*)",
)


def _identificadores(html):
    """Os valores de todos os `PADROES`, mais as opções do `<select name="pet">` da
    busca (o *"Sem pet"* tem valor vazio e não entra)."""
    valores = [v for padrao in PADROES for v in re.findall(padrao, html)]
    for select in re.findall(r'<select name="pet".*?</select>', html, re.S):
        valores += [v for v in re.findall(r'<option value="([^"]*)"', select) if v]
    return valores


def _so_uuids(html, *esperados):
    """Nenhum identificador do HTML é PK, e os `esperados` estão lá — sem o controle,
    um HTML sem identificador nenhum passaria."""
    valores = _identificadores(html)
    nao_uuid = []
    for valor in valores:
        try:
            uuid.UUID(valor)
        except ValueError:
            nao_uuid.append(valor)
    assert not nao_uuid, f"identificador que não é uuid no HTML: {nao_uuid}"
    for objeto in esperados:
        assert str(objeto.uuid) in valores, f"{objeto!r} não está no HTML pelo uuid"
    return valores


# ─── (1) O HTML não leva a PK ───


@pytest.mark.django_db
def test_html_do_carrinho_do_movel_so_tem_uuid(horario):
    """O bloco do Thor (rotas, ids, alvo do HTMX), o *"Adicionar"* da Mel e os
    endereços do atendimento."""
    _pronto(horario, horario.pet)

    html = _html(horario.client.get(_carrinho(horario.fornecedor)))

    _so_uuids(html, horario.pet, horario.mel, horario.endereco)


@pytest.mark.django_db
def test_html_do_horario_do_movel_so_tem_uuid(horario, abertas):
    _pronto(horario, horario.pet, horario.mel)

    html = _html(horario.client.get(_horario(horario.fornecedor)))

    _so_uuids(html, horario.pet, horario.mel, abertas.dupla)


@pytest.mark.django_db
def test_html_do_horario_do_pet_shop_so_tem_uuid(fixo):
    _pronto(fixo, fixo.thor, fixo.mel)

    html = _html(fixo.client.get(_horario(fixo.fornecedor), {"dia": SEGUNDA.isoformat()}))

    _so_uuids(html, fixo.thor, fixo.mel)


@pytest.mark.django_db
def test_html_do_ida_e_volta_so_tem_uuid(loja):
    _pronto(loja, loja.pet)
    loja.client.post(f"{_carrinho(loja.fornecedor)}ida-e-volta/", {"taxi_dog": "1", "endereco": str(loja.casa.uuid)})

    html = _html(loja.client.get(_carrinho(loja.fornecedor)))

    _so_uuids(html, loja.pet, loja.casa)


@pytest.mark.django_db
def test_html_da_busca_so_tem_uuid(tela):
    """O *"Para quem?"* e o link *"Ver serviços"* de cada card (pet e endereço)."""
    html = _html(tela.client.get(URL_BUSCA, {"pet": tela.pet.uuid, "endereco": tela.endereco.uuid}))

    _so_uuids(html, tela.pet, tela.endereco)
    assert "Ver serviços" in html  # controle: há card, e o link dele foi conferido


# ─── (2) A PK é 404 em cada porta; o uuid funciona ───


@pytest.mark.django_db
def test_busca_recusa_a_pk_do_pet_e_do_endereco(tela):
    assert tela.client.get(URL_BUSCA, {"pet": tela.pet.pk}).status_code == 404
    assert tela.client.get(URL_BUSCA, {"endereco": tela.endereco.pk}).status_code == 404
    assert tela.client.get(URL_BUSCA, {"pet": tela.pet.uuid}).status_code == 200  # controle
    assert tela.client.get(URL_BUSCA, {"endereco": tela.endereco.uuid}).status_code == 200  # controle


@pytest.mark.django_db
def test_link_do_carrinho_recusa_a_pk_e_nada_entra(horario):
    url = _carrinho(horario.fornecedor)

    assert horario.client.get(url, {"pet": horario.pet.pk}).status_code == 404
    assert horario.client.get(url, {"endereco": horario.endereco.pk}).status_code == 404
    assert f"carrinho:{horario.fornecedor.uuid}" not in horario.client.session

    assert horario.client.get(url, {"pet": horario.pet.uuid}).status_code == 302  # controle
    assert horario.client.session[f"carrinho:{horario.fornecedor.uuid}"]["pets"][0]["pet"] == horario.pet.pk


@pytest.mark.django_db
def test_formularios_do_carrinho_recusam_a_pk(horario):
    url = _carrinho(horario.fornecedor)

    assert horario.client.post(f"{url}pets/", {"pet": horario.pet.pk}).status_code == 404
    assert f"carrinho:{horario.fornecedor.uuid}" not in horario.client.session
    assert horario.client.post(f"{url}pets/", {"pet": horario.pet.uuid}).status_code == 302  # controle

    servico = {"servico": [horario.banho.pk]}
    assert horario.client.post(f"{url}pets/{horario.pet.pk}/", servico).status_code == 404
    assert horario.client.post(f"{url}pets/{horario.pet.uuid}/", servico).status_code == 302  # controle

    assert horario.client.post(f"{url}pets/{horario.pet.pk}/remover/").status_code == 404
    assert len(horario.client.session[f"carrinho:{horario.fornecedor.uuid}"]["pets"]) == 1  # continua lá
    assert horario.client.post(f"{url}pets/{horario.pet.uuid}/remover/").status_code == 302  # controle


@pytest.mark.django_db
def test_ida_e_volta_recusa_a_pk_do_endereco(loja):
    _pronto(loja, loja.pet)
    ida_e_volta = f"{_carrinho(loja.fornecedor)}ida-e-volta/"

    assert loja.client.post(ida_e_volta, {"taxi_dog": "1", "endereco": loja.casa.pk}).status_code == 404
    assert "endereco" not in loja.client.session[f"carrinho:{loja.fornecedor.uuid}"]
    assert loja.client.post(ida_e_volta, {"taxi_dog": "1", "endereco": loja.casa.uuid}).status_code == 302
    assert loja.client.session[f"carrinho:{loja.fornecedor.uuid}"]["endereco"] == loja.casa.pk  # controle


@pytest.mark.django_db
def test_endereco_do_atendimento_do_movel_recusa_a_pk(horario):
    _pronto(horario, horario.pet)
    url = f"{_carrinho(horario.fornecedor)}endereco/"

    assert horario.client.post(url, {"endereco": horario.endereco.pk}).status_code == 404
    assert "endereco" not in horario.client.session[f"carrinho:{horario.fornecedor.uuid}"]
    assert horario.client.post(url, {"endereco": horario.endereco.uuid}).status_code == 302  # controle


@pytest.mark.django_db
def test_horario_do_movel_recusa_a_pk_da_parada_do_pet_e_do_endereco(horario, abertas):
    _pronto(horario, horario.pet)
    url = _horario(horario.fornecedor)

    assert horario.client.get(url, {"endereco": horario.endereco.pk}).status_code == 404
    assert horario.client.get(url, {"endereco": horario.endereco.uuid}).status_code == 302  # controle

    pk_da_parada = {"parada": abertas.terca.pk, "pet": [horario.pet.uuid]}
    pk_do_pet = {"parada": abertas.terca.uuid, "pet": [horario.pet.pk]}
    assert horario.client.post(url, pk_da_parada).status_code == 404
    assert horario.client.post(url, pk_do_pet).status_code == 404
    assert "escolha" not in horario.client.session[f"carrinho:{horario.fornecedor.uuid}"]

    assert horario.client.post(url, {"parada": abertas.terca.uuid, "pet": [horario.pet.uuid]}).status_code == 302
    assert "escolha" in horario.client.session[f"carrinho:{horario.fornecedor.uuid}"]  # controle


@pytest.mark.django_db
def test_horario_do_pet_shop_recusa_a_pk_do_pet(fixo):
    _pronto(fixo, fixo.thor)
    inicio = datetime.datetime.combine(SEGUNDA, datetime.time(9), tzinfo=fuso_parede()).isoformat()
    url = _horario(fixo.fornecedor)

    assert fixo.client.post(url, {"inicio": inicio, "arranjo": "so", "pet": [fixo.thor.pk]}).status_code == 404
    assert "escolha" not in fixo.client.session[f"carrinho:{fixo.fornecedor.uuid}"]
    assert fixo.client.post(url, {"inicio": inicio, "arranjo": "so", "pet": [fixo.thor.uuid]}).status_code == 302
    assert "escolha" in fixo.client.session[f"carrinho:{fixo.fornecedor.uuid}"]  # controle


# ─── (3) O que já estava na sessão continua ───


@pytest.mark.django_db
def test_escolha_do_movel_guardada_antes_da_troca_continua_valendo(horario, abertas):
    """A sessão guarda a PK (do lado do servidor, nunca no HTML) — o formato não
    mudou, então o carrinho e a escolha de quem estava no meio do agendamento no
    deploy seguem lá. A sessão é escrita à mão, como a de antes da T-081."""
    sessao = horario.client.session
    sessao[f"carrinho:{horario.fornecedor.uuid}"] = {
        "pets": [{"pet": horario.pet.pk, "servicos": [horario.banho.pk], "observacao": ""}],
        "endereco": horario.endereco.pk,
        "escolha": {"parada": abertas.terca.pk, "pets": [horario.pet.pk], "endereco": horario.endereco.pk},
    }
    sessao.save()

    html = _html(horario.client.get(_horario(horario.fornecedor)))

    li = html[html.index(f'data-parada="{abertas.terca.uuid}"') :]
    assert li.split(">", 1)[0].count('aria-current="true"') == 1  # a parada escolhida segue marcada
    assert html.count('aria-current="true"') == 1
