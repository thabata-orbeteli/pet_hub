"""O log do motor na tela da equipe — o bloco e a lista *"Mensagens simuladas"* do
painel (`docs/arch/telas.md` §17.11.18 · `painel-equipe.html` P1, P6, T5 · G120).

Só leitura. **Aqui não há `.para(membro)`, de propósito**: como os outros
blocos do painel, cruza todas as empresas, e a porta é o
`contas.acesso.exige_superusuario` da view. Tela de fornecedor não chama este módulo.
"""

import dataclasses
import datetime
import logging

from django.db.models import Count, Exists, Max, OuterRef, Prefetch, Q, Subquery

from agendamentos.models import Agendamento, Reserva, ReservaFechada, StatusAgendamento
from agendamentos.services.atendimento_em_aberto import ENCERRADO_DEPOIS
from agendamentos.services.remarcacao import contagem_de_remarcacoes
from nucleo.tempo import agora, hoje_parede, instante_local

from .models import MensagemEnviada, MotivoSupressao, StatusEntrega, TipoMensagem
from .services import (
    _PIX_CONFIRMADO,
    RECUPERACAO,
    _ainda_nao_gravadas,
    _eventos_recentes,
    _linhas_do_evento,
    _ultima_remarcacao_da_reserva,
    deslizar_para_janela,
    regua_da_reserva,
)

logger = logging.getLogger(__name__)

# Até onde para trás se procura a mensagem que ficou sem registro. Limite da
# consulta, como o `RECUPERACAO` do motor — não é regra de negócio (§4.12).
JANELA_SEM_REGISTRO = datetime.timedelta(days=7)

# O nome de cada mensagem na voz da equipe (P6) — sem o código do motor (M1, N13…).
# Tipo novo sem nome aqui aparece com o rótulo do próprio `TipoMensagem`.
NOMES = {
    TipoMensagem.M1: "Reserva criada",
    TipoMensagem.M2: "Confirmação 24h antes",
    TipoMensagem.M3: "Lembrete da manhã",
    TipoMensagem.M4: "Lembrete 4h antes",
    TipoMensagem.CHAMADA_FILA: "Pet Móvel: sua vez",
    TipoMensagem.CHAMADA_TAXI: "Taxi dog: motorista a caminho",
    TipoMensagem.DESLIZE_FILA: "Pet Móvel: a fila atrasou",
    TipoMensagem.PEDIDO_REMARCAR: "Pedido de remarcação",
    TipoMensagem.BUSCA_NAO_FEITA: "Taxi dog: busca não realizada",
    TipoMensagem.FECHOU_O_DIA: "Fechar o dia: o pet shop cancelou",
    TipoMensagem.PROBLEMA_NOSSO: "O pet shop cancelou por problema dele",
}

# As linhas do bloco (P1). O que não está em nenhuma cai em "Outras mensagens": o
# total do bloco é sempre o do log.
GRUPOS = (
    ("Reserva criada", (TipoMensagem.M1,)),
    ("Pix confirmado", (TipoMensagem.PIX_CONFIRMADO,)),
    ("Reserva cancelada", (TipoMensagem.FALTA_PAGAMENTO, TipoMensagem.FECHOU_O_DIA, TipoMensagem.PROBLEMA_NOSSO)),
    ("Lembretes", (TipoMensagem.M2, TipoMensagem.M3, TipoMensagem.M4)),
)

# Por que a mensagem não sairia, para quem lê a tela.
MOTIVOS = {
    MotivoSupressao.JANELA_DE_SILENCIO: "a janela de silêncio passou do atendimento",
    MotivoSupressao.PASSOU_DO_MOMENTO: "já tinha passado da hora",
    MotivoSupressao.PRAZO_DO_PIX: "o prazo do Pix já tinha acabado",
}


def nome_da_mensagem(tipo):
    return NOMES.get(tipo) or TipoMensagem(tipo).label


def tem_mensagens():
    return MensagemEnviada.objects.exists()


@dataclasses.dataclass(frozen=True, slots=True)
class MensagensDeHoje:
    grupos: list  # [(rótulo, n)] — só o que sairia
    nao_enviadas: int  # suprimidas, com motivo no log

    @property
    def total(self):
        return sum(n for _, n in self.grupos) + self.nao_enviadas


