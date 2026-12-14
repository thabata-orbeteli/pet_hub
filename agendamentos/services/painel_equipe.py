"""Painel da equipe — `docs/arch/telas.md` §17.11.18 (T-065).

Os números do bloco **"Hoje"** do back-office da dona: só leitura, a equipe
**só olha e liga** — quem confirma ou cancela o Pix é o dono, no painel dele.
Sem HTTP (§4.1): a view só escolhe o período e desenha.

⚠️ **Aqui não há `.para(membro)`, de propósito.** O painel é da PLATAFORMA e
cruza todas as empresas — é a única tela que pode, e por isso a porta é o
`contas.acesso.exige_superusuario` (superusuário). Nenhuma tela de fornecedor chama
este módulo: o isolamento do §16.1 continua valendo para elas.

**"Ainda não disponível"** (§17.11.18): bloco cuja origem de dado ainda não
existe diz o que falta e **nunca mostra zero** — zero quer dizer "não
aconteceu". `AINDA_NAO_DISPONIVEL` é a lista do que falta, e quem constrói a
origem tira a linha daqui junto (T-067, T-018/T-035, G120).
"""

import dataclasses
import datetime
import math
from collections import defaultdict

from django.db.models import Count, F, IntegerField, Prefetch, Q
from django.db.models.functions import Coalesce, TruncDate

from agendamentos.models import (
    Agendamento,
    AgendamentoEvento,
    BuscaSemResultado,
    Origem,
    Reserva,
    StatusAgendamento,
    TipoEvento,
)
from agendamentos.services.agenda_do_dia import prazo_do_pix
from agendamentos.services.cancelamento import valor_do_pix
from contas.models import PerfilCliente
from fornecedores.models import Fornecedor
from nucleo.parametros import parametro
from nucleo.tempo import agora, fuso_parede, instante_local
from regioes.models import Regiao

# O seletor "7 dias · 30 dias" de Clientes e Demanda (§17.11.18). O primeiro é o padrão.
PERIODOS_DIAS = (7, 30)

# Bloco (ou linha de bloco) sem origem de dado ainda → o que falta, na voz do
# mock (`painel-equipe.html` P2). A tarefa que constrói a origem apaga a linha.
AINDA_NAO_DISPONIVEL = {
    # A T-067 construiu a expiração, mas ela roda no worker, que ainda não sobe no
    # Render (G83, decisão na T-043): sem ele o número seria um zero falso.
    "expiradas": "Aparece quando o worker que expira o Pix (T-067) estiver rodando em produção (G83).",
    "fornecedores": (
        "Aparece quando as vagas abertas e o alerta de horizonte curto (T-018) e a "
        "confiabilidade (T-035) estiverem no ar."
    ),
    # O motor grava o log e o worker dá o sinal de vida; falta ligar os dois
    # blocos ao dado (G120, fechamento da E6).
    "mensagens": "Aparece quando este bloco for ligado ao log do motor (G120). Até lá, o log está no Admin.",
    "saude": (
        "Aparece quando este bloco for ligado ao sinal de vida e aos erros do worker (G120). "
        "Até lá, o /health/ diz só se o worker está de pé, não se as tarefas dele falham."
    ),
}

# "Reservas para hoje": as que estão de pé e já com o Pix confirmado. A que
# aguarda Pix está na linha própria; cancelada, expirada e não comparecimento
# também.
_STATUS_PARA_HOJE = (
    StatusAgendamento.AGENDADO,
    StatusAgendamento.EM_ANDAMENTO,
    StatusAgendamento.CONCLUIDO,
)

# "Cancelamentos, por quem cancelou" — pela ORIGEM, nunca pelo ator (§3.7.4,
# §4.6): é a origem que diz quem responde pelo cancelamento.
_POR_QUEM = {
    Origem.CLIENTE: "pelo cliente",
    Origem.FORNECEDOR: "pelo pet shop",
    Origem.PLATAFORMA: "pela plataforma",
    Origem.SISTEMA: "pelo sistema",
    # G61 — separada nos relatórios: não é o cliente nem o pet shop cancelando.
    Origem.MUDANCA_AGENDA_FORNECEDOR: "por mudança na agenda do pet shop",
}


