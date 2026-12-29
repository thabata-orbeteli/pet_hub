"""O motor de notificações — `docs/arch/motor-notificacoes.md` §15 (T-022, T-088).

**O motor varre, não agenda** (§15.1): a cada minuto ele olha o estado ATUAL e
pergunta *"quais reservas precisam de qual mensagem agora?"*. Reserva cancelada
simplesmente não é selecionada, e confirmar muda a M3 e a M4 sem nada para
desfazer (§4.17). A idempotência é do banco — o `UNIQUE` de `MensagemEnviada`
(§15.2) —, não deste código: duas varreduras, até concorrentes, gravam uma linha só.

**No MVP nada sai para a Meta** (`docs/produto.md`, *Notificações*): a mensagem que
o motor decide fica no log com `SIMULADA`. Envio real é step 2.

Aqui moram:
- a **régua de confirmação** (`docs/notificacoes.md` §2, T-022): M1 a M4, uma
  mensagem por reserva (§1.1);
- as **mensagens que nascem de um evento** (§10, T-088): *Pix confirmado*, *Reserva
  cancelada por falta de pagamento* (que sai também quando o Pix expira), *Serviço
  concluído*, *Não comparecimento declarado*, *Móvel — sua vez*, *Taxi dog —
  motorista a caminho* (T-031) e o *"Fechar o dia"* do dono (T-035). O motor **lê o evento** (`AgendamentoEvento`) —
  quem o grava (o *"Recebi o Pix"*, a expiração, a fila do dia, o motorista) não
  chama ninguém, e a mesma trava do banco segura a repetição.

O deslize da fila tem produtor próprio (`deslize_da_fila`, T-026). Sem HTTP (§4.1):
quem chama é o worker.

**Uma reserva não derruba a passada** (§4.23): cada reserva da régua e cada evento
calculam num `try` próprio; o erro vai ao log com o id da reserva, as outras são
gravadas, e só depois a passada termina com erro — a `Failure` do worker.
"""

import dataclasses
import datetime
import logging

from django.db.models import Exists, Max, Min, OuterRef, Prefetch, Q, Subquery

from agendamentos.models import (
    Agendamento,
    AgendamentoEvento,
    Confirmacao,
    Reserva,
    ReservaFechada,
    StatusAgendamento,
    TipoEvento,
)
from agendamentos.services.atendimento_em_aberto import DESFECHO_NAO_ATENDEU, ENCERRADO_DEPOIS
from agendamentos.services.busca_nao_realizada import DESFECHO_PROBLEMA_NOSSO
from agendamentos.services.agenda_do_dia import pix_no_prazo
from agendamentos.services.deslize_da_fila import chamado_pela_conclusao, fila_da_van
from agendamentos.services.fila_do_dia import dia_do_atendimento
from agendamentos.services.motorista_taxi_dog import PassoTaxiDog
from agendamentos.services.remarcacao import contagem_de_remarcacoes
from agendamentos.services.taxi_dog import STATUS_FORA_DA_VIAGEM
from agendamentos.services.pix_do_fornecedor import MOTIVO_FALTA_DE_PAGAMENTO
from fornecedores.models import AcaoAdministrativa
from nucleo.parametros import parametro
from nucleo.tempo import agora, fuso_parede, instante_local

from .models import MensagemEnviada, MotivoSupressao, StatusEntrega, TipoMensagem

logger = logging.getLogger(__name__)

# Até onde para trás a varredura olha — reservas criadas, para a M1, e eventos,
# para as mensagens por evento. Limite operacional da QUERY, não regra de negócio
# (§4.12), como o `SINAL_DE_VIDA_MAXIMO` do worker. Quem decide se a mensagem
# ainda sai é o `NOTIFICACAO_ATRASO_MAXIMO_MINUTOS`; esta janela só garante que a
# mensagem de um worker parado ganhe a linha SUPRIMIDA (PASSOU_DO_MOMENTO) em vez
# de sumir sem registro. Um dia cobre o deslize da janela de silêncio (21h → 7h).
RECUPERACAO = datetime.timedelta(days=1)

PASSO_A_CAMINHO = PassoTaxiDog.A_CAMINHO

# G63 (T-032) — os passos da busca não realizada que avisam o tutor, e a faixa de
# cada aviso: 1, a *"Busca não realizada"* com as opções; 2, *"O pet shop não
# consegue voltar hoje"* (`tutor-agendamentos.html` I3).
FAIXA_DA_BUSCA = {PassoTaxiDog.BUSCA_NAO_REALIZADA: 1, PassoTaxiDog.VOLTA_RECUSADA: 2}
# `notificacoes.md` §10: *"Com taxi dog 'Incluso', a mensagem não fala em valor retido."*
# A faixa 2 é outro texto (I3: o pet shop não consegue voltar) — outro template.
TEMPLATE_BUSCA = {
    (1, False): "BUSCA_NAO_FEITA",
    (1, True): "BUSCA_NAO_FEITA_INCLUSO",
    (2, False): "BUSCA_NAO_VOLTA",
    (2, True): "BUSCA_NAO_VOLTA_INCLUSO",
}

