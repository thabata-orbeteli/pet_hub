"""T-033 — o tutor cancela, remarca e responde à consulta por atraso
(`cancelamentos.md` §2, §3, §7 · `docs/arch/modelagem-dados.md` §3.7.4 ·
`multiplos-pets.md` §3.5.1 · `docs/arch/telas.md` §17.11.16 · `marca-identidade.md` §6.3).

O relógio começa congelado em 16/09/2026 9h local (`relogio`); as reservas são de
21/09, segunda, criadas pelo `criar_reserva` de verdade — Thor às 10h, Mel às 11h.
"""

import datetime
import re

import pytest
from django.urls import reverse

from agendamentos.models import AgendamentoEvento, AtorTipo, Origem, StatusAgendamento, TipoEvento
from agendamentos.services import cancelamento as c
from agendamentos.services.agenda_do_dia import _pix_das_reservas
from agendamentos.services.consulta_de_atraso import consultar_a_mao, consultar_reserva, varrer_consulta_de_atraso
from agendamentos.services.eventos import transicionar
from agendamentos.services.minhas_reservas import reserva_do_tutor
from agendamentos.services.painel_equipe import pix_aguardando
from agendamentos.services.pix_do_fornecedor import cancelar_por_falta_de_pagamento
from agendamentos.services.remarcacao import RemarcacaoInvalida, remarcacoes_tardias
from agendamentos.services.remarcar_pelo_tutor import opcoes, remarcar_para, situacao
from agendamentos.services.reserva import criar_reserva
from tests import test_reserva as base
from tests.test_remarcacao import do_pet, pagar
from nucleo.tempo import fuso_parede
from tests.apoio_agenda import criar_agendamento
from tests.test_reserva import DIA, declarar, item_fixo, item_movel, local_, outro_cliente, segundo_pet

DIA_ANTERIOR = DIA - datetime.timedelta(days=1)

fixo = base.fixo
movel = base.movel


def _texto(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def _evento_de_cancelamento(agendamento):
    return AgendamentoEvento.objects.get(
        agendamento=agendamento, tipo=TipoEvento.TRANSICAO, para_status=StatusAgendamento.CANCELADO
    )


@pytest.fixture
def thor_e_mel(fixo):
    """Thor às 10h e Mel às 11h, com a Amanda — ainda aguardando o Pix."""
    mel = segundo_pet(fixo.cliente)
    reserva = criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10), item_fixo(mel, 11)])
    return reserva, do_pet(reserva, fixo.pet), do_pet(reserva, mel)


@pytest.fixture
def logado(client, fixo):
    client.force_login(fixo.cliente.user)
    return client


# ─── A escada, contra o combinado (§3, §4.17) ───


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("hora", "minuto", "percentual"),
    [(5, 59, 0), (6, 0, 0), (6, 1, 25), (9, 59, 25)],
    ids=["4h01", "4h00", "3h59", "1min"],
)
def test_a_escada_e_por_pet_contra_o_horario_combinado(thor_e_mel, relogio, hora, minuto, percentual):
    reserva, thor, _ = thor_e_mel
    pagar(reserva)
    thor.refresh_from_db()
    # A fila deslizou o previsto para depois: a régua continua sendo o combinado (§7.2).
    thor.inicio_previsto = local_(13)
    relogio.momento = local_(hora, minuto)

    assert c.percentual_de_retencao(thor) == percentual


@pytest.mark.django_db
def test_cancelar_antes_do_pix_com_menos_de_4h_nao_retem_e_o_mesmo_agendado_retem_25(fixo, relogio):
    """C4 (`cancelamentos.md` §3, exceção 1) e o controle: a mesma reserva, a mesma
    antecedência, só o status muda."""
    antes = criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)])
    rex = outro_cliente()
    pago = pagar(criar_reserva(rex.cliente, fixo.fornecedor, [item_fixo(rex.pet, 10, profissional=fixo.a2)]))
    relogio.momento = local_(7)  # faltam 3h

    sem_custo = c.cancelar(antes, None, ator_user=fixo.cliente.user)
    com_custo = c.cancelar(pago, None, ator_user=rex.cliente.user)

    assert sem_custo.antes_do_pix and sem_custo.retido_centavos == 0
    evento = _evento_de_cancelamento(antes.agendamentos.get())
    assert (evento.origem, evento.ator_tipo, evento.dados["retencao_percentual"]) == (Origem.CLIENTE, AtorTipo.CLIENTE, 0)

    valor = pago.agendamentos.get().valor_centavos
    assert com_custo.retido_centavos == valor * 25 // 100
    assert com_custo.devolvido_centavos == valor - valor * 25 // 100
    evento = _evento_de_cancelamento(pago.agendamentos.get())
    assert (evento.origem, evento.dados["retencao_percentual"]) == (Origem.CLIENTE, 25)
    assert c.percentual_do_evento(evento) == 25


@pytest.mark.django_db
def test_o_retido_arredonda_para_baixo_e_soma_o_total(thor_e_mel, relogio):
    reserva, thor, _ = thor_e_mel
    linha = c.Linha("Thor", total_centavos=12345, percentual=25)
    assert (linha.retido_centavos, linha.devolvido_centavos) == (3086, 9259)
    assert linha.retido_centavos + linha.devolvido_centavos == 12345


@pytest.mark.django_db
def test_cancelar_so_um_pet_retem_so_o_dele_e_o_outro_segue(thor_e_mel, relogio):
    reserva, thor, mel = thor_e_mel
    pagar(reserva)
    relogio.momento = local_(7, 30)  # a Mel (11h) em 3h30

    aplicada = c.cancelar(reserva, [str(mel.uuid)], ator_user=reserva.cliente.user)

    thor.refresh_from_db()
    mel.refresh_from_db()
    assert (thor.status, mel.status) == (StatusAgendamento.AGENDADO, StatusAgendamento.CANCELADO)
    assert aplicada.retido_centavos == mel.valor_centavos * 25 // 100


@pytest.mark.django_db
def test_o_valor_que_a_tela_mostrou_e_o_aplicado(thor_e_mel, relogio):
    """§4.18 — a tela abriu com 4h01 (sem custo), o toque chegou com 3h59: nada
    muda, e o tutor vê o número novo antes de decidir."""
    reserva, thor, mel = thor_e_mel
    pagar(reserva)
    relogio.momento = local_(5, 59)
    visto = c.numero_da_tela(c.previa(reserva))
    relogio.momento = local_(6, 1)

    with pytest.raises(c.CancelamentoInvalido, match="O valor mudou"):
        c.cancelar(reserva, None, ator_user=reserva.cliente.user, devolvido_visto=visto)

    assert set(reserva.agendamentos.values_list("status", flat=True)) == {StatusAgendamento.AGENDADO}


