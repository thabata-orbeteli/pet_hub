"""T-061 · portão do merge — hook PreToolUse de `mcp__github__merge_pull_request`.

orquestracao-e-modelos.md §10.5: merge sem toque só nas tarefas `auto`. Regra de
permissão não separa `auto` de `manual` (casa o nome da tool, não o PR), e um
hook que responde `allow` não vence uma regra `ask` — testado em 19/11/2026.
Por isso a tool saiu do `ask` e este hook decide:

- `allow` só quando TUDO vale: o `origin` é o repositório do GitHub do pedido;
  o PR está aberto, com base `main`, não vem de fork e foi aberto pela conta
  autenticada no `gh`; `merge_method` é `merge` (ou ausente — o padrão do
  GitHub); `expectedHeadSha` é o head conferido (o que foi checado é o que
  entra); o check `test` do CI está verde e nenhum outro está vermelho ou
  rodando; nenhum arquivo cai na lista de parada por caminho; o PR não muda o
  campo Merge de nenhuma tarefa da fila; e a branch é `tarefa/T-0xx-*` com Merge
  `auto` na fila da `main` **lida no GitHub** — nunca a do clone, que a sessão
  poderia mexer — ou `aplicar/issue-N-*` com a issue N aberta, rotulada
  `aplicar` e aberta pela mesma conta (T-061 item 5). Sob o `rodar-fila.sh`, a
  branch ainda tem de ser a da tarefa da sessão (`RODAR_FILA_ALVO`), e tarefa
  declarada documento (`RODAR_FILA_SO_DOCUMENTO=1`) só libera PR em que todo
  arquivo é `.md` em `docs/` ou `claude/` (20/11/2026);
- `ask` em qualquer outro caso, com o motivo. No terminal pergunta; no
  `claude -p` vira recusa e a sessão para no PR;
- falha (rede, `gh`, JSON) → exit 2, que bloqueia. O `settings.json` registra o
  comando com `|| exit 2`: nem Python faltando cai no fluxo normal.

Autocontido de propósito: não importa nada do repositório (o `scripts/fila.py`
é editável pela sessão que este hook vigia), e o próprio arquivo está sob `ask`
de Edit/Write no `.claude/settings.json`.

O que o hook não enxerga — revisores sem achado bloqueante, dinheiro, tarefa que
contradiz documento — continua regra do agente (§10.4, §10.5).
"""

import json
import os
import re
import signal
import subprocess
import sys

# ⚠️ Hook que estoura o `timeout` do settings.json NÃO bloqueia: o Claude Code segue o
# fluxo normal — uma regra `allow` libera, e no modo `auto` o classificador decide
# (testado em `claude -p` em 19/11/2026, com hook dormindo além do timeout). Por isso o
# portão tem um prazo TOTAL próprio, bem abaixo dos 180 s do settings.json, e ao estourá-lo
# sai com exit 2. O prazo só pode ser encurtado por variável (os testes usam isso).
PRAZO_TOTAL_MAX = 30
PRAZO = 15  # por chamada; o total corta antes se as chamadas se somarem


def prazo_total():
    try:
        pedido = int(os.environ.get("PORTAO_PRAZO_TOTAL", PRAZO_TOTAL_MAX))
    except ValueError:
        pedido = PRAZO_TOTAL_MAX
    return max(1, min(pedido, PRAZO_TOTAL_MAX))


def _estourou(_sinal, _quadro):
    raise Falha(f"passou do prazo total de {prazo_total()} s")


BRANCH_TAREFA = re.compile(r"^tarefa/(T-\d+)(?:-|$)")
BRANCH_APLICAR = re.compile(r"^aplicar/issue-(\d+)(?:-|$)")
# §10.4 item 1 (migration), 3 (dependência) e 4 (settings.py, .claude/,
# .githooks/, .github/, render.yaml) — mais o que muda as regras do próprio
# agente ou o que o CI roda (revisão de segurança da T-061).
PARADA_POR_CAMINHO = (
    re.compile(r"(^|/)settings\.py$"),
    re.compile(r"^\.claude/"),
    re.compile(r"^\.githooks/"),
    re.compile(r"^\.github/"),
    re.compile(r"^render\.yaml$"),
    re.compile(r"(^|/)migrations/"),
    re.compile(r"(^|/)requirements[^/]*\.txt$"),
    re.compile(r"(^|/)package(-lock)?\.json$"),
    re.compile(r"^scripts/"),
    re.compile(r"^claude/"),
    re.compile(r"^CLAUDE\.md$"),
    re.compile(r"(^|/)pyproject\.toml$"),
    re.compile(r"(^|/)conftest\.py$"),
    re.compile(r"^\.python-version$"),
)
# Tarefa declarada documento pelo rodar-fila (Tipo `documento`; na `aplicar`, sem
# `Tipo: código`) — RODAR_FILA_SO_DOCUMENTO=1: com código no PR é incoerência, e o merge
# sem toque não sai. Cópia da regra do scripts/so_documento.py
# (tests/test_testes_da_mudanca.py confere as duas).
DOCUMENTO = re.compile(r"^(?:docs|claude)/.+\.md$")
CHECK_OBRIGATORIO = "test"  # o job do .github/workflows/ci.yml
CHECK_OK = {"success", "skipped", "neutral"}
FILA = "docs/fila.md"

