"""Transições de status e o log de eventos — §3.7, §10.10 (E2.5).

A máquina de estados do §3.7.2 vive numa TABELA ÚNICA (`TRANSICOES`): quem
quiser saber o que é permitido lê um dicionário, não um `if` espalhado por
serviço. Sem HTTP (§4.1) — o painel, o worker (E5) e o motor de notificações
(E6) chamam daqui.

O que esta etapa NÃO faz: dinheiro (estorno, retenção e `MovimentoFinanceiro`
são E5, §14), mensagem (E6, §15) e a expiração automática dos 20 min (motor de
tempo, §10.4 — o worker entra na E5, G35). Aqui só muda status e grava log.

⚠️ `CANCELADO` e `REAGENDADO` gravam a **antecedência calculada** — medida
contra `inicio`, nunca contra `inicio_previsto` (§4.17, §3.6.9). É o corolário
de captura do §4.13: a E5 não conseguiria recompor esse número depois, porque
`agora()` já passou.
"""

import datetime
import uuid

from django.db import transaction

from agendamentos.models import (
    Agendamento,
    AgendamentoEvento,
    AtorTipo,
    MotivoCancelamento,
    Origem,
    StatusAgendamento,
    TipoEvento,
)
from nucleo.tempo import agora

# §3.7.2 — literal ao diagrama. `EM_ANDAMENTO → NAO_COMPARECEU` existe e é
# real: no móvel a van chega ao endereço, o fornecedor marca início e ninguém
# atende a porta — o prazo do cliente (`cancelamentos.md` §4.1) vence depois
# disso. Os quatro estados terminais aparecem com conjunto vazio, em vez de
# ficarem de fora: "não sai daqui" é uma resposta, e `KeyError` não é.
#
# `AGUARDANDO_PAGAMENTO → CANCELADO` é o *"Cancelar por falta de pagamento"* do
# dono (T-017) e, adiante, o tutor que cancela antes do Pix (T-033) —
# `docs/arch/modelagem-dados.md` §3.7.3, decisão de 09/12/2026. Separado de
# `EXPIRADO`, que é do motor de tempo (T-067).
TRANSICOES = {
    StatusAgendamento.AGUARDANDO_PAGAMENTO: frozenset(
        {StatusAgendamento.AGENDADO, StatusAgendamento.EXPIRADO, StatusAgendamento.CANCELADO}
    ),
    StatusAgendamento.AGENDADO: frozenset(
        {StatusAgendamento.EM_ANDAMENTO, StatusAgendamento.CANCELADO, StatusAgendamento.NAO_COMPARECEU}
    ),
    StatusAgendamento.EM_ANDAMENTO: frozenset(
        {StatusAgendamento.CONCLUIDO, StatusAgendamento.NAO_COMPARECEU}
    ),
    StatusAgendamento.CONCLUIDO: frozenset(),
    StatusAgendamento.CANCELADO: frozenset(),
    StatusAgendamento.EXPIRADO: frozenset(),
    StatusAgendamento.NAO_COMPARECEU: frozenset(),
}

# Os tipos de evento que carregam a antecedência (§3.7.5).
_COM_ANTECEDENCIA = frozenset({StatusAgendamento.CANCELADO})


class TransicaoInvalida(Exception):
    """Mudança que a máquina do §3.7.2 não tem — a mensagem é para a tela,
    como está (§10.6: nunca "erro interno")."""


