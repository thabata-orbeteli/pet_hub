"""O cartão *"Devolver pelo Pix"* e o *"Devolvi o Pix"* com valor — T-073
(`docs/arch/telas.md` §17.11.19 item 23a · `architecture.md` G143 · `agenda-do-dia.html`
V1–V8 · `cancelamentos.md` topo, §3, §4.3, §5.3).

**Um cartão só para todo Pix a devolver**, no topo da agenda, só do dono (§16.2: o
`OPERADOR` não vê valor, e para ele o cartão não existe). Cada linha é um fato:

| motivo | uma linha por | prazo, contado de | o valor preenchido |
|---|---|---|---|
| cancelamento | toque que cancelou (vários pets no mesmo toque, um valor só) | o cancelamento | a escada (`cancelamento`) |
| fechar o dia | reserva fechada (T-035) | o congelado no fechamento | o Pix inteiro da reserva |
| não comparecimento | pet declarado ausente | a declaração | o que não fica com o pet shop |
| contestação aceita | contestação aceita pelo admin | a decisão | o que o não comparecimento reteve |

**A linha não é tabela**: é lida do log (`AgendamentoEvento`), das contestações e das
reservas fechadas. Só o toque do dono grava (`DevolucaoPix`). A linha a devolver some só
com *"Devolvi o Pix"*: a vencida fica vermelha e não some sozinha (§4.23, V1). A
devolvida fica no fim do cartão até a meia-noite, como recibo do dia (V4).

**O valor é um campo**: vem com o que a escada calculou, e o dono corrige se devolveu
outro, de R$ 0,01 até **o que resta do Pix** — o total menos o que já foi devolvido dele
(V8). O movimentado desconta o valor digitado. Acima do resto, o serviço recusa; e o
trigger da migration 0027 recusa no banco.

**O Pix é o da raiz**: a reserva nova que levou o Pix de uma fechada (T-035) devolve do
Pix da original (`ReservaFechada.reserva_nova`, a mesma cadeia do movimentado).

**Os toques que cancelaram** se agrupam por `dados["toque"]` (`eventos.novo_toque`), que
toda porta que cancela vários pets de uma vez grava: o tutor, o pedido de remarcação,
a busca do taxi dog e o pet que faleceu. Evento sem a chave (de outra porta, ou anterior
à T-073) é uma linha sozinho.

Ordem de lock: `ReservaFechada` (só no fechamento) → `Reserva` que recebeu o Pix — a
mesma que o trigger usa (ele trava a reserva depois do INSERT).
"""

import dataclasses
import datetime
import decimal
import logging
from collections import defaultdict

from django.db import IntegrityError, transaction
from django.db.models import Exists, OuterRef, Q

from agendamentos.models import (
    Agendamento,
    AgendamentoEvento,
    ContestacaoNaoComparecimento,
    DevolucaoPix,
    MotivoDevolucao,
    Origem,
    Reserva,
    ReservaFechada,
    StatusAgendamento,
    TipoEvento,
)
from agendamentos.services import fechamento as servico_fechamento
from agendamentos.services.atendimento_em_aberto import DESFECHO_NAO_ATENDEU
from agendamentos.services.busca_nao_realizada import DESFECHO_PROBLEMA_NOSSO, DESFECHO_REMARCOU_COM_TAXI_DOG
from agendamentos.services.cancelamento import MOTIVO_RECUSA_POR_ATRASO, percentual_do_evento
from agendamentos.services.contestacao import valores_do_nao_comparecimento
from agendamentos.services.pet_que_faleceu import MOTIVO_PET_FALECEU
from agendamentos.services.pix_do_fornecedor import SoODono
from contas.models import Membro
from nucleo.parametros import parametro
from nucleo.tempo import agora, hoje_parede, instante_local

logger = logging.getLogger(__name__)

MENSAGEM_DIGITE = "Digite o valor que você devolveu."
MENSAGEM_NADA_A_DEVOLVER = "Não há valor a devolver nesta linha."
MENSAGEM_TENTE_DE_NOVO = "A devolução deste Pix acabou de mudar. Confira o valor de novo."

# O que o rótulo da conta diz, pelo motivo (V2, V7, V8).
ROTULO_DA_CONTA = {
    MotivoDevolucao.CANCELAMENTO: "Pelo cancelamento",
    MotivoDevolucao.FECHAMENTO: "Pelo cancelamento",
    MotivoDevolucao.NAO_COMPARECIMENTO: "Pelo não comparecimento",
    MotivoDevolucao.CONTESTACAO_ACEITA: "Pela contestação aceita",
}
# O "Já devolvido · {motivo}" da conta (V8).
MOTIVO_CURTO = {
    MotivoDevolucao.CANCELAMENTO: "cancelou",
    MotivoDevolucao.FECHAMENTO: "você fechou o dia",
    MotivoDevolucao.NAO_COMPARECIMENTO: "não compareceu",
    MotivoDevolucao.CONTESTACAO_ACEITA: "contestação aceita",
}