# Leitura mínima da fila — a mesma regra de scripts/fila.py, copiada (ver docstring).
TAREFA = re.compile(r"^### (T-\d+) · ")
MERGE = re.compile(r"^\|\s*\*\*Merge\*\*\s*\|[^`]*`([^`]+)`")


class Falha(Exception):
    """Não deu para decidir — bloqueia."""


def merges(texto):
    """{id: valor do Merge} das tarefas depois de `## Tarefas`, fora de bloco de código."""
    saida, atual, em_tarefas, em_codigo = {}, None, False, False
    for linha in texto.splitlines():
        if linha.startswith("```"):
            em_codigo = not em_codigo
            continue
        if em_codigo:
            continue
        if linha.startswith("## "):
            em_tarefas, atual = linha.strip() == "## Tarefas", None
            continue
        if not em_tarefas:
            continue
        m = TAREFA.match(linha)
        if m:
            atual = m.group(1)
            saida.setdefault(atual, None)
            continue
        m = MERGE.match(linha)
        if m and atual and saida[atual] is None:
            saida[atual] = m.group(1).strip()
    return saida


def rodar(args, cwd):
    try:
        r = subprocess.run(
            args, cwd=cwd, capture_output=True, text=True, timeout=PRAZO,
            stdin=subprocess.DEVNULL,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GH_PROMPT_DISABLED": "1"},
        )
    except (OSError, subprocess.TimeoutExpired) as erro:
        raise Falha(f"{args[0]} {args[1]}: {type(erro).__name__}") from erro
    if r.returncode != 0:
        erro = (r.stderr.strip().splitlines() or ["sem mensagem"])[-1]
        raise Falha(f"{' '.join(args[:3])}: {erro}")
    return r.stdout


def gh_json(rota, cwd):
    try:
        return json.loads(rodar(["gh", "api", rota], cwd))
    except json.JSONDecodeError as erro:
        raise Falha(f"gh api {rota}: resposta não é JSON") from erro


_filas = {}


def fila_no_github(base_repo, ref, cwd):
    """A `docs/fila.md` no GitHub, na ref pedida — uma chamada por ref."""
    if ref not in _filas:
        _filas[ref] = rodar(["gh", "api", "-H", "Accept: application/vnd.github.raw",
                             f"{base_repo}/contents/{FILA}?ref={ref}"], cwd)
    return _filas[ref]


def arquivos_do_pr(base, cwd):
    saida = rodar(
        ["gh", "api", "--paginate", f"{base}/files",
         "--jq", ".[] | .filename, (.previous_filename // empty)"], cwd,
    )
    return [linha.strip() for linha in saida.splitlines() if linha.strip()]


def ci_verde(base_repo, sha, cwd):
    """(True, None) com o check obrigatório verde e nenhum outro vermelho ou rodando."""
    runs = gh_json(f"{base_repo}/commits/{sha}/check-runs?per_page=100", cwd)
    lista = runs.get("check_runs")
    if not isinstance(lista, list):
        raise Falha("check-runs sem a lista check_runs")
    for run in lista:
        if run.get("status") != "completed":
            return False, f"CI ainda rodando ({run.get('name')})"
        if run.get("conclusion") not in CHECK_OK:
            return False, f"CI vermelho ({run.get('name')}: {run.get('conclusion')})"
    if not any(r.get("name") == CHECK_OBRIGATORIO and r.get("conclusion") == "success"
               for r in lista):
        return False, f"o check `{CHECK_OBRIGATORIO}` do CI não está verde (ausente ou pulado)"
    estado = gh_json(f"{base_repo}/commits/{sha}/status", cwd)
    if estado.get("total_count", 0) and estado.get("state") != "success":
        return False, f"status do commit {estado.get('state')}"
    return True, None


