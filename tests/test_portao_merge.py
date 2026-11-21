"""T-061 · portão do merge (`.claude/hooks/portao-merge.py`) — orquestração §10.5.

Merge sem toque só em tarefa `auto` da fila da `main` (lida no GitHub), com CI
verde e sem arquivo da lista de parada; o resto pergunta (`ask`), e falha
bloqueia (exit 2). O hook roda como o Claude Code o roda: JSON no stdin, num
clone com origin bare, com `gh` falso no PATH (sem rede)."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.apoio_fila import fila, git, instalar_falsos, repositorio, tarefa

RAIZ = Path(__file__).resolve().parent.parent
HOOK = RAIZ / ".claude" / "hooks" / "portao-merge.py"
SETTINGS = RAIZ / ".claude" / "settings.json"
TOOL = "mcp__github__merge_pull_request"
SHA = "a" * 40
BASE = "repos/dono/pet_hub"

FILA = fila(
    tarefa("T-002", "tarefa automática", merge="`auto`"),
    tarefa("T-003", "tarefa manual", merge="`manual`"),
)

CHECK_VERDE = {"check_runs": [{"name": "test", "status": "completed", "conclusion": "success"}]}


ISSUE_APLICAR = {"state": "open", "labels": [{"name": "aplicar"}],
                 "user": {"login": "thabata"}}


def estado(branch="tarefa/T-002-auto", checks=CHECK_VERDE, arquivos=("app/x.py",),
           base="main", status=None, extra=None, repo_head="dono/pet_hub",
           autor="thabata", fila_main=FILA, fila_head=FILA):
    """O que o GitHub (falso) responde. A fila da main vem do GitHub, não do clone."""
    api = {
        f"{BASE}/contents/docs/fila.md?ref=main": fila_main,
        f"{BASE}/contents/docs/fila.md?ref={SHA}": fila_head,
        f"{BASE}/pulls/7": {"state": "open", "base": {"ref": base},
                            "user": {"login": autor},
                            "head": {"ref": branch, "sha": SHA,
                                     "repo": {"full_name": repo_head}}},
        f"{BASE}/issues/12": ISSUE_APLICAR,
        f"{BASE}/commits/{SHA}/check-runs?per_page=100": checks,
        f"{BASE}/commits/{SHA}/status": status or {"total_count": 0, "state": "pending"},
    }
    api.update(extra or {})
    return {"login": "thabata", "api": api,
            "arquivos": {f"{BASE}/pulls/7/files": list(arquivos)},
            "issues": [], "prs": []}


def chamar(clone, env, **entrada):
    """Roda o comando EXATO registrado no settings.json (`python3 -I … || exit 2`), via
    `sh -c`, como o Claude Code roda — com o hook copiado para o clone."""
    tool_input = {"owner": "dono", "repo": "pet_hub", "pullNumber": 7,
                  "merge_method": "merge", "expectedHeadSha": SHA} | entrada
    r = subprocess.run(
        ["sh", "-c", comando_registrado()], cwd=clone, env=env, capture_output=True,
        text=True, input=json.dumps({"tool_name": TOOL, "tool_input": tool_input}),
    )
    r.env = env
    return r


def comando_registrado():
    blocos = json.loads(SETTINGS.read_text(encoding="utf-8"))["hooks"]["PreToolUse"]
    return next(b for b in blocos if b["matcher"] == TOOL)["hooks"][0]["command"]


def portao(tmp_path, gh_estado, texto_fila=FILA, **entrada):
    clone = repositorio(tmp_path, texto_fila)
    (clone / ".claude" / "hooks").mkdir(parents=True)
    shutil.copy2(HOOK, clone / ".claude" / "hooks" / HOOK.name)
    env = instalar_falsos(tmp_path, gh_estado) | {"CLAUDE_PROJECT_DIR": str(clone)}
    return chamar(clone, env, **entrada), clone


def decisao(r):
    assert r.returncode == 0, r.stderr
    saida = json.loads(r.stdout)["hookSpecificOutput"]
    assert saida["hookEventName"] == "PreToolUse"
    return saida["permissionDecision"], saida["permissionDecisionReason"]


def test_tarefa_auto_com_ci_verde_libera_sem_toque(tmp_path):
    d, motivo = decisao(portao(tmp_path, estado())[0])
    assert d == "allow"
    assert "T-002" in motivo


def test_tarefa_manual_continua_parando_no_pr(tmp_path):
    """Controle do anterior: mesma situação, só o Merge da fila muda."""
    d, motivo = decisao(portao(tmp_path, estado(branch="tarefa/T-003-manual"))[0])
    assert d == "ask"
    assert "T-003" in motivo and "manual" in motivo


def test_vale_o_merge_da_main_no_github_nao_o_do_clone(tmp_path):
    """A sessão não se autoriza mexendo no clone: nem na fila da branch, nem na
    `origin/main` local (que `git update-ref` ou outro remote falsificariam)."""
    no_clone = fila(tarefa("T-002", "x", merge="`auto`"), tarefa("T-003", "y", merge="`auto`"))
    gh = estado(branch="tarefa/T-003-manual")  # o GitHub diz: T-003 é manual
    r, _ = portao(tmp_path, gh, texto_fila=no_clone)
    d, motivo = decisao(r)
    assert d == "ask"
    assert "manual" in motivo


def test_pr_que_muda_o_merge_de_uma_tarefa_pergunta(tmp_path):
    afrouxada = FILA.replace("| **Merge** | `manual` |", "| **Merge** | `auto` |")
    gh = estado(arquivos=("app/x.py", "docs/fila.md"), fila_head=afrouxada)
    d, motivo = decisao(portao(tmp_path, gh)[0])
    assert d == "ask"
    assert "T-003" in motivo


def test_pr_que_cria_tarefa_na_fila_pergunta(tmp_path):
    com_nova = FILA + "\n" + tarefa("T-099", "nova", merge="`auto`")
    gh = estado(arquivos=("docs/fila.md",), fila_head=com_nova)
    d, motivo = decisao(portao(tmp_path, gh)[0])
    assert d == "ask"
    assert "T-099" in motivo


def test_pr_que_so_marca_feito_na_fila_libera(tmp_path):
    """Controle dos dois anteriores: todo PR de tarefa marca `feito` na fila."""
    feito = FILA.replace("| **Status** | `a fazer` |", "| **Status** | `feito` |", 1)
    gh = estado(arquivos=("app/x.py", "docs/fila.md"), fila_head=feito)
    assert decisao(portao(tmp_path, gh)[0])[0] == "allow"


def test_sob_o_rodar_fila_so_a_branch_da_tarefa_da_sessao(tmp_path):
    r, clone = portao(tmp_path, estado())
    assert decisao(r)[0] == "allow"
    errada = chamar(clone, r.env | {"RODAR_FILA_ALVO": "tarefa/T-003"})
    d, motivo = decisao(errada)
    assert d == "ask"
    assert "T-003" in motivo
    certa = chamar(clone, r.env | {"RODAR_FILA_ALVO": "tarefa/T-002"})
    assert decisao(certa)[0] == "allow"


def test_origin_fora_do_github_pergunta(tmp_path):
    r, clone = portao(tmp_path, estado())
    git(clone, "remote", "set-url", "origin", str(tmp_path / "dono" / "pet_hub.git"))
    d, motivo = decisao(chamar(clone, r.env))
    assert d == "ask"
    assert "origin" in motivo


def test_so_check_de_outro_nome_verde_pergunta(tmp_path):
    checks = {"check_runs": [{"name": "lint", "status": "completed", "conclusion": "success"}]}
    d, motivo = decisao(portao(tmp_path, estado(checks=checks))[0])
    assert d == "ask"
    assert "`test`" in motivo


@pytest.mark.parametrize("checks, trecho", [
    ({"check_runs": [{"name": "test", "status": "in_progress", "conclusion": None}]},
     "rodando"),
    ({"check_runs": [{"name": "test", "status": "completed", "conclusion": "failure"}]},
     "vermelho"),
    ({"check_runs": []}, "ausente ou pulado"),
    ({"check_runs": [{"name": "test", "status": "completed", "conclusion": "skipped"}]},
     "ausente ou pulado"),
])
def test_ci_que_nao_esta_verde_pergunta(tmp_path, checks, trecho):
    d, motivo = decisao(portao(tmp_path, estado(checks=checks))[0])
    assert d == "ask"
    assert trecho in motivo


def test_status_de_commit_vermelho_pergunta(tmp_path):
    gh = estado(status={"total_count": 1, "state": "failure"})
    assert decisao(portao(tmp_path, gh)[0])[0] == "ask"


@pytest.mark.parametrize("arquivo", [
    ".claude/settings.json", ".githooks/pre-commit", ".github/workflows/ci.yml",
    "config/settings.py", "render.yaml", "agendamentos/migrations/0009_x.py",
    "requirements.txt", "requirements-dev.txt", "package.json",
    "scripts/fila.py", "claude/orquestracao-e-modelos.md", "CLAUDE.md", "pyproject.toml",
    "tests/conftest.py", ".python-version",
])
def test_arquivo_da_lista_de_parada_pergunta(tmp_path, arquivo):
    d, motivo = decisao(portao(tmp_path, estado(arquivos=("app/x.py", arquivo)))[0])
    assert d == "ask"
    assert arquivo in motivo


def test_squash_pergunta(tmp_path):
    d, motivo = decisao(portao(tmp_path, estado(), merge_method="squash")[0])
    assert d == "ask"
    assert "squash" in motivo


def test_sem_expected_head_sha_pergunta_e_diz_qual(tmp_path):
    d, motivo = decisao(portao(tmp_path, estado(), expectedHeadSha=None)[0])
    assert d == "ask"
    assert SHA in motivo


def test_head_diferente_do_conferido_pergunta(tmp_path):
    d, _ = decisao(portao(tmp_path, estado(), expectedHeadSha="b" * 40)[0])
    assert d == "ask"


def test_base_que_nao_e_main_pergunta(tmp_path):
    assert decisao(portao(tmp_path, estado(base="outra"))[0])[0] == "ask"


def test_outro_repositorio_pergunta(tmp_path):
    d, motivo = decisao(portao(tmp_path, estado(), owner="alguem")[0])
    assert d == "ask"
    assert "origin" in motivo


def test_branch_fora_do_padrao_pergunta(tmp_path):
    assert decisao(portao(tmp_path, estado(branch="feature/x"))[0])[0] == "ask"


def test_tarefa_que_nao_esta_na_fila_da_main_pergunta(tmp_path):
    assert decisao(portao(tmp_path, estado(branch="tarefa/T-099-x"))[0])[0] == "ask"


def test_issue_aplicar_com_ci_verde_libera(tmp_path):
    d, _ = decisao(portao(tmp_path, estado(branch="aplicar/issue-12-ajuste"))[0])
    assert d == "allow"


@pytest.mark.parametrize("issue", [
    ISSUE_APLICAR | {"labels": [{"name": "bug"}]},
    ISSUE_APLICAR | {"user": {"login": "carlos"}},
    ISSUE_APLICAR | {"state": "closed"},
    ISSUE_APLICAR | {"pull_request": {"url": "x"}},
])
def test_branch_aplicar_sem_a_issue_aplicar_certa_pergunta(tmp_path, issue):
    """O nome da branch não autoriza: a issue N tem de ser `aplicar`, aberta, da conta."""
    gh = estado(branch="aplicar/issue-12-ajuste", extra={f"{BASE}/issues/12": issue})
    assert decisao(portao(tmp_path, gh)[0])[0] == "ask"


def test_pr_de_fork_pergunta(tmp_path):
    d, motivo = decisao(portao(tmp_path, estado(repo_head="alguem/pet_hub"))[0])
    assert d == "ask"
    assert "fork" in motivo


def test_pr_aberto_por_outra_conta_pergunta(tmp_path):
    d, motivo = decisao(portao(tmp_path, estado(autor="carlos"))[0])
    assert d == "ask"
    assert "thabata" in motivo


def test_issue_aplicar_na_lista_de_parada_pergunta(tmp_path):
    gh = estado(branch="aplicar/issue-12-ajuste", arquivos=(".claude/settings.json",))
    assert decisao(portao(tmp_path, gh)[0])[0] == "ask"


def test_gh_que_falha_bloqueia(tmp_path):
    gh = estado() | {"falhar": ["api"]}
    r, _ = portao(tmp_path, gh)
    assert r.returncode == 2
    assert "bloqueou" in r.stderr
    assert r.stdout == ""


def test_resposta_que_nao_e_json_bloqueia(tmp_path):
    gh = estado(extra={f"{BASE}/pulls/7": "<html>erro</html>"})
    r, _ = portao(tmp_path, gh)
    assert r.returncode == 2


def test_entrada_sem_numero_do_pr_bloqueia(tmp_path):
    r, _ = portao(tmp_path, estado(), pullNumber=None)
    assert r.returncode == 2


# --- registro no settings.json ------------------------------------------------------


def _settings():
    return json.loads(SETTINGS.read_text(encoding="utf-8"))


def test_hook_registrado_para_a_tool_de_merge_e_falha_fechada():
    blocos = _settings()["hooks"]["PreToolUse"]
    bloco = next(b for b in blocos if b["matcher"] == TOOL)
    comando = bloco["hooks"][0]["command"]
    assert "portao-merge.py" in comando
    assert comando.startswith("python3 -I ")  # nada da pasta do repositório no sys.path
    assert comando.rstrip().endswith("|| exit 2")


def test_hook_ausente_bloqueia(tmp_path):
    """O `|| exit 2` do comando registrado: sem o arquivo do portão, bloqueia."""
    r, clone = portao(tmp_path, estado())
    (clone / ".claude" / "hooks" / HOOK.name).unlink()
    assert chamar(clone, r.env).returncode == 2


def test_isolado_nao_carrega_modulo_plantado_na_pasta_do_hook(tmp_path):
    """Com `-I`, um `json.py` posto ao lado do portão não é importado no lugar do da
    stdlib — o portão segue decidindo (controle: o caminho feliz libera)."""
    r, clone = portao(tmp_path, estado())
    assert decisao(r)[0] == "allow"
    (clone / ".claude" / "hooks" / "json.py").write_text(
        "raise SystemExit('PLANTADO')\n", encoding="utf-8")
    d, _ = decisao(chamar(clone, r.env))
    assert d == "allow"


def test_merge_fora_do_ask_e_do_allow_do_projeto():
    """Um `allow` de hook não vence regra `ask` (testado em 19/11) — por isso a tool
    não pode ficar no `ask`; e no `allow` o portão perderia o `ask` dele."""
    permissoes = _settings()["permissions"]
    assert TOOL not in permissoes.get("ask", [])
    assert TOOL not in permissoes.get("allow", [])


def _casa(regra, comando):
    m = re.fullmatch(r"Bash\((.*)\)", regra)
    padrao = "".join(".*" if c == "*" else re.escape(c) for c in m.group(1)) if m else None
    return padrao is not None and re.fullmatch(padrao, comando) is not None


@pytest.mark.parametrize("comando", [
    "gh pr merge 7 --merge", "gh api -X PUT repos/dono/pet_hub/pulls/7/merge",
    "gh api repos/dono/pet_hub/merges -f base=main", "git push origin main",
    "git push origin HEAD:main", "git push -f origin main:main", "git push -u origin main",
    "git push --force origin main", "git push origin main --force", "git push origin x:main",
    "git push origin HEAD:refs/heads/main", "git push origin +main",
    "git push --no-verify origin tarefa/T-002-x", "git push origin tarefa/T-002-x --no-verify",
    # gh api inteiro (T-061, revisão de segurança): escrita genérica e leitura também.
    "gh api -X PATCH repos/dono/pet_hub/git/refs/heads/main -f sha=abc",
    "gh api --method PUT repos/dono/pet_hub/contents/x", "gh api user",
    # gh issue/label: a sessão não escreve como a Thábata nas issues que o script lê.
    "gh issue create --title x --label aplicar --body y", "gh issue comment 101 --body 2",
    "gh issue edit 120 --body z", "gh issue view 101", "gh issue list",
    "gh label create aplicar", "gh label list",
])
def test_atalhos_por_fora_do_portao_negados(comando):
    assert any(_casa(r, comando) for r in _settings()["permissions"]["deny"])


@pytest.mark.parametrize("comando", [
    "git push -u origin tarefa/T-061-fila-sem-supervisao", "git push",
    "git push origin tarefa/T-002-dominio",
])
def test_push_da_branch_da_tarefa_nao_e_negado(comando):
    """Controle: o push de todo dia continua. `git push` sem argumento, na main,
    escapa do padrão — lombada, não muro (orquestração §4.3)."""
    assert not any(_casa(r, comando) for r in _settings()["permissions"]["deny"])


@pytest.mark.parametrize("tool", [
    "mcp__github__push_files", "mcp__github__create_or_update_file",
    "mcp__github__delete_file",
    # escrita em issue: o rodar-fila trata como da Thábata o que a conta dela escreve
    "mcp__github__issue_write", "mcp__github__add_issue_comment",
    "mcp__github__update_issue_comment", "mcp__github__sub_issue_write",
])
def test_tools_do_mcp_que_escrevem_por_fora_negadas(tool):
    assert tool in _settings()["permissions"]["deny"]


def test_leitura_de_issue_pelo_mcp_continua_liberada():
    """Controle: a sessão ainda pode LER uma issue (`issue_read`) se precisar."""
    p = _settings()["permissions"]
    assert "mcp__github__issue_read" not in p["deny"] + p.get("ask", [])


def test_editar_o_claude_pergunta():
    """O portão é um arquivo do `.claude/`: a sessão que ele vigia não o edita sem
    toque (em `claude -p`, recusa — testado em 19/11)."""
    ask = _settings()["permissions"]["ask"]
    assert "Edit(./.claude/**)" in ask and "Write(./.claude/**)" in ask


def test_leitura_do_merge_no_hook_bate_com_a_de_scripts_fila():
    """O hook copia a leitura do campo Merge (não importa nada do repositório);
    a cópia não pode divergir do `scripts/fila.py`."""
    import importlib.util
    import sys

    sys.path.insert(0, str(RAIZ / "scripts"))
    import fila as modulo_fila

    spec = importlib.util.spec_from_file_location("portao_merge", HOOK)
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)
    texto = FILA + "\n" + tarefa("T-010", "sem merge", merge="—") + "\n" + tarefa(
        "T-011", "com texto", merge="`manual` — tem revisor de agenda")

    esperado = {t["id"]: modulo_fila.merge(t) for t in modulo_fila.ler_tarefas(texto)}
    assert hook.merges(texto) == esperado
    assert "T-000" not in esperado  # o modelo do bloco de código não é tarefa


# --- prazo total: hook que estoura o timeout do settings.json NÃO bloqueia ------------
#
# Testado em `claude -p` em 19/11/2026: com o hook dormindo além do `timeout`, o Claude
# Code seguiu o fluxo normal — uma regra `allow` liberou, e no modo `auto` o classificador
# liberou. Por isso o portão corta sozinho, bem antes, e sai com exit 2.


def test_gh_que_trava_estoura_o_prazo_total_e_bloqueia(tmp_path):
    import time

    gh = estado() | {"dormir": {f"api {BASE}/pulls/7": 20}}
    clone = repositorio(tmp_path, FILA)
    (clone / ".claude" / "hooks").mkdir(parents=True)
    shutil.copy2(HOOK, clone / ".claude" / "hooks" / HOOK.name)
    env = instalar_falsos(tmp_path, gh) | {"CLAUDE_PROJECT_DIR": str(clone),
                                           "PORTAO_PRAZO_TOTAL": "2"}
    inicio = time.monotonic()
    r = chamar(clone, env)
    duracao = time.monotonic() - inicio

    assert r.returncode == 2
    assert "prazo total de 2 s" in r.stderr
    assert r.stdout == ""  # nenhuma decisão `allow` escapou antes do bloqueio
    assert duracao < 10  # cortou no prazo, sem esperar o gh de 20 s


def test_prazo_total_fica_bem_abaixo_do_timeout_do_hook_e_so_encurta(monkeypatch):
    import importlib.util

    spec = importlib.util.spec_from_file_location("portao_merge", HOOK)
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)
    blocos = _settings()["hooks"]["PreToolUse"]
    timeout = next(b for b in blocos if b["matcher"] == TOOL)["hooks"][0]["timeout"]

    assert hook.PRAZO_TOTAL_MAX == 30
    assert hook.PRAZO_TOTAL_MAX * 3 <= timeout
    monkeypatch.setenv("PORTAO_PRAZO_TOTAL", "999")
    assert hook.prazo_total() == 30  # a variável não estica o prazo
    monkeypatch.setenv("PORTAO_PRAZO_TOTAL", "5")
    assert hook.prazo_total() == 5


@pytest.mark.parametrize("rota", [
    "api user",                                  # no meio de uma chamada logo no começo
    f"api {BASE}/commits/{SHA}/check-runs",     # e na última, já com tudo o mais conferido
])
def test_alarme_no_meio_de_qualquer_chamada_ao_gh_bloqueia(tmp_path, rota):
    """Nenhum `except` dentro de decidir() engole a Falha do alarme: em qualquer ponto
    em que ela dispare, o resultado é exit 2, sem decisão no stdout."""
    gh = estado() | {"dormir": {rota: 20}}
    clone = repositorio(tmp_path, FILA)
    (clone / ".claude" / "hooks").mkdir(parents=True)
    shutil.copy2(HOOK, clone / ".claude" / "hooks" / HOOK.name)
    env = instalar_falsos(tmp_path, gh) | {"CLAUDE_PROJECT_DIR": str(clone),
                                           "PORTAO_PRAZO_TOTAL": "2"}
    r = chamar(clone, env)
    assert r.returncode == 2
    assert "prazo total" in r.stderr
    assert r.stdout == ""


def test_sem_sigalrm_o_portao_bloqueia(tmp_path):
    """Windows nativo não tem SIGALRM: o portão bloqueia em vez de rodar sem prazo."""
    r, clone = portao(tmp_path, estado())
    hook = clone / ".claude" / "hooks" / HOOK.name
    texto = hook.read_text(encoding="utf-8")
    hook.write_text(texto.replace("signal.signal(signal.SIGALRM, _estourou)",
                                  "signal.signal(signal.SIGALRM_INEXISTENTE, _estourou)"),
                    encoding="utf-8")
    r2 = chamar(clone, r.env)
    assert r2.returncode == 2
    assert r2.stdout == ""


# --- tarefa Tipo documento com código no PR: incoerência, sem merge sem toque (20/11) ----
#
# O rodar-fila abre a sessão de tarefa declarada documento com RODAR_FILA_SO_DOCUMENTO=1.
# Se o PR trouxer qualquer arquivo que não seja `.md` em `docs/` ou `claude/`, o portão não
# libera: o PR fica para o merge manual da Thábata. `orquestracao-e-modelos.md` §10.1.

@pytest.mark.parametrize("branch, arquivos", [
    ("tarefa/T-002-auto", ("docs/status.md", "agendamentos/servicos.py")),
    ("aplicar/issue-12-ajuste", ("docs/status.md", "templates/x.html")),
    ("aplicar/issue-12-ajuste", ("docs/mocks/carrinho.html",)),
    ("aplicar/issue-12-ajuste", ("docs/servicos.md", "app/servicos.py")),  # rename
])
def test_tarefa_documento_com_codigo_no_pr_nao_libera(tmp_path, branch, arquivos):
    r, clone = portao(tmp_path, estado(branch=branch, arquivos=arquivos))
    assert decisao(r)[0] == "allow"  # controle: sem a variável, libera
    d, motivo = decisao(chamar(clone, r.env | {"RODAR_FILA_SO_DOCUMENTO": "1"}))
    assert d == "ask"
    assert "Tipo documento" in motivo and "merge manual" in motivo
    assert arquivos[-1] in motivo


def test_tarefa_documento_so_com_documento_libera(tmp_path):
    r, clone = portao(tmp_path, estado(branch="aplicar/issue-12-ajuste",
                                       arquivos=("docs/status.md", "docs/mocks/telas.md")))
    d, _ = decisao(chamar(clone, r.env | {"RODAR_FILA_SO_DOCUMENTO": "1"}))
    assert d == "allow"


def test_tarefa_documento_com_pr_sem_arquivo_nao_libera(tmp_path):
    r, clone = portao(tmp_path, estado(branch="aplicar/issue-12-ajuste", arquivos=()))
    d, motivo = decisao(chamar(clone, r.env | {"RODAR_FILA_SO_DOCUMENTO": "1"}))
    assert d == "ask" and "nenhum arquivo" in motivo
