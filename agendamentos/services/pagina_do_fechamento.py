"""A página de um fechamento em três blocos — T-093 (`docs/arch/telas.md` §17.11.17 ·
`architecture.md` G136 (d) · mock `painel-fechar-relatorio-confiabilidade.html` Q3a–Q3c).

Cada reserva fechada cai num bloco só, pela situação do dinheiro, com o que cabe ao
dono fazer em primeiro:

1. **"Devolver pelo Pix"** — o mesmo cartão e a mesma linha da agenda
   (`devolucao_pix.cartao`), só com as reservas deste fechamento; a devolvida **fica de
   vez** (aqui é o registro do fechamento; na agenda ela sai à meia-noite, V4).
2. **"Aguardando o cliente"** — pagou e ainda pode escolher outro horário levando o Pix.
3. **"Sem nada a devolver"** — remarcou levando o Pix, ou não tinha pago.

Só o dono chega aqui (`fechamento.fechamento_do_dono`, §16.2): o valor de cada reserva
está na página. Bloco vazio não aparece (a tela lê a lista vazia).
"""

import dataclasses
import datetime
from collections import defaultdict

from agendamentos.models import Agendamento, ReservaFechada
from agendamentos.services import devolucao_pix
from agendamentos.services import fechamento as servico
from agendamentos.services.pix_do_fornecedor import SoODono
from contas.models import Membro
from nucleo.tempo import agora

REMARCOU = "REMARCOU"
NAO_TINHA_PAGO = "NAO_TINHA_PAGO"


@dataclasses.dataclass(frozen=True, slots=True)
class LinhaDoFechamento:
    """Uma reserva fora do cartão: quem, quando e o que ficou."""

    rf: ReservaFechada
    pets: list
    inicio: datetime.datetime
    tutor: str
    telefone: str
    servicos: str
    # O selo do bloco "Sem nada a devolver" (`REMARCOU`, `NAO_TINHA_PAGO`), ou "".
    selo: str = ""
    # O primeiro atendimento da reserva que levou o Pix (só em `REMARCOU`).
    horario_novo: datetime.datetime | None = None


@dataclasses.dataclass(frozen=True, slots=True)
class PaginaDoFechamento:
    cartao: devolucao_pix.Cartao
    aguardando: list
    sem_nada: list
    pets: int


def pagina(membro, fechamento):
    """Os três blocos de `fechamento` — que já veio de `fechamento_do_dono` (só o dono,
    da empresa dele). Cada reserva fechada aparece uma vez."""
    if membro is None or membro.papel != Membro.Papel.DONO:
        raise SoODono  # §16.2: o valor do Pix e o telefone do tutor estão aqui
    momento = agora()
    cartao = devolucao_pix.cartao(membro, fechamento.fornecedor, fechamento=fechamento)
    no_cartao = {str(linha.chave) for linha in [*cartao.pendentes, *cartao.devolvidas]}
    rfs = list(
        ReservaFechada.objects.para(membro)
        .filter(fechamento=fechamento)
        .select_related("fechamento", "reserva__cliente__user", "reserva_nova").order_by("id")
    )
    pets = {d.rf.pk: d.pets for d in servico.devolucoes(rfs)}
    reserva_ids = [rf.reserva_id for rf in rfs] + [rf.reserva_nova_id for rf in rfs if rf.reserva_nova_id]
    agendamentos = defaultdict(list)
    for agendamento in (
        Agendamento.objects.para(membro).filter(reserva_id__in=reserva_ids).prefetch_related("itens").order_by("inicio", "id")
    ):
        agendamentos[agendamento.reserva_id].append(agendamento)

    aguardando, sem_nada = [], []
    for rf in rfs:
        if str(rf.uuid) in no_cartao:
            continue
        dos_pets = {p.pk for p in pets[rf.pk]}
        da_reserva = [a for a in agendamentos[rf.reserva_id] if a.pet_id in dos_pets] or agendamentos[rf.reserva_id]
        usuario = rf.reserva.cliente.user
        dados = {
            "rf": rf,
            "pets": pets[rf.pk] or [a.pet for a in da_reserva],
            "inicio": da_reserva[0].inicio,
            "tutor": usuario.primeiro_nome_de_exibicao(),
            "telefone": rf.reserva.cliente.telefone,
            "servicos": devolucao_pix.servicos_da_linha(da_reserva, rf.reserva),
        }
        if servico.ainda_pode_remarcar(rf, momento):
            aguardando.append(LinhaDoFechamento(**dados))
        elif rf.desfecho == ReservaFechada.Desfecho.REMARCOU:
            novos = agendamentos[rf.reserva_nova_id]
            sem_nada.append(
                LinhaDoFechamento(**dados, selo=REMARCOU, horario_novo=novos[0].inicio if novos else None)
            )
        elif not rf.pago:
            sem_nada.append(LinhaDoFechamento(**dados, selo=NAO_TINHA_PAGO))
        else:
            # Pago, sem linha no cartão: o Pix já voltou inteiro por outra linha (o
            # `_completar` do cartão a tira) — nada a devolver por este fechamento.
            sem_nada.append(LinhaDoFechamento(**dados))
    return PaginaDoFechamento(
        cartao=cartao,
        aguardando=sorted(aguardando, key=_na_ordem_do_dia),
        sem_nada=sorted(sem_nada, key=_na_ordem_do_dia),
        pets=sum(len(p) for p in pets.values()),
    )


def _na_ordem_do_dia(linha):
    return (linha.inicio, linha.rf.pk)