@pytest.mark.django_db
def test_pet_que_ja_chegou_ou_horario_passado_nao_se_cancela_por_aqui(thor_e_mel, relogio):
    reserva, thor, _ = thor_e_mel
    pagar(reserva)
    relogio.momento = local_(10, 5)
    assert [a.pet.nome for a in c.cancelaveis(reserva)] == ["Mel"]
    with pytest.raises(c.CancelamentoInvalido):
        c.cancelar(reserva, [str(thor.uuid)], ator_user=reserva.cliente.user)


# ─── O taxi dog segue o último pet ativo (P6) ───


def _com_taxi_dog(reserva, valor=2000):
    """O taxi dog direto na reserva; o pet shop que oferece taxi dog declara o
    deslocamento médio (§3.5.7), que a antecedência da remarcação soma."""
    type(reserva).objects.filter(pk=reserva.pk).update(taxi_dog=True, taxi_dog_valor_centavos=valor)
    type(reserva.fornecedor).objects.filter(pk=reserva.fornecedor_id).update(deslocamento_medio_minutos=20)
    reserva.refresh_from_db()
    return reserva


@pytest.mark.django_db
def test_cancelar_um_de_dois_nao_mexe_no_taxi_dog(thor_e_mel, relogio):
    reserva, _, mel = thor_e_mel
    _com_taxi_dog(pagar(reserva))
    relogio.momento = local_(7)

    p = c.previa(reserva, [str(mel.uuid)])

    assert p.taxi_dog is None and p.taxi_dog_segue
    assert p.total_centavos == mel.valor_centavos


@pytest.mark.django_db
@pytest.mark.parametrize(("hora", "minuto", "percentual"), [(5, 0, 0), (7, 0, 0), (7, 30, 25)])
def test_o_ultimo_pet_leva_o_taxi_dog_com_o_mesmo_desfecho(thor_e_mel, relogio, hora, minuto, percentual):
    """O desfecho é o do ÚLTIMO pet (a Mel, 11h): às 7h o Thor já retém 25%, mas a
    Mel ainda está a 4h e o taxi dog sai sem custo (Dúvida 2 do PR)."""
    reserva, thor, mel = thor_e_mel
    _com_taxi_dog(pagar(reserva))
    relogio.momento = local_(hora, minuto)

    p = c.previa(reserva)

    assert p.taxi_dog is not None and not p.taxi_dog_segue
    assert (p.taxi_dog.total_centavos, p.taxi_dog.percentual) == (2000, percentual)
    assert p.total_centavos == thor.valor_centavos + mel.valor_centavos + 2000


@pytest.mark.django_db
def test_taxi_dog_incluso_nao_tem_linha(thor_e_mel, relogio):
    reserva, _, _ = thor_e_mel
    _com_taxi_dog(pagar(reserva), valor=0)
    relogio.momento = local_(7)
    assert c.previa(reserva).taxi_dog is None


# ─── A recusa por atraso (§7.3) ───


def _consultada(reserva, relogio):
    relogio.momento = local_(11, 35)  # Thor 10h + 1h35
    assert consultar_reserva(reserva.pk) is not None


@pytest.mark.django_db
def test_recusa_por_atraso_tem_origem_fornecedor_e_nenhuma_retencao(thor_e_mel, relogio):
    reserva, thor, mel = thor_e_mel
    _com_taxi_dog(pagar(reserva))
    _consultada(reserva, relogio)

    aplicada = c.cancelar(reserva, None, ator_user=reserva.cliente.user, recusa_por_atraso=True)

    assert aplicada.retido_centavos == 0
    assert aplicada.devolvido_centavos == thor.valor_centavos + mel.valor_centavos + 2000
    for agendamento in (thor, mel):
        evento = _evento_de_cancelamento(agendamento)
        assert (evento.ator_tipo, evento.origem) == (AtorTipo.CLIENTE, Origem.FORNECEDOR)
        assert evento.dados["motivo"] == c.MOTIVO_RECUSA_POR_ATRASO
        assert c.percentual_do_evento(evento) == 0


@pytest.mark.django_db
def test_sem_consulta_nao_ha_recusa_por_atraso(thor_e_mel, relogio):
    reserva, _, _ = thor_e_mel
    pagar(reserva)
    relogio.momento = local_(11, 35)
    with pytest.raises(c.CancelamentoInvalido):
        c.cancelar(reserva, None, ator_user=reserva.cliente.user, recusa_por_atraso=True)
    assert set(reserva.agendamentos.values_list("status", flat=True)) == {StatusAgendamento.AGENDADO}


@pytest.mark.django_db
def test_remarcar_depois_do_nao_consigo_nao_consome_as_tardias(thor_e_mel, relogio):
    reserva, thor, _ = thor_e_mel
    pagar(reserva)
    _consultada(reserva, relogio)

    s = situacao(reserva, origem=Origem.FORNECEDOR)
    inicio = opcoes(reserva, s, origem=Origem.FORNECEDOR)[0][0]
    remarcar_para(reserva, inicio, ator_user=reserva.cliente.user, origem=Origem.FORNECEDOR)

    thor.refresh_from_db()
    assert thor.inicio == inicio
    assert remarcacoes_tardias(reserva) == 0


@pytest.mark.django_db
def test_remarcado_depois_da_consulta_o_cancelar_volta_a_seguir_a_escada(thor_e_mel, relogio):
    """A recusa vale para o atraso daquele combinado (§7.1): no horário novo, a
    consulta antiga não dá estorno integral nem põe a origem no pet shop."""
    reserva, thor, _ = thor_e_mel
    pagar(reserva)
    _consultada(reserva, relogio)
    s = situacao(reserva, origem=Origem.FORNECEDOR)
    remarcar_para(reserva, opcoes(reserva, s, origem=Origem.FORNECEDOR)[-1][0], ator_user=reserva.cliente.user, origem=Origem.FORNECEDOR)
    thor.refresh_from_db()
    relogio.momento = thor.inicio - datetime.timedelta(hours=1)

    # Quem encerra a consulta é a faixa, não mais o relógio: a recusa vale antes do
    # combinado quando houve consulta (A97), e a consulta é do horário consultado (A98).
    assert not c.foi_consultada(reserva)
    with pytest.raises(c.CancelamentoInvalido):
        c.cancelar(reserva, None, ator_user=reserva.cliente.user, recusa_por_atraso=True)
    aplicada = c.cancelar(reserva, None, ator_user=reserva.cliente.user)
    assert aplicada.percentual == 25
    assert _evento_de_cancelamento(thor).origem == Origem.CLIENTE


