"""`scripts/uso_tokens.py` — o `/auditar-tokens` (`claude/orquestracao-e-modelos.md` §6.5).

Os logs são fabricados num `tmp_path`, com a forma dos do Claude Code: a mesma resposta em
várias linhas (uma por bloco), subagente em `subagents/`, e o stream do `claude -p` (o
`rodar-fila`) sem `timestamp` nem `requestId`. O texto das mensagens leva uma marca que
nunca pode aparecer na saída."""

import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SCRIPT = RAIZ / "scripts" / "uso_tokens.py"
MARCA = "CONTEUDO-QUE-NAO-PODE-SAIR"
HOJE = datetime.datetime.now().astimezone()


def _ts(dias_atras=0, hoje=None):
    return ((hoje or HOJE) - datetime.timedelta(days=dias_atras)).isoformat()


def resposta(msg_id, req, modelo="claude-opus-5-5", entrada=10, saida=100, criacao=1000,
             leitura=5000, dias_atras=0, hoje=None):
    return {
        "type": "assistant", "timestamp": _ts(dias_atras, hoje), "requestId": req,
        "message": {
            "id": msg_id, "model": modelo,
            "content": [{"type": "text", "text": f"resposta {MARCA}"}],
            "usage": {"input_tokens": entrada, "output_tokens": saida,
                      "cache_creation_input_tokens": criacao,
                      "cache_read_input_tokens": leitura},
        },
    }


def escrever(arq, *linhas):
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text("\n".join(json.dumps(l) for l in linhas) + "\n", encoding="utf-8")


def montar(tmp_path):
    """Repositório falso, a pasta dele em `projects/` e a pasta do rodar-fila."""
    repo = tmp_path / "repo_x"
    (repo / ".claude" / "agents").mkdir(parents=True)
    (repo / "CLAUDE.md").write_text("um dois três quatro cinco seis sete oito nove dez\n",
                                    encoding="utf-8")
    (repo / ".claude" / "agents" / "revisor.md").write_text(
        "---\nname: revisor\nmodel: sonnet\n---\ntexto\n", encoding="utf-8")
    (repo / ".claude" / "agents" / "sem-modelo.md").write_text(
        "---\nname: sem-modelo\n---\ntexto\n", encoding="utf-8")
    projetos = tmp_path / "projects"
    pasta = projetos / re.sub(r"[^A-Za-z0-9]", "-", str(repo.resolve()))
    fila = tmp_path / "rodar-fila"
    return repo, projetos, pasta, fila


