"""T-093 — as telas do fechamento do dia nos mocks da pendência 39 (`architecture.md`
G136 (c), (d) · `docs/arch/telas.md` §17.11.17 · `painel-fechar-relatorio-confiabilidade.html`
Q3a–Q3c · `tutor-agendamentos.html` Ma–Mc, M2, Na–Nc, N2–N4).

O cenário é o da T-035 (`tests/test_fechar_o_dia.py`): no dia fechado, Thor às 10h e Mel
às 11h com a Amanda (pagos, uma reserva de R$ 180,00) e Rex às 10h com o Rafael
(aguardando o Pix).
"""

import datetime
import re

import pytest
from django.urls import reverse

from agendamentos.models import Reserva, ReservaFechada
from agendamentos.services import devolucao_pix
from agendamentos.services import fechamento as f
from agendamentos.services import pagina_do_fechamento
from agendamentos.services.remarcacao import MovimentoFixo, MovimentoMovel
from agendamentos.views_fechamento import _como_vao_os_pets
from fornecedores.models import Fornecedor
from tests import test_fechar_o_dia as t035
from tests.test_fechar_o_dia import SAUDE, _rf, _texto, fechar
from nucleo.templatetags.apresentacao import ate_o_dia, dia, entre, quando
from nucleo.tempo import fuso_parede
from tests.test_reserva import DIA

fixo = t035.fixo
cenario = t035.cenario

TELEFONE_DA_LOJA = "1144445555"


def _bloco(html, nome):
    """O HTML do bloco `data-bloco="{nome}"` da página do fechamento, ou ""."""
    achado = re.search(rf'<section[^>]*data-bloco="{nome}".*?</section>', html, re.S)
    return achado.group(0) if achado else ""


def _cartao(html):
    achado = re.search(r"<section[^>]*data-devolver.*?</section>", html, re.S)
    return achado.group(0) if achado else ""


@pytest.fixture
def dono(client, cenario):
    client.force_login(cenario.dono.user)
    return client


@pytest.fixture
def tutor(client, cenario):
    client.force_login(cenario.cliente.user)
    return client


def _url_outro(cenario):
    return reverse("outro_horario", args=[cenario.paga.uuid])


# ─── (b) "Prefiro a devolução" pede confirmação ───


@pytest.mark.django_db
def test_prefiro_a_devolucao_sem_a_confirmacao_nao_grava_nada(tutor, cenario):
    fechar(cenario)
    url = _url_outro(cenario)

    primeiro_toque = tutor.get(url, {"devolucao": "1"})
    post_sem_confirmar = tutor.post(url, {"acao": "devolucao"})

    for resposta in (primeiro_toque, post_sem_confirmar):
        assert resposta.status_code == 200
        texto = _texto(resposta.content.decode())
        assert "Prefere a devolução?" in texto
        assert "Não dá para desfazer. Depois disso, outro horário é um agendamento novo, com Pix novo." in texto
        assert "devolve pelo Pix R$ 180,00" in texto
        assert f'href="{url}"' in resposta.content.decode()  # "Voltar aos horários"
    rf = _rf(cenario.paga)
    assert rf.desfecho == ReservaFechada.Desfecho.AGUARDANDO
    assert rf.decidido_em is None


@pytest.mark.django_db
def test_voltar_aos_horarios_nao_muda_nada_e_mostra_os_horarios(tutor, cenario):
    fechar(cenario)
    tutor.get(_url_outro(cenario), {"devolucao": "1"})

    html = tutor.get(_url_outro(cenario)).content.decode()

    assert "data-confirmar-devolucao" not in html
    assert "data-horario" in html
    assert 'href="?devolucao=1"' in html  # o "Prefiro a devolução" só abre a confirmação
    assert _rf(cenario.paga).desfecho == ReservaFechada.Desfecho.AGUARDANDO


@pytest.mark.django_db
def test_so_o_confirmar_grava_a_devolucao_pedida(tutor, cenario):
    fechar(cenario)

    resposta = tutor.post(_url_outro(cenario), {"acao": "devolucao", "confirmado": "1"})

    assert resposta.status_code == 302
    assert _rf(cenario.paga).desfecho == ReservaFechada.Desfecho.DEVOLUCAO_PEDIDA


