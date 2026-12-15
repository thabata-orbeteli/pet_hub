"""T-073 parte 2 — o cartão *"Devolver pelo Pix"* e o *"Devolvi o Pix"* com valor
(`docs/arch/telas.md` §17.11.19 item 23a · `architecture.md` G143 · `agenda-do-dia.html`
V1–V8 · Dúvidas do PR #183, fechadas pela Thábata em 15/12/2026).

O relógio começa em 16/09/2026 9h local (`relogio`); as reservas são de 21/09, segunda,
criadas pelo `criar_reserva` e confirmadas pelo `receber_pix` de verdade.
"""

import datetime
import re

import pytest
from django.db import IntegrityError, transaction
from django.urls import reverse

from agendamentos.models import (
    AgendamentoEvento,
    ContestacaoNaoComparecimento,
    DevolucaoPix,
    MotivoDevolucao,
    StatusAgendamento,
    TipoEvento,
)
from agendamentos.services import cancelamento as c
from agendamentos.services import devolucao_pix as d
from agendamentos.services import fechamento as f
from agendamentos.services import movimentado
from agendamentos.services.contestacao import contestar, decidir
from agendamentos.services.fila_do_dia import declarar_nao_comparecimento
from agendamentos.services.pix_do_fornecedor import SoODono, receber_pix
from agendamentos.services.reserva import criar_reserva
from tests import test_reserva as base
from tests.test_remarcacao import do_pet
from tests.test_reserva import DIA, item_fixo, local_, outro_cliente, segundo_pet

fixo = base.fixo
M = MotivoDevolucao


def _texto(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


@pytest.fixture
def cenario(fixo):
    """Thor às 10h e Mel às 11h, da Amanda, com o Pix confirmado pelo dono."""
    mel = segundo_pet(fixo.cliente)
    reserva = criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10), item_fixo(mel, 11)])
    receber_pix(fixo.membro_dono_a, reserva.uuid)
    reserva.refresh_from_db()
    fixo.reserva, fixo.mel, fixo.dono = reserva, mel, fixo.membro_dono_a
    fixo.thor_ag, fixo.mel_ag = do_pet(reserva, fixo.pet), do_pet(reserva, mel)
    return fixo


def _cartao(cenario, membro=None):
    return d.cartao(membro or cenario.dono, cenario.fornecedor)


# ─── O Pix confirmado ───


@pytest.mark.django_db
def test_recebi_o_pix_congela_o_valor_do_pix(cenario):
    assert cenario.reserva.pix_confirmado_centavos == c.valor_do_pix(cenario.reserva) > 0


# ─── O cancelamento: uma linha por toque ───


@pytest.mark.django_db
def test_cancelar_dois_pets_no_mesmo_toque_e_uma_linha_so_com_a_escada(cenario, relogio):
    relogio.momento = local_(7, 30)  # Thor em 2h30, Mel em 3h30: os dois com retenção de 25%
    c.cancelar(cenario.reserva, None, ator_user=cenario.cliente.user)
    total = cenario.thor_ag.valor_centavos + cenario.mel_ag.valor_centavos
    retido = cenario.thor_ag.valor_centavos * 25 // 100 + cenario.mel_ag.valor_centavos * 25 // 100

    (linha,) = _cartao(cenario).pendentes

    assert linha.motivo == M.CANCELAMENTO
    assert [p.nome for p in linha.pets] == ["Thor", "Mel"]
    assert (linha.total_centavos, linha.retido_centavos, linha.calculado_centavos) == (total, retido, total - retido)
    assert linha.pix_centavos == cenario.reserva.pix_confirmado_centavos
    assert linha.texto.startswith("Cancelou com menos de 4 h: do Pix de")
    # O prazo é de 24 horas do cancelamento (G143).
    assert linha.prazo == local_(7, 30) + datetime.timedelta(hours=24)


@pytest.mark.django_db
def test_dois_toques_sao_duas_linhas_e_o_cancelamento_sem_custo_volta_inteiro(cenario, relogio):
    relogio.momento = local_(9, 0, DIA - datetime.timedelta(days=1))  # véspera: sem custo
    c.cancelar(cenario.reserva, [str(cenario.mel_ag.uuid)], ator_user=cenario.cliente.user)
    relogio.momento = local_(8)  # Thor em 2h: 25%
    c.cancelar(cenario.reserva, None, ator_user=cenario.cliente.user)

    linhas = _cartao(cenario).pendentes

    assert [[p.nome for p in linha.pets] for linha in linhas] == [["Mel"], ["Thor"]]
    mel, thor = linhas
    assert mel.texto == f"Cancelou com mais de 4 h: o Pix de {d._reais(cenario.mel_ag.valor_centavos)} volta inteiro."
    assert mel.calculado_centavos == cenario.mel_ag.valor_centavos
    assert thor.retido_centavos == cenario.thor_ag.valor_centavos * 25 // 100


