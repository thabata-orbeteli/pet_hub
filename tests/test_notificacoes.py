"""O motor de notificações (T-022) — `docs/arch/motor-notificacoes.md` §15 e a régua
de `docs/notificacoes.md` §2 e §3.

O que se prova, por risco:
- **idempotência** (§15.2): duas varreduras não geram a mesma mensagem, e o banco
  recusa a duplicata mesmo de quem pula o código (a varredura concorrente);
- **janela de silêncio** (§3): o disparo fora dela desliza para frente, nunca para
  trás; o deslize que passa do atendimento vira `SUPRIMIDA` com motivo;
- **o estado atual manda** (§15.1): confirmar muda a M3 e a M4; reserva cancelada
  não é selecionada; Pix não confirmado não recebe a régua;
- **supressão por proximidade** (§2.2): a sequência efetiva de cada antecedência;
- **nenhuma chamada de rede**: o MVP só simula (`SIMULADA`).

Os momentos são passados à varredura explicitamente; `criado_em` da reserva é
ajustado por `update()` para fixar a antecedência.
"""

import ast
import datetime
import inspect
import socket

import pytest
from django.db import IntegrityError, transaction

from agendamentos.models import Confirmacao, Reserva, StatusAgendamento
from notificacoes import services as motor
from notificacoes.models import (
    MensagemEnviada,
    MotivoSupressao,
    StatusEntrega,
    TipoMensagem,
)
from nucleo.parametros import REGISTRO, Parametro
from nucleo.tempo import fuso_parede
from pets.models import Raca
from pets.services import criar_pet
from tests.apoio_agenda import HOJE, criar_agendamento

pytestmark = pytest.mark.django_db


def local_(dia, hora, minuto=0):
    return datetime.datetime.combine(
        dia, datetime.time(hora, minuto), tzinfo=fuso_parede()
    )


def dia_(delta):
    return HOJE + datetime.timedelta(days=delta)


def _reserva(
    agenda,
    inicio,
    criada_em,
    *,
    status=StatusAgendamento.AGENDADO,
    confirmacao=Confirmacao.AGUARDANDO,
):
    reserva = Reserva.objects.create(
        fornecedor=agenda.fornecedor_a_fixo, cliente=agenda.cliente
    )
    Reserva.objects.filter(pk=reserva.pk).update(criado_em=criada_em)
    criar_agendamento(
        agenda,
        inicio,
        inicio + datetime.timedelta(hours=1),
        reserva=reserva,
        profissional=agenda.profissional_a,
        status=status,
        confirmacao=confirmacao,
    )
    reserva.refresh_from_db()
    return reserva


def _linhas(reserva):
    return {m.tipo: m for m in MensagemEnviada.objects.filter(reserva=reserva)}


# ─── janela de silêncio (§3) ───


@pytest.mark.parametrize(
    ("entra", "sai"),
    [
        (local_(dia_(0), 21, 30), local_(dia_(1), 7)),  # 21h30 → 7h do dia seguinte
        (local_(dia_(0), 21, 0), local_(dia_(1), 7)),  # o fechamento já é fora
        (
            local_(dia_(0), 3, 0),
            local_(dia_(0), 7),
        ),  # madrugada → 7h do MESMO dia, nunca o anterior
        (local_(dia_(0), 20, 59), local_(dia_(0), 20, 59)),  # dentro: não mexe
        (local_(dia_(0), 7, 0), local_(dia_(0), 7, 0)),  # a abertura é dentro
    ],
)
def test_janela_desliza_para_frente(entra, sai):
    saida = motor.deslizar_para_janela(entra)
    assert saida == sai
    assert saida >= entra  # nunca para trás


def test_janela_le_o_parametro(monkeypatch):
    """§4.12 — a janela é configurável, não constante."""
    monkeypatch.setitem(
        REGISTRO,
        "JANELA_SILENCIO_FIM_HORA",
        Parametro(22, "notificacoes.md §3", "teste"),
    )
    assert motor.deslizar_para_janela(local_(dia_(0), 21, 30)) == local_(
        dia_(0), 21, 30
    )


def test_disparo_das_21h30_desliza_para_as_7h(agenda):
    """M2 de um atendimento às 21h30 de amanhã cai às 21h30 de hoje: só sai às 7h."""
    reserva = _reserva(agenda, local_(dia_(2), 21, 30), local_(dia_(-5), 10))
    m2_calculada = local_(dia_(1), 21, 30)

    motor.varrer(local_(dia_(1), 20, 59))  # antes da M2: nada antecipa
    motor.varrer(m2_calculada)
    motor.varrer(local_(dia_(2), 6, 59))
    assert TipoMensagem.M2 not in _linhas(reserva)

    motor.varrer(local_(dia_(2), 7, 0))
    m2 = _linhas(reserva)[TipoMensagem.M2]
    assert m2.status_entrega == StatusEntrega.SIMULADA
    assert m2.enviada_em == local_(dia_(2), 7, 0)