def _janela_do_dia(dia):
    """O dia de PAREDE (§4.3) como intervalo `[00h, 00h do dia seguinte)` em UTC."""
    return (
        instante_local(dia, datetime.time.min),
        instante_local(dia + datetime.timedelta(days=1), datetime.time.min),
    )


def _dia_de_parede(momento):
    return momento.astimezone(fuso_parede()).date()


# ─── Hoje ───


@dataclasses.dataclass(frozen=True, slots=True)
class PixAguardando:
    """Uma reserva dentro do prazo do Pix, sem *"Recebi o Pix"* (P3)."""

    reserva: Reserva
    agendamentos: list
    valor_centavos: int
    expira_em: datetime.datetime
    minutos_restantes: int
    expirando: bool  # o selo amarelo: faltam `PIX_SELO_EXPIRANDO_MINUTOS` ou menos

    @property
    def inicio(self):
        return self.agendamentos[0].inicio

    @property
    def pets(self):
        return [agendamento.pet for agendamento in self.agendamentos]


def pix_aguardando(momento=None):
    """Reservas ainda dentro do prazo do Pix (`pix_expira_em`), com agendamento em
    `AGUARDANDO_PAGAMENTO` — de qualquer dia de atendimento —, **a que expira
    primeiro no topo** (`docs/arch/modelagem-dados.md` §3.7.3).

    O prazo conta da criação da reserva, e quem passou dele sai da lista: depois
    dos 20 min não há confirmação (§3.7.3). Quem leva a reserva a `EXPIRADO` é o
    worker (T-067, `expiracao_pix`); sem ele no ar ela some daqui sem aparecer em
    "Expiradas sem Pix" — por isso essa linha segue em `AINDA_NAO_DISPONIVEL`."""
    momento = momento or agora()
    selo = datetime.timedelta(minutes=parametro("PIX_SELO_EXPIRANDO_MINUTOS"))
    reservas = (
        Reserva.objects.filter(
            pix_expira_em__gt=momento,
            agendamentos__status=StatusAgendamento.AGUARDANDO_PAGAMENTO,
        )
        .distinct()
        .select_related("fornecedor", "cliente__user")
        .prefetch_related(
            Prefetch(
                "agendamentos",
                queryset=Agendamento.objects.select_related("pet").order_by("inicio", "id"),
            )
        )
        .order_by("pix_expira_em", "id")
    )
    lista = []
    for reserva in reservas:
        agendamentos = list(reserva.agendamentos.all())
        expira_em = prazo_do_pix(reserva)
        falta = expira_em - momento
        lista.append(
            PixAguardando(
                reserva=reserva,
                agendamentos=agendamentos,
                valor_centavos=valor_do_pix(reserva, agendamentos),  # A36: a conta única
                expira_em=expira_em,
                minutos_restantes=math.ceil(falta.total_seconds() / 60),
                expirando=falta <= selo,
            )
        )
    return lista


@dataclasses.dataclass(frozen=True, slots=True)
class Hoje:
    dia: datetime.date
    reservas_pet_movel: int
    reservas_pet_shop: int
    pix: list  # de `PixAguardando`, a que expira primeiro no topo
    expiradas: int
    cancelamentos: list  # [(rótulo "pelo cliente", n)], só as origens com algum
    nao_comparecimentos: int

    @property
    def reservas(self):
        return self.reservas_pet_movel + self.reservas_pet_shop

    @property
    def total_cancelamentos(self):
        return sum(n for _, n in self.cancelamentos)


def _transicoes_do_dia(para_status, inicio, fim):
    return AgendamentoEvento.objects.filter(
        tipo=TipoEvento.TRANSICAO,
        para_status=para_status,
        criado_em__gte=inicio,
        criado_em__lt=fim,
    )


def _reservas(eventos):
    """Conta RESERVAS, não pets: dois pets cancelados na mesma reserva = 1."""
    return eventos.aggregate(n=Count("agendamento__reserva_id", distinct=True))["n"]