# ─── /code-review da E4 (14/12/2026): a consulta vale para o horário consultado ───


@pytest.mark.django_db
def test_consultada_antes_do_horario_a_recusa_e_sem_custo(thor_e_mel, fixo, logado, relogio):
    """A97 — o *"Perguntar ao tutor"* sai antes do combinado quando a fila já deslizou
    (`cancelamentos.md` §7.5, *"O dono pode antecipar"*), com o mesmo efeito da
    automática (§7.3): o *"Não consigo"* às 9h40, antes das 10h do Thor, cancela os dois
    pets da reserva consultada sem retenção, com a origem no pet shop. Decisão da
    Thábata, 14/12/2026. O controle: antes da consulta, o cancelar é o da escada."""
    reserva, thor, mel = thor_e_mel
    pagar(reserva)
    relogio.momento = local_(9, 30)
    cancelar = reverse("cancelar_reserva", args=[reserva.uuid])
    assert logado.get(cancelar).status_code == 200
    consultar_a_mao(fixo.membro_dono_a, thor.uuid)
    relogio.momento = local_(9, 40)

    resposta = logado.get(cancelar)

    assert resposta.status_code == 302 and resposta.url.endswith("/atraso/?nao=1")
    url = reverse("atraso_no_atendimento", args=[reserva.uuid])
    e2 = logado.get(f"{url}?nao=1").content.decode()
    devolvido = int(re.search(r'name="devolvido" value="(-?\d+)"', e2).group(1))
    assert devolvido == thor.valor_centavos + mel.valor_centavos
    assert logado.post(url, {"acao": "cancelar", "devolvido": devolvido}).status_code == 302
    for agendamento in (thor, mel):
        evento = _evento_de_cancelamento(agendamento)
        assert (evento.origem, evento.dados["retencao_percentual"]) == (Origem.FORNECEDOR, 0)


@pytest.mark.django_db
def test_remarcada_pela_consulta_a_consulta_se_encerra(thor_e_mel, logado, relogio):
    """A98 — a consulta é do horário consultado e se encerra na remarcação (decisão da
    Thábata, 14/12/2026). Remarcado pelo *"Não consigo"*, passado um minuto do horário
    novo, o cancelar volta à escada (não leva à consulta), a recusa sem custo é recusada
    e a tela da consulta não remarca outra vez como atraso do pet shop."""
    reserva, thor, _ = thor_e_mel
    pagar(reserva)
    _consultada(reserva, relogio)
    url = reverse("atraso_no_atendimento", args=[reserva.uuid])
    e2 = logado.get(f"{url}?nao=1").content.decode()
    novo = re.search(r'name="inicio" value="([^"]+)"', e2).group(1)
    assert logado.post(url, {"acao": "remarcar", "inicio": novo}).status_code == 302
    thor.refresh_from_db()
    assert thor.inicio == datetime.datetime.fromisoformat(novo)
    relogio.momento = thor.inicio + datetime.timedelta(minutes=1)
    outro = opcoes(reserva, situacao(reserva, origem=Origem.FORNECEDOR), origem=Origem.FORNECEDOR)[-1][0]

    assert logado.get(reverse("cancelar_reserva", args=[reserva.uuid])).status_code == 200
    with pytest.raises(c.CancelamentoInvalido):
        c.cancelar(reserva, None, ator_user=reserva.cliente.user, recusa_por_atraso=True)
    resposta = logado.post(url, {"acao": "remarcar", "inicio": outro.isoformat()})
    assert (resposta.status_code, resposta.url) == (302, reverse("meu_agendamento", args=[reserva.uuid]))
    thor.refresh_from_db()
    assert thor.inicio == datetime.datetime.fromisoformat(novo)
    assert AgendamentoEvento.objects.filter(agendamento=thor, tipo=TipoEvento.REAGENDADO).count() == 1
    assert set(reserva.agendamentos.values_list("status", flat=True)) == {StatusAgendamento.AGENDADO}


@pytest.mark.django_db
def test_o_horario_novo_atrasado_tem_a_sua_consulta(thor_e_mel, relogio):
    """A98 — encerrada na remarcação, a consulta do horário novo sai como a primeira
    (§7.5: a garantia do tutor não se desliga), na faixa da remarcação — a mesma régua
    do `REMARCADO` e da M2–M4 —, e a recusa dela é sem custo."""
    reserva, thor, _ = thor_e_mel
    pagar(reserva)
    _consultada(reserva, relogio)
    s = situacao(reserva, origem=Origem.FORNECEDOR)
    remarcar_para(
        reserva, opcoes(reserva, s, origem=Origem.FORNECEDOR)[0][0], ator_user=reserva.cliente.user, origem=Origem.FORNECEDOR
    )
    thor.refresh_from_db()
    relogio.momento = thor.inicio + datetime.timedelta(minutes=95)

    consultas = varrer_consulta_de_atraso()

    assert [(m.reserva_id, m.faixa) for m in consultas] == [(reserva.pk, 1)]
    assert varrer_consulta_de_atraso() == []  # uma por horário: a passada seguinte não repete
    aplicada = c.cancelar(reserva, None, ator_user=reserva.cliente.user, recusa_por_atraso=True)
    assert aplicada.retido_centavos == 0
    assert _evento_de_cancelamento(thor).origem == Origem.FORNECEDOR