def test_m4_empurrada_para_depois_do_atendimento_vira_suprimida(agenda):
    """§3, a tabela: atendimento às 7h → M4 às 3h → desliza para as 7h = o
    atendimento → não envia, e o não-envio fica registrado."""
    reserva = _reserva(agenda, local_(dia_(2), 7), local_(dia_(-5), 10))

    motor.varrer(local_(dia_(2), 3, 0))

    m4 = _linhas(reserva)[TipoMensagem.M4]
    assert m4.status_entrega == StatusEntrega.SUPRIMIDA
    assert m4.motivo_supressao == MotivoSupressao.JANELA_DE_SILENCIO
    assert m4.enviada_em is None


def test_m4_das_4h_sai_as_7h_quando_o_atendimento_e_as_8h(agenda):
    """§3, a tabela: 8h → M4 às 4h → real às 7h (1h de antecedência)."""
    reserva = _reserva(agenda, local_(dia_(2), 8), local_(dia_(-5), 10))

    motor.varrer(local_(dia_(2), 4, 0))
    assert TipoMensagem.M4 not in _linhas(reserva)

    motor.varrer(local_(dia_(2), 7, 0))
    assert _linhas(reserva)[TipoMensagem.M4].status_entrega == StatusEntrega.SIMULADA


# ─── idempotência (§15.2) ───


def test_duas_varreduras_nao_geram_a_mesma_mensagem(agenda):
    reserva = _reserva(agenda, local_(dia_(2), 11), local_(dia_(-5), 10))
    momento = local_(dia_(2), 7, 5)  # M2, M3 e M4 já chegaram

    primeira = motor.varrer(momento)
    segunda = motor.varrer(momento)
    terceira = motor.varrer(momento + datetime.timedelta(minutes=1))

    assert {m.tipo for m in primeira} == {
        TipoMensagem.M1,
        TipoMensagem.M2,
        TipoMensagem.M3,
        TipoMensagem.M4,
    }
    assert segunda == [] and terceira == []
    assert MensagemEnviada.objects.filter(reserva=reserva).count() == 4


def test_banco_recusa_a_mensagem_duplicada_da_reserva(agenda):
    """A trava é do banco: a varredura concorrente que leu antes da outra gravar
    passa pelo código, mas não pelo UNIQUE (NULL de `agendamento` incluído)."""
    reserva = _reserva(agenda, local_(dia_(2), 11), local_(dia_(-5), 10))
    linha = {
        "reserva": reserva,
        "tipo": TipoMensagem.M2,
        "status_entrega": StatusEntrega.SIMULADA,
    }
    MensagemEnviada.objects.create(**linha)

    with (
        pytest.raises(IntegrityError, match="mensagem_unica_por_reserva"),
        transaction.atomic(),
    ):
        MensagemEnviada.objects.create(**linha)

    # O caminho da varredura: ON CONFLICT DO NOTHING, sem erro e sem segunda linha.
    MensagemEnviada.objects.bulk_create(
        [MensagemEnviada(**linha)], ignore_conflicts=True
    )
    assert (
        MensagemEnviada.objects.filter(reserva=reserva, tipo=TipoMensagem.M2).count()
        == 1
    )


def test_banco_recusa_a_mensagem_duplicada_do_agendamento(agenda):
    reserva = _reserva(agenda, local_(dia_(2), 11), local_(dia_(-5), 10))
    agendamento = reserva.agendamentos.get()
    linha = {
        "reserva": reserva,
        "agendamento": agendamento,
        "tipo": TipoMensagem.CONCLUIDO,
        "status_entrega": StatusEntrega.SIMULADA,
    }
    MensagemEnviada.objects.create(**linha)
    with (
        pytest.raises(IntegrityError, match="mensagem_unica_por_agendamento"),
        transaction.atomic(),
    ):
        MensagemEnviada.objects.create(**linha)
    # A faixa entra na chave (§15.2, DESLIZE_FILA): outra faixa é outra mensagem.
    MensagemEnviada.objects.create(**{**linha, "faixa": 1})