def mensagens_de_hoje():
    """O bloco (P1): o que o motor registrou hoje, dia de PAREDE (§4.3)."""
    dia = hoje_parede()
    por_tipo, nao_enviadas = {}, 0
    for tipo, status, n in (
        MensagemEnviada.objects.filter(
            criado_em__gte=instante_local(dia, datetime.time.min),
            criado_em__lt=instante_local(dia + datetime.timedelta(days=1), datetime.time.min),
        )
        .order_by()
        .values("tipo", "status_entrega")
        .annotate(n=Count("id"))
        .values_list("tipo", "status_entrega", "n")
    ):
        if status == StatusEntrega.SUPRIMIDA:
            nao_enviadas += n
        else:
            por_tipo[tipo] = por_tipo.get(tipo, 0) + n
    grupos = [(rotulo, sum(por_tipo.pop(tipo, 0) for tipo in tipos)) for rotulo, tipos in GRUPOS]
    return MensagensDeHoje(grupos=[*grupos, ("Outras mensagens", sum(por_tipo.values()))], nao_enviadas=nao_enviadas)


@dataclasses.dataclass(frozen=True, slots=True)
class LinhaDoLog:
    """Uma linha da lista (P6) — do log, ou a que falta nele."""

    reserva: Reserva
    agendamento: Agendamento | None  # o pet, na mensagem de um pet só
    tipo: str
    momento: datetime.datetime
    motivo: str = ""  # só na suprimida

    @property
    def nome(self):
        return nome_da_mensagem(self.tipo)

    @property
    def _agendamentos(self):
        return [self.agendamento] if self.agendamento else list(self.reserva.agendamentos.all())

    @property
    def inicio(self):
        return min((a.inicio for a in self._agendamentos), default=None)

    @property
    def pets(self):
        return [a.pet for a in self._agendamentos]


def _agendamentos_com_pet():
    return Agendamento.objects.select_related("pet").order_by("inicio", "id")


def log(reserva_uuid=None):
    """A lista (P6), a mais recente no topo; com `reserva_uuid`, a sequência inteira
    daquela reserva. QuerySet, para a view paginar; `linhas` a desenha."""
    mensagens = (
        MensagemEnviada.objects.select_related("reserva__cliente__user", "agendamento__pet")
        .prefetch_related(Prefetch("reserva__agendamentos", queryset=_agendamentos_com_pet()))
        .order_by("-criado_em", "-id")
    )
    return mensagens.filter(reserva__uuid=reserva_uuid) if reserva_uuid else mensagens


def linhas(mensagens):
    return [
        LinhaDoLog(
            reserva=m.reserva,
            agendamento=m.agendamento,
            tipo=m.tipo,
            momento=m.criado_em,
            motivo=MOTIVOS.get(m.motivo_supressao, m.get_motivo_supressao_display()) if m.motivo_supressao else "",
        )
        for m in mensagens
    ]


# ─── a mensagem que ficou sem linha nenhuma (A67, G127 (f)) ───


@dataclasses.dataclass(frozen=True, slots=True)
class SemRegistro:
    linhas: list  # de `LinhaDoLog`, a mais recente no topo
    nao_conferidas: int  # reservas em que a própria conta estourou: nunca um zero falso


def sem_registro(momento=None):
    """As mensagens devidas nos últimos 7 dias que a varredura já não alcança e que
    não têm linha nem de suprimida: o worker ficou parado mais que a antecedência.

    - **M2 a M4**: a varredura só olha atendimento por vir; começou, não há mais volta;
    - **M1**: reserva criada há mais de `RECUPERACAO`, ou já atendida;
    - **por evento**: o evento mais velho que `RECUPERACAO`.

    A conta é a do próprio motor, com o estado de AGORA. Onde só o estado da hora
    diria se a mensagem era devida (o *"sua vez"* e o atraso da fila, a consulta de
    atraso, o pedido de remarcação, o endereço novo), ela fica de fora, e a que a janela
    de silêncio seguraria também: a lista pode ter de menos, nunca uma mensagem que não
    sairia."""
    momento = momento or agora()
    falhas = set()
    faltam = _sem_registro_na_regua(momento, falhas) + _sem_registro_por_evento(momento, falhas)
    faltam.sort(key=lambda linha: (linha.momento, linha.reserva.pk), reverse=True)
    return SemRegistro(linhas=faltam, nao_conferidas=len(falhas))