@pytest.mark.django_db
def test_confirmar_depois_do_prazo_recusa_com_a_mensagem(tutor, cenario, relogio):
    fechamento = fechar(cenario)
    relogio.momento = fechamento.remarcar_ate

    resposta = tutor.post(_url_outro(cenario), {"acao": "devolucao", "confirmado": "1"})

    assert resposta.status_code == 409
    texto = _texto(resposta.content.decode())
    assert f.MENSAGEM_PRAZO_PASSOU in texto
    assert "Prefere a devolução?" not in texto
    assert _rf(cenario.paga).desfecho == ReservaFechada.Desfecho.AGUARDANDO


@pytest.mark.django_db
def test_confirmar_depois_de_remarcar_recusa_com_a_mensagem(tutor, cenario):
    fechar(cenario)
    rf = _rf(cenario.paga)
    f.remarcar_com_o_pix(rf, f.horarios_para_remarcar(rf)[0][0], ator_user=cenario.cliente.user)

    resposta = tutor.post(_url_outro(cenario), {"acao": "devolucao", "confirmado": "1"})

    assert resposta.status_code == 409
    assert f.MENSAGEM_JA_REMARCOU in _texto(resposta.content.decode())
    assert _rf(cenario.paga).desfecho == ReservaFechada.Desfecho.REMARCOU


@pytest.mark.django_db
def test_depois_do_prazo_o_primeiro_toque_nao_abre_a_confirmacao(tutor, cenario, relogio):
    fechamento = fechar(cenario)
    relogio.momento = fechamento.remarcar_ate

    texto = _texto(tutor.get(_url_outro(cenario), {"devolucao": "1"}).content.decode())

    assert "Prefere a devolução?" not in texto
    assert "O prazo para escolher outro horário acabou." in texto
    assert "Agendar de novo" in texto


# ─── A linha dos pets em cada horário (Na, Nb) ───


@pytest.mark.django_db
def test_cada_horario_diz_como_os_pets_vao(tutor, cenario):
    fechar(cenario)

    html = tutor.get(_url_outro(cenario)).content.decode()

    linhas = re.findall(r"data-pets-no-horario>([^<]*)<", html)
    assert linhas
    assert all(re.fullmatch(r"Thor entre \S+ e \S+ · Mel em seguida", linha) for linha in linhas)


def _pet(nome):
    return type("Pet", (), {"nome": nome})()


def _agendamento(nome, inicio):
    return type("Agendamento", (), {"pet": _pet(nome), "inicio": inicio})()


def test_a_linha_dos_pets_no_pet_shop_e_no_pet_movel():
    nove = datetime.datetime(2026, 9, 24, 12, 0, tzinfo=datetime.UTC)  # 9h em São Paulo
    dez = nove + datetime.timedelta(hours=1)
    thor, lulu = _agendamento("Thor", nove), _agendamento("Lulu", dez)

    # Pet Shop: o início de cada pet vem do plano.
    assert _como_vao_os_pets(nove, [MovimentoFixo(thor, nove, None)]) == ""
    assert _como_vao_os_pets(nove, [MovimentoFixo(thor, nove, None), MovimentoFixo(lulu, dez, None)]) == (
        "Thor entre 9h e 9h10 · Lulu em seguida"
    )
    assert _como_vao_os_pets(nove, [MovimentoFixo(thor, nove, None), MovimentoFixo(lulu, nove, None)]) == (
        "Thor e Lulu ao mesmo tempo"
    )
    # Pet Móvel: uma vaga, a ordem da reserva.
    assert _como_vao_os_pets(nove, [MovimentoMovel(thor, None), MovimentoMovel(lulu, None)]) == (
        "Thor entre 9h e 9h10 · Lulu em seguida"
    )


# ─── (a) A página do fechamento em três blocos ───