@pytest.mark.django_db
def test_o_cancelamento_antes_do_pix_nao_vira_linha(fixo, relogio):
    reserva = criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)])
    c.cancelar(reserva, None, ator_user=fixo.cliente.user)

    assert not d.cartao(fixo.membro_dono_a, fixo.fornecedor)


# ─── Só o dono, só a empresa dele ───


@pytest.mark.django_db
def test_o_cartao_e_so_do_dono_da_empresa(cenario, relogio):
    c.cancelar(cenario.reserva, None, ator_user=cenario.cliente.user)

    assert _cartao(cenario).pendentes
    assert not _cartao(cenario, cenario.membro_operador_a_fixo)
    assert not d.cartao(cenario.membro_dono_b)
    linha = _cartao(cenario).pendentes[0]
    with pytest.raises(SoODono):
        d.registrar(cenario.membro_operador_a_fixo, M.CANCELAMENTO, linha.chave, 100)
    assert d.registrar(cenario.membro_dono_b, M.CANCELAMENTO, linha.chave, 100) is None
    assert not DevolucaoPix.objects.exists()


# ─── "Devolvi o Pix": o valor digitado ───


@pytest.mark.django_db
def test_devolvi_o_pix_grava_o_valor_digitado_e_o_movimentado_desconta_ele(cenario, relogio):
    relogio.momento = local_(7)
    c.cancelar(cenario.reserva, None, ator_user=cenario.cliente.user)
    (linha,) = _cartao(cenario).pendentes
    pix = cenario.reserva.pix_confirmado_centavos

    devolucao = d.registrar(cenario.dono, M.CANCELAMENTO, linha.chave, pix)  # abriu mão da retenção

    assert (devolucao.valor_centavos, devolucao.valor_calculado_centavos) == (pix, linha.calculado_centavos)
    assert devolucao.pix_de == cenario.reserva and devolucao.devolvido_por == cenario.dono.user
    assert movimentado.movimentado(cenario.fornecedor, "30").devolvido_centavos == pix
    cartao = _cartao(cenario)
    assert cartao.pendentes == [] and [x.devolucao for x in cartao.devolvidas] == [devolucao]
    # O segundo toque não grava outra.
    assert d.registrar(cenario.dono, M.CANCELAMENTO, linha.chave, 1) == devolucao
    assert DevolucaoPix.objects.count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize("valor", [None, 0, -1])
def test_vazio_zero_e_negativo_sao_recusados(cenario, relogio, valor):
    c.cancelar(cenario.reserva, None, ator_user=cenario.cliente.user)
    (linha,) = _cartao(cenario).pendentes

    with pytest.raises(d.DevolucaoInvalida, match="Digite o valor que você devolveu"):
        d.registrar(cenario.dono, M.CANCELAMENTO, linha.chave, valor)
    assert not DevolucaoPix.objects.exists()


@pytest.mark.django_db
def test_acima_do_pix_e_recusado_e_um_centavo_passa(cenario, relogio):
    c.cancelar(cenario.reserva, None, ator_user=cenario.cliente.user)
    (linha,) = _cartao(cenario).pendentes
    pix = cenario.reserva.pix_confirmado_centavos

    with pytest.raises(d.DevolucaoInvalida, match=f"O Pix foi de {re.escape(d._reais(pix))}"):
        d.registrar(cenario.dono, M.CANCELAMENTO, linha.chave, pix + 1)
    assert d.registrar(cenario.dono, M.CANCELAMENTO, linha.chave, 1).valor_centavos == 1


@pytest.mark.parametrize(
    ("texto", "centavos"),
    [("60,00", 6000), ("60", 6000), ("60,5", 6050), ("1.234,56", 123456), ("R$ 80,00", 8000), ("60.50", 6050),
     ("1.234", 123400), ("", None), ("abc", None), ("1,234", None), ("NaN", None)],
)
def test_o_campo_aceita_o_jeito_de_escrever_dinheiro(texto, centavos):
    assert d.valor_digitado(texto) == centavos


# ─── O banco: a soma não passa do total ───