def antecedencia_minutos(agendamento, momento=None):
    """§4.17 — minutos entre agora e o horário COMBINADO. Contra `inicio`, e
    nunca contra `inicio_previsto`: se o deslize da fila virasse a âncora, cada
    atraso de 20 min reescreveria a régua e ninguém cruzaria limite nenhum.

    Inteiro, não fração de hora: a borda que a E5 usa é 4h = 240 min, e
    arredondar float decide 25% do valor da reserva. **O sinal é preservado** —
    cancelar depois do horário dá negativo, e isso é informação.
    """
    delta = agendamento.inicio - (momento or agora())
    return int(delta // datetime.timedelta(minutes=1))


def registrar_evento(
    agendamento,
    tipo,
    *,
    ator_user,
    ator_tipo,
    origem,
    de_status=None,
    para_status=None,
    motivo=None,
    dados=None,
):
    """A única porta de escrita do log. `origem` e `ator_tipo` são
    OBRIGATÓRIOS e independentes (§4.6): `origem` decide dinheiro e alimenta as
    métricas de confiabilidade, `ator` só diz quem clicou — na recusa por
    atraso eles divergem de propósito.

    Valor fora dos enums é bug de quem chama, e falha barulhenta (§4.23).
    """
    _conferir_escolha(tipo, TipoEvento, "tipo")
    _conferir_escolha(ator_tipo, AtorTipo, "ator_tipo")
    _conferir_escolha(origem, Origem, "origem")
    if motivo is not None:
        _conferir_escolha(motivo, MotivoCancelamento, "motivo")
    return AgendamentoEvento.objects.create(
        agendamento=agendamento,
        tipo=tipo,
        de_status=de_status,
        para_status=para_status,
        ator_user=ator_user,
        ator_tipo=ator_tipo,
        origem=origem,
        motivo=motivo,
        dados=dados or {},
    )


def _conferir_escolha(valor, choices, campo):
    if valor not in choices.values:
        raise ValueError(f"'{valor}' não é um {campo} válido — use {choices.__name__}.")


@transaction.atomic
def transicionar(
    agendamento,
    para_status,
    *,
    ator_user,
    ator_tipo,
    origem,
    motivo=None,
    motivo_texto=None,
    dados=None,
):
    """Move o agendamento pela máquina do §3.7.2 e grava o evento — as duas
    coisas na mesma transação, porque status sem log é mudança sem autor.

    O que decide é a LINHA DO BANCO, travada, nunca o estado em memória: entre
    a leitura da tela e o clique, outra sessão pode ter cancelado. Mesma
    disciplina de `editar_parada`.

    ⚠️ Não mexe em `SET CONSTRAINTS`, ao contrário da criação (§10.8 D1) e do
    remanejo: toda transição ou PERMANECE em `STATUS_ATIVOS` ou SAI dele —
    nenhuma entra, então nenhuma pode colidir com a trava de sobreposição.
    """
    atual = Agendamento.objects.select_for_update().get(pk=agendamento.pk)
    de_status = atual.status
    if para_status not in TRANSICOES[de_status]:
        raise TransicaoInvalida(
            f"Não dá para ir de {StatusAgendamento(de_status).label.lower()} "
            f"para {StatusAgendamento(para_status).label.lower()}."
        )
    dados = dict(dados or {})
    if para_status in _COM_ANTECEDENCIA:
        dados["antecedencia_minutos"] = antecedencia_minutos(atual)
    if motivo is not None:
        if para_status != StatusAgendamento.CANCELADO:
            raise TransicaoInvalida("Motivo só existe em cancelamento.")
        # C7 (`cancelamentos.md` §5.2): a lista fechada existe para distinguir
        # imprevisto de descaso; `OUTRO` sem texto devolveria a lista ao ponto
        # de partida.
        if motivo == MotivoCancelamento.OUTRO and not (motivo_texto or "").strip():
            raise TransicaoInvalida("Escolhendo 'Outro', descreva o motivo.")
        if motivo_texto:
            dados["motivo_texto"] = motivo_texto.strip()

    atual.status = para_status
    atual.save(update_fields=["status", "atualizado_em"])
    registrar_evento(
        atual,
        TipoEvento.TRANSICAO,
        ator_user=ator_user,
        ator_tipo=ator_tipo,
        origem=origem,
        de_status=de_status,
        para_status=para_status,
        motivo=motivo,
        dados=dados,
    )
    # Mantém coerente a instância de quem chamou: sem isso um `save()` dela
    # adiante regravaria o status velho por cima.
    agendamento.status = para_status
    return atual


def novo_toque():
    """`dados["toque"]` dos cancelamentos de um mesmo toque (T-073): o cartão
    *"Devolver pelo Pix"* mostra os pets cancelados juntos numa linha só, com um valor
    só — foi um Pix, é uma devolução (`agenda-do-dia.html` V5). Quem cancela vários
    pets de uma vez grava o mesmo toque em cada evento."""
    return str(uuid.uuid4())


def registrar_criacao(reserva, ator_user):
    """§3.7.5 — um evento `CRIADO` por agendamento da reserva, com `de_status`
    nulo. Chamado no FIM de `criar_reserva`, e não dentro dos savepoints por
    candidato: candidato descartado faz rollback e não pode deixar evento
    órfão. Um INSERT a mais por reserva.
    """
    return AgendamentoEvento.objects.bulk_create(
        AgendamentoEvento(
            agendamento=agendamento,
            tipo=TipoEvento.CRIADO,
            para_status=agendamento.status,
            ator_user=ator_user,
            ator_tipo=AtorTipo.CLIENTE,
            origem=Origem.CLIENTE,
        )
        for agendamento in reserva.agendamentos.all()
    )
