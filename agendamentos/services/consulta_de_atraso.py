"""A consulta de 1h30 de atraso e o aviso de 1h ao painel — T-089 (`cancelamentos.md`
§7.1, §7.2, §7.5, §7.6 (C8) · `notificacoes.md` §6.3 e o template *"Atraso acima de
1h30"* · `docs/arch/motor-notificacoes.md` §15 · `fila-do-dia.html` F1, F4).

Uma régua só, **sempre contra o horário COMBINADO** (`inicio`, nunca o previsto —
§7.2: deslizes de 20 em 20 min nunca cruzariam a 1h30):

```
combinado + ATRASO_AVISO_PAINEL_MINUTOS (60)  → "Atrasado" no cartão e o aviso no painel
combinado + ATRASO_CONSULTA_MINUTOS     (90)  → a consulta ao tutor, uma vez por horário
```

- **A consulta** é automática e não se desliga (§7.5): a varredura do motor de tempo
  pega o agendamento que segue em `AGENDADO` — com ou sem *"Chegou"*, literal ao
  §7.5 — e **não depende de nenhum toque do fornecedor no dia**. Antes dela, o dono
  (e o `OPERADOR`, se o dono liberar — `Empresa.operador_consulta_atraso`) manda a
  mesma pergunta à mão. As duas têm o mesmo efeito (§7.3), e quem já foi consultado
  não recebe de novo.
- **Uma consulta por horário combinado** (`notificacoes.md` §1.1): a trava é o `UNIQUE`
  de `MensagemEnviada` (`ATRASO_1H30`, `agendamento` nulo, §15.2), na faixa do número
  de remarcações da reserva — a consulta é do horário consultado e se encerra na
  remarcação, e o horário novo que atrasa tem a sua (`cancelamentos.md` §7.5;
  `/code-review` da E4, A98). A linha é a prova de que o tutor foi consultado — é
  dela que a resposta (*"Consigo aguardar"* · *"Não consigo"*, T-033) parte. Junto,
  na mesma transação, o `ATRASO_INFORMADO` em cada pet atrasado da reserva, com
  `{consulta, minutos, motivo}` e quem mandou (o sistema, ou o membro que tocou).
  Mensagem sem evento, ou evento sem mensagem, seria um log que mente.
- **Operacional, não espera a janela de silêncio** (`notificacoes.md`, *"Atraso
  acima de 1h30 · utility · não respeita janela"*). No MVP nada sai para a Meta: a
  linha nasce `SIMULADA`, como o resto do motor.
- **Só no dia do atendimento** (de parede, §4.3): depois da meia-noite o agendamento
  que ficou `AGENDADO` é assunto do fechamento do dia, não de uma pergunta ao tutor —
  e a primeira passada em produção não consulta o histórico inteiro.
- **O aviso de 1h é só do painel** (§7.6, `notificacoes.md` §9.1): não grava
  `MensagemEnviada` nem sai por WhatsApp — a tela o calcula pelo relógio, da mesma
  régua. Some quando a reserva já foi consultada (o *"às {hora} ele será consultado"*
  deixaria de ser verdade).
- **O motivo (N9) muda só o texto**: no Pet Móvel, o mesmo da previsão da fila
  (`deslize_da_fila.calcular_fila`); no Pet Shop, genérico.

Concorrência: a consulta trava a **reserva** e depois os agendamentos dela em
`(inicio, id)` — Reserva antes de Agendamento (`docs/arch/concorrencia-agenda.md`
§10.7, G111 b: o INSERT da `MensagemEnviada` pede `KEY SHARE` na reserva, e travá-la
depois dos agendamentos cruzaria com a remarcação e o Pix) e, nos agendamentos,
a mesma ordem global da fila da van (`deslize_da_fila.fila_da_van`) — e confere o
estado de novo com as linhas presas: o *"Começar banho"* que chega no meio espera o
commit, e a consulta nunca sai sobre um atendimento que já começou. Não pede a van
nem o fornecedor, então não cruza com o remanejo (recurso → agendamento).
"""

import dataclasses
import datetime
import logging

from django.db import IntegrityError, transaction
from django.db.models import Exists, OuterRef

