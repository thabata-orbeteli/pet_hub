"""Apoio dos testes da T-061 — portão do merge e `rodar-fila.sh`.

Sem rede: o origin é um repositório bare no `tmp_path`, e `gh` e `claude` são
falsos, postos na frente do `PATH`. Os dois falsos guardam estado num JSON
(`estado.json`) e registram cada chamada em `chamadas.jsonl`, para o teste
conferir o que o código pediu. O `claude` falso fala `stream-json` (um evento por
linha, `roteiro()` monta os de uma sessão típica) e, no merge, fecha a issue citada
com palavra-chave no corpo do PR, como o GitHub.

GIT_* e RODAR_FILA_* do ambiente saem. Dentro do pre-commit o git exporta GIT_INDEX_FILE, que
apontaria os repositórios de teste para o índice do projeto (T-059).
"""

import json
import os
import subprocess
import sys

# Montado na importação — antes da fixture do conftest —, então tira por conta própria
# as variáveis de uma sessão do `rodar-fila` (RODAR_FILA_ALVO decide o portão do merge).
# Teste que precisa de uma põe a sua. `tests/test_isolamento_rodar_fila.py`.
ENV_SEM_GIT = {k: v for k, v in os.environ.items()
               if not k.startswith(("GIT_", "RODAR_FILA_"))}
IDENTIDADE = {
    "GIT_AUTHOR_NAME": "teste", "GIT_AUTHOR_EMAIL": "teste@exemplo.invalid",
    "GIT_COMMITTER_NAME": "teste", "GIT_COMMITTER_EMAIL": "teste@exemplo.invalid",
}

CABECALHO = """# Fila

## Formato

```markdown
### T-000 · título curto

| | |
|---|---|
| **Status** | `a fazer` · `feito` |
| **Merge** | `auto` · `manual` |
```

## Tarefas

"""


def tarefa(tid, titulo, status="`a fazer`", merge="`auto`", objetivo="Uma frase.",
           para_se=None, modelo="`opusplan` · `high`", revisores="*nenhum (§3.1.1)*",
           tipo=None):
    # 22/11/2026: padrão `opusplan`, o valor comum da fila — `opus` declarado leva a tarefa
    # para Opus (rodar_fila.escolher_modelo), e quem testa isso passa `modelo` explícito.
    linhas = [
        f"### {tid} · {titulo}", "", "| | |", "|---|---|",
        "| **Etapa** | infra |",
        f"| **Modelo / esforço** | {modelo} |",
        f"| **Revisores** | {revisores} |",
        *([f"| **Tipo** | {tipo} |"] if tipo else []),
        f"| **Status** | {status} |",
        f"| **Merge** | {merge} |",
        "", f"**Objetivo.** {objetivo}", "",
        "**Pronto quando.**", "- testes: algum.", "",
    ]
    if para_se:
        linhas += [f"**Para se.** {para_se}", ""]
    return "\n".join(linhas)


def fila(*tarefas):
    return CABECALHO + "\n".join(tarefas)


def git(cwd, *args):
    return subprocess.run(
        ["git", "-c", "commit.gpgsign=false", *args], cwd=cwd,
        env=ENV_SEM_GIT | IDENTIDADE, check=True, capture_output=True, text=True,
    ).stdout


def repositorio(tmp_path, texto_fila, dono="dono", nome="pet_hub", feitas=None):
    """Origin bare em `github.com/{dono}/{nome}.git` (o portão confere o GitHub e
    owner/repo pela URL) e um clone em `clone/`, com a fila na main publicada — e a
    `docs/fila-feitas.md`, quando `feitas` é dada."""
    origin = tmp_path / "github.com" / dono / f"{nome}.git"
    origin.parent.mkdir(parents=True, exist_ok=True)
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    git(tmp_path, "clone", "-q", str(origin), "clone")
    clone = tmp_path / "clone"
    (clone / "docs").mkdir()
    (clone / "docs" / "fila.md").write_text(texto_fila, encoding="utf-8")
    git(clone, "add", "docs/fila.md")
    if feitas is not None:
        (clone / "docs" / "fila-feitas.md").write_text(feitas, encoding="utf-8")
        git(clone, "add", "docs/fila-feitas.md")
    git(clone, "commit", "-q", "-m", "fila")
    git(clone, "push", "-q", "-u", "origin", "HEAD:main")
    return clone


