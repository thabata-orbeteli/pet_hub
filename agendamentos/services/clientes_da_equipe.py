"""Clientes no back-office — a busca e a ficha (T-073 · `docs/arch/telas.md`
§17.11.19 item 22 · `painel-equipe.html` P18, P19).

- **Busca por nome ou telefone.** Na lista, o telefone vai **mascarado**
  (*"(11) •••••-1188"*); **completo só na ficha** (nota do P18).
- **A ficha** mostra os pets, as reservas (próximas, concluídas, canceladas pelo
  cliente, não comparecimentos) e os pet shops usados (P19). Bloquear e o
  histórico de ações do cliente são step 2 (§17.11.19 item 19): o modelo não tem
  ação administrativa sobre cliente no MVP, e a ficha não inventa uma.

**Sem escopo de empresa** — cruza todos os tutores, como o painel da equipe. Quem
chama é a view protegida por `exige_superusuario` (a ficha do cliente → 403 para
quem não é da equipe, "Pronto quando" da T-073); nenhuma tela de fornecedor lê
daqui (§16.1).

Conta excluída (T-042) aparece como *"Conta excluída"*, sem e-mail nem telefone: a
exclusão anonimizou o que identificava a pessoa (§16.4) e a ficha não traz de volta.
"""

import dataclasses
import datetime
import re

from django.db.models import Count, Min, Q

from contas.models import PREFIXO_CONTA_EXCLUIDA, PerfilCliente
from nucleo.tempo import agora
from pets.models import Pet

from ..models import Agendamento, AgendamentoEvento, Origem, StatusAgendamento, TipoEvento

# Uma página de resultados: a busca é para achar uma pessoa, não para listar a base.
LIMITE_DA_BUSCA = 50
# Menos que isso acharia metade da base ("a", "11") — a tela pede mais.
MINIMO_DE_LETRAS = 2
MINIMO_DE_DIGITOS = 4

# O que ainda vai acontecer: o horário marcado, com ou sem o Pix confirmado.
_STATUS_PROXIMOS = (StatusAgendamento.AGUARDANDO_PAGAMENTO, StatusAgendamento.AGENDADO)


def celular_mascarado(telefone):
    """`11988771188` → `(11) •••••-1188` — o DDD e os 4 últimos dígitos. O que não
    tem dígitos bastantes sai vazio, nunca adivinhado."""
    digitos = re.sub(r"\D", "", telefone or "")
    if len(digitos) < 6:
        return ""
    return f"({digitos[:2]}) •••••-{digitos[-4:]}"


@dataclasses.dataclass(frozen=True, slots=True)
class ResultadoDaBusca:
    termo: str
    curto: bool  # o termo tem pouco para buscar — a tela pede mais
    clientes: list  # `LinhaDaBusca`
    mais_que_o_limite: bool


@dataclasses.dataclass(frozen=True, slots=True)
class LinhaDaBusca:
    cliente: PerfilCliente
    nome: str
    celular: str  # mascarado
    pets: list  # nomes
    reservas: int


def _sem_excluidas(consulta):
    """A mesma regra de `Usuario.conta_excluida`: inativa e com o nome neutro."""
    return consulta.exclude(user__is_active=False, user__username__startswith=PREFIXO_CONTA_EXCLUIDA)


def buscar(termo):
    """Nome (qualquer parte do nome ou do sobrenome) ou telefone (qualquer sequência
    de 4+ dígitos). Conta excluída não aparece na busca: não tem mais nome nem
    telefone que a identifique (§16.4)."""
    termo = " ".join((termo or "").split())[:100]
    digitos = re.sub(r"\D", "", termo)
    so_numero = bool(termo) and not re.sub(r"[\d\s()+\-.]", "", termo)
    if so_numero:
        curto = len(digitos) < MINIMO_DE_DIGITOS
        filtro = Q(telefone__contains=digitos)
    else:
        curto = len(termo) < MINIMO_DE_LETRAS
        filtro = Q()
        for palavra in termo.split():
            filtro &= Q(user__first_name__icontains=palavra) | Q(user__last_name__icontains=palavra)
    if curto:
        return ResultadoDaBusca(termo=termo, curto=True, clientes=[], mais_que_o_limite=False)

    consulta = (
        _sem_excluidas(PerfilCliente.objects.filter(filtro))
        .select_related("user")
        .annotate(n_reservas=Count("reservas", distinct=True))
        .order_by("user__first_name", "user__last_name", "id")
    )
    perfis = list(consulta[: LIMITE_DA_BUSCA + 1])
    mais = len(perfis) > LIMITE_DA_BUSCA
    perfis = perfis[:LIMITE_DA_BUSCA]
    nomes_dos_pets = _pets_por_cliente([p.pk for p in perfis])
    return ResultadoDaBusca(
        termo=termo,
        curto=False,
        clientes=[
            LinhaDaBusca(
                cliente=p,
                nome=p.user.nome_de_exibicao(),
                celular=celular_mascarado(p.telefone),
                pets=nomes_dos_pets.get(p.pk, []),
                reservas=p.n_reservas,
            )
            for p in perfis
        ],
        mais_que_o_limite=mais,
    )


