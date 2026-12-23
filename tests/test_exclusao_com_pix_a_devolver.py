"""T-097 — a conta com Pix a devolver não é excluída
(`docs/arch/seguranca-lgpd.md` §16.4.1 item 3 · `docs/status.md` A103 · G139 (c)).

As quatro fontes do cartão *"Devolver pelo Pix"* pelas portas de verdade: fechar o dia,
cancelamento, não comparecimento e contestação aceita. Cada uma impede a exclusão até o
*"Devolvi o Pix"* ou o fim do prazo — e o mesmo cenário, liberado, exclui (o controle).
O Pix sem decisão também impede (Thábata, 23/12/2026): a contestação aberta e o dia
fechado em que o tutor ainda não escolheu.

O relógio começa em 16/09/2026 9h local; a reserva é de 21/09, segunda, às 10h.
"""

import datetime
import re
from html import unescape

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from agendamentos.models import ContestacaoNaoComparecimento, MotivoDevolucao
from agendamentos.services import cancelamento
from agendamentos.services import devolucao_pix as d
from agendamentos.services import fechamento
from agendamentos.services.contestacao import contestar, decidir
from agendamentos.services.exclusao_de_conta import ContaComPendencia, excluir_conta, o_que_impede
from agendamentos.services.fila_do_dia import declarar_nao_comparecimento
from agendamentos.services.pix_do_fornecedor import receber_pix
from agendamentos.services.reserva import criar_reserva
from contas.models import PerfilCliente
from tests import test_reserva as base
from tests.test_fechar_o_dia import fechar
from tests.test_remarcacao import do_pet
from tests.test_reserva import item_fixo, local_, outro_cliente, segundo_pet

fixo = base.fixo
M = MotivoDevolucao
SENHA = "cachorro-feliz-2026"
UM_SEGUNDO = datetime.timedelta(seconds=1)


def _texto(html):
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html))).strip()


@pytest.fixture
def cenario(fixo):
    """O Thor às 10h, com o Pix confirmado pelo dono; a tutora tem senha e celular."""
    usuario = fixo.cliente.user
    usuario.set_password(SENHA)
    usuario.save()
    PerfilCliente.objects.filter(pk=fixo.cliente.pk).update(telefone="11912345678")
    fixo.reserva = criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)])
    fixo.dono = fixo.membro_dono_a
    receber_pix(fixo.dono, fixo.reserva.uuid)
    fixo.reserva.refresh_from_db()
    fixo.agendamento = do_pet(fixo.reserva, fixo.pet)
    return fixo


def _cancelar(c, relogio):
    cancelamento.cancelar(c.reserva, None, ator_user=c.cliente.user)


def _fechar_o_dia(c, relogio):
    fechar(c)
    fechamento.preferir_devolucao(c.reserva.reserva_fechada)


def _nao_compareceu(c, relogio):
    relogio.momento = local_(11, 20)
    declarar_nao_comparecimento(c.dono, c.agendamento.uuid)


def _contestacao_aceita(c, relogio):
    """O resto do não comparecimento já foi devolvido: sobra só a linha da contestação."""
    _nao_compareceu(c, relogio)
    (linha,) = d.cartao(c.dono).pendentes
    d.registrar(c.dono, M.NAO_COMPARECIMENTO, linha.chave, linha.calculado_centavos)
    contestacao = contestar(c.cliente, c.agendamento.uuid, "Eu estava lá.")
    relogio.momento = local_(14)
    decidir(contestacao.pk, ContestacaoNaoComparecimento.Estado.ACEITA, decidida_por=c.dono.user)


FONTES = pytest.mark.parametrize(
    ("motivo", "provocar"),
    [
        (M.CANCELAMENTO, _cancelar),
        (M.FECHAMENTO, _fechar_o_dia),
        (M.NAO_COMPARECIMENTO, _nao_compareceu),
        (M.CONTESTACAO_ACEITA, _contestacao_aceita),
    ],
    ids=["cancelamento", "fechar-o-dia", "nao-comparecimento", "contestacao-aceita"],
)


def _excluida(c):
    usuario = get_user_model().objects.get(pk=c.cliente.user_id)
    return not usuario.is_active and PerfilCliente.objects.get(pk=c.cliente.pk).telefone == ""


def _recusada(c):
    """A exclusão recusada, sem escrever nada; devolve as linhas que impediram."""
    with pytest.raises(ContaComPendencia) as recusa:
        excluir_conta(c.cliente, SENHA)
    assert PerfilCliente.objects.get(pk=c.cliente.pk).telefone == "11912345678"
    assert get_user_model().objects.get(pk=c.cliente.user_id).is_active
    impedimentos = recusa.value.impedimentos
    # Quem impede é só a devolução certa.
    assert (impedimentos.reservas, impedimentos.contestacoes, impedimentos.fechadas) == ([], [], [])
    return impedimentos.devolucoes


