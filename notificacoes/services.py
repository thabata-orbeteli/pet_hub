"""O motor de notificações — `docs/arch/motor-notificacoes.md` §15 (T-022).

**O motor varre, não agenda** (§15.1): a cada minuto ele olha o estado ATUAL e
pergunta *"quais reservas precisam de qual mensagem agora?"*. Reserva cancelada
simplesmente não é selecionada, e confirmar muda a M3 e a M4 sem nada para
desfazer (§4.17). A idempotência é do banco — o `UNIQUE` de `MensagemEnviada`
(§15.2) —, não deste código: duas varreduras, até concorrentes, gravam uma linha só.

**No MVP nada sai para a Meta** (`docs/produto.md`, *Notificações*): a mensagem que
o motor decide fica no log com `SIMULADA`. Envio real é step 2.

Aqui mora só a **régua de confirmação** (`docs/notificacoes.md` §2): M1 a M4, uma
mensagem por reserva (§1.1). As outras mensagens do §15.2 (fila, taxi dog,
deslize, atraso...) são das tarefas da E4. Sem HTTP (§4.1): quem chama é o worker.
"""

import dataclasses
import datetime

from django.db.models import Prefetch, Q

from agendamentos.models import Agendamento, Confirmacao, Reserva, StatusAgendamento
from nucleo.parametros import parametro
from nucleo.tempo import agora, fuso_parede, instante_local

from .models import MensagemEnviada, MotivoSupressao, StatusEntrega, TipoMensagem

# Até onde para trás a varredura olha reservas criadas, para a M1 — limite
# operacional da QUERY, não regra de negócio (§4.12), como o `SINAL_DE_VIDA_MAXIMO`
# do worker. Quem decide se a M1 ainda sai é o `NOTIFICACAO_ATRASO_MAXIMO_MINUTOS`;
# esta janela só garante que a M1 de um worker parado ganhe a linha SUPRIMIDA
# (PASSOU_DO_MOMENTO) em vez de sumir sem registro.
RECUPERACAO_M1 = datetime.timedelta(days=1)


@dataclasses.dataclass(frozen=True, slots=True)
class Devida:
    """Uma mensagem da régua que já chegou no momento dela."""

    tipo: str
    template: str
    calculada: datetime.datetime  # o momento da régua, antes da janela
    respeita_janela: bool


def deslizar_para_janela(momento):
    """`docs/notificacoes.md` §3: fora de [abertura, fechamento) **desliza para
    frente**, nunca para trás e nunca para o dia anterior. Antes da abertura vai
    para a abertura do mesmo dia; do fechamento em diante, para a abertura do dia
    seguinte. Hora de PAREDE (§4.3); devolve UTC."""
    abre = datetime.time(parametro("JANELA_SILENCIO_INICIO_HORA"))
    fecha = datetime.time(parametro("JANELA_SILENCIO_FIM_HORA"))
    local = momento.astimezone(fuso_parede())
    if local.time() < abre:
        return instante_local(local.date(), abre)
    if local.time() >= fecha:
        return instante_local(local.date() + datetime.timedelta(days=1), abre)
    return momento


def _confirmada(agendamentos):
    """A régua é da reserva (§1.1): confirmada quando todos os pets dela estão."""
    return all(a.confirmacao == Confirmacao.CONFIRMADO for a in agendamentos)


def _criada_a_tempo(reserva, momento):
    """§2.2 — a mensagem não existe se a reserva foi criada há menos de
    `REGUA_PROXIMIDADE_MINUTOS` do momento dela. É o que dá os "> 26h" da M2 e os
    "> 6h" da M4 da tabela do §2."""
    return reserva.criado_em <= momento - datetime.timedelta(
        minutes=parametro("REGUA_PROXIMIDADE_MINUTOS")
    )


def regua_da_reserva(reserva, agendados, momento):
    """M2, M3 e M4 da reserva cujo momento calculado já chegou (`<= momento`),
    com o template escolhido pelo estado ATUAL da confirmação. `agendados` são os
    agendamentos `AGENDADO` dela (Pix confirmado); o início é o do primeiro pet."""
    inicio = min(a.inicio for a in agendados)
    confirmada = _confirmada(agendados)
    devidas = []

    m2 = inicio - datetime.timedelta(hours=parametro("REGUA_M2_HORAS_ANTES"))
    teve_m2 = _criada_a_tempo(reserva, m2)
    if teve_m2 and m2 <= momento:
        devidas.append(Devida(TipoMensagem.M2, "M2", m2, True))

    # M3: só na sequência longa (§2.2, "> 26h"), e só se a M2 não foi respondida
    # OU o atendimento é depois das 12h.
    inicio_local = inicio.astimezone(fuso_parede())
    m3 = instante_local(inicio_local.date(), datetime.time(parametro("REGUA_M3_HORA")))
    tarde = inicio_local.time() > datetime.time(
        parametro("REGUA_M3_TARDE_A_PARTIR_HORA")
    )
    m4 = inicio - datetime.timedelta(hours=parametro("REGUA_M4_HORAS_ANTES"))
    # Atendimento que começa na abertura da janela, ou antes: a "manhã do dia" já
    # é o atendimento, e a M3 nunca sairia. O não-envio tem de ficar escrito (§3,
    # regra 4): ela é decidida no momento da M4, com a confirmação de então, e o
    # `_linha` vê `m3 >= inicio` e registra SUPRIMIDA.
    decide_m3 = m3 if m3 < inicio else m4
    if (
        teve_m2
        and _criada_a_tempo(reserva, m3)
        and (not confirmada or tarde)
        and decide_m3 <= momento
    ):
        devidas.append(Devida(TipoMensagem.M3, "M3", m3, True))

    # M4 ramificada (§2.1): lembrete logístico para quem confirmou, confirmação
    # de verdade para quem não respondeu.
    if _criada_a_tempo(reserva, m4) and m4 <= momento:
        devidas.append(
            Devida(TipoMensagem.M4, "M4A" if confirmada else "M4B", m4, True)
        )
    return devidas