def test_suprimida_sem_motivo_e_recusada_pelo_banco(agenda):
    reserva = _reserva(agenda, local_(dia_(2), 11), local_(dia_(-5), 10))
    with (
        pytest.raises(IntegrityError, match="mensagem_suprimida_com_motivo"),
        transaction.atomic(),
    ):
        MensagemEnviada.objects.create(
            reserva=reserva,
            tipo=TipoMensagem.M4,
            status_entrega=StatusEntrega.SUPRIMIDA,
        )
    with (
        pytest.raises(IntegrityError, match="mensagem_suprimida_com_motivo"),
        transaction.atomic(),
    ):
        MensagemEnviada.objects.create(
            reserva=reserva,
            tipo=TipoMensagem.M4,
            status_entrega=StatusEntrega.SIMULADA,
            motivo_supressao=MotivoSupressao.JANELA_DE_SILENCIO,
        )


# ─── o estado atual manda (§15.1, §2.1) ───


@pytest.mark.parametrize(
    ("confirmacao", "template"),
    [
        (Confirmacao.CONFIRMADO, "M4A"),
        (Confirmacao.AGUARDANDO, "M4B"),
        (Confirmacao.NAO_RESPONDEU, "M4B"),
    ],
)
def test_m4_ramificada_pela_confirmacao_atual(agenda, confirmacao, template):
    reserva = _reserva(agenda, local_(dia_(2), 15), local_(dia_(-5), 10))
    motor.varrer(local_(dia_(1), 16))  # M2 sai sem confirmação
    reserva.agendamentos.update(confirmacao=confirmacao)  # o tutor responde depois

    motor.varrer(local_(dia_(2), 11))
    assert _linhas(reserva)[TipoMensagem.M4].template == template


def test_confirmar_cala_a_m3_de_atendimento_da_manha(agenda):
    """§2: M3 só se a M2 não foi respondida OU o atendimento é depois das 12h."""
    confirmou = _reserva(
        agenda,
        local_(dia_(2), 10),
        local_(dia_(-5), 10),
        confirmacao=Confirmacao.CONFIRMADO,
    )
    nao_respondeu = _reserva(agenda, local_(dia_(2), 11), local_(dia_(-5), 10))

    motor.varrer(local_(dia_(2), 7, 0))

    assert TipoMensagem.M3 not in _linhas(confirmou)
    assert (
        _linhas(nao_respondeu)[TipoMensagem.M3].status_entrega == StatusEntrega.SIMULADA
    )


def test_m3_sai_a_tarde_mesmo_confirmada(agenda):
    reserva = _reserva(
        agenda,
        local_(dia_(2), 14),
        local_(dia_(-5), 10),
        confirmacao=Confirmacao.CONFIRMADO,
    )
    motor.varrer(local_(dia_(2), 7, 0))
    assert TipoMensagem.M3 in _linhas(reserva)


def test_multi_pet_so_e_confirmada_com_todos_os_pets(agenda):
    """§1.1 — uma mensagem por reserva: se um pet não confirmou, a M4 ainda pede."""
    reserva = _reserva(
        agenda,
        local_(dia_(2), 15),
        local_(dia_(-5), 10),
        confirmacao=Confirmacao.CONFIRMADO,
    )
    mel = criar_pet(
        cliente=agenda.cliente,
        nome="Mel",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2022, 1, 1),
    )
    criar_agendamento(
        agenda,
        local_(dia_(2), 15),
        local_(dia_(2), 16),
        reserva=reserva,
        pet=mel,
        profissional=agenda.profissional_a2,
        status=StatusAgendamento.AGENDADO,
    )

    motor.varrer(local_(dia_(2), 11))

    linhas = MensagemEnviada.objects.filter(reserva=reserva, tipo=TipoMensagem.M4)
    assert linhas.count() == 1  # uma por reserva, não por pet
    assert linhas.get().template == "M4B"


def test_reserva_cancelada_nao_e_selecionada(agenda):
    reserva = _reserva(agenda, local_(dia_(2), 15), local_(dia_(-5), 10))
    motor.varrer(local_(dia_(-5), 10, 1))  # a M1 saiu
    reserva.agendamentos.update(status=StatusAgendamento.CANCELADO)

    motor.varrer(local_(dia_(2), 11))
    assert set(_linhas(reserva)) == {TipoMensagem.M1}


def test_pix_nao_confirmado_recebe_m1_e_nao_a_regua(agenda):
    """A M1 é a "Reserva criada", que pede o Pix; M2–M4 só com o Pix confirmado."""
    reserva = _reserva(
        agenda,
        local_(dia_(2), 15),
        local_(dia_(-5), 10),
        status=StatusAgendamento.AGUARDANDO_PAGAMENTO,
    )
    motor.varrer(local_(dia_(-5), 10, 1))
    motor.varrer(local_(dia_(2), 11))
    assert set(_linhas(reserva)) == {TipoMensagem.M1}
    assert _linhas(reserva)[TipoMensagem.M1].status_entrega == StatusEntrega.SIMULADA


