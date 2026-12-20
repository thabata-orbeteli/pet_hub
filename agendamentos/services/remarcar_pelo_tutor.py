"""Remarcar pelo tutor — a tela da T-033 em cima do motor da T-027 (`remarcacao`).

`cancelamentos.md` §2.3, §2.4 · `docs/arch/telas.md` §17.11.16 · `marca-identidade.md`
§6.3 · `tutor-agendamentos.html` C, D, E2.

- **Mesmo serviço, mesmo preço** (§2.3): o motor move a mesma linha e não recalcula
  o snapshot; nada é cobrado de novo.
- **Os pets da reserva continuam juntos** (`multiplos-pets.md` §3.3): as opções são
  as de `pedido_remarcacao.horarios_livres` — todos os pets ativos, com o arranjo de
  hoje.
- **Com menos de 4h** (origem `CLIENTE`) a remarcação é tardia: a tela avisa *"Esta
  será a {n}ª de {máximo}"* e o limite de 30 dias (*"Dá para remarcar até {data}"*), e
  só oferece horários até esse limite. Esgotadas as tardias, não há opção — sobra
  cancelar (§2.4: *"depois disso ela cancela e paga os 25%"*).
- **Depois da recusa por atraso** (§7.3) a origem é `FORNECEDOR`: não é tardia e não
  consome o limite do tutor.

O plano é refeito no toque — a opção da tela não estava reservada — e o `remarcar`
confere tudo sob os locks (Pet → Reserva → Parada → Van/Prof → Agendamento, §10.9).
"""

import dataclasses
import datetime
import logging

from agendamentos.models import AtorTipo, Origem, StatusAgendamento
from agendamentos.services.eventos import antecedencia_minutos
from agendamentos.services.pedido_remarcacao import MENSAGEM_OCUPADO, horarios_livres
from agendamentos.services.remarcacao import (
    RemarcacaoInvalida,
    limite_da_remarcacao_tardia,
    remarcacoes_tardias,
    remarcar,
)
from agendamentos.services.reserva import HorarioIndisponivel, HorarioOcupado
from nucleo.parametros import parametro
from nucleo.tempo import agora, fuso_parede

logger = logging.getLogger(__name__)

_ATIVOS = (StatusAgendamento.AGUARDANDO_PAGAMENTO, StatusAgendamento.AGENDADO, StatusAgendamento.EM_ANDAMENTO)


@dataclasses.dataclass(frozen=True, slots=True)
class SituacaoDaRemarcacao:
    """O que a tela de remarcar sabe antes de listar horários."""

    remarcavel: bool
    motivo: str | None  # por que não dá, para a tela — `None` quando dá
    tardia: bool
    usadas: int
    maximo: int
    limite: datetime.date | None  # "Dá para remarcar até {data}", só na tardia

    @property
    def esgotada(self):
        return self.tardia and self.usadas >= self.maximo

    @property
    def esta_sera(self):
        """A ordinal da próxima tardia — *"Esta será a 1ª de 2"*."""
        return self.usadas + 1


def situacao(reserva, momento=None, *, origem=Origem.CLIENTE, sem_taxi_dog=False):
    """Só lê. A mesma régua do motor (`remarcacao._conferir_remarcavel`), para a tela
    não oferecer o que o toque vai recusar. `sem_taxi_dog`: o *"Remarcar sem taxi dog"*
    da busca não realizada (G132 (b)) — o toque encerra o taxi dog antes de mover, e a
    parada da busca que falhou deixa de segurar a remarcação."""
    momento = momento or agora()
    ativos = sorted(
        (a for a in reserva.agendamentos.select_related("pet") if a.status in _ATIVOS),
        key=lambda a: (a.inicio, a.pk),
    )
    motivo = None
    if not ativos:
        motivo = "Não há o que remarcar nesta reserva."
    elif any(a.status == StatusAgendamento.AGUARDANDO_PAGAMENTO for a in ativos):
        motivo = "O Pix ainda não foi confirmado — não há o que remarcar ainda."
    elif any(a.status != StatusAgendamento.AGENDADO or a.chegada_real is not None for a in ativos):
        motivo = "O atendimento já começou — não dá para remarcar."
    elif reserva.taxi_dog_encerrado_em is None and not sem_taxi_dog and any(a.paradas_taxi_dog.exists() for a in ativos):
        motivo = "O taxi dog já está organizado para este horário. Para mudar, fale com o pet shop."
    elif origem == Origem.CLIENTE and ativos[0].inicio <= momento:
        motivo = "O horário já passou."
    tardia = bool(
        ativos
        and origem == Origem.CLIENTE
        and min(antecedencia_minutos(a, momento) for a in ativos) < parametro("CANCELAMENTO_SEM_CUSTO_HORAS") * 60
    )
    return SituacaoDaRemarcacao(
        remarcavel=motivo is None,
        motivo=motivo,
        tardia=tardia,
        usadas=remarcacoes_tardias(reserva) if tardia else 0,
        maximo=parametro("REMARCACOES_TARDIAS_POR_RESERVA"),
        limite=limite_da_remarcacao_tardia(reserva) if tardia else None,
    )


