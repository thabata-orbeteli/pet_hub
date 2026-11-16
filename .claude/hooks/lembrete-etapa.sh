#!/bin/sh
# §4.2 e §10 do orquestracao-e-modelos.md — lembrete de etapa na abertura da
# sessão, no regime Max. A etapa vem de .claude/etapa (uma linha), nunca da
# branch — branch é por sessão, etapa não é.
set -e

ARQ_ETAPA=".claude/etapa"
[ -f "$ARQ_ETAPA" ] || exit 0

ETAPA=$(tr -d '[:space:]' < "$ARQ_ETAPA")

python3 - "$ETAPA" <<'PY'
import json
import sys

etapa = sys.argv[1]

ETAPAS = {
    "E0": "fundação, deploy, CI",
    "E1": "cadastros e catálogo",
    "E2": "agenda e concorrência",
    "E3": "busca e reserva, telas",
    "E3.5": "telas da E3",
    "E4": "vagas, fila e custos",
    "E5": "dinheiro",
    "E6": "motor de notificações",
    "E7": "endurecimento e LGPD",
}
# Mesma assinatura — "erro que não aparece na tela" (§6.2): Opus xhigh na
# sessão inteira. Na E4 vale só no rateio, então vira aviso, não regra.
XHIGH = {"E2", "E5", "E6"}

if etapa not in ETAPAS:
    msg = (
        f'Etapa "{etapa}" não reconhecida em .claude/etapa — '
        "veja claude/orquestracao-e-modelos.md §6.2 e §10."
    )
else:
    linhas = [
        f"{etapa} · {ETAPAS[etapa]} — regime Max (orquestração §10)",
        "Próxima tarefa: docs/fila.md — não invente tarefa, pegue a próxima 'a fazer'.",
        "Plan mode por tarefa (Shift+Tab) · guarda-de-escopo antes · /clear entre tarefas.",
    ]
    if etapa in XHIGH:
        linhas.append(
            "⚠️ /model opus + /effort xhigh na sessão INTEIRA — erro que não "
            "quebra teste (§6.2)"
        )
    elif etapa == "E4":
        linhas.append("⚠️ rateio de custos: /model opus + /effort xhigh (§6.2)")
    else:
        linhas.append("/model opus · /effort high")
    linhas.append(
        "Revisores (§3.1.1): pule em template, CSS, migration de um campo, "
        "renomeação e texto; chame sempre em agenda, dinheiro, notificação, "
        "permissão, dado pessoal, constraint e concorrência. "
        "Critério: o teste pegaria esse erro?"
    )
    linhas.append(
        "PARE e pergunte (§10.4): migration que remove/altera coluna, constraint "
        "ou dado · dinheiro (E5) · dependência nova · settings.py, .claude/, "
        ".githooks/, .github/, render.yaml · tarefa que contradiz documento · "
        "mesmo teste falhando 2x."
    )
    msg = "\n".join(linhas)

print(json.dumps({"systemMessage": msg}))
PY