@pytest.mark.django_db
def test_logo_depois_de_fechar_quem_pagou_aguarda_e_quem_nao_pagou_nao_tem_nada(dono, cenario):
    lista = f.atingidos(cenario.fornecedor, DIA)
    resposta = dono.post(
        reverse("fechar_o_dia"),
        {"unidade": cenario.fornecedor.uuid, "dia": DIA.isoformat(), "motivo": SAUDE, "pet": lista.uuids,
         "devolver": lista.devolver_centavos},
        follow=True,
    )

    html = resposta.content.decode()
    texto = _texto(html)
    # (d) — G136 (c): o aviso simulado não é "avisados".
    assert "Agenda fechada. 2 clientes vão ver o aviso no app." in texto
    assert "avisado" not in texto
    # Sem nada a devolver ainda: o cartão vazio não aparece.
    assert "data-devolver" not in html
    aguardando = _bloco(html, "aguardando")
    assert f'data-reserva-fechada="{_rf(cenario.paga).uuid}"' in aguardando
    assert "Pix de R$ 180,00" in _texto(aguardando)
    assert "Thor e Mel" in _texto(aguardando)
    assert f"sem custo até {quando(_rf(cenario.paga).fechamento.remarcar_ate)} ." in _texto(aguardando)
    assert f'href="tel:{cenario.cliente.telefone}"' in aguardando
    sem_nada = _bloco(html, "sem-nada")
    assert f'data-reserva-fechada="{_rf(cenario.aguardando).uuid}"' in sem_nada
    assert 'data-selo="nao-tinha-pago"' in sem_nada
    assert "Motivo: Saúde" in texto


@pytest.mark.django_db
def test_um_cliente_so_le_no_singular(dono, cenario):
    """Das 11h às 12h só a Mel (da Amanda) é atingida: um cliente."""
    lista = f.atingidos(cenario.fornecedor, DIA, datetime.time(11), datetime.time(12))
    resposta = dono.post(
        reverse("fechar_o_dia"),
        {"unidade": cenario.fornecedor.uuid, "dia": DIA.isoformat(), "periodo": "1", "de": "11:00", "ate": "12:00",
         "motivo": SAUDE, "pet": lista.uuids, "devolver": lista.devolver_centavos},
        follow=True,
    )

    assert ReservaFechada.objects.count() == 1
    assert "Agenda fechada. 1 cliente vai ver o aviso no app." in _texto(resposta.content.decode())


@pytest.mark.django_db
def test_a_devolucao_pedida_vai_ao_cartao_e_a_devolvida_fica_de_vez(dono, cenario, relogio):
    fechamento = fechar(cenario)
    rf = _rf(cenario.paga)
    f.preferir_devolucao(rf)
    url = reverse("fechamento", args=[fechamento.uuid])

    html = dono.get(url).content.decode()
    assert f'data-devolver-linha="{rf.uuid}"' in _cartao(html)
    assert _bloco(html, "aguardando") == ""  # bloco vazio não aparece
    assert f'data-reserva-fechada="{rf.uuid}"' not in html  # uma reserva, um bloco

    f.registrar_devolucao(cenario.dono, rf.uuid, 15000)
    relogio.momento += datetime.timedelta(days=3)  # passou a meia-noite

    depois = dono.get(url).content.decode()
    assert f'data-devolvida="{rf.uuid}"' in _cartao(depois)
    assert "Tudo devolvido." in _texto(depois)
    assert "meia-noite" not in _texto(depois)
    # A agenda é o recibo do dia: lá ela já saiu.
    assert f'data-devolvida="{rf.uuid}"' not in dono.get(reverse("agenda_do_dia")).content.decode()


@pytest.mark.django_db
def test_depois_do_prazo_quem_nao_escolheu_passa_ao_cartao(dono, cenario, relogio):
    fechamento = fechar(cenario)
    relogio.momento = fechamento.remarcar_ate

    html = dono.get(reverse("fechamento", args=[fechamento.uuid])).content.decode()

    assert f'data-devolver-linha="{_rf(cenario.paga).uuid}"' in _cartao(html)
    assert _bloco(html, "aguardando") == ""


@pytest.mark.django_db
def test_quem_remarcou_fica_sem_nada_a_devolver_com_o_horario_novo(dono, cenario):
    fechamento = fechar(cenario)
    rf = _rf(cenario.paga)
    inicio = f.horarios_para_remarcar(rf)[0][0]
    f.remarcar_com_o_pix(rf, inicio, ator_user=cenario.cliente.user)

    html = dono.get(reverse("fechamento", args=[fechamento.uuid])).content.decode()

    sem_nada = _bloco(html, "sem-nada")
    assert f'data-reserva-fechada="{rf.uuid}"' in sem_nada
    assert 'data-selo="remarcou"' in sem_nada
    assert f"Horário novo: {ate_o_dia(inicio)}, levando o Pix de R$ 180,00." in _texto(sem_nada)
    assert "data-devolver" not in html
    assert _bloco(html, "aguardando") == ""


