"""Tela de cadastro do pet (E3.5, `docs/arch/telas.md` §17.11.9) — o que só aparece
no HTML e na porta do servidor: obrigatórios sem pré-marcação, "Faltam {n} respostas.",
mês/ano gravando o dia 1, porte nas bordas, pelagem pela raça, gato só Curto e Longo,
sexo opcional e a recusa de sexo fora das opções (A12)."""

import datetime
import re

import pytest
from django.contrib.auth import get_user_model

from contas.models import PerfilCliente
from nucleo.tempo import hoje_parede
from pets.models import Pet, Raca
from pets.services import SexoInvalido, criar_pet


@pytest.fixture
def tutor(db, client):
    user = get_user_model().objects.create_user(username="tutor-cadastro")
    perfil = PerfilCliente.objects.create(user=user, telefone="11999990001")
    client.force_login(user)
    return perfil


def _raca(nome, especie="CAO"):
    return Raca.objects.get(nome=nome, especie=especie)


def _dados(**mudancas):
    dados = {
        "especie": "CAO",
        "nome": "Thor",
        "raca": _raca("Shih Tzu").pk,
        "peso_kg": "8",
        "pelagem": "LONGO",
        "nascimento_mes": "3",
        "nascimento_ano": "2019",
        "agressivo": "NAO",
        "necessidades_especiais": "NAO",
    }
    dados.update(mudancas)
    return {k: v for k, v in dados.items() if v is not None}


def _post(client, **mudancas):
    return client.post("/pets/novo/", _dados(**mudancas))


def test_pagina_abre_sem_nada_marcado_nas_perguntas_obrigatorias(tutor, client):
    html = client.get("/pets/novo/").content.decode()
    assert "Cadastrar pet" in html
    for nome in ("agressivo", "necessidades_especiais"):
        trecho = re.findall(rf'<input type="radio" name="{nome}"[^>]*>', html)
        assert len(trecho) == 2 and not any("checked" in t for t in trecho)


def test_visitante_vai_para_o_login(client, db):
    assert client.get("/pets/novo/").status_code == 302


def test_salva_e_volta_a_busca_com_o_pet_escolhido(tutor, client):
    resposta = _post(client, sexo="MACHO", castrado="SIM", problema_saude="Cardíaco")
    pet = Pet.objects.get(cliente=tutor)
    assert resposta.status_code == 302
    assert resposta.url == f"/busca/?pet={pet.pk}"
    assert (pet.sexo, pet.castrado, pet.acostumado_banho, pet.problema_saude) == ("MACHO", True, False, "Cardíaco")
    seguinte = client.get(resposta.url)
    assert "Thor cadastrado. Os preços já são para ele." in seguinte.content.decode()


def test_nascimento_por_mes_e_ano_grava_o_dia_1(tutor, client):
    _post(client, nascimento_mes="3", nascimento_ano="2019")
    assert Pet.objects.get().data_nascimento == datetime.date(2019, 3, 1)


@pytest.mark.parametrize(
    ("peso", "porte"),
    [("9,99", "PEQUENO"), ("10", "MEDIO"), ("10,00", "MEDIO")],
)
def test_porte_nas_bordas(tutor, client, peso, porte):
    _post(client, peso_kg=peso, raca=_raca("SRD").pk, pelagem="CURTO")
    assert Pet.objects.get().porte == porte


def test_porte_aparece_embaixo_do_peso_com_a_faixa(tutor, client):
    html = client.get("/pets/porte/", {"especie": "CAO", "peso_kg": "8"}).content.decode()
    assert "pequeno (5 a 10 kg)" in html
    assert "medio" not in client.get("/pets/porte/", {"especie": "CAO", "peso_kg": "abc"}).content.decode().lower()


def test_porte_de_gato_usa_a_regua_felina(tutor, client):
    html = client.get("/pets/porte/", {"especie": "GATO", "peso_kg": "4,5"}).content.decode()
    assert "médio" in html and "4 a 7 kg" in html


def test_bravo_e_necessidades_sem_resposta_contam_nas_faltas(tutor, client):
    resposta = _post(client, agressivo=None, necessidades_especiais=None)
    html = resposta.content.decode()
    assert resposta.status_code == 200
    assert "Faltam 2 respostas." in html
    assert not Pet.objects.exists()
    assert html.count("Responda sim ou não.") == 2


def test_erro_mantem_o_que_ja_foi_preenchido(tutor, client):
    html = _post(client, agressivo=None, nome="Mel").content.decode()
    assert 'value="Mel"' in html


def test_peso_invalido_e_recusado_sem_500(tutor, client):
    for peso in ("", "abc", "0", "-3", "1000", "NaN", "1e999"):
        html = _post(client, peso_kg=peso).content.decode()
        assert "Informe o peso em kg." in html, peso
    assert not Pet.objects.exists()