class DevolucaoInvalida(Exception):
    """A mensagem vai para a tela como está (V3)."""


@dataclasses.dataclass(frozen=True, slots=True)
class JaDevolvido:
    motivo: str
    valor_centavos: int

    @property
    def rotulo(self):
        return MOTIVO_CURTO[self.motivo]


@dataclasses.dataclass(slots=True)
class Linha:
    """Uma linha do cartão. `chave` é o uuid do fato (evento, reserva fechada ou
    contestação) — é ele que vai na URL do *"Devolvi o Pix"*."""

    motivo: str
    chave: object
    reserva: Reserva
    pix_de_id: int
    pets: list
    servicos: str
    inicio: datetime.datetime
    prazo: datetime.datetime
    # A conta da linha: "do Pix de R$ {total}, fica com você R$ {retido}".
    total_centavos: int
    retido_centavos: int
    texto: str
    # O que fica com o pet shop, em poucas palavras, na conta da confirmação (V2).
    retido_por: str = ""
    # O Pix da raiz, o que já foi devolvido dele (das OUTRAS linhas) e o valor da escada.
    pix_centavos: int = 0
    ja_devolvido: list = dataclasses.field(default_factory=list)
    calculado_centavos: int = 0
    devolucao: DevolucaoPix | None = None

    @property
    def tutor(self):
        return self.reserva.cliente.user.primeiro_nome_de_exibicao()

    @property
    def telefone(self):
        return self.reserva.cliente.telefone

    @property
    def ja_devolvido_centavos(self):
        return sum(j.valor_centavos for j in self.ja_devolvido)

    @property
    def restante_centavos(self):
        """O teto do campo: o Pix menos o que já foi devolvido dele."""
        return self.pix_centavos - self.ja_devolvido_centavos

    @property
    def resta_parte(self):
        """O campo vai até "o que resta do Pix", não "o total do Pix" (V8)."""
        return self.ja_devolvido_centavos > 0

    @property
    def vencida(self):
        return self.devolucao is None and agora() > self.prazo

    @property
    def rotulo_da_conta(self):
        return ROTULO_DA_CONTA[self.motivo]

    @property
    def valor_inicial(self):
        """O campo, preenchido com a escada: `60,00`."""
        return f"{self.calculado_centavos // 100},{self.calculado_centavos % 100:02d}"

    @property
    def id_html(self):
        return f"devolvi-{self.motivo.lower()}-{self.chave}"


@dataclasses.dataclass(frozen=True, slots=True)
class Cartao:
    pendentes: list
    devolvidas: list

    def __bool__(self):
        return bool(self.pendentes or self.devolvidas)


# ─── A conta ───


def _retido(valor, percentual):
    """Arredonda para baixo — o centavo ímpar fica com o tutor —, como a escada e o
    não comparecimento."""
    return valor * percentual // 100


def _texto_do_cancelamento(eventos, total, retido):
    dados = [e.dados or {} for e in eventos]
    if any(d.get("desfecho") == DESFECHO_REMARCOU_COM_TAXI_DOG for d in dados):
        return "remarcou com taxi dog", f"Remarcou com taxi dog: do Pix de {_reais(total)}, fica com você {_reais(retido)}."
    if any(d.get("desfecho") == DESFECHO_PROBLEMA_NOSSO for d in dados):
        return "", f"Você cancelou a busca do taxi dog (problema nosso): {_reais(total)} voltam inteiros."
    if any(d.get("desfecho") == DESFECHO_NAO_ATENDEU for d in dados):
        return "", f"Você não atendeu: o Pix de {_reais(total)} volta inteiro."
    if any(d.get("motivo") == MOTIVO_RECUSA_POR_ATRASO for d in dados):
        return "", f"Cancelou pelo atraso: o Pix de {_reais(total)} volta inteiro."
    if retido:
        horas = parametro("CANCELAMENTO_SEM_CUSTO_HORAS")
        return (
            f"cancelou com menos de {horas} h",
            f"Cancelou com menos de {horas} h: do Pix de {_reais(total)}, fica com você {_reais(retido)}.",
        )
    if any(d.get("motivo") == MOTIVO_PET_FALECEU for d in dados) or any(e.origem != Origem.CLIENTE for e in eventos):
        return "", f"Cancelou sem custo: o Pix de {_reais(total)} volta inteiro."
    horas = parametro("CANCELAMENTO_SEM_CUSTO_HORAS")
    return "", f"Cancelou com mais de {horas} h: o Pix de {_reais(total)} volta inteiro."