GH_FALSO = r'''
import json, os, sys
estado_arq = os.environ["FALSO_ESTADO"]
with open(estado_arq, encoding="utf-8") as f:
    e = json.load(f)
args = sys.argv[1:]
with open(os.environ["FALSO_CHAMADAS"], "a", encoding="utf-8") as f:
    f.write(json.dumps(["gh", *args], ensure_ascii=False) + "\n")

def salvar():
    with open(estado_arq, "w", encoding="utf-8") as f:
        json.dump(e, f, ensure_ascii=False)

def opcao(nome, padrao=None):
    return args[args.index(nome) + 1] if nome in args else padrao

for prefixo, segundos in e.get("dormir", {}).items():
    if " ".join(args).startswith(prefixo):
        import time
        time.sleep(segundos)

for prefixo in e.get("falhar", []):
    if " ".join(args).startswith(prefixo):
        print("falha simulada", file=sys.stderr); sys.exit(1)

def edicoes(item):
    # `editor`/`edicoes` no item do estado simulam a edição por outra conta.
    editor = item.get("editor")
    nos = [{"editor": {"login": x} if x else None} for x in item.get("edicoes", [])]
    return {"editor": {"login": editor} if editor else None,
            "lastEditedAt": "2026-11-20T12:00:00Z" if editor or nos else None,
            "userContentEdits": {"totalCount": len(nos), "nodes": nos}}

if args[:2] == ["api", "graphql"]:
    if "graphql" in e:  # resposta crua, para testar a leitura de resposta incompleta
        print(json.dumps(e["graphql"])); sys.exit(0)
    campos = [args[i + 1] for i, a in enumerate(args) if a == "-F"]
    numero = int(next(c for c in campos if c.startswith("numero=")).split("=", 1)[1])
    issue = next(i for i in e["issues"] if i["number"] == numero)
    comentarios = [{"author": c["author"], "body": c["body"], **edicoes(c)}
                   for c in issue["comments"]]
    no = {"author": issue["author"], "body": issue["body"], **edicoes(issue),
          "comments": {"totalCount": len(comentarios), "nodes": comentarios}}
    print(json.dumps({"data": {"repository": {"issue": no}}})); sys.exit(0)

if args[0] == "api":
    valores = {opcao("--jq"), opcao("-H")}
    rota = next(a for a in args[1:] if not a.startswith("-") and a not in valores)
    if rota == "user":
        print(json.dumps({"login": e["login"]})); sys.exit(0)
    if "--jq" in args and rota.endswith("/comments"):
        # Comentários da issue: um corpo por linha, em JSON (`.[] | .body | @json`).
        if rota not in e.get("comentarios", {}):
            print(f"404 {rota}", file=sys.stderr); sys.exit(1)
        print("\n".join(json.dumps(b, ensure_ascii=False) for b in e["comentarios"][rota]))
        sys.exit(0)
    if "--jq" in args:  # a lista de arquivos do PR
        print("\n".join(e["arquivos"].get(rota, []))); sys.exit(0)
    if rota not in e["api"]:
        print(f"404 {rota}", file=sys.stderr); sys.exit(1)
    resposta = e["api"][rota]
    print(resposta if isinstance(resposta, str) else json.dumps(resposta)); sys.exit(0)

def colacao(nome):
    # Como o GitHub compara nome de label: sem acento e sem maiúscula ("decisao" e
    # "decisão" colidem na criação), mas a busca por nome no PATCH é exata.
    import unicodedata
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", nome)
                         if not unicodedata.combining(c))
    return sem_acento.casefold()

if args[:2] == ["label", "list"]:
    print(json.dumps([{"name": n} for n in e.get("labels", [])])); sys.exit(0)

if args[:2] == ["label", "create"]:
    nome, existentes = args[2], e.setdefault("labels", [])
    if any(colacao(x) == colacao(nome) for x in existentes):
        if "--force" not in args:
            print("HTTP 422: Validation Failed (already_exists)", file=sys.stderr); sys.exit(1)
        if nome not in existentes:  # o gh tenta o PATCH pelo nome exato
            from urllib.parse import quote
            print(f"HTTP 404: Not Found (https://api.github.com/repos/dono/pet_hub/labels/"
                  f"{quote(nome)})", file=sys.stderr)
            sys.exit(1)
        e.setdefault("atualizadas", []).append(nome); salvar(); sys.exit(0)
    if nome in e.get("label_falha", []):
        print("HTTP 403: Resource not accessible by integration", file=sys.stderr); sys.exit(1)
    existentes.append(nome)
    e.setdefault("rotulos", []).append(nome); salvar(); sys.exit(0)

if args[:2] == ["issue", "list"]:
    rotulo = opcao("--label")
    print(json.dumps([i for i in e["issues"]
                      if rotulo in i["labels"] and i["state"] == "open"]))
    sys.exit(0)

if args[:2] == ["issue", "create"]:
    n = max([i["number"] for i in e["issues"]] + [100]) + 1
    url = f"https://github.com/dono/pet_hub/issues/{n}"
    e["issues"].append({"number": n, "title": opcao("--title"), "body": opcao("--body"),
                        "author": {"login": e["login"]}, "labels": [opcao("--label")],
                        "state": "open", "url": url, "comments": [],
                        "createdAt": "2026-11-19T12:00:00Z"})
    salvar(); print(url); sys.exit(0)

if args[:2] in (["issue", "comment"], ["issue", "close"]):
    issue = next(i for i in e["issues"] if i["number"] == int(args[2]))
    if args[1] == "comment":
        issue["comments"].append({"author": {"login": e["login"]}, "body": opcao("--body")})
    else:
        issue["state"] = "closed"
    salvar(); sys.exit(0)

if args[:2] == ["issue", "view"]:
    issue = next(i for i in e["issues"] if i["number"] == int(args[2]))
    # `fechar_na_leitura`: o GitHub que fecha pelo `Closes` com atraso (na N-ésima leitura).
    leituras = e.setdefault("leituras", {})
    leituras[args[2]] = leituras.get(args[2], 0) + 1
    if leituras[args[2]] >= e.get("fechar_na_leitura", {}).get(args[2], 10**6):
        issue["state"] = "closed"
    salvar()
    print(json.dumps({"state": issue["state"].upper()})); sys.exit(0)

if args[:2] == ["pr", "list"]:
    print(json.dumps([{k: p[k] for k in ("number", "headRefName", "url")} for p in e["prs"]]))
    sys.exit(0)

if args[:2] in (["pr", "view"], ["pr", "edit"]):
    mesclados = e.get("mesclados", [])
    pr = next(p for p in e["prs"] + mesclados if args[2] in (p["url"], str(p["number"])))
    if args[1] == "view":
        estado = "MERGED" if pr in mesclados else "OPEN"
        print(json.dumps({"body": pr.get("body", ""), "state": estado})); sys.exit(0)
    pr["body"] = opcao("--body"); salvar(); sys.exit(0)

if args[:2] == ["pr", "checks"]:
    sys.exit(e.get("checks", {}).get(args[2], 0))

print(f"gh falso não conhece: {args}", file=sys.stderr)
sys.exit(1)
'''