def _gravar(cenario, linha, valor, **campos):
    with transaction.atomic():
        return DevolucaoPix.objects.create(
            reserva=cenario.reserva, pix_de=cenario.reserva, motivo=M.CANCELAMENTO,
            evento=AgendamentoEvento.objects.get(uuid=linha.chave), valor_centavos=valor,
            valor_calculado_centavos=valor, devolvido_por=cenario.dono.user, **campos,
        )


@pytest.mark.django_db
def test_o_banco_recusa_a_soma_acima_do_pix_o_zero_e_o_mesmo_fato_duas_vezes(cenario, relogio):
    relogio.momento = local_(9, 0, DIA - datetime.timedelta(days=1))
    c.cancelar(cenario.reserva, [str(cenario.mel_ag.uuid)], ator_user=cenario.cliente.user)
    relogio.momento = local_(9, 0, DIA - datetime.timedelta(days=1)) + datetime.timedelta(minutes=1)
    c.cancelar(cenario.reserva, None, ator_user=cenario.cliente.user)
    mel, thor = _cartao(cenario).pendentes
    pix = cenario.reserva.pix_confirmado_centavos

    with pytest.raises(IntegrityError, match="devolucao_pix_valor_positivo"):
        _gravar(cenario, mel, 0)
    _gravar(cenario, mel, pix - 100)
    with pytest.raises(IntegrityError, match="passa do Pix confirmado"):
        _gravar(cenario, thor, 101)  # a soma passaria do Pix: o trigger recusa
    with pytest.raises(IntegrityError):
        _gravar(cenario, mel, 1)  # o mesmo fato duas vezes
    _gravar(cenario, thor, 100)  # o controle: até o total, passa


@pytest.mark.django_db
def test_o_campo_vai_ate_o_que_resta_do_pix(cenario, relogio):
    relogio.momento = local_(9, 0, DIA - datetime.timedelta(days=1))
    c.cancelar(cenario.reserva, [str(cenario.mel_ag.uuid)], ator_user=cenario.cliente.user)
    (mel,) = _cartao(cenario).pendentes
    pix = cenario.reserva.pix_confirmado_centavos
    d.registrar(cenario.dono, M.CANCELAMENTO, mel.chave, pix - 500)  # devolveu a mais
    relogio.momento += datetime.timedelta(minutes=1)
    c.cancelar(cenario.reserva, None, ator_user=cenario.cliente.user)

    (thor,) = _cartao(cenario).pendentes

    assert thor.restante_centavos == 500 and thor.resta_parte
    assert thor.calculado_centavos == 500  # a escada, limitada ao que resta
    with pytest.raises(d.DevolucaoInvalida, match="restam R\\$.5,00"):
        d.registrar(cenario.dono, M.CANCELAMENTO, thor.chave, 501)


# ─── O prazo e a vencida ───


@pytest.mark.django_db
def test_a_vencida_fica_vermelha_e_nao_some_e_a_devolvida_sai_a_meia_noite(cenario, relogio, client):
    relogio.momento = local_(7, 0, DIA - datetime.timedelta(days=2))
    c.cancelar(cenario.reserva, None, ator_user=cenario.cliente.user)
    client.force_login(cenario.dono.user)

    relogio.momento += datetime.timedelta(hours=24, minutes=1)
    (linha,) = _cartao(cenario).pendentes
    assert linha.vencida
    agenda = client.get(reverse("agenda_do_dia")).content.decode()
    assert "Prazo vencido" in _texto(agenda) and "data-vencida" in agenda

    d.registrar(cenario.dono, M.CANCELAMENTO, linha.chave, linha.calculado_centavos)
    assert "data-devolvida" in client.get(reverse("agenda_do_dia")).content.decode()
    relogio.momento = local_(0, 1, DIA - datetime.timedelta(days=0))  # meia-noite passou
    assert not _cartao(cenario)
    assert "Devolver pelo Pix" not in _texto(client.get(reverse("agenda_do_dia")).content.decode())


# ─── Não comparecimento e contestação aceita (G143) ───


@pytest.fixture
def ausente(cenario, relogio):
    """O Thor não veio: declarado às 11h20 do dia (fim do bloco + 15 min)."""
    relogio.momento = local_(11, 20)
    declarar_nao_comparecimento(cenario.dono, cenario.thor_ag.uuid)
    return cenario