# ─── supressão por proximidade (§2.2) ───


@pytest.mark.parametrize(
    ("horas_de_antecedencia", "esperadas"),
    [
        (48, {TipoMensagem.M1, TipoMensagem.M2, TipoMensagem.M3, TipoMensagem.M4}),
        (26, {TipoMensagem.M1, TipoMensagem.M2, TipoMensagem.M3, TipoMensagem.M4}),
        (25, {TipoMensagem.M1, TipoMensagem.M4}),  # 6h a 26h: M1 → M4
        (6, {TipoMensagem.M1, TipoMensagem.M4}),
        (5, {TipoMensagem.M1}),  # < 6h: só M1
    ],
)
def test_sequencia_efetiva_pela_antecedencia(agenda, horas_de_antecedencia, esperadas):
    inicio = local_(dia_(3), 16)
    criada = inicio - datetime.timedelta(hours=horas_de_antecedencia)
    reserva = _reserva(agenda, inicio, criada)

    # Uma varredura por minuto relevante: cada mensagem no seu momento.
    for momento in (
        criada,
        inicio - datetime.timedelta(hours=24),
        local_(dia_(3), 7),
        inicio - datetime.timedelta(hours=4),
    ):
        if momento >= criada:
            motor.varrer(momento)

    assert set(_linhas(reserva)) == esperadas
    assert all(
        m.status_entrega == StatusEntrega.SIMULADA for m in _linhas(reserva).values()
    )


# ─── o worker atrasado (§4.23) ───


def test_varredura_atrasada_registra_em_vez_de_mandar_texto_velho(agenda):
    """Worker parado das 10h às 14h: a M4 das 11h já não serve ("faltam 4h")."""
    reserva = _reserva(agenda, local_(dia_(2), 15), local_(dia_(-5), 10))
    motor.varrer(local_(dia_(2), 14))
    m4 = _linhas(reserva)[TipoMensagem.M4]
    assert m4.status_entrega == StatusEntrega.SUPRIMIDA
    assert m4.motivo_supressao == MotivoSupressao.PASSOU_DO_MOMENTO


def test_atendimento_que_ja_passou_nao_e_varrido(agenda):
    reserva = _reserva(agenda, local_(dia_(2), 15), local_(dia_(-5), 10))
    motor.varrer(local_(dia_(2), 15, 30))
    assert not MensagemEnviada.objects.filter(reserva=reserva).exists()


# ─── nenhuma chamada de rede ───


def test_varredura_nao_abre_conexao_de_rede(agenda, monkeypatch):
    """O MVP só simula: nenhum socket do Python é aberto (o Postgres fala pela libpq)."""
    _reserva(agenda, local_(dia_(2), 11), local_(dia_(-5), 10))

    def proibido(*args, **kwargs):
        raise AssertionError("o motor tentou abrir conexão de rede")

    monkeypatch.setattr(socket.socket, "connect", proibido)
    monkeypatch.setattr(socket, "create_connection", proibido)

    linhas = motor.varrer(local_(dia_(2), 7, 5))
    assert linhas and all(m.id_externo == "" for m in linhas)


def test_motor_nao_importa_cliente_http():
    arvore = ast.parse(inspect.getsource(motor))
    importados = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            importados.update(a.name.split(".")[0] for a in no.names)
        elif isinstance(no, ast.ImportFrom) and no.module:
            importados.add(no.module.split(".")[0])
    assert importados.isdisjoint(
        {"requests", "httpx", "urllib", "urllib3", "http", "socket", "aiohttp"}
    )


def test_tarefa_do_worker_esta_agendada():
    from nucleo.worker import AGENDAMENTOS

    assert any(
        item["func"] == "notificacoes.services.tarefa_de_varrer"
        for item in AGENDAMENTOS
    )


# ─── bordas pedidas pelos revisores ───


@pytest.mark.parametrize(
    ("atraso_minutos", "status"),
    [(30, StatusEntrega.SIMULADA), (31, StatusEntrega.SUPRIMIDA)],
)
def test_borda_do_atraso_maximo(agenda, atraso_minutos, status):
    """`NOTIFICACAO_ATRASO_MAXIMO_MINUTOS` = 30: 30 min de atraso ainda envia, 31 não."""
    reserva = _reserva(agenda, local_(dia_(2), 15), local_(dia_(-5), 10))
    motor.varrer(local_(dia_(2), 11) + datetime.timedelta(minutes=atraso_minutos))
    assert _linhas(reserva)[TipoMensagem.M4].status_entrega == status