# `notificacoes.md` §10, *Serviço concluído*: "Com taxi dog, trocar por: '…e já
# está a caminho de casa.'" — a variante vai no `template` (§15.2).
TEMPLATE_CONCLUIDO_TAXI_DOG = "CONCLUIDO_TAXI_DOG"

# `notificacoes.md` §10, *Taxi dog — motorista a caminho*: "Variação para a entrega:
# '…para entregar o Thor.'" — a variante pelo sentido da viagem.
TEMPLATE_CHAMADA_TAXI = {"IDA": "CHAMADA_TAXI_BUSCA", "VOLTA": "CHAMADA_TAXI_ENTREGA"}

# T-035 — o *"Fechar o dia"*: quem já pagou escolhe outro horário levando o Pix (ou o
# pet shop devolve); quem não pagou não tem nada a pagar (`notificacoes.md` §10).
TEMPLATE_FECHOU_O_DIA = {True: "FECHOU_O_DIA_PAGO", False: "FECHOU_O_DIA_SEM_PIX"}

# T-096 — o *"Problema nosso"* da busca do taxi dog (X6): *"Fornecedor cancelou"*, com o
# Pix inteiro de volta pelo pet shop, ou sem nada a pagar se o Pix não tinha sido confirmado.
TEMPLATE_PROBLEMA_NOSSO = {True: "PROBLEMA_NOSSO_PAGO", False: "PROBLEMA_NOSSO_SEM_PIX"}
TEMPLATE_PROBLEMA_NOSSO_INCLUSO = "PROBLEMA_NOSSO_PAGO_INCLUSO"
# G142 — o dono encerrou depois do dia um atendimento que o pet shop não fez.
TEMPLATE_NAO_ATENDEU = "PROBLEMA_NOSSO_NAO_ATENDEU"


@dataclasses.dataclass(frozen=True, slots=True)
class Devida:
    """Uma mensagem que já chegou no momento dela."""

    tipo: str
    template: str
    calculada: datetime.datetime  # o momento da régua ou do evento, antes da janela
    respeita_janela: bool
    # O pet, nas mensagens de um pet só (§1.1); `None` nas da reserva.
    agendamento: Agendamento | None = None
    # Só a M1: o texto pede o Pix, e o prazo dele já acabou (`docs/arch/modelagem-dados.md`
    # §3.7.3, decisão (2): nunca a chave Pix vencida).
    pix_vencido: bool = False
    # A faixa da trava (§15.2) — no *"motorista a caminho"*, a vez da chamada do pet.
    faixa: int = 0


@dataclasses.dataclass(frozen=True, slots=True)
class PorEvento:
    """O que um evento pede — `notificacoes.md` §10, o cabeçalho de cada template."""

    tipo: str
    por_pet: bool  # §1.1: só os eventos que acontecem com um pet
    respeita_janela: bool


# A chave é o status de destino da transição. O `CANCELADO` só conta com o motivo
# da falta de pagamento (o filtro de `_eventos_recentes`): o tutor que desiste antes
# do Pix (T-033) não recebe "o pet shop não recebeu o Pix". O `AGENDADO` só nasce de
# `AGUARDANDO_PAGAMENTO` (§3.7.2): é o *"Recebi o Pix"*.
POR_EVENTO = {
    StatusAgendamento.AGENDADO: PorEvento(TipoMensagem.PIX_CONFIRMADO, por_pet=False, respeita_janela=True),
    StatusAgendamento.CANCELADO: PorEvento(TipoMensagem.FALTA_PAGAMENTO, por_pet=False, respeita_janela=False),
    StatusAgendamento.EXPIRADO: PorEvento(TipoMensagem.FALTA_PAGAMENTO, por_pet=False, respeita_janela=False),
    StatusAgendamento.CONCLUIDO: PorEvento(TipoMensagem.CONCLUIDO, por_pet=True, respeita_janela=True),
    StatusAgendamento.NAO_COMPARECEU: PorEvento(TipoMensagem.NAO_COMPARECEU, por_pet=True, respeita_janela=True),
}

# Os status de quem passou pelo *"Recebi o Pix"* e não saiu da agenda (§3.7.2).
_PIX_CONFIRMADO = (
    StatusAgendamento.AGENDADO,
    StatusAgendamento.EM_ANDAMENTO,
    StatusAgendamento.CONCLUIDO,
    StatusAgendamento.NAO_COMPARECEU,
)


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