@pytest.mark.django_db
def test_o_nao_comparecimento_vira_linha_com_o_resto_do_pix(ausente, relogio):
    thor = ausente.thor_ag
    retido = thor.valor_centavos * 50 // 100

    (linha,) = _cartao(ausente).pendentes

    assert linha.motivo == M.NAO_COMPARECIMENTO and [p.nome for p in linha.pets] == ["Thor"]
    assert (linha.total_centavos, linha.retido_centavos, linha.calculado_centavos) == (
        thor.valor_centavos, retido, thor.valor_centavos - retido,
    )
    assert linha.prazo == local_(11, 20) + datetime.timedelta(hours=24)
    assert linha.texto.startswith("Não compareceu: do Pix de")


@pytest.mark.django_db
def test_a_contestacao_aceita_abre_outra_linha_ate_o_que_resta(ausente, relogio):
    thor = ausente.thor_ag
    (nao_veio,) = _cartao(ausente).pendentes
    d.registrar(ausente.dono, M.NAO_COMPARECIMENTO, nao_veio.chave, nao_veio.calculado_centavos)
    contestacao = contestar(ausente.cliente, thor.uuid, "Eu estava lá.")
    relogio.momento = local_(14)
    decidir(contestacao.pk, ContestacaoNaoComparecimento.Estado.ACEITA, decidida_por=ausente.dono.user)

    (aceita,) = _cartao(ausente).pendentes

    assert aceita.motivo == M.CONTESTACAO_ACEITA
    assert aceita.calculado_centavos == thor.valor_centavos * 50 // 100
    assert aceita.prazo == local_(14) + datetime.timedelta(hours=24)
    assert [j.motivo for j in aceita.ja_devolvido] == [M.NAO_COMPARECIMENTO] and aceita.resta_parte
    assert aceita.texto == f"Contestação aceita: devolva os outros {d._reais(aceita.calculado_centavos)}."
    devolucao = d.registrar(ausente.dono, M.CONTESTACAO_ACEITA, aceita.chave, aceita.calculado_centavos)
    assert devolucao.contestacao == contestacao
    assert movimentado.movimentado(ausente.fornecedor, "30").devolvido_centavos == thor.valor_centavos


@pytest.mark.django_db
def test_a_folha_do_nao_comparecimento_avisa_da_devolucao_sem_valor(cenario, relogio, client):
    relogio.momento = local_(11, 20)
    client.force_login(cenario.membro_operador_a_fixo.user)

    folha = _texto(client.get(reverse("agenda_do_dia"), {"dia": DIA.isoformat()}).content.decode())

    assert (
        "O pet shop devolve o resto do Pix em até 24 horas, e a devolução aparece para o dono em "
        '"Devolver pelo Pix".'
    ) in folha.replace("&quot;", '"')


# ─── O Pix herdado: a reserva nova devolve do Pix da original ───


@pytest.mark.django_db
def test_a_reserva_que_levou_o_pix_devolve_do_pix_da_original(cenario, relogio):
    from tests.test_fechar_o_dia import fechar

    cenario.paga, cenario.aguardando = cenario.reserva, criar_reserva(
        (rex := outro_cliente()).cliente, cenario.fornecedor, [item_fixo(rex.pet, 15)]
    )
    fechar(cenario)
    rf = cenario.reserva.reserva_fechada
    nova = f.remarcar_com_o_pix(rf, f.horarios_para_remarcar(rf)[0][0], ator_user=cenario.cliente.user)
    c.cancelar(nova, None, ator_user=cenario.cliente.user)

    (linha,) = _cartao(cenario).pendentes

    assert linha.reserva == nova and linha.pix_de_id == cenario.reserva.pk
    devolucao = d.registrar(cenario.dono, M.CANCELAMENTO, linha.chave, linha.calculado_centavos)
    assert devolucao.pix_de == cenario.reserva


# ─── O fechamento do dia (T-035) grava o valor digitado também ───


@pytest.mark.django_db
def test_o_devolvi_o_pix_do_fechamento_grava_o_valor_digitado(cenario, relogio):
    from tests.test_fechar_o_dia import fechar

    cenario.paga, cenario.aguardando = cenario.reserva, criar_reserva(
        (rex := outro_cliente()).cliente, cenario.fornecedor, [item_fixo(rex.pet, 15)]
    )
    fechar(cenario)
    rf = cenario.reserva.reserva_fechada
    f.preferir_devolucao(rf)
    (linha,) = _cartao(cenario).pendentes
    assert linha.motivo == M.FECHAMENTO and linha.calculado_centavos == rf.valor_centavos
    assert linha.texto == f"Você fechou o dia: o Pix de {d._reais(rf.valor_centavos)} volta inteiro."

    f.registrar_devolucao(cenario.dono, rf.uuid, rf.valor_centavos - 1000)
    relogio.momento += datetime.timedelta(minutes=1)  # o Pix de agora entra na janela

    rf.refresh_from_db()
    assert rf.devolvido_em is not None and rf.devolucao_pix.valor_centavos == rf.valor_centavos - 1000
    assert movimentado.movimentado(cenario.fornecedor, "30").devolvido_centavos == rf.valor_centavos - 1000