@pytest.mark.django_db
def test_consultada_entre_a_tela_e_o_toque_a_escada_e_recusada(thor_e_mel, fixo, relogio):
    """A97 sob a trava (revisor financeiro, 14/12/2026): o tutor abriu o cancelar às 9h30
    e viu a escada (25%); antes do toque, o dono perguntou sobre o atraso. O cancelar
    pela escada é recusado — nada muda — e a recusa sem custo passa. O controle de que a
    mesma escada cancela sem consulta são os testes da escada, acima."""
    reserva, thor, mel = thor_e_mel
    pagar(reserva)
    relogio.momento = local_(9, 30)
    visto = c.numero_da_tela(c.previa(reserva))
    consultar_a_mao(fixo.membro_dono_a, thor.uuid)

    with pytest.raises(c.CancelamentoInvalido):
        c.cancelar(reserva, None, ator_user=reserva.cliente.user, devolvido_visto=visto)
    assert set(reserva.agendamentos.values_list("status", flat=True)) == {StatusAgendamento.AGENDADO}
    aplicada = c.cancelar(reserva, None, ator_user=reserva.cliente.user, recusa_por_atraso=True)
    assert aplicada.retido_centavos == 0


@pytest.mark.django_db
def test_consultada_a_aba_velha_do_remarcar_leva_a_consulta(thor_e_mel, fixo, logado, relogio):
    """A97 na outra porta (revisor de agenda, 14/12/2026): a aba do *"Remarcar"* foi
    aberta antes da pergunta à mão; o POST depois dela não remarca como tardia do tutor —
    gastaria o limite dele e encerraria a consulta (A98) —, leva à consulta, onde
    remarcar é sem custo. O controle: a mesma aba, sem consulta, remarca (os testes da
    remarcação pelo tutor)."""
    reserva, thor, _ = thor_e_mel
    pagar(reserva)
    relogio.momento = local_(9)
    url = reverse("remarcar_reserva", args=[reserva.uuid])
    assert logado.get(url).status_code == 200
    novo = opcoes(reserva, situacao(reserva))[0][0]
    consultar_a_mao(fixo.membro_dono_a, thor.uuid)

    resposta = logado.post(url, {"inicio": novo.isoformat()})

    assert resposta.status_code == 302 and resposta.url.endswith("/atraso/?nao=1")
    assert not AgendamentoEvento.objects.filter(agendamento=thor, tipo=TipoEvento.REAGENDADO).exists()


@pytest.mark.django_db
def test_remarcada_pela_consulta_a_escada_mede_contra_o_horario_novo(thor_e_mel, logado, relogio):
    """A98 e §4.17 (revisor financeiro, 14/12/2026): remarcado pela consulta para o
    último horário livre, cancelar 5h antes dele é sem custo — a escada mede contra o
    horário NOVO. Contra o velho (já passado), seriam 25%."""
    reserva, thor, mel = thor_e_mel
    pagar(reserva)
    _consultada(reserva, relogio)
    url = reverse("atraso_no_atendimento", args=[reserva.uuid])
    novo = opcoes(reserva, situacao(reserva, origem=Origem.FORNECEDOR), origem=Origem.FORNECEDOR)[-1][0]
    assert logado.post(url, {"acao": "remarcar", "inicio": novo.isoformat()}).status_code == 302
    thor.refresh_from_db()
    assert thor.inicio == novo
    relogio.momento = novo - datetime.timedelta(hours=5)

    aplicada = c.cancelar(reserva, None, ator_user=reserva.cliente.user)

    assert (aplicada.percentual, aplicada.retido_centavos) == (0, 0)
    assert _evento_de_cancelamento(thor).origem == Origem.CLIENTE


@pytest.mark.django_db
def test_o_aviso_do_painel_e_a_pergunta_a_mao_seguem_o_horario(thor_e_mel, fixo, relogio):
    """A98 nas outras portas da faixa (revisor de testes, 14/12/2026): o aviso de 1h do
    painel (`reservas_consultadas`) deixa de ver a consulta do horário velho, e o
    *"Perguntar ao tutor"* do horário novo grava a sua — uma vez só."""
    from agendamentos.services.consulta_de_atraso import reservas_consultadas
    from agendamentos.services.fila_do_dia import AcaoRecusada
    from notificacoes.models import MensagemEnviada, TipoMensagem

    reserva, thor, _ = thor_e_mel
    pagar(reserva)
    _consultada(reserva, relogio)
    assert reservas_consultadas([reserva.pk]) == {reserva.pk}
    s = situacao(reserva, origem=Origem.FORNECEDOR)
    remarcar_para(
        reserva, opcoes(reserva, s, origem=Origem.FORNECEDOR)[0][0], ator_user=reserva.cliente.user, origem=Origem.FORNECEDOR
    )
    thor.refresh_from_db()
    relogio.momento = thor.inicio + datetime.timedelta(minutes=30)

    assert reservas_consultadas([reserva.pk]) == set()
    consultar_a_mao(fixo.membro_dono_a, thor.uuid)
    assert reservas_consultadas([reserva.pk]) == {reserva.pk}
    with pytest.raises(AcaoRecusada):
        consultar_a_mao(fixo.membro_dono_a, thor.uuid)
    consultas = MensagemEnviada.objects.filter(reserva=reserva, agendamento__isnull=True, tipo=TipoMensagem.ATRASO_1H30)
    assert sorted(consultas.values_list("faixa", flat=True)) == [0, 1]


@pytest.mark.django_db
def test_a_contagem_das_remarcacoes_e_a_mesma_nas_duas_formas(thor_e_mel, relogio):
    """A faixa é gravada pela conta direta (`remarcacoes_da_reserva`) e lida pela
    subconsulta (`contagem_de_remarcacoes`, também a da régua do `REMARCADO`): duas
    remarcações de dois pets cada são 2 nas duas, e o terceiro horário é consultado na
    faixa 2 (revisor de testes, 14/12/2026). Sem remarcação, 0 nas duas (o controle)."""
    from django.db.models import OuterRef

    from agendamentos.models import Reserva
    from agendamentos.services.remarcacao import contagem_de_remarcacoes, remarcacoes_da_reserva

    def anotada():
        return Reserva.objects.annotate(n=contagem_de_remarcacoes(OuterRef("pk"))).get(pk=reserva.pk).n

    reserva, thor, _ = thor_e_mel
    pagar(reserva)
    assert (remarcacoes_da_reserva(reserva.pk), anotada()) == (0, 0)
    _consultada(reserva, relogio)
    for _ in range(2):
        s = situacao(reserva, origem=Origem.FORNECEDOR)
        remarcar_para(
            reserva, opcoes(reserva, s, origem=Origem.FORNECEDOR)[0][0], ator_user=reserva.cliente.user, origem=Origem.FORNECEDOR
        )
    thor.refresh_from_db()
    relogio.momento = thor.inicio + datetime.timedelta(minutes=95)

    assert AgendamentoEvento.objects.filter(agendamento__reserva=reserva, tipo=TipoEvento.REAGENDADO).count() == 4
    assert (remarcacoes_da_reserva(reserva.pk), anotada()) == (2, 2)
    assert [(m.reserva_id, m.faixa) for m in varrer_consulta_de_atraso()] == [(reserva.pk, 2)]