def regua_da_reserva(reserva, agendados, momento, *, faixa=0, desde=None):
    """M2, M3 e M4 da reserva cujo momento calculado já chegou (`<= momento`),
    com o template escolhido pelo estado ATUAL da confirmação. `agendados` são os
    agendamentos `AGENDADO` dela (Pix confirmado); o início é o do primeiro pet.

    T-033 — depois de remarcar, a régua **recomeça para o horário novo**: `faixa` é
    o número da remarcação (a trava do §15.2 deixa a M2 do horário velho e a do
    novo coexistirem), e a proximidade (§2.2) conta de `desde`, o momento da
    remarcação, e não da criação da reserva."""
    inicio = min(a.inicio for a in agendados)
    confirmada = _confirmada(agendados)
    devidas = []

    def criada_a_tempo(momento_da_mensagem):
        if desde is None:
            return _criada_a_tempo(reserva, momento_da_mensagem)
        return desde <= momento_da_mensagem - datetime.timedelta(minutes=parametro("REGUA_PROXIMIDADE_MINUTOS"))

    m2 = inicio - datetime.timedelta(hours=parametro("REGUA_M2_HORAS_ANTES"))
    teve_m2 = criada_a_tempo(m2)
    if teve_m2 and m2 <= momento:
        devidas.append(Devida(TipoMensagem.M2, "M2", m2, True, faixa=faixa))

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
        and criada_a_tempo(m3)
        and (not confirmada or tarde)
        and decide_m3 <= momento
    ):
        devidas.append(Devida(TipoMensagem.M3, "M3", m3, True, faixa=faixa))

    # M4 ramificada (§2.1): lembrete logístico para quem confirmou, confirmação
    # de verdade para quem não respondeu.
    if criada_a_tempo(m4) and m4 <= momento:
        devidas.append(
            Devida(TipoMensagem.M4, "M4A" if confirmada else "M4B", m4, True, faixa=faixa)
        )
    return devidas


def _linha(reserva_id, devida, inicio, momento):
    """Decide o destino de uma mensagem devida: simulada, ou suprimida com motivo.
    `inicio` é o do atendimento, para a regra 4 da janela (§3) — `None` na mensagem
    que não é lembrete antes dele (a conclusão, a ausência, o *"sua vez"*...)."""
    real = (
        deslizar_para_janela(devida.calculada)
        if devida.respeita_janela
        else devida.calculada
    )
    base = {
        "reserva_id": reserva_id,
        "agendamento": devida.agendamento,
        "tipo": devida.tipo,
        "template": devida.template,
        "faixa": devida.faixa,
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
    if devida.pix_vencido:
        # A M1 pede o Pix até o prazo congelado; o atraso máximo é maior que ele,
        # então o PASSOU_DO_MOMENTO acima não basta.
        return MensagemEnviada(
            **base,
            status_entrega=StatusEntrega.SUPRIMIDA,
            motivo_supressao=MotivoSupressao.PRAZO_DO_PIX,
        )
    return MensagemEnviada(
        **base, status_entrega=StatusEntrega.SIMULADA, enviada_em=momento
    )


def varrer(momento=None):
    """Uma passada: a régua e as mensagens por evento. Devolve as linhas que esta
    passada TENTOU gravar — a que conflitou com uma varredura concorrente volta na
    lista, sem pk.

    Grava com `ON CONFLICT DO NOTHING` (`ignore_conflicts`), então a linha que
    outra varredura já gravou — nesta passada ou numa concorrente — não duplica nem
    levanta erro. A reserva ou o evento que estoura vai ao log com o id da reserva
    e não segura os outros; gravado o resto, a passada levanta (§4.23)."""
    momento = momento or agora()
    falhas = []
    novas = (
        _linhas_da_regua(momento, falhas)
        + _linhas_por_evento(momento, falhas)
        + _linhas_do_endereco_novo(momento, falhas)
    )
    gravadas = MensagemEnviada.objects.bulk_create(novas, ignore_conflicts=True) if novas else []
    if falhas:
        raise RuntimeError(
            f"Motor de notificações: {len(set(falhas))} reserva(s) falharam: {sorted(set(falhas), key=str)}."
        )
    return gravadas


def _linhas_da_regua(momento, falhas):
    """M1 a M4 (T-022): as reservas com atendimento ainda por vir. Uma reserva que
    estoura entra em `falhas` e não segura as outras."""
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
            | Q(criado_em__gte=momento - RECUPERACAO)
        )
        .distinct()
    )
    reservas = reservas.prefetch_related(ja_gravadas, vivos).annotate(
        # A mesma contagem da consulta de atraso (§15.2): a faixa é o número do horário.
        remarcacoes=contagem_de_remarcacoes(OuterRef("pk")),
        remarcada_em=Subquery(_ultima_remarcacao_da_reserva()),
        # T-035 — a reserva que nasceu levando o Pix de uma fechada não pede Pix.
        pix_herdado=Exists(ReservaFechada.objects.filter(reserva_nova=OuterRef("pk"))),
    )

    novas = []
    for reserva in reservas:
        try:
            novas += _regua_da_passada(reserva, momento)
        except Exception:
            logger.exception("Motor de notificações: a régua da reserva %s falhou.", reserva.pk)
            falhas.append(reserva.pk)
    return novas


