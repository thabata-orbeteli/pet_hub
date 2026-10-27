#!/bin/sh
# §4.2 do orquestracao-e-modelos.md — lembrete de etapa e modelo no início
# da sessão. A etapa vem de .claude/etapa (uma linha), nunca da branch —
# branch é por sessão, etapa não é. Tabela: §6.2.
set -e

ARQ_ETAPA=".claude/etapa"
[ -f "$ARQ_ETAPA" ] || exit 0

ETAPA=$(tr -d '[:space:]' < "$ARQ_ETAPA")

# AVISO=1 só em E2, E5, E6 — mesma assinatura: "erro que não aparece na
# tela" (§6.2). Ali o opusplan não basta: Opus precisa ficar na execução.
case "$ETAPA" in
    E0) DESCRICAO="fundação, deploy, CI";       MODELO="sonnet";                            EFFORT="medium"; AVISO=0 ;;
    E1) DESCRICAO="cadastros e catálogo";        MODELO="sonnet";                            EFFORT="high";   AVISO=0 ;;
    E2) DESCRICAO="agenda e concorrência";       MODELO="opus";                              EFFORT="xhigh";  AVISO=1 ;;
    E3) DESCRICAO="busca e reserva, telas";      MODELO="sonnet";                            EFFORT="high";   AVISO=0 ;;
    E3.5) DESCRICAO="telas da E3";               MODELO="opusplan";                          EFFORT="high";   AVISO=0 ;;
    E4) DESCRICAO="vagas, fila e custos";        MODELO="sonnet (Opus no rateio)";           EFFORT="high";   AVISO=0 ;;
    E5) DESCRICAO="dinheiro";                    MODELO="opus";                              EFFORT="xhigh";  AVISO=1 ;;
    E6) DESCRICAO="motor de notificações";       MODELO="opus";                              EFFORT="xhigh";  AVISO=1 ;;
    E7) DESCRICAO="endurecimento e LGPD";        MODELO="opus no isolamento, sonnet no resto"; EFFORT="high"; AVISO=0 ;;
    *)  DESCRICAO=""; MODELO=""; EFFORT=""; AVISO=2 ;;
esac

python3 - "$ETAPA" "$DESCRICAO" "$MODELO" "$EFFORT" "$AVISO" <<'PY'
import json
import sys

etapa, descricao, modelo, effort, aviso = sys.argv[1:6]

if aviso == "2":
    msg = (
        f'Etapa "{etapa}" não reconhecida em .claude/etapa — '
        "veja claude/orquestracao-e-modelos.md §6.2."
    )
else:
    linhas = [
        f"{etapa} · {descricao} — /model {modelo} · /effort {effort}",
        "Shift+Tab → plan mode antes de executar — é o que liga o opusplan",
    ]
    if aviso == "1":
        linhas.append(
            "⚠️ opusplan NÃO cobre esta etapa: /model opus + /effort xhigh na "
            "execução também — erro que não quebra teste (§6.2)"
        )
    linhas.append(
        "Revisores (§3.1.1): pule em template, CSS, migration de um campo, "
        "renomeação e texto de interface; chame sempre em agenda, dinheiro, "
        "notificação, permissão, dado pessoal, constraint e concorrência. "
        "Critério: o teste pegaria esse erro?"
    )
    linhas.append("/clear entre tarefas — uma tarefa, uma sessão, um commit.")
    msg = "\n".join(linhas)

print(json.dumps({"systemMessage": msg}))
PY
