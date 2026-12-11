"""Deslize da fila do Pet Móvel — T-026 (`notificacoes.md` §6.3 N5, §6.4 N9 ·
`docs/arch/modelagem-dados.md` §3.6.9, §3.5.4.5, §3.7.5 · `marca-identidade.md` §6.4, §7.1 ·
`fila-do-dia.html` F1, F4).

O que se prova, por risco:
- **o combinado nunca muda** (§3.6.9): o deslize escreve `inicio_previsto`/`fim_previsto`
  e mais nada — nem o toque em *"Vai atrasar no trajeto?"* mexe em `inicio`;
- **o aviso do N5**: nada abaixo de 20 min; aos 20 a primeira faixa, aos 50 a segunda;
  rodar de novo não repete; da consulta de 1h30 em diante o deslize não avisa; quem a
  van já alcançou não recebe;
- **o motivo do N9** muda só o texto e segue a ordem: *trânsito* só com a declaração
  do dia **e** a medição acima do deslocamento médio — só uma das duas vira
  *"a caminho"*; o anterior em andamento além do previsto é *"anterior demorou"*; o
  primeiro do dia é genérico. O evento `ATRASO_INFORMADO` grava `{motivo, minutos}`;
- **o deslocamento no móvel**: o `clean` recusa o móvel sem ele;
- **isolamento** (§16.1): a empresa B não liga o trânsito nem atrasa a van da A;
- **a tela**: *"Previsto {hora} · combinado {hora}"*, *"Trânsito pesado hoje"* e
  *"Vai atrasar no trajeto?"* da van escolhida.

O relógio é o da suíte: quarta, 16/09/2026 (`tests/apoio_agenda.py`). A van A faz o
Thor às 10h e o Bob às 11h, 45 min cada; o deslocamento médio do móvel é 15 min.
"""

import datetime

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction

from agendamentos.models import (
    Agendamento,
    AgendamentoEvento,
    AtorTipo,
    MotivoAtraso,
    Origem,
    ParadaMovel,
    Reserva,
    StatusAgendamento,
    TipoEvento,
    TransitoPesado,
)
from agendamentos.services import deslize_da_fila as deslize
from contas.models import PerfilCliente
from fornecedores.models import Fornecedor, Van
from notificacoes.models import MensagemEnviada, StatusEntrega, TipoMensagem
from nucleo.tempo import fuso_parede
from pets.models import Raca
from pets.services import criar_pet
from tests.apoio_agenda import HOJE, travado_por_outra_conexao
from tests.apoio_celular import celular_unico

URL = "/painel/agenda/"


def local_(hora, minuto=0, dia=HOJE):
    return datetime.datetime.combine(dia, datetime.time(hora, minuto), tzinfo=fuso_parede())


def _agendar(d, nome, hora, *, van=None, status=StatusAgendamento.AGENDADO, reserva=None):
    if reserva is None:
        usuario = get_user_model().objects.create_user(username=nome, first_name=nome.capitalize())
        cliente = PerfilCliente.objects.create(user=usuario, telefone=celular_unico())
    else:
        cliente = reserva.cliente
    pet = criar_pet(
        cliente=cliente,
        nome=nome.capitalize(),
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2022, 1, 1),
    )
    van = van or d.van_a
    parada = ParadaMovel.objects.create(
        fornecedor=van.fornecedor, regiao=d.regiao, data=HOJE, horario_inicio=datetime.time(hora), vagas=1
    )
    reserva = reserva or Reserva.objects.create(fornecedor=van.fornecedor, cliente=cliente)
    return Agendamento.objects.create(
        reserva=reserva,
        pet=pet,
        van=van,
        parada_movel=parada,
        inicio=local_(hora),
        fim=local_(hora, 45),
        status=status,
        valor_centavos=9000,
        porte=pet.porte,
        pelagem=pet.pelagem,
        peso_kg=pet.peso_kg,
        condicoes_aplicadas=[],
        buffer_minutos=0,
    )


@pytest.fixture
def d(duas_empresas, relogio):
    Fornecedor.objects.filter(pk=duas_empresas.fornecedor_a_movel.pk).update(deslocamento_medio_minutos=15)
    duas_empresas.relogio = relogio
    duas_empresas.thor = _agendar(duas_empresas, "thor", 10)
    duas_empresas.bob = _agendar(duas_empresas, "bob", 11)
    return duas_empresas


def _em_andamento_desde(agendamento, inicio_real):
    Agendamento.objects.filter(pk=agendamento.pk).update(
        status=StatusAgendamento.EM_ANDAMENTO, chegada_real=inicio_real, inicio_real=inicio_real
    )