def _reais(centavos):
    from nucleo.templatetags.apresentacao import reais

    return reais(centavos)


def servicos_da_linha(agendamentos, reserva):
    """`Banho · Tosa · taxi dog` — os serviços dos pets da linha, sem repetir."""
    nomes = []
    for agendamento in agendamentos:
        for item in agendamento.itens.all():
            if item.nome not in nomes:
                nomes.append(item.nome)
    if reserva.taxi_dog:
        nomes.append("taxi dog")
    return " · ".join(nomes)


# ─── As linhas, por motivo ───


def _de_hoje():
    return instante_local(hoje_parede(), datetime.time())


def _pendente_ou_de_hoje(campo="devolucao_pix"):
    """O fato sem devolução, ou com a devolução registrada hoje (o recibo do dia)."""
    return Q(**{f"{campo}__isnull": True}) | Q(**{f"{campo}__criado_em__gte": _de_hoje()})


def _eventos_de_cancelamento(reservas):
    """Os cancelamentos depois do Pix (de `AGENDADO`) das reservas, menos os do
    *"Fechar o dia"* (a linha dele é a da `ReservaFechada`)."""
    return (
        AgendamentoEvento.objects.filter(
            agendamento__reserva__in=reservas,
            tipo=TipoEvento.TRANSICAO,
            de_status=StatusAgendamento.AGENDADO,
            para_status=StatusAgendamento.CANCELADO,
        )
        .exclude(dados__has_key="fechamento")
        .select_related("agendamento__pet", "agendamento__reserva__cliente__user")
        .prefetch_related("agendamento__itens")
        .order_by("criado_em", "id")
    )


def _grupos(eventos):
    """`[[eventos de um toque]]`, na ordem do primeiro evento de cada um."""
    grupos = {}
    for evento in eventos:
        toque = (evento.dados or {}).get("toque")
        chave = (evento.agendamento.reserva_id, toque) if toque is not None else ("evento", evento.pk)
        grupos.setdefault(chave, []).append(evento)
    return list(grupos.values())


def destinos_do_taxi_dog(reserva_ids):
    """`{reserva_id: (evento, percentual)}` — a linha que leva o taxi dog (P6,
    `cancelamentos.md` §3, `multiplos-pets.md` §3.5.1): ele sai com o último pet que
    deixou de ir, cancelado **ou ausente**, com o mesmo percentual dele.

    - o evento que o cancelamento já marcou (`dados.taxi_dog_retencao_percentual`,
      T-033) decide;
    - sem a marca, só quando nenhum pet da reserva ainda vai ou foi atendido: o
      último a sair, pelo percentual dele (a declaração congelada, a escada, ou 100%
      no *"Remarca com taxi dog"* — o taxi dog fica com o pet shop, §4.4);
    - fechada pelo *"Fechar o dia"*: o taxi dog está no Pix inteiro da reserva fechada,
      e nenhuma outra linha o leva.
    """
    reservas = Reserva.objects.filter(pk__in=reserva_ids, taxi_dog=True, taxi_dog_valor_centavos__gt=0)
    ids = list(reservas.values_list("pk", flat=True))
    if not ids:
        return {}
    # G132 (b): o taxi dog encerrado no "Remarcar sem taxi dog" ficou com o pet shop
    # pela busca, não pela saída de um pet — nenhuma linha o leva (nem a da ausência,
    # que a contestação aceita devolveria inteira).
    encerrados = set(reservas.filter(taxi_dog_encerrado_em__isnull=False).values_list("pk", flat=True))
    saidas = defaultdict(list)
    for evento in AgendamentoEvento.objects.filter(
        agendamento__reserva_id__in=ids, tipo=TipoEvento.TRANSICAO, de_status=StatusAgendamento.AGENDADO
    ).filter(Q(para_status=StatusAgendamento.CANCELADO) | Q(para_status=StatusAgendamento.NAO_COMPARECEU)).select_related(
        "agendamento"
    ).order_by("criado_em", "id"):
        saidas[evento.agendamento.reserva_id].append(evento)
    for evento in AgendamentoEvento.objects.filter(
        agendamento__reserva_id__in=ids,
        tipo=TipoEvento.TRANSICAO,
        de_status=StatusAgendamento.EM_ANDAMENTO,
        para_status=StatusAgendamento.NAO_COMPARECEU,
    ).select_related("agendamento"):
        saidas[evento.agendamento.reserva_id].append(evento)
    ainda_vao = set(
        Agendamento.objects.filter(reserva_id__in=ids)
        .exclude(status__in=(StatusAgendamento.CANCELADO, StatusAgendamento.EXPIRADO, StatusAgendamento.NAO_COMPARECEU))
        .values_list("reserva_id", flat=True)
    )
    destinos = {}
    for reserva_id in ids:
        if reserva_id in encerrados:
            continue
        eventos = sorted(saidas[reserva_id], key=lambda e: (e.criado_em, e.pk))
        if any("fechamento" in (e.dados or {}) for e in eventos):
            continue
        marcado = next((e for e in eventos if "taxi_dog_retencao_percentual" in (e.dados or {})), None)
        if marcado is not None:
            destinos[reserva_id] = (marcado.pk, marcado.dados["taxi_dog_retencao_percentual"])
        elif eventos and reserva_id not in ainda_vao:
            ultimo = eventos[-1]
            dados = ultimo.dados or {}
            if ultimo.para_status == StatusAgendamento.NAO_COMPARECEU:
                percentual = dados.get("retencao_percentual", parametro("RETENCAO_NAO_COMPARECEU_PERCENTUAL"))
            elif dados.get("desfecho") == DESFECHO_REMARCOU_COM_TAXI_DOG:
                percentual = 100
            else:
                percentual = percentual_do_evento(ultimo)
            destinos[reserva_id] = (ultimo.pk, percentual)
    return destinos


