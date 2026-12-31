"""O motor de tempo do Pix do MVP (T-067, `docs/arch/modelagem-dados.md` §3.7.3,
`docs/arch/concorrencia-agenda.md` §10.4).

```
AGUARDANDO_PAGAMENTO ──(PIX_PRAZO_MINUTOS sem "Recebi o Pix", motor de tempo)──► EXPIRADO
```

- **Quem expira é o worker**, a cada minuto (`nucleo.worker.AGENDAMENTOS`) —
  *"expirar não pode ser preguiçoso"* (§10.4): a constraint é literal e
  continuaria prendendo o horário. `EXPIRADO` sai de `STATUS_ATIVOS`, então o
  horário volta à grade do Pet Shop e à vaga do Pet Móvel sem mais nada.
- **`ator` e `origem` `SISTEMA`** (§3.7.4), sem usuário (`ator_user` nulo).
- **A reserva inteira**, como as duas ações do dono: o Pix é um só.
- **O prazo é o mesmo das ações do dono** (`prazo_do_pix`/`pix_no_prazo`): no
  instante do prazo já expirou. Não há janela em que o dono confirma e o
  motor expira a mesma reserva. Há, sim, até um minuto (o ritmo da
  varredura) em que o dono já é recusado e o horário ainda está preso — e,
  sem o worker no ar (G83), esse intervalo não acaba.
- **A corrida com *"Recebi o Pix"*** se resolve pelo mesmo lock: as duas
  travam a `Reserva` (`FOR UPDATE`) antes dos agendamentos, na ordem
  `(inicio, id)` (§10.7) — quem chega depois relê o status e não acha mais
  nada aguardando. Ordem de lock igual à de `pix_do_fornecedor`: nenhuma
  mudança no §10.7.
- **Contrato**: toda saída de `AGUARDANDO_PAGAMENTO` trava a `Reserva`
  primeiro. Um caminho que pule esse lock (o cancelamento do tutor, T-033)
  faria a varredura receber `TransicaoInvalida` — vai ao log, sem corromper.
- **Idempotente**: só transiciona o que ainda está em `AGUARDANDO_PAGAMENTO`,
  relido sob o lock; duas varreduras seguidas gravam um evento só.

Dinheiro: nenhum movimento — no MVP a plataforma não toca no Pix (§3.6.5). A
mensagem ao tutor — a mesma *"Reserva cancelada por falta de pagamento"*
(*notificacoes.md* §10) — é do motor de notificações (`notificacoes.services`,
T-088), que lê o evento `→ EXPIRADO` gravado aqui.
"""

import logging

from django.db import transaction

from agendamentos.models import AtorTipo, Origem, Reserva, StatusAgendamento
from agendamentos.services.agenda_do_dia import pix_no_prazo, prazo_do_pix
from agendamentos.services.eventos import transicionar
from nucleo.tempo import agora

logger = logging.getLogger(__name__)


def expirar_pix_vencidos(momento=None, falhas=None):
    """A varredura: toda reserva com Pix vencido e agendamento ainda em
    `AGUARDANDO_PAGAMENTO` vai para `EXPIRADO`. Uma transação por reserva — a
    que falhar não segura as outras, e a falha vai para o log de erro (Sentry,
    §4.23), e o id entra em `falhas`, se a lista vier. Devolve os agendamentos que
    expiraram.

    ⚠️ Plataforma inteira, sem `.para(membro)`, de propósito: quem chama é o
    worker, não um membro de empresa (§16.1 vale para tela de fornecedor)."""
    momento = momento or agora()
    candidatas = _candidatas(momento)
    expirados = []
    for reserva_id in candidatas:
        try:
            expirados += _expirar_reserva(reserva_id, momento)
        except Exception:
            logger.exception("Expiração do Pix (T-067) falhou na reserva %s.", reserva_id)
            if falhas is not None:
                falhas.append(reserva_id)
    if expirados:
        # G159 (s) — os pets saem das viagens do taxi dog, e a que ficou vazia se desfaz.
        from agendamentos.services.taxi_dog import tirar_das_viagens

        tirar_das_viagens(expirados, depois_de="da expiração do Pix")
    return expirados


def _candidatas(momento):
    """Leitura sem lock — quem decide é a releitura sob o lock (`pix_no_prazo`).
    O filtro é a mesma borda de `pix_no_prazo`: vencida é `pix_expira_em <=
    momento`."""
    return list(
        Reserva.objects.filter(
            pix_expira_em__lte=momento,
            agendamentos__status=StatusAgendamento.AGUARDANDO_PAGAMENTO,
        )
        .distinct()
        .order_by("id")
        .values_list("id", flat=True)
    )


@transaction.atomic
def _expirar_reserva(reserva_id, momento):
    # `of=("self",)`: só a reserva, como em `pix_do_fornecedor._pendentes`.
    reserva = Reserva.objects.select_for_update(of=("self",)).get(pk=reserva_id)
    if pix_no_prazo(reserva, momento):
        return []
    pendentes = reserva.agendamentos.filter(status=StatusAgendamento.AGUARDANDO_PAGAMENTO).order_by("inicio", "id")
    expirados = [
        transicionar(
            agendamento,
            StatusAgendamento.EXPIRADO,
            ator_user=None,
            ator_tipo=AtorTipo.SISTEMA,
            origem=Origem.SISTEMA,
            dados={"prazo_do_pix": prazo_do_pix(reserva).isoformat()},
        )
        for agendamento in pendentes
    ]
    return expirados


def tarefa_de_expirar_pix():
    """O que o worker agenda, a cada minuto (§10.4). Devolve quantos expiraram —
    o django-q2 guarda o retorno no `Success`. O que falhou não segura o resto; no
    fim, a passada termina com erro — a `Failure` que o bloco "Saúde" conta (G127 (a))."""
    falhas, quebradas = [], []
    expirados = expirar_pix_vencidos(falhas=falhas)
    if expirados:
        # G122 (b), T-024 — a parada que só ficou de pé por este Pix fecha agora,
        # numa transação própria, depois da expiração (ordem de lock do D3).
        from agendamentos.services.pedido_remarcacao import fechar_buracos_do_periodo, fechar_esvaziadas

        try:
            fechar_esvaziadas()
        except Exception:
            logger.exception("Fechar as paradas esvaziadas (G122 b) falhou depois da expiração do Pix.")
            quebradas.append("fechar as paradas esvaziadas")
        try:
            fechar_buracos_do_periodo()
        except Exception:
            logger.exception("Fechar os pedaços do período (T-024) falhou depois da expiração do Pix.")
            quebradas.append("fechar os pedaços do período")
    if falhas:
        quebradas.insert(0, f"{len(falhas)} reserva(s): {falhas}")
    if quebradas:
        raise RuntimeError(f"Expiração do Pix: falhou em {'; '.join(quebradas)}.")
    return len(expirados)
