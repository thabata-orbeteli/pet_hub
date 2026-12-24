"""Pet que faleceu — T-063 (`docs/arch/modelagem-dados.md` §3.3, §3.7.4;
`cancelamentos.md` §3, exceção 2; `multiplos-pets.md` §3.5.1).

O tutor informa em *"Editar pet"* (ou a equipe, no Admin). **O pet nunca é
apagado:** ganha `Pet.falecido_em`, sai de Meus pets e de tudo o que agenda, e os
atendimentos anteriores continuam em Meus agendamentos.

As reservas FUTURAS dele — o pet ainda não começou o atendimento
(`AGUARDANDO_PAGAMENTO` ou `AGENDADO`, com o horário combinado por vir) — viram
`CANCELADO` pela transição de sempre, **origem `CLIENTE`** e
`dados["motivo"] = "PET_FALECEU"`, que isenta a retenção qualquer que seja a
antecedência. Numa reserva com outros pets, o tutor escolhe quais cancelar
também (os outros vêm desmarcados); o taxi dog segue o último pet ativo (P6). O
motivo é interno: o pet shop vê *"cancelada pelo cliente"*, como qualquer
cancelamento do tutor, e nenhuma mensagem sai (o motor não lê este motivo).

**Desfazer** devolve o pet com o mesmo cadastro e **não** restaura as reservas:
o horário pode já estar ocupado e o dinheiro, devolvido.

No MVP não há dinheiro passando pela plataforma: o valor calculado aqui é o que a
tela diz que o pet shop devolve pelo Pix, em até 24 horas.

Ordem de lock (§10.9): **Pet → Reserva → Agendamento**, a mesma da reserva, da
remarcação e do pedido de remarcação. Trava TODOS os pets do tutor, por pk: as
reservas dele só têm pets dele, então quem trava um subconjunto na mesma ordem
nunca cruza com esta.
"""

import dataclasses
import logging

from django.db import transaction

from agendamentos.models import AtorTipo, Origem, Reserva, StatusAgendamento
from agendamentos.services.eventos import TransicaoInvalida, novo_toque, transicionar
from agendamentos.services.reserva import HorarioOcupado, traduzindo_concorrencia
from nucleo.tempo import agora
from pets.models import Pet

logger = logging.getLogger(__name__)

# Lido pela regra de retenção (`isento_de_retencao`) — nunca exibido.
MOTIVO_PET_FALECEU = "PET_FALECEU"

# O pet ainda não começou: `EM_ANDAMENTO` não volta atrás (§3.7.2).
_CANCELAVEIS = (StatusAgendamento.AGUARDANDO_PAGAMENTO, StatusAgendamento.AGENDADO)
_ATIVOS = (*_CANCELAVEIS, StatusAgendamento.EM_ANDAMENTO)

MENSAGEM_JA_NO_HISTORICO = "Este pet já está no Histórico."
MENSAGEM_NAO_ESTA_NO_HISTORICO = "Este pet já está em Meus pets."
MENSAGEM_MUDOU = "Uma das reservas acabou de mudar. Confira de novo antes de confirmar."


class FalecimentoInvalido(Exception):
    """Recusa com mensagem para a tela, como está (§10.6)."""


