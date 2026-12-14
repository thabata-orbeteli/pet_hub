"""E2.1 — as travas do banco em `Reserva`/`Agendamento` (§10.2, §10.8 D1).

Toda trava é provada pelo BANCO, nunca por validação em Python: o erro
esperado é `IntegrityError` com a causa do psycopg (`ExclusionViolation` ou
`CheckViolation`) e o NOME da constraint que pegou.

⚠️ Um teste `django_db` comum roda dentro de uma transação que nunca comita —
e constraint DEFERRED só é conferida no COMMIT (o release de savepoint não
confere). Por isso TODO teste das exclusion constraints, inclusive os que
devem PASSAR, chama `constraints_imediatas()` antes dos INSERTs: sem isso,
"adjacência passa" passaria mesmo com a borda errada (`'[]'` no lugar de
`'[)'`). Só os testes `transaction=True` (concorrência real e remanejo)
comitam de verdade.

A fixture `agenda` mora em `conftest.py`; `constraints_imediatas`,
`deve_falhar_com` e `criar_agendamento` em `apoio_agenda.py` — compartilhados
com os testes da E2.2 em diante.
"""

import datetime
import threading
from types import SimpleNamespace

import pytest
from django.db import IntegrityError, connection, transaction
from psycopg.errors import CheckViolation, ExclusionViolation

from agendamentos.models import STATUS_ATIVOS, Agendamento, Confirmacao, Reserva, StatusAgendamento
from tests.apoio_agenda import constraints_imediatas, criar_agendamento, deve_falhar_com

STATUS_INATIVOS = [status for status in StatusAgendamento if status not in STATUS_ATIVOS]


def as_(hora, minuto=0):
    """Um instante fixo em UTC (§4.3) — 21/09/2026, uma segunda-feira."""
    return datetime.datetime(2026, 9, 21, hora, minuto, tzinfo=datetime.UTC)


def recurso(agenda, nome):
    """Recurso e reserva coerentes com o tipo do fornecedor — a van é do móvel,
    e anda com a parada (CHECK `agendamento_van_com_parada`, E2.3)."""
    if nome == "profissional":
        return {"profissional": agenda.profissional_a, "reserva": agenda.reserva_a_fixo}
    return {"van": agenda.van_a, "parada_movel": agenda.parada_a, "reserva": agenda.reserva_a_movel}


# ─── O que a migration deixou no banco ───


@pytest.mark.django_db
def test_btree_gist_instalado_pela_migration_no_banco_de_teste():
    """G34 — o banco de teste nasce do template1, sem o init do Docker; se a
    extensão está aqui, veio da migration 0001."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1 FROM pg_extension WHERE extname = 'btree_gist'")
        assert cursor.fetchone() == (1,)


@pytest.mark.django_db
def test_as_constraints_existem_com_os_nomes_do_10_2():
    """Os nomes são contrato: os testes e o remanejo (E2.5) os usam — a criação
    (E2.4) faz `SET CONSTRAINTS ALL IMMEDIATE`, §10.9. DEFERRABLE INITIALLY
    DEFERRED só nas duas de recurso remanejável (skill migration-segura); os
    CHECKs não são adiáveis. `agendamento_van_com_parada` entrou com a
    ParadaMovel (E2.3), como §10.2 previa."""
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT conname, contype, condeferrable, condeferred
              FROM pg_constraint
             WHERE conrelid = 'agendamentos_agendamento'::regclass
               AND conname IN (
                   'profissional_sem_sobreposicao', 'van_sem_sobreposicao',
                   'agendamento_um_recurso', 'agendamento_fim_depois_inicio',
                   'agendamento_van_com_parada')
             ORDER BY conname
            """
        )
        assert cursor.fetchall() == [
            ("agendamento_fim_depois_inicio", "c", False, False),
            ("agendamento_um_recurso", "c", False, False),
            ("agendamento_van_com_parada", "c", False, False),
            ("profissional_sem_sobreposicao", "x", True, True),
            ("van_sem_sobreposicao", "x", True, True),
        ]