def horas_para_devolver():
    """O prazo do pet shop para devolver o Pix (`DEVOLUCAO_PIX_HORAS`): o do cartão e o
    que a contestação do tutor diz (T-095, A102). Congelar no ato é o G149 (j)."""
    return parametro("DEVOLUCAO_PIX_HORAS")


def valores_da_declaracao(agendamento, declaracao, destinos):
    """A conta ÚNICA do pet declarado ausente: o valor dele e, quando é esta declaração
    que leva o taxi dog (`destinos_do_taxi_dog`, P6), o taxi dog com o percentual dela.
    As linhas do não comparecimento e da contestação aceita e a página de contestar do
    tutor leem daqui — o mesmo número nas duas telas (T-095, A102)."""
    valores = valores_do_nao_comparecimento(agendamento)
    if declaracao is None:
        return valores
    destino = destinos.get(declaracao.agendamento.reserva_id)
    if destino is None or destino[0] != declaracao.pk:
        return valores
    taxi_dog = declaracao.agendamento.reserva.taxi_dog_valor_centavos
    total = valores.total_centavos + taxi_dog
    retido = valores.retido_centavos + _retido(taxi_dog, destino[1])
    return dataclasses.replace(
        valores, total_centavos=total, retido_centavos=retido, devolvido_centavos=total - retido, com_taxi_dog=True
    )


def valores_do_pet_ausente(agendamento):
    """`valores_da_declaracao` de um pet só — a página de contestar do tutor."""
    declaracao = (
        AgendamentoEvento.objects.filter(
            agendamento=agendamento, tipo=TipoEvento.TRANSICAO, para_status=StatusAgendamento.NAO_COMPARECEU
        )
        .select_related("agendamento__reserva")
        .order_by("-criado_em", "-id")
        .first()
    )
    return valores_da_declaracao(agendamento, declaracao, destinos_do_taxi_dog({agendamento.reserva_id}))


