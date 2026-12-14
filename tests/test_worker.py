"""T-021 — o worker local: sinal de vida no `/health/` (só com `PETHUB_WORKER_ATIVO`
ligada) e os agendamentos que ele roda (`docs/arch/hospedagem.md` §13.2, §13.5;
`docs/arch/concorrencia-agenda.md` §10.4)."""

import datetime

import pytest
from django.contrib.sessions.backends.db import SessionStore
from django.contrib.sessions.models import Session
from django.core.management import call_command
from django_q.models import Schedule, Success
from django_q.tasks import async_task

from nucleo.tempo import fuso_parede
from nucleo.worker import (
    AGENDAMENTOS,
    SINAL_DE_VIDA_MAXIMO,
    FUNCAO_DO_SINAL,
    garantir_agendamentos,
    limpar_sessoes,
    ultimo_sinal_de_vida,
    worker_vivo,
)
from tests.apoio_agenda import AGORA

pytestmark = pytest.mark.django_db


@pytest.fixture
def worker_ativo(settings):
    settings.PETHUB_WORKER_ATIVO = True


def gravar_sinal_de_vida():
    """O caminho de verdade, sem o cluster: o django-q2 roda a tarefa no
    processo (`sync=True`) e grava o `Success` como o worker gravaria."""
    async_task(FUNCAO_DO_SINAL, sync=True)


# ─── O /health/ com a variável ligada ───


def test_health_com_worker_ativo_e_sinal_fresco_responde_200(client, relogio, worker_ativo):
    gravar_sinal_de_vida()
    relogio.momento = AGORA + SINAL_DE_VIDA_MAXIMO

    resposta = client.get("/health/")

    assert resposta.status_code == 200
    assert resposta.json() == {"status": "ok"}


def test_health_com_worker_ativo_e_sinal_de_mais_de_5_min_responde_503(client, relogio, worker_ativo):
    gravar_sinal_de_vida()
    relogio.momento = AGORA + SINAL_DE_VIDA_MAXIMO + datetime.timedelta(seconds=1)

    resposta = client.get("/health/")

    assert resposta.status_code == 503
    assert resposta.json() == {"status": "erro", "worker": "sem_sinal_de_vida"}


def test_health_com_worker_ativo_e_nenhum_sinal_responde_503(client, relogio, worker_ativo):
    """O worker que nunca subiu não é saudável."""
    resposta = client.get("/health/")

    assert resposta.status_code == 503


def test_sinal_de_vida_maximo_e_o_de_5_min_do_documento():
    assert SINAL_DE_VIDA_MAXIMO == datetime.timedelta(minutes=5)


# ─── Controle: a variável desligada (produção e demonstração) ───


def test_health_com_worker_desligado_responde_200_sem_nenhum_sinal(client, settings):
    settings.PETHUB_WORKER_ATIVO = False
    assert ultimo_sinal_de_vida() is None

    resposta = client.get("/health/")

    assert resposta.status_code == 200
    assert resposta.json() == {"status": "ok"}


def test_health_com_worker_desligado_ignora_sinal_velho(client, relogio, settings):
    settings.PETHUB_WORKER_ATIVO = False
    gravar_sinal_de_vida()
    relogio.momento = AGORA + datetime.timedelta(days=3)

    assert client.get("/health/").status_code == 200


# ─── O sinal de vida ───


def test_sinal_de_vida_e_o_ultimo_que_terminou_bem(relogio):
    gravar_sinal_de_vida()
    relogio.momento = AGORA + datetime.timedelta(minutes=1)
    gravar_sinal_de_vida()

    assert Success.objects.filter(func=FUNCAO_DO_SINAL).count() == 2
    assert ultimo_sinal_de_vida() == AGORA + datetime.timedelta(minutes=1)
    assert worker_vivo()