# ─── As telas ───


@pytest.mark.django_db
def test_a_view_403_ao_operador_404_a_outra_empresa_e_ao_motivo_inventado(cenario, relogio, client):
    c.cancelar(cenario.reserva, None, ator_user=cenario.cliente.user)
    (linha,) = _cartao(cenario).pendentes
    url = reverse("devolvi_o_pix", args=["cancelamento", linha.chave])

    client.force_login(cenario.membro_operador_a_fixo.user)
    assert client.post(url, {"valor": "10,00"}).status_code == 403
    client.force_login(cenario.membro_dono_b.user)
    assert client.post(url, {"valor": "10,00"}).status_code == 404
    client.force_login(cenario.dono.user)
    assert client.post(reverse("devolvi_o_pix", args=["inventado", linha.chave]), {"valor": "1"}).status_code == 404
    assert client.get(url).status_code == 405
    assert not DevolucaoPix.objects.exists()


@pytest.mark.django_db
def test_a_view_recusa_acima_do_pix_com_a_mensagem_e_nao_grava(cenario, relogio, client):
    c.cancelar(cenario.reserva, None, ator_user=cenario.cliente.user)
    (linha,) = _cartao(cenario).pendentes
    client.force_login(cenario.dono.user)

    resposta = client.post(
        reverse("devolvi_o_pix", args=["cancelamento", linha.chave]), {"valor": "99999,00", "voltar": "agenda"}, follow=True
    )

    assert "Digite até esse valor." in _texto(resposta.content.decode())
    assert not DevolucaoPix.objects.exists()


@pytest.mark.django_db
def test_de_ponta_a_ponta_pix_cancelamento_devolvi_o_pix_e_movimentado(fixo, relogio, client):
    """O caminho inteiro pelas portas de verdade: o tutor reserva, o dono confirma o
    Pix, o tutor cancela com menos de 4h pela tela, a linha aparece na agenda do dono
    com a escada, o dono devolve outro valor pela janela, e o movimentado desconta o
    valor digitado."""
    rex = outro_cliente()
    reserva = criar_reserva(rex.cliente, fixo.fornecedor, [item_fixo(rex.pet, 10)])
    dono = client
    dono.force_login(fixo.membro_dono_a.user)
    assert dono.post(reverse("agenda_recebi_o_pix", args=[reserva.uuid])).status_code == 302
    reserva.refresh_from_db()
    pix = reserva.pix_confirmado_centavos
    retido = pix * 25 // 100

    relogio.momento = local_(8)
    tutor = client.__class__()
    tutor.force_login(rex.cliente.user)
    previa = c.previa(reserva)
    assert tutor.post(
        reverse("cancelar_reserva", args=[reserva.uuid]), {"devolvido": c.numero_da_tela(previa), "pet": [str(do_pet(reserva, rex.pet).uuid)]}
    ).status_code == 302
    assert do_pet(reserva, rex.pet).status == StatusAgendamento.CANCELADO
    evento = AgendamentoEvento.objects.get(
        agendamento__reserva=reserva, tipo=TipoEvento.TRANSICAO, para_status=StatusAgendamento.CANCELADO
    )
    assert "toque" in evento.dados

    agenda = _texto(dono.get(reverse("agenda_do_dia")).content.decode())
    assert "Devolver pelo Pix" in agenda and "A devolver" in agenda
    assert f"fica com você {d._reais(retido)}" in agenda
    assert f"Devolver {d._reais(pix - retido)}" in agenda

    resposta = dono.post(
        reverse("devolvi_o_pix", args=["cancelamento", evento.uuid]), {"valor": d._reais(pix).replace("R$\xa0", ""), "voltar": "agenda"}, follow=True
    )
    tela = _texto(resposta.content.decode())
    assert f"Devolução de {d._reais(pix)} para" in tela
    assert "Tudo devolvido. As linhas saem à meia-noite." in tela
    assert f"Pelo cancelamento, eram {d._reais(pix - retido)}." in tela

    m = movimentado.movimentado(fixo.fornecedor, "30")
    assert (m.pix_centavos, m.devolvido_centavos, m.total_centavos) == (pix, pix, 0)