def _linhas_de_cancelamento(reservas):
    # Só as reservas com algum cancelamento depois do Pix que ainda não foi devolvido, ou
    # que foi hoje: a reserva inteira entra, porque o taxi dog sai com o último toque.
    devolvido_antes = DevolucaoPix.objects.filter(
        motivo=MotivoDevolucao.CANCELAMENTO, criado_em__lt=_de_hoje(), evento__agendamento__reserva_id=OuterRef("agendamento__reserva_id")
    ).filter(Q(evento_id=OuterRef("pk")) | Q(evento__dados__toque=OuterRef("dados__toque")))
    abertas = (
        _eventos_de_cancelamento(reservas)
        .annotate(ja=Exists(devolvido_antes))
        .filter(ja=False)
        .values_list("agendamento__reserva_id", flat=True)
    )
    eventos = list(_eventos_de_cancelamento(Reserva.objects.filter(pk__in=abertas)))
    if not eventos:
        return []
    por_reserva = defaultdict(list)
    for evento in eventos:
        por_reserva[evento.agendamento.reserva_id].append(evento)
    taxi_dog = destinos_do_taxi_dog(por_reserva)
    devolucoes = {d.evento_id: d for d in DevolucaoPix.objects.filter(evento__in=eventos)}
    linhas = []
    for reserva_id, da_reserva in por_reserva.items():
        grupos = _grupos(da_reserva)
        for grupo in grupos:
            primeiro = grupo[0]
            devolucao = devolucoes.get(primeiro.pk)
            if devolucao is not None and devolucao.criado_em < _de_hoje():
                continue
            reserva = primeiro.agendamento.reserva
            remarcou_com_taxi_dog = any((e.dados or {}).get("desfecho") == DESFECHO_REMARCOU_COM_TAXI_DOG for e in grupo)
            total = retido = 0
            for evento in grupo:
                percentual = 0 if remarcou_com_taxi_dog else percentual_do_evento(evento)
                total += evento.agendamento.valor_centavos
                retido += _retido(evento.agendamento.valor_centavos, percentual)
            destino = taxi_dog.get(reserva_id)
            if destino is not None and destino[0] in {e.pk for e in grupo}:
                total += reserva.taxi_dog_valor_centavos
                retido += _retido(reserva.taxi_dog_valor_centavos, destino[1])
            retido_por, texto = _texto_do_cancelamento(grupo, total, retido)
            agendamentos = sorted((e.agendamento for e in grupo), key=lambda a: (a.inicio, a.pk))
            linhas.append(
                Linha(
                    motivo=MotivoDevolucao.CANCELAMENTO,
                    chave=primeiro.uuid,
                    reserva=reserva,
                    pix_de_id=reserva_id,
                    pets=[a.pet for a in agendamentos],
                    servicos=servicos_da_linha(agendamentos, reserva),
                    inicio=agendamentos[0].inicio,
                    prazo=primeiro.criado_em + datetime.timedelta(hours=horas_para_devolver()),
                    total_centavos=total,
                    retido_centavos=retido,
                    retido_por=retido_por,
                    texto=texto,
                    calculado_centavos=total - retido,
                    devolucao=devolucao,
                )
            )
    return linhas


def _linhas_de_nao_comparecimento(reservas):
    declaracoes = (
        AgendamentoEvento.objects.filter(
            agendamento__reserva__in=reservas,
            tipo=TipoEvento.TRANSICAO,
            para_status=StatusAgendamento.NAO_COMPARECEU,
        )
        .filter(_pendente_ou_de_hoje())
        .select_related("agendamento__pet", "agendamento__reserva__cliente__user", "devolucao_pix")
        .prefetch_related("agendamento__itens")
    )
    declaracoes = list(declaracoes)
    taxi_dog = destinos_do_taxi_dog({e.agendamento.reserva_id for e in declaracoes})
    linhas = []
    for evento in declaracoes:
        agendamento = evento.agendamento
        valores = valores_da_declaracao(agendamento, evento, taxi_dog)
        linhas.append(
            Linha(
                motivo=MotivoDevolucao.NAO_COMPARECIMENTO,
                chave=evento.uuid,
                reserva=agendamento.reserva,
                pix_de_id=agendamento.reserva_id,
                pets=[agendamento.pet],
                servicos=servicos_da_linha([agendamento], agendamento.reserva),
                inicio=agendamento.inicio,
                prazo=evento.criado_em + datetime.timedelta(hours=horas_para_devolver()),
                total_centavos=valores.total_centavos,
                retido_centavos=valores.retido_centavos,
                retido_por="não compareceu",
                texto=(
                    f"Não compareceu: do Pix de {_reais(valores.total_centavos)}, "
                    f"fica com você {_reais(valores.retido_centavos)}."
                ),
                calculado_centavos=valores.devolvido_centavos,
                devolucao=_devolucao_de(evento),
            )
        )
    return linhas