@pytest.mark.django_db
@FONTES
def test_a_linha_pendente_impede_e_o_devolvi_o_pix_libera(cenario, relogio, motivo, provocar):
    provocar(cenario, relogio)

    (linha,) = _recusada(cenario)
    (do_dono,) = d.cartao(cenario.dono).pendentes
    # É a linha do cartão do dono, com o mesmo valor e o mesmo prazo.
    assert (linha.motivo, linha.chave, linha.calculado_centavos, linha.prazo) == (
        motivo, do_dono.chave, do_dono.calculado_centavos, do_dono.prazo,
    )

    d.registrar(cenario.dono, motivo, linha.chave, linha.calculado_centavos)
    excluir_conta(cenario.cliente, SENHA)
    assert _excluida(cenario)


@pytest.mark.django_db
@FONTES
def test_o_fim_do_prazo_libera_sem_o_devolvi_o_pix(cenario, relogio, motivo, provocar):
    """No instante do prazo ainda impede; um segundo depois, não. A linha vencida
    continua no cartão do dono (V1)."""
    provocar(cenario, relogio)
    (linha,) = _recusada(cenario)

    relogio.momento = linha.prazo
    assert [x.motivo for x in _recusada(cenario)] == [motivo]

    relogio.momento = linha.prazo + UM_SEGUNDO
    assert d.cartao(cenario.dono).pendentes
    excluir_conta(cenario.cliente, SENHA)
    assert _excluida(cenario)


@pytest.mark.django_db
def test_o_cancelamento_antes_do_pix_nao_impede(fixo, relogio):
    """O controle da fonte: sem Pix confirmado não há o que devolver."""
    reserva = criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)])
    cancelamento.cancelar(reserva, None, ator_user=fixo.cliente.user)

    assert not o_que_impede(fixo.cliente)


@pytest.mark.django_db
def test_o_pix_a_devolver_de_outro_tutor_nao_impede(cenario, relogio):
    """O escopo é o tutor: a devolução da Amanda não prende a conta de outra pessoa."""
    rex = outro_cliente()
    _cancelar(cenario, relogio)

    assert not o_que_impede(rex.cliente)
    assert o_que_impede(cenario.cliente)


@pytest.mark.django_db
def test_a_leitura_segue_a_ordem_em_que_um_fato_vira_o_outro(cenario, monkeypatch):
    """O pet shop que cancela, ou a equipe que aceita a contestação, entre duas leituras
    não passa por entre elas. Na ordem inversa, a devolução ainda não existiria e a
    reserva (ou a contestação) já não estaria aberta."""
    from agendamentos.services import exclusao_de_conta as servico

    lidas = []
    for nome in ("reservas_que_impedem", "_contestacoes_abertas", "_fechadas_a_escolher", "pendentes_do_tutor"):
        monkeypatch.setattr(servico, nome, lambda cliente, nome=nome: lidas.append(nome) or [])

    servico.o_que_impede(cenario.cliente)

    assert lidas[0] == "reservas_que_impedem" and lidas[-1] == "pendentes_do_tutor" and len(lidas) == 4


# ─── O Pix sem decisão (Thábata, 23/12/2026) ───


def _contestacao_aberta(c, relogio):
    """O resto do não comparecimento já voltou: sobra só a contestação, sem resposta."""
    _nao_compareceu(c, relogio)
    (linha,) = d.cartao(c.dono).pendentes
    d.registrar(c.dono, M.NAO_COMPARECIMENTO, linha.chave, linha.calculado_centavos)
    return contestar(c.cliente, c.agendamento.uuid, "Eu estava lá.")


@pytest.mark.django_db
@pytest.mark.parametrize("decisao", ["ACEITA", "RECUSADA"])
def test_a_contestacao_aberta_impede_ate_a_equipe_responder(cenario, relogio, decisao):
    """Sem prazo: dias depois ainda impede. Recusada, libera; aceita, passa a ser a
    devolução que impede."""
    contestacao = _contestacao_aberta(cenario, relogio)
    relogio.momento += datetime.timedelta(days=5)

    with pytest.raises(ContaComPendencia) as recusa:
        excluir_conta(cenario.cliente, SENHA)
    impedimentos = recusa.value.impedimentos
    assert (impedimentos.contestacoes, impedimentos.devolucoes) == ([contestacao], [])
    assert not _excluida(cenario)

    decidir(contestacao.pk, ContestacaoNaoComparecimento.Estado[decisao], decidida_por=cenario.dono.user)
    if decisao == "ACEITA":
        assert [x.motivo for x in _recusada(cenario)] == [M.CONTESTACAO_ACEITA]
    else:
        excluir_conta(cenario.cliente, SENHA)
        assert _excluida(cenario)


