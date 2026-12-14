"""Remanejo do recurso de um agendamento — §10.2, §10.7, §10.10 (E2.5).

O dono troca o profissional (fixo) ou a van (móvel) de um atendimento. É o que
destrava `desativar_van` ("remaneje antes", §3.5.5) e o que mantém honesto o
relatório de custo por van (§3.9.3) — se a van atribuída não é a que foi, o
custo por van mente.

⚠️ **Troca o recurso e NUNCA o horário.** `inicio`, `fim` e `parada_movel`
ficam fora do `update_fields`: a garantia é estrutural, não uma regra que
alguém precisa lembrar. Mudar o horário combinado é REMARCAÇÃO (§3.7.6), e
fica fora da E2 inteira.

É aqui que o `DEFERRABLE` do §10.2 se paga: trocar a Amanda com o Rafael passa
por um estado intermediário sobreposto, legal só se a conferência esperar o
fim do lote. Quem força a conferência é este serviço, com `SET CONSTRAINTS …
IMMEDIATE` — se ficasse para o COMMIT de quem chama, a colisão apareceria
depois do `save_model` do Admin, fora de qualquer tradução, virando "erro
interno" contra §10.6.

Ordem de lock: `Van`/`Profissional` → `Agendamento` (§10.9), subconjunto da
cadeia na mesma ordem. Não trava `Fornecedor`, `Reserva` nem `ParadaMovel` — o
`select_related` lê a reserva e o fornecedor com `of=("self",)` (G111 b) — o remanejo
não mexe no teto Σ vagas ≤ vans nem na contagem de vagas da parada. O lock da
`Van` é o que o faz correr direito com `desativar_van`, que trava a mesma
linha.
"""

from django.db import connection, transaction

from agendamentos.models import STATUS_ATIVOS, Agendamento, TipoEvento
from agendamentos.models.taxi_dog import ViagemTaxiDog
from agendamentos.services.eventos import registrar_evento
from agendamentos.services.reserva import MENSAGEM_HORARIO_OCUPADO, HorarioOcupado, traduzindo_concorrencia
from fornecedores.models import Fornecedor, Profissional, Van
from nucleo.tempo import hora_parede

# §10.9 — "os nomes das duas constraints continuam contrato, do remanejo (E2.5)
# e dos testes". Este é o uso previsto.
CONSTRAINTS_DE_RECURSO = "profissional_sem_sobreposicao, van_sem_sobreposicao"

# O campo do `Agendamento` que cada tipo de recurso ocupa, e o tipo de
# fornecedor a que ele pertence (§3.5.5.4: são o mesmo papel).
_CAMPO_POR_RECURSO = {
    Profissional: ("profissional", Fornecedor.Tipo.FIXO),
    Van: ("van", Fornecedor.Tipo.MOVEL),
}


class RemanejoInvalido(Exception):
    """Recurso que não serve para este agendamento — a mensagem é para a tela,
    como está (§10.6)."""