def _linhas_de_contestacao(reservas):
    aceitas = (
        ContestacaoNaoComparecimento.objects.filter(
            agendamento__reserva__in=reservas, estado=ContestacaoNaoComparecimento.Estado.ACEITA
        )
        .filter(_pendente_ou_de_hoje())
        .select_related("agendamento__pet", "agendamento__reserva__cliente__user", "devolucao_pix")
        .prefetch_related("agendamento__itens")
    )
    aceitas = list(aceitas)
    taxi_dog = destinos_do_taxi_dog({x.agendamento.reserva_id for x in aceitas})
    declaracoes = {
        e.agendamento_id: e
        for e in AgendamentoEvento.objects.filter(
            agendamento_id__in=[x.agendamento_id for x in aceitas],
            tipo=TipoEvento.TRANSICAO,
            para_status=StatusAgendamento.NAO_COMPARECEU,
        ).select_related("agendamento__reserva")
    }
    linhas = []
    for contestacao in aceitas:
        agendamento = contestacao.agendamento
        valores = valores_da_declaracao(agendamento, declaracoes.get(agendamento.pk), taxi_dog)
        linhas.append(
            Linha(
                motivo=MotivoDevolucao.CONTESTACAO_ACEITA,
                chave=contestacao.uuid,
                reserva=agendamento.reserva,
                pix_de_id=agendamento.reserva_id,
                pets=[agendamento.pet],
                servicos=servicos_da_linha([agendamento], agendamento.reserva),
                inicio=agendamento.inicio,
                prazo=contestacao.decidida_em + datetime.timedelta(hours=horas_para_devolver()),
                total_centavos=valores.retido_centavos,
                retido_centavos=0,
                texto=f"Contestação aceita: devolva os outros {_reais(valores.retido_centavos)}.",
                calculado_centavos=valores.retido_centavos,
                devolucao=_devolucao_de(contestacao),
            )
        )
    return linhas


def _linhas_de_fechamento(reservas_fechadas, *, fechamento=None):
    momento = agora()
    # A devolvida fica na agenda até a meia-noite (o recibo do dia, V4); na página do
    # fechamento, de vez — lá é o registro do fechamento (T-093, Q3c).
    devolvida = Q(devolucao_pix__isnull=False) if fechamento is not None else Q(devolucao_pix__criado_em__gte=_de_hoje())
    consulta = (
        reservas_fechadas.filter(pago=True)
        .filter(
            devolvida
            | Q(
                devolvido_em__isnull=True,
                devolucao_pix__isnull=True,
            )
            & (
                Q(desfecho=ReservaFechada.Desfecho.DEVOLUCAO_PEDIDA)
                | Q(desfecho=ReservaFechada.Desfecho.AGUARDANDO, fechamento__remarcar_ate__lte=momento)
            )
        )
        .select_related("fechamento__fornecedor", "reserva__cliente__user", "devolucao_pix")
    )
    if fechamento is not None:
        consulta = consulta.filter(fechamento=fechamento)
    rfs = list(consulta)
    pets = {d.rf.pk: d.pets for d in servico_fechamento.devolucoes(rfs)}
    moldes = defaultdict(list)
    for agendamento in (
        Agendamento.objects.filter(reserva_id__in=[rf.reserva_id for rf in rfs])
        .prefetch_related("itens")
        .order_by("inicio", "id")
    ):
        moldes[agendamento.reserva_id].append(agendamento)
    linhas = []
    for rf in rfs:
        dos_pets = {p.pk for p in pets[rf.pk]}
        agendamentos = [a for a in moldes[rf.reserva_id] if a.pet_id in dos_pets] or moldes[rf.reserva_id]
        linhas.append(
            Linha(
                motivo=MotivoDevolucao.FECHAMENTO,
                chave=rf.uuid,
                reserva=rf.reserva,
                pix_de_id=rf.reserva_id,
                pets=pets[rf.pk],
                servicos=servicos_da_linha(agendamentos, rf.reserva),
                inicio=agendamentos[0].inicio,
                prazo=servico_fechamento.devolver_ate(rf),
                total_centavos=rf.valor_centavos,
                retido_centavos=0,
                retido_por="",
                texto=f"Você fechou o dia: o Pix de {_reais(rf.valor_centavos)} volta inteiro.",
                calculado_centavos=rf.valor_centavos,
                devolucao=_devolucao_de(rf),
            )
        )
    return linhas


def _devolucao_de(objeto):
    try:
        return objeto.devolucao_pix
    except DevolucaoPix.DoesNotExist:
        return None


# ─── O Pix da raiz ───


def raizes(reserva_ids):
    """`{reserva_id: a reserva que recebeu o Pix}` — seguindo `ReservaFechada.reserva_nova`
    para trás até a que tem o *"Recebi o Pix"*."""
    pai = {}
    procurar = set(reserva_ids)
    while procurar:
        achados = dict(
            ReservaFechada.objects.filter(reserva_nova_id__in=procurar).values_list("reserva_nova_id", "reserva_id")
        )
        pai.update(achados)
        procurar = set(achados.values()) - set(pai)

    def raiz(reserva_id):
        vistos = set()
        while reserva_id in pai and reserva_id not in vistos:
            vistos.add(reserva_id)
            reserva_id = pai[reserva_id]
        return reserva_id

    return {reserva_id: raiz(reserva_id) for reserva_id in reserva_ids}


