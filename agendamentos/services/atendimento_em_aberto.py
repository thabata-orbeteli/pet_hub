"""O atendimento que ficou em aberto depois que o dia terminou — G142
(`docs/architecture.md` §4.23, §7 · `cancelamentos.md` §4.2).

O pet que não foi concluído nem declarado não comparecimento até a meia-noite fica
`AGENDADO` (ou `EM_ANDAMENTO`, se o banho começou): a fila só anda no dia do atendimento
(`fila_do_dia`) e o Resultado só conta o `CONCLUIDO`. Aqui moram o alerta e a saída —
**só do dono**, que diz o que aconteceu. Nada se encerra sozinho.

| o que aconteceu | o que grava | o dinheiro |
|---|---|---|
| foi atendido | `CONCLUIDO`, sem horário real inventado | nada muda |
| o tutor não veio | `NAO_COMPARECEU`, a mesma declaração da fila | a retenção de sempre; o tutor contesta em 24 h |
| o pet shop não atendeu | `CANCELADO`, origem `FORNECEDOR`, motivo C7 | o Pix volta inteiro |

- **O dia é o do horário combinado**, em hora de parede (§4.3, §4.17): o alerta começa no
  instante em que os botões da fila acabam.
- **O não comparecimento tem prazo** (`NAO_COMPARECEU_DEPOIS_DO_DIA_DIAS`), porque retém
  dinheiro do tutor. As outras duas saídas não têm.
- **O Pix pendente não entra**: quem o encerra é a expiração (§3.7.3).
- Todo evento daqui leva `dados.encerrado_depois`: é o que separa, no log e nas mensagens,
  o que foi dito depois.
"""

import dataclasses
import datetime

from django.db import transaction
from django.db.models import Sum

from agendamentos.models import (
    Agendamento,
    AtorTipo,
    DevolucaoPix,
    MotivoCancelamento,
    Origem,
    Reserva,
    StatusAgendamento,
)
from agendamentos.services import fila_do_dia as fila
from agendamentos.services.busca_nao_realizada import ausencia_liberada_pelo_taxi_dog
from agendamentos.services.eventos import transicionar
from agendamentos.services.fila_do_dia import AcaoRecusada
from agendamentos.services.pix_do_fornecedor import SoODono
from contas.models import Membro
from nucleo.parametros import parametro
from nucleo.tempo import agora, fuso_parede, hora_parede, instante_local

_EM_ABERTO = (StatusAgendamento.AGENDADO, StatusAgendamento.EM_ANDAMENTO)

ATENDIDO = "ATENDIDO"
NAO_COMPARECEU = "NAO_COMPARECEU"
NAO_ATENDEU = "NAO_ATENDEU"

ENCERRADO_DEPOIS = "encerrado_depois"
# A ausência retém dinheiro, e quem excluiu a conta não é avisado nem contesta
# (`cancelamentos.md` §4.2, itens 4 e 5).
MENSAGEM_CONTA_EXCLUIDA = "O tutor excluiu a conta e não teria como contestar: a ausência não pode mais ser registrada."
DESFECHO_NAO_ATENDEU = "NAO_ATENDEU"
MOTIVO_TEXTO_MAX = 200


@dataclasses.dataclass(frozen=True, slots=True)
class PetEmAberto:
    uuid: object  # o do agendamento
    nome: str


@dataclasses.dataclass(frozen=True, slots=True)
class DiaEmAberto:
    dia: datetime.date  # o dia de PAREDE do combinado
    pets: tuple  # `PetEmAberto`, pela hora


def dias_em_aberto(membro, fornecedor, momento=None):
    """Os dias já terminados da unidade que têm atendimento sem desfecho, do mais
    recente para o mais antigo. No escopo do membro (§16.1); uma consulta."""
    hoje = (momento or agora()).astimezone(fuso_parede()).date()
    dias = {}
    for uuid, inicio, nome in (
        Agendamento.objects.para(membro)
        .filter(
            reserva__fornecedor=fornecedor,
            status__in=_EM_ABERTO,
            inicio__lt=instante_local(hoje, datetime.time.min),
        )
        .order_by("inicio", "id")
        .values_list("uuid", "inicio", "pet__nome")
    ):
        dias.setdefault(inicio.astimezone(fuso_parede()).date(), []).append(PetEmAberto(uuid, nome))
    return [DiaEmAberto(dia, tuple(pets)) for dia, pets in sorted(dias.items(), reverse=True)]