@pytest.mark.django_db
def test_a_url_com_pet_de_uma_reserva_sem_nada_a_cancelar_volta_ao_detalhe(thor_e_mel, logado, relogio):
    """A92 — a escolha da URL ficou velha e não sobrou pet para cancelar (a outra aba
    cancelou tudo): o GET e o POST voltam ao detalhe com a mensagem, nunca um 500. O
    controle: sobrando a Mel, a URL velha do Thor volta para a escolha de todos."""
    reserva, thor, mel = thor_e_mel
    pagar(reserva)
    relogio.momento = local_(7)
    url = f"{reverse('cancelar_reserva', args=[reserva.uuid])}?pet={thor.uuid}"
    detalhe = reverse("meu_agendamento", args=[reserva.uuid])
    c.cancelar(reserva, [str(thor.uuid)], ator_user=reserva.cliente.user)
    assert logado.get(url).status_code == 200

    c.cancelar(reserva, [str(mel.uuid)], ator_user=reserva.cliente.user)

    for resposta in (logado.get(url), logado.post(url, {"pet": [str(thor.uuid)], "devolvido": 0})):
        assert (resposta.status_code, resposta.url) == (302, detalhe)


@pytest.mark.django_db
def test_a_consulta_que_a_outra_aba_ja_cancelou_volta_ao_detalhe(thor_e_mel, logado, relogio, monkeypatch):
    """A92 — o *"Cancelar sem custo"* da consulta falhou porque a outra aba cancelou
    entre a conferência da tela e a trava: a tela volta ao detalhe, nunca um 500."""
    reserva, _, _ = thor_e_mel
    pagar(reserva)
    _consultada(reserva, relogio)
    url = reverse("atraso_no_atendimento", args=[reserva.uuid])
    e2 = logado.get(f"{url}?nao=1").content.decode()
    devolvido = int(re.search(r'name="devolvido" value="(-?\d+)"', e2).group(1))
    cancelar_de_verdade = c.cancelar

    def a_outra_aba_antes(*args, **kwargs):
        cancelar_de_verdade(reserva, None, ator_user=reserva.cliente.user, recusa_por_atraso=True)
        return cancelar_de_verdade(*args, **kwargs)

    monkeypatch.setattr("agendamentos.views_cancelar.cancelar", a_outra_aba_antes)

    resposta = logado.post(url, {"acao": "cancelar", "devolvido": devolvido})

    assert (resposta.status_code, resposta.url) == (302, reverse("meu_agendamento", args=[reserva.uuid]))
    assert set(reserva.agendamentos.values_list("status", flat=True)) == {StatusAgendamento.CANCELADO}


# ─── Concorrência e as portas que o cancelar não abre ───


@pytest.mark.django_db
def test_cancelar_duas_vezes_nao_cancela_de_novo(thor_e_mel, relogio):
    reserva, thor, _ = thor_e_mel
    pagar(reserva)
    relogio.momento = local_(7)
    c.cancelar(reserva, None, ator_user=reserva.cliente.user)
    with pytest.raises(c.CancelamentoInvalido):
        c.cancelar(reserva, None, ator_user=reserva.cliente.user)
    assert AgendamentoEvento.objects.filter(agendamento=thor, para_status=StatusAgendamento.CANCELADO).count() == 1


@pytest.mark.django_db
def test_pet_que_chegou_entre_a_tela_e_o_toque_nao_e_cancelado(thor_e_mel, relogio):
    """O *"Chegou"* trava só o agendamento: o cancelar relê com a linha travada."""
    reserva, thor, mel = thor_e_mel
    pagar(reserva)
    relogio.momento = local_(9, 30)
    visto = c.numero_da_tela(c.previa(reserva, [str(thor.uuid)]))
    type(thor).objects.filter(pk=thor.pk).update(chegada_real=local_(9, 30))

    with pytest.raises(c.CancelamentoInvalido):
        c.cancelar(reserva, [str(thor.uuid)], ator_user=reserva.cliente.user, devolvido_visto=visto)
    thor.refresh_from_db()
    assert thor.status == StatusAgendamento.AGENDADO


@pytest.mark.django_db
def test_o_desfecho_do_taxi_dog_fica_no_evento_do_ultimo_pet(thor_e_mel, relogio):
    reserva, thor, mel = thor_e_mel
    _com_taxi_dog(pagar(reserva))
    relogio.momento = local_(7, 30)
    c.cancelar(reserva, None, ator_user=reserva.cliente.user)
    assert "taxi_dog_retencao_percentual" not in _evento_de_cancelamento(thor).dados
    assert _evento_de_cancelamento(mel).dados["taxi_dog_retencao_percentual"] == 25


# ─── Remarcar pelo tutor (§2.3, §2.4) ───


@pytest.mark.django_db
def test_remarcar_com_menos_de_4h_conta_a_tardia_e_para_no_limite(thor_e_mel, relogio):
    reserva, thor, mel = thor_e_mel
    pagar(reserva)
    relogio.momento = local_(7)

    s = situacao(reserva)
    assert s.tardia and (s.esta_sera, s.maximo) == (1, 2)
    assert all(i.astimezone(fuso_parede()).date() <= s.limite for i, _ in opcoes(reserva, s))
    inicio = opcoes(reserva, s)[0][0]
    remarcar_para(reserva, inicio, ator_user=reserva.cliente.user)

    assert remarcacoes_tardias(reserva) == 1
    thor.refresh_from_db()
    mel.refresh_from_db()
    # Continuam juntos, com o arranjo de antes: o Thor no horário escolhido, a Mel em seguida.
    assert (thor.inicio, mel.inicio) == (inicio, inicio + datetime.timedelta(hours=1))