def _completar(linhas):
    """O Pix da raiz, o que já foi devolvido dele pelas OUTRAS linhas, e o valor da
    escada limitado ao que resta (V8)."""
    if not linhas:
        return []
    raiz = raizes({linha.pix_de_id for linha in linhas})
    for linha in linhas:
        linha.pix_de_id = raiz[linha.pix_de_id]
    pix = dict(
        Reserva.objects.filter(pk__in={linha.pix_de_id for linha in linhas}).values_list("pk", "pix_confirmado_centavos")
    )
    devolvidas = defaultdict(list)
    for devolucao in DevolucaoPix.objects.filter(pix_de_id__in=pix).order_by("criado_em", "id"):
        devolvidas[devolucao.pix_de_id].append(devolucao)
    completas = []
    for linha in linhas:
        if pix[linha.pix_de_id] is None:
            # §4.23 — Pix sem a foto da confirmação: o banco recusaria o "Devolvi o Pix".
            logger.error("Devolução de reserva sem Pix confirmado (reserva %s).", linha.pix_de_id)
            continue
        linha.pix_centavos = pix[linha.pix_de_id]
        linha.ja_devolvido = [
            JaDevolvido(motivo=d.motivo, valor_centavos=d.valor_centavos)
            for d in devolvidas[linha.pix_de_id]
            if linha.devolucao is None or d.pk != linha.devolucao.pk
        ]
        if linha.devolucao is None:
            linha.calculado_centavos = min(linha.calculado_centavos, linha.restante_centavos)
            if linha.calculado_centavos <= 0:
                continue  # nada a devolver: o Pix já voltou inteiro por outra linha
        else:
            linha.calculado_centavos = linha.devolucao.valor_calculado_centavos
        completas.append(linha)
    return completas


# ─── O cartão ───


def _so_do_dono(membro):
    return membro is not None and membro.papel == Membro.Papel.DONO


def linhas(membro, fornecedor=None, *, fechamento=None):
    """Todas as linhas do escopo do dono (§16.1), a devolver e devolvidas hoje."""
    if not _so_do_dono(membro):
        return []
    reservas = Reserva.objects.para(membro)
    fechadas = ReservaFechada.objects.para(membro)
    if fornecedor is not None:
        reservas = reservas.filter(fornecedor=fornecedor)
        fechadas = fechadas.filter(fechamento__fornecedor=fornecedor)
    if fechamento is not None:
        return _completar(_linhas_de_fechamento(fechadas, fechamento=fechamento))
    return _completar(_das_quatro_fontes(reservas, fechadas))


def _das_quatro_fontes(reservas, reservas_fechadas):
    return [
        *_linhas_de_fechamento(reservas_fechadas),
        *_linhas_de_cancelamento(reservas),
        *_linhas_de_nao_comparecimento(reservas),
        *_linhas_de_contestacao(reservas),
    ]


def pendentes_do_tutor(cliente):
    """O que os pet shops ainda têm a devolver a UM tutor, **dentro do prazo**, o prazo
    mais perto primeiro — o que impede a exclusão da conta (T-097,
    `docs/arch/seguranca-lgpd.md` §16.4.1 item 3). As mesmas linhas do cartão do dono,
    pelo escopo do tutor (`cliente=`); a vencida segue no cartão, mas não prende a conta."""
    todas = _completar(
        _das_quatro_fontes(
            Reserva.objects.filter(cliente=cliente), ReservaFechada.objects.filter(reserva__cliente=cliente)
        )
    )
    return sorted(
        (linha for linha in todas if linha.devolucao is None and not linha.vencida),
        key=lambda linha: (linha.prazo, str(linha.chave)),
    )


def cartao(membro, fornecedor=None, *, fechamento=None):
    """O cartão *"Devolver pelo Pix"* (V1–V8): as a devolver, o prazo mais perto
    primeiro; as devolvidas hoje no fim, a mais recente primeiro. Vazio para o
    `OPERADOR` — o cartão não existe para ele (§16.2)."""
    todas = linhas(membro, fornecedor, fechamento=fechamento)
    pendentes = sorted((linha for linha in todas if linha.devolucao is None), key=lambda linha: (linha.prazo, str(linha.chave)))
    devolvidas = sorted(
        (linha for linha in todas if linha.devolucao is not None), key=lambda linha: linha.devolucao.criado_em, reverse=True
    )
    return Cartao(pendentes=pendentes, devolvidas=devolvidas)


# ─── "Devolvi o Pix" ───


