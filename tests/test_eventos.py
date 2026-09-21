"""E2.5 — `AgendamentoEvento` e as transições de status (§3.7, §10.10).

Três coisas se provam aqui, e as três no BANCO sempre que é o banco que
manda: o log recusa `UPDATE` e `DELETE` por trigger (decisão 1), a máquina de
estados do §3.7.2 é uma tabela única (decisão 2), e o cancelamento carrega a
antecedência medida contra `inicio` — nunca contra `inicio_previsto`
(decisão 3, §4.17).

A fixture `agenda` mora em `conftest.py`; `criar_agendamento` e
`deve_falhar_com`, em `apoio_agenda.py`.
"""

import datetime

import pytest
from django.db import connection
from psycopg.errors import CheckViolation, RestrictViolation

from agendamentos.models import (
    Agendamento,
    AgendamentoEvento,
    AtorTipo,
    MotivoCancelamento,
    Origem,
    StatusAgendamento,
    TipoEvento,
)
from agendamentos.services.eventos import (
    TRANSICOES,
    TransicaoInvalida,
    antecedencia_minutos,
    registrar_evento,
    transicionar,
)
from tests.apoio_agenda import criar_agendamento, deve_falhar_com

TABELA = AgendamentoEvento._meta.db_table

VALIDAS = sorted((de, para) for de, destinos in TRANSICOES.items() for para in destinos)
INVALIDAS = sorted(
    (de, para) for de in StatusAgendamento for para in StatusAgendamento if para not in TRANSICOES[de]
)


def as_(hora, minuto=0):
    """Um instante fixo em UTC (§4.3) — 21/09/2026, uma segunda-feira."""
    return datetime.datetime(2026, 9, 21, hora, minuto, tzinfo=datetime.UTC)


def um_agendamento(agenda, status=StatusAgendamento.AGENDADO, **campos):
    return criar_agendamento(
        agenda, as_(14), as_(15), profissional=agenda.profissional_a, status=status, **campos
    )


def mover(agenda, agendamento, para, **extra):
    """O ator padrão dos testes: o dono do fornecedor. `origem` é passada
    sempre, e nunca deduzida de `ator_tipo` (§4.6)."""
    return transicionar(
        agendamento,
        para,
        ator_user=agenda.membro_dono_a.user,
        ator_tipo=AtorTipo.FORNECEDOR,
        origem=Origem.FORNECEDOR,
        **extra,
    )


def evento_de(agendamento):
    [evento] = agendamento.eventos.all()
    return evento


# ─── b — o log é append-only, e quem recusa é o BANCO ───


@pytest.fixture
def evento(agenda):
    """Um evento já gravado, para tentar (e não conseguir) mexer nele."""
    agendamento = um_agendamento(agenda)
    return registrar_evento(
        agendamento,
        TipoEvento.TRANSICAO,
        ator_user=agenda.membro_dono_a.user,
        ator_tipo=AtorTipo.FORNECEDOR,
        origem=Origem.FORNECEDOR,
        de_status=StatusAgendamento.AGENDADO,
        para_status=StatusAgendamento.EM_ANDAMENTO,
    )


@pytest.mark.django_db
def test_update_pelo_orm_e_recusado_pelo_trigger(evento):
    with deve_falhar_com(RestrictViolation, "agendamento_evento_append_only"):
        AgendamentoEvento.objects.filter(pk=evento.pk).update(origem=Origem.CLIENTE)


@pytest.mark.django_db
def test_save_da_instancia_e_recusado_pelo_trigger(evento):
    """O caminho mais fácil de cair nele sem querer: mexer no objeto e salvar."""
    evento.origem = Origem.CLIENTE

    with deve_falhar_com(RestrictViolation, "agendamento_evento_append_only"):
        evento.save()


@pytest.mark.django_db
def test_delete_pelo_orm_e_recusado_pelo_trigger(evento):
    with deve_falhar_com(RestrictViolation, "agendamento_evento_append_only"):
        evento.delete()


@pytest.mark.django_db
def test_update_em_sql_cru_e_recusado_pelo_trigger(evento):
    """A trava não é do ORM: SQL direto bate na mesma parede."""
    with deve_falhar_com(RestrictViolation, "agendamento_evento_append_only"), connection.cursor() as cursor:
        cursor.execute(f"UPDATE {TABELA} SET origem = 'CLIENTE' WHERE id = %s", [evento.pk])