def hoje(momento=None):
    """O bloco "Hoje" (P1). Duas réguas, cada uma dita no nome:
    - **"Reservas para hoje"** é o atendimento marcado para hoje, Pix confirmado;
    - **expiradas, cancelamentos e não comparecimentos** são o que ACONTECEU hoje —
      a transição gravada hoje no log (§3.7.5), qualquer que seja o dia do atendimento.

    Tudo contado por reserva."""
    momento = momento or agora()
    dia = _dia_de_parede(momento)
    inicio, fim = _janela_do_dia(dia)

    por_tipo = dict(
        Reserva.objects.filter(
            agendamentos__inicio__gte=inicio,
            agendamentos__inicio__lt=fim,
            agendamentos__status__in=_STATUS_PARA_HOJE,
        )
        .values("fornecedor__tipo")
        .annotate(n=Count("id", distinct=True))
        .order_by()
        .values_list("fornecedor__tipo", "n")
    )
    canceladas = dict(
        _transicoes_do_dia(StatusAgendamento.CANCELADO, inicio, fim)
        .values("origem")
        .annotate(n=Count("agendamento__reserva_id", distinct=True))
        .order_by()
        .values_list("origem", "n")
    )
    return Hoje(
        dia=dia,
        reservas_pet_movel=por_tipo.get(Fornecedor.Tipo.MOVEL, 0),
        reservas_pet_shop=por_tipo.get(Fornecedor.Tipo.FIXO, 0),
        pix=pix_aguardando(momento),
        expiradas=_reservas(_transicoes_do_dia(StatusAgendamento.EXPIRADO, inicio, fim)),
        cancelamentos=[(rotulo, canceladas[origem]) for origem, rotulo in _POR_QUEM.items() if canceladas.get(origem)],
        nao_comparecimentos=_reservas(_transicoes_do_dia(StatusAgendamento.NAO_COMPARECEU, inicio, fim)),
    )


# ─── Fornecedores ───


def fornecedores_ativos():
    """"{n} ativos no piloto" = `APROVADO` (T-069) — o resto do bloco espera a T-018 e a T-035."""
    return Fornecedor.objects.filter(status=Fornecedor.Status.APROVADO).count()


# ─── Clientes ───

NOVO_NO_APP = "Novo no app"
NOVO_NO_PET_SHOP = "Novo no pet shop"
RECORRENTE = "Recorrente"


@dataclasses.dataclass(frozen=True, slots=True)
class LinhaCliente:
    """Uma linha por tutor e pet shop (P5)."""

    cliente: PerfilCliente
    fornecedor: Fornecedor
    concluidos_ali: int  # reservas com atendimento concluído ali, desde o início
    cliente_do_app: bool  # tem atendimento concluído em OUTRO pet shop

    @property
    def classificacao(self):
        if self.concluidos_ali >= 2:
            return RECORRENTE
        return NOVO_NO_PET_SHOP if self.cliente_do_app else NOVO_NO_APP


@dataclasses.dataclass(frozen=True, slots=True)
class Clientes:
    dias: int
    linhas: list

    def _contar(self, classificacao):
        return sum(1 for linha in self.linhas if linha.classificacao == classificacao)

    @property
    def novos_no_app(self):
        return self._contar(NOVO_NO_APP)

    @property
    def novos_no_pet_shop(self):
        return self._contar(NOVO_NO_PET_SHOP)

    @property
    def recorrentes(self):
        return self._contar(RECORRENTE)


