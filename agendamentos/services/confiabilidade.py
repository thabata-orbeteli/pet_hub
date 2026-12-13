"""Minha confiabilidade — T-035 (`cancelamentos.md` §8 estágio 1, §8.1, §9 ·
`docs/arch/telas.md` §17.11.17 · mock `painel-fechar-relatorio-confiabilidade.html` Sa–Sc, S2).

**Estágio 1 da escada** (§8): medir e mostrar ao próprio fornecedor. Sem alerta, sem
exibição pública, sem punição no piloto.

**Sempre pela origem, nunca pelo ator** (§9, §3.7.4): *"Cancelados por você"* é o
cancelamento de origem `FORNECEDOR` clicado pelo pet shop; *"Clientes que recusaram por
atraso"* é a origem `FORNECEDOR` clicada pelo tutor (§7.3). O pedido de remarcação
(`MUDANCA_AGENDA_FORNECEDOR`) e a falta de pagamento (origem `CLIENTE`) ficam fora.

**A base** (*"Atendimentos"*): os pets com horário combinado no período (o `inicio` até
agora), menos o `EXPIRADO` e o cancelado antes do Pix por outro que não o pet shop —
esses nunca foram atendimento. **O pet que o pet shop cancelou entra pelo dia em que
cancelou**, como o numerador: fechar hoje um dia da semana que vem não pode dar mais de
100%.

**O atraso, pelo tipo** (decisão da Thábata, 13/12/2026), a partir de
`CONFIABILIDADE_ATRASO_MINUTOS`:
- Pet Móvel: a chegada ou o início, o que vier primeiro, menos o combinado — a van é que
  vai até o pet;
- Pet Shop: o início menos o mais tarde entre o combinado e a chegada do pet — o pet que
  chegou tarde não é atraso da loja.

Sem HTTP (§4.1).
"""

import dataclasses
import datetime
import decimal

from django.db.models import Avg, Count, Q
from django.db.models.fields.json import KT

from agendamentos.models import (
    Agendamento,
    AgendamentoEvento,
    AtorTipo,
    Avaliacao,
    FechamentoAgenda,
    Origem,
    StatusAgendamento,
    TipoEvento,
)
from fornecedores.models import Fornecedor
from nucleo.parametros import parametro
from nucleo.tempo import agora, fuso_parede, hora_parede

PERIODOS = (30, 90)


@dataclasses.dataclass(frozen=True, slots=True)
class Contagem:
    quantidade: int
    base: int

    @property
    def percentual(self):
        """Uma casa, com vírgula: `1,7%`. Sem base, `None` — a tela não inventa 0%."""
        if not self.base:
            return None
        valor = (decimal.Decimal(self.quantidade) * 100 / self.base).quantize(
            decimal.Decimal("0.1"), rounding=decimal.ROUND_HALF_UP
        )
        return f"{str(valor).replace('.', ',')}%"


@dataclasses.dataclass(frozen=True, slots=True)
class LinhaDoFechamento:
    fechamento: FechamentoAgenda
    pets: int

    @property
    def quando(self):
        """`17/11 · dia todo` · `02/10 · das 14h às 16h` (Sa: *"Seus cancelamentos"*)."""
        f = self.fechamento
        data = f"{f.inicio.astimezone(fuso_parede()):%d/%m}"
        if f.dia_todo:
            return f"{data} · dia todo"
        return f"{data} · das {hora_parede(f.inicio)} às {hora_parede(f.fim)}"


@dataclasses.dataclass(frozen=True, slots=True)
class Confiabilidade:
    dias: int
    atendimentos: int
    cancelados_por_voce: Contagem
    recusas_por_atraso: Contagem
    atrasos: Contagem
    atraso_minutos: int
    fechamentos: tuple  # `LinhaDoFechamento`, do mais recente
    nota: decimal.Decimal | None
    avaliacoes: int

    @property
    def nota_texto(self):
        """`4,8` — uma casa, com vírgula; sempre ao lado da quantidade (C10)."""
        return None if self.nota is None else str(self.nota).replace(".", ",")


def _cancelamentos(fornecedor, desde, ate):
    return AgendamentoEvento.objects.filter(
        agendamento__reserva__fornecedor=fornecedor,
        tipo=TipoEvento.TRANSICAO,
        para_status=StatusAgendamento.CANCELADO,
        criado_em__gte=desde,
        criado_em__lt=ate,
    )