def _ultima_remarcacao_da_reserva():
    return (
        AgendamentoEvento.objects.filter(agendamento__reserva=OuterRef("pk"), tipo=TipoEvento.REAGENDADO)
        .order_by()
        .values("agendamento__reserva")
        .annotate(ultima=Max("criado_em"))
        .values("ultima")
    )


def _regua_da_passada(reserva, momento):
    gravadas = {(m.tipo, m.faixa) for m in reserva.mensagens.all()}
    faixa = getattr(reserva, "remarcacoes", 0) or 0
    desde = getattr(reserva, "remarcada_em", None) if faixa else None
    # A M1 olha a reserva toda; a régua, só os pets com o Pix confirmado — e o
    # "início do atendimento" da janela (§3, regra 4) é o mesmo que a régua usou.
    # A borda do prazo do Pix é a das ações do dono (`pix_no_prazo`).
    pix_vencido = not pix_no_prazo(reserva, momento)
    m1 = Devida(TipoMensagem.M1, "M1", reserva.criado_em, False, pix_vencido=pix_vencido)
    if not reserva.vivos:
        if getattr(reserva, "pix_herdado", False):
            return []  # T-035: nunca pediu Pix — não há M1 a registrar como não enviada
        # Saiu da agenda (§15.1). Se o Pix venceu antes de a M1 ter linha — worker
        # parado mais que o prazo —, o não-envio fica escrito (§4.23); a M1 não
        # respeita a janela, então não há início a comparar.
        linha = _linha(reserva.pk, m1, None, momento) if pix_vencido and (TipoMensagem.M1, 0) not in gravadas else None
        return [linha] if linha is not None else []
    # T-035 — a reserva que levou o Pix da fechada não recebe a M1 (que pede o Pix):
    # a confirmação dela é o *"Remarcado"* do evento `CRIADO` (`_remarcado_com_o_pix`).
    devidas = [] if getattr(reserva, "pix_herdado", False) else [(m1, reserva.vivos[0].inicio)]
    agendados = [a for a in reserva.vivos if a.status == StatusAgendamento.AGENDADO]
    if agendados:
        inicio = min(a.inicio for a in agendados)
        devidas += [(d, inicio) for d in regua_da_reserva(reserva, agendados, momento, faixa=faixa, desde=desde)]
    linhas = []
    for devida, inicio in devidas:
        if (devida.tipo, devida.faixa) in gravadas:
            continue
        linha = _linha(reserva.pk, devida, inicio, momento)
        if linha is not None:
            linhas.append(linha)
    return linhas


# ─── as mensagens por evento (§10, T-088) ───


def _linhas_por_evento(momento, falhas):
    """As mensagens que nascem de um evento, lidas das transições dos últimos
    `RECUPERACAO`: o momento da mensagem é o do evento, e a janela, o atraso máximo
    e a trava do banco são os mesmos da régua. Um evento que estoura entra em
    `falhas` com o id da reserva dele e não segura os outros."""
    filas = {}  # (van_id, dia) → a fila da van: uma consulta por van na passada
    linhas = []
    for evento in _eventos_recentes(momento):
        try:
            linhas += _linhas_do_evento(evento, momento, filas)
        except Exception:
            reserva_id = evento.agendamento.reserva_id
            logger.exception(
                "Motor de notificações: o evento %s da reserva %s falhou.", evento.pk, reserva_id
            )
            falhas.append(reserva_id)
    return _ainda_nao_gravadas(linhas)