def clientes(dias, momento=None):
    """O bloco "Clientes" (§17.11.18, P5). **O período escolhe quem aparece**
    (atendimento concluído com início nos últimos `dias` dias); **a
    classificação olha o histórico inteiro**.

    - **Recorrente** = 2+ atendimentos concluídos no mesmo pet shop, contando
      **por reserva** — dois pets na mesma reserva = 1;
    - **"Cliente do app"** = tem atendimento concluído em outro pet shop;
    - cancelado, expirado e não comparecimento não contam: só `CONCLUIDO`."""
    momento = momento or agora()
    concluidos = Agendamento.objects.filter(status=StatusAgendamento.CONCLUIDO)
    pares = set(
        concluidos.filter(inicio__gte=momento - datetime.timedelta(days=dias))
        .values_list("reserva__cliente_id", "reserva__fornecedor_id")
        .distinct()
    )
    if not pares:
        return Clientes(dias=dias, linhas=[])

    ids_clientes = {cliente_id for cliente_id, _ in pares}
    por_par = {}
    pet_shops_do_cliente = defaultdict(set)
    for cliente_id, fornecedor_id, n in (
        concluidos.filter(reserva__cliente_id__in=ids_clientes)
        .values("reserva__cliente_id", "reserva__fornecedor_id")
        .annotate(n=Count("reserva_id", distinct=True))
        .order_by()
        .values_list("reserva__cliente_id", "reserva__fornecedor_id", "n")
    ):
        por_par[cliente_id, fornecedor_id] = n
        pet_shops_do_cliente[cliente_id].add(fornecedor_id)

    perfis = PerfilCliente.objects.select_related("user").in_bulk(ids_clientes)
    fornecedores = Fornecedor.objects.in_bulk({fornecedor_id for _, fornecedor_id in pares})
    linhas = [
        LinhaCliente(
            cliente=perfis[cliente_id],
            fornecedor=fornecedores[fornecedor_id],
            concluidos_ali=por_par[cliente_id, fornecedor_id],
            cliente_do_app=bool(pet_shops_do_cliente[cliente_id] - {fornecedor_id}),
        )
        for cliente_id, fornecedor_id in pares
    ]
    linhas.sort(key=lambda linha: (nome_do_tutor(linha.cliente).casefold(), linha.fornecedor.nome.casefold()))
    return Clientes(dias=dias, linhas=linhas)


def nome_do_tutor(cliente):
    """O nome da conta; sem nome, o login (o e-mail) — a conta do tutor (T-014)
    ainda não pede nome. A conta excluída é *"Conta excluída"* (T-042)."""
    return cliente.user.nome_de_exibicao()


# ─── Demanda ───


def _buscas_por_cidade(desde):
    """`BuscaSemResultado` (T-057) desde `desde`, somadas na CIDADE: a busca de
    um bairro conta na cidade dele. Só a região, nunca o CEP (§16)."""
    return BuscaSemResultado.objects.filter(criado_em__gte=desde).annotate(
        cidade_id=Coalesce(F("regiao__pai_id"), F("regiao_id"), output_field=IntegerField())
    )


def demanda(dias, momento=None):
    """O bloco "Demanda": buscas sem resultado por cidade, nos últimos `dias`
    dias, a de mais busca no topo. As cidades ativas sem busca aparecem com 0 —
    aqui zero é verdade: a contagem existe desde a T-057."""
    momento = momento or agora()
    contagem = dict(
        _buscas_por_cidade(momento - datetime.timedelta(days=dias))
        .values("cidade_id")
        .annotate(n=Count("id"))
        .order_by()
        .values_list("cidade_id", "n")
    )
    cidades = Regiao.objects.filter(Q(tipo=Regiao.Tipo.CIDADE, ativa=True) | Q(pk__in=contagem))
    linhas = [(cidade, contagem.get(cidade.pk, 0)) for cidade in cidades]
    linhas.sort(key=lambda linha: (-linha[1], linha[0].nome.casefold()))
    return linhas


def demanda_por_dia(dias, momento=None):
    """A lista detalhada da Demanda: `[(dia, [(cidade, n), ...]), ...]`, do dia
    mais recente ao mais antigo, só os dias e cidades com busca. O dia é o de
    PAREDE (§4.3)."""
    momento = momento or agora()
    linhas = list(
        _buscas_por_cidade(momento - datetime.timedelta(days=dias))
        .annotate(dia=TruncDate("criado_em", tzinfo=fuso_parede()))
        .values("dia", "cidade_id")
        .annotate(n=Count("id"))
        .order_by()
        .values_list("dia", "cidade_id", "n")
    )
    cidades = Regiao.objects.in_bulk({cidade_id for _, cidade_id, _ in linhas})
    por_dia = defaultdict(list)
    for dia, cidade_id, n in linhas:
        por_dia[dia].append((cidades[cidade_id], n))
    return [
        (dia, sorted(por_dia[dia], key=lambda linha: (-linha[1], linha[0].nome.casefold())))
        for dia in sorted(por_dia, reverse=True)
    ]
