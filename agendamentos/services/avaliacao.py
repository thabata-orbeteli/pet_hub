"""Avaliação do pet shop — coletar agora, exibir depois (T-034).

`docs/arch/telas.md` §17.11.7, §17.11.16 · `cancelamentos.md` §8.1 (C10) ·
`architecture.md` §4.20 · `tutor-agendamentos.html` A, F.

- **Uma por pet atendido**: o `Agendamento` `CONCLUIDO` do tutor, uma vez só
  (a `UniqueConstraint` segura o duplo toque).
- **A nota nunca aparece sozinha** — sempre `★ 4,8 · 12 avaliações` — e **some
  abaixo de 10** (*"Sem avaliações ainda"*). Quem quiser mostrar a nota passa por
  `nota_do_pet_shop`/`texto_da_nota`, ou `notas_dos_pet_shops` para uma lista
  (a busca, T-039); não existe outra porta para a média.

O escopo é o tutor (`cliente=`), como em `minhas_reservas`: agendamento de outro
tutor é a mesma coisa que agendamento que não existe — `None`, o 404 da view.
"""

import dataclasses
import datetime
import decimal

from django.db import IntegrityError, transaction
from django.db.models import Avg, Count

from agendamentos.models import Agendamento, Avaliacao, StatusAgendamento
from nucleo.parametros import parametro
from nucleo.tempo import fuso_parede
from nucleo.texto import normalizar_quebras

NOTAS = (1, 2, 3, 4, 5)
SEM_AVALIACOES = "Sem avaliações ainda"


class AvaliacaoInvalida(Exception):
    """O texto vai para a tela como está."""


@dataclasses.dataclass(frozen=True, slots=True)
class NotaDoPetShop:
    media: decimal.Decimal  # uma casa, arredondada (4,75 → 4,8)
    quantidade: int

    @property
    def texto(self):
        """`★ 4,8 · 12 avaliações` — a nota e a quantidade juntas, sempre (§8.1)."""
        return f"★ {str(self.media).replace('.', ',')} · {self.quantidade} avaliações"


def notas_dos_pet_shops(fornecedores):
    """`{pk do fornecedor: NotaDoPetShop}` numa consulta só — a busca mostra a nota de
    cada cartão (T-039). Quem está abaixo da amostra mínima (C10) não entra no
    dicionário: ausente é *"sem avaliações ainda"*."""
    ids = [f.pk for f in fornecedores]
    if not ids:
        return {}
    minima = parametro("AVALIACAO_AMOSTRA_MINIMA")
    resumos = (
        Avaliacao.objects.filter(agendamento__reserva__fornecedor__in=ids, alvo=Avaliacao.Alvo.PET_SHOP)
        .values("agendamento__reserva__fornecedor")
        .annotate(media=Avg("nota"), quantidade=Count("id"))
        .order_by()
    )
    notas = {}
    for resumo in resumos:
        # `quantidade == 0` não chega aqui (o grupo só existe com avaliação), e por isso
        # a amostra mínima configurada como 0 continua sem média (§4.12).
        if resumo["quantidade"] < minima:
            continue
        media = decimal.Decimal(str(resumo["media"])).quantize(decimal.Decimal("0.1"), rounding=decimal.ROUND_HALF_UP)
        notas[resumo["agendamento__reserva__fornecedor"]] = NotaDoPetShop(media=media, quantidade=resumo["quantidade"])
    return notas


def nota_do_pet_shop(fornecedor):
    """A nota do pet shop, ou `None` abaixo da amostra mínima (C10). A mesma conta da
    busca: `notas_dos_pet_shops` é a única porta para a média."""
    return notas_dos_pet_shops([fornecedor]).get(fornecedor.pk)


def texto_da_nota(fornecedor):
    nota = nota_do_pet_shop(fornecedor)
    return nota.texto if nota is not None else SEM_AVALIACOES


def _do_tutor(cliente):
    return Agendamento.objects.filter(reserva__cliente=cliente).select_related("pet", "reserva__fornecedor")


@dataclasses.dataclass(frozen=True, slots=True)
class ParaAvaliar:
    agendamento: Agendamento
    data: datetime.date  # a data local do atendimento — "Sexta, 06/11"


def pets_para_avaliar(cliente):
    """Os pets atendidos que o tutor ainda não avaliou — *"Para avaliar"* em Meus
    agendamentos (`tutor-agendamentos.html` A), do mais recente ao mais antigo."""
    consulta = (
        _do_tutor(cliente)
        .filter(status=StatusAgendamento.CONCLUIDO)
        .exclude(avaliacoes__alvo=Avaliacao.Alvo.PET_SHOP)
        .order_by("-inicio", "-id")
    )
    return [ParaAvaliar(agendamento=a, data=a.inicio.astimezone(fuso_parede()).date()) for a in consulta]


def agendamento_do_tutor(cliente, agendamento_uuid):
    """O agendamento do tutor pelo `uuid`, ou `None` (o 404 da view)."""
    return _do_tutor(cliente).filter(uuid=agendamento_uuid).first()


def avaliacao_do_pet(agendamento):
    return agendamento.avaliacoes.filter(alvo=Avaliacao.Alvo.PET_SHOP).first()


def acoes_dos_pets(agendamentos):
    """O que o detalhe da reserva oferece por pet, numa consulta só: os pets
    atendidos ainda sem avaliação (*"Avaliar"*) e os declarados ausentes
    (*"Não comparecimento"* — a página diz se ainda dá para contestar)."""
    agendamentos = list(agendamentos)
    avaliados = set(
        Avaliacao.objects.filter(
            agendamento__in=[a.pk for a in agendamentos], alvo=Avaliacao.Alvo.PET_SHOP
        ).values_list("agendamento_id", flat=True)
    )
    para_avaliar = [
        a for a in agendamentos if a.status == StatusAgendamento.CONCLUIDO and a.pk not in avaliados
    ]
    ausentes = [a for a in agendamentos if a.status == StatusAgendamento.NAO_COMPARECEU]
    return para_avaliar, ausentes


def pode_avaliar(agendamento):
    return agendamento.status == StatusAgendamento.CONCLUIDO and avaliacao_do_pet(agendamento) is None


def avaliar(cliente, agendamento_uuid, nota, comentario=""):
    """Grava a avaliação do pet shop para UM pet atendido. `None` se o agendamento
    não é do tutor; `AvaliacaoInvalida` com o motivo, para a tela."""
    agendamento = agendamento_do_tutor(cliente, agendamento_uuid)
    if agendamento is None:
        return None
    if agendamento.status != StatusAgendamento.CONCLUIDO:
        raise AvaliacaoInvalida("Só dá para avaliar depois do atendimento.")
    try:
        nota = int(nota)
    except (TypeError, ValueError):
        nota = None
    if nota not in NOTAS:
        raise AvaliacaoInvalida("Escolha de 1 a 5 estrelas.")
    comentario = normalizar_quebras(comentario or "")
    teto = parametro("AVALIACAO_COMENTARIO_MAX_CARACTERES")
    if len(comentario) > teto:
        raise AvaliacaoInvalida(f"O comentário pode ter até {teto} caracteres.")
    try:
        with transaction.atomic():
            return Avaliacao.objects.create(
                agendamento=agendamento, alvo=Avaliacao.Alvo.PET_SHOP, nota=nota, comentario=comentario
            )
    except IntegrityError:
        # O duplo toque, ou duas abas: a primeira vale (`avaliacao_uma_por_pet_e_alvo`).
        raise AvaliacaoInvalida(f"Você já avaliou o atendimento de {agendamento.pet.nome}.") from None
