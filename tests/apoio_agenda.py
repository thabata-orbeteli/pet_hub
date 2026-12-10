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
import datetime
import threading
import time

import pytest
from django.db import IntegrityError, OperationalError, connection, transaction
from psycopg.errors import LockNotAvailable

from agendamentos.models import Agendamento
from contas.models import Endereco
from nucleo.tempo import instante_local

# ─── O instante congelado da suíte (§4.3) ───
# Um só, para os três arquivos que o declaravam de três jeitos. Quem congela é
# a fixture `relogio` do `conftest.py`; aqui fica só o valor, porque os testes
# também comparam contra ele (`local_(9, 1, HOJE)`).

HOJE = datetime.date(2026, 9, 16)  # quarta-feira — o dia do relógio congelado
AGORA = instante_local(HOJE, datetime.time(9))  # 9h de parede = 12:00 UTC


def constraints_imediatas():
    """As duas do §10.2 em modo de criação (§10.8 D1). Usa os NOMES de
    propósito: se um deles não existir, o Postgres falha aqui — o teste também
    prova o nome. O serviço da E2.4 vai além e faz `SET CONSTRAINTS ALL
    IMMEDIATE` (§10.9): a FK adiada também tem que travar antes do COMMIT."""
    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS profissional_sem_sobreposicao, van_sem_sobreposicao IMMEDIATE")


# ─── Concorrência real: threads, conexões e locks ───
# Nasceram em `test_parada_movel.py` (E2.3) e vieram para cá na E2.4, quando a
# reserva precisou dos mesmos instrumentos.


def em_thread(alvo, resultado, chave):
    """Cada thread tem a própria conexão do Django — e fecha no fim, senão o
    TRUNCATE do teardown fica esperando os locks."""

    def corpo():
        try:
            resultado[chave] = alvo()
        except Exception as erro:  # noqa: BLE001 — o teste inspeciona o tipo
            resultado[chave] = erro
        finally:
            connection.close()

    thread = threading.Thread(target=corpo)
    thread.start()
    return thread


def esperando_lock():
    """Quantas sessões deste banco estão paradas num lock — a prova, sem mock,
    de que a segunda transação ESPERA a primeira."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock'"
        )
        return cursor.fetchone()[0]


def aguardar(condicao, timeout=10.0):
    limite = time.monotonic() + timeout
    while time.monotonic() < limite:
        if condicao():
            return True
        time.sleep(0.05)
    return False


def corrida(segura, depois):
    """Duas threads, duas conexões. t1 roda `segura` e SEGURA os locks (o
    `atomic` externo fica aberto) até o teste liberar; t2 roda `depois` assim
    que t1 travou e fica esperando — o teste vê a espera em pg_stat_activity.
    Devolve (resultado de t1, resultado de t2), cada um valor ou exceção.

    Nasceu em `test_reserva.py` (E2.4) e veio para cá na E2.5, quando o
    remanejo precisou do mesmo instrumento."""
    travou, liberar, resultado = threading.Event(), threading.Event(), {}

    def t1():
        with transaction.atomic():
            valor = segura()
            travou.set()
            liberar.wait(timeout=10)
        return valor

    def t2():
        travou.wait(timeout=10)
        return depois()

    threads = [em_thread(t1, resultado, "t1"), em_thread(t2, resultado, "t2")]
    assert travou.wait(timeout=10), resultado
    assert aguardar(lambda: esperando_lock() >= 1), "t2 deveria estar esperando um lock de t1"
    assert "t2" not in resultado  # ainda parada no FOR UPDATE
    liberar.set()
    for thread in threads:
        thread.join(timeout=10)
    return resultado["t1"], resultado["t2"]


def travado_por_outra_conexao(model, pk):
    """A linha está com FOR UPDATE de OUTRA sessão? Abre uma segunda conexão
    (`connection.copy()`) e tenta `FOR UPDATE NOWAIT`: `LockNotAvailable` é
    "sim". Só faz sentido em teste `transaction=True` — numa transação de
    teste comum a linha nem é visível de fora."""
    outra = connection.copy()
    try:
        outra.set_autocommit(False)
        with outra.cursor() as cursor:
            try:
                cursor.execute(f'SELECT 1 FROM "{model._meta.db_table}" WHERE id = %s FOR UPDATE NOWAIT', [pk])
            except OperationalError as erro:
                if isinstance(erro.__cause__, LockNotAvailable):
                    return True
                raise
            assert cursor.fetchone() is not None, "a linha não existe (ou não está comitada) para a outra conexão"
            return False
    finally:
        outra.rollback()
        outra.close()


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


def endereco_em(cliente, regiao, **campos):
    """Um `Endereco` do tutor com a região JÁ PRONTA — pelo ORM, sem passar pelo
    CEP. A derivação CEP → região é de `contas.services.criar_endereco` e tem
    teste próprio; aqui o que importa ao móvel é a região (§3.6.10).
    `regiao=None` é o CEP fora das regiões curadas (§3.8.2)."""
    campos.setdefault("cep", "09000000")
    campos.setdefault("logradouro", "Rua do Tutor")
    campos.setdefault("numero", "10")
    return Endereco.objects.create(cliente=cliente, regiao=regiao, **campos)


def criar_agendamento(agenda, inicio, fim, **campos):
    """Helper de teste, não serviço: o `criar_reserva` de verdade é da E2.4.

    O snapshot do §3.6.2 é NOT NULL e não tem default — de propósito (§4.23) —,
    então o helper preenche um coerente com `agenda.pet`. Quem quiser provar
    outro valor passa por `campos`."""
    # Não `setdefault`: ele avalia o default mesmo com `reserva` informada, e
    # aí toda fixture teria de ter `reserva_a_fixo` (a da busca não tem).
    if "reserva" not in campos:
        campos["reserva"] = agenda.reserva_a_fixo
    pet = campos.pop("pet", agenda.pet)
    campos.setdefault("valor_centavos", 9000)
    campos.setdefault("porte", pet.porte)
    campos.setdefault("pelagem", pet.pelagem)
    campos.setdefault("peso_kg", pet.peso_kg)
    campos.setdefault("condicoes_aplicadas", [])
    campos.setdefault("buffer_minutos", 0)
    return Agendamento.objects.create(pet=pet, inicio=inicio, fim=fim, **campos)


def ocupar(agenda, inicio, fim, **campos):
    """O recurso ocupado por um pet de OUTRO tutor — o "ocupante". Desde a T-013
    o mesmo pet não tem dois agendamentos ativos sobrepostos (`criar_reserva`
    recusa): o teste que quer só o profissional ou a van ocupados não pode usar
    o pet que ele mesmo vai reservar."""
    return criar_agendamento(agenda, inicio, fim, pet=pet_do_ocupante(), **campos)


def pet_do_ocupante():
    """O Bob, do tutor "ocupante" — um só por teste, criado na primeira chamada."""
    from django.contrib.auth import get_user_model

    from contas.models import PerfilCliente
    from pets.models import Pet, Raca
    from pets.services import criar_pet

    usuario, _ = get_user_model().objects.get_or_create(username="ocupante")
    cliente, _ = PerfilCliente.objects.get_or_create(user=usuario, defaults={"telefone": "11977777777"})
    return Pet.objects.filter(cliente=cliente).first() or criar_pet(
        cliente=cliente,
        nome="Bob",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2022, 1, 1),
    )
