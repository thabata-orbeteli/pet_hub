# G134 (13/12/2026), T-091 — a mesma pessoa pode atender e dirigir, mas não está
# num banho e numa viagem do taxi dog no mesmo horário.
#
# A ocupação cruza duas tabelas (`agendamento.profissional_id` × `viagem_taxi_dog.
# motorista_id`), então não cabe numa exclusion constraint (§10.2). É invariante
# do mesmo tipo das quatro de lá — uma pessoa em dois lugares —, e por isso desce
# para o banco (`architecture.md` §4.19), e não fica só no serviço: vale para toda
# porta que grava banho ou viagem (reserva, remarcação, remanejo, fechar o dia,
# montagem, "Trocar motorista", Admin, shell), inclusive as que ainda não existem.
#
# Como ela não deixa passar a corrida em READ COMMITTED: antes de procurar o
# conflito, o trigger trava o `Profissional` (`FOR UPDATE`). É a mesma linha que
# a criação da reserva no fixo, o remanejo, a remarcação e o bloqueio já travam
# (§10.9 E) — quem chega depois espera o outro comitar, e a consulta seguinte, de
# snapshot novo, enxerga o que ele gravou. Para quem já travou a pessoa antes (o
# serviço), a trava é no-op.
#
# Só dispara quando o fato que ocupa muda, nunca numa transição de status que
# sai do ativo ou continua nele (AGENDADO → EM_ANDAMENTO, → CANCELADO...): se
# disparasse ali, toda transição passaria a travar o Profissional DEPOIS do
# Agendamento, contra a ordem da cadeia (§10.9) — deadlock com o fechar o dia.
# Mesma semântica `[)` e mesmos status ativos da `profissional_sem_sobreposicao`;
# a viagem não tem status (desfeita = apagada), toda linha conta.
#
# ERRCODE `exclusion_violation` e CONSTRAINT com o nome da trava: chega ao Python
# como `IntegrityError` com causa `ExclusionViolation` e `diag.constraint_name`
# preenchido — os tradutores da reserva e do remanejo (§10.6, "Esse horário
# acabou de ser ocupado") já a entendem, e o da montagem a nomeia.
#
# NOT DEFERRABLE (trigger comum, não CONSTRAINT TRIGGER): não há troca que passe
# por um estado intermediário com banho × viagem sobrepostos — o remanejo troca
# banho com banho, e a troca de motorista entre viagens é o G128. Skill
# `migration-segura`: adiada, a colisão só apareceria no COMMIT.

from django.db import migrations

ATIVOS = "('AGUARDANDO_PAGAMENTO', 'AGENDADO', 'EM_ANDAMENTO')"

TRAVA = f"""
CREATE FUNCTION agendamentos_motorista_sem_banho_no_horario() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    pessoa bigint;
    de timestamptz;
    ate timestamptz;
BEGIN
    IF TG_TABLE_NAME = 'agendamentos_agendamento' THEN
        pessoa := NEW.profissional_id;
        de := NEW.inicio;
        ate := NEW.fim;
    ELSE
        pessoa := NEW.motorista_id;
        de := NEW.janela_inicio;
        ate := NEW.janela_fim;
    END IF;

    PERFORM 1 FROM fornecedores_profissional WHERE id = pessoa FOR UPDATE;

    IF TG_TABLE_NAME = 'agendamentos_agendamento' THEN
        PERFORM 1 FROM agendamentos_viagemtaxidog v
         WHERE v.motorista_id = pessoa
           AND tstzrange(v.janela_inicio, v.janela_fim) && tstzrange(de, ate);
    ELSE
        PERFORM 1 FROM agendamentos_agendamento a
         WHERE a.profissional_id = pessoa
           AND a.status IN {ATIVOS}
           AND tstzrange(a.inicio, a.fim) && tstzrange(de, ate);
    END IF;

    IF FOUND THEN
        RAISE EXCEPTION 'A mesma pessoa não está num banho e numa viagem do taxi dog no mesmo horário (G134).'
            USING ERRCODE = 'exclusion_violation',
                  CONSTRAINT = 'motorista_sem_banho_no_horario',
                  TABLE = TG_TABLE_NAME;
    END IF;
    RETURN NULL;
END;
$$;

CREATE TRIGGER motorista_sem_banho_no_horario_ins
    AFTER INSERT ON agendamentos_agendamento
    FOR EACH ROW
    WHEN (NEW.profissional_id IS NOT NULL AND NEW.status IN {ATIVOS})
    EXECUTE FUNCTION agendamentos_motorista_sem_banho_no_horario();

CREATE TRIGGER motorista_sem_banho_no_horario_upd
    AFTER UPDATE OF profissional_id, inicio, fim, status ON agendamentos_agendamento
    FOR EACH ROW
    WHEN (
        NEW.profissional_id IS NOT NULL
        AND NEW.status IN {ATIVOS}
        AND (
            OLD.profissional_id IS DISTINCT FROM NEW.profissional_id
            OR OLD.inicio IS DISTINCT FROM NEW.inicio
            OR OLD.fim IS DISTINCT FROM NEW.fim
            OR OLD.status NOT IN {ATIVOS}
        )
    )
    EXECUTE FUNCTION agendamentos_motorista_sem_banho_no_horario();

CREATE TRIGGER motorista_sem_banho_no_horario_viagem
    AFTER INSERT OR UPDATE OF motorista_id, janela_inicio, janela_fim ON agendamentos_viagemtaxidog
    FOR EACH ROW
    EXECUTE FUNCTION agendamentos_motorista_sem_banho_no_horario();
"""

TRAVA_REVERSO = """
DROP TRIGGER IF EXISTS motorista_sem_banho_no_horario_viagem ON agendamentos_viagemtaxidog;
DROP TRIGGER IF EXISTS motorista_sem_banho_no_horario_upd ON agendamentos_agendamento;
DROP TRIGGER IF EXISTS motorista_sem_banho_no_horario_ins ON agendamentos_agendamento;
DROP FUNCTION IF EXISTS agendamentos_motorista_sem_banho_no_horario();
"""


class Migration(migrations.Migration):

    dependencies = [
        ("agendamentos", "0024_fechamento_agenda"),
        ("fornecedores", "0013_profissional_funcoes_nao_exclusivas"),
    ]

    operations = [
        migrations.RunSQL(sql=TRAVA, reverse_sql=TRAVA_REVERSO),
    ]
