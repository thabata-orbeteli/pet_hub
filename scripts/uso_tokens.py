#!/usr/bin/env python3
"""Uso de tokens do Claude Code neste repositório — o `/auditar-tokens`
(`claude/orquestracao-e-modelos.md` §6.5).

Lê os logs locais: `~/.claude/projects/<pasta do repositório>/**/*.jsonl` (sessões e, em
`subagents/`, os subagentes), as pastas das worktrees (`…--claude-worktrees-*`) e
`<git-common-dir>/rodar-fila/*.jsonl` (as sessões do `rodar-fila`). De cada linha usa só
`type`, `timestamp`, `requestId`, `message.id`, `message.model` e `message.usage` — **nunca
imprime conteúdo** de mensagem. A mesma resposta aparece em várias linhas (uma por bloco):
conta uma vez, por `message.id` + `requestId`. Linha sem `timestamp` (o stream do
`claude -p`) fica com o dia do arquivo.

Imprime dia × modelo × origem (sessão · subagente · fila) e o total por modelo.

`--auditoria` acrescenta o que entra em toda sessão — palavras do `CLAUDE.md` (tokens ≈
palavras × 1,47, calibrado pelo `/usage`), o `model:` de cada `.claude/agents/*.md` e o
tamanho da saída do hook de abertura —, compara com a última medição em
`<git-common-dir>/auditoria-tokens/` e salva a nova.

Uso: python3 scripts/uso_tokens.py [--dias N] [--auditoria]
"""

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

TOKENS_POR_PALAVRA = 1.47  # 12.933 palavras do CLAUDE.md antigo ≈ 19k tokens no /usage
CAMPOS = ("input", "output", "cache_criacao", "cache_leitura")
DO_USAGE = {
    "input": "input_tokens",
    "output": "output_tokens",
    "cache_criacao": "cache_creation_input_tokens",
    "cache_leitura": "cache_read_input_tokens",
}
MODELO_DO_AGENTE = re.compile(r"^model:\s*(\S+)\s*$", re.MULTILINE)


