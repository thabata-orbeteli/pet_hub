"""Cancelar pelo tutor e a recusa por atraso — T-033 (`cancelamentos.md` §2, §3, §7 ·
`docs/arch/modelagem-dados.md` §3.7.4 · `multiplos-pets.md` §3.5, §3.5.1 ·
`docs/arch/telas.md` §17.11.16 · `marca-identidade.md` §6.3 · `tutor-agendamentos.html`
C, C2, C3, C4, E, E2).

**No MVP nenhum dinheiro passa pela plataforma** (`architecture.md` §6): o valor
calculado aqui é o que a tela diz que o pet shop devolve pelo Pix, em até 24 horas.
A regra não muda — muda quem move o dinheiro.

**A escada** (`cancelamentos.md` §3), por pet, contra o horário COMBINADO (§4.17, a
mesma `antecedencia_minutos` do log — nunca o previsto):

```
antecedência ≥ CANCELAMENTO_SEM_CUSTO_HORAS  → 0%
antecedência <  CANCELAMENTO_SEM_CUSTO_HORAS  → RETENCAO_CANCELAMENTO_TARDIO_PERCENTUAL (25%)
```

Três saídas sem retenção, qualquer que seja a antecedência:

1. **Antes do Pix** (C4, `cancelamentos.md` §3, exceção 1): o pet em
   `AGUARDANDO_PAGAMENTO` — nada foi pago, não há o que reter. Origem `CLIENTE`.
2. **O pet faleceu** (exceção 2) — é a T-063 (`pet_que_faleceu.isento_de_retencao`);
   o `percentual_do_evento` daqui lê o mesmo motivo.
3. **A recusa por atraso** (§7.3): `ator = CLIENTE`, `origem = FORNECEDOR`,
   `dados.motivo = RECUSA_POR_ATRASO`, estorno integral. Recusar não é cancelar.

O retido arredonda **para baixo** — o centavo ímpar fica com o tutor —, como no não
comparecimento (`contestacao.valores_do_nao_comparecimento`), e `retido + devolvido
== total` em toda linha.

**O taxi dog segue o último pet ativo** (P6): cancelar um pet de uma reserva com
outros não mexe nele; quando a reserva fica sem pet que ainda vai (a mesma régua de
`busca_nao_realizada.desfecho_do_taxi_dog`), ele sai junto com o desfecho do último pet —
com vários pets no mesmo toque, o de início mais tarde (Dúvida 2 do PR). *"Incluso"* (valor 0) não tem linha.

**O valor do Pix da reserva** (`valor_do_pix`, A36): os pets que não saíram por
cancelamento ou expiração + o taxi dog enquanto algum deles vai. É a ÚNICA conta: a
agenda do dono, a *"Reserva criada"*, o painel da equipe e o *"Total da reserva"*
leem daqui (o teste *"o mesmo número nas quatro portas"*).

**O número da tela é o número aplicado** (§4.18): o POST leva o devolvido que o
tutor viu, e se a conta de agora der outro (cruzou as 4h entre a tela e o toque),
nada é cancelado e a tela mostra o valor novo.

Ordem de lock (§10.9): **Pet → Reserva → Agendamento**, a mesma da remarcação, do
pedido de remarcação e do pet que faleceu. A reserva travada serializa dois
cancelamentos da mesma reserva (duas abas), e a releitura sob o lock decide.
"""

import dataclasses
import logging

from django.db import transaction

from agendamentos.models import (
    Agendamento,
    AgendamentoEvento,
    AtorTipo,
    Origem,
    Reserva,
    StatusAgendamento,
    TipoEvento,
)
from agendamentos.services.eventos import TransicaoInvalida, antecedencia_minutos, novo_toque, transicionar
from agendamentos.services.pet_que_faleceu import isento_de_retencao
from agendamentos.services.remarcacao import remarcacoes_da_reserva
from agendamentos.services.reserva import HorarioOcupado, traduzindo_concorrencia
from notificacoes.models import MensagemEnviada, TipoMensagem
from nucleo.parametros import parametro
from nucleo.tempo import agora
from pets.models import Pet