def _concluido_as(agendamento, fim_real):
    Agendamento.objects.filter(pk=agendamento.pk).update(
        status=StatusAgendamento.CONCLUIDO, chegada_real=agendamento.inicio, inicio_real=agendamento.inicio, fim_real=fim_real
    )


def _andar(d, hora, minuto=0):
    d.relogio.momento = local_(hora, minuto)
    return deslize.andar_fila_da_van(d.van_a.pk, HOJE, d.relogio.momento)


def _avisos(agendamento):
    """Os avisos da RESERVA do agendamento — uma mensagem por reserva (§1.1)."""
    return list(
        MensagemEnviada.objects.filter(
            reserva=agendamento.reserva_id, agendamento__isnull=True, tipo=TipoMensagem.DESLIZE_FILA
        ).order_by("faixa")
    )


def _informados(agendamento):
    return list(
        AgendamentoEvento.objects.filter(agendamento=agendamento, tipo=TipoEvento.ATRASO_INFORMADO).order_by("id")
    )


# ─── o combinado nunca muda (§3.6.9) ───


def test_o_deslize_escreve_so_o_previsto_e_nunca_o_combinado(d):
    """Thor começou às 10h e às 10h55 ainda está no banho: o Bob passa a ser
    previsto para 11h10 (10h55 + 15 de deslocamento). O 11h combinado fica."""
    _em_andamento_desde(d.thor, local_(10))
    _andar(d, 10, 55)

    d.bob.refresh_from_db()
    assert (d.bob.inicio, d.bob.fim) == (local_(11), local_(11, 45))
    assert (d.bob.inicio_previsto, d.bob.fim_previsto) == (local_(11, 10), local_(11, 55))


def test_fila_no_horario_preve_o_combinado(d):
    """Thor concluído às 10h45 + 15 de deslocamento = 11h: o Bob não desliza."""
    _concluido_as(d.thor, local_(10, 45))
    _andar(d, 10, 50)
    d.bob.refresh_from_db()
    assert d.bob.inicio_previsto == local_(11)
    assert _avisos(d.bob) == []


def test_vai_atrasar_no_trajeto_soma_na_previsao_do_proximo_e_nao_no_combinado(d):
    d.relogio.momento = local_(9, 30)
    proximo = deslize.atrasar_trajeto(d.membro_dono_a, d.van_a.uuid, 30)

    assert proximo.pk == d.thor.pk
    assert (proximo.inicio, proximo.inicio_previsto) == (local_(10), local_(10, 30))
    assert proximo.atraso_trajeto_minutos == 30
    # E se acumula: dois toques são 45 min.
    proximo = deslize.atrasar_trajeto(d.membro_dono_a, d.van_a.uuid, 15)
    assert (proximo.inicio, proximo.inicio_previsto) == (local_(10), local_(10, 45))
    # O seguinte desliza junto: Thor previsto 10h45 + 45 de banho + 15 de deslocamento.
    d.bob.refresh_from_db()
    assert (d.bob.inicio, d.bob.inicio_previsto) == (local_(11), local_(11, 45))


def test_vai_atrasar_no_trajeto_so_aceita_os_tres_botoes(d):
    d.relogio.momento = local_(9, 30)
    with pytest.raises(deslize.AjusteRecusado):
        deslize.atrasar_trajeto(d.membro_dono_a, d.van_a.uuid, 600)
    d.thor.refresh_from_db()
    assert d.thor.atraso_trajeto_minutos == 0


def test_vai_atrasar_no_trajeto_vai_para_quem_a_van_ainda_nao_alcancou(d):
    """Thor já chegou: o +15 é do Bob."""
    Agendamento.objects.filter(pk=d.thor.pk).update(chegada_real=local_(10))
    d.relogio.momento = local_(10, 5)
    proximo = deslize.atrasar_trajeto(d.membro_dono_a, d.van_a.uuid, 15)
    assert proximo.pk == d.bob.pk


# ─── o aviso do N5 (§6.3) ───


def test_nada_abaixo_de_20_min(d):
    """Thor no banho até 11h04: o Bob vai a 11h19 — 19 min de deslize, sem aviso."""
    _em_andamento_desde(d.thor, local_(10))
    _andar(d, 11, 4)
    d.bob.refresh_from_db()
    assert deslize.minutos_de_deslize(d.bob) == 19
    assert _avisos(d.bob) == [] and _informados(d.bob) == []