@pytest.mark.django_db
def test_cada_reserva_cai_em_um_bloco_so(cenario, relogio):
    fechamento = fechar(cenario)
    for momento in (None, fechamento.remarcar_ate):
        if momento:
            relogio.momento = momento
        p = pagina_do_fechamento.pagina(cenario.dono, fechamento)
        chaves = [str(linha.chave) for linha in [*p.cartao.pendentes, *p.cartao.devolvidas]]
        chaves += [str(linha.rf.uuid) for linha in [*p.aguardando, *p.sem_nada]]
        assert sorted(chaves) == sorted(str(rf.uuid) for rf in fechamento.reservas.all())
        assert p.pets == 3


@pytest.mark.django_db
def test_a_pagina_continua_so_do_dono(client, cenario):
    fechamento = fechar(cenario)
    url = reverse("fechamento", args=[fechamento.uuid])

    client.force_login(cenario.membro_operador_a_fixo.user)
    assert client.get(url).status_code == 403
    client.force_login(cenario.membro_dono_b.user)
    assert client.get(url).status_code == 404


# ─── (c) As frases do tutor em cada desfecho ───


def _com_telefone(cenario):
    Fornecedor.objects.filter(pk=cenario.fornecedor.pk).update(telefone_contato=TELEFONE_DA_LOJA)


@pytest.mark.django_db
@pytest.mark.parametrize("tela", ["meu_agendamento", "reserva_criada"])
def test_a_devolucao_pedida_diz_que_voce_pediu(tutor, cenario, tela):
    _com_telefone(cenario)
    fechar(cenario)
    f.preferir_devolucao(_rf(cenario.paga))

    html = tutor.get(reverse(tela, args=[cenario.paga.uuid])).content.decode()
    texto = _texto(html)

    assert "Você pediu a devolução." in texto
    assert "devolve pelo Pix · R$ 180,00" in texto
    assert "Agendar de novo" in texto
    assert texto.count(f"Ligar para o {cenario.fornecedor.nome}") == 1
    assert "não recebeu o Pix" not in texto
    assert "Escolher outro horário" not in texto


@pytest.mark.django_db
@pytest.mark.parametrize("tela", ["meu_agendamento", "reserva_criada"])
def test_o_prazo_que_passou_diz_que_acabou(tutor, cenario, relogio, tela):
    fechamento = fechar(cenario)
    relogio.momento = fechamento.remarcar_ate

    texto = _texto(tutor.get(reverse(tela, args=[cenario.paga.uuid])).content.decode())

    assert "O prazo para escolher outro horário acabou." in texto
    assert "Agendar de novo" in texto
    assert "não recebeu o Pix" not in texto


@pytest.mark.django_db
def test_a_devolucao_registrada_mostra_o_valor_que_o_pet_shop_confirmou(tutor, cenario, relogio):
    fechamento = fechar(cenario)
    relogio.momento = fechamento.remarcar_ate
    f.registrar_devolucao(cenario.dono, _rf(cenario.paga).uuid, 15000)

    for url in (reverse("meu_agendamento", args=[cenario.paga.uuid]), _url_outro(cenario)):
        texto = _texto(tutor.get(url).content.decode())
        assert f"O {cenario.fornecedor.nome} registrou a devolução de R$ 150,00 pelo Pix." in texto
        assert "R$ 180,00" not in texto


@pytest.mark.django_db
def test_quem_remarcou_le_o_horario_novo(tutor, cenario):
    fechar(cenario)
    rf = _rf(cenario.paga)
    inicio = f.horarios_para_remarcar(rf)[0][0]
    f.remarcar_com_o_pix(rf, inicio, ator_user=cenario.cliente.user)

    texto = _texto(tutor.get(reverse("meu_agendamento", args=[cenario.paga.uuid])).content.decode())

    esperado = f"Você escolheu outro horário, levando o Pix: {dia(inicio.astimezone(fuso_parede()).date())}, {entre(inicio)}."
    assert esperado in texto
    assert "Ver o horário novo" in texto