def test_m4_que_desliza_para_um_minuto_antes_do_atendimento_sai(agenda):
    """Atendimento às 7h01 → M4 às 3h01 → real às 7h, antes do início: envia."""
    reserva = _reserva(agenda, local_(dia_(2), 7, 1), local_(dia_(-5), 10))
    motor.varrer(local_(dia_(2), 7, 0))
    assert _linhas(reserva)[TipoMensagem.M4].status_entrega == StatusEntrega.SIMULADA


def test_confirmar_depois_da_m2_cala_a_m3(agenda):
    """O estado de quando a M3 é varrida manda, não o de quando a M2 saiu."""
    reserva = _reserva(agenda, local_(dia_(2), 10), local_(dia_(-5), 10))
    motor.varrer(local_(dia_(1), 10))
    assert _linhas(reserva)[TipoMensagem.M2].status_entrega == StatusEntrega.SIMULADA
    reserva.agendamentos.update(confirmacao=Confirmacao.CONFIRMADO)

    motor.varrer(local_(dia_(2), 7, 0))
    assert TipoMensagem.M3 not in _linhas(reserva)


def test_m3_de_atendimento_na_abertura_da_janela_fica_registrada(agenda):
    """Atendimento às 6h30 sem resposta à M2: a M3 da manhã nunca sairia — e a
    ausência vira linha SUPRIMIDA, não silêncio (§3, regra 4)."""
    reserva = _reserva(agenda, local_(dia_(2), 6, 30), local_(dia_(-5), 10))
    motor.varrer(local_(dia_(2), 2, 30))  # o momento da M4

    linhas = _linhas(reserva)
    assert linhas[TipoMensagem.M3].status_entrega == StatusEntrega.SUPRIMIDA
    assert (
        linhas[TipoMensagem.M3].motivo_supressao == MotivoSupressao.JANELA_DE_SILENCIO
    )
    assert (
        linhas[TipoMensagem.M4].motivo_supressao == MotivoSupressao.JANELA_DE_SILENCIO
    )


def _segundo_pet(agenda, reserva, inicio, **campos):
    mel = criar_pet(
        cliente=agenda.cliente,
        nome="Mel",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2022, 1, 1),
    )
    return criar_agendamento(
        agenda,
        inicio,
        inicio + datetime.timedelta(hours=1),
        reserva=reserva,
        pet=mel,
        profissional=agenda.profissional_a2,
        **campos,
    )


def test_cancelar_um_pet_nao_para_a_regua_do_outro(agenda):
    reserva = _reserva(agenda, local_(dia_(2), 15), local_(dia_(-5), 10))
    _segundo_pet(
        agenda, reserva, local_(dia_(2), 15), status=StatusAgendamento.CANCELADO
    )
    motor.varrer(local_(dia_(2), 11))
    assert _linhas(reserva)[TipoMensagem.M4].status_entrega == StatusEntrega.SIMULADA


def test_janela_compara_com_o_inicio_do_pet_com_pix_confirmado(agenda):
    """Pet sem Pix às 7h e pet pago às 8h: a M4 (4h → desliza para 7h) é do pago,
    e 7h < 8h — sai. Com o início do pet sem Pix ela seria suprimida à toa."""
    reserva = _reserva(agenda, local_(dia_(2), 8), local_(dia_(-5), 10))
    _segundo_pet(
        agenda,
        reserva,
        local_(dia_(2), 7),
        status=StatusAgendamento.AGUARDANDO_PAGAMENTO,
    )
    motor.varrer(local_(dia_(2), 7, 0))
    assert _linhas(reserva)[TipoMensagem.M4].status_entrega == StatusEntrega.SIMULADA


def test_m1_de_worker_parado_fica_registrada_como_atrasada(agenda):
    """A M1 pede o Pix de 20 min: chegar 31 min depois não serve — registra."""
    reserva = _reserva(agenda, local_(dia_(2), 15), local_(dia_(0), 10))
    motor.varrer(local_(dia_(0), 10, 31))
    m1 = _linhas(reserva)[TipoMensagem.M1]
    assert (m1.status_entrega, m1.motivo_supressao) == (
        StatusEntrega.SUPRIMIDA,
        MotivoSupressao.PASSOU_DO_MOMENTO,
    )


def test_admin_do_log_e_so_leitura(rf):
    from django.contrib import admin

    modeladmin = admin.site._registry[MensagemEnviada]
    pedido = rf.get("/")
    assert not modeladmin.has_add_permission(pedido)
    assert not modeladmin.has_change_permission(pedido)
    assert not modeladmin.has_delete_permission(pedido)
