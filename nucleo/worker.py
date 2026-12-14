"""O worker local (T-021): o sinal de vida, as tarefas que ele agenda e o
`garantir_agendamentos` que o `manage.py worker` roda antes de subir o
`qcluster` (`docs/arch/hospedagem.md` §13.2, §13.5; `docs/arch/concorrencia-agenda.md`
§10.4).

O worker chama os mesmos serviços que a view (§4.1): as funções agendadas aqui
são só a porta — a regra mora no serviço que elas chamam.

O sinal de vida não tem tabela própria (o `nucleo` não aceita model concreto,
`claude/ambiente-desenvolvimento.md`): é o registro que o próprio django-q2
grava quando uma tarefa termina bem (`Success.stopped`). A tarefa do sinal não
faz nada — terminar é a prova de que o agendador E um processo da fila estão de
pé."""

import datetime

from django.core.management import call_command
from django.db import transaction
from django_q.models import Schedule, Success

from nucleo.tempo import agora, hoje_parede, instante_local

FUNCAO_DO_SINAL = "nucleo.worker.gravar_sinal_de_vida"

# §13.5: "mais de 5 min sem sinal: responde 503". Limite operacional do
# monitoramento, não regra de negócio (§4.12): o sinal sai a cada minuto, e
# 5 min toleram uma tarefa longa ocupando os dois processos.
SINAL_DE_VIDA_MAXIMO = datetime.timedelta(minutes=5)


def gravar_sinal_de_vida():
    """Agendada a cada minuto. Quem grava é o django-q2, ao terminar a tarefa."""
    return agora()


def ultimo_sinal_de_vida():
    """Quando o worker terminou o último sinal de vida, ou None."""
    return (
        Success.objects.filter(func=FUNCAO_DO_SINAL)
        .order_by("-stopped")
        .values_list("stopped", flat=True)
        .first()
    )


def worker_vivo():
    """True se o último sinal tem até `SINAL_DE_VIDA_MAXIMO`. Sem nenhum sinal
    é morto: um worker que nunca subiu não é saudável."""
    sinal = ultimo_sinal_de_vida()
    return sinal is not None and agora() - sinal <= SINAL_DE_VIDA_MAXIMO


def limpar_sessoes():
    """Agendada diária (A14, G52): a sessão expirada sai da `django_session`."""
    call_command("clearsessions")


# O que o worker roda, em que ritmo. `hora` é hora de PAREDE (§4.3) da primeira
# passada; o DAILY da biblioteca corrige o horário de verão sozinho.
AGENDAMENTOS = (
    {"nome": "Sinal de vida do worker", "func": FUNCAO_DO_SINAL, "minutos": 1},
    {
        "nome": "Expirar o Pix vencido",
        "func": "agendamentos.services.expiracao_pix.tarefa_de_expirar_pix",
        "minutos": 1,
    },
    {
        "nome": "Gerador do horizonte de vagas",
        "func": "agendamentos.services.horizonte.tarefa_do_horizonte",
        "hora": datetime.time(3, 0),
    },
    {"nome": "Limpar sessões expiradas", "func": "nucleo.worker.limpar_sessoes", "hora": datetime.time(4, 0)},
    # T-041 — as janelas vencidas do limite de tentativas.
    {"nome": "Limpar contadores de tentativas", "func": "contas.limites.limpar_contadores", "hora": datetime.time(4, 10)},
    # §15.1 — a régua de notificações (T-022) e as mensagens por evento (T-088): a
    # varredura do estado atual. O nome fica: é a chave do agendamento no banco.
    {"nome": "Varrer a régua de notificações", "func": "notificacoes.services.tarefa_de_varrer", "minutos": 1},
    # N5/N9 (T-026) — o deslize da fila do móvel: recalcula o previsto e avisa.
    {"nome": "Andar o deslize da fila", "func": "agendamentos.services.deslize_da_fila.tarefa_do_deslize", "minutos": 1},
    # G63 (T-032) — o prazo de resposta da busca do taxi dog não realizada.
    {
        "nome": "Vencer a busca não realizada",
        "func": "agendamentos.services.busca_nao_realizada.tarefa_de_vencer_buscas",
        "minutos": 1,
    },
    # §7.5 (T-089) — a consulta de 1h30 de atraso: contra o combinado, sem depender do fornecedor.
    {
        "nome": "Consultar o tutor no atraso de 1h30",
        "func": "agendamentos.services.consulta_de_atraso.tarefa_da_consulta",
        "minutos": 1,
    },
)


def _proxima(hora):
    """A próxima vez que o relógio de parede marca `hora`, em UTC."""
    hoje = hoje_parede()
    instante = instante_local(hoje, hora)
    if instante <= agora():
        instante = instante_local(hoje + datetime.timedelta(days=1), hora)
    return instante


@transaction.atomic
def garantir_agendamentos():
    """Idempotente: cria o que falta e corrige ritmo e função do que mudou no
    código, pelo nome. A próxima passada de quem já existe não é mexida —
    reiniciar o worker não adia nem antecipa o gerador. Devolve os nomes
    criados."""
    criados = []
    for item in AGENDAMENTOS:
        if "minutos" in item:
            ritmo = {"schedule_type": Schedule.MINUTES, "minutes": item["minutos"]}
            primeira = agora()
        else:
            ritmo = {"schedule_type": Schedule.DAILY, "minutes": None}
            primeira = _proxima(item["hora"])
        _, criado = Schedule.objects.update_or_create(
            name=item["nome"],
            defaults={"func": item["func"], "repeats": -1, **ritmo},
            create_defaults={"func": item["func"], "repeats": -1, "next_run": primeira, **ritmo},
        )
        if criado:
            criados.append(item["nome"])
    return criados