def _eventos_recentes(momento, desde=None):
    """As transições que pedem mensagem (`POR_EVENTO`), da mais antiga para a mais
    nova — a primeira de cada reserva dá o momento da mensagem da reserva. Sem
    `desde`, a janela é a da varredura (`RECUPERACAO`).

    ⚠️ Plataforma inteira, sem `.para(membro)`, de propósito: quem chama é o worker,
    não um membro de empresa (§16.1 vale para tela de fornecedor)."""
    return (
        AgendamentoEvento.objects.filter(
            tipo__in=(TipoEvento.TRANSICAO, TipoEvento.PASSO_TAXI_DOG, TipoEvento.REAGENDADO, TipoEvento.CRIADO),
            criado_em__gt=desde or momento - RECUPERACAO,
            criado_em__lte=momento,
        )
        .filter(
            Q(
                tipo=TipoEvento.TRANSICAO,
                para_status__in=(
                    StatusAgendamento.AGENDADO,
                    StatusAgendamento.EXPIRADO,
                    StatusAgendamento.CONCLUIDO,
                    StatusAgendamento.NAO_COMPARECEU,
                ),
            )
            | Q(para_status=StatusAgendamento.CANCELADO, dados__motivo=MOTIVO_FALTA_DE_PAGAMENTO)
            | Q(para_status=StatusAgendamento.CANCELADO, dados__has_key="fechamento")
            | Q(para_status=StatusAgendamento.CANCELADO, dados__desfecho=DESFECHO_PROBLEMA_NOSSO)
            | Q(para_status=StatusAgendamento.CANCELADO, dados__desfecho=DESFECHO_NAO_ATENDEU)
            | Q(tipo=TipoEvento.CRIADO, dados__has_key="pix_herdado_de")
            | Q(tipo=TipoEvento.PASSO_TAXI_DOG, dados__passo=PASSO_A_CAMINHO)
            | Q(tipo=TipoEvento.PASSO_TAXI_DOG, dados__passo__in=list(FAIXA_DA_BUSCA))
            | Q(tipo=TipoEvento.REAGENDADO)
        )
        .select_related("agendamento__reserva")
        .prefetch_related("agendamento__reserva__agendamentos")
        .order_by("criado_em", "id")
    )


def _linhas_do_evento(evento, momento, filas, *, chama_o_proximo=True):
    """A mensagem do evento e, na conclusão de um pet da van, o *"sua vez"* do
    seguinte (§6.1) — que depende da fila daquela hora: `chama_o_proximo=False` é de
    quem relê um evento antigo (G120). Ainda sem conferir o que já está no log."""
    if evento.tipo == TipoEvento.PASSO_TAXI_DOG:
        produtor = _busca_nao_realizada if evento.dados.get("passo") in FAIXA_DA_BUSCA else _chamada_do_taxi
        return [linha for linha in [produtor(evento, momento)] if linha is not None]
    if evento.tipo == TipoEvento.REAGENDADO:
        return [linha for linha in [_remarcado(evento, momento)] if linha is not None]
    if evento.tipo == TipoEvento.CRIADO:
        return [linha for linha in [_remarcado_com_o_pix(evento, momento)] if linha is not None]
    if "fechamento" in (evento.dados or {}):
        return [_fechou_o_dia(evento, momento)]
    if (evento.dados or {}).get("desfecho") == DESFECHO_PROBLEMA_NOSSO:
        return [_problema_nosso(evento, momento)]
    if (evento.dados or {}).get("desfecho") == DESFECHO_NAO_ATENDEU:
        # G142 — de um pet: cada um se encerra sozinho, e a trava da reserva perderia o
        # segundo. Respeita a janela: o dia já passou, ninguém está esperando.
        devida = Devida(
            TipoMensagem.PROBLEMA_NOSSO, TEMPLATE_NAO_ATENDEU, evento.criado_em, True, agendamento=evento.agendamento
        )
        return [linha for linha in [_linha(evento.agendamento.reserva_id, devida, None, momento)] if linha is not None]
    agendamento = evento.agendamento
    reserva = agendamento.reserva
    regra = POR_EVENTO[evento.para_status]
    inicio = None
    if regra.tipo == TipoMensagem.PIX_CONFIRMADO:
        # §3, regra 4: é informação antes do atendimento — o deslize da janela que
        # passa do início não envia. O início é o dos pets que passaram pelo Pix e
        # não foram cancelados depois; sem nenhum (o tutor desistiu), a mensagem não
        # tem mais o que dizer e não é selecionada (§15.1). O pet que já está no
        # banho continua contando: a linha sai SUPRIMIDA, nunca some.
        pagos = [a.inicio for a in reserva.agendamentos.all() if a.status in _PIX_CONFIRMADO]
        if not pagos:
            return []
        inicio = min(pagos)
    template = regra.tipo
    if regra.tipo == TipoMensagem.CONCLUIDO and reserva.taxi_dog_vale:
        template = TEMPLATE_CONCLUIDO_TAXI_DOG
    if regra.tipo == TipoMensagem.CONCLUIDO and ENCERRADO_DEPOIS in (evento.dados or {}):
        # G142 — *"Foi atendido"* dito depois do dia: o *"está pronto"* já não vale, e a
        # van não chama ninguém. O não-envio fica escrito (§4.23).
        return [
            MensagemEnviada(
                reserva_id=reserva.pk,
                agendamento=agendamento,
                tipo=regra.tipo,
                template=template,
                status_entrega=StatusEntrega.SUPRIMIDA,
                motivo_supressao=MotivoSupressao.PASSOU_DO_MOMENTO,
            )
        ]
    devida = Devida(
        regra.tipo,
        template,
        evento.criado_em,
        regra.respeita_janela,
        agendamento=agendamento if regra.por_pet else None,
    )
    linhas = [_linha(reserva.pk, devida, inicio, momento)]
    if chama_o_proximo and evento.para_status == StatusAgendamento.CONCLUIDO and agendamento.van_id is not None:
        linhas.append(_chamada_da_fila(evento, momento, filas))
    return [linha for linha in linhas if linha is not None]


