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

from agendamentos.models import STATUS_ATIVOS, Agendamento, Bloqueio, RegraDisponibilidade
from fornecedores.models import Fornecedor, Profissional
from fornecedores.services import TipoFornecedorInvalido
from nucleo.tempo import fuso_parede

# §3.5.1 — o passo da grade. Estrutura, não parâmetro de negócio (§4.12): é o
# mesmo 30 do CHECK `regra_disponibilidade_na_grade`.
PASSO_DA_GRADE = datetime.timedelta(minutes=30)


class ProfissionalInvalido(Exception):
    """Regra/bloqueio de profissional de outro fornecedor, ou que não ATENDE.
    Regra entre tabelas: não cabe em CHECK (§4.19)."""


class DuracaoForaDaGrade(Exception):
    """§3.5.1 — a duração já chega arredondada para cima na grade (§3.4.3);
    aqui ela precisa ser múltiplo de 30 e maior que zero."""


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


def criar_bloqueio(fornecedor, inicio, fim, motivo="", profissional=None):
    validar_declaracao(fornecedor, profissional)
    return Bloqueio.objects.create(
        fornecedor=fornecedor, profissional=profissional, inicio=inicio, fim=fim, motivo=motivo
    )


# ─── O cálculo ───


def horarios_livres_fixo(fornecedor, data_local, duracao_minutos):
    """Para cada início livre na grade do dia LOCAL, o início em UTC e os
    profissionais livres nele, por ordem de cadastro (id). Só inícios com
    pelo menos um profissional livre entram na lista.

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
    if duracao_minutos <= 0 or duracao_minutos % 30:
        raise DuracaoForaDaGrade(f"Duração de {duracao_minutos} min não é múltiplo de 30 (§3.5.1).")
    duracao = datetime.timedelta(minutes=duracao_minutos)
    fuso = fuso_parede()
    janela_inicio = _instante(data_local, datetime.time.min, fuso)
    janela_fim = _instante(data_local + datetime.timedelta(days=1), datetime.time.min, fuso)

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
    ).only("profissional_id", "inicio", "fim")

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


def _instante(data_local, hora, fuso):
    """Hora de parede numa data local → instante em UTC (§4.3)."""
    return datetime.datetime.combine(data_local, hora, tzinfo=fuso).astimezone(datetime.UTC)


def _candidatos(data_local, regra, duracao, fuso):
    """Inícios na grade dentro de UMA regra: `[inicio, inicio + duracao)` ⊆
    `[hora_inicio, hora_fim)`. Anda em hora de parede; converte cada
    candidato para UTC só ao devolver (§4.3)."""
    inicio = datetime.datetime.combine(data_local, regra.hora_inicio, tzinfo=fuso)
    fim_da_regra = datetime.datetime.combine(data_local, regra.hora_fim, tzinfo=fuso)
    while inicio + duracao <= fim_da_regra:
        yield inicio.astimezone(datetime.UTC), (inicio + duracao).astimezone(datetime.UTC)
        inicio += PASSO_DA_GRADE