def test_status_ativos_sao_os_tres_do_10_2_e_os_sete_estados_estao_classificados():
    """§3.7.2 tem sete estados; §10.2 diz quais OCUPAM recurso. Um status novo
    que apareça sem entrar numa das duas listas quebra aqui — de propósito."""
    assert list(STATUS_ATIVOS) == [
        StatusAgendamento.AGUARDANDO_PAGAMENTO,
        StatusAgendamento.AGENDADO,
        StatusAgendamento.EM_ANDAMENTO,
    ]
    assert set(STATUS_INATIVOS) == {
        StatusAgendamento.CONCLUIDO,
        StatusAgendamento.CANCELADO,
        StatusAgendamento.EXPIRADO,
        StatusAgendamento.NAO_COMPARECEU,
    }


def test_agendamento_nao_tem_fornecedor_id_denormalizado():
    """Isolamento por join via `reserva__fornecedor`, nunca coluna redundante
    (mesmo desenho de `PrecoServico`, §3.4.8)."""
    nomes_dos_campos = {campo.name for campo in Agendamento._meta.get_fields()}
    assert "fornecedor" not in nomes_dos_campos
    assert "fornecedor_id" not in nomes_dos_campos


# ─── Sobreposição de recurso — §10.2 ───


@pytest.mark.django_db
@pytest.mark.parametrize("nome_recurso", ["profissional", "van"])
def test_dois_agendamentos_ativos_sobrepostos_no_mesmo_recurso_falham(agenda, nome_recurso):
    constraints_imediatas()
    criar_agendamento(agenda, as_(14), as_(15), status=StatusAgendamento.AGENDADO, **recurso(agenda, nome_recurso))

    with deve_falhar_com(ExclusionViolation, f"{nome_recurso}_sem_sobreposicao"):
        criar_agendamento(
            agenda, as_(14, 30), as_(15, 30), status=StatusAgendamento.AGENDADO, **recurso(agenda, nome_recurso)
        )


@pytest.mark.django_db
@pytest.mark.parametrize("nome_recurso", ["profissional", "van"])
def test_adjacencia_passa_e_um_minuto_de_sobreposicao_falha(agenda, nome_recurso):
    """`'[)'` — 15:00 é o fim EXCLUSIVO de um bloco e o início INCLUSIVO do
    seguinte. O controle (14:00–15:01 contra 15:00–16:00) prova que o "passa"
    não é vazio: um minuto de sobreposição já derruba."""
    constraints_imediatas()
    criar_agendamento(agenda, as_(15), as_(16), status=StatusAgendamento.AGENDADO, **recurso(agenda, nome_recurso))

    with deve_falhar_com(ExclusionViolation, f"{nome_recurso}_sem_sobreposicao"):
        criar_agendamento(
            agenda, as_(14), as_(15, 1), status=StatusAgendamento.AGENDADO, **recurso(agenda, nome_recurso)
        )

    adjacente = criar_agendamento(
        agenda, as_(14), as_(15), status=StatusAgendamento.AGENDADO, **recurso(agenda, nome_recurso)
    )
    assert adjacente.pk is not None


@pytest.mark.django_db
@pytest.mark.parametrize("status_inativo", STATUS_INATIVOS)
def test_sobreposicao_com_agendamento_inativo_passa(agenda, status_inativo):
    """O índice é PARCIAL: quem não ocupa o recurso não trava o horário."""
    constraints_imediatas()
    criar_agendamento(agenda, as_(14), as_(15), profissional=agenda.profissional_a, status=status_inativo)

    ativo = criar_agendamento(
        agenda, as_(14), as_(15), profissional=agenda.profissional_a, status=StatusAgendamento.AGENDADO
    )
    assert ativo.pk is not None


@pytest.mark.django_db
def test_profissionais_diferentes_no_mesmo_horario_passam(agenda):
    """`multiplos-pets.md` §3.1 — dois pets em paralelo são dois recursos
    livres às 14h, não um conflito."""
    constraints_imediatas()
    criar_agendamento(agenda, as_(14), as_(15), profissional=agenda.profissional_a, status=StatusAgendamento.AGENDADO)

    paralelo = criar_agendamento(
        agenda, as_(14), as_(15), profissional=agenda.profissional_a2, status=StatusAgendamento.AGENDADO
    )
    assert paralelo.pk is not None