def _pelo_pet_shop():
    return Q(origem=Origem.FORNECEDOR, ator_tipo=AtorTipo.FORNECEDOR)


def _atrasado(agendamento, tipo, limite):
    combinado = agendamento.inicio
    if tipo == Fornecedor.Tipo.MOVEL:
        momentos = [m for m in (agendamento.chegada_real, agendamento.inicio_real) if m is not None]
        if not momentos:
            return False
        atraso = min(momentos) - combinado
    else:
        if agendamento.inicio_real is None:
            return False
        atraso = agendamento.inicio_real - max(combinado, agendamento.chegada_real or combinado)
    return atraso >= limite


def confiabilidade(fornecedor, dias, momento=None):
    """Os números dos últimos `dias` dias, até `momento`."""
    momento = momento or agora()
    desde = momento - datetime.timedelta(days=dias)
    cancelados = _cancelamentos(fornecedor, desde, momento)
    por_voce = list(cancelados.filter(_pelo_pet_shop()).order_by().values_list("agendamento_id", flat=True).distinct())
    recusas = (
        cancelados.filter(origem=Origem.FORNECEDOR, ator_tipo=AtorTipo.CLIENTE)
        .order_by()
        .values("agendamento_id")
        .distinct()
        .count()
    )

    # A base: pelo combinado, menos o que nunca foi atendimento e o que o pet shop
    # cancelou (que entra pelo dia do cancelamento, logo abaixo).
    antes_do_pix_por_outro = AgendamentoEvento.objects.filter(
        tipo=TipoEvento.TRANSICAO,
        para_status=StatusAgendamento.CANCELADO,
        de_status=StatusAgendamento.AGUARDANDO_PAGAMENTO,
    ).exclude(origem=Origem.FORNECEDOR)
    cancelados_pelo_pet_shop = AgendamentoEvento.objects.filter(
        _pelo_pet_shop(), tipo=TipoEvento.TRANSICAO, para_status=StatusAgendamento.CANCELADO
    )
    no_periodo = (
        Agendamento.objects.filter(reserva__fornecedor=fornecedor, inicio__gte=desde, inicio__lt=momento)
        .exclude(status=StatusAgendamento.EXPIRADO)
        .exclude(pk__in=antes_do_pix_por_outro.values("agendamento_id"))
        .exclude(pk__in=cancelados_pelo_pet_shop.values("agendamento_id"))
    )
    atendimentos = no_periodo.count() + len(por_voce)

    limite = datetime.timedelta(minutes=parametro("CONFIABILIDADE_ATRASO_MINUTOS"))
    atrasos = sum(
        _atrasado(a, fornecedor.tipo, limite)
        for a in no_periodo.filter(Q(inicio_real__isnull=False) | Q(chegada_real__isnull=False)).only(
            "inicio", "chegada_real", "inicio_real"
        )
    )

    fechamentos = (
        FechamentoAgenda.objects.filter(fornecedor=fornecedor, criado_em__gte=desde, criado_em__lt=momento)
        .select_related("fornecedor")
        .order_by("-criado_em", "-id")
    )
    pets_por_fechamento = dict(
        cancelados.filter(dados__has_key="fechamento")
        .annotate(chave=KT("dados__fechamento"))
        .order_by()
        .values("chave")
        .annotate(n=Count("agendamento_id", distinct=True))
        .values_list("chave", "n")
    )
    resumo = Avaliacao.objects.filter(
        agendamento__reserva__fornecedor=fornecedor, alvo=Avaliacao.Alvo.PET_SHOP
    ).aggregate(media=Avg("nota"), quantidade=Count("id"))
    nota = None
    if resumo["quantidade"]:
        nota = decimal.Decimal(str(resumo["media"])).quantize(decimal.Decimal("0.1"), rounding=decimal.ROUND_HALF_UP)
    return Confiabilidade(
        dias=dias,
        atendimentos=atendimentos,
        cancelados_por_voce=Contagem(len(por_voce), atendimentos),
        recusas_por_atraso=Contagem(recusas, atendimentos),
        atrasos=Contagem(atrasos, atendimentos),
        atraso_minutos=parametro("CONFIABILIDADE_ATRASO_MINUTOS"),
        fechamentos=tuple(LinhaDoFechamento(f, pets_por_fechamento.get(str(f.uuid), 0)) for f in fechamentos),
        nota=nota,
        avaliacoes=resumo["quantidade"],
    )