def test_aviso_aos_20_e_aos_50_min_uma_vez_cada(d):
    _em_andamento_desde(d.thor, local_(10))

    _andar(d, 11, 5)  # Bob previsto 11h20: 20 min
    _andar(d, 11, 6)  # 21 min: a mesma faixa, sem repetir
    _andar(d, 11, 34)  # 49 min: ainda a primeira faixa
    assert [m.faixa for m in _avisos(d.bob)] == [1]

    _andar(d, 11, 35)  # 50 min: a segunda
    avisos = _avisos(d.bob)
    assert [m.faixa for m in avisos] == [1, 2]
    assert {m.status_entrega for m in avisos} == {StatusEntrega.SIMULADA}
    assert {m.template for m in avisos} == {MotivoAtraso.ANTERIOR_DEMOROU}

    informados = _informados(d.bob)
    assert [e.dados for e in informados] == [
        {"motivo": MotivoAtraso.ANTERIOR_DEMOROU, "minutos": 20},
        {"motivo": MotivoAtraso.ANTERIOR_DEMOROU, "minutos": 50},
    ]
    # Só registra o aviso: não muda status nem é de ninguém (`cancelamentos.md` §7).
    assert {(e.de_status, e.para_status, e.ator_tipo, e.origem) for e in informados} == {
        (None, None, AtorTipo.SISTEMA, Origem.SISTEMA)
    }


def test_da_consulta_de_1h30_em_diante_o_deslize_nao_avisa(d):
    """Thor no banho até 12h15: o Bob vai a 12h30, 90 min — é a consulta com
    direito de recusa (`cancelamentos.md` §7), não mais um aviso de deslize."""
    _em_andamento_desde(d.thor, local_(10))
    _andar(d, 12, 15)
    d.bob.refresh_from_db()
    assert deslize.minutos_de_deslize(d.bob) == 90
    assert _avisos(d.bob) == []


def test_quem_a_van_ja_alcancou_nao_recebe_aviso(d):
    _em_andamento_desde(d.thor, local_(10))
    Agendamento.objects.filter(pk=d.bob.pk).update(chegada_real=local_(11))  # a van chegou na porta
    _andar(d, 11, 30)
    assert _avisos(d.bob) == []


def test_a_van_atrasada_sem_informacao_nao_avisa_pelo_relogio_sozinho(d):
    """Às 10h20 a van não chegou ao Thor e ninguém tocou em nada: o previsto vira
    "agora", mas o aviso é para quem tem previsto no FUTURO (§6.3) — o relógio
    sozinho não afirma atraso. O Bob, atrás dele, desliza e é avisado."""
    _andar(d, 10, 20)
    d.thor.refresh_from_db()
    d.bob.refresh_from_db()
    assert d.thor.inicio_previsto == local_(10, 20)
    assert _avisos(d.thor) == []
    assert d.bob.inicio_previsto == local_(11, 20)  # 10h20 + 45 + 15
    assert [m.template for m in _avisos(d.bob)] == [MotivoAtraso.GENERICO]


def test_pix_pendente_nao_entra_na_fila(d):
    """A reserva que aguarda o Pix não é atendimento ainda: não recebe previsão."""
    pendente = _agendar(d, "lulu", 12, status=StatusAgendamento.AGUARDANDO_PAGAMENTO)
    _em_andamento_desde(d.thor, local_(10))
    _andar(d, 11, 35)
    pendente.refresh_from_db()
    assert pendente.inicio_previsto is None
    assert _avisos(pendente) == []


def test_dois_pets_da_mesma_reserva_um_aviso_por_faixa(d):
    """§1.1 — o Bob e a Mel são da mesma reserva, em sequência na van: o tutor
    recebe UM aviso por faixa, com o deslize do Bob (o primeiro que a van não
    alcançou), e o `ATRASO_INFORMADO` fica nos dois. Entre os dois não há trajeto:
    é a mesma casa."""
    mel = _agendar(d, "mel", 12, reserva=d.bob.reserva)
    _em_andamento_desde(d.thor, local_(10))

    _andar(d, 11, 5)  # Bob 11h20 (20 min); Mel 11h20 + 45 = 12h05, sem deslocamento: 5 min
    mel.refresh_from_db()
    assert mel.inicio_previsto == local_(12, 5)
    assert [(m.faixa, m.agendamento_id) for m in _avisos(d.bob)] == [(1, None)]
    assert MensagemEnviada.objects.filter(tipo=TipoMensagem.DESLIZE_FILA).count() == 1
    assert [e.dados["minutos"] for e in _informados(d.bob)] == [20]
    assert [e.dados["minutos"] for e in _informados(mel)] == [20]