@pytest.mark.django_db
def test_aguardando_pagamento_trava_o_slot(agenda):
    """§10.8 D1 — o recurso é atribuído na criação, ainda em
    AGUARDANDO_PAGAMENTO (o default), e já ocupa o horário durante a janela
    de 20 min. É por isso que a constraint roda IMMEDIATE na criação."""
    constraints_imediatas()
    pendente = criar_agendamento(agenda, as_(14), as_(15), profissional=agenda.profissional_a)
    assert pendente.status == StatusAgendamento.AGUARDANDO_PAGAMENTO

    with deve_falhar_com(ExclusionViolation, "profissional_sem_sobreposicao"):
        criar_agendamento(
            agenda, as_(14), as_(15), profissional=agenda.profissional_a, status=StatusAgendamento.AGENDADO
        )


# ─── Os dois CHECKs — §10.8 D1 ───


@pytest.mark.django_db
def test_agendamento_sem_recurso_falha(agenda):
    """`WITH =` não compara nulo com nada — sem o CHECK, um agendamento sem
    recurso escaparia da trava de sobreposição."""
    with deve_falhar_com(CheckViolation, "agendamento_um_recurso"):
        criar_agendamento(agenda, as_(14), as_(15))


@pytest.mark.django_db
def test_agendamento_com_os_dois_recursos_falha(agenda):
    """Com a parada junto da van, só `agendamento_um_recurso` é violada — o
    teste não depende da ordem em que o Postgres avalia os CHECKs."""
    with deve_falhar_com(CheckViolation, "agendamento_um_recurso"):
        criar_agendamento(
            agenda, as_(14), as_(15), profissional=agenda.profissional_a, van=agenda.van_a, parada_movel=agenda.parada_a
        )


@pytest.mark.django_db
@pytest.mark.parametrize("fim", [as_(14), as_(13, 30)], ids=["fim_igual_ao_inicio", "fim_antes_do_inicio"])
def test_fim_nao_depois_do_inicio_falha(agenda, fim):
    with deve_falhar_com(CheckViolation, "agendamento_fim_depois_inicio"):
        criar_agendamento(agenda, as_(14), fim, profissional=agenda.profissional_a)


# ─── O endereço da reserva entra inteiro ou não entra — §3.6.10, §4.19 (E3.5) ───


def endereco_inteiro(agenda):
    """Complemento e bairro vazios de propósito: ainda é endereço inteiro — o
    ViaCEP devolve bairro vazio em cidade sem codificação por logradouro."""
    return {
        "endereco_cep": "09000000",
        "endereco_logradouro": "Rua do Tutor",
        "endereco_numero": "10",
        "endereco_complemento": "",
        "endereco_bairro_texto": "",
        "endereco_regiao": agenda.regiao,
    }


@pytest.mark.django_db
@pytest.mark.parametrize(
    "furo",
    [
        {"endereco_cep": None},
        {"endereco_logradouro": None},
        {"endereco_numero": None},
        {"endereco_complemento": None},
        {"endereco_bairro_texto": None},
        {"endereco_regiao": None},
        {"endereco_cep": ""},
        {"endereco_logradouro": ""},
        {"endereco_numero": ""},
    ],
    ids=[
        "sem_cep",
        "sem_logradouro",
        "sem_numero",
        "sem_complemento",
        "sem_bairro",
        "sem_regiao",
        "cep_vazio",
        "logradouro_vazio",
        "numero_vazio",
    ],
)
def test_reserva_com_meio_endereco_falha(agenda, furo):
    """Cada coluna, uma de cada vez, com as outras cheias: a van não sai com
    meio endereço. `''` em CEP, logradouro ou número também é meio endereço."""
    with deve_falhar_com(CheckViolation, "reserva_endereco_inteiro_ou_nenhum"):
        Reserva.objects.create(
            fornecedor=agenda.fornecedor_a_movel, cliente=agenda.cliente, **{**endereco_inteiro(agenda), **furo}
        )


