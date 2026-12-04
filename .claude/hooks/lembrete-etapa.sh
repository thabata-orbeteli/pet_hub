#!/bin/sh
# T-044 · §4.2 e §10 do orquestracao-e-modelos.md — na abertura da sessão,
# imprime a próxima tarefa `a fazer` da docs/fila.md com o modelo e o esforço
# que o scripts/rodar_fila.py (`escolher_modelo`) decide para ela, e UMA linha
# de regras com o ponteiro para o documento (04/12/2026: a saída entra em toda
# sessão; o texto das regras mora no documento). A regra do modelo é a mesma do
# rodar-fila — o hook importa, não copia. A fila é a fonte: nada de etapa em
# arquivo separado. Sem docs/fila.md (sessão fora do repositório), sai quieto.
#
# T-059 · tarefa com branch remota `origin/tarefa/T-0xx-*` está em andamento
# noutra sessão: o hook faz `git fetch --prune`, pula essas tarefas e lista
# quais pulou. Ninguém escreve na main — a branch é publicada vazia logo que é
# criada (.claude/commands/proxima-tarefa.md). Fetch que falha vira aviso, e a
# checagem usa as refs que já tem.
#
# A leitura da fila e das branches remotas é a do scripts/fila.py (04/12/2026) —
# a mesma do `fila.py --proxima`, que o /proxima-tarefa usa. Sem cópia aqui.
#
# python3 só pelo JSON: o texto tem acento, ⚠️ e quebra de linha, frágil de
# escapar à mão em sh. Não é dependência nova — o projeto já depende dele.
set -e

ARQ_FILA="docs/fila.md"
[ -f "$ARQ_FILA" ] || exit 0

# A pasta scripts/ do repositório do hook — não a do diretório da sessão.
PASTA_SCRIPTS="$(dirname "$0")/../../scripts"

python3 - "$ARQ_FILA" "$PASTA_SCRIPTS" <<'PY'
import json
import os
import sys

# Segundos — sem rede, a abertura da sessão não pode travar. A variável existe para os
# testes (o do prazo e o da fila real, que roda dentro do pre-commit).
PRAZO_FETCH = int(os.environ.get("LEMBRETE_PRAZO_FETCH", "10"))
REGRAS = ("Regras: plan mode · /clear entre tarefas · revisores §3.1.1 · parada §10.4 — "
          "claude/orquestracao-e-modelos.md")


def modelo_da_tarefa(tid, tarefas):
    """(modelo, esforço, documento, motivo): a regra do rodar-fila, importada."""
    from rodar_fila import escolher_modelo

    return escolher_modelo({"tipo": "tarefa", "tarefa": tid}, tarefas)


def cabecalho(fila, caminho, remotas):
    with open(caminho, encoding="utf-8") as arq:
        tarefas = fila.ler_tarefas(arq.read())
    proxima = fila.proxima(tarefas, remotas)
    andamento = fila.em_andamento(tarefas, remotas)
    linha_andamento = (
        "Em PR / em andamento (branch remota, pulada): "
        + " · ".join(f"{tid} ({', '.join(nomes)})" for tid, nomes in andamento)
        if andamento else None
    )

    if proxima is None:
        parados = [t["id"] for t in tarefas if fila.status(t) == "parado"]
        if linha_andamento:
            linhas = [f"⚠️ Nenhuma tarefa `a fazer` sem branch remota em {caminho}.",
                      linha_andamento]
        else:
            linhas = [f"⚠️ Nenhuma tarefa `a fazer` em {caminho}."]
        if parados:
            linhas.append(f"Paradas, esperando decisão: {', '.join(parados)}.")
        return linhas

    linhas = [f"Próxima tarefa: {proxima['id']} · {proxima['titulo']}"]
    if linha_andamento:
        linhas.append(linha_andamento)
    etapa = proxima["campos"].get("Etapa", "?")
    try:
        modelo, esforco, _, motivo = modelo_da_tarefa(proxima["id"], tarefas)
    except Exception as erro:  # o hook avisa, nunca derruba a abertura da sessão
        linhas.append(f"Etapa {etapa}")
        linhas.append(
            f"⚠️ Não consegui decidir o modelo (scripts/rodar_fila.py, escolher_modelo): "
            f"{type(erro).__name__}: {erro}"
        )
    else:
        linhas.append(f"Etapa {etapa} · Modelo / esforço: {modelo} · {esforco} ({motivo})")
        linhas.append(f"Rode /model {modelo} e /effort {esforco} antes do /proxima-tarefa")
    if fila.modelo_esforco(proxima) is None:
        linhas.append(
            f"⚠️ {proxima['id']}: campo Modelo / esforço ausente ou fora do formato "
            "(`modelo` · `esforço`) — confira na fila."
        )
    if proxima["titulo"].lower().startswith("fechar"):
        linhas.append(
            "⚠️ Fechamento de etapa: /code-review (a Thábata roda) + revisores do projeto "
            "— E4: esforço alto + revisor-de-agenda · "
            "E6: esforço alto + revisor-de-notificacoes (§10.6)"
        )
    return linhas


caminho = sys.argv[1]
sys.path.insert(0, sys.argv[2])
try:
    import fila
except Exception as erro:  # hook fora do repositório: avisa e segue
    linhas = [f"⚠️ Não consegui ler {caminho}: sem o scripts/fila.py "
              f"({type(erro).__name__}: {erro})"]
else:
    aviso_git = None
    try:
        remotas, aviso_git = fila.branches_remotas(PRAZO_FETCH)
    except Exception as erro:  # mesma regra: avisa e segue sem a checagem
        remotas = {}
        aviso_git = f"⚠️ Não consegui ler as branches remotas: {type(erro).__name__}: {erro}"
    try:
        linhas = cabecalho(fila, caminho, remotas)
    except Exception as erro:  # o hook avisa, nunca derruba a abertura da sessão
        linhas = [f"⚠️ Não consegui ler {caminho}: {type(erro).__name__}: {erro}"]
    if aviso_git:
        linhas.insert(1, aviso_git)

linhas.append(REGRAS)

print(json.dumps({"systemMessage": "\n".join(linhas)}))
PY