def test_sinal_de_vida_nao_le_outra_tarefa(relogio, worker_ativo, client):
    """Outra tarefa que terminou agora não prova que o sinal de vida está agendado."""
    async_task("nucleo.worker.limpar_sessoes", sync=True)

    assert ultimo_sinal_de_vida() is None
    assert client.get("/health/").status_code == 503


# ─── Os agendamentos ───


def _por_nome():
    return {agendado.name: agendado for agendado in Schedule.objects.all()}


def test_garantir_agendamentos_agenda_sinal_de_vida_gerador_e_clearsessions(relogio):
    garantir_agendamentos()

    agendados = _por_nome()
    assert {agendado.func for agendado in agendados.values()} == {
        "nucleo.worker.gravar_sinal_de_vida",
        "agendamentos.services.expiracao_pix.tarefa_de_expirar_pix",
        "agendamentos.services.horizonte.tarefa_do_horizonte",
        "nucleo.worker.limpar_sessoes",
        "notificacoes.services.tarefa_de_varrer",
        "agendamentos.services.deslize_da_fila.tarefa_do_deslize",
        "agendamentos.services.consulta_de_atraso.tarefa_da_consulta",
        "agendamentos.services.busca_nao_realizada.tarefa_de_vencer_buscas",
        "contas.limites.limpar_contadores",
    }
    sinal = agendados["Sinal de vida do worker"]
    assert (sinal.schedule_type, sinal.minutes, sinal.repeats) == (Schedule.MINUTES, 1, -1)
    for nome, hora in (("Gerador do horizonte de vagas", 3), ("Limpar sessões expiradas", 4)):
        diario = agendados[nome]
        assert (diario.schedule_type, diario.repeats) == (Schedule.DAILY, -1)
        local = diario.next_run.astimezone(fuso_parede())
        assert (local.hour, local.minute) == (hora, 0)
        assert AGORA < diario.next_run <= AGORA + datetime.timedelta(days=1)


def test_funcoes_agendadas_existem():
    """O agendamento guarda a função como texto: um nome errado só quebraria no worker."""
    from django.utils.module_loading import import_string

    for item in AGENDAMENTOS:
        assert callable(import_string(item["func"]))


def test_garantir_agendamentos_e_idempotente_e_nao_mexe_na_proxima_passada(relogio):
    assert len(garantir_agendamentos()) == len(AGENDAMENTOS)
    gerador = Schedule.objects.get(name="Gerador do horizonte de vagas")
    proxima = gerador.next_run

    relogio.momento = AGORA + datetime.timedelta(hours=2)
    assert garantir_agendamentos() == []

    assert Schedule.objects.count() == len(AGENDAMENTOS)
    assert Schedule.objects.get(pk=gerador.pk).next_run == proxima


def test_garantir_agendamentos_corrige_funcao_e_ritmo_alterados(relogio):
    garantir_agendamentos()
    Schedule.objects.filter(name="Sinal de vida do worker").update(func="velha.funcao", minutes=10)

    garantir_agendamentos()

    sinal = Schedule.objects.get(name="Sinal de vida do worker")
    assert (sinal.func, sinal.minutes) == ("nucleo.worker.gravar_sinal_de_vida", 1)


def test_limpar_sessoes_apaga_a_sessao_expirada_e_mantem_a_valida():
    vencida = SessionStore()
    vencida.set_expiry(-60)
    vencida.create()
    valida = SessionStore()
    valida.create()

    limpar_sessoes()

    assert list(Session.objects.values_list("session_key", flat=True)) == [valida.session_key]


def test_comando_worker_garante_os_agendamentos_e_sobe_o_qcluster(monkeypatch, relogio):
    chamados = []
    monkeypatch.setattr(
        "nucleo.management.commands.worker.call_command", lambda nome, *a, **k: chamados.append(nome)
    )

    call_command("worker")

    assert chamados == ["qcluster"]
    assert Schedule.objects.count() == len(AGENDAMENTOS)