logger = logging.getLogger(__name__)

# `dados["motivo"]` da recusa por atraso (§7.3) — fora do enum `MotivoCancelamento`,
# que é a lista fechada do cancelamento PELO FORNECEDOR (C7).
MOTIVO_RECUSA_POR_ATRASO = "RECUSA_POR_ATRASO"

# Os que saíram da reserva: não entram no valor do Pix (A36).
_SAIRAM = frozenset({StatusAgendamento.CANCELADO, StatusAgendamento.EXPIRADO})
# Os que não "vão" mais — a régua do taxi dog (P6), a mesma do `desfecho_do_taxi_dog`.
_NAO_VAO = frozenset({StatusAgendamento.CANCELADO, StatusAgendamento.NAO_COMPARECEU, StatusAgendamento.EXPIRADO})

MENSAGEM_MUDOU = "Este agendamento acabou de mudar. Confira de novo antes de cancelar."
MENSAGEM_VALOR_MUDOU = "O valor mudou desde que você abriu a tela. Confira de novo antes de cancelar."
MENSAGEM_ESCOLHA_UM = "Escolha pelo menos um pet para cancelar."
MENSAGEM_NADA_A_CANCELAR = "Não há o que cancelar nesta reserva."

# Por que um pet ativo NÃO sai num cancelamento agora (`por_que_fica`, T-095).
FICA_EM_ANDAMENTO = "EM_ANDAMENTO"
FICA_CHEGOU = "CHEGOU"
FICA_NA_VIAGEM = "NA_VIAGEM"
FICA_HORARIO_PASSOU = "HORARIO_PASSOU"


class CancelamentoInvalido(Exception):
    """Recusa com mensagem para a tela, como está (§10.6)."""


# ─── O valor do Pix da reserva (A36) ───


def valor_do_pix(reserva, agendamentos=None):
    """Centavos: os pets que não saíram (cancelado, expirado) + o taxi dog enquanto
    algum deles ainda vai (P6). `agendamentos`: a lista já lida (sem N+1). O taxi dog
    encerrado no *"Remarcar sem taxi dog"* (G132 (b)) continua aqui: foi pago e está no
    Pix; quem decide que ele não volta é a escada (`previa`, 100%)."""
    agendamentos = list(reserva.agendamentos.all() if agendamentos is None else agendamentos)
    valendo = [a for a in agendamentos if a.status not in _SAIRAM]
    total = sum(a.valor_centavos for a in valendo)
    if reserva.taxi_dog and valendo:
        total += reserva.taxi_dog_valor_centavos or 0
    return total


def valor_que_volta(reserva, agendamentos=None):
    """O `valor_do_pix` sem o taxi dog encerrado no *"Remarcar sem taxi dog"* (G132 (b),
    G154 (a)): ele já ficou com o pet shop pela busca e não volta nem quando o pet shop
    cancela — decisão da Thábata, 20/12/2026, para o *"Fechar o dia"*. Fora disso, é o
    próprio `valor_do_pix`."""
    agendamentos = list(reserva.agendamentos.all() if agendamentos is None else agendamentos)
    total = valor_do_pix(reserva, agendamentos)
    if reserva.taxi_dog and reserva.taxi_dog_encerrado_em is not None and any(a.status not in _SAIRAM for a in agendamentos):
        total -= reserva.taxi_dog_valor_centavos or 0
    return total


# ─── A escada ───


def percentual_de_retencao(agendamento, momento=None, *, recusa_por_atraso=False):
    """O percentual que fica com o pet shop se ESTE pet for cancelado agora."""
    if recusa_por_atraso or agendamento.status == StatusAgendamento.AGUARDANDO_PAGAMENTO:
        return 0
    if antecedencia_minutos(agendamento, momento) >= parametro("CANCELAMENTO_SEM_CUSTO_HORAS") * 60:
        return 0
    return parametro("RETENCAO_CANCELAMENTO_TARDIO_PERCENTUAL")


