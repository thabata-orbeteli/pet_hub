"""Tela de cadastro do pet (E3.5, `docs/arch/telas.md` §17.11.9) — o que só aparece
no HTML e na porta do servidor: obrigatórios sem pré-marcação, "Faltam {n} respostas.",
mês/ano gravando o dia 1, porte nas bordas, pelagem pela raça, gato só Curto e Longo,
sexo opcional e a recusa de sexo fora das opções (A12)."""

import datetime
import re
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model

from contas.models import PerfilCliente
from nucleo.tempo import hoje_parede
from pets.models import Pet, Raca
from pets.services import PelagemObrigatoria, SexoInvalido, atualizar_pet, criar_pet
from tests.apoio_agenda import criar_agendamento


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
    assert resposta.url == f"/busca/?pet={pet.uuid}"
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


# ─── Editar pet (T-086 · conta-tutor.html 5 e 16 — o mesmo formulário, já preenchido) ───


def _thor(perfil, **campos):
    dados = {
        "cliente": perfil,
        "nome": "Thor",
        "especie": "CAO",
        "raca": _raca("Shih Tzu"),
        "peso_kg": Decimal("4.5"),
        "data_nascimento": datetime.date(2019, 3, 1),
        "sexo": "MACHO",
        "castrado": True,
        "agressivo": False,
        "necessidades_especiais": True,
        "observacoes_permanentes": "Fica nervoso com secador.",
    }
    dados.update(campos)
    return criar_pet(**dados)


def test_editar_abre_o_cadastro_preenchido(tutor, client):
    thor = _thor(tutor)

    html = client.get(f"/pets/{thor.uuid}/").content.decode()

    assert re.search(r"<h1[^>]*>\s*Editar Thor\s*</h1>", html)
    assert f'action="/pets/{thor.uuid}/"' in html and "Salvar alterações" in html
    assert 'href="/conta/#pets"' in html and "Voltar para Minha conta" in html
    assert 'value="Thor"' in html and 'value="4,5"' in html
    assert re.search(rf'<option value="{thor.raca.pk}"[^>]*selected', html)
    assert re.search(r'name="especie" value="CAO" checked', html)
    assert re.search(r'name="pelagem" value="LONGO" checked', html)
    assert re.search(r'<option value="3" selected>Março', html) and 'value="2019"' in html
    for nome, valor in (("sexo", "MACHO"), ("castrado", "SIM"), ("agressivo", "NAO"), ("necessidades_especiais", "SIM"), ("acostumado_banho", "NAO")):
        assert re.search(rf'name="{nome}" value="{valor}" checked', html), nome
    assert "Fica nervoso com secador." in html
    assert "Porte <strong>mini (até 5 kg)</strong>" in html  # o porte do peso gravado, já na abertura


def test_salvar_alteracoes_grava_e_recalcula_o_porte(tutor, client):
    thor = _thor(tutor)
    assert thor.porte == "MINI"  # controle: 4,5 kg, antes

    resposta = client.post(f"/pets/{thor.uuid}/", _dados(peso_kg="12", nome="Thor Bravo", agressivo="SIM"))

    assert resposta.status_code == 302 and resposta["Location"] == "/conta/#pets"
    thor.refresh_from_db()
    assert (thor.nome, thor.peso_kg, thor.porte, thor.agressivo) == ("Thor Bravo", Decimal("12.00"), "MEDIO", True)
    assert Pet.objects.count() == 1
    assert "Alterações salvas." in client.get("/conta/").content.decode()


def test_editar_com_erro_mantem_o_que_foi_digitado_e_nao_grava(tutor, client):
    thor = _thor(tutor)

    html = client.post(f"/pets/{thor.uuid}/", _dados(nome="Thor Novo", peso_kg="x")).content.decode()

    assert "Informe o peso em kg." in html and 'value="Thor Novo"' in html
    assert re.search(r"<h1[^>]*>\s*Editar Thor\s*</h1>", html)  # o título é do pet gravado
    thor.refresh_from_db()
    assert (thor.nome, thor.peso_kg) == ("Thor", Decimal("4.50"))


def test_pet_de_outro_tutor_e_404_e_nada_muda(tutor, client):
    outro = PerfilCliente.objects.create(
        user=get_user_model().objects.create_user(username="outro"), telefone="11999990002"
    )
    rex = _thor(outro, nome="Rex")

    assert client.get(f"/pets/{rex.uuid}/").status_code == 404
    assert client.post(f"/pets/{rex.uuid}/", _dados(nome="Meu agora")).status_code == 404
    rex.refresh_from_db()
    assert (rex.nome, rex.cliente) == ("Rex", outro)