def test_cancelado_nao_recebe_aviso(d):
    """O Bob cancelado saiu da fila: nem aviso nem `ATRASO_INFORMADO`, mesmo com a
    fila atrasada. (A corrida com o cancelamento é fechada pela trava das linhas
    da fila em `andar_fila_da_van`.)"""
    _em_andamento_desde(d.thor, local_(10))
    Agendamento.objects.filter(pk=d.bob.pk).update(status=StatusAgendamento.CANCELADO)
    _andar(d, 11, 30)
    assert _avisos(d.bob) == [] and _informados(d.bob) == []


def test_previsto_sem_segundos(d):
    """§4.18 — o previsto é ao minuto: a varredura das 11h05m37s grava 11h20, e a
    de 11h05m50s não muda nada."""
    _em_andamento_desde(d.thor, local_(10))
    d.relogio.momento = local_(11, 5) + datetime.timedelta(seconds=37)
    deslize.andar_fila_da_van(d.van_a.pk, HOJE, d.relogio.momento)
    d.bob.refresh_from_db()
    assert d.bob.inicio_previsto == local_(11, 20)


# ─── o motivo do N9 (§6.4) ───


@pytest.mark.parametrize(
    ("declarado", "hora", "esperado"),
    [
        (True, (11, 1), MotivoAtraso.TRANSITO),  # 16 min desde a conclusão > 15: declarado E medido
        (False, (11, 1), MotivoAtraso.A_CAMINHO),  # medido, sem declaração
        (True, (10, 55), MotivoAtraso.A_CAMINHO),  # declarado, a medição não confirma (10 min)
        (False, (10, 55), MotivoAtraso.A_CAMINHO),
    ],
)
def test_transito_so_com_declaracao_e_medicao(d, declarado, hora, esperado):
    """Thor concluído às 10h45; o operador avisou +45 no trajeto ao Bob: previsto
    11h45, 45 min de deslize."""
    _concluido_as(d.thor, local_(10, 45))
    Agendamento.objects.filter(pk=d.bob.pk).update(atraso_trajeto_minutos=45)
    if declarado:
        deslize.ligar_transito(d.membro_dono_a, d.van_a.uuid, True, local_(10, 40))

    _andar(d, *hora)

    assert [(m.faixa, m.template) for m in _avisos(d.bob)] == [(1, esperado)]
    assert _informados(d.bob)[0].dados == {"motivo": esperado, "minutos": 45}


def test_o_primeiro_do_dia_e_generico(d):
    """Sem anterior não há o que medir (§6.4)."""
    d.relogio.momento = local_(9, 30)
    deslize.atrasar_trajeto(d.membro_dono_a, d.van_a.uuid, 30)
    _andar(d, 9, 31)
    assert [m.template for m in _avisos(d.thor)] == [MotivoAtraso.GENERICO]


def test_transito_declarado_vale_so_no_dia(d):
    deslize.ligar_transito(d.membro_dono_a, d.van_a.uuid, True, local_(8))
    deslize.ligar_transito(d.membro_dono_a, d.van_a.uuid, True, local_(8, 5))  # dois tablets: uma linha só
    assert TransitoPesado.objects.filter(van=d.van_a).count() == 1
    assert deslize.transito_declarado(d.van_a, HOJE)
    assert not deslize.transito_declarado(d.van_a, HOJE + datetime.timedelta(days=1))

    deslize.ligar_transito(d.membro_dono_a, d.van_a.uuid, False, local_(9))
    assert not deslize.transito_declarado(d.van_a, HOJE)


# ─── a varredura do worker ───


def test_a_varredura_anda_so_as_vans_com_fila_hoje(d):
    outra = Van.objects.create(fornecedor=d.fornecedor_a_movel, apelido="Van A2", placa="AAA2A22")
    _em_andamento_desde(d.thor, local_(10))
    d.relogio.momento = local_(11, 5)

    andadas = deslize.varrer_deslize(d.relogio.momento)

    assert set(andadas) == {d.van_a.pk}
    assert outra.pk not in andadas
    assert [m.faixa for m in _avisos(d.bob)] == [1]
    assert deslize.tarefa_do_deslize() == 1  # de novo, no mesmo minuto: nada novo
    assert [m.faixa for m in _avisos(d.bob)] == [1]


# ─── o deslocamento no móvel (§3.5.4.5) ───