def rodar(repo, projetos, fila, *args, historico=None):
    cmd = [sys.executable, str(SCRIPT), "--raiz", str(repo), "--projetos", str(projetos),
           "--fila", str(fila), *args]
    if historico is not None:
        cmd += ["--historico", str(historico)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_conta_cada_resposta_uma_vez_e_separa_a_origem(tmp_path):
    repo, projetos, pasta, fila = montar(tmp_path)
    blocos = [resposta("msg_1", "req_1"), resposta("msg_1", "req_1"), resposta("msg_1", "req_1")]
    escrever(pasta / "sessao.jsonl",
             {"type": "user", "timestamp": _ts(), "message": {"content": f"pedido {MARCA}"}},
             *blocos, resposta("msg_2", "req_2"))
    escrever(pasta / "sessao" / "subagents" / "agent-1.jsonl",
             resposta("msg_3", "req_3", modelo="claude-sonnet-5-5"))
    escrever(fila / "2026-12-04-100000-sessao-1.jsonl",
             {"type": "assistant", "message": {"id": "msg_4", "model": "claude-sonnet-5-5",
                                               "content": [{"type": "text", "text": MARCA}],
                                               "usage": {"input_tokens": 1,
                                                         "output_tokens": 2}}})

    saida = rodar(repo, projetos, fila)

    assert MARCA not in saida
    assert "| claude-opus-5-5 | sessão | 2 | 20 | 200 | 2.000 | 10.000 |" in saida
    assert "| claude-sonnet-5-5 | subagente | 1 | 10 | 100 | 1.000 | 5.000 |" in saida
    assert "| claude-sonnet-5-5 | fila | 1 | 1 | 2 | 0 | 0 |" in saida
    assert "| claude-opus-5-5 | 2 | 20 | 200 | 2.000 | 10.000 |" in saida  # total do modelo


def test_corta_pelos_dias(tmp_path):
    """Com a hora parada ao meio-dia, e o script no mesmo dia (`--hoje`): o `HOJE` do
    módulo nasce quando a suíte começa, e o CI que atravessava a meia-noite falhava aqui."""
    meio_dia = datetime.datetime(2026, 12, 10, 12, 0).astimezone()
    hoje = ("--hoje", "2026-12-10")
    repo, projetos, pasta, fila = montar(tmp_path)
    escrever(pasta / "s.jsonl", resposta("a", "1", dias_atras=0, hoje=meio_dia),
             resposta("b", "2", dias_atras=6, hoje=meio_dia),
             resposta("c", "3", dias_atras=7, hoje=meio_dia))

    assert "| claude-opus-5-5 | 2 |" in rodar(repo, projetos, fila, *hoje)  # 7 dias, hoje incluso
    assert "| claude-opus-5-5 | 1 |" in rodar(repo, projetos, fila, *hoje, "--dias", "1")


def test_worktree_entra_e_outro_repositorio_nao(tmp_path):
    repo, projetos, pasta, fila = montar(tmp_path)
    escrever(Path(str(pasta) + "--claude-worktrees-x") / "s.jsonl", resposta("a", "1"))
    escrever(Path(str(pasta) + "-outro") / "s.jsonl", resposta("b", "2"))

    assert "| claude-opus-5-5 | 1 |" in rodar(repo, projetos, fila)


def test_sem_log_avisa(tmp_path):
    repo, projetos, _, fila = montar(tmp_path)

    assert "Nenhuma resposta no período." in rodar(repo, projetos, fila)


def test_auditoria_compara_com_a_medicao_anterior_e_salva(tmp_path):
    repo, projetos, pasta, fila = montar(tmp_path)
    escrever(pasta / "s.jsonl", resposta("a", "1"))
    historico = tmp_path / "auditoria"
    historico.mkdir()
    (historico / "2026-12-01-090000.json").write_text(json.dumps({
        "data": "2026-12-01T09:00:00", "claude_md_palavras": 30, "claude_md_tokens": 44,
        "agentes": {"revisor": "opus"}, "hook_linhas": None, "hook_palavras": None,
    }), encoding="utf-8")

    saida = rodar(repo, projetos, fila, "--auditoria", historico=historico)

    assert "comparada com 2026-12-01T09:00:00" in saida
    assert "- CLAUDE.md, palavras: 30 → 10 (-20)" in saida
    assert "- CLAUDE.md, tokens (≈ palavras × 1,47): 44 → 15 (-29)" in saida
    assert "revisor = sonnet · sem-modelo = —" in saida
    assert "(antes: revisor = opus)" in saida
    salvas = sorted(historico.glob("*.json"))
    assert len(salvas) == 2
    nova = json.loads(salvas[-1].read_text(encoding="utf-8"))
    assert nova["claude_md_palavras"] == 10
    assert nova["uso"]["claude-opus-5-5"]["msgs"] == 1
    assert oct(os.stat(salvas[-1]).st_mode & 0o777) == "0o600"
    assert MARCA not in saida


def test_auditoria_primeira_medicao(tmp_path):
    repo, projetos, _, fila = montar(tmp_path)
    historico = tmp_path / "auditoria"

    saida = rodar(repo, projetos, fila, "--auditoria", historico=historico)

    assert "## Auditoria — primeira medição" in saida
    assert "- CLAUDE.md, palavras: 10" in saida
    assert len(list(historico.glob("*.json"))) == 1


def test_auditoria_mede_o_hook_de_verdade(tmp_path):
    """No repositório real: a saída do hook de abertura é medida (linhas e palavras)."""
    historico = tmp_path / "auditoria"
    projetos = tmp_path / "vazio"
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}

    r = subprocess.run([sys.executable, str(SCRIPT), "--auditoria", "--projetos", str(projetos),
                        "--historico", str(historico)], cwd=RAIZ, capture_output=True,
                       text=True, timeout=120, env=env)

    assert r.returncode == 0, r.stderr
    assert re.search(r"- hook de abertura, linhas: \d+", r.stdout), r.stdout
    assert "revisor-financeiro = opus" in r.stdout