@pytest.mark.django_db
def test_delete_em_sql_cru_e_recusado_pelo_trigger(evento):
    with deve_falhar_com(RestrictViolation, "agendamento_evento_append_only"), connection.cursor() as cursor:
        cursor.execute(f"DELETE FROM {TABELA} WHERE id = %s", [evento.pk])


@pytest.mark.django_db
def test_controle_insert_de_evento_continua_passando(agenda, evento):
    """O controle do bloco: o trigger recusa UPDATE e DELETE, não a escrita —
    senão os testes acima passariam com a tabela inutilizável."""
    registrar_evento(
        evento.agendamento,
        TipoEvento.TRANSICAO,
        ator_user=None,
        ator_tipo=AtorTipo.SISTEMA,
        origem=Origem.SISTEMA,
        de_status=StatusAgendamento.EM_ANDAMENTO,
        para_status=StatusAgendamento.CONCLUIDO,
    )

    assert evento.agendamento.eventos.count() == 2


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_truncate_nao_e_bloqueado_pelo_trigger(agenda):
    """§10.10, decisão 1 — `BEFORE UPDATE OR DELETE ... FOR EACH ROW` não
    dispara em TRUNCATE, e isso é de propósito: TRUNCATE é o que o teardown
    de teste transacional e o `flush` usam. Se um dia alguém acrescentar
    `OR TRUNCATE` ao trigger, é este teste que grita."""
    agendamento = um_agendamento(agenda)
    registrar_evento(
        agendamento,
        TipoEvento.TRANSICAO,
        ator_user=None,
        ator_tipo=AtorTipo.SISTEMA,
        origem=Origem.SISTEMA,
        de_status=StatusAgendamento.AGENDADO,
        para_status=StatusAgendamento.CANCELADO,
    )

    with connection.cursor() as cursor:
        cursor.execute(f"TRUNCATE {TABELA}")

    assert AgendamentoEvento.objects.count() == 0


# ─── a — a máquina de estados do §3.7.2, numa tabela só ───


@pytest.mark.django_db
@pytest.mark.parametrize(("de", "para"), VALIDAS, ids=lambda s: str(s))
def test_cada_transicao_valida_passa_e_grava_evento(agenda, de, para):
    agendamento = um_agendamento(agenda, status=de)

    mover(agenda, agendamento, para)

    agendamento.refresh_from_db()
    assert agendamento.status == para
    evento = evento_de(agendamento)
    assert (evento.tipo, evento.de_status, evento.para_status) == (TipoEvento.TRANSICAO, de, para)
    assert (evento.ator_tipo, evento.origem) == (AtorTipo.FORNECEDOR, Origem.FORNECEDOR)
    assert evento.ator_user == agenda.membro_dono_a.user


@pytest.mark.django_db
@pytest.mark.parametrize(("de", "para"), INVALIDAS, ids=lambda s: str(s))
def test_cada_transicao_invalida_e_recusada_sem_deixar_rastro(agenda, de, para):
    """Inclui o caso do enunciado (CANCELADO → EM_ANDAMENTO), os estados
    terminais e todo `X → X`: repetir não é transição."""
    agendamento = um_agendamento(agenda, status=de)

    with pytest.raises(TransicaoInvalida):
        mover(agenda, agendamento, para)

    agendamento.refresh_from_db()
    assert agendamento.status == de
    assert agendamento.eventos.count() == 0


@pytest.mark.django_db
def test_transicao_decide_pela_linha_do_banco_e_nao_pela_instancia_em_memoria(agenda):
    """Entre a leitura da tela e o clique, outra sessão cancelou. A instância
    em memória ainda diz AGENDADO; quem manda é a linha travada."""
    agendamento = um_agendamento(agenda)
    Agendamento.objects.filter(pk=agendamento.pk).update(status=StatusAgendamento.CANCELADO)

    with pytest.raises(TransicaoInvalida):
        mover(agenda, agendamento, StatusAgendamento.EM_ANDAMENTO)


@pytest.mark.django_db
def test_transicao_sincroniza_a_instancia_de_quem_chamou(agenda):
    """Sem isso, um `save()` da instância adiante regravaria o status velho."""
    agendamento = um_agendamento(agenda)

    mover(agenda, agendamento, StatusAgendamento.EM_ANDAMENTO)

    assert agendamento.status == StatusAgendamento.EM_ANDAMENTO