def test_movel_sem_deslocamento_e_recusado_no_clean(duas_empresas):
    movel = duas_empresas.fornecedor_a_movel
    movel.deslocamento_medio_minutos = None
    with pytest.raises(ValidationError) as erro:
        movel.clean()
    assert "deslocamento_medio_minutos" in erro.value.message_dict

    movel.deslocamento_medio_minutos = 15
    movel.clean()


def test_pet_shop_sem_taxi_dog_continua_sem_deslocamento(duas_empresas):
    fixo = duas_empresas.fornecedor_a_fixo
    assert fixo.deslocamento_medio_minutos is None
    fixo.clean()


# ─── isolamento (§16.1) ───


def test_empresa_b_nao_liga_o_transito_nem_atrasa_a_van_da_a(client, d):
    client.force_login(d.membro_dono_b.user)
    resposta = client.post(f"{URL}vans/{d.van_a.uuid}/transito/", {"ligado": "1", "dia": HOJE.isoformat()})
    assert resposta.status_code == 404
    resposta = client.post(f"{URL}vans/{d.van_a.uuid}/atrasar/", {"minutos": "15", "dia": HOJE.isoformat()})
    assert resposta.status_code == 404
    assert not TransitoPesado.objects.exists()
    d.thor.refresh_from_db()
    assert d.thor.atraso_trajeto_minutos == 0


# ─── a tela (`fila-do-dia.html` F1, F4) ───


def _html(client, d, **params):
    client.force_login(d.membro_dono_a.user)
    resposta = client.get(URL, {"dia": HOJE.isoformat(), **params})
    assert resposta.status_code == 200
    return resposta.content.decode()


def test_tela_mostra_previsto_e_combinado(client, d):
    _em_andamento_desde(d.thor, local_(10))
    _andar(d, 11, 5)
    html = _html(client, d, recurso=d.van_a.uuid)
    assert "Previsto 11h20 · combinado 11h" in html
    # Quem não deslizou não ganha a linha.
    assert html.count("data-previsto-fila") == 1


def test_tela_liga_o_transito_da_van_escolhida(client, d):
    d.relogio.momento = local_(8)
    html = _html(client, d, recurso=d.van_a.uuid)
    assert "Trânsito pesado hoje" in html
    assert "Vale para a Van A, até a meia-noite." in html
    assert 'aria-checked="false"' in html

    resposta = client.post(f"{URL}vans/{d.van_a.uuid}/transito/", {"ligado": "1", "dia": HOJE.isoformat()})
    assert resposta.status_code == 302
    assert deslize.transito_declarado(d.van_a, HOJE)
    assert 'aria-checked="true"' in _html(client, d, recurso=d.van_a.uuid)

    client.post(f"{URL}vans/{d.van_a.uuid}/transito/", {"ligado": "0", "dia": HOJE.isoformat()})
    assert not deslize.transito_declarado(d.van_a, HOJE)


def test_tela_vai_atrasar_no_trajeto_fala_do_proximo_da_van(client, d):
    d.relogio.momento = local_(9, 30)
    html = _html(client, d, recurso=d.van_a.uuid)
    assert "Vai atrasar no trajeto?" in html
    assert "+15 min" in html and "+30 min" in html and "+45 min" in html
    assert "próximo cliente da Van A (Thor)" in html

    resposta = client.post(f"{URL}vans/{d.van_a.uuid}/atrasar/", {"minutos": "15", "dia": HOJE.isoformat()})
    assert resposta.status_code == 302
    d.thor.refresh_from_db()
    assert (d.thor.inicio, d.thor.inicio_previsto) == (local_(10), local_(10, 15))


def test_tela_sem_van_escolhida_nao_mostra_os_controles_do_trajeto(client, d):
    """"Todas": os controles são de UMA van (§7.1), e o dono olhando todas não liga
    o trânsito de nenhuma sem querer."""
    html = _html(client, d, recurso="")
    assert "Trânsito pesado hoje" not in html
    assert "Vai atrasar no trajeto?" not in html


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_a_varredura_trava_a_van_e_nao_o_fornecedor(d):
    """G111 (b), §10.7 — a varredura roda a cada minuto. Se o `select_related`
    travasse o fornecedor junto com a van, toda reserva do móvel (que trava o
    fornecedor, D3b) esperaria por ela, e o `desativar_van` (Fornecedor → Van)
    se cruzaria com ela na ordem inversa."""
    d.relogio.momento = local_(9, 30)
    with transaction.atomic():
        deslize.andar_fila_da_van(d.van_a.pk, HOJE, d.relogio.momento)
        assert travado_por_outra_conexao(Van, d.van_a.pk)
        assert not travado_por_outra_conexao(Fornecedor, d.fornecedor_a_movel.pk)