def validar_recurso(agendamento, recurso):
    """Tudo que decide se `recurso` pode assumir `agendamento`, SEM lock e sem
    salvar: é o que o form do Admin chama para devolver a mensagem no campo em
    vez de 500, e é o mesmo caminho que o serviço percorre com a linha travada.
    Devolve o nome do campo (`"profissional"` ou `"van"`).

    Não confere `RegraDisponibilidade` nem `Bloqueio` (§10.10, decisão 4): a
    agenda é do fornecedor, e remanejar é o ato dele de sobrepor a própria
    declaração (§4.21). O que ele não pode desfazer — a sobreposição de recurso
    — continua no banco.
    """
    try:
        campo, tipo_do_fornecedor = _CAMPO_POR_RECURSO[type(recurso)]
    except KeyError:
        raise RemanejoInvalido("Um atendimento se remaneja para um profissional ou para uma van.") from None
    if agendamento.status not in STATUS_ATIVOS:
        raise RemanejoInvalido("Esse atendimento não está mais de pé — não há o que remanejar.")
    fornecedor = agendamento.reserva.fornecedor
    if fornecedor.tipo != tipo_do_fornecedor:
        raise RemanejoInvalido(
            "Pet shop fixo atende com profissional; pet móvel, com van — o recurso não bate com o pet shop."
        )
    if recurso.fornecedor_id != fornecedor.pk:
        raise RemanejoInvalido(f"{recurso} é de outro pet shop.")
    if isinstance(recurso, Van):
        if not recurso.ativa:
            raise RemanejoInvalido(f"A {recurso.apelido} está desativada.")
    else:
        if not recurso.ativo:
            raise RemanejoInvalido(f"{recurso.nome} não está mais ativo.")
        # §3.2 — só quem atende dá banho (quem também dirige, atende: G134).
        if not recurso.atende:
            raise RemanejoInvalido(f"{recurso.nome} só dirige, não atende (§3.2).")
        # G134 — quem atende e dirige não pega banho na janela de uma viagem dele.
        # A trava é do banco (`motorista_sem_banho_no_horario`); aqui é a mensagem
        # que diz por quê, em vez do "horário ocupado" genérico.
        viagem = (
            ViagemTaxiDog.objects.filter(
                motorista_id=recurso.pk, janela_inicio__lt=agendamento.fim, janela_fim__gt=agendamento.inicio
            )
            .order_by("janela_inicio", "id")
            .first()
        )
        if viagem is not None:
            raise RemanejoInvalido(
                f"{recurso.nome} está dirigindo o taxi dog das {hora_parede(viagem.janela_inicio)} "
                f"às {hora_parede(viagem.janela_fim)}."
            )
    return campo


@transaction.atomic
def conferir_remanejo(agendamento, recurso):
    """Tudo que decide se o remanejo pode acontecer, SEM escrever nada: trava o
    recurso E o agendamento (§10.9, nessa ordem) e reconfere pelo MESMO critério
    da constraint — sobreposição `[)` com outro atendimento ativo dele. Devolve
    o nome do campo.

    A verdade continua sendo a constraint, que só `remanejar` faz disparar
    (§4.19); isto existe para o form do Admin devolver a mensagem no campo em
    vez de 500. O form chama só isto, dentro da transação da view, e os dois
    locks valem daqui até o commit do `save_model` — mesmo desenho de
    `conferir_parada`.

    ⚠️ **O lock do AGENDAMENTO não é zelo extra, é o que fecha o §10.6.**
    Travar só o recurso deixa a linha do agendamento solta entre o `clean()` e
    o `save_model`: uma transição concorrente comita no intervalo, o
    `_remanejar_um` relê a linha fresca, `validar_recurso` vê o status fora de
    `STATUS_ATIVOS` e levanta DE DENTRO do `save_model`, onde ninguém pega —
    500 no Admin. Travando aqui, `transicionar` espera, e o remanejo decide
    sobre a linha que ele mesmo segura. É a disciplina de `conferir_parada` e
    `conferir_desativacao_van`, que travam a MESMA linha que será salva.

    Confere contra `atual`, a linha do banco travada, e nunca contra o estado
    em memória de quem chamou — mesma regra de `editar_parada`.
    """
    travado = _travar_recurso(recurso)  # o recurso ANTES do agendamento (§10.9)
    # `of=("self",)` (G111 b): o join só LÊ a reserva e o fornecedor. Travá-los
    # inverteria a ordem com o "Recebi o Pix" (Reserva → Agendamento, §10.7).
    atual = (
        Agendamento.objects.select_for_update(of=("self",))
        .select_related("reserva__fornecedor")
        .get(pk=agendamento.pk)
    )
    campo = validar_recurso(atual, travado)
    conflitante = (
        Agendamento.objects.filter(
            status__in=STATUS_ATIVOS,
            inicio__lt=atual.fim,
            fim__gt=atual.inicio,
            **{campo: travado},
        )
        .exclude(pk=atual.pk)
        .exists()
    )
    if conflitante:
        raise HorarioOcupado(MENSAGEM_HORARIO_OCUPADO)
    return campo