from agendamentos.models import Agendamento, AtorTipo, MotivoAtraso, Origem, Reserva, StatusAgendamento, TipoEvento
from agendamentos.services.deslize_da_fila import calcular_fila, fila_da_van, transito_declarado
from agendamentos.services.eventos import registrar_evento
from agendamentos.services.fila_do_dia import AcaoRecusada, dia_do_atendimento, fim_do_dia, no_dia
from agendamentos.services.remarcacao import contagem_de_remarcacoes, remarcacoes_da_reserva
from contas.models import Membro
from fornecedores.models import Empresa
from notificacoes.models import MensagemEnviada, StatusEntrega, TipoMensagem
from nucleo.parametros import parametro
from nucleo.tempo import agora, fuso_parede, instante_local

logger = logging.getLogger(__name__)

# `AgendamentoEvento.dados["consulta"]` — de onde veio a pergunta.
AUTOMATICA = "AUTOMATICA"
MANUAL = "MANUAL"

_UM_MINUTO = datetime.timedelta(minutes=1)


class SemPermissao(Exception):
    """O `OPERADOR` sem a liberação do dono — a view responde 403."""


def momento_do_aviso(agendamento):
    """Quando o painel avisa: combinado + 1h (C8). Nunca o previsto (§7.2)."""
    return agendamento.inicio + datetime.timedelta(minutes=parametro("ATRASO_AVISO_PAINEL_MINUTOS"))


def momento_da_consulta(agendamento):
    """Quando o tutor é consultado: combinado + 1h30 (§7.1). Nunca o previsto (§7.2)."""
    return agendamento.inicio + datetime.timedelta(minutes=parametro("ATRASO_CONSULTA_MINUTOS"))