def percentual_do_evento(evento):
    """O percentual que um cancelamento JÁ FEITO aplicou — o gravado no ato
    (`dados.retencao_percentual`), nunca recalculado com o parâmetro de hoje (§4.17).
    Evento sem o número (cancelamento de outra porta) segue a regra pela origem:
    só a origem `CLIENTE` retém, e o motivo isento (pet que faleceu) não."""
    dados = evento.dados or {}
    if "retencao_percentual" in dados:
        return dados["retencao_percentual"]
    if evento.origem != Origem.CLIENTE or isento_de_retencao(evento):
        return 0
    if evento.de_status == StatusAgendamento.AGUARDANDO_PAGAMENTO:
        return 0
    antecedencia = dados.get("antecedencia_minutos")
    if antecedencia is None or antecedencia >= parametro("CANCELAMENTO_SEM_CUSTO_HORAS") * 60:
        return 0
    return parametro("RETENCAO_CANCELAMENTO_TARDIO_PERCENTUAL")


@dataclasses.dataclass(frozen=True, slots=True)
class Linha:
    """Uma linha de dinheiro da tela: *"R$ {total} · R$ {retido} ficam com o pet shop ·
    R$ {devolvido} devolvidos"* — começa sempre pelo total (§4.20)."""

    rotulo: str
    total_centavos: int
    percentual: int
    agendamento: Agendamento | None = None  # None na linha do taxi dog

    @property
    def retido_centavos(self):
        return self.total_centavos * self.percentual // 100

    @property
    def devolvido_centavos(self):
        return self.total_centavos - self.retido_centavos


@dataclasses.dataclass(frozen=True, slots=True)
class Previa:
    """O que acontece se o tutor cancelar `escolhidos` agora."""

    reserva: Reserva
    escolhidos: tuple  # `Linha` por pet escolhido, em (inicio, id)
    taxi_dog: Linha | None  # a linha do taxi dog, se ele sai junto e foi cobrado
    taxi_dog_segue: bool  # a reserva tinha taxi dog e ele continua para quem fica
    antes_do_pix: bool  # C4: nada foi pago — sem valores na tela
    recusa_por_atraso: bool

    @property
    def linhas(self):
        return (*self.escolhidos, *((self.taxi_dog,) if self.taxi_dog else ()))

    @property
    def total_centavos(self):
        return sum(linha.total_centavos for linha in self.linhas)

    @property
    def retido_centavos(self):
        return sum(linha.retido_centavos for linha in self.linhas)

    @property
    def devolvido_centavos(self):
        return sum(linha.devolvido_centavos for linha in self.linhas)

    @property
    def tardio(self):
        """Algum pet escolhido retém — a caixa amarela do C."""
        return any(linha.percentual for linha in self.escolhidos)

    @property
    def percentual(self):
        return max((linha.percentual for linha in self.escolhidos), default=0)


# ─── Quem dá para cancelar ───


def cancelavel(agendamento, momento, *, recusa_por_atraso=False):
    """O tutor cancela o pet que ainda não começou nem chegou, antes do horário
    combinado. Consultado sobre o atraso, o caminho é a consulta (§7), que vale para
    o pet `AGENDADO` mesmo com *"Chegou"* (§7.5: o tutor busca o pet)."""
    if recusa_por_atraso:
        # Sem o corte do horário: o *"Perguntar ao tutor"* sai antes do combinado
        # quando a fila já deslizou (§7.5), e a recusa vale do mesmo jeito
        # (`/code-review` da E4, A97). A consulta é do horário consultado: quem a
        # encerra na remarcação é o `foi_consultada`, pela faixa (A98).
        return agendamento.status == StatusAgendamento.AGENDADO and not _na_viagem_do_taxi_dog(agendamento)
    return (
        agendamento.status in (StatusAgendamento.AGUARDANDO_PAGAMENTO, StatusAgendamento.AGENDADO)
        and agendamento.inicio > momento
        and agendamento.chegada_real is None
        and not _na_viagem_do_taxi_dog(agendamento)
    )