def remanejar(agendamento, recurso, *, ator_user, ator_tipo, origem):
    """Um agendamento só. A colisão com outro atendimento aparece AQUI, como a
    mensagem do §10.6 — e não no COMMIT de quem chama."""
    [remanejado] = remanejar_em_lote([(agendamento, recurso)], ator_user=ator_user, ator_tipo=ator_tipo, origem=origem)
    return remanejado


def remanejar_em_lote(pares, *, ator_user, ator_tipo, origem):
    """`pares`: sequência de `(agendamento, recurso)`. Os UPDATEs correm com a
    trava de sobreposição ADIADA, e a conferência acontece uma vez, no fim —
    é o que permite a troca, em que o estado intermediário se sobrepõe.

    Agendamentos em ordem `(inicio, id)` (§10.7, D4). ⚠️ O lock é na linha do
    recurso, sem dimensão de horário: dois lotes concorrentes ainda podem
    cruzar, e `DeadlockDetected` é o que §10.6 já traduz.
    """
    with traduzindo_concorrencia(), transaction.atomic():
        _adiar_constraints_de_recurso()
        remanejados = [
            _remanejar_um(agendamento, recurso, ator_user=ator_user, ator_tipo=ator_tipo, origem=origem)
            for agendamento, recurso in sorted(pares, key=lambda par: (par[0].inicio, par[0].pk))
        ]
        _conferir_constraints_de_recurso()
    return remanejados


def _remanejar_um(agendamento, recurso, *, ator_user, ator_tipo, origem):
    travado = _travar_recurso(recurso)  # o recurso ANTES do agendamento (§10.9)
    atual = (
        Agendamento.objects.select_for_update(of=("self",))  # só a linha dele (G111 b)
        .select_related("reserva__fornecedor")
        .get(pk=agendamento.pk)
    )
    campo = validar_recurso(atual, travado)  # a linha fresca, depois do lock
    anterior_id = getattr(atual, f"{campo}_id")
    if anterior_id == travado.pk:
        return atual  # no-op silencioso: salvar o form sem mexer no campo não é erro
    setattr(atual, campo, travado)
    # O "+15/+30/+45" (T-026) é o atraso de trajeto DAQUELA van: na van nova
    # ele não vale, e o operador dela toca de novo se precisar.
    atual.atraso_trajeto_minutos = 0
    # Só o campo do recurso e o ajuste do trajeto: `inicio`, `fim` e
    # `parada_movel` não têm como sair daqui alterados.
    atual.save(update_fields=[campo, "atraso_trajeto_minutos", "atualizado_em"])
    registrar_evento(
        atual,
        TipoEvento.REMANEJADO,
        ator_user=ator_user,
        ator_tipo=ator_tipo,
        origem=origem,
        dados={"recurso": campo, "de": anterior_id, "para": travado.pk},
    )
    setattr(agendamento, campo, travado)  # coerência da instância de quem chamou
    return atual


def _travar_recurso(recurso):
    """FOR UPDATE na linha do recurso: é o mesmo registro que `desativar_van`
    trava, e é o que faz as duas se serializarem em vez de a van sumir debaixo
    de um atendimento."""
    return type(recurso).objects.select_for_update().get(pk=recurso.pk)


def _adiar_constraints_de_recurso():
    """O estado intermediário da troca só é legal enquanto a conferência
    espera. Explícito, e não confiando no `INITIALLY DEFERRED`: quem chama pode
    já estar numa transação que rodou `SET CONSTRAINTS ALL IMMEDIATE` (a
    criação faz isso, §10.8 D1)."""
    with connection.cursor() as cursor:
        cursor.execute(f"SET CONSTRAINTS {CONSTRAINTS_DE_RECURSO} DEFERRED")


def _conferir_constraints_de_recurso():
    """A conferência, ainda DENTRO do serviço — é o que transforma a colisão na
    mensagem do §10.6 em vez de num 500 no commit do Admin."""
    with connection.cursor() as cursor:
        cursor.execute(f"SET CONSTRAINTS {CONSTRAINTS_DE_RECURSO} IMMEDIATE")