def minutos_de_atraso(agendamento, momento):
    """`momento − combinado`, em minutos inteiros; nunca negativo."""
    return max(0, int((momento - agendamento.inicio) // _UM_MINUTO))


def _ainda_no_dia(agendamento, momento):
    return momento < fim_do_dia(agendamento)


def atrasado(agendamento, momento=None):
    """O status *"Atrasado"* do cartão: `AGENDADO`, a van ou o cliente ainda não
    chegou, e o relógio passou do combinado + 1h — no dia do atendimento. Com
    *"Chegou"* o cartão segue *"Chegou"*: o próximo passo (*"Começar banho"*) é o
    que a equipe precisa ver."""
    momento = momento or agora()
    return (
        agendamento.status == StatusAgendamento.AGENDADO
        and agendamento.chegada_real is None
        and momento_do_aviso(agendamento) <= momento
        and _ainda_no_dia(agendamento, momento)
    )


def avisa_no_painel(agendamento, consultadas, momento=None):
    """O aviso de 1h (C8): entre combinado + 1h e combinado + 1h30, enquanto a
    reserva não foi consultada — no mesmo cartão que diz *"Atrasado"* (sem
    *"Chegou"*: com a van na porta, "está 1h atrasada" contradiria o selo). `consultadas` é o conjunto de `reserva_id` com a
    consulta gravada (`reservas_consultadas`)."""
    momento = momento or agora()
    return (
        agendamento.status == StatusAgendamento.AGENDADO
        and agendamento.chegada_real is None
        and agendamento.reserva_id not in consultadas
        and momento_do_aviso(agendamento) <= momento < momento_da_consulta(agendamento)
        and _ainda_no_dia(agendamento, momento)
    )


def _consulta_do_horario(reserva, faixa):
    """A linha da consulta da reserva `reserva` na faixa `faixa` (os dois, `OuterRef`)."""
    return MensagemEnviada.objects.filter(
        reserva_id=reserva, agendamento__isnull=True, tipo=TipoMensagem.ATRASO_1H30, faixa=faixa
    )


def reservas_consultadas(reserva_ids):
    """As reservas cujo tutor já foi consultado sobre o horário combinado de agora — uma
    consulta, qualquer que seja a origem. A de um horário que a remarcação trocou não
    conta (`/code-review` da E4, A98)."""
    return set(
        Reserva.objects.filter(pk__in=reserva_ids)
        .annotate(faixa_atual=contagem_de_remarcacoes(OuterRef("pk")))
        .filter(Exists(_consulta_do_horario(OuterRef("pk"), OuterRef("faixa_atual"))))
        .values_list("pk", flat=True)
    )


def pode_consultar(membro):
    """O dono sempre; o `OPERADOR`, se o dono liberou (§7.5)."""
    return membro.papel == Membro.Papel.DONO or membro.empresa.operador_consulta_atraso


def _motivo(agendamento, momento):
    """N9 (`notificacoes.md` §6.4) — no Pet Móvel, a mesma conta da previsão da fila;
    no Pet Shop não há fila de van para medir: genérico."""
    if agendamento.van_id is None:
        return MotivoAtraso.GENERICO
    dia = dia_do_atendimento(agendamento)
    fornecedor = agendamento.reserva.fornecedor
    previsoes = calcular_fila(
        fila_da_van(agendamento.van_id, dia),
        deslocamento=fornecedor.deslocamento_medio_minutos,
        transito=transito_declarado(agendamento.van_id, dia),
        momento=momento,
    )
    deslize = previsoes.get(agendamento.pk)
    return deslize.motivo if deslize is not None else MotivoAtraso.GENERICO


def _gravar_consulta(reserva_id, atrasados, momento, *, origem_da_consulta, ator_user):
    """A linha da reserva e os eventos dos pets, juntos. `None` se o horário de agora
    já tinha sido consultado — por esta varredura, por uma concorrente ou à mão.

    A faixa é o número de remarcações da reserva (`docs/arch/motor-notificacoes.md`
    §15.2, a régua do `REMARCADO` e da M2–M4): a consulta é do horário consultado e se
    encerra na remarcação, e o horário novo atrasado tem a sua (`cancelamentos.md` §7.5;
    `/code-review` da E4, A98). Contada com a reserva presa: o `remarcar` a pede
    `FOR UPDATE` e espera, ou já comitou e a conta o vê."""
    chave = {
        "reserva_id": reserva_id,
        "agendamento": None,
        "tipo": TipoMensagem.ATRASO_1H30,
        "faixa": remarcacoes_da_reserva(reserva_id),
    }
    if MensagemEnviada.objects.filter(**chave).exists():
        return None
    motivo = _motivo(atrasados[0], momento)
    try:
        with transaction.atomic():
            mensagem = MensagemEnviada.objects.create(
                **chave, template=motivo, status_entrega=StatusEntrega.SIMULADA, enviada_em=momento
            )
            for agendamento in atrasados:
                registrar_evento(
                    agendamento,
                    TipoEvento.ATRASO_INFORMADO,
                    ator_user=ator_user,
                    ator_tipo=AtorTipo.SISTEMA if ator_user is None else AtorTipo.FORNECEDOR,
                    # Informativo: perguntar não é cancelar. Quem recusa (T-033) grava a
                    # origem FORNECEDOR e o estorno integral (§7.3).
                    origem=Origem.SISTEMA,
                    dados={
                        "consulta": origem_da_consulta,
                        "minutos": minutos_de_atraso(agendamento, momento),
                        "motivo": motivo,
                    },
                )
    except IntegrityError:
        # Só a colisão do UNIQUE é esperada (a varredura e o toque do dono no mesmo
        # instante). Qualquer outra violação sobe — nunca vira silêncio (§4.23).
        if MensagemEnviada.objects.filter(**chave).exists():
            return None
        raise
    return mensagem


def _travar_reserva(reserva_id):
    """A reserva e os agendamentos dela, presos nesta ordem (§10.7): Reserva antes
    de Agendamento, e os agendamentos em `(inicio, id)` — a ordem da fila da van."""
    # `no_key`: FOR NO KEY UPDATE convive com o KEY SHARE que as ações da fila pedem
    # na reserva quando já seguram o agendamento (o *"Começar banho"*), e ainda
    # espera quem segura a reserva FOR UPDATE (remarcação, Pix) — sem ciclo nos dois.
    Reserva.objects.select_for_update(of=("self",), no_key=True).get(pk=reserva_id)
    return list(
        Agendamento.objects.filter(reserva_id=reserva_id)
        .select_for_update(of=("self",))
        .select_related("reserva__fornecedor")
        .order_by("inicio", "id")
    )


@transaction.atomic
def consultar_reserva(reserva_id, momento=None):
    """A consulta automática de uma reserva: os pets dela em `AGENDADO` que
    passaram do combinado + 1h30, no dia do atendimento. Devolve a
    `MensagemEnviada`, ou `None` (nada atrasado, ou já consultada)."""
    momento = momento or agora()
    atrasados = [
        agendamento
        for agendamento in _travar_reserva(reserva_id)
        if agendamento.status == StatusAgendamento.AGENDADO
        and momento_da_consulta(agendamento) <= momento
        and _ainda_no_dia(agendamento, momento)
    ]
    if not atrasados:
        return None
    return _gravar_consulta(reserva_id, atrasados, momento, origem_da_consulta=AUTOMATICA, ator_user=None)


def reservas_a_consultar(momento):
    """As reservas com pet `AGENDADO` além da 1h30, sem a consulta do horário de agora.

    ⚠️ Plataforma inteira, sem `.para(membro)`, de propósito: quem chama é o worker
    (§16.1 vale para tela de fornecedor). A janela de baixo é a da QUERY — um dia
    antes de hoje cobre a passada depois da meia-noite; quem decide é
    `_ainda_no_dia`, com a linha travada."""
    limite = momento - datetime.timedelta(minutes=parametro("ATRASO_CONSULTA_MINUTOS"))
    hoje = instante_local(momento.astimezone(fuso_parede()).date(), datetime.time.min)
    return list(
        Agendamento.objects.filter(
            status=StatusAgendamento.AGENDADO, inicio__lte=limite, inicio__gte=hoje - datetime.timedelta(days=1)
        )
        .annotate(faixa_atual=contagem_de_remarcacoes(OuterRef("reserva_id")))
        .exclude(Exists(_consulta_do_horario(OuterRef("reserva_id"), OuterRef("faixa_atual"))))
        .order_by("reserva_id")
        .values_list("reserva_id", flat=True)
        .distinct()
    )


def varrer_consulta_de_atraso(momento=None):
    """Uma passada. Uma transação por reserva — a trava de uma não segura as
    outras, e uma reserva com problema não segura a consulta das outras: o erro vai
    ao log e a passada termina com erro (§4.23)."""
    momento = momento or agora()
    consultadas, falhas = [], []
    for reserva_id in reservas_a_consultar(momento):
        try:
            mensagem = consultar_reserva(reserva_id, momento)
        except Exception:
            logger.exception("Consulta de atraso: a reserva %s falhou.", reserva_id)
            falhas.append(reserva_id)
            continue
        if mensagem is not None:
            consultadas.append(mensagem)
    if falhas:
        raise RuntimeError(f"Consulta de atraso: {len(falhas)} reserva(s) falharam: {falhas}.")
    return consultadas


def tarefa_da_consulta():
    """A porta do worker (`nucleo/worker.py`), a cada minuto."""
    return len(varrer_consulta_de_atraso())


# ─── à mão, pelo painel (§7.5, *"O dono pode antecipar"*) ───


def consultar_a_mao(membro, agendamento_uuid, momento=None):
    """*"Perguntar ao tutor"*: a mesma consulta, antes da 1h30, para um atendimento
    que a equipe já sabe que vai atrasar. O agendamento vem do escopo do membro
    (§16.1 — de outra empresa é `DoesNotExist`, o 404). Recusa com mensagem quando
    o atendimento já não espera ou a reserva já foi consultada."""
    momento = momento or agora()
    if not pode_consultar(membro):
        raise SemPermissao
    alvo = Agendamento.objects.para(membro).select_related("pet").get(uuid=agendamento_uuid)
    with transaction.atomic():
        agendamentos = {a.pk: a for a in _travar_reserva(alvo.reserva_id)}
        agendamento = agendamentos[alvo.pk]
        if agendamento.status != StatusAgendamento.AGENDADO or not no_dia(agendamento, momento):
            raise AcaoRecusada(f"O atendimento {_de(alvo)} já não está esperando na fila de hoje.")
        mensagem = _gravar_consulta(
            alvo.reserva_id, [agendamento], momento, origem_da_consulta=MANUAL, ator_user=membro.user
        )
    if mensagem is None:
        raise AcaoRecusada(f"O tutor {_de(alvo)} já foi consultado sobre o atraso.")
    return alvo


def _de(agendamento):
    # Import tardio: a camada de apresentação não entra no topo de um serviço.
    from nucleo.templatetags.apresentacao import com_de

    return com_de(agendamento.pet)


# ─── a liberação para o `OPERADOR` (configurações do dono) ───


def liberar_para_o_operador(membro, ligado):
    """Só o dono muda, e só a empresa DELE — nunca uma empresa da requisição (§16.1)."""
    if membro.papel != Membro.Papel.DONO:
        raise SemPermissao
    Empresa.objects.filter(pk=membro.empresa_id).update(operador_consulta_atraso=bool(ligado), atualizado_em=agora())
    return Empresa.objects.get(pk=membro.empresa_id)


@dataclasses.dataclass(frozen=True, slots=True)
class AvisoDeAtraso:
    """O aviso de 1h no topo da unidade (`marca-identidade.md` §7.2)."""

    agendamento: Agendamento
    recurso: object
    consulta_em: datetime.datetime

    @property
    def movel(self):
        return self.agendamento.van_id is not None