@pytest.mark.django_db
def test_esgotadas_as_tardias_nao_ha_opcao_e_o_toque_e_recusado(thor_e_mel, relogio):
    """§2.4 — depois da 2ª em cima da hora, sobra cancelar (e pagar os 25%)."""
    reserva, thor, _ = thor_e_mel
    pagar(reserva)
    for _ in range(2):
        thor.refresh_from_db()
        relogio.momento = thor.inicio - datetime.timedelta(hours=3)
        remarcar_para(reserva, opcoes(reserva)[-1][0], ator_user=reserva.cliente.user)
    thor.refresh_from_db()
    relogio.momento = thor.inicio - datetime.timedelta(hours=3)
    s = situacao(reserva)
    assert s.esgotada and opcoes(reserva, s) == []
    antes = thor.inicio

    with pytest.raises(RemarcacaoInvalida, match="Ainda dá para cancelar"):
        remarcar_para(reserva, antes + datetime.timedelta(days=7), ator_user=reserva.cliente.user)
    thor.refresh_from_db()
    assert thor.inicio == antes and remarcacoes_tardias(reserva) == 2


@pytest.mark.django_db
def test_remarcar_com_4h_ou_mais_nao_e_tardia(thor_e_mel, relogio):
    reserva, _, _ = thor_e_mel
    pagar(reserva)
    relogio.momento = local_(6)  # o Thor a 4h00
    s = situacao(reserva)
    assert not s.tardia and s.limite is None
    remarcar_para(reserva, opcoes(reserva, s)[-1][0], ator_user=reserva.cliente.user)
    assert remarcacoes_tardias(reserva) == 0


@pytest.mark.django_db
def test_remarcar_antes_do_pix_nao_e_oferecido(thor_e_mel):
    reserva, _, _ = thor_e_mel
    s = situacao(reserva)
    assert not s.remarcavel and "Pix" in s.motivo
    assert opcoes(reserva, s) == []


# ─── O valor do Pix: uma conta, quatro portas (A36) ───


@pytest.mark.django_db
def test_o_mesmo_numero_nas_quatro_portas(thor_e_mel, fixo, logado):
    """A agenda do dono, o painel da equipe, o "Total da reserva" e a "Reserva
    criada" — com um pet cancelado, todas excluem o cancelado e somam o taxi dog."""
    reserva, thor, mel = thor_e_mel
    _com_taxi_dog(reserva)
    transicionar(mel, StatusAgendamento.CANCELADO, ator_user=None, ator_tipo=AtorTipo.CLIENTE, origem=Origem.CLIENTE)
    esperado = thor.valor_centavos + 2000
    assert c.valor_do_pix(reserva) == esperado

    agenda = _pix_das_reservas(fixo.membro_dono_a, [thor], None)[reserva.pk].valor_centavos
    painel = next(p.valor_centavos for p in pix_aguardando() if p.reserva.pk == reserva.pk)
    total = reserva_do_tutor(fixo.cliente, reserva.uuid).total_centavos
    criada = _texto(logado.get(reverse("reserva_criada", args=[reserva.uuid])).content.decode())

    assert agenda == painel == total == esperado
    assert f"R$ {esperado // 100},{esperado % 100:02d}" in criada


# ─── As telas ───


@pytest.mark.django_db
def test_no_detalhe_remarcar_vem_antes_de_cancelar(thor_e_mel, logado):
    reserva, _, _ = thor_e_mel
    pagar(reserva)
    html = logado.get(reverse("meu_agendamento", args=[reserva.uuid])).content.decode()
    assert "data-remarcar" in html and "data-cancelar" in html
    assert html.index("data-remarcar") < html.index("data-cancelar")


@pytest.mark.django_db
def test_outros_pet_shops_leva_o_pet_pelo_uuid_e_a_busca_abre(thor_e_mel, logado):
    """T-081 — o link filtra a busca pelo primeiro pet da reserva pelo `uuid`: com a
    PK, a busca daria 404 e o tutor ficaria sem saída."""
    reserva, thor, _ = thor_e_mel
    pagar(reserva)
    html = logado.get(reverse("cancelar_reserva", args=[reserva.uuid])).content.decode()

    href = re.search(r'<a href="([^"]*)"[^>]*data-outros-pet-shops', html).group(1).replace("&amp;", "&")
    assert f"pet={thor.pet.uuid}" in href
    assert f"pet={thor.pet.pk}&" not in href + "&"
    assert logado.get(href).status_code == 200  # controle: a busca aceita o link


@pytest.mark.django_db
def test_na_tela_de_cancelar_a_ordem_e_remarcar_outros_pet_shops_cancelar(thor_e_mel, logado, relogio):
    reserva, thor, _ = thor_e_mel
    pagar(reserva)
    relogio.momento = local_(7)
    html = logado.get(reverse("cancelar_reserva", args=[reserva.uuid])).content.decode()
    ordem = [html.index(m) for m in ("data-antes-de-cancelar", "data-outros-pet-shops", "data-cancelar-mesmo-assim")]
    assert ordem == sorted(ordem)
    texto = _texto(html)
    assert "Faltam menos de 4 horas" in texto
    total = thor.valor_centavos
    retido = total * 25 // 100
    # Começa pelo total (§4.20).
    assert f"Thor {_reais(total)} · {_reais(retido)} ficam com o pet shop · {_reais(total - retido)} devolvidos" in texto
    assert "devolve pelo Pix" in texto and "Em até 24 horas, fora da" in texto
    assert html.index("data-manter") < html.rindex("Cancelar os dois")


def _reais(centavos):
    inteiro, resto = divmod(centavos, 100)
    return f"R$ {inteiro:,}".replace(",", ".") + f",{resto:02d}"


@pytest.mark.django_db
def test_a_tela_c4_antes_do_pix_nao_tem_valores(thor_e_mel, logado, relogio):
    reserva, _, _ = thor_e_mel
    relogio.momento = local_(7)
    texto = _texto(logado.get(reverse("cancelar_reserva", args=[reserva.uuid])).content.decode())
    assert "Você ainda não fez o Pix desta reserva. Cancelar não custa nada, mesmo com menos de 4 horas." in texto
    assert "R$" not in texto