def valor_digitado(texto):
    """`"60,00"` · `"60"` · `"1.234,56"` · `"R$ 60,5"` → centavos; `None` se não é um
    valor (o serviço recusa com `MENSAGEM_DIGITE`)."""
    texto = (texto or "").replace("R$", "").replace("\xa0", "").replace(" ", "").strip()
    if not texto:
        return None
    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    elif texto.count(".") == 1 and len(texto.split(".")[1]) == 3:
        texto = texto.replace(".", "")  # "1.234" é milhar, não decimal
    try:
        valor = decimal.Decimal(texto)
        if not valor.is_finite() or valor.as_tuple().exponent < -2 or abs(valor) > 10**9:
            return None
        return int(valor * 100)
    except (decimal.InvalidOperation, decimal.Overflow):
        return None


def _linha_do_fato(membro, motivo, chave):
    """A linha de UM fato, do escopo do dono — `None` (404) se não é dele ou não existe."""
    for linha in linhas(membro):
        if linha.motivo == motivo and str(linha.chave) == str(chave):
            return linha
    return None


def registrar(membro, motivo, chave, valor_centavos):
    """*"Devolvi o Pix"* — grava o valor digitado, de R$ 0,01 até o que resta do Pix.
    Sem desfazer. O segundo toque no mesmo fato devolve a devolução já gravada."""
    if not _so_do_dono(membro):
        raise SoODono
    if motivo not in MotivoDevolucao.values:
        return None
    linha = _linha_do_fato(membro, motivo, chave)
    if linha is None:
        return None
    if linha.devolucao is not None:
        return linha.devolucao
    if valor_centavos is None or valor_centavos <= 0:
        raise DevolucaoInvalida(MENSAGEM_DIGITE)
    try:
        with transaction.atomic():
            rf = None
            if motivo == MotivoDevolucao.FECHAMENTO:
                rf = ReservaFechada.objects.para(membro).select_for_update(of=("self",)).select_related("fechamento").get(uuid=chave)
                if rf.devolvido_em is not None:
                    return DevolucaoPix.objects.get(reserva_fechada=rf)
                if not servico_fechamento.a_devolver(rf):
                    raise DevolucaoInvalida(servico_fechamento.MENSAGEM_AINDA_PODE_REMARCAR)
            Reserva.objects.select_for_update(of=("self",)).filter(pk=linha.pix_de_id).values_list("pk").get()
            # Relido sob a trava: outra linha do mesmo Pix pode ter sido devolvida agora.
            ja = sum(DevolucaoPix.objects.filter(pix_de_id=linha.pix_de_id).values_list("valor_centavos", flat=True))
            restante = linha.pix_centavos - ja
            if valor_centavos > restante:
                raise DevolucaoInvalida(mensagem_acima_do_maximo(linha.pix_centavos, restante))
            devolucao = DevolucaoPix.objects.create(
                reserva=linha.reserva,
                pix_de_id=linha.pix_de_id,
                motivo=motivo,
                evento=AgendamentoEvento.objects.get(uuid=chave, agendamento__reserva=linha.reserva)
                if motivo in (MotivoDevolucao.CANCELAMENTO, MotivoDevolucao.NAO_COMPARECIMENTO)
                else None,
                reserva_fechada=rf,
                contestacao=ContestacaoNaoComparecimento.objects.get(uuid=chave, agendamento__reserva=linha.reserva)
                if motivo == MotivoDevolucao.CONTESTACAO_ACEITA
                else None,
                valor_centavos=valor_centavos,
                valor_calculado_centavos=linha.calculado_centavos,
                devolvido_por=membro.user,
            )
            if rf is not None:
                # O cartão do fechamento e o tutor (T-035) leem `devolvido_em`.
                rf.devolvido_em = devolucao.criado_em
                rf.devolvido_por = membro.user
                rf.save(update_fields=["devolvido_em", "devolvido_por", "atualizado_em"])
    except IntegrityError:
        # O duplo toque (a referência é única) ou o trigger da soma: relido, a tela
        # mostra o que valeu.
        existente = _linha_do_fato(membro, motivo, chave)
        if existente is not None and existente.devolucao is not None:
            return existente.devolucao
        raise DevolucaoInvalida(MENSAGEM_TENTE_DE_NOVO) from None
    return devolucao


def mensagem_acima_do_maximo(pix_centavos, restante_centavos):
    """V3: *"O Pix foi de R$ 80,00. Digite até esse valor."* — ou, com parte já
    devolvida, o que resta (V8)."""
    if restante_centavos == pix_centavos:
        return f"O Pix foi de {_reais(pix_centavos)}. Digite até esse valor."
    return f"Do Pix de {_reais(pix_centavos)}, restam {_reais(restante_centavos)}. Digite até esse valor."
