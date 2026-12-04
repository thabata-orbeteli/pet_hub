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
import re
import subprocess
import sys

TAREFA = re.compile(r"^### (T-\d+) · (.+?)\s*$")
CAMPO = re.compile(r"^\|\s*\*\*(.+?)\*\*\s*\|(.*)\|\s*$")
CRASE = re.compile(r"`([^`]+)`")
BRANCH_TAREFA = re.compile(r"^origin/tarefa/(T-\d+)(?:-|$)")
# Só o que ainda não terminou: branch de tarefa terminada pode sobrar no origin
# (PR fechado sem merge, ou mergeado antes de o GitHub apagar no merge).
ABERTAS = ("a fazer", "em andamento")
# Segundos — sem rede, a abertura da sessão não pode travar. A variável existe para os
# testes (o do prazo e o da fila real, que roda dentro do pre-commit).
PRAZO_FETCH = int(os.environ.get("LEMBRETE_PRAZO_FETCH", "10"))
BRANCH_ATUAL = re.compile(r"^tarefa/(T-\d+)(?:-|$)")


def git(*args):
    # GIT_TERMINAL_PROMPT=0: credencial faltando falha em vez de esperar senha.
    return subprocess.run(
        ["git", *args], capture_output=True, text=True, timeout=PRAZO_FETCH,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
    )


def branches_remotas():
    """{id: [branches]} das `origin/tarefa/T-0xx-*` de OUTRAS sessões, e o aviso se o
    fetch falhou. Fora de repositório git, ou sem remoto `origin`, nada — e sem aviso."""
    try:
        if git("rev-parse", "--is-inside-work-tree").returncode != 0:
            return {}, None
        if git("remote", "get-url", "origin").returncode != 0:
            return {}, None
    except (OSError, subprocess.TimeoutExpired):
        return {}, None

    aviso = None
    try:
        fetch = git("fetch", "--quiet", "--prune", "origin")
        if fetch.returncode != 0:
            erro = (fetch.stderr.strip().splitlines() or ["sem mensagem"])[-1]
            aviso = f"⚠️ git fetch falhou ({erro}): a lista de em andamento pode estar velha."
    except subprocess.TimeoutExpired:
        aviso = (
            f"⚠️ git fetch falhou (passou de {PRAZO_FETCH} s): "
            "a lista de em andamento pode estar velha."
        )

    # Na branch da própria tarefa (retomar, /clear), a branch remota é desta sessão.
    m = BRANCH_ATUAL.match(git("branch", "--show-current").stdout.strip())
    propria = m.group(1) if m else None

    listagem = git("branch", "-r", "--list", "origin/tarefa/T-*")
    por_tarefa = {}
    for linha in listagem.stdout.splitlines():
        nome = linha.strip()
        m = BRANCH_TAREFA.match(nome)
        if m and m.group(1) != propria:
            por_tarefa.setdefault(m.group(1), []).append(nome)
    return por_tarefa, aviso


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


def modelo_da_tarefa(tid, tarefas):
    """(modelo, esforço, documento, motivo): a regra do rodar-fila, importada — as tarefas
    daqui têm as chaves que ela lê (`id`, `campos`)."""
    sys.path.insert(0, sys.argv[2])
    try:
        from rodar_fila import escolher_modelo
    finally:
        sys.path.pop(0)
    return escolher_modelo({"tipo": "tarefa", "tarefa": tid}, tarefas)


def em_andamento(tarefas, remotas):
    """Linha com as tarefas abertas na fila que já têm branch remota, ou None."""
    itens = [
        f"{t['id']} ({', '.join(remotas[t['id']])})"
        for t in tarefas
        if status(t) in ABERTAS and t["id"] in remotas
    ]
    if not itens:
        return None
    return "Em PR / em andamento (branch remota, pulada): " + " · ".join(itens)


def cabecalho(caminho, remotas):
    tarefas = ler_tarefas(caminho)
    proxima = next(
        (t for t in tarefas if status(t) == "a fazer" and t["id"] not in remotas), None
    )
    andamento = em_andamento(tarefas, remotas)

    if proxima is None:
        parados = [t["id"] for t in tarefas if status(t) == "parado"]
        if andamento:
            linhas = [f"⚠️ Nenhuma tarefa `a fazer` sem branch remota em {caminho}.", andamento]
        else:
            linhas = [f"⚠️ Nenhuma tarefa `a fazer` em {caminho}."]
        if parados:
            linhas.append(f"Paradas, esperando decisão: {', '.join(parados)}.")
        return linhas

    linhas = [f"Próxima tarefa: {proxima['id']} · {proxima['titulo']}"]
    if andamento:
        linhas.append(andamento)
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
    if modelo_esforco(proxima) is None:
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
aviso_git = None
try:
    remotas, aviso_git = branches_remotas()
except Exception as erro:  # mesma regra: avisa e segue sem a checagem
    remotas = {}
    aviso_git = f"⚠️ Não consegui ler as branches remotas: {type(erro).__name__}: {erro}"
try:
    linhas = cabecalho(caminho, remotas)
except Exception as erro:  # o hook avisa, nunca derruba a abertura da sessão
    linhas = [f"⚠️ Não consegui ler {caminho}: {type(erro).__name__}: {erro}"]
if aviso_git:
    linhas.insert(1, aviso_git)

linhas.append(
    "Regras: plan mode · /clear entre tarefas · revisores §3.1.1 · parada §10.4 — "
    "claude/orquestracao-e-modelos.md"
)

print(json.dumps({"systemMessage": "\n".join(linhas)}))
PY