def _chamada_da_fila(evento, momento, filas):
    """*"Móvel — sua vez"* (§6.1): *"Pet 1 conclui → chamada do Pet 2"*. De um pet
    (§1.1), e operacional — não espera a janela (§15.3). Quem é chamado decide
    `chamado_pela_conclusao`, a mesma regra da folha *"Concluir e chamar o
    {próximo}"*."""
    agendamento = evento.agendamento
    chave = (agendamento.van_id, dia_do_atendimento(agendamento))
    if chave not in filas:
        filas[chave] = fila_da_van(*chave)
    chamado = chamado_pela_conclusao(filas[chave], agendamento)
    if chamado is None:
        return None
    devida = Devida(
        TipoMensagem.CHAMADA_FILA,
        TipoMensagem.CHAMADA_FILA,
        evento.criado_em,
        False,
        agendamento=chamado,
    )
    return _linha(chamado.reserva_id, devida, None, momento)


def _chamada_do_taxi(evento, momento):
    """*"Taxi dog — motorista a caminho"* (§10): o *"desça com o {pet}"* que o
    toque *"A caminho"* do motorista dispara (`notificacoes.md` §5.1). **Só os pets
    da viagem** (§5.2): o evento é de um pet de uma parada, nunca do endereço. De
    um pet (§1.1, como a chamada da fila) e operacional — não espera a janela
    (§15.3). A faixa é a vez da chamada (a ida, a volta, a nova tentativa), e o
    *"chega em cerca de 10 minutos"* é a mensagem que o diz, não esta linha."""
    agendamento = evento.agendamento
    if agendamento.status in STATUS_FORA_DA_VIAGEM:
        # §15.1 — o estado ATUAL decide: o pet cancelado entre o toque e a varredura
        # não é chamado para descer.
        return None
    devida = Devida(
        TipoMensagem.CHAMADA_TAXI,
        TEMPLATE_CHAMADA_TAXI[evento.dados.get("sentido", "IDA")],
        evento.criado_em,
        False,
        agendamento=agendamento,
        faixa=int(evento.dados.get("vez", 1)),
    )
    return _linha(agendamento.reserva_id, devida, None, momento)


def _busca_nao_realizada(evento, momento):
    """*"Busca não realizada — o tutor não desceu"* (§10, G63): da RESERVA (§1.1 —
    cada pet do grupo tem o seu evento, e fica a linha do primeiro), operacional —
    **não** respeita a janela (§3). Sai quando o pet shop marca a busca (faixa 1) e
    quando diz que não consegue voltar (faixa 2). O estado ATUAL decide (§15.1): a
    reserva cujo pet já saiu da agenda não recebe opção nenhuma."""
    agendamento = evento.agendamento
    if agendamento.status != StatusAgendamento.AGENDADO:
        return None
    reserva = agendamento.reserva
    faixa = FAIXA_DA_BUSCA[evento.dados["passo"]]
    devida = Devida(
        TipoMensagem.BUSCA_NAO_FEITA,
        TEMPLATE_BUSCA[(faixa, not reserva.taxi_dog_valor_centavos)],
        evento.criado_em,
        False,
        faixa=faixa,
    )
    return _linha(reserva.pk, devida, None, momento)