def _pets_por_cliente(ids):
    pets = {}
    for cliente_id, nome in Pet.objects.filter(cliente_id__in=ids).order_by("nome", "id").values_list(
        "cliente_id", "nome"
    ):
        pets.setdefault(cliente_id, []).append(nome)
    return pets


# ─── A ficha (P19) ───


@dataclasses.dataclass(frozen=True, slots=True)
class PetShopUsado:
    nome: str
    atendimentos: int  # reservas com atendimento concluído ali


@dataclasses.dataclass(frozen=True, slots=True)
class FichaDoCliente:
    cliente: PerfilCliente
    excluida: bool
    nome: str
    celular: str  # completo — só a ficha mostra
    email: str
    desde: datetime.datetime
    pets: list
    proximas: list  # o início de cada reserva que ainda vai acontecer, em ordem
    concluidas: int
    canceladas_pelo_cliente: int
    nao_comparecimentos: int
    pet_shops: list  # `PetShopUsado`, o mais usado primeiro


def ficha(cliente, momento=None):
    """Tudo contado **por reserva** (dois pets na mesma reserva = 1), como o resto
    do painel da equipe (§17.11.18) — menos o não comparecimento, que é por pet
    (`cancelamentos.md` §4: cada pet tem o seu)."""
    momento = momento or agora()
    user = cliente.user
    agendamentos = Agendamento.objects.filter(reserva__cliente=cliente)

    proximas = (
        agendamentos.filter(status__in=_STATUS_PROXIMOS, inicio__gte=momento)
        .values("reserva_id")
        .annotate(primeiro=Min("inicio"))
        .order_by("primeiro")
        .values_list("primeiro", flat=True)
    )
    concluidos = agendamentos.filter(status=StatusAgendamento.CONCLUIDO)
    # "Canceladas pelo cliente" pela ORIGEM, nunca pelo ator (§3.7.4, §4.6) — a mesma
    # régua do "Cancelamentos, por quem cancelou" do painel da equipe (T-065).
    canceladas = (
        AgendamentoEvento.objects.filter(
            agendamento__reserva__cliente=cliente,
            tipo=TipoEvento.TRANSICAO,
            para_status=StatusAgendamento.CANCELADO,
            origem=Origem.CLIENTE,
        )
        .values("agendamento__reserva_id")
        .distinct()
        .count()
    )
    pet_shops = [
        PetShopUsado(nome=nome, atendimentos=n)
        for nome, n in concluidos.values("reserva__fornecedor__nome")
        .annotate(n=Count("reserva_id", distinct=True))
        .order_by("-n", "reserva__fornecedor__nome")
        .values_list("reserva__fornecedor__nome", "n")
    ]
    excluida = user.conta_excluida
    return FichaDoCliente(
        cliente=cliente,
        excluida=excluida,
        nome=user.nome_de_exibicao(),
        celular="" if excluida else cliente.telefone,
        email="" if excluida else user.email,
        desde=user.date_joined,
        pets=list(cliente.pets.select_related("raca").order_by("nome", "id")),
        proximas=list(proximas),
        concluidas=concluidos.values("reserva_id").distinct().count(),
        canceladas_pelo_cliente=canceladas,
        nao_comparecimentos=agendamentos.filter(status=StatusAgendamento.NAO_COMPARECEU).count(),
        pet_shops=pet_shops,
    )