def _sem_registro_na_regua(momento, falhas):
    desde = momento - JANELA_SEM_REGISTRO
    reservas = (
        Reserva.objects.annotate(
            ultimo_inicio=Max("agendamentos__inicio"),
        )
        .filter(Q(criado_em__gt=desde) | Q(ultimo_inicio__gt=desde, ultimo_inicio__lte=momento))
        .annotate(
            remarcacoes=contagem_de_remarcacoes(OuterRef("pk")),
            remarcada_em=Subquery(_ultima_remarcacao_da_reserva()),
            pix_herdado=Exists(ReservaFechada.objects.filter(reserva_nova=OuterRef("pk"))),
        )
        .select_related("cliente__user")
        .prefetch_related(
            Prefetch("agendamentos", queryset=_agendamentos_com_pet()),
            Prefetch("mensagens", queryset=MensagemEnviada.objects.filter(agendamento__isnull=True)),
        )
    )
    faltam = []
    for reserva in reservas:
        try:
            faltam += _faltam_da_reserva(reserva, momento, desde)
        except Exception:
            # O dado que derruba a conta não derruba a tela, e a tela diz quantas ficaram
            # de fora: a varredura já não olha estas reservas, então não há `Failure`.
            logger.warning("Mensagens sem registro: a régua da reserva %s falhou.", reserva.pk, exc_info=True)
            falhas.add(reserva.pk)
    return faltam


def _faltam_da_reserva(reserva, momento, desde):
    if reserva.ultimo_inicio is None:
        return []
    faltam = []
    gravadas = {(m.tipo, m.faixa) for m in reserva.mensagens.all()}
    comecou = reserva.ultimo_inicio <= momento
    if (
        reserva.criado_em > desde
        and (comecou or reserva.criado_em <= momento - RECUPERACAO)
        and not reserva.pix_herdado
        and (TipoMensagem.M1, 0) not in gravadas
    ):
        faltam.append(LinhaDoLog(reserva, None, TipoMensagem.M1, reserva.criado_em))
    pagos = [a for a in reserva.agendamentos.all() if a.status in _PIX_CONFIRMADO]
    if not comecou or not pagos:
        return faltam
    inicio = min(a.inicio for a in pagos)
    devidas = regua_da_reserva(
        reserva,
        pagos,
        momento,
        faixa=reserva.remarcacoes,
        desde=reserva.remarcada_em if reserva.remarcacoes else None,
    )
    return faltam + [
        LinhaDoLog(reserva, None, devida.tipo, devida.calculada)
        for devida in devidas
        # §3, regra 4: a que deslizaria para depois do início não sairia de todo jeito.
        if (devida.tipo, devida.faixa) not in gravadas and deslizar_para_janela(devida.calculada) < inicio
    ]


def _sem_registro_por_evento(momento, falhas):
    devidas = []
    momento_da = {}
    for evento in _eventos_recentes(momento - RECUPERACAO, desde=momento - JANELA_SEM_REGISTRO):
        if evento.para_status == StatusAgendamento.CONCLUIDO and ENCERRADO_DEPOIS in (evento.dados or {}):
            continue  # G142 — o *"está pronto"* dito depois do dia nunca sai
        try:
            linhas_do_evento = _linhas_do_evento(evento, momento, {}, chama_o_proximo=False)
        except Exception:
            logger.warning("Mensagens sem registro: o evento %s falhou.", evento.pk, exc_info=True)
            falhas.add(evento.agendamento.reserva_id)
            continue
        for linha in linhas_do_evento:
            if linha.motivo_supressao == MotivoSupressao.JANELA_DE_SILENCIO:
                continue  # não sairia de todo jeito, como na régua
            devidas.append(linha)
            momento_da.setdefault(id(linha), evento.criado_em)
    faltam = _ainda_nao_gravadas(devidas)
    reservas = (
        Reserva.objects.select_related("cliente__user")
        .prefetch_related(Prefetch("agendamentos", queryset=_agendamentos_com_pet()))
        .in_bulk({linha.reserva_id for linha in faltam})
    )
    # O agendamento já carregado com o pet, e não o do evento: sem consulta por linha.
    com_pet = {a.pk: a for reserva in reservas.values() for a in reserva.agendamentos.all()}
    return [
        LinhaDoLog(
            reservas[linha.reserva_id], com_pet.get(linha.agendamento_id), linha.tipo, momento_da[id(linha)]
        )
        for linha in faltam
    ]