# ─── A saída ───


@dataclasses.dataclass(frozen=True, slots=True)
class Saidas:
    """O que a tela oferece para este atendimento, com o dinheiro de cada saída antes do
    toque (§4.20). `sem_ausencia` é o porquê de *"não compareceu"* não estar lá."""

    agendamento: Agendamento
    total_centavos: int
    com_taxi_dog: bool
    retido_centavos: int  # se o tutor não veio
    percentual: int
    restante_centavos: int  # o Pix menos o que já foi devolvido dele: o teto do cartão
    conta_excluida: bool
    ausencia: bool
    sem_ausencia: str
    nao_atendeu: bool

    @property
    def devolver_na_ausencia(self):
        return min(self.total_centavos - self.retido_centavos, self.restante_centavos)

    @property
    def devolver_tudo(self):
        return min(self.total_centavos, self.restante_centavos)


def _em_aberto(agendamento, momento):
    return agendamento.status in _EM_ABERTO and momento >= fila.fim_do_dia(agendamento)


def _leva_o_taxi_dog(agendamento):
    """O taxi dog sai com o último pet da reserva (P6), a regra de
    `devolucao_pix.destinos_do_taxi_dog`."""
    reserva = agendamento.reserva
    if not reserva.taxi_dog_vale or not reserva.taxi_dog_valor_centavos:
        return False
    fora = (StatusAgendamento.CANCELADO, StatusAgendamento.EXPIRADO, StatusAgendamento.NAO_COMPARECEU)
    return not reserva.agendamentos.exclude(pk=agendamento.pk).exclude(status__in=fora).exists()


def _resta_do_pix(reserva, total):
    """O teto do cartão *"Devolver pelo Pix"* (V8). Sem a foto do Pix, o total."""
    from agendamentos.services.devolucao_pix import raizes  # ele lê o desfecho daqui

    raiz = raizes({reserva.pk})[reserva.pk]
    pix = Reserva.objects.values_list("pix_confirmado_centavos", flat=True).get(pk=raiz)
    if pix is None:
        return total
    devolvido = DevolucaoPix.objects.filter(pix_de_id=raiz).aggregate(soma=Sum("valor_centavos"))["soma"] or 0
    return max(pix - devolvido, 0)


