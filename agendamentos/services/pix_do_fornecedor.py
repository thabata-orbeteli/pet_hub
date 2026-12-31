"""As duas ações do dono sobre o Pix do MVP — *"Recebi o Pix"* e *"Cancelar por
falta de pagamento"* (T-017, `docs/arch/modelagem-dados.md` §3.7.3).

```
AGUARDANDO_PAGAMENTO ──("Recebi o Pix", dono, dentro do prazo)───────────► AGENDADO
         └──("Cancelar por falta de pagamento", dono, dentro do prazo)───► CANCELADO
```

- **A reserva inteira**: todos os pets que ainda aguardam o Pix mudam juntos —
  o Pix é um só (`agenda-do-dia.html` D1, D2).
- **Só o DONO** (§16.2): o `OPERADOR` nem vê o valor.
- **O prazo se confere no ato**, contra `agora()` e com a reserva travada:
  depois dos 20 min não há confirmação (*"piloto controlado"*), e quem expira é
  o motor de tempo (T-067).
- **A reserva travada** (`FOR UPDATE`) serializa as duas ações: sem isso, um
  "Recebi o Pix" e um "Cancelar" simultâneos numa reserva de dois pets podiam
  deixar um pet confirmado e o outro cancelado.

Dinheiro: nenhum movimento — no MVP a plataforma não toca no Pix (§3.6.5), e o
cancelamento por falta de pagamento **não tem retenção** e **não conta na
confiabilidade** de nenhum dos lados (§3.7.3): `dados["motivo"]` é o que as
métricas da T-034/T-035 vão excluir. A notificação ao tutor — *"Pix confirmado"* e
*"Reserva cancelada por falta de pagamento"* — é do motor de notificações
(`notificacoes.services`, T-088), que lê os eventos gravados aqui: o do
cancelamento, pelo `dados["motivo"]`.
"""

from django.db import transaction

from agendamentos.models import AtorTipo, Origem, Reserva, StatusAgendamento
from agendamentos.services.agenda_do_dia import pix_no_prazo, prazo_do_pix
from agendamentos.services.eventos import transicionar
from contas.models import Membro
from nucleo.tempo import hora_parede

# `dados["motivo"]` do cancelamento por falta de pagamento (§3.7.3) — fora do enum
# `MotivoCancelamento`, que é a lista do C7 para o cancelamento do fornecedor.
MOTIVO_FALTA_DE_PAGAMENTO = "FALTA_DE_PAGAMENTO"


class SoODono(Exception):
    """O `OPERADOR` não confirma nem cancela Pix (§16.2) — a view responde 403."""


class PixRecusado(Exception):
    """A mensagem vai para a tela como está (§10.6)."""


@transaction.atomic
def receber_pix(membro, reserva_uuid):
    """*"Recebi o Pix"* — `AGUARDANDO_PAGAMENTO → AGENDADO`, com ator e origem
    `FORNECEDOR`. Devolve os agendamentos que mudaram."""
    reserva, pendentes = _pendentes(membro, reserva_uuid)
    confirmados = [
        transicionar(
            agendamento,
            StatusAgendamento.AGENDADO,
            ator_user=membro.user,
            ator_tipo=AtorTipo.FORNECEDOR,
            origem=Origem.FORNECEDOR,
        )
        for agendamento in pendentes
    ]
    # T-073 — o Pix que entrou, congelado: o teto das devoluções (`DevolucaoPix`).
    # Com a reserva travada e os pets já `AGENDADO`, é o `valor_do_pix` de agora.
    from agendamentos.services.cancelamento import valor_do_pix

    reserva.pix_confirmado_centavos = valor_do_pix(reserva)
    reserva.save(update_fields=["pix_confirmado_centavos", "atualizado_em"])
    return confirmados


def cancelar_por_falta_de_pagamento(membro, reserva_uuid):
    """`AGUARDANDO_PAGAMENTO → CANCELADO`, **origem `CLIENTE`** (quem não pagou) e
    **ator `FORNECEDOR`** (o dono clica) — §3.7.3, decisão de 09/12/2026. O
    horário volta a ficar livre: `CANCELADO` sai de `STATUS_ATIVOS`. Depois do commit,
    os pets saem das viagens do taxi dog, e a que ficou vazia se desfaz (G159 (s))."""
    from agendamentos.services.taxi_dog import tirar_das_viagens

    cancelados = _cancelar_pendentes(membro, reserva_uuid)
    tirar_das_viagens(cancelados, depois_de="do cancelamento por falta de pagamento")
    return cancelados


@transaction.atomic
def _cancelar_pendentes(membro, reserva_uuid):
    reserva, pendentes = _pendentes(membro, reserva_uuid)
    return [
        transicionar(
            agendamento,
            StatusAgendamento.CANCELADO,
            ator_user=membro.user,
            ator_tipo=AtorTipo.FORNECEDOR,
            origem=Origem.CLIENTE,
            dados={"motivo": MOTIVO_FALTA_DE_PAGAMENTO},
        )
        for agendamento in pendentes
    ]


def _pendentes(membro, reserva_uuid):
    """A reserva do escopo do membro (§16.1 — de outra empresa é `DoesNotExist`,
    o 404 da view), travada, e os pets dela que aguardam o Pix."""
    if membro.papel != Membro.Papel.DONO:
        raise SoODono
    # `of=("self",)`: o join do `.para()` com o fornecedor não trava a unidade
    # inteira — só esta reserva (a parada do móvel trava o fornecedor, §10.8 D3b).
    reserva = Reserva.objects.para(membro).select_for_update(of=("self",)).get(uuid=reserva_uuid)
    pendentes = list(
        reserva.agendamentos.filter(status=StatusAgendamento.AGUARDANDO_PAGAMENTO).order_by("inicio", "id")
    )
    if not pendentes:
        raise PixRecusado("Esta reserva não está mais aguardando o Pix.")
    if not pix_no_prazo(reserva):
        raise PixRecusado(
            f"O prazo do Pix acabou às {hora_parede(prazo_do_pix(reserva))}. A reserva não pode mais ser confirmada nem cancelada."
        )
    return reserva, pendentes