# ─── O taxi dog sai com o último pet, cancelado ou ausente (P6) ───


@pytest.fixture
def busca_provada(monkeypatch):
    """A busca não realizada com as provas é a T-032; aqui só importa que a ausência
    pode ser declarada."""
    from agendamentos.services import fila_do_dia

    monkeypatch.setattr(fila_do_dia, "ausencia_liberada_pelo_taxi_dog", lambda *a: True)


def _com_taxi_dog(fixo, pets_e_horas, valor=2000):
    reserva = criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(p, h) for p, h in pets_e_horas])
    type(reserva).objects.filter(pk=reserva.pk).update(taxi_dog=True, taxi_dog_valor_centavos=valor)
    receber_pix(fixo.membro_dono_a, reserva.uuid)
    reserva.refresh_from_db()
    return reserva


@pytest.mark.django_db
def test_o_ultimo_pet_cancelado_leva_o_taxi_dog_na_linha(fixo, relogio):
    reserva = _com_taxi_dog(fixo, [(fixo.pet, 10)])
    thor = do_pet(reserva, fixo.pet)
    assert reserva.pix_confirmado_centavos == thor.valor_centavos + 2000
    relogio.momento = local_(8)

    c.cancelar(reserva, None, ator_user=fixo.cliente.user)
    (linha,) = d.cartao(fixo.membro_dono_a, fixo.fornecedor).pendentes

    assert linha.total_centavos == reserva.pix_confirmado_centavos
    assert linha.retido_centavos == thor.valor_centavos * 25 // 100 + 2000 * 25 // 100


@pytest.mark.django_db
def test_o_ultimo_pet_ausente_leva_o_taxi_dog_e_a_contestacao_devolve_o_retido_dos_dois(fixo, relogio, monkeypatch, busca_provada):
    from nucleo import parametros

    reserva = _com_taxi_dog(fixo, [(fixo.pet, 10)])
    thor = do_pet(reserva, fixo.pet)
    relogio.momento = local_(11, 20)
    declarar_nao_comparecimento(fixo.membro_dono_a, thor.uuid)
    # O parâmetro muda depois da declaração: a conta segue a congelada (§4.17).
    monkeypatch.setitem(
        parametros.REGISTRO, "RETENCAO_NAO_COMPARECEU_PERCENTUAL",
        parametros.Parametro(30, "teste", "o parâmetro mudou depois"),
    )

    (linha,) = d.cartao(fixo.membro_dono_a, fixo.fornecedor).pendentes
    retido = thor.valor_centavos * 50 // 100 + 2000 * 50 // 100
    assert (linha.total_centavos, linha.retido_centavos) == (thor.valor_centavos + 2000, retido)
    d.registrar(fixo.membro_dono_a, M.NAO_COMPARECIMENTO, linha.chave, linha.calculado_centavos)

    contestacao = contestar(fixo.cliente, thor.uuid, "Eu estava lá.")
    decidir(contestacao.pk, ContestacaoNaoComparecimento.Estado.ACEITA, decidida_por=fixo.membro_dono_a.user)
    (aceita,) = d.cartao(fixo.membro_dono_a, fixo.fornecedor).pendentes
    assert aceita.calculado_centavos == retido == aceita.restante_centavos


@pytest.mark.django_db
def test_cancelado_antes_e_ausente_por_ultimo_o_taxi_dog_vai_com_o_ausente(fixo, relogio, busca_provada):
    mel = segundo_pet(fixo.cliente)
    reserva = _com_taxi_dog(fixo, [(fixo.pet, 10), (mel, 11)])
    relogio.momento = local_(9, 0, DIA - datetime.timedelta(days=1))
    c.cancelar(reserva, [str(do_pet(reserva, mel).uuid)], ator_user=fixo.cliente.user)
    relogio.momento = local_(11, 20)
    declarar_nao_comparecimento(fixo.membro_dono_a, do_pet(reserva, fixo.pet).uuid)

    linhas = {linha.motivo: linha for linha in d.cartao(fixo.membro_dono_a, fixo.fornecedor).pendentes}

    assert linhas[M.CANCELAMENTO].total_centavos == do_pet(reserva, mel).valor_centavos
    assert linhas[M.NAO_COMPARECIMENTO].total_centavos == do_pet(reserva, fixo.pet).valor_centavos + 2000