@pytest.mark.django_db
def test_cancelar_pela_tela_desmarca_um_pet_e_aplica_o_numero_da_caixa(thor_e_mel, logado, relogio):
    reserva, thor, mel = thor_e_mel
    pagar(reserva)
    relogio.momento = local_(7, 30)
    url = reverse("cancelar_reserva", args=[reserva.uuid])
    html = logado.get(f"{url}?pet={mel.uuid}").content.decode()
    devolvido = int(re.search(r'name="devolvido" value="(-?\d+)"', html).group(1))
    assert devolvido == mel.valor_centavos - mel.valor_centavos * 25 // 100

    resposta = logado.post(url, {"pet": [str(mel.uuid)], "devolvido": devolvido})

    assert resposta.status_code == 302
    thor.refresh_from_db()
    mel.refresh_from_db()
    assert (thor.status, mel.status) == (StatusAgendamento.AGENDADO, StatusAgendamento.CANCELADO)


@pytest.mark.django_db
def test_reserva_consultada_leva_a_consulta_e_nao_ao_cancelar(thor_e_mel, logado, relogio):
    reserva, _, _ = thor_e_mel
    pagar(reserva)
    _consultada(reserva, relogio)
    detalhe = logado.get(reverse("meu_agendamento", args=[reserva.uuid])).content.decode()
    assert "data-consulta-de-atraso" in detalhe and 'data-cancelar>' not in detalhe

    resposta = logado.get(reverse("cancelar_reserva", args=[reserva.uuid]))
    assert resposta.status_code == 302 and resposta.url.endswith("/atraso/?nao=1")

    url = reverse("atraso_no_atendimento", args=[reserva.uuid])
    texto = _texto(logado.get(url).content.decode())
    assert "Era às 10h" in texto and "Consigo aguardar" in texto and "Não consigo" in texto
    e2 = logado.get(f"{url}?nao=1").content.decode()
    devolvido = int(re.search(r'name="devolvido" value="(-?\d+)"', e2).group(1))
    assert logado.post(url, {"acao": "cancelar", "devolvido": devolvido}).status_code == 302
    assert set(reserva.agendamentos.values_list("status", flat=True)) == {StatusAgendamento.CANCELADO}


@pytest.mark.django_db
def test_consigo_aguardar_nao_muda_nada(thor_e_mel, logado, relogio):
    reserva, _, _ = thor_e_mel
    pagar(reserva)
    _consultada(reserva, relogio)
    resposta = logado.post(reverse("atraso_no_atendimento", args=[reserva.uuid]), {"acao": "aguardar"})
    assert resposta.status_code == 302
    assert set(reserva.agendamentos.values_list("status", flat=True)) == {StatusAgendamento.AGENDADO}


@pytest.mark.django_db
def test_a_tela_de_remarcar_avisa_a_tardia_e_remarca(thor_e_mel, logado, relogio):
    reserva, thor, _ = thor_e_mel
    pagar(reserva)
    relogio.momento = local_(7)
    url = reverse("remarcar_reserva", args=[reserva.uuid])
    html = logado.get(url).content.decode()
    texto = _texto(html)
    assert "Esta será a 1ª de 2 remarcações em cima da hora" in texto and "Dá para remarcar até" in texto
    inicio = re.search(r'name="inicio" value="([^"]+)"', html).group(1)

    assert logado.post(url, {"inicio": inicio}).status_code == 302
    thor.refresh_from_db()
    assert thor.inicio == datetime.datetime.fromisoformat(inicio)


@pytest.mark.django_db
@pytest.mark.parametrize("rota", ["cancelar_reserva", "remarcar_reserva", "atraso_no_atendimento"])
def test_reserva_de_outro_tutor_e_404(thor_e_mel, client, rota):
    reserva, _, _ = thor_e_mel
    client.force_login(outro_cliente().cliente.user)
    assert client.get(reverse(rota, args=[reserva.uuid])).status_code == 404
    assert client.post(reverse(rota, args=[reserva.uuid]), {}).status_code == 404


@pytest.mark.django_db
def test_o_cancelado_le_o_motivo_e_nao_supoe_falta_de_pix(thor_e_mel, fixo, logado, relogio):
    reserva, _, _ = thor_e_mel
    c.cancelar(reserva, None, ator_user=fixo.cliente.user)
    texto = _texto(logado.get(reverse("reserva_criada", args=[reserva.uuid])).content.decode())
    assert "não recebeu o Pix" not in texto

    outra = criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 14)])
    cancelar_por_falta_de_pagamento(fixo.membro_dono_a, outra.uuid)
    texto = _texto(logado.get(reverse("reserva_criada", args=[outra.uuid])).content.decode())
    assert "Reserva cancelada: o pet shop não recebeu o Pix." in texto


# ─── Depois de remarcar: confirmação e régua para o horário novo (G125 (a), 13/12) ───


def _mensagens(reserva, tipo):
    from notificacoes.models import MensagemEnviada

    return list(
        MensagemEnviada.objects.filter(reserva=reserva, tipo=tipo).order_by("faixa").values_list("faixa", "agendamento_id")
    )


@pytest.mark.django_db
def test_remarcar_manda_a_confirmacao_e_a_regua_recomeca_no_horario_novo(thor_e_mel, relogio):
    from notificacoes.models import TipoMensagem
    from notificacoes.services import varrer

    reserva, thor, _ = thor_e_mel
    pagar(reserva)
    relogio.momento = thor.inicio - datetime.timedelta(hours=23)  # já passou a M2 do horário velho
    varrer()
    assert _mensagens(reserva, TipoMensagem.M2) == [(0, None)]

    relogio.momento = local_(8, dia=DIA_ANTERIOR)
    novo = opcoes(reserva)[-1][0]
    remarcar_para(reserva, novo, ator_user=reserva.cliente.user)
    varrer()
    # Uma confirmação por remarcação, da reserva (os dois pets juntos), e a varredura
    # seguinte não repete.
    assert _mensagens(reserva, TipoMensagem.REMARCADO) == [(1, None)]
    varrer()
    assert _mensagens(reserva, TipoMensagem.REMARCADO) == [(1, None)]

    # A M2 do horário novo sai 24h antes dele — na faixa 1, ao lado da velha.
    thor.refresh_from_db()
    relogio.momento = thor.inicio - datetime.timedelta(hours=24) - datetime.timedelta(minutes=1)
    varrer()
    assert _mensagens(reserva, TipoMensagem.M2) == [(0, None)]
    relogio.momento = thor.inicio - datetime.timedelta(hours=24)
    varrer()
    assert _mensagens(reserva, TipoMensagem.M2) == [(0, None), (1, None)]