def por_que_fica(agendamento, momento):
    """O motivo de o pet ativo (`STATUS_ATIVOS`) NÃO sair num cancelamento agora, ou
    `None` se sai: a régua do `cancelavel`, dita. Na ordem em que o tutor entende —
    o atendimento começou, o pet chegou, está numa viagem do taxi dog, o horário
    passou. A confirmação do pedido de remarcação diz por que o pet fica (T-095)."""
    if agendamento.status == StatusAgendamento.EM_ANDAMENTO:
        return FICA_EM_ANDAMENTO
    if cancelavel(agendamento, momento):
        return None
    if agendamento.chegada_real is not None:
        return FICA_CHEGOU
    if _na_viagem_do_taxi_dog(agendamento):
        return FICA_NA_VIAGEM
    return FICA_HORARIO_PASSOU


def _na_viagem_do_taxi_dog(agendamento):
    """O pet já numa viagem montada do taxi dog: a parada guarda a busca e a volta,
    e quem tira o pet dela é o pet shop — a mesma régua da remarcação
    (`remarcacao._conferir_remarcavel`, G125 (b)). Cancelar por aqui largaria a
    parada fora da tela do motorista sem ninguém saber (§4.23)."""
    return agendamento.reserva.taxi_dog_encerrado_em is None and agendamento.paradas_taxi_dog.exists()


def cancelaveis(reserva, momento=None, *, recusa_por_atraso=False, agendamentos=None):
    """Os pets da reserva que o tutor ainda cancela, em (inicio, id)."""
    momento = momento or agora()
    return [a for a in _em_ordem(reserva, agendamentos) if cancelavel(a, momento, recusa_por_atraso=recusa_por_atraso)]


def _em_ordem(reserva, agendamentos=None):
    if agendamentos is None:
        agendamentos = reserva.agendamentos.select_related("pet")
    return sorted(agendamentos, key=lambda a: (a.inicio, a.pk))


def foi_consultada(reserva):
    """O horário combinado de agora recebeu a consulta de 1h30 (T-089): a linha
    `ATRASO_1H30` da reserva, na faixa do número de remarcações dela, é a prova
    (`consulta_de_atraso`, *"uma consulta por horário"*). Remarcada, a consulta do
    horário antigo se encerra (`cancelamentos.md` §7.5; `/code-review` da E4, A98)."""
    return MensagemEnviada.objects.filter(
        reserva=reserva,
        agendamento__isnull=True,
        tipo=TipoMensagem.ATRASO_1H30,
        faixa=remarcacoes_da_reserva(reserva.pk),
    ).exists()


