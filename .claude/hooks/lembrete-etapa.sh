#!/bin/sh
# T-044 · §4.2 e §10 do orquestracao-e-modelos.md — na abertura da sessão,
# imprime a próxima tarefa `a fazer` da docs/fila.md com o modelo e o esforço
# dela, os lembretes de plan mode e /clear, a disciplina de revisores (§3.1.1)
# e a lista de parada (§10.4). A fila é a fonte: nada de etapa em arquivo
# separado. Sem docs/fila.md (sessão fora do repositório), sai quieto.
#
# python3 só pelo JSON: o texto tem acento, ⚠️ e quebra de linha, frágil de
# escapar à mão em sh. Não é dependência nova — o projeto já depende dele.
set -e

ARQ_FILA="docs/fila.md"
[ -f "$ARQ_FILA" ] || exit 0

python3 - "$ARQ_FILA" <<'PY'
import json
import re
import sys

TAREFA = re.compile(r"^### (T-\d+) · (.+?)\s*$")
CAMPO = re.compile(r"^\|\s*\*\*(.+?)\*\*\s*\|(.*)\|\s*$")
CRASE = re.compile(r"`([^`]+)`")


def ler_tarefas(caminho):
    """Tarefas na ordem física, só depois de "## Tarefas" e fora de bloco de
    código — o modelo T-000 do "Formato" tem `a fazer` na célula de status."""
    tarefas = []
    em_tarefas = em_codigo = False
    atual = None
    with open(caminho, encoding="utf-8") as arq:
        for linha in arq:
            linha = linha.rstrip("\n")
            if linha.startswith("```"):
                em_codigo = not em_codigo
                continue
            if em_codigo:
                continue
            if linha.startswith("## "):
                em_tarefas = linha.strip() == "## Tarefas"
                atual = None
                continue
            if not em_tarefas:
                continue
            m = TAREFA.match(linha)
            if m:
                atual = {"id": m.group(1), "titulo": m.group(2), "campos": {}}
                tarefas.append(atual)
                continue
            m = CAMPO.match(linha)
            if m and atual is not None:
                atual["campos"].setdefault(m.group(1).strip(), m.group(2).strip())
    return tarefas


def status(tarefa):
    """Primeira palavra entre crases: `parado` — motivo vale como `parado`."""
    m = CRASE.search(tarefa["campos"].get("Status", ""))
    return m.group(1).strip() if m else None


def modelo_esforco(tarefa):
    valores = CRASE.findall(tarefa["campos"].get("Modelo / esforço", ""))
    if len(valores) < 2:
        return None
    return valores[0].strip(), valores[1].strip()


def cabecalho(caminho):
    tarefas = ler_tarefas(caminho)
    proxima = next((t for t in tarefas if status(t) == "a fazer"), None)

    if proxima is None:
        parados = [t["id"] for t in tarefas if status(t) == "parado"]
        linhas = [f"⚠️ Nenhuma tarefa `a fazer` em {caminho}."]
        if parados:
            linhas.append(f"Paradas, esperando decisão: {', '.join(parados)}.")
        return linhas

    linhas = [f"Próxima tarefa: {proxima['id']} · {proxima['titulo']}"]
    etapa = proxima["campos"].get("Etapa", "?")
    me = modelo_esforco(proxima)
    if me is None:
        linhas.append(f"Etapa {etapa}")
        linhas.append(
            f"⚠️ {proxima['id']}: campo Modelo / esforço ausente ou fora do formato "
            "(`modelo` · `esforço`) — confira na fila."
        )
    else:
        modelo, esforco = me
        linhas.append(f"Etapa {etapa} · Modelo / esforço: {modelo} · {esforco}")
        if modelo == "opus":
            linhas.append(f"Rode /model opus e /effort {esforco} antes do /proxima-tarefa")
    if proxima["titulo"].lower().startswith("fechar"):
        linhas.append(
            "⚠️ Fechamento de etapa: revisão com os revisores do projeto"
        )
    return linhas


caminho = sys.argv[1]
try:
    linhas = cabecalho(caminho)
except Exception as erro:  # o hook avisa, nunca derruba a abertura da sessão
    linhas = [f"⚠️ Não consegui ler {caminho}: {type(erro).__name__}: {erro}"]

linhas += [
    "Plan mode por tarefa (Shift+Tab) · guarda-de-escopo antes · /clear entre tarefas.",
    "Revisores (§3.1.1): pule em template, CSS, migration de um campo, "
    "renomeação e texto; chame sempre em agenda, dinheiro, notificação, "
    "permissão, dado pessoal, constraint e concorrência. "
    "Critério: o teste pegaria esse erro?",
    "PARE e pergunte (§10.4): migration que remove/altera coluna, constraint "
    "ou dado · dinheiro · dependência nova · settings.py, .claude/, "
    ".githooks/, .github/, render.yaml · tarefa que contradiz documento · "
    "mesmo teste falhando 2x.",
]

print(json.dumps({"systemMessage": "\n".join(linhas)}))
PY