# ─── c — a antecedência, contra `inicio` e nunca contra `inicio_previsto` ───


@pytest.fixture
def relogio(monkeypatch):
    """`agora()` congelado 3h45 antes do horário combinado — 225 minutos."""
    momento = as_(14) - datetime.timedelta(minutes=225)
    monkeypatch.setattr("agendamentos.services.eventos.agora", lambda: momento)
    return momento


@pytest.mark.django_db
def test_cancelamento_grava_a_antecedencia_contra_o_horario_combinado(agenda, relogio):
    """§4.17 — `inicio_previsto` está 3h à frente de propósito: se a âncora
    fosse ele, sairia 405 em vez de 225, e a escada de retenção da E5 (4h =
    240 min) decidiria ao contrário."""
    agendamento = um_agendamento(agenda, inicio_previsto=as_(17), fim_previsto=as_(18))

    mover(agenda, agendamento, StatusAgendamento.CANCELADO)

    assert evento_de(agendamento).dados["antecedencia_minutos"] == 225


@pytest.mark.django_db
def test_antecedencia_e_negativa_depois_do_horario_combinado(agenda, monkeypatch):
    """O sinal é informação, não erro: cancelar depois da hora é um caso real."""
    monkeypatch.setattr("agendamentos.services.eventos.agora", lambda: as_(14) + datetime.timedelta(minutes=30))
    agendamento = um_agendamento(agenda)

    mover(agenda, agendamento, StatusAgendamento.CANCELADO)

    assert evento_de(agendamento).dados["antecedencia_minutos"] == -30


@pytest.mark.django_db
def test_controle_transicao_que_nao_e_cancelamento_nao_grava_antecedencia(agenda, relogio):
    """O controle: se toda transição gravasse, o teste acima não provaria nada
    sobre o §3.7.5, que fala de CANCELADO e REAGENDADO."""
    agendamento = um_agendamento(agenda)

    mover(agenda, agendamento, StatusAgendamento.EM_ANDAMENTO)

    assert "antecedencia_minutos" not in evento_de(agendamento).dados


@pytest.mark.django_db
def test_antecedencia_em_minutos_inteiros_nao_arredonda_a_borda(agenda, monkeypatch):
    """Decisão 3 — a borda da E5 é 4h = 240 min. Faltando 240 min e 59 s, o
    truncamento para baixo dá 240, nunca 241: o número nunca compra uma faixa
    melhor do que a que o relógio deu."""
    monkeypatch.setattr(
        "agendamentos.services.eventos.agora",
        lambda: as_(14) - datetime.timedelta(minutes=240, seconds=59),
    )
    agendamento = um_agendamento(agenda)

    assert antecedencia_minutos(agendamento) == 240


# ─── Motivo: lista fechada, e `OUTRO` exige texto (C7) ───


@pytest.mark.django_db
def test_motivo_outro_sem_texto_e_recusado(agenda):
    agendamento = um_agendamento(agenda)

    with pytest.raises(TransicaoInvalida):
        mover(agenda, agendamento, StatusAgendamento.CANCELADO, motivo=MotivoCancelamento.OUTRO, motivo_texto="   ")

    assert agendamento.eventos.count() == 0


@pytest.mark.django_db
def test_motivo_outro_com_texto_guarda_o_texto_nos_dados(agenda):
    agendamento = um_agendamento(agenda)

    mover(
        agenda,
        agendamento,
        StatusAgendamento.CANCELADO,
        motivo=MotivoCancelamento.OUTRO,
        motivo_texto="  Rua interditada  ",
    )

    evento = evento_de(agendamento)
    assert evento.motivo == MotivoCancelamento.OUTRO
    assert evento.dados["motivo_texto"] == "Rua interditada"


@pytest.mark.django_db
def test_motivo_fora_de_cancelamento_e_recusado(agenda):
    agendamento = um_agendamento(agenda)

    with pytest.raises(TransicaoInvalida):
        mover(agenda, agendamento, StatusAgendamento.EM_ANDAMENTO, motivo=MotivoCancelamento.SAUDE)