def _remarcado(evento, momento):
    """*"Remarcado"* (T-033, G125 (a) — decisão da Thábata, 13/12/2026): a
    confirmação do horário novo, uma por remarcação da reserva (§1.1: os pets
    movidos juntos são uma mensagem só). A faixa é o número desta remarcação na
    reserva, na ordem em que aconteceram. Respeita a janela e, como todo aviso antes
    do atendimento, não sai depois do início novo (§3, regra 4). O estado ATUAL
    decide (§15.1): a reserva que já não tem pet ativo não recebe."""
    reserva = evento.agendamento.reserva
    ativos = [a for a in reserva.agendamentos.all() if a.status in (StatusAgendamento.AGENDADO, StatusAgendamento.EM_ANDAMENTO)]
    if not ativos:
        return None
    # Uma consulta por evento REAGENDADO recente — poucos por passada no piloto.
    primeira = {}
    for chave, criado_em, pk in (
        AgendamentoEvento.objects.filter(agendamento__reserva=reserva, tipo=TipoEvento.REAGENDADO)
        .order_by("criado_em", "pk")
        .values_list("dados__remarcacao", "criado_em", "pk")
    ):
        primeira.setdefault(chave, (criado_em, pk))
    ordem = sorted(primeira, key=primeira.get)
    chave = evento.dados.get("remarcacao")
    if chave not in ordem:
        logger.warning("REAGENDADO %s sem dados.remarcacao — sem confirmação.", evento.pk)
        return None
    faixa = ordem.index(chave) + 1
    if faixa < len(ordem):
        # Já houve outra remarcação depois desta: só a última confirma — duas
        # mensagens seguidas (as duas deslizadas para as 7h) falariam do mesmo horário.
        return None
    devida = Devida(TipoMensagem.REMARCADO, "REMARCADO", evento.criado_em, True, faixa=faixa)
    return _linha(reserva.pk, devida, min(a.inicio for a in ativos), momento)


def _fechou_o_dia(evento, momento):
    """*"O {pet shop} precisou cancelar"* (T-035, `notificacoes.md` §10): da reserva
    (§1.1 — os pets cancelados juntos são uma mensagem, a do primeiro evento),
    operacional — **não** respeita a janela, como o *"Fornecedor cancelou"* (§3). O
    texto depende de o Pix já ter sido confirmado, e a fonte é a mesma da devolução:
    `ReservaFechada.pago`, gravada na transação do fechamento."""
    reserva_id = evento.agendamento.reserva_id
    pago = (
        ReservaFechada.objects.filter(reserva_id=reserva_id, fechamento__uuid=evento.dados["fechamento"])
        .values_list("pago", flat=True)
        .first()
    )
    if pago is None:
        logger.warning("Fechamento sem ReservaFechada (evento %s) — o texto sai pelo de_status.", evento.pk)
        pago = evento.de_status == StatusAgendamento.AGENDADO
    devida = Devida(TipoMensagem.FECHOU_O_DIA, TEMPLATE_FECHOU_O_DIA[pago], evento.criado_em, False)
    return _linha(reserva_id, devida, None, momento)


def _problema_nosso(evento, momento):
    """*"Fornecedor cancelou"* (T-096, X6): da reserva (§1.1 — os pets cancelados no
    mesmo toque são uma mensagem, a do primeiro evento; a trava da faixa segura as
    outras), operacional — **não** respeita a janela: o tutor pode estar esperando o
    motorista na porta. O texto depende de o Pix já ter sido confirmado, lido do
    próprio evento (`de_status`), como a devolução."""
    pago = evento.de_status == StatusAgendamento.AGENDADO
    template = TEMPLATE_PROBLEMA_NOSSO[pago]
    if pago and evento.agendamento.reserva.taxi_dog_valor_centavos == 0:
        # Taxi dog "Incluso": o texto não fala em devolver taxi dog (como o `BUSCA_NAO_FEITA`).
        template = TEMPLATE_PROBLEMA_NOSSO_INCLUSO
    devida = Devida(TipoMensagem.PROBLEMA_NOSSO, template, evento.criado_em, False)
    return _linha(evento.agendamento.reserva_id, devida, None, momento)


def _remarcado_com_o_pix(evento, momento):
    """A reserva nova que levou o Pix da fechada (T-035): a confirmação do horário
    novo é o *"Remarcado"* (faixa 0 — a reserva ainda não foi remarcada), no lugar da
    M1 que pediria o Pix. Respeita a janela e não sai depois do início (§3, regra 4).
    O estado ATUAL decide (§15.1): remarcada de novo antes desta sair, a confirmação
    é a do `REAGENDADO` (faixa 1 em diante) — uma só, a do horário que vale."""
    reserva = evento.agendamento.reserva
    ativos = [a for a in reserva.agendamentos.all() if a.status in (StatusAgendamento.AGENDADO, StatusAgendamento.EM_ANDAMENTO)]
    if not ativos:
        return None
    if AgendamentoEvento.objects.filter(agendamento__reserva=reserva, tipo=TipoEvento.REAGENDADO).exists():
        return None
    devida = Devida(TipoMensagem.REMARCADO, "REMARCADO", evento.criado_em, True, faixa=0)
    return _linha(reserva.pk, devida, min(a.inicio for a in ativos), momento)