def previa(
    reserva, escolhidos_uuid=None, momento=None, *, recusa_por_atraso=False, sem_retencao=False, agendamentos=None
):
    """Só lê. `escolhidos_uuid`: os pets marcados; `None` = todos os canceláveis.
    Antes do Pix a reserva cancela inteira (C4 não tem escolha por pet). Levanta
    `CancelamentoInvalido` se nada é cancelável ou a escolha não bate.

    `sem_retencao`: 0% em toda linha, o taxi dog incluído — o *"Cancelar com estorno
    integral"* do pedido de remarcação (G61: quem mudou o horário foi o pet shop). Os
    pets que saem são os mesmos do cancelamento do tutor (T-095, A101)."""
    momento = momento or agora()
    todos = _em_ordem(reserva, agendamentos)
    possiveis = [a for a in todos if cancelavel(a, momento, recusa_por_atraso=recusa_por_atraso)]
    if not possiveis:
        raise CancelamentoInvalido(MENSAGEM_NADA_A_CANCELAR)
    antes_do_pix = all(a.status == StatusAgendamento.AGUARDANDO_PAGAMENTO for a in possiveis)
    if antes_do_pix or recusa_por_atraso or escolhidos_uuid is None:
        escolhidos = possiveis
    else:
        marcados = {str(u) for u in escolhidos_uuid}
        if not marcados <= {str(a.uuid) for a in possiveis}:
            raise CancelamentoInvalido(MENSAGEM_MUDOU)
        escolhidos = [a for a in possiveis if str(a.uuid) in marcados]
        if not escolhidos:
            raise CancelamentoInvalido(MENSAGEM_ESCOLHA_UM)
    linhas = tuple(
        Linha(
            rotulo=a.pet.nome,
            total_centavos=a.valor_centavos,
            percentual=0 if sem_retencao else percentual_de_retencao(a, momento, recusa_por_atraso=recusa_por_atraso),
            agendamento=a,
        )
        for a in escolhidos
    )
    ids = {a.pk for a in escolhidos}
    ficam = [a for a in todos if a.pk not in ids and a.status not in _NAO_VAO]
    taxi_dog = None
    # G132 (b): o taxi dog encerrado no "Remarcar sem taxi dog" já ficou com o pet shop
    # (`cancelamentos.md` §4.4): não entra em linha nenhuma depois — nem retido pela
    # escada (o texto mentiria o motivo), nem devolvido.
    if reserva.taxi_dog_vale and not ficam and (reserva.taxi_dog_valor_centavos or 0) > 0:
        # O desfecho do ÚLTIMO pet ativo (P6) — com vários no mesmo toque, o de início
        # mais tarde (Dúvida 2 do PR: a regra não decide o caso de percentuais diferentes).
        taxi_dog = Linha(rotulo="Taxi dog", total_centavos=reserva.taxi_dog_valor_centavos, percentual=linhas[-1].percentual)
    return Previa(
        reserva=reserva,
        escolhidos=linhas,
        taxi_dog=taxi_dog,
        taxi_dog_segue=bool(reserva.taxi_dog_vale and ficam),
        antes_do_pix=antes_do_pix,
        recusa_por_atraso=recusa_por_atraso,
    )


# ─── Cancelar ───


def cancelar(reserva, escolhidos_uuid, *, ator_user, devolvido_visto=None, recusa_por_atraso=False):
    """Cancela os pets escolhidos (todos, antes do Pix ou na recusa por atraso).
    `devolvido_visto`: o *"devolve pelo Pix · R$ X"* que a tela mostrou — se a conta
    de agora der outro número, nada muda (`MENSAGEM_VALOR_MUDOU`). Devolve a `Previa`
    aplicada. Na recusa por atraso a reserva tem de ter sido consultada (§7.1)."""
    try:
        with traduzindo_concorrencia(), transaction.atomic():
            travada = _travar_pets_e_reserva(reserva.pk)
            if recusa_por_atraso and not foi_consultada(travada):
                raise CancelamentoInvalido(MENSAGEM_MUDOU)
            momento = agora()
            # Os agendamentos também, em (inicio, id) (§10.7, D4): o *"Chegou"* e o
            # *"Começar banho"* travam só o agendamento, não a reserva — sem esta
            # trava, o pet que chegou no meio seria cancelado no balcão.
            travados = list(
                Agendamento.objects.select_for_update(of=("self",))
                .filter(reserva_id=travada.pk)
                .select_related("pet")
                .order_by("inicio", "id")
            )
            # Consultada sobre o atraso, a escada não vale (A97: sem custo desde a
            # consulta). A tela já manda para a consulta, mas a pergunta do dono pode
            # ter chegado entre a tela e o toque — conferido aqui, sob a trava.
            if (
                not recusa_por_atraso
                and foi_consultada(travada)
                and cancelaveis(travada, momento, recusa_por_atraso=True, agendamentos=travados)
            ):
                raise CancelamentoInvalido(MENSAGEM_MUDOU)
            # Relido com tudo travado: entre a tela e o toque, o pet shop pode ter
            # confirmado o Pix, marcado a chegada ou outra aba ter cancelado.
            aplicada = previa(
                travada, escolhidos_uuid, momento, recusa_por_atraso=recusa_por_atraso, agendamentos=travados
            )
            if devolvido_visto is not None and devolvido_visto != numero_da_tela(aplicada):
                raise CancelamentoInvalido(MENSAGEM_VALOR_MUDOU)
            origem = Origem.FORNECEDOR if recusa_por_atraso else Origem.CLIENTE
            # T-073 — os pets do mesmo toque são UMA linha no "Devolver pelo Pix" (V5).
            toque = novo_toque()
            for linha in aplicada.escolhidos:  # já em (inicio, id), a ordem do §10.7 (D4)
                dados = {"retencao_percentual": linha.percentual, "toque": toque}
                if recusa_por_atraso:
                    dados["motivo"] = MOTIVO_RECUSA_POR_ATRASO
                if aplicada.taxi_dog is not None and linha is aplicada.escolhidos[-1]:
                    # O desfecho do taxi dog fica no evento do pet que o levou (§3.7.5).
                    dados["taxi_dog_retencao_percentual"] = aplicada.taxi_dog.percentual
                transicionar(
                    linha.agendamento,
                    StatusAgendamento.CANCELADO,
                    ator_user=ator_user,
                    ator_tipo=AtorTipo.CLIENTE,
                    origem=origem,
                    dados=dados,
                )
    except TransicaoInvalida as erro:  # mudou no meio, com o agendamento travado
        raise CancelamentoInvalido(MENSAGEM_MUDOU) from erro
    except HorarioOcupado as erro:  # deadlock traduzido (§10.6)
        raise CancelamentoInvalido(MENSAGEM_MUDOU) from erro
    # O pet numa viagem não sai por aqui (`cancelavel`), mas a volta de onde ele já foi
    # tirado pode estar vazia só à espera da confirmação dele (G159 (p)).
    from agendamentos.services.taxi_dog import tirar_das_viagens

    tirar_das_viagens([linha.agendamento for linha in aplicada.escolhidos], depois_de="do cancelamento do tutor")
    _depois_do_cancelamento(travada.fornecedor)
    return aplicada