@pytest.mark.django_db
def test_cada_remarcacao_tem_a_sua_confirmacao(thor_e_mel, relogio):
    from notificacoes.models import TipoMensagem
    from notificacoes.services import varrer

    reserva, _, _ = thor_e_mel
    pagar(reserva)
    relogio.momento = local_(8, dia=DIA_ANTERIOR)
    remarcar_para(reserva, opcoes(reserva)[-1][0], ator_user=reserva.cliente.user)
    varrer()
    relogio.momento = local_(9, dia=DIA_ANTERIOR)
    remarcar_para(reserva, opcoes(reserva)[0][0], ator_user=reserva.cliente.user)
    varrer()
    assert _mensagens(reserva, TipoMensagem.REMARCADO) == [(1, None), (2, None)]


@pytest.mark.django_db
def test_duas_remarcacoes_antes_da_varredura_confirmam_so_a_ultima(thor_e_mel, relogio):
    """As duas deslizadas para as 7h (janela) falariam do mesmo horário novo."""
    from notificacoes.models import TipoMensagem
    from notificacoes.services import varrer

    reserva, _, _ = thor_e_mel
    pagar(reserva)
    relogio.momento = local_(22, dia=DIA - datetime.timedelta(days=2))
    remarcar_para(reserva, opcoes(reserva)[-1][0], ator_user=reserva.cliente.user)
    relogio.momento = local_(23, dia=DIA - datetime.timedelta(days=2))
    remarcar_para(reserva, opcoes(reserva)[0][0], ator_user=reserva.cliente.user)
    varrer()
    assert _mensagens(reserva, TipoMensagem.REMARCADO) == []  # janela de silêncio
    relogio.momento = local_(7, dia=DIA_ANTERIOR)
    varrer()
    assert _mensagens(reserva, TipoMensagem.REMARCADO) == [(2, None)]


@pytest.mark.django_db
def test_remarcada_e_depois_cancelada_nao_recebe_a_confirmacao(thor_e_mel, relogio):
    from notificacoes.models import TipoMensagem
    from notificacoes.services import varrer

    reserva, thor, mel = thor_e_mel
    pagar(reserva)
    relogio.momento = local_(8, dia=DIA_ANTERIOR)
    remarcar_para(reserva, opcoes(reserva)[-1][0], ator_user=reserva.cliente.user)
    c.cancelar(reserva, None, ator_user=reserva.cliente.user, devolvido_visto=c.previa(reserva).devolvido_centavos)
    varrer()
    assert _mensagens(reserva, TipoMensagem.REMARCADO) == []


# ─── O pet já agendado noutro horário (T-095, A104) ───


def _thor_com_banho_as_15(agenda):
    """O Thor também tem banho às 15h do mesmo dia, noutro pet shop (empresa B)."""
    return criar_agendamento(
        agenda,
        local_(15),
        local_(16),
        reserva=agenda.reserva_b_fixo,
        profissional=agenda.profissional_b,
        status=StatusAgendamento.AGENDADO,
    )


@pytest.mark.django_db
def test_a_lista_nao_oferece_o_horario_em_que_o_pet_ja_tem_outro_agendamento(thor_e_mel, fixo):
    """§4.18 (`docs/status.md` §15, A104): o plano que leva o Thor para 15h, ou o cruza com
    o banho de lá, não aparece. Às 14h (o Thor até as 15h, a Mel às 15h) e às 16h ele
    aparece: o controle — o recurso está livre, quem não está é o pet."""
    reserva, _, _ = thor_e_mel
    pagar(reserva)
    _thor_com_banho_as_15(fixo)

    inicios = [inicio for inicio, _ in opcoes(reserva)]

    assert local_(14) in inicios and local_(16) in inicios
    duracao = datetime.timedelta(hours=1)
    assert not [i for i in inicios if i < local_(16) and i + duracao > local_(15)]


@pytest.mark.django_db
def test_no_movel_a_vaga_inteira_conta_para_o_pet_ja_agendado(movel):
    """Regra A (§10.9): a vaga das 14h vai até as 15h. O banho do Thor às 14h50, noutro
    pet shop, cruza a vaga inteira, e ela sai da lista; a das 16h fica (controle)."""
    parada = declarar(movel, 10, vagas=1)
    reserva = pagar(
        criar_reserva(movel.cliente, movel.fornecedor, [item_movel(movel.pet, parada)], endereco=movel.endereco)
    )
    declarar(movel, 14, vagas=1)
    declarar(movel, 16, vagas=1)
    criar_agendamento(
        movel,
        local_(14, 50),
        local_(15, 50),
        reserva=movel.reserva_b_fixo,
        profissional=movel.profissional_b,
        status=StatusAgendamento.AGENDADO,
    )

    inicios = [inicio for inicio, _ in opcoes(reserva)]

    assert local_(16) in inicios
    assert local_(14) not in inicios


@pytest.mark.django_db
def test_remarcar_para_o_horario_em_que_o_pet_ja_esta_agendado_diz_por_que(thor_e_mel, fixo, logado):
    """A104 — a aba aberta antes do outro banho: o toque nas 15h volta com a mensagem do
    motor, e nada muda. Nunca 500 (§10.6)."""
    reserva, thor, _ = thor_e_mel
    pagar(reserva)
    _thor_com_banho_as_15(fixo)

    resposta = logado.post(reverse("remarcar_reserva", args=[reserva.uuid]), {"inicio": local_(15).isoformat()})

    assert resposta.status_code == 409
    assert "Thor já tem um agendamento às 15h nesse dia" in _texto(resposta.content.decode())
    thor.refresh_from_db()
    assert thor.inicio == local_(10)


@pytest.mark.django_db
def test_remarcar_pela_consulta_para_o_horario_em_que_o_pet_ja_esta_agendado_diz_por_que(
    thor_e_mel, fixo, logado, relogio
):
    """A104 — a mesma recusa na porta da consulta por atraso (*"Não consigo"* → remarcar)."""
    reserva, thor, _ = thor_e_mel
    pagar(reserva)
    _thor_com_banho_as_15(fixo)
    _consultada(reserva, relogio)

    resposta = logado.post(
        reverse("atraso_no_atendimento", args=[reserva.uuid]), {"acao": "remarcar", "inicio": local_(15).isoformat()}
    )

    assert resposta.status_code == 409
    assert "Thor já tem um agendamento às 15h nesse dia" in _texto(resposta.content.decode())
    thor.refresh_from_db()
    assert thor.inicio == local_(10)