CLAUDE_FALSO = r'''
import json, os, subprocess, sys, time
estado_arq = os.environ["FALSO_ESTADO"]
with open(estado_arq, encoding="utf-8") as f:
    e = json.load(f)
with open(os.environ["FALSO_CHAMADAS"], "a", encoding="utf-8") as f:
    f.write(json.dumps(["claude", *sys.argv[1:]], ensure_ascii=False) + "\n")
with open(os.environ["FALSO_CHAMADAS"] + ".env", "a", encoding="utf-8") as f:
    f.write(json.dumps({k: os.environ.get(k) for k in
                        ("RODAR_FILA_ALVO", "RODAR_FILA_RESULTADO", "RODAR_FILA_SO_DOCUMENTO",
                         "RODAR_FILA_MERGE_MANUAL", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "BASH_DEFAULT_TIMEOUT_MS",
                         "BASH_MAX_TIMEOUT_MS")}) + "\n")

pasta = os.path.dirname(estado_arq)
rodando = os.path.join(pasta, "claude-rodando")
if os.path.exists(rodando):
    print("DUAS SESSÕES AO MESMO TEMPO", file=sys.stderr); sys.exit(9)
open(rodando, "w").close()
with open(os.path.join(pasta, "claude.pid"), "w") as f:
    f.write(str(os.getpid()))
time.sleep(0.05)

def emitir(evento):
    # --output-format stream-json: um evento JSON por linha, na hora.
    print(json.dumps(evento, ensure_ascii=False), flush=True)

sessao = e["sessoes"].pop(0)
# `stream`: um .jsonl de uma sessão real, emitido linha a linha como veio — com o
# init, os `result` e o stderr do claude no meio. Sem ele, init e result falsos.
if sessao.get("stream"):
    with open(sessao["stream"], encoding="utf-8") as f:
        for linha in f:
            print(linha.rstrip("\n"), flush=True)
else:
    emitir({"type": "system", "subtype": "init", "model": "claude-opus-5-5"})
for evento in sessao.get("eventos", []):
    if isinstance(evento, dict) and "_cru" in evento:  # stderr, linha partida
        print(evento["_cru"], flush=True)
    else:
        emitir(evento)
    time.sleep(0.01)
if sessao.get("dormir"):
    with open(estado_arq, "w", encoding="utf-8") as f:
        json.dump(e, f, ensure_ascii=False)  # a sessão já saiu da lista
    time.sleep(sessao["dormir"])
env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
env.update({"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@x.invalid",
            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@x.invalid"})

def git(*a):
    subprocess.run(["git", *a], check=True, capture_output=True, env=env)

if sessao.get("branch"):
    git("push", "-q", "origin", f"HEAD:refs/heads/{sessao['branch']}")
if sessao.get("pr"):
    e["prs"].append(sessao["pr"])
if sessao.get("checks"):
    e.setdefault("checks", {}).update(sessao["checks"])
if sessao.get("feito_na_main"):
    tid = sessao["feito_na_main"]
    git("pull", "-q", "--ff-only", "origin", "main")
    texto = open("docs/fila.md", encoding="utf-8").read()
    cabeca, _, resto = texto.partition(f"### {tid} ·")
    resto = resto.replace("| **Status** | `a fazer` |", "| **Status** | `feito` |", 1)
    open("docs/fila.md", "w", encoding="utf-8").write(cabeca + f"### {tid} ·" + resto)
    git("commit", "-q", "-am", f"{tid} feito")
    git("push", "-q", "origin", "HEAD:main")
# `mesclar`: o merge saiu de fato no GitHub (padrão: o que o resultado diz).
if sessao.get("mesclar", (sessao.get("resultado") or {}).get("merge_feito")) and sessao.get("pr"):
    fechar_pela_palavra(e, sessao["pr"])

with open(estado_arq, "w", encoding="utf-8") as f:
    json.dump(e, f, ensure_ascii=False)
if sessao.get("resultado") is not None:
    with open(os.environ["RODAR_FILA_RESULTADO"], "w", encoding="utf-8") as f:
        json.dump(sessao["resultado"], f, ensure_ascii=False)
os.remove(rodando)
if not sessao.get("stream"):
    emitir({"type": "result", "subtype": "success", "num_turns": 7, "duration_ms": 90000})
'''

