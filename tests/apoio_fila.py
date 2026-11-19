"""Apoio dos testes da T-061 — portão do merge e `rodar-fila.sh`.

Sem rede: o origin é um repositório bare no `tmp_path`, e `gh` e `claude` são
falsos, postos na frente do `PATH`. Os dois falsos guardam estado num JSON
(`estado.json`) e registram cada chamada em `chamadas.jsonl`, para o teste
conferir o que o código pediu.

GIT_* do ambiente sai: dentro do pre-commit o git exporta GIT_INDEX_FILE, que
apontaria os repositórios de teste para o índice do projeto (T-059).
"""

import json
import os
import subprocess
import sys

ENV_SEM_GIT = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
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
           para_se=None, modelo="`opus` · `high`"):
    linhas = [
        f"### {tid} · {titulo}", "", "| | |", "|---|---|",
        "| **Etapa** | infra |",
        f"| **Modelo / esforço** | {modelo} |",
        "| **Revisores** | *nenhum (§3.1.1)* |",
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


def repositorio(tmp_path, texto_fila, dono="dono", nome="pet_hub"):
    """Origin bare em `github.com/{dono}/{nome}.git` (o portão confere o GitHub e
    owner/repo pela URL) e um clone em `clone/`, com a fila na main publicada."""
    origin = tmp_path / "github.com" / dono / f"{nome}.git"
    origin.parent.mkdir(parents=True, exist_ok=True)
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    git(tmp_path, "clone", "-q", str(origin), "clone")
    clone = tmp_path / "clone"
    (clone / "docs").mkdir()
    (clone / "docs" / "fila.md").write_text(texto_fila, encoding="utf-8")
    git(clone, "add", "docs/fila.md")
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
    return {"editor": {"login": editor} if editor else None,
            "userContentEdits": {"nodes": [{"editor": {"login": x} if x else None}
                                           for x in item.get("edicoes", [])]}}

if args[:2] == ["api", "graphql"]:
    campos = [args[i + 1] for i, a in enumerate(args) if a == "-F"]
    numero = int(next(c for c in campos if c.startswith("numero=")).split("=", 1)[1])
    issue = next(i for i in e["issues"] if i["number"] == numero)
    no = {"author": issue["author"], "body": issue["body"], **edicoes(issue),
          "comments": {"nodes": [{"author": c["author"], "body": c["body"], **edicoes(c)}
                                 for c in issue["comments"]]}}
    print(json.dumps({"data": {"repository": {"issue": no}}})); sys.exit(0)

if args[0] == "api":
    valores = {opcao("--jq"), opcao("-H")}
    rota = next(a for a in args[1:] if not a.startswith("-") and a not in valores)
    if rota == "user":
        print(json.dumps({"login": e["login"]})); sys.exit(0)
    if "--jq" in args:  # só a lista de arquivos do PR usa --jq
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

if args[:2] == ["pr", "list"]:
    print(json.dumps(e["prs"])); sys.exit(0)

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
                        ("RODAR_FILA_ALVO", "RODAR_FILA_RESULTADO")}) + "\n")

rodando = os.path.join(os.path.dirname(estado_arq), "claude-rodando")
if os.path.exists(rodando):
    print("DUAS SESSÕES AO MESMO TEMPO", file=sys.stderr); sys.exit(9)
open(rodando, "w").close()
time.sleep(0.05)

sessao = e["sessoes"].pop(0)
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

with open(estado_arq, "w", encoding="utf-8") as f:
    json.dump(e, f, ensure_ascii=False)
if sessao.get("resultado") is not None:
    with open(os.environ["RODAR_FILA_RESULTADO"], "w", encoding="utf-8") as f:
        json.dump(sessao["resultado"], f, ensure_ascii=False)
os.remove(rodando)
print(json.dumps({"result": "ok"}))
'''


def instalar_falsos(tmp_path, estado):
    """Põe `gh` e `claude` falsos num `bin/` e devolve o env que os usa."""
    pasta = tmp_path / "bin"
    pasta.mkdir()
    for nome, codigo in (("gh", GH_FALSO), ("claude", CLAUDE_FALSO)):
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