@dataclasses.dataclass(frozen=True, slots=True)
class ReservaAfetada:
    """Uma reserva futura do pet que faleceu, com o que a confirmação mostra."""

    reserva: Reserva
    do_pet: tuple  # os agendamentos do pet que faleceu — sempre cancelados
    outros: tuple  # os de outros pets, futuros e ainda não começados — a escolha do tutor
    seguem: tuple  # os de outros pets em atendimento ou com o horário já passado: ficam
    atendidos: tuple = ()  # os já concluídos da reserva: a ida do taxi dog aconteceu

    @property
    def pix_pago(self):
        """O pet shop confirmou o Pix (`AGENDADO`). Antes disso, *"não há nada a
        devolver"* (`conta-tutor.html` 18)."""
        return any(a.status == StatusAgendamento.AGENDADO for a in self.do_pet)

    def cancelados(self, cancelar_tambem=frozenset()):
        return [*self.do_pet, *(a for a in self.outros if a.uuid in cancelar_tambem)]

    def continuam(self, cancelar_tambem=frozenset()):
        """Os agendamentos que ficam de pé — o taxi dog vai enquanto houver um (P6)."""
        return [*(a for a in self.outros if a.uuid not in cancelar_tambem), *self.seguem]

    def devolucao_centavos(self, cancelar_tambem=frozenset()):
        """O que o pet shop devolve pelo Pix, sem retenção (`cancelamentos.md` §3,
        exceção 2): o valor de cada pet cancelado e, se nenhum pet vai mais nem já foi
        atendido, o taxi dog (`multiplos-pets.md` §3.5.1 — *"Incluso"* vale 0). É a
        régua do cartão *"Devolver pelo Pix"* (`devolucao_pix`). `None` sem Pix
        confirmado: não há nada a devolver."""
        if not self.pix_pago:
            return None
        total = sum(a.valor_centavos for a in self.cancelados(cancelar_tambem))
        if self.reserva.taxi_dog_vale and not self.continuam(cancelar_tambem) and not self.atendidos:
            total += self.reserva.taxi_dog_valor_centavos or 0
        return total


def reservas_afetadas(pet, momento=None):
    """As reservas futuras do pet, da mais perto à mais longe. Só lê."""
    momento = momento or agora()
    do_pet = (
        pet.agendamentos.filter(status__in=_CANCELAVEIS, inicio__gt=momento)
        .select_related("reserva__fornecedor")
        .order_by("inicio", "id")
    )
    por_reserva = {}
    for agendamento in do_pet:
        por_reserva.setdefault(agendamento.reserva_id, (agendamento.reserva, []))[1].append(agendamento)
    afetadas = []
    for reserva, deste_pet in por_reserva.values():
        dos_outros = (
            reserva.agendamentos.exclude(pet_id=pet.pk)
            .filter(status__in=_ATIVOS)
            .select_related("pet")
            .order_by("inicio", "id")
        )
        # O mesmo corte do pet que faleceu: só o futuro é cancelável aqui. O pet cujo
        # horário já passou fica com o pet shop (chegou atrasado? não compareceu?) —
        # senão o motivo isento viraria saída para a regra da ausência.
        afetadas.append(
            ReservaAfetada(
                reserva=reserva,
                do_pet=tuple(deste_pet),
                outros=tuple(a for a in dos_outros if _cancelavel(a, momento)),
                seguem=tuple(a for a in dos_outros if not _cancelavel(a, momento)),
                atendidos=tuple(
                    reserva.agendamentos.filter(status=StatusAgendamento.CONCLUIDO)
                    .select_related("pet")
                    .order_by("inicio", "id")
                ),
            )
        )
    return afetadas


def _cancelavel(agendamento, momento):
    return agendamento.status in _CANCELAVEIS and agendamento.inicio > momento