def decidir(entrada, cwd):
    """('allow' | 'ask', motivo)."""
    dados = entrada.get("tool_input") or {}
    owner, repo, numero = dados.get("owner"), dados.get("repo"), dados.get("pullNumber")
    if not owner or not repo or not isinstance(numero, (int, float)):
        raise Falha("tool_input sem owner, repo ou pullNumber")
    numero = int(numero)

    origem = rodar(["git", "remote", "get-url", "origin"], cwd).strip()
    if not re.search(rf"github\.com[:/]{re.escape(owner)}/{re.escape(repo)}(\.git)?/?$",
                     origem):
        return "ask", f"{owner}/{repo} no GitHub não é o origin deste repositório"

    metodo = dados.get("merge_method") or "merge"
    if metodo != "merge":
        return "ask", f"merge_method {metodo} — o projeto só faz merge commit (§10.5)"

    base_repo = f"repos/{owner}/{repo}"
    pr = gh_json(f"{base_repo}/pulls/{numero}", cwd)
    if pr.get("state") != "open":
        return "ask", f"PR #{numero} não está aberto"
    if (pr.get("base") or {}).get("ref") != "main":
        return "ask", f"PR #{numero} não aponta para a main"
    head = pr.get("head") or {}
    branch, sha = head.get("ref") or "", head.get("sha") or ""
    if not sha:
        raise Falha("PR sem head.sha")
    if ((head.get("repo") or {}).get("full_name") or "").lower() != f"{owner}/{repo}".lower():
        return "ask", f"PR #{numero} vem de fork — a branch não é deste repositório"
    if dados.get("expectedHeadSha") != sha:
        return "ask", (
            f"passe expectedHeadSha={sha} — o merge tem de ser do commit que o CI conferiu"
        )
    # A branch e o PR têm de ser da conta autenticada no `gh` (a da Thábata, que roda
    # as sessões): PR de outra pessoa nunca entra sem toque.
    login = gh_json("user", cwd).get("login")
    if not login or (pr.get("user") or {}).get("login") != login:
        return "ask", f"PR #{numero} não foi aberto pela conta {login}"

    # Sob o rodar-fila, a sessão só pode fazer merge da branch da própria tarefa.
    alvo = os.environ.get("RODAR_FILA_ALVO")
    if alvo and not (branch.startswith(f"{alvo}-") or branch == alvo):
        return "ask", f"a sessão é de {alvo}, e o PR é da branch {branch}"

    m = BRANCH_TAREFA.match(branch)
    a = BRANCH_APLICAR.match(branch)
    if m:
        modo = merges(fila_no_github(base_repo, "main", cwd)).get(m.group(1))
        if modo != "auto":
            return "ask", f"{m.group(1)} é `{modo or 'sem Merge na fila da main'}` — pare no PR"
        dono = m.group(1)
    elif a:
        # O nome da branch não basta: a issue tem de existir, aberta, com o rótulo
        # `aplicar` e aberta pela mesma conta (T-061 item 5).
        issue = gh_json(f"{base_repo}/issues/{a.group(1)}", cwd)
        rotulos = {(r or {}).get("name") for r in issue.get("labels") or []}
        if (issue.get("state") != "open" or "aplicar" not in rotulos
                or (issue.get("user") or {}).get("login") != login
                or issue.get("pull_request")):
            return "ask", f"issue #{a.group(1)} não é uma issue `aplicar` aberta por {login}"
        dono = f"issue aplicar #{a.group(1)}"
    else:
        return "ask", f"branch {branch} não é de tarefa nem de issue `aplicar`"

    arquivos = arquivos_do_pr(f"{base_repo}/pulls/{numero}", cwd)
    if os.environ.get("RODAR_FILA_SO_DOCUMENTO") == "1":
        fora = sorted({x for x in arquivos if not DOCUMENTO.match(x)})
        if fora or not arquivos:
            return "ask", (f"a tarefa é Tipo documento e o PR traz "
                           f"{', '.join(fora) or 'nenhum arquivo'} — fica para o merge manual")
    parada = [x for x in arquivos if any(p.search(x) for p in PARADA_POR_CAMINHO)]
    if parada:
        return "ask", f"{dono} toca a lista de parada: {', '.join(sorted(set(parada)))}"

    # Marcar `feito` mexe na fila em todo PR; mudar o Merge de uma tarefa (ou criar
    # tarefa nova) é decisão da Thábata — afrouxaria o portão dos merges seguintes.
    if FILA in arquivos:
        antes = merges(fila_no_github(base_repo, "main", cwd))
        depois = merges(fila_no_github(base_repo, sha, cwd))
        mudou = sorted(t for t in set(antes) | set(depois) if antes.get(t) != depois.get(t))
        if mudou:
            return "ask", f"o PR muda o Merge (ou cria tarefa) na fila: {', '.join(mudou)}"

    verde, motivo = ci_verde(base_repo, sha, cwd)
    if not verde:
        return "ask", motivo
    return "allow", f"{dono} é `auto`, CI verde em {sha[:7]}, nada da lista de parada"


def main():
    try:
        # O alarme interrompe a espera de qualquer chamada; `subprocess.run` mata o filho
        # quando a exceção passa por ele. Dentro do `try`: sem SIGALRM (Windows nativo),
        # o portão bloqueia em vez de rodar sem prazo.
        signal.signal(signal.SIGALRM, _estourou)
        signal.alarm(prazo_total())
        entrada = json.loads(sys.stdin.read())
        cwd = os.environ.get("CLAUDE_PROJECT_DIR") or entrada.get("cwd") or os.getcwd()
        decisao, motivo = decidir(entrada, cwd)
        signal.alarm(0)
    except Exception as erro:  # qualquer falha bloqueia — nunca cai no fluxo normal
        if hasattr(signal, "alarm"):
            signal.alarm(0)  # o alarme não interrompe o próprio bloqueio
        print(f"Portão do merge bloqueou: {erro}", file=sys.stderr)
        sys.exit(2)
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decisao,
            "permissionDecisionReason": f"Portão do merge (T-061): {motivo}",
        }
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
