"""Cálculo de disponibilidade do fornecedor FIXO — §3.5.3, §10.8 D2.

Exceção legítima ao ORM citada em §2.3: quatro queries (profissionais, regras
do dia, bloqueios e agendamentos que tocam o dia) e o cálculo em Python.
Nada de HTTP (§4.1) — a E2.4 e o worker chamam daqui.

Hora de regra é PAREDE no fuso do projeto; a conversão para UTC acontece
uma vez por candidato, no fim (§4.3). O dia LOCAL define a janela.

Escopo por `fornecedor` explícito, não `.para(membro)`: quem chama é o fluxo
do cliente (busca e reserva), sem `Membro` — mesmo desenho de
`fornecedores.services`. O `.para()` do §16.1 é da tela do painel.
"""

import dataclasses
import datetime
from collections import defaultdict

from django.db import transaction

from agendamentos.models import STATUS_ATIVOS, Agendamento, Bloqueio, RegraDisponibilidade
from fornecedores.models import MINUTOS_DA_GRADE, Fornecedor, Profissional
from fornecedores.services import TipoFornecedorInvalido
from nucleo.tempo import fuso_parede, instante_local


class ProfissionalInvalido(Exception):
    """Regra/bloqueio de profissional de outro fornecedor, ou que não ATENDE.
    Regra entre tabelas: não cabe em CHECK (§4.19)."""


class DuracaoForaDaGrade(Exception):
    """§3.5.1 — a duração já chega arredondada para cima na grade (§3.4.3);
    aqui ela precisa ser múltiplo de 30 e maior que zero."""


class BloqueioComReserva(Exception):
    """§3.5.3 "agenda livre, reserva travada" (§10.9 E): bloqueio em cima de
    agendamento ativo é recusado — fechar horário COM reserva é "fechar o dia"
    (`cancelamentos.md` §5.1), com notificação e estorno, fora desta etapa."""


@dataclasses.dataclass(frozen=True, slots=True)
class HorarioLivre:
    """Um início livre na grade e quem pode atendê-lo, por ordem de cadastro
    (id) — a regra de escolha da §10.8 D1: a E2.4 pega `profissionais[0]`."""

    inicio: datetime.datetime  # UTC (§4.3)
    profissionais: list[Profissional]


# ─── Validação entre tabelas (§4.19: não cabe em CHECK) ───


def validar_declaracao(fornecedor, profissional=None):
    """Vale para `RegraDisponibilidade` e `Bloqueio`: só em fornecedor FIXO
    (no móvel a `ParadaMovel` faz esse papel, §3.5.5.1); e o profissional,
    quando há, é do mesmo fornecedor e ATENDE (§3.2 — quem dirige não dá
    banho, não tem jornada de atendimento)."""
    if fornecedor.tipo != Fornecedor.Tipo.FIXO:
        raise TipoFornecedorInvalido(
            "Regra de disponibilidade e bloqueio só existem em fornecedor fixo (§3.5.3)."
        )
    if profissional is not None:
        if profissional.fornecedor_id != fornecedor.id:
            raise ProfissionalInvalido("O profissional é de outro fornecedor.")
        if profissional.funcao != Profissional.Funcao.ATENDE:
            raise ProfissionalInvalido("Só quem ATENDE tem disponibilidade — motorista não dá banho (§3.2).")


def criar_regra_disponibilidade(fornecedor, dia_semana, hora_inicio, hora_fim, profissional=None):
    validar_declaracao(fornecedor, profissional)
    return RegraDisponibilidade.objects.create(
        fornecedor=fornecedor,
        profissional=profissional,
        dia_semana=dia_semana,
        hora_inicio=hora_inicio,
        hora_fim=hora_fim,
    )


def _travar_profissionais(fornecedor, profissional):
    """§10.9 E — FOR UPDATE no profissional do bloqueio, ou em TODOS os ATENDE
    ativos da loja (por id) quando o bloqueio é da loja inteira. É o mesmo
    registro que `criar_reserva` trava antes de inserir: os dois se serializam,
    e quem chega depois enxerga o que o outro comitou."""
    travados = Profissional.objects.select_for_update().order_by("id")
    if profissional is not None:
        return list(travados.filter(pk=profissional.pk))
    return list(travados.filter(fornecedor=fornecedor, funcao=Profissional.Funcao.ATENDE, ativo=True))


@transaction.atomic
def conferir_bloqueio(bloqueio):
    """Tudo que decide se `bloqueio` pode ser salvo assim, SEM salvar: valida a
    declaração, trava (E) e recusa se há agendamento em STATUS_ATIVOS dentro de
    `[inicio, fim)` — do profissional, ou de qualquer um da loja quando o
    bloqueio é da loja. O form do Admin chama só isto, dentro da transação da
    view; `salvar_bloqueio` é isto + save."""
    validar_declaracao(bloqueio.fornecedor, bloqueio.profissional)
    _travar_profissionais(bloqueio.fornecedor, bloqueio.profissional)
    ocupados = Agendamento.objects.filter(status__in=STATUS_ATIVOS, inicio__lt=bloqueio.fim, fim__gt=bloqueio.inicio)
    if bloqueio.profissional_id is not None:
        ocupados = ocupados.filter(profissional_id=bloqueio.profissional_id)
    else:
        ocupados = ocupados.filter(profissional__fornecedor_id=bloqueio.fornecedor_id)
    if ocupados.exists():
        raise BloqueioComReserva(
            "Há atendimento marcado nesse período — remarque ou cancele antes de bloquear o horário."
        )
    return bloqueio