def test_editar_nao_troca_o_dono_por_um_campo(tutor, client):
    thor = _thor(tutor)
    outro = PerfilCliente.objects.create(
        user=get_user_model().objects.create_user(username="outro"), telefone="11999990002"
    )

    client.post(f"/pets/{thor.uuid}/", _dados(cliente=outro.pk))

    thor.refresh_from_db()
    assert thor.cliente == tutor


def test_editar_pet_exige_tutor(client, duas_empresas, tutor):
    thor = _thor(tutor)
    client.logout()
    assert client.get(f"/pets/{thor.uuid}/").status_code == 302
    client.force_login(duas_empresas.membro_dono_a.user)
    assert client.get(f"/pets/{thor.uuid}/").status_code == 403


@pytest.mark.parametrize("caminho", ["/pets/123/", "/pets/nao-e-uuid/"])
def test_editar_com_id_que_nao_e_uuid_e_404(tutor, client, caminho):
    _thor(tutor)

    assert client.get(caminho).status_code == 404


def test_atualizar_pet_recusa_sexo_fora_das_opcoes_na_porta_do_servico(tutor):
    thor = _thor(tutor)

    with pytest.raises(SexoInvalido):
        atualizar_pet(thor, nome="Thor", especie="CAO", raca=_raca("Shih Tzu"), peso_kg=Decimal("8"),
                      data_nascimento=datetime.date(2019, 3, 1), pelagem="LONGO", sexo="OUTRO")  # fmt: skip

    thor.refresh_from_db()
    assert thor.sexo == "MACHO"


def test_atualizar_pet_exige_pelagem_quando_a_raca_nao_sugere(tutor):
    thor = _thor(tutor)

    with pytest.raises(PelagemObrigatoria):
        atualizar_pet(thor, nome="Thor", especie="CAO", raca=_raca("SRD"), peso_kg=Decimal("8"),
                      data_nascimento=datetime.date(2019, 3, 1), pelagem=None)  # fmt: skip

    thor.refresh_from_db()
    assert thor.raca == _raca("Shih Tzu")


def test_atualizar_pet_nunca_troca_o_dono(tutor):
    """O dono do pet não é um campo da edição (§16.1): a porta do serviço recusa."""
    thor = _thor(tutor)
    outro = PerfilCliente.objects.create(
        user=get_user_model().objects.create_user(username="outro"), telefone="11999990002"
    )

    with pytest.raises(TypeError):
        atualizar_pet(thor, nome="Thor", especie="CAO", raca=_raca("Shih Tzu"), peso_kg=Decimal("8"),
                      data_nascimento=datetime.date(2019, 3, 1), pelagem="LONGO", cliente=outro)  # fmt: skip

    thor.refresh_from_db()
    assert thor.cliente == tutor


def test_editar_o_pet_nao_muda_a_reserva_ja_feita(client, agenda):
    """A âncora é o que foi combinado (§4.17): a reserva guarda o snapshot do atendimento
    (§3.6.2) — editar o peso, o porte e a pelagem depois não muda o que ela diz nem o valor."""
    inicio = datetime.datetime(2026, 9, 21, 14, tzinfo=datetime.UTC)
    agendamento = criar_agendamento(
        agenda, inicio, inicio + datetime.timedelta(hours=1), profissional=agenda.profissional_a, valor_centavos=9000
    )
    agendamento.refresh_from_db()  # o que o banco guardou, não o que o helper passou
    antes = (agendamento.peso_kg, agendamento.porte, agendamento.pelagem, agendamento.valor_centavos)
    client.force_login(agenda.cliente.user)

    resposta = client.post(
        f"/pets/{agenda.pet.uuid}/",
        _dados(raca=_raca("Labrador Retriever").pk, peso_kg="8", pelagem="DUPLO", nome="Thor"),
    )

    assert resposta.status_code == 302
    agenda.pet.refresh_from_db()
    assert (agenda.pet.peso_kg, agenda.pet.porte) == (Decimal("8.00"), "PEQUENO")  # controle: o pet mudou
    agendamento.refresh_from_db()
    assert (agendamento.peso_kg, agendamento.porte, agendamento.pelagem, agendamento.valor_centavos) == antes