# Como o GitHub fecha issue no merge de um PR para a branch padrão: palavra-chave no
# corpo (`Closes #N`, `Fixes #N`, `Resolves #N` e variações). `Refs #N` não fecha.
FECHAR_PELA_PALAVRA = r'''
import re

def fechar_pela_palavra(e, pr):
    e["prs"] = [p for p in e["prs"] if p["url"] != pr["url"]]
    e.setdefault("mesclados", []).append(pr)
    corpo = pr.get("body") or ""
    for n in re.findall(r"(?i)\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):?\s+#(\d+)\b", corpo):
        for issue in e["issues"]:
            if issue["number"] == int(n):
                issue["state"] = "closed"
'''


def mesclar_a_mao(tmp_path, url):
    """O merge manual da Thábata no GitHub: o PR sai da lista de abertos, e a issue com
    palavra-chave no corpo do PR fecha."""
    estado = ler_estado(tmp_path)
    pr = next(p for p in estado["prs"] if p["url"] == url)
    escopo = {}
    exec(FECHAR_PELA_PALAVRA, escopo)
    escopo["fechar_pela_palavra"](estado, pr)
    (tmp_path / "estado.json").write_text(json.dumps(estado, ensure_ascii=False),
                                          encoding="utf-8")


# --- eventos do stream-json do `claude -p` -----------------------------------------