def informar_falecimento(pet, *, ator_user, ator_tipo=AtorTipo.CLIENTE, cancelar_tambem=()):
    """Marca o pet e cancela as reservas futuras dele, numa transação. `cancelar_tambem`:
    os `uuid` dos agendamentos de OUTROS pets dessas reservas que o tutor marcou; um
    uuid fora delas é recusado (a tela estava velha, ou alguém forjou). Devolve as
    `ReservaAfetada` canceladas, para a mensagem *"N reservas canceladas"*."""
    escolhidos = frozenset(cancelar_tambem)
    try:
        with traduzindo_concorrencia(), transaction.atomic():
            travado = _travar_pets_do_tutor(pet)
            if travado.falecido_em is not None:
                raise FalecimentoInvalido(MENSAGEM_JA_NO_HISTORICO)
            momento = agora()
            afetadas = reservas_afetadas(travado, momento)
            list(
                Reserva.objects.select_for_update(of=("self",))
                .filter(pk__in=[r.reserva.pk for r in afetadas])
                .order_by("pk")
                .values_list("pk", flat=True)
            )
            # Relido com a reserva travada: entre a tela e o clique, outro pet pode
            # ter sido cancelado ou começado.
            afetadas = reservas_afetadas(travado, momento)
            if not escolhidos <= {a.uuid for r in afetadas for a in r.outros}:
                raise FalecimentoInvalido(MENSAGEM_MUDOU)
            # Agendamentos em (inicio, id), a ordem do §10.7 (D4) — a mesma do remanejo
            # em lote e do deslize da fila, que travam várias linhas de uma vez.
            cancelados = sorted(
                (a for afetada in afetadas for a in afetada.cancelados(escolhidos)), key=lambda a: (a.inicio, a.pk)
            )
            toque = novo_toque()  # T-073: uma linha por reserva no "Devolver pelo Pix"
            for agendamento in cancelados:
                transicionar(
                    agendamento,
                    StatusAgendamento.CANCELADO,
                    ator_user=ator_user,
                    ator_tipo=ator_tipo,
                    origem=Origem.CLIENTE,
                    dados={"motivo": MOTIVO_PET_FALECEU, "toque": toque},
                )
            travado.falecido_em = momento
            travado.save(update_fields=["falecido_em", "atualizado_em"])
    except TransicaoInvalida as erro:  # o pet shop começou o atendimento no meio
        raise FalecimentoInvalido(MENSAGEM_MUDOU) from erro
    except HorarioOcupado as erro:  # deadlock traduzido (§10.6)
        raise FalecimentoInvalido(MENSAGEM_MUDOU) from erro
    pet.falecido_em = travado.falecido_em
    _depois_do_cancelamento({r.reserva.fornecedor for r in afetadas}, cancelados)
    return afetadas


def desfazer_falecimento(pet):
    """*"Trazer de volta"*: o pet volta a Meus pets com o mesmo cadastro. As reservas
    canceladas NÃO voltam (`docs/arch/modelagem-dados.md` §3.3)."""
    with transaction.atomic():
        travado = Pet.objects.select_for_update().get(pk=pet.pk)
        if travado.falecido_em is None:
            raise FalecimentoInvalido(MENSAGEM_NAO_ESTA_NO_HISTORICO)
        travado.falecido_em = None
        travado.save(update_fields=["falecido_em", "atualizado_em"])
    pet.falecido_em = None
    return travado


def isento_de_retencao(evento):
    """A regra de retenção lê o motivo e isenta, qualquer que seja a antecedência
    (`docs/arch/modelagem-dados.md` §3.3). A escada (0% · 25%) e a outra exceção
    (cancelar antes do Pix) são da T-033."""
    return (evento.dados or {}).get("motivo") == MOTIVO_PET_FALECEU


def _travar_pets_do_tutor(pet):
    pets = list(Pet.objects.select_for_update().filter(cliente_id=pet.cliente_id).order_by("pk"))
    return next(p for p in pets if p.pk == pet.pk)


def _depois_do_cancelamento(fornecedores, cancelados):
    """Depois do commit, cada passo na sua transação e sem desfazer o que já deu
    certo (§4.23): o pet sai da viagem do taxi dog já montada — o cancelamento do
    tutor recusa esse caso (`cancelamento._na_viagem_do_taxi_dog`), o falecimento não
    (`/code-review` da E4, A93), e é a mesma rede do *"Fechar o dia"*
    (`taxi_dog.tirar_das_viagens`); no Pet Móvel, a parada que ficou só por este
    cliente fecha; no Pet Shop *"Só por um período"*, o buraco aberto só por ele
    fecha. A mesma rede que a expiração do Pix chama."""
    from agendamentos.services.pedido_remarcacao import fechar_buracos_do_periodo, fechar_esvaziadas
    from agendamentos.services.taxi_dog import tirar_das_viagens

    tirar_das_viagens(cancelados, depois_de="do falecimento")

    for fornecedor in fornecedores:
        try:
            fechar_esvaziadas(fornecedor)
        except Exception:
            logger.exception("Fechar as paradas esvaziadas falhou depois do falecimento (fornecedor %s).", fornecedor.pk)
    if fornecedores:
        try:
            fechar_buracos_do_periodo()
        except Exception:
            logger.exception("Fechar o horário do período falhou depois do falecimento.")