@pytest.mark.django_db
def test_controle_endereco_inteiro_e_nenhum_entram(agenda):
    """Os dois ramos legítimos — sem este, o teste acima passaria com um CHECK
    que recusa tudo. "Nenhum" é o fixo sem taxi dog, e é também o que a
    anonimização da E7 deixa (§16.4)."""
    com = Reserva.objects.create(
        fornecedor=agenda.fornecedor_a_movel, cliente=agenda.cliente, **endereco_inteiro(agenda)
    )
    sem = Reserva.objects.create(fornecedor=agenda.fornecedor_a_fixo, cliente=agenda.cliente)

    assert Reserva.objects.filter(pk__in=[com.pk, sem.pk]).count() == 2


# ─── Concorrência real e remanejo — §10.2 "Por que DEFERRABLE", §10.6 ───


def inserir_sem_orm(conexao, agenda, inicio, fim):
    """INSERT direto: o ORM está preso à conexão do teste, e a corrida precisa
    de conexões independentes. Deixa a transação ABERTA — quem comita é o teste."""
    with conexao.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO agendamentos_agendamento
                (uuid, criado_em, atualizado_em, reserva_id, pet_id,
                 profissional_id, van_id, inicio, fim, status, confirmacao,
                 valor_centavos, porte, pelagem, peso_kg, condicoes_aplicadas, buffer_minutos,
                 observacao_atendimento)
            VALUES (gen_random_uuid(), now(), now(), %s, %s, %s, NULL, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s)
            """,
            [
                agenda.reserva_a_fixo.pk,
                agenda.pet.pk,
                agenda.profissional_a.pk,
                inicio,
                fim,
                StatusAgendamento.AGENDADO.value,
                # A coluna é NOT NULL e o Django larga o DEFAULT depois do
                # AddField: quem enumera colunas na mão passa a preencher.
                Confirmacao.AGUARDANDO.value,
                # O snapshot do §3.6.2 (E3.2b), pelo mesmo motivo — e sem
                # default de propósito (§4.23).
                9000,
                agenda.pet.porte,
                agenda.pet.pelagem,
                agenda.pet.peso_kg,
                "[]",
                0,
                # E3.x4 — o mesmo DEFAULT largado: vazio, como o tutor que não escreveu nada.
                "",
            ],
        )


# `serialized_rollback`: o teardown de um teste transacional é TRUNCATE em tudo,
# seeds de migration inclusive (Raca, CondicaoPet…). Com a flag, o Django
# restaura o conteúdo pós-migration antes de cada um destes — é o mecanismo
# oficial, não um `get_or_create` de seed dentro do teste.
@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_concorrencia_real_a_segunda_transacao_falha_no_commit(agenda):
    """Duas conexões de verdade (`connection.copy()` — a API do Django "for
    tests that require two connections to the same database"), sem mock.
    Cada uma insere o mesmo profissional no mesmo horário sem comitar. Desde
    a T-091 (G134) o trigger `motorista_sem_banho_no_horario` trava a linha do
    Profissional no INSERT, então o segundo INSERT ESPERA o primeiro (a ordem
    do §10.9 — o serviço da reserva já travava a pessoa antes). Como a
    constraint é DEFERRED, o segundo INSERT passa quando a espera acaba, e a
    falha vem NO COMMIT com ExclusionViolation — a corrida do §10.6 ("esse
    horário acabou de ser ocupado")."""
    conexao_1 = connection.copy()
    conexao_2 = connection.copy()
    try:
        for conexao in (conexao_1, conexao_2):
            conexao.set_autocommit(False)
        inserir_sem_orm(conexao_1, agenda, as_(14), as_(15))

        erros = []

        def segundo_insert():
            try:
                inserir_sem_orm(conexao_2, agenda, as_(14), as_(15))
            except Exception as erro:  # noqa: BLE001 — conferido abaixo
                erros.append(erro)

        conexao_2.inc_thread_sharing()  # a conexão é usada por outra thread
        segunda = threading.Thread(target=segundo_insert)
        segunda.start()
        segunda.join(timeout=1)
        assert segunda.is_alive(), ("o segundo INSERT devia esperar a trava do Profissional", erros)

        conexao_1.commit()
        segunda.join(timeout=10)
        assert not segunda.is_alive()
        conexao_2.dec_thread_sharing()
        assert erros == []  # DEFERRED: o INSERT passa; quem recusa é o COMMIT

        with pytest.raises(IntegrityError) as excinfo:
            conexao_2.commit()
        causa = excinfo.value.__cause__
        assert isinstance(causa, ExclusionViolation), causa
        assert causa.diag.constraint_name == "profissional_sem_sobreposicao"

        assert Agendamento.objects.filter(profissional=agenda.profissional_a).count() == 1
    finally:
        # Sem fechar as duas, o TRUNCATE do teardown fica esperando os locks.
        for conexao in (conexao_1, conexao_2):
            conexao.rollback()
            conexao.close()


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_remanejo_troca_dois_profissionais_sobrepostos_numa_transacao(agenda):
    """§10.2 "Por que DEFERRABLE": dois UPDATEs sequenciais. Depois do
    primeiro, A e B estão no mesmo profissional no mesmo horário — estado
    intermediário que uma constraint IMMEDIATE rejeitaria. O COMMIT (de
    verdade, `transaction=True`) confere só o estado final, que é válido."""
    a = criar_agendamento(agenda, as_(14), as_(15), profissional=agenda.profissional_a, status=StatusAgendamento.AGENDADO)
    b = criar_agendamento(agenda, as_(14), as_(15), profissional=agenda.profissional_a2, status=StatusAgendamento.AGENDADO)

    with transaction.atomic():
        a.profissional = agenda.profissional_a2
        a.save(update_fields=["profissional"])
        b.profissional = agenda.profissional_a
        b.save(update_fields=["profissional"])

    a.refresh_from_db()
    b.refresh_from_db()
    assert a.profissional == agenda.profissional_a2
    assert b.profissional == agenda.profissional_a


@pytest.mark.django_db
def test_remanejo_com_constraint_imediata_rejeita_o_estado_intermediario(agenda):
    """O controle do teste acima: é o DEFERRED que compra o remanejo. No modo
    da CRIAÇÃO (IMMEDIATE, D1) o primeiro UPDATE já colide."""
    a = criar_agendamento(agenda, as_(14), as_(15), profissional=agenda.profissional_a, status=StatusAgendamento.AGENDADO)
    criar_agendamento(agenda, as_(14), as_(15), profissional=agenda.profissional_a2, status=StatusAgendamento.AGENDADO)
    constraints_imediatas()

    with deve_falhar_com(ExclusionViolation, "profissional_sem_sobreposicao"):
        a.profissional = agenda.profissional_a2
        a.save(update_fields=["profissional"])


# ─── Isolamento §16.1 — padrão da E1.3 ───


@pytest.mark.django_db
def test_reserva_isolamento_por_empresa(agenda):
    visiveis = set(Reserva.objects.para(agenda.membro_dono_a))

    assert visiveis == {agenda.reserva_a_fixo, agenda.reserva_a_movel}


@pytest.mark.django_db
def test_reserva_isolamento_por_unidade(agenda):
    visiveis = set(Reserva.objects.para(agenda.membro_operador_a_fixo))

    assert visiveis == {agenda.reserva_a_fixo}


@pytest.fixture
def um_agendamento_em_cada_fornecedor(agenda):
    return SimpleNamespace(
        a_fixo=criar_agendamento(
            agenda, as_(14), as_(15), profissional=agenda.profissional_a, reserva=agenda.reserva_a_fixo
        ),
        a_movel=criar_agendamento(
            agenda, as_(14), as_(15), van=agenda.van_a, parada_movel=agenda.parada_a, reserva=agenda.reserva_a_movel
        ),
        b_fixo=criar_agendamento(
            agenda, as_(14), as_(15), profissional=agenda.profissional_b, reserva=agenda.reserva_b_fixo
        ),
    )


@pytest.mark.django_db
def test_agendamento_isolamento_por_empresa(agenda, um_agendamento_em_cada_fornecedor):
    visiveis = set(Agendamento.objects.para(agenda.membro_dono_a))

    assert visiveis == {um_agendamento_em_cada_fornecedor.a_fixo, um_agendamento_em_cada_fornecedor.a_movel}


@pytest.mark.django_db
def test_agendamento_isolamento_por_unidade(agenda, um_agendamento_em_cada_fornecedor):
    visiveis = set(Agendamento.objects.para(agenda.membro_operador_a_fixo))

    assert visiveis == {um_agendamento_em_cada_fornecedor.a_fixo}