def _linhas_do_endereco_novo(momento, falhas):
    """*"Endereço novo da loja"* (T-076, `notificacoes.md` §10; `docs/arch/telas.md`
    §17.11.19 item 17): **uma por reserva futura** do pet shop, quando a dona aprova o
    endereço novo. O evento é a aprovação no histórico (`AcaoAdministrativa`, gravada
    na mesma transação que troca o endereço) — quem aprova não chama ninguém, como
    nas outras mensagens por evento.

    Só a última aprovação de endereço do pet shop avisa, e só as reservas criadas
    antes dela. "Futura" é a reserva com pet ainda na agenda (`AGUARDANDO_PAGAMENTO`, `AGENDADO`)
    e início depois da aprovação; o estado ATUAL decide (§15.1). Respeita a janela e,
    como todo aviso antes do atendimento, não sai depois do início (§3, regra 4). A
    faixa é a vez da aprovação de endereço do pet shop: a segunda mudança avisa de
    novo, a mesma aprovação nunca duas vezes (§15.2).

    ⚠️ Plataforma inteira, sem `.para(membro)`: quem chama é o worker (§16.1)."""
    Mudanca = AcaoAdministrativa.Mudanca
    aprovacoes = AcaoAdministrativa.objects.filter(
        acao=AcaoAdministrativa.Acao.APROVAR_MUDANCA,
        mudanca=Mudanca.ENDERECO,
        criado_em__gt=momento - RECUPERACAO,
        criado_em__lte=momento,
    ).order_by("criado_em", "id")
    linhas = []
    for aprovacao in aprovacoes:
        if AcaoAdministrativa.objects.filter(
            acao=AcaoAdministrativa.Acao.APROVAR_MUDANCA,
            mudanca=Mudanca.ENDERECO,
            fornecedor_id=aprovacao.fornecedor_id,
            id__gt=aprovacao.id,
            criado_em__lte=momento,
        ).exists():
            # Outra aprovação de endereço do mesmo pet shop veio depois: o aviso é o
            # dela, com o endereço que vale — duas aprovações seguidas (as duas
            # deslizadas para as 7h) nunca dão duas mensagens à mesma reserva.
            continue
        try:
            faixa = AcaoAdministrativa.objects.filter(
                acao=AcaoAdministrativa.Acao.APROVAR_MUDANCA,
                mudanca=Mudanca.ENDERECO,
                fornecedor_id=aprovacao.fornecedor_id,
                id__lte=aprovacao.id,
            ).count()
            reservas = (
                Agendamento.objects.filter(
                    reserva__fornecedor_id=aprovacao.fornecedor_id,
                    status__in=(StatusAgendamento.AGUARDANDO_PAGAMENTO, StatusAgendamento.AGENDADO),
                    inicio__gt=aprovacao.criado_em,
                    # Só quem reservou ANTES da aprovação: quem reservou depois já viu
                    # o endereço novo (a janela pode segurar o aviso até as 7h).
                    reserva__criado_em__lt=aprovacao.criado_em,
                )
                .values("reserva_id")
                .annotate(primeiro=Min("inicio"))
                .order_by("reserva_id")
            )
            devida = Devida(TipoMensagem.ENDERECO_NOVO, "ENDERECO_NOVO", aprovacao.criado_em, True, faixa=faixa)
            for linha in reservas:
                nova = _linha(linha["reserva_id"], devida, linha["primeiro"], momento)
                if nova is not None:
                    linhas.append(nova)
        except Exception:
            logger.exception(
                "Motor de notificações: o endereço novo aprovado (ação %s) falhou.", aprovacao.pk
            )
            falhas.append(f"endereço {aprovacao.fornecedor_id}")
    return _ainda_nao_gravadas(linhas)


def _ainda_nao_gravadas(linhas):
    """Tira o que já está no log, e a repetida na passada: os pets de uma reserva
    pedem a mesma mensagem da reserva (§1.1), e fica a do primeiro evento. A trava
    do banco seguraria as duas sozinha, mas a passada recalcularia a mensagem a
    cada minuto e a devolveria como nova."""
    if not linhas:
        return []
    ja = set(
        MensagemEnviada.objects.filter(
            reserva_id__in={linha.reserva_id for linha in linhas},
            tipo__in={linha.tipo for linha in linhas},
        ).values_list("reserva_id", "agendamento_id", "tipo", "faixa")
    )
    novas = []
    for linha in linhas:
        chave = (linha.reserva_id, linha.agendamento_id, linha.tipo, linha.faixa)
        if chave not in ja:
            ja.add(chave)
            novas.append(linha)
    return novas


def tarefa_de_varrer():
    """A porta do worker (`nucleo/worker.py`), a cada minuto — §10.4. Devolve
    quantas linhas a passada tentou gravar, para o registro de sucesso do django-q2."""
    return len(varrer())