def saidas(membro, agendamento_uuid, momento=None):
    """As saídas do atendimento, ou `None` se ele já não está em aberto. De outra empresa
    ou unidade é `DoesNotExist`, o 404 da view (§16.1)."""
    momento = momento or agora()
    agendamento = (
        Agendamento.objects.para(membro)
        .select_related("pet", "reserva__fornecedor", "reserva__cliente__user", "van", "profissional")
        .get(uuid=agendamento_uuid)
    )
    if not _em_aberto(agendamento, momento):
        return None
    dias = parametro("NAO_COMPARECEU_DEPOIS_DO_DIA_DIAS")
    percentual = parametro("RETENCAO_NAO_COMPARECEU_PERCENTUAL")
    com_taxi_dog = _leva_o_taxi_dog(agendamento)
    valores = [agendamento.valor_centavos]
    if com_taxi_dog:
        valores.append(agendamento.reserva.taxi_dog_valor_centavos)
    agendado = agendamento.status == StatusAgendamento.AGENDADO
    conta_excluida = agendamento.reserva.cliente.user.conta_excluida
    sem_ausencia = ""
    if not agendado and agendamento.van_id is None:
        sem_ausencia = "O banho começou: o pet veio."
    elif momento >= fila.fim_do_dia(agendamento) + datetime.timedelta(days=dias):
        sem_ausencia = f"O prazo para registrar que o tutor não veio terminou {dias} dias depois do atendimento."
    elif momento < fila.prazo_do_cliente(agendamento):
        sem_ausencia = f"O prazo do cliente termina às {hora_parede(fila.prazo_do_cliente(agendamento))}."
    elif conta_excluida:
        sem_ausencia = MENSAGEM_CONTA_EXCLUIDA
    elif not ausencia_liberada_pelo_taxi_dog(agendamento, momento):
        sem_ausencia = fila.MENSAGEM_TAXI_DOG_SEM_BUSCA.format(pet=agendamento.pet.nome)
    return Saidas(
        agendamento=agendamento,
        total_centavos=sum(valores),
        com_taxi_dog=com_taxi_dog,
        # Para baixo em cada parcela, como o cartão "Devolver pelo Pix".
        retido_centavos=sum(valor * percentual // 100 for valor in valores),
        percentual=percentual,
        restante_centavos=_resta_do_pix(agendamento.reserva, sum(valores)),
        conta_excluida=conta_excluida,
        ausencia=not sem_ausencia,
        sem_ausencia=sem_ausencia,
        # A máquina de estados não cancela o banho que começou (§3.7.2).
        nao_atendeu=agendado,
    )


@transaction.atomic
def encerrar(membro, agendamento_uuid, saida, *, motivo="", motivo_texto="", devolver_visto=None, momento=None):
    """O dono diz o que aconteceu. O estado se confere no ato, com a linha travada.
    `devolver_visto` é o valor que a tela mostrou: se outro pet da reserva saiu no meio, a
    conta muda, e o dono confere de novo (§4.18)."""
    if membro.papel != Membro.Papel.DONO:
        raise SoODono
    momento = momento or agora()
    agendamento = (
        Agendamento.objects.para(membro).select_for_update(of=("self",)).select_related("pet").get(uuid=agendamento_uuid)
    )
    if not _em_aberto(agendamento, momento):
        raise AcaoRecusada(f"O atendimento de {agendamento.pet.nome} não está mais em aberto.")
    if saida in (NAO_COMPARECEU, NAO_ATENDEU):
        agora_ = saidas(membro, agendamento_uuid, momento)
        if saida == NAO_COMPARECEU and agora_.sem_ausencia:
            raise AcaoRecusada(agora_.sem_ausencia)
        devolver = agora_.devolver_na_ausencia if saida == NAO_COMPARECEU else agora_.devolver_tudo
        if devolver_visto is not None and devolver_visto != devolver:
            raise AcaoRecusada("O valor a devolver mudou. Confira de novo.")
    quem = {"ator_user": membro.user, "ator_tipo": AtorTipo.FORNECEDOR, "origem": Origem.FORNECEDOR}
    marca = {ENCERRADO_DEPOIS: True}
    if saida == ATENDIDO:
        # Pela máquina do §3.7.2, sem atalho; `inicio_real` e `fim_real` ficam vazios:
        # ninguém sabe a que horas foi.
        if agendamento.status == StatusAgendamento.AGENDADO:
            transicionar(agendamento, StatusAgendamento.EM_ANDAMENTO, dados=marca, **quem)
        transicionar(agendamento, StatusAgendamento.CONCLUIDO, dados=marca, **quem)
    elif saida == NAO_COMPARECEU:
        return fila.declarar_nao_comparecimento(
            membro, agendamento_uuid, momento, dias_depois=parametro("NAO_COMPARECEU_DEPOIS_DO_DIA_DIAS"), dados=marca
        )
    elif saida == NAO_ATENDEU:
        motivo_texto = (motivo_texto or "").strip()
        if motivo not in MotivoCancelamento.values:
            raise AcaoRecusada("Escolha o motivo.")
        if motivo == MotivoCancelamento.OUTRO and not motivo_texto:
            raise AcaoRecusada("Escolhendo \"Outro\", escreva o motivo.")
        if len(motivo_texto) > MOTIVO_TEXTO_MAX:
            raise AcaoRecusada(f"O motivo cabe em até {MOTIVO_TEXTO_MAX} caracteres.")
        transicionar(
            agendamento,
            StatusAgendamento.CANCELADO,
            motivo=motivo,
            motivo_texto=motivo_texto or None,
            dados={**marca, "desfecho": DESFECHO_NAO_ATENDEU, "retencao_percentual": 0},
            **quem,
        )
    else:
        raise AcaoRecusada("Escolha o que aconteceu.")
    return agendamento