@pytest.mark.django_db
def test_o_dia_fechado_impede_ate_o_tutor_escolher(cenario, relogio):
    """Antes da escolha impede como *"sem decisão"*; passado o prazo de remarcar, sem
    buraco, vira a devolução — e o fim do prazo dela libera."""
    fechar(cenario)
    rf = cenario.reserva.reserva_fechada

    with pytest.raises(ContaComPendencia) as recusa:
        excluir_conta(cenario.cliente, SENHA)
    impedimentos = recusa.value.impedimentos
    assert [x.rf for x in impedimentos.fechadas] == [rf]
    assert (impedimentos.reservas, impedimentos.devolucoes) == ([], [])

    relogio.momento = rf.fechamento.remarcar_ate - UM_SEGUNDO
    assert o_que_impede(cenario.cliente).fechadas
    relogio.momento = rf.fechamento.remarcar_ate
    (linha,) = _recusada(cenario)
    assert linha.motivo == M.FECHAMENTO

    relogio.momento = linha.prazo + UM_SEGUNDO
    excluir_conta(cenario.cliente, SENHA)
    assert _excluida(cenario)


@pytest.mark.django_db
def test_o_dia_fechado_sem_pix_nao_impede(fixo, relogio):
    """O controle: quem não tinha pago não tem o que escolher."""
    fixo.dono = fixo.membro_dono_a
    criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)])
    fechar(fixo)

    assert not o_que_impede(fixo.cliente)


@pytest.mark.django_db
def test_o_pix_sem_decisao_de_outro_tutor_nao_impede(cenario, relogio):
    rex = outro_cliente()
    fechar(cenario)

    assert not o_que_impede(rex.cliente)


# ─── A tela ───


@pytest.mark.django_db
def test_a_tela_lista_a_devolucao_pendente_e_o_post_nao_exclui(cenario, relogio, client):
    _cancelar(cenario, relogio)
    (linha,) = o_que_impede(cenario.cliente).devolucoes
    client.force_login(cenario.cliente.user)

    html = client.get(reverse("excluir_conta")).content.decode()
    texto = _texto(html)

    assert "Ainda não dá para excluir a conta" in texto
    assert (
        "Você tem um Pix a receber de volta. Dá para excluir a conta depois que o pet shop devolver, "
        "ou depois do prazo." in texto
    )
    assert f"{d._reais(linha.calculado_centavos)} {cenario.fornecedor.nome} · Thor · até amanhã, 9h" in texto
    assert reverse("meu_agendamento", args=[cenario.reserva.uuid]) in html
    assert "Digite sua senha" not in texto and "data-reservas-que-impedem" not in html

    client.post(reverse("excluir_conta"), {"senha": SENHA})
    assert not _excluida(cenario)


@pytest.mark.django_db
def test_a_tela_com_reserva_marcada_e_duas_devolucoes_mostra_as_duas_listas(cenario, relogio, client):
    """Dois toques são duas linhas, e a reserva que segue marcada fica na lista dela."""
    mel = segundo_pet(cenario.cliente)
    outra = criar_reserva(cenario.cliente, cenario.fornecedor, [item_fixo(mel, 14)])
    receber_pix(cenario.dono, outra.uuid)
    _cancelar(cenario, relogio)
    cancelamento.cancelar(outra, None, ator_user=cenario.cliente.user)
    criar_reserva(cenario.cliente, cenario.fornecedor, [item_fixo(cenario.pet, 16)])
    client.force_login(cenario.cliente.user)

    html = client.get(reverse("excluir_conta")).content.decode()
    texto = _texto(html)

    assert "Você tem uma reserva marcada. Cancele antes de excluir a conta." in texto
    assert "Você tem 2 Pix a receber de volta." in texto
    assert html.count("data-devolucao=") == 2 and html.count("data-reserva=") == 1


@pytest.mark.django_db
def test_a_tela_do_dia_fechado_leva_a_escolha(cenario, client):
    fechar(cenario)
    client.force_login(cenario.cliente.user)

    html = client.get(reverse("excluir_conta")).content.decode()
    texto = _texto(html)

    assert "Escolha outro horário ou peça a devolução antes de excluir a conta." in texto
    assert reverse("outro_horario", args=[cenario.reserva.uuid]) in html
    assert "Digite sua senha" not in texto


@pytest.mark.django_db
def test_a_tela_da_contestacao_aberta_diz_que_espera_a_equipe(cenario, relogio, client):
    _contestacao_aberta(cenario, relogio)
    client.force_login(cenario.cliente.user)

    html = client.get(reverse("excluir_conta")).content.decode()
    texto = _texto(html)

    assert "Sua contestação está em análise. Dá para excluir a conta depois que a equipe" in texto
    assert reverse("contestar_nao_comparecimento", args=[cenario.agendamento.uuid]) in html
    assert "Digite sua senha" not in texto