@transaction.atomic
def salvar_bloqueio(bloqueio):
    """Criação e edição — editar o intervalo é a mesma corrida com a reserva."""
    conferir_bloqueio(bloqueio)
    bloqueio.save()
    return bloqueio


def criar_bloqueio(fornecedor, inicio, fim, motivo="", profissional=None):
    return salvar_bloqueio(
        Bloqueio(fornecedor=fornecedor, profissional=profissional, inicio=inicio, fim=fim, motivo=motivo)
    )


# ─── O cálculo ───


def horarios_livres_fixo(fornecedor, data_local, duracao_minutos, *, ignorar=()):
    """Para cada início livre na grade do dia LOCAL, o início em UTC e os
    profissionais livres nele, por ordem de cadastro (id). Só inícios com
    pelo menos um profissional livre entram na lista.

    `ignorar`: ids de `Agendamento` que não ocupam ninguém neste cálculo — os
    que a remarcação está movendo (T-027). Sem isso, mover o Thor das 10h para
    as 10h30 com a Amanda esbarraria no próprio horário velho.

    §10.8 D2, por profissional ATENDE ativo do fornecedor:
    - com regra própria no dia da semana, valem SÓ as dele; sem, vale a da loja;
    - o atendimento inteiro `[inicio, inicio + duracao)` cabe dentro de UMA
      regra — não atravessa o intervalo entre duas (9–12 e 13–18);
    - descontam-se os `Bloqueio` dele e os da loja inteira, e os `Agendamento`
      em `STATUS_ATIVOS` — sobreposição meio-aberta `[)`, a mesma semântica da
      constraint `profissional_sem_sobreposicao` (§10.2).
    """
    if fornecedor.tipo != Fornecedor.Tipo.FIXO:
        raise TipoFornecedorInvalido("Disponibilidade derivada é do fornecedor fixo; no móvel é a vaga (§3.5.5.1).")
    if duracao_minutos <= 0 or duracao_minutos % MINUTOS_DA_GRADE:
        raise DuracaoForaDaGrade(f"Duração de {duracao_minutos} min não é múltiplo de {MINUTOS_DA_GRADE} (§3.5.1).")
    duracao = datetime.timedelta(minutes=duracao_minutos)
    fuso = fuso_parede()
    janela_inicio = instante_local(data_local, datetime.time.min)
    janela_fim = instante_local(data_local + datetime.timedelta(days=1), datetime.time.min)

    # Quatro queries; o resto é Python.
    profissionais = list(
        fornecedor.profissionais.filter(ativo=True, funcao=Profissional.Funcao.ATENDE).order_by("id")
    )
    regras = RegraDisponibilidade.objects.filter(fornecedor=fornecedor, dia_semana=data_local.weekday())
    bloqueios = Bloqueio.objects.filter(fornecedor=fornecedor, inicio__lt=janela_fim, fim__gt=janela_inicio)
    ocupacoes = Agendamento.objects.filter(
        profissional__in=profissionais,
        status__in=STATUS_ATIVOS,
        inicio__lt=janela_fim,
        fim__gt=janela_inicio,
    ).exclude(pk__in=ignorar).only("profissional_id", "inicio", "fim")

    regras_por_dono = defaultdict(list)  # None = a loja
    for regra in regras:
        regras_por_dono[regra.profissional_id].append(regra)
    intervalos_ocupados = defaultdict(list)  # None = bloqueio da loja inteira
    for bloqueio in bloqueios:
        intervalos_ocupados[bloqueio.profissional_id].append((bloqueio.inicio, bloqueio.fim))
    for ocupacao in ocupacoes:
        intervalos_ocupados[ocupacao.profissional_id].append((ocupacao.inicio, ocupacao.fim))

    livres = defaultdict(list)  # inicio em UTC → profissionais, já por id; só entra quem está livre
    for profissional in profissionais:
        regras_dele = regras_por_dono.get(profissional.id) or regras_por_dono.get(None, [])
        ocupado = intervalos_ocupados.get(None, []) + intervalos_ocupados.get(profissional.id, [])
        inicios_dele = set()  # duas regras sobrepostas do mesmo dono contam uma vez
        for regra in regras_dele:
            for inicio, fim in _candidatos(data_local, regra, duracao, fuso):
                if inicio in inicios_dele:
                    continue
                if not any(o_inicio < fim and o_fim > inicio for o_inicio, o_fim in ocupado):
                    inicios_dele.add(inicio)
                    livres[inicio].append(profissional)
    return [HorarioLivre(inicio, profs) for inicio, profs in sorted(livres.items())]


def _candidatos(data_local, regra, duracao, fuso):
    """Inícios na grade dentro de UMA regra: `[inicio, inicio + duracao)` ⊆
    `[hora_inicio, hora_fim)`. Anda em hora de parede; converte cada
    candidato para UTC só ao devolver (§4.3)."""
    inicio = datetime.datetime.combine(data_local, regra.hora_inicio, tzinfo=fuso)
    fim_da_regra = datetime.datetime.combine(data_local, regra.hora_fim, tzinfo=fuso)
    while inicio + duracao <= fim_da_regra:
        yield inicio.astimezone(datetime.UTC), (inicio + duracao).astimezone(datetime.UTC)
        inicio += datetime.timedelta(minutes=MINUTOS_DA_GRADE)