def numero_da_tela(previa_):
    """O número que a tela mostrou e que o POST devolve: o devolvido, ou -1 antes do
    Pix (a tela C4 não mostra valor, e não há o que conferir)."""
    return -1 if previa_.antes_do_pix else previa_.devolvido_centavos


def _travar_pets_e_reserva(reserva_id):
    """§10.9: Pet → Reserva, os Pets por pk — a ordem da remarcação."""
    pets = sorted(set(Agendamento.objects.filter(reserva_id=reserva_id).values_list("pet_id", flat=True)))
    list(Pet.objects.select_for_update().filter(pk__in=pets).order_by("pk").values_list("pk", flat=True))
    return Reserva.objects.select_for_update(of=("self",)).select_related("fornecedor").get(pk=reserva_id)


def _depois_do_cancelamento(fornecedor):
    """Depois do commit, cada passo na sua transação e sem desfazer o cancelamento
    (§4.23): a parada do móvel que ficou só por este cliente fecha, e o buraco do
    *"Só por um período"* do Pet Shop também — a mesma rede do pet que faleceu e da
    expiração do Pix."""
    from agendamentos.services.pedido_remarcacao import fechar_buracos_do_periodo, fechar_esvaziadas

    try:
        fechar_esvaziadas(fornecedor)
    except Exception:
        logger.exception("Fechar as paradas esvaziadas falhou depois do cancelamento (fornecedor %s).", fornecedor.pk)
    try:
        fechar_buracos_do_periodo()
    except Exception:
        logger.exception("Fechar o horário do período falhou depois do cancelamento.")


# ─── O que o tutor lê sobre a reserva cancelada ───


def ultimo_cancelamento(reserva):
    """O evento que cancelou o último pet da reserva — é dele que sai o texto da
    reserva cancelada (A36: nem todo cancelamento é *"o pet shop não recebeu o Pix"*)."""
    return (
        AgendamentoEvento.objects.filter(
            agendamento__reserva=reserva, tipo=TipoEvento.TRANSICAO, para_status=StatusAgendamento.CANCELADO
        )
        .order_by("-criado_em", "-id")
        .first()
    )