@pytest.mark.django_db
@pytest.mark.parametrize("tela", ["meu_agendamento", "reserva_criada"])
def test_quem_nao_tinha_pago_le_so_fale_com_o_pet_shop(client, cenario, tela):
    _com_telefone(cenario)
    fechar(cenario)
    client.force_login(cenario.rex.cliente.user)

    texto = _texto(client.get(reverse(tela, args=[cenario.aguardando.uuid])).content.decode())

    assert f"Se você já fez o Pix, fale com o {cenario.fornecedor.nome}." in texto
    assert "ele devolve o valor" not in texto
    assert "não recebeu o Pix" not in texto
    assert texto.count(f"Ligar para o {cenario.fornecedor.nome}") == 1


@pytest.mark.django_db
def test_ate_o_prazo_o_detalhe_e_a_lista_levam_a_escolher_outro_horario(tutor, cenario, relogio):
    fechamento = fechar(cenario)
    detalhe = _texto(tutor.get(reverse("meu_agendamento", args=[cenario.paga.uuid])).content.decode())
    lista = tutor.get(reverse("meus_agendamentos")).content.decode()

    assert "Escolher outro horário" in detalhe
    assert "Se preferir não remarcar" in detalhe
    assert _url_outro(cenario) in lista

    relogio.momento = fechamento.remarcar_ate
    assert _url_outro(cenario) not in tutor.get(reverse("meus_agendamentos")).content.decode()


@pytest.mark.django_db
def test_o_valor_devolvido_sem_devolucao_registrada_e_o_pix_inteiro(cenario):
    fechar(cenario)

    assert _rf(cenario.paga).valor_devolvido_centavos == 18000


@pytest.mark.django_db
def test_os_servicos_da_linha_nao_se_repetem_e_levam_o_taxi_dog(cenario):
    Reserva.objects.filter(pk=cenario.paga.pk).update(taxi_dog=True, taxi_dog_valor_centavos=2500)
    cenario.paga.refresh_from_db()

    agendamentos = list(cenario.paga.agendamentos.prefetch_related("itens").order_by("inicio"))

    assert devolucao_pix.servicos_da_linha(agendamentos, cenario.paga) == "Banho · taxi dog"


@pytest.mark.django_db
def test_a_pagina_no_servico_e_so_do_dono(cenario):
    from agendamentos.services.pix_do_fornecedor import SoODono

    fechamento = fechar(cenario)

    with pytest.raises(SoODono):
        pagina_do_fechamento.pagina(cenario.membro_operador_a_fixo, fechamento)
    # O dono de outra empresa não lê nenhuma reserva deste fechamento (§16.1).
    p = pagina_do_fechamento.pagina(cenario.membro_dono_b, fechamento)
    assert not p.aguardando and not p.sem_nada and not p.cartao


@pytest.mark.django_db
def test_um_segundo_antes_do_prazo_ainda_aguarda_e_a_confirmacao_grava(dono, tutor, cenario, relogio):
    fechamento = fechar(cenario)
    relogio.momento = fechamento.remarcar_ate - datetime.timedelta(seconds=1)

    p = pagina_do_fechamento.pagina(cenario.dono, fechamento)
    assert [linha.rf.reserva_id for linha in p.aguardando] == [cenario.paga.pk]
    tutor.force_login(cenario.cliente.user)
    assert "Escolher outro horário" in _texto(tutor.get(reverse("meu_agendamento", args=[cenario.paga.uuid])).content.decode())

    resposta = tutor.post(_url_outro(cenario), {"acao": "devolucao", "confirmado": "1"})

    assert resposta.status_code == 302
    assert _rf(cenario.paga).desfecho == ReservaFechada.Desfecho.DEVOLUCAO_PEDIDA


@pytest.mark.django_db
def test_confirmar_duas_vezes_nao_muda_nada(tutor, cenario):
    fechar(cenario)
    tutor.post(_url_outro(cenario), {"acao": "devolucao", "confirmado": "1"})
    decidido = _rf(cenario.paga).decidido_em

    resposta = tutor.post(_url_outro(cenario), {"acao": "devolucao", "confirmado": "1"})

    assert resposta.status_code == 302  # o duplo toque não é erro
    assert _rf(cenario.paga).decidido_em == decidido
