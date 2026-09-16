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
"""

import contextlib
import datetime
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from psycopg.errors import CheckViolation, ExclusionViolation

from agendamentos.models import STATUS_ATIVOS, Agendamento, Reserva, StatusAgendamento
from contas.models import PerfilCliente
from fornecedores.models import Profissional
from pets.models import Raca
from pets.services import criar_pet

STATUS_INATIVOS = [status for status in StatusAgendamento if status not in STATUS_ATIVOS]


def as_(hora, minuto=0):
    """Um instante fixo em UTC (§4.3) — 21/09/2026, uma segunda-feira."""
    return datetime.datetime(2026, 9, 21, hora, minuto, tzinfo=datetime.UTC)


def constraints_imediatas():
    """O que a E2.4 vai rodar na criação (§10.8 D1). Usa os NOMES: se um deles
    não existir, o Postgres falha aqui — o teste também prova o nome."""
    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS profissional_sem_sobreposicao, van_sem_sobreposicao IMMEDIATE")


@contextlib.contextmanager
def deve_falhar_com(violacao, constraint):
    """`pytest.raises(IntegrityError)` que ainda confere QUAL trava pegou — o
    tipo psycopg da causa e o nome da constraint. O savepoint (`atomic`) é o
    que deixa a transação do teste utilizável depois do erro."""
    with pytest.raises(IntegrityError) as excinfo, transaction.atomic():
        yield
    causa = excinfo.value.__cause__
    assert isinstance(causa, violacao), causa
    assert causa.diag.constraint_name == constraint


@pytest.fixture
def agenda(duas_empresas):
    """Em cima de `duas_empresas`: um tutor com um pet, um segundo profissional
    ATENDE no fixo da empresa A (multi-pet paralelo e remanejo), e uma reserva
    em cada fornecedor que os testes usam."""
    d = duas_empresas
    Usuario = get_user_model()
    cliente = PerfilCliente.objects.create(
        user=Usuario.objects.create_user(username="tutor"), telefone="11999999999"
    )
    pet = criar_pet(
        cliente=cliente,
        nome="Thor",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2022, 1, 1),
    )
    profissional_a2 = Profissional.objects.create(
        fornecedor=d.fornecedor_a_fixo, nome="Rafael", funcao=Profissional.Funcao.ATENDE
    )
    return SimpleNamespace(
        **vars(d),
        cliente=cliente,
        pet=pet,
        profissional_a2=profissional_a2,
        reserva_a_fixo=Reserva.objects.create(fornecedor=d.fornecedor_a_fixo, cliente=cliente),
        reserva_a_movel=Reserva.objects.create(fornecedor=d.fornecedor_a_movel, cliente=cliente),
        reserva_b_fixo=Reserva.objects.create(fornecedor=d.fornecedor_b_fixo, cliente=cliente),
    )


def criar_agendamento(agenda, inicio, fim, **campos):
    """Helper de teste, não serviço: o `criar_reserva` de verdade é da E2.4."""
    campos.setdefault("reserva", agenda.reserva_a_fixo)
    return Agendamento.objects.create(pet=agenda.pet, inicio=inicio, fim=fim, **campos)


def recurso(agenda, nome):
    """Recurso e reserva coerentes com o tipo do fornecedor — a van é do móvel."""
    if nome == "profissional":
        return {"profissional": agenda.profissional_a, "reserva": agenda.reserva_a_fixo}
    return {"van": agenda.van_a, "reserva": agenda.reserva_a_movel}


# ─── O que a migration deixou no banco ───


@pytest.mark.django_db
def test_btree_gist_instalado_pela_migration_no_banco_de_teste():
    """G34 — o banco de teste nasce do template1, sem o init do Docker; se a
    extensão está aqui, veio da migration 0001."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1 FROM pg_extension WHERE extname = 'btree_gist'")
        assert cursor.fetchone() == (1,)


@pytest.mark.django_db
def test_as_quatro_constraints_existem_com_os_nomes_do_10_2():
    """Os nomes são contrato: o `SET CONSTRAINTS … IMMEDIATE` da E2.4 os usa.
    DEFERRABLE INITIALLY DEFERRED só nas duas de recurso remanejável (skill
    migration-segura); os CHECKs não são adiáveis."""
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT conname, contype, condeferrable, condeferred
              FROM pg_constraint
             WHERE conrelid = 'agendamentos_agendamento'::regclass
               AND conname IN (
                   'profissional_sem_sobreposicao', 'van_sem_sobreposicao',
                   'agendamento_um_recurso', 'agendamento_fim_depois_inicio')
             ORDER BY conname
            """
        )
        assert cursor.fetchall() == [
            ("agendamento_fim_depois_inicio", "c", False, False),
            ("agendamento_um_recurso", "c", False, False),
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
    with deve_falhar_com(CheckViolation, "agendamento_um_recurso"):
        criar_agendamento(agenda, as_(14), as_(15), profissional=agenda.profissional_a, van=agenda.van_a)


@pytest.mark.django_db
@pytest.mark.parametrize("fim", [as_(14), as_(13, 30)], ids=["fim_igual_ao_inicio", "fim_antes_do_inicio"])
def test_fim_nao_depois_do_inicio_falha(agenda, fim):
    with deve_falhar_com(CheckViolation, "agendamento_fim_depois_inicio"):
        criar_agendamento(agenda, as_(14), fim, profissional=agenda.profissional_a)


# ─── Concorrência real e remanejo — §10.2 "Por que DEFERRABLE", §10.6 ───


def inserir_sem_orm(conexao, agenda, inicio, fim):
    """INSERT direto: o ORM está preso à conexão do teste, e a corrida precisa
    de conexões independentes. Deixa a transação ABERTA — quem comita é o teste."""
    with conexao.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO agendamentos_agendamento
                (uuid, criado_em, atualizado_em, reserva_id, pet_id,
                 profissional_id, van_id, inicio, fim, status)
            VALUES (gen_random_uuid(), now(), now(), %s, %s, %s, NULL, %s, %s, %s)
            """,
            [
                agenda.reserva_a_fixo.pk,
                agenda.pet.pk,
                agenda.profissional_a.pk,
                inicio,
                fim,
                StatusAgendamento.AGENDADO.value,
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
    Cada uma insere o mesmo profissional no mesmo horário sem comitar: como a
    constraint é DEFERRED, os dois INSERTs passam. A primeira comita; a
    segunda falha NO COMMIT com ExclusionViolation — a corrida do §10.6
    ("esse horário acabou de ser ocupado")."""
    conexao_1 = connection.copy()
    conexao_2 = connection.copy()
    try:
        for conexao in (conexao_1, conexao_2):
            conexao.set_autocommit(False)
            inserir_sem_orm(conexao, agenda, as_(14), as_(15))

        conexao_1.commit()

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
        a_movel=criar_agendamento(agenda, as_(14), as_(15), van=agenda.van_a, reserva=agenda.reserva_a_movel),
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