@pytest.mark.django_db
def test_banco_tambem_recusa_motivo_fora_de_cancelamento(agenda):
    """A mesma regra na camada de baixo: o serviço dá a mensagem, o CHECK
    garante que nenhum outro caminho escape."""
    agendamento = um_agendamento(agenda)

    with deve_falhar_com(CheckViolation, "evento_motivo_so_em_cancelamento"):
        registrar_evento(
            agendamento,
            TipoEvento.TRANSICAO,
            ator_user=None,
            ator_tipo=AtorTipo.SISTEMA,
            origem=Origem.SISTEMA,
            de_status=StatusAgendamento.AGENDADO,
            para_status=StatusAgendamento.EM_ANDAMENTO,
            motivo=MotivoCancelamento.SAUDE,
        )


# ─── O CHECK que impede `tipo` e o par de status de se contradizerem ───


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("tipo", "de_status", "para_status"),
    [
        (TipoEvento.CRIADO, StatusAgendamento.AGENDADO, StatusAgendamento.EM_ANDAMENTO),
        (TipoEvento.CRIADO, None, None),
        (TipoEvento.TRANSICAO, None, StatusAgendamento.AGENDADO),
        (TipoEvento.TRANSICAO, StatusAgendamento.AGENDADO, None),
        (TipoEvento.TRANSICAO, StatusAgendamento.AGENDADO, StatusAgendamento.AGENDADO),
        (TipoEvento.REMANEJADO, StatusAgendamento.AGENDADO, StatusAgendamento.EM_ANDAMENTO),
        (TipoEvento.REAGENDADO, None, StatusAgendamento.AGENDADO),
    ],
)
def test_check_recusa_tipo_incoerente_com_o_par_de_status(agenda, tipo, de_status, para_status):
    agendamento = um_agendamento(agenda)

    with deve_falhar_com(CheckViolation, "evento_status_coerente_com_tipo"):
        registrar_evento(
            agendamento,
            tipo,
            ator_user=None,
            ator_tipo=AtorTipo.SISTEMA,
            origem=Origem.SISTEMA,
            de_status=de_status,
            para_status=para_status,
        )


@pytest.mark.django_db
def test_valor_fora_do_enum_e_falha_barulhenta(agenda):
    """§4.23 — bug de quem chama estoura; `origem` errada não vira default
    silencioso, porque é ela que decide dinheiro (§4.6)."""
    agendamento = um_agendamento(agenda)

    with pytest.raises(ValueError):
        registrar_evento(
            agendamento,
            TipoEvento.REMANEJADO,
            ator_user=None,
            ator_tipo=AtorTipo.SISTEMA,
            origem="FORNECEDOR_TALVEZ",
        )


# ─── f — isolamento §16.1, padrão da E1.3 ───


@pytest.fixture
def eventos_nas_duas_empresas(agenda):
    """Um evento em cada fornecedor que a fixture `agenda` monta."""

    def evento_em(**recurso):
        agendamento = criar_agendamento(agenda, as_(14), as_(15), **recurso)
        return registrar_evento(
            agendamento,
            TipoEvento.TRANSICAO,
            ator_user=None,
            ator_tipo=AtorTipo.SISTEMA,
            origem=Origem.SISTEMA,
            de_status=StatusAgendamento.AGUARDANDO_PAGAMENTO,
            para_status=StatusAgendamento.EXPIRADO,
        )

    return {
        "a_fixo": evento_em(profissional=agenda.profissional_a, reserva=agenda.reserva_a_fixo),
        "a_movel": evento_em(van=agenda.van_a, parada_movel=agenda.parada_a, reserva=agenda.reserva_a_movel),
        "b_fixo": evento_em(profissional=agenda.profissional_b, reserva=agenda.reserva_b_fixo),
    }


@pytest.mark.django_db
def test_evento_isolamento_por_empresa(agenda, eventos_nas_duas_empresas):
    visiveis = set(AgendamentoEvento.objects.para(agenda.membro_dono_a))

    assert visiveis == {eventos_nas_duas_empresas["a_fixo"], eventos_nas_duas_empresas["a_movel"]}


@pytest.mark.django_db
def test_evento_isolamento_por_unidade(agenda, eventos_nas_duas_empresas):
    visiveis = set(AgendamentoEvento.objects.para(agenda.membro_operador_a_fixo))

    assert visiveis == {eventos_nas_duas_empresas["a_fixo"]}