def _linha(reserva, devida, inicio, momento):
    """Decide o destino de uma mensagem devida: simulada, ou suprimida com motivo."""
    real = (
        deslizar_para_janela(devida.calculada)
        if devida.respeita_janela
        else devida.calculada
    )
    base = {
        "reserva": reserva,
        "agendamento": None,
        "tipo": devida.tipo,
        "template": devida.template,
    }
    if inicio is not None and real >= inicio:
        # §3, regra 4: o deslize passou do início do atendimento — não envia, registra.
        return MensagemEnviada(
            **base,
            status_entrega=StatusEntrega.SUPRIMIDA,
            motivo_supressao=MotivoSupressao.JANELA_DE_SILENCIO,
        )
    if real > momento:
        return None  # deslizou para mais tarde: a varredura daquela hora envia
    if momento - real > datetime.timedelta(
        minutes=parametro("NOTIFICACAO_ATRASO_MAXIMO_MINUTOS")
    ):
        return MensagemEnviada(
            **base,
            status_entrega=StatusEntrega.SUPRIMIDA,
            motivo_supressao=MotivoSupressao.PASSOU_DO_MOMENTO,
        )
    return MensagemEnviada(
        **base, status_entrega=StatusEntrega.SIMULADA, enviada_em=momento
    )


def varrer(momento=None):
    """Uma passada da régua. Devolve as linhas que esta passada TENTOU gravar — a
    que conflitou com uma varredura concorrente volta na lista, sem pk.

    Lê reservas com atendimento ainda por vir; grava com `ON CONFLICT DO
    NOTHING` (`ignore_conflicts`), então a linha que outra varredura já gravou —
    nesta passada ou numa concorrente — não duplica nem levanta erro."""
    momento = momento or agora()
    ja_gravadas = Prefetch(
        "mensagens", queryset=MensagemEnviada.objects.filter(agendamento__isnull=True)
    )
    vivos = Prefetch(
        "agendamentos",
        queryset=Agendamento.objects.filter(
            status__in=(
                StatusAgendamento.AGUARDANDO_PAGAMENTO,
                StatusAgendamento.AGENDADO,
            )
        ).order_by("inicio"),
        to_attr="vivos",
    )
    horizonte = momento + datetime.timedelta(hours=parametro("REGUA_M2_HORAS_ANTES"))
    # Só atendimento por vir; e, dele, a régua que pode já ter chegado (o momento
    # de cada uma é no máximo M2 horas antes do início) ou a M1 de reserva recente.
    reservas = (
        Reserva.objects.filter(agendamentos__inicio__gt=momento)
        .filter(
            Q(agendamentos__inicio__lte=horizonte)
            | Q(criado_em__gte=momento - RECUPERACAO_M1)
        )
        .distinct()
    )
    reservas = reservas.prefetch_related(ja_gravadas, vivos)

    novas = []
    for reserva in reservas:
        if not reserva.vivos:
            continue
        gravadas = {m.tipo for m in reserva.mensagens.all()}
        # A M1 olha a reserva toda; a régua, só os pets com o Pix confirmado — e o
        # "início do atendimento" da janela (§3, regra 4) é o mesmo que a régua usou.
        m1 = Devida(TipoMensagem.M1, "M1", reserva.criado_em, False)
        devidas = [(m1, reserva.vivos[0].inicio)]
        agendados = [a for a in reserva.vivos if a.status == StatusAgendamento.AGENDADO]
        if agendados:
            inicio = min(a.inicio for a in agendados)
            devidas += [
                (d, inicio) for d in regua_da_reserva(reserva, agendados, momento)
            ]
        for devida, inicio in devidas:
            if devida.tipo in gravadas:
                continue
            linha = _linha(reserva, devida, inicio, momento)
            if linha is not None:
                novas.append(linha)
    if not novas:
        return []
    return MensagemEnviada.objects.bulk_create(novas, ignore_conflicts=True)


def tarefa_de_varrer():
    """A porta do worker (`nucleo/worker.py`), a cada minuto — §10.4. Devolve
    quantas linhas a passada tentou gravar, para o registro de sucesso do django-q2."""
    return len(varrer())