def ev_uso(id_, nome, entrada):
    return {"type": "assistant",
            "message": {"content": [{"type": "tool_use", "id": id_, "name": nome,
                                     "input": entrada}]}}


def ev_resultado(id_, texto, erro=False):
    return {"type": "user",
            "message": {"content": [{"type": "tool_result", "tool_use_id": id_,
                                     "content": [{"type": "text", "text": texto}],
                                     "is_error": erro}]}}


def ev_bash(id_, comando, saida, erro=False):
    return [ev_uso(id_, "Bash", {"command": comando}), ev_resultado(id_, saida, erro)]


def roteiro(pr, branch, merge=None):
    """Uma sessão do começo ao PR: edita, testa, commita, abre o PR, espera o CI e —
    `merge` True/False — pede o merge ao portão, que libera ou recusa."""
    url = f"https://github.com/dono/pet_hub/pull/{pr}"
    eventos = [
        ev_uso("e1", "Edit", {"file_path": "docs/status.md", "old_string": "a",
                              "new_string": "b"}),
        ev_resultado("e1", "ok"),
        ev_uso("e2", "Write", {"file_path": "docs/status.md", "content": "b"}),
        ev_resultado("e2", "ok"),
        *ev_bash("b1", ".venv/bin/pytest -q", "...\n3 passed in 0.12s"),
        *ev_bash("b2", "git add docs/status.md && git commit -m 'x'",
                 f"[{branch} abc1234] x\n 1 file changed"),
        *ev_bash("b3", "gh pr create --title x --body y", url),
        *ev_bash("b4", f"gh pr checks {pr} --watch", "test\tpass"),
    ]
    if merge is not None:
        eventos.append(ev_uso("m1", "mcp__github__merge_pull_request",
                              {"pullNumber": pr, "merge_method": "merge"}))
        eventos.append(ev_resultado("m1", "merged" if merge else
                                    "PreToolUse:mcp__github__merge_pull_request hook "
                                    "error: portão: Merge `manual` na fila", not merge))
    return eventos


def instalar_falsos(tmp_path, estado):
    """Põe `gh` e `claude` falsos num `bin/` e devolve o env que os usa."""
    pasta = tmp_path / "bin"
    pasta.mkdir()
    for nome, codigo in (("gh", GH_FALSO), ("claude", FECHAR_PELA_PALAVRA + CLAUDE_FALSO)):
        arq = pasta / nome
        arq.write_text(f"#!{sys.executable}\n{codigo}", encoding="utf-8")
        arq.chmod(0o755)
    estado_arq = tmp_path / "estado.json"
    estado_arq.write_text(json.dumps(estado, ensure_ascii=False), encoding="utf-8")
    return ENV_SEM_GIT | IDENTIDADE | {
        "PATH": f"{pasta}{os.pathsep}{os.environ['PATH']}",
        "FALSO_ESTADO": str(estado_arq),
        "FALSO_CHAMADAS": str(tmp_path / "chamadas.jsonl"),
    }


def ler_estado(tmp_path):
    return json.loads((tmp_path / "estado.json").read_text(encoding="utf-8"))


def chamadas(tmp_path):
    arq = tmp_path / "chamadas.jsonl"
    if not arq.exists():
        return []
    return [json.loads(linha) for linha in arq.read_text(encoding="utf-8").splitlines()]