def _git(raiz, *args):
    r = subprocess.run(["git", *args], cwd=raiz, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def raiz_do_repositorio():
    return Path(_git(Path.cwd(), "rev-parse", "--show-toplevel") or Path.cwd())


def git_common_dir(raiz):
    saida = _git(raiz, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return Path(saida) if saida else raiz / ".git"


def pastas_de_projeto(base, raiz):
    """A pasta do repositório em `~/.claude/projects/` e as das worktrees dele: o Claude Code
    troca todo caractere que não é letra ou número por `-`."""
    nome = re.sub(r"[^A-Za-z0-9]", "-", str(raiz))
    pastas = [base / nome, *sorted(base.glob(nome + "--claude-worktrees-*"))]
    return [p for p in pastas if p.is_dir()]


def arquivos_de_log(pastas, pasta_fila):
    """(arquivo, origem) de cada `.jsonl`."""
    for pasta in pastas:
        for arq in sorted(pasta.rglob("*.jsonl")):
            yield arq, "subagente" if "subagents" in arq.relative_to(pasta).parts else "sessão"
    if pasta_fila is not None and pasta_fila.is_dir():
        for arq in sorted(pasta_fila.glob("*.jsonl")):
            yield arq, "fila"


def _dia(timestamp, arq):
    if isinstance(timestamp, str):
        try:
            momento = datetime.datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
            return momento.astimezone().date()
        except ValueError:
            pass
    return datetime.date.fromtimestamp(arq.stat().st_mtime)


def respostas(arquivos):
    """(dia, modelo, origem, usage) de cada resposta do modelo, uma vez só."""
    vistas = set()
    for arq, origem in arquivos:
        try:
            linhas = arq.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for linha in linhas:
            try:
                d = json.loads(linha)
            except ValueError:
                continue
            if not isinstance(d, dict) or d.get("type") != "assistant":
                continue
            msg = d.get("message")
            if not isinstance(msg, dict) or not isinstance(msg.get("usage"), dict):
                continue
            chave = (msg.get("id"), d.get("requestId"))
            if chave != (None, None):
                if chave in vistas:
                    continue
                vistas.add(chave)
            yield _dia(d.get("timestamp"), arq), str(msg.get("model") or "?"), origem, msg["usage"]


def somar(arquivos, desde):
    """{(dia, modelo, origem): {"msgs", input, output, cache_criacao, cache_leitura}}."""
    soma = defaultdict(lambda: dict.fromkeys(("msgs", *CAMPOS), 0))
    for dia, modelo, origem, usage in respostas(arquivos):
        if dia < desde:
            continue
        linha = soma[(dia, modelo, origem)]
        linha["msgs"] += 1
        for campo, chave in DO_USAGE.items():
            valor = usage.get(chave)
            if isinstance(valor, int):
                linha[campo] += valor
    return dict(soma)


def por_modelo(soma):
    total = defaultdict(lambda: dict.fromkeys(("msgs", *CAMPOS), 0))
    for (_, modelo, _), linha in soma.items():
        for campo, valor in linha.items():
            total[modelo][campo] += valor
    return dict(total)


def _n(valor):
    return f"{valor:,}".replace(",", ".")


def tabela(soma):
    cab = "| Dia | Modelo | Origem | Msgs | input | output | cache criação | cache leitura |"
    linhas = [cab, "|---|---|---|---|---|---|---|---|"]
    for (dia, modelo, origem), v in sorted(soma.items()):
        linhas.append(f"| {dia:%d/%m} | {modelo} | {origem} | {_n(v['msgs'])} | "
                      + " | ".join(_n(v[c]) for c in CAMPOS) + " |")
    linhas += ["", "| Modelo | Msgs | input | output | cache criação | cache leitura |",
               "|---|---|---|---|---|---|"]
    for modelo, v in sorted(por_modelo(soma).items()):
        linhas.append(f"| {modelo} | {_n(v['msgs'])} | "
                      + " | ".join(_n(v[c]) for c in CAMPOS) + " |")
    return "\n".join(linhas)


# ── auditoria ─────────────────────────────────────────────────────────────────


def saida_do_hook(raiz):
    """(linhas, palavras) da mensagem do hook de abertura, ou None."""
    hook = raiz / ".claude" / "hooks" / "lembrete-etapa.sh"
    if not hook.is_file():
        return None
    try:
        r = subprocess.run(["sh", str(hook)], cwd=raiz, capture_output=True, text=True,
                           timeout=30, env={**os.environ, "LEMBRETE_PRAZO_FETCH": "3"})
        msg = json.loads(r.stdout)["systemMessage"]
    except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError):
        return None
    return len(msg.splitlines()), len(msg.split())


def medir(raiz, soma):
    claude_md = raiz / "CLAUDE.md"
    palavras = len(claude_md.read_text(encoding="utf-8").split()) if claude_md.is_file() else 0
    agentes = {}
    for arq in sorted((raiz / ".claude" / "agents").glob("*.md")):
        m = MODELO_DO_AGENTE.search(arq.read_text(encoding="utf-8"))
        agentes[arq.stem] = m.group(1) if m else "—"
    hook = saida_do_hook(raiz)
    return {
        "data": datetime.datetime.now().isoformat(timespec="seconds"),
        "claude_md_palavras": palavras,
        "claude_md_tokens": round(palavras * TOKENS_POR_PALAVRA),
        "agentes": agentes,
        "hook_linhas": hook[0] if hook else None,
        "hook_palavras": hook[1] if hook else None,
        "uso": por_modelo(soma),
    }


def ultima_medicao(pasta):
    arquivos = sorted(pasta.glob("*.json")) if pasta.is_dir() else []
    if not arquivos:
        return None
    try:
        return json.loads(arquivos[-1].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def salvar(pasta, medicao):
    pasta.mkdir(parents=True, exist_ok=True)
    nome = datetime.datetime.now().strftime("%Y-%m-%d-%H%M%S") + ".json"
    fd = os.open(pasta / nome, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(medicao, f, ensure_ascii=False, indent=2)
    return pasta / nome


def _comparar(nome, agora, antes):
    if antes is None or agora is None:
        return f"- {nome}: {agora if agora is not None else '—'}"
    return f"- {nome}: {antes} → {agora} ({agora - antes:+})"


def relatorio_auditoria(medicao, anterior):
    a = anterior or {}
    linhas = [
        "## Auditoria"
        + (f" — comparada com {a['data']}" if anterior else " — primeira medição"),
        _comparar("CLAUDE.md, palavras", medicao["claude_md_palavras"],
                  a.get("claude_md_palavras")),
        _comparar("CLAUDE.md, tokens (≈ palavras × 1,47)", medicao["claude_md_tokens"],
                  a.get("claude_md_tokens")),
        _comparar("hook de abertura, linhas", medicao["hook_linhas"], a.get("hook_linhas")),
        _comparar("hook de abertura, palavras", medicao["hook_palavras"],
                  a.get("hook_palavras")),
        "- agentes: " + " · ".join(f"{k} = {v}" for k, v in medicao["agentes"].items()),
    ]
    antes_agentes = a.get("agentes")
    if antes_agentes is not None and antes_agentes != medicao["agentes"]:
        linhas.append(f"  (antes: {' · '.join(f'{k} = {v}' for k, v in antes_agentes.items())})")
    return "\n".join(linhas)


def principal(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--dias", type=int, default=7, help="últimos N dias, hoje incluso (7)")
    p.add_argument("--auditoria", action="store_true")
    p.add_argument("--raiz", type=Path, help=argparse.SUPPRESS)
    p.add_argument("--projetos", type=Path, help=argparse.SUPPRESS)
    p.add_argument("--fila", type=Path, help=argparse.SUPPRESS)
    p.add_argument("--historico", type=Path, help=argparse.SUPPRESS)
    p.add_argument("--hoje", type=datetime.date.fromisoformat, help=argparse.SUPPRESS)
    args = p.parse_args(argv)

    raiz = (args.raiz or raiz_do_repositorio()).resolve()
    comum = git_common_dir(raiz)
    base = args.projetos or Path.home() / ".claude" / "projects"
    pasta_fila = args.fila or comum / "rodar-fila"
    hoje = args.hoje or datetime.date.today()
    desde = hoje - datetime.timedelta(days=max(args.dias, 1) - 1)

    soma = somar(arquivos_de_log(pastas_de_projeto(base, raiz), pasta_fila), desde)
    print(f"## Uso de tokens desde {desde:%d/%m/%Y} (respostas únicas)\n")
    print(tabela(soma) if soma else "Nenhuma resposta no período.")

    if args.auditoria:
        historico = args.historico or comum / "auditoria-tokens"
        anterior = ultima_medicao(historico)
        medicao = medir(raiz, soma)
        print()
        print(relatorio_auditoria(medicao, anterior))
        print(f"\nMedição salva em {salvar(historico, medicao)}")
    return 0


if __name__ == "__main__":
    sys.exit(principal())