def opcoes(reserva, situacao_=None, *, origem=Origem.CLIENTE, pet_livre=True, sem_taxi_dog=False):
    """Os horários livres para esta reserva, em ordem: `[(inicio, movimentos)]`.
    Vazio quando a remarcação não é possível ou as tardias acabaram; na tardia, só
    até o limite de 30 dias da data original. `pet_livre`: o de `horarios_livres` —
    o toque pede `False`, para o motor dizer por que o pet não pode ir."""
    situacao_ = situacao_ or situacao(reserva, origem=origem, sem_taxi_dog=sem_taxi_dog)
    if not situacao_.remarcavel or situacao_.esgotada:
        return []
    livres = horarios_livres(reserva, pet_livre=pet_livre, sem_taxi_dog=sem_taxi_dog)
    if situacao_.limite is not None:
        livres = [c for c in livres if c[0].astimezone(fuso_parede()).date() <= situacao_.limite]
    return livres


def remarcar_para(reserva, inicio, *, ator_user, origem=Origem.CLIENTE):
    """Move os pets ativos para `inicio`. O plano sai de novo das opções de agora;
    sem ele, ou na corrida (§10.6), *"Esse horário acabou de ser ocupado. Escolha
    outro."* As outras recusas do motor vão para a tela como estão."""
    movidos = mover_para(reserva, inicio, ator_user=ator_user, origem=origem)
    _depois_da_remarcacao(reserva.fornecedor)
    return movidos


def mover_para(reserva, inicio, *, ator_user, origem=Origem.CLIENTE, sem_taxi_dog=False):
    """O `remarcar_para` sem a rede de depois do commit — para quem remarca dentro
    de uma transação sua (o *"Remarcar sem taxi dog"*, G132 (b))."""
    situacao_ = situacao(reserva, origem=origem, sem_taxi_dog=sem_taxi_dog)
    if not situacao_.remarcavel:
        raise RemarcacaoInvalida(situacao_.motivo)
    movimentos = dict(opcoes(reserva, situacao_, origem=origem, pet_livre=False, sem_taxi_dog=sem_taxi_dog)).get(inicio)
    if movimentos is None:
        if situacao_.esgotada:
            raise RemarcacaoInvalida(
                f"Esta reserva já usou as {situacao_.maximo} remarcações em cima da hora. Ainda dá para cancelar."
            )
        raise RemarcacaoInvalida(MENSAGEM_OCUPADO)
    try:
        return remarcar(reserva, movimentos, ator_user=ator_user, ator_tipo=AtorTipo.CLIENTE, origem=origem)
    except (HorarioOcupado, HorarioIndisponivel) as erro:
        raise RemarcacaoInvalida(MENSAGEM_OCUPADO) from erro


def _depois_da_remarcacao(fornecedor):
    """A parada do móvel que ficou só por este cliente fecha quando ele sai (a mesma
    rede do pedido de remarcação), sem desfazer a remarcação se falhar (§4.23)."""
    from agendamentos.services.pedido_remarcacao import fechar_buracos_do_periodo, fechar_esvaziadas

    try:
        fechar_esvaziadas(fornecedor)
    except Exception:
        logger.exception("Fechar as paradas esvaziadas falhou depois da remarcação (fornecedor %s).", fornecedor.pk)
    try:
        fechar_buracos_do_periodo()
    except Exception:
        logger.exception("Fechar o horário do período falhou depois da remarcação.")