def test_nascimento_no_futuro_ou_sem_ano_e_recusado(tutor, client):
    futuro = hoje_parede().year + 1
    assert "Confira o mês e o ano." in _post(client, nascimento_ano=str(futuro)).content.decode()
    assert "Informe o mês e o ano." in _post(client, nascimento_ano="").content.decode()
    assert "Informe o mês e o ano." in _post(client, nascimento_mes="13").content.decode()
    assert not Pet.objects.exists()


def test_pelagem_sugerida_pela_raca_vale_quando_nao_vem(tutor, client):
    _post(client, pelagem=None)  # Shih Tzu sugere LONGO
    assert Pet.objects.get().pelagem == "LONGO"


def test_srd_sem_sugestao_exige_pelagem(tutor, client):
    html = _post(client, raca=_raca("SRD").pk, pelagem=None).content.decode()
    assert "Escolha a pelagem." in html
    assert not Pet.objects.exists()


def test_gato_so_tem_curto_e_longo(tutor, client):
    html = _post(client, especie="GATO", raca=_raca("SRD", "GATO").pk, pelagem="DUPLO").content.decode()
    assert "Escolha a pelagem." in html
    _post(client, especie="GATO", raca=_raca("SRD", "GATO").pk, pelagem="CURTO", peso_kg="4,5")
    assert Pet.objects.get().pelagem == "CURTO"
    pagina = client.get("/pets/novo/").content.decode()
    gato = re.findall(r'<label data-especie="GATO"', pagina)
    assert len(gato) == 2


def test_raca_de_outra_especie_ou_inexistente_e_recusada(tutor, client):
    for raca in (_raca("SRD", "GATO").pk, "999999", "abc", ""):
        assert "Escolha a raça." in _post(client, raca=raca).content.decode(), raca
    assert not Pet.objects.exists()


def test_sexo_e_opcional_e_fora_das_opcoes_e_recusado(tutor, client):
    _post(client)
    assert Pet.objects.get().sexo is None
    assert "Escolha uma das opções." in _post(client, sexo="OUTRO").content.decode()
    assert Pet.objects.count() == 1


def test_pet_nasce_do_tutor_logado_nunca_de_um_campo(tutor, client, db):
    outro = PerfilCliente.objects.create(
        user=get_user_model().objects.create_user(username="outro"), telefone="11999990002"
    )
    _post(client, cliente=outro.pk)
    assert Pet.objects.get().cliente == tutor


def test_criar_pet_recusa_sexo_fora_das_opcoes_na_porta_do_servico(tutor):
    with pytest.raises(SexoInvalido):
        criar_pet(
            cliente=tutor,
            nome="Rex",
            especie="CAO",
            raca=_raca("SRD"),
            peso_kg="8",
            data_nascimento=datetime.date(2020, 1, 1),
            pelagem="CURTO",
            sexo="OUTRO",
        )
    assert not Pet.objects.exists()


def test_respostas_sim_sao_gravadas_como_sim(tutor, client):
    _post(client, agressivo="SIM", necessidades_especiais="SIM", sexo="FEMEA")
    pet = Pet.objects.get()
    assert (pet.agressivo, pet.necessidades_especiais, pet.sexo) == (True, True, "FEMEA")


def test_pelagem_escolhida_vence_a_sugestao_da_raca(tutor, client):
    _post(client, pelagem="CURTO")  # Shih Tzu sugere LONGO
    assert Pet.objects.get().pelagem == "CURTO"


def test_faltas_contam_todo_campo_com_erro_e_devolvem_a_resposta_dada(tutor, client):
    html = _post(client, agressivo=None, peso_kg="x", necessidades_especiais="SIM").content.decode()
    assert "Faltam 2 respostas." in html
    assert re.search(r'name="necessidades_especiais" value="SIM" checked', html)


def test_peso_do_gato_nas_bordas(tutor, client):
    for peso, esperado in (("3,99", "PEQUENO"), ("4", "MEDIO"), ("7", "GRANDE")):
        Pet.objects.all().delete()
        _post(client, especie="GATO", raca=_raca("SRD", "GATO").pk, pelagem="CURTO", peso_kg=peso)
        assert Pet.objects.get().porte == esperado


def test_visitante_nao_posta_nem_ve_o_porte(client, db):
    assert client.post("/pets/novo/", _dados()).status_code == 302
    assert client.get("/pets/porte/").status_code == 302
    assert not Pet.objects.exists()


def test_srd_aparece_como_sem_raca_definida(tutor, client):
    assert "Sem raça definida</option>" in client.get("/pets/novo/").content.decode()
