"""Helpers compartilhados pelos testes da agenda (E2.x) — nasceram em
`test_agendamentos.py` (E2.1) e vieram para cá na E2.2 para
`test_disponibilidade.py` não importar de um `test_*.py`.

⚠️ Um teste `django_db` comum roda dentro de uma transação que nunca comita —
e constraint DEFERRED só é conferida no COMMIT (o release de savepoint não
confere). Por isso TODO teste das exclusion constraints, inclusive os que
devem PASSAR, chama `constraints_imediatas()` antes dos INSERTs: sem isso,
"adjacência passa" passaria mesmo com a borda errada (`'[]'` no lugar de
`'[)'`). Só os testes `transaction=True` (concorrência real e remanejo)
comitam de verdade.
"""

import contextlib

import pytest
from django.db import IntegrityError, connection, transaction

from agendamentos.models import Agendamento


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


def criar_agendamento(agenda, inicio, fim, **campos):
    """Helper de teste, não serviço: o `criar_reserva` de verdade é da E2.4."""
    campos.setdefault("reserva", agenda.reserva_a_fixo)
    return Agendamento.objects.create(pet=agenda.pet, inicio=inicio, fim=fim, **campos)
