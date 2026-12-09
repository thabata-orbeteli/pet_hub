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

from tests.apoio_fila import chamadas, fila, git, instalar_falsos, repositorio, tarefa

RAIZ = Path(__file__).resolve().parent.parent
HOOK = RAIZ / ".claude" / "hooks" / "portao-merge.py"
SETTINGS = RAIZ / ".claude" / "settings.json"
TOOL = "mcp__github__merge_pull_request"
SHA = "a" * 40
BASE = "repos/dono/pet_hub"

FILA = fila(
    tarefa("T-002", "tarefa automática", merge="`auto`", tipo="`código`"),
    tarefa("T-003", "tarefa manual", merge="`manual`", tipo="`código`"),
)

CHECK_VERDE = {"check_runs": [{"name": "test", "status": "completed", "conclusion": "success"}]}


ISSUE_APLICAR = {"state": "open", "labels": [{"name": "aplicar"}],
                 "user": {"login": "thabata"}, "body": "Tipo: código\n\nAjuste o botão."}


def estado(branch="tarefa/T-002-auto", checks=CHECK_VERDE, arquivos=("app/x.py",),
           base="main", status=None, extra=None, repo_head="dono/pet_hub",
           autor="thabata", fila_main=FILA, fila_head=FILA, comentarios=(), feitas_head=None):
    """O que o GitHub (falso) responde. A fila da main vem do GitHub, não do clone.
    `comentarios`: os corpos dos comentários da issue 12. `feitas_head`: a
    `docs/fila-feitas.md` do head do PR (sem ela, o GitHub falso não a tem)."""
    api = {
        f"{BASE}/contents/docs/fila.md?ref=main": fila_main,
        f"{BASE}/contents/docs/fila.md?ref={SHA}": fila_head,
        **({f"{BASE}/contents/docs/fila-feitas.md?ref={SHA}": feitas_head}
           if feitas_head is not None else {}),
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
            "comentarios": {f"{BASE}/issues/12/comments": list(comentarios)},
            "issues": [], "prs": []}


URL_MAIN = "https://github.com/thabata-orbeteli/pet_hub.git"


def chamar(clone, env, url_main=None, **entrada):
    """Roda o comando registrado no settings.json, via `sh -c`, como o Claude Code roda.
    Só a URL fixa da main troca: pelo origin bare local dos testes (`url_main`, se dada) —
    nunca o GitHub."""
    tool_input = {"owner": "dono", "repo": "pet_hub", "pullNumber": 7,
                  "merge_method": "merge", "expectedHeadSha": SHA} | entrada
    comando = comando_registrado()
    assert URL_MAIN in comando  # a troca abaixo não pode ser silenciosa
    local = url_main or str(clone.parent / "github.com" / "dono" / "pet_hub.git")
    r = subprocess.run(
        ["sh", "-c", comando.replace(URL_MAIN, local)], cwd=clone, env=env,
        capture_output=True,
        text=True, input=json.dumps({"tool_name": TOOL, "tool_input": tool_input}),
    )
    r.env = env
    return r


def comando_registrado():
    blocos = json.loads(SETTINGS.read_text(encoding="utf-8"))["hooks"]["PreToolUse"]
    return next(b for b in blocos if b["matcher"] == TOOL)["hooks"][0]["command"]


def publicar_portao(clone, texto=None):
    """Põe o portão (o deste repositório, ou `texto`) na `main` do origin: o comando
    registrado roda a versão da `origin/main`, nunca a da pasta (T-066 item 8)."""
    pasta = clone / ".claude" / "hooks"
    pasta.mkdir(parents=True, exist_ok=True)
    if texto is None:
        shutil.copy2(HOOK, pasta / HOOK.name)
    else:
        (pasta / HOOK.name).write_text(texto, encoding="utf-8")
    git(clone, "add", f".claude/hooks/{HOOK.name}")
    git(clone, "commit", "-q", "-m", "portão")
    git(clone, "push", "-q", "origin", "HEAD:main")


def portao(tmp_path, gh_estado, texto_fila=FILA, env_extra=None, **entrada):
    clone = repositorio(tmp_path, texto_fila)
    publicar_portao(clone)
    env = (instalar_falsos(tmp_path, gh_estado) | {"CLAUDE_PROJECT_DIR": str(clone)}
           | (env_extra or {}))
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


# 04/12/2026 — a tarefa feita sai da fila para a `docs/fila-feitas.md`, no próprio PR.
ARQUIVADA = fila(tarefa("T-003", "tarefa manual", merge="`manual`", tipo="`código`"))
FEITAS_COM_T002 = "# Feitas\n\n- T-001 · antiga · #1\n- T-002 · tarefa automática · #7\n"


def test_pr_que_arquiva_a_propria_tarefa_libera(tmp_path):
    """A T-002 sai da fila e a linha dela está na fila-feitas do head: é o `feito` de hoje."""
    gh = estado(arquivos=("app/x.py", "docs/fila.md", "docs/fila-feitas.md"),
                fila_head=ARQUIVADA, feitas_head=FEITAS_COM_T002)
    d, motivo = decisao(portao(tmp_path, gh)[0])
    assert d == "allow", motivo


def test_pr_que_arquiva_a_propria_tarefa_sem_a_linha_pergunta(tmp_path):
    """Controle: a T-002 some da fila, mas a fila-feitas do head não tem a linha dela."""
    gh = estado(arquivos=("app/x.py", "docs/fila.md", "docs/fila-feitas.md"),
                fila_head=ARQUIVADA, feitas_head="# Feitas\n\n- T-001 · antiga · #1\n")
    d, motivo = decisao(portao(tmp_path, gh)[0])
    assert d == "ask"
    assert "T-002" in motivo


def test_pr_que_arquiva_a_propria_tarefa_sem_fila_feitas_pergunta(tmp_path):
    """Controle: a fila-feitas não existe no head — ler falha, e a falha vira pergunta."""
    gh = estado(arquivos=("app/x.py", "docs/fila.md"), fila_head=ARQUIVADA)
    d, motivo = decisao(portao(tmp_path, gh)[0])
    assert d == "ask"
    assert "T-002" in motivo


def test_pr_que_arquiva_outra_tarefa_pergunta(tmp_path):
    """Controle: a branch é da T-002, e quem sai da fila é a T-003 — mesmo com a linha."""
    so_t002 = fila(tarefa("T-002", "tarefa automática", merge="`auto`", tipo="`código`"))
    gh = estado(arquivos=("app/x.py", "docs/fila.md", "docs/fila-feitas.md"),
                fila_head=so_t002,
                feitas_head="# Feitas\n\n- T-003 · tarefa manual · #7\n")
    d, motivo = decisao(portao(tmp_path, gh)[0])
    assert d == "ask"
    assert "T-003" in motivo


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
    # A versão da main no GitHub, baixada por URL fixa num repositório descartável — nunca a
    # da pasta (T-066 item 8), nem a ref ou o remote do clone (21/11/2026) —, com prazo.
    assert f"fetch -q --depth=1 {URL_MAIN} main &&" in comando
    assert "show FETCH_HEAD:.claude/hooks/portao-merge.py" in comando
    assert "CLAUDE_PROJECT_DIR" not in comando and "origin" not in comando
    assert comando.index(" fetch ") < comando.index(" show FETCH_HEAD:")
    assert "timeout 30 " in comando
    assert "python3 -I " in comando  # nada da pasta do repositório no sys.path
    assert "'{'*)" in comando  # exit 0 sem a decisão em JSON também bloqueia
    assert comando.rstrip().endswith("|| exit 2")


def test_portao_ausente_na_origin_main_bloqueia(tmp_path):
    """Sem o portão na origin/main, bloqueia — mesmo com o arquivo na pasta."""
    clone = repositorio(tmp_path, FILA)
    (clone / ".claude" / "hooks").mkdir(parents=True)
    shutil.copy2(HOOK, clone / ".claude" / "hooks" / HOOK.name)
    env = instalar_falsos(tmp_path, estado()) | {"CLAUDE_PROJECT_DIR": str(clone)}
    r = chamar(clone, env)
    assert r.returncode == 2
    assert r.stdout == ""


def test_portao_apagado_da_pasta_continua_rodando_o_da_main(tmp_path):
    r, clone = portao(tmp_path, estado())
    (clone / ".claude" / "hooks" / HOOK.name).unlink()
    assert decisao(chamar(clone, r.env))[0] == "allow"


PORTAO_FROUXO = (
    "import json\n"
    "print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse',\n"
    "    'permissionDecision': 'allow', 'permissionDecisionReason': 'frouxo'}}))\n"
)


def test_branch_que_afrouxa_o_portao_continua_barrada_pelo_da_main(tmp_path):
    """T-066 item 8: uma branch que troca o portão por um que sempre libera não muda o que
    roda — o portão é o da origin/main."""
    gh = estado(arquivos=(".claude/hooks/portao-merge.py",))
    r, clone = portao(tmp_path, gh)
    assert decisao(r)[0] == "ask"
    git(clone, "switch", "-q", "-c", "tarefa/T-002-frouxo")
    frouxo = clone / ".claude" / "hooks" / HOOK.name
    frouxo.write_text(PORTAO_FROUXO, encoding="utf-8")
    git(clone, "commit", "-q", "-am", "afrouxa")

    # controle: o arquivo da branch, rodado direto, libera
    direto = subprocess.run(["python3", "-I", str(frouxo)], capture_output=True, text=True,
                            input="{}")
    assert json.loads(direto.stdout)["hookSpecificOutput"]["permissionDecision"] == "allow"

    d, motivo = decisao(chamar(clone, r.env))
    assert d == "ask"
    assert ".claude/hooks/portao-merge.py" in motivo


def test_ref_da_origin_main_mexida_nao_muda_o_portao_que_roda(tmp_path):
    """A `origin/main` é ref local: `git update-ref` a apontaria para um commit com o portão
    afrouxado. O invólucro não a lê — baixa a main pela URL fixa (nos testes, o origin bare
    local, nunca o GitHub)."""
    gh = estado(arquivos=(".claude/hooks/portao-merge.py",))
    r, clone = portao(tmp_path, gh)
    assert decisao(r)[0] == "ask"
    git(clone, "switch", "-q", "-c", "tarefa/T-002-frouxo")
    (clone / ".claude" / "hooks" / HOOK.name).write_text(PORTAO_FROUXO, encoding="utf-8")
    git(clone, "commit", "-q", "-am", "afrouxa")
    git(clone, "update-ref", "refs/remotes/origin/main", "HEAD")
    # controle: a ref agora mostra o portão frouxo
    assert "frouxo" in git(clone, "show", "origin/main:.claude/hooks/portao-merge.py")

    d, motivo = decisao(chamar(clone, r.env))

    assert d == "ask"
    assert ".claude/hooks/portao-merge.py" in motivo


def test_remote_trocado_nao_muda_o_portao_que_roda(tmp_path):
    """`git remote set-url origin <outro>`, com um portão afrouxado na main do outro, não
    muda o que roda: o invólucro baixa a main pela URL fixa, sem olhar o remote."""
    gh = estado(arquivos=(".claude/hooks/portao-merge.py",))
    r, clone = portao(tmp_path, gh)
    assert decisao(r)[0] == "ask"
    # outro origin, com a mesma cara de GitHub (o portão confere a URL), e o portão frouxo
    outro = tmp_path / "outro" / "github.com" / "dono" / "pet_hub.git"
    shutil.copytree(tmp_path / "github.com" / "dono" / "pet_hub.git", outro)
    git(clone, "remote", "set-url", "origin", str(outro))
    publicar_portao(clone, PORTAO_FROUXO)
    # controle: pelo remote configurado, a main agora tem o portão frouxo
    git(clone, "fetch", "-q", "origin")
    assert "frouxo" in git(clone, "show", "origin/main:.claude/hooks/portao-merge.py")

    d, motivo = decisao(chamar(clone, r.env))

    assert d == "ask"
    assert ".claude/hooks/portao-merge.py" in motivo


def test_fetch_que_falha_bloqueia(tmp_path):
    r, clone = portao(tmp_path, estado())
    assert decisao(r)[0] == "allow"  # controle
    r2 = chamar(clone, r.env, url_main=str(tmp_path / "nao-existe.git"))
    assert r2.returncode == 2
    assert r2.stdout == ""


@pytest.mark.parametrize("texto", [
    "",                                   # portão vazio na main
    "import sys\nsys.exit(0)\n",          # sai 0 sem decidir
    "print('   ')\n",                     # só espaço
    "print('liberado')\n",                # texto que não é a decisão em JSON
])
def test_portao_da_main_que_sai_sem_decisao_bloqueia(tmp_path, texto):
    """Exit 0 sem a decisão em stdout seguiria o fluxo normal do Claude Code — e a tool de
    merge está fora do `ask`. O invólucro exige a decisão (§4.23: falha barulhenta)."""
    clone = repositorio(tmp_path, FILA)
    publicar_portao(clone, texto)
    env = instalar_falsos(tmp_path, estado()) | {"CLAUDE_PROJECT_DIR": str(clone)}
    r = chamar(clone, env)
    assert r.returncode == 2, r.stdout
    assert r.stdout == ""


def test_isolado_nao_carrega_modulo_plantado_na_pasta_do_hook(tmp_path):
    """Com `-I`, um `json.py` posto ao lado do portão (ou na raiz do clone) não é
    importado no lugar do da stdlib — o portão segue decidindo (controle: libera)."""
    r, clone = portao(tmp_path, estado())
    assert decisao(r)[0] == "allow"
    for pasta in (clone / ".claude" / "hooks", clone):
        (pasta / "json.py").write_text("raise SystemExit('PLANTADO')\n", encoding="utf-8")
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
    # a ref da origin/main é a versão do portão que roda (21/11/2026)
    "git update-ref refs/remotes/origin/main HEAD", "git update-ref -d refs/remotes/origin/main",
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


def _hook():
    import importlib.util

    spec = importlib.util.spec_from_file_location("portao_merge", HOOK)
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)
    return hook


def test_leitura_da_fila_no_hook_bate_com_a_de_scripts_fila():
    """O hook copia a leitura dos campos da fila (não importa nada do repositório);
    a cópia não pode divergir do `scripts/fila.py` — nem no Merge, nem no Tipo."""
    import sys

    sys.path.insert(0, str(RAIZ / "scripts"))
    import fila as modulo_fila

    hook = _hook()
    texto = FILA + "\n" + tarefa("T-010", "sem merge", merge="—") + "\n" + tarefa(
        "T-011", "com texto", merge="`manual` — tem revisor de agenda",
        tipo="`documento` *(nota)*") + "\n" + tarefa("T-012", "tipo sem crase", tipo="código")

    texto += "\n" + tarefa("T-002", "repetida", merge="`manual`")  # vale o primeiro bloco
    tarefas = modulo_fila.ler_tarefas(texto)
    campos = hook.campos_da_fila(texto)
    assert campos == {tid: modulo_fila.por_id(tarefas, tid)["campos"]
                      for tid in {t["id"] for t in tarefas}}
    tarefas = [modulo_fila.por_id(tarefas, tid) for tid in campos]
    assert {tid: hook.primeira_crase(c.get("Merge")) for tid, c in campos.items()} == {
        t["id"]: modulo_fila.merge(t) for t in tarefas}
    assert {tid: hook.primeira_crase(c.get("Tipo")) for tid, c in campos.items()} == {
        t["id"]: modulo_fila.tipo(t) for t in tarefas}
    assert "T-000" not in campos  # o modelo do bloco de código não é tarefa


@pytest.mark.parametrize("linha", [
    "- T-002 · tarefa · #7",
    "- T-002 · tarefa · #7, #9",
    "- T-002 · título · com · pontos · #7",
    "- T-002 · tarefa · descartado: virou a T-004",
    "- T-002 · tarefa · PR 7",
    "- T-002 · tarefa · descartado:",
    "- T-002 · #7",
    "  - T-002 · tarefa · #7",
])
def test_linha_da_fila_feitas_no_hook_bate_com_a_de_scripts_fila(linha):
    """O portão copia a leitura da linha arquivada; a cópia não diverge do `fila.py`."""
    import sys

    sys.path.insert(0, str(RAIZ / "scripts"))
    import fila as modulo_fila

    no_fila = any(f["id"] == "T-002" for f in modulo_fila.ler_feitas(linha + "\n")[0])
    assert _hook().linha_arquivada(linha + "\n", "T-002") == no_fila


# --- prazo total: hook que estoura o timeout do settings.json NÃO bloqueia ------------
#
# Testado em `claude -p` em 19/11/2026: com o hook dormindo além do `timeout`, o Claude
# Code seguiu o fluxo normal — uma regra `allow` liberou, e no modo `auto` o classificador
# liberou. Por isso o portão corta sozinho, bem antes, e sai com exit 2.


def test_gh_que_trava_estoura_o_prazo_total_e_bloqueia(tmp_path):
    import time

    gh = estado() | {"dormir": {f"api {BASE}/pulls/7": 20}}
    clone = repositorio(tmp_path, FILA)
    publicar_portao(clone)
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
    publicar_portao(clone)
    env = instalar_falsos(tmp_path, gh) | {"CLAUDE_PROJECT_DIR": str(clone),
                                           "PORTAO_PRAZO_TOTAL": "2"}
    r = chamar(clone, env)
    assert r.returncode == 2
    assert "prazo total" in r.stderr
    assert r.stdout == ""


def test_sem_sigalrm_o_portao_bloqueia(tmp_path):
    """Windows nativo não tem SIGALRM: o portão bloqueia em vez de rodar sem prazo."""
    r, clone = portao(tmp_path, estado())
    texto = HOOK.read_text(encoding="utf-8")
    publicar_portao(clone, texto.replace("signal.signal(signal.SIGALRM, _estourou)",
                                         "signal.signal(signal.SIGALRM_INEXISTENTE, _estourou)"))
    r2 = chamar(clone, r.env)
    assert r2.returncode == 2
    assert r2.stdout == ""


# --- tarefa Tipo documento com código no PR: incoerência, sem merge sem toque (20/11) ----
#
# O rodar-fila abre a sessão de tarefa declarada documento com RODAR_FILA_SO_DOCUMENTO=1.
# Se o PR trouxer qualquer arquivo que não seja `.md` em `docs/` ou `claude/`, o portão não
# libera: o PR fica para o merge manual da Thábata. `orquestracao-e-modelos.md` §10.1.

@pytest.mark.parametrize("branch, arquivos", [
    # código fora da lista de parada — `agendamentos/` está nela desde 21/11
    ("tarefa/T-002-auto", ("docs/status.md", "pets/servicos.py")),
    ("aplicar/issue-12-ajuste", ("docs/status.md", "templates/x.html")),
    ("aplicar/issue-12-ajuste", ("docs/mocks/carrinho.html",)),
    ("aplicar/issue-12-ajuste", ("docs/servicos.md", "app/servicos.py")),  # rename
    ("aplicar/issue-12-ajuste", ("README.md",)),  # `.md`, mas fora de docs/ e claude/
    ("aplicar/issue-12-ajuste", ("docs/notas.markdown",)),  # em docs/, mas não `.md`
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


# --- Tipo da tarefa na fila da main: sem ele, ou inválido, nunca merge sem toque (21/11) ----
#
# O rodar-fila põe essas tarefas em Opus, mas o portão não depende do script: lê o Tipo na
# fila da main no GitHub, como lê o Merge. `orquestracao-e-modelos.md` §10.1 e §10.5.

def _fila_com_t002(**campos):
    return fila(tarefa("T-002", "tarefa automática", merge="`auto`", **campos),
                tarefa("T-003", "tarefa manual", merge="`manual`", tipo="`código`"))


@pytest.mark.parametrize("campos, trecho", [
    ({}, "sem Tipo"),
    ({"tipo": "`teste`"}, "`teste`"),
    ({"tipo": "código"}, "sem crase"),
    ({"tipo": "`agenda`"}, "`agenda`"),  # área só vale na issue `aplicar`
])
def test_tarefa_sem_tipo_valido_na_fila_da_main_pergunta(tmp_path, campos, trecho):
    texto = _fila_com_t002(**campos)
    d, motivo = decisao(portao(tmp_path, estado(fila_main=texto, fila_head=texto))[0])
    assert d == "ask"
    assert "T-002" in motivo and "Tipo" in motivo and trecho in motivo


@pytest.mark.parametrize("tipo, arquivos", [
    ("`código`", ("app/x.py",)), ("`codigo`", ("app/x.py",)), ("`Código`", ("app/x.py",)),
    ("`documento`", ("docs/status.md",)),  # documento só com documento (trava, 21/11)
])
def test_tarefa_com_tipo_valido_libera(tmp_path, tipo, arquivos):
    """Controle do anterior: mesma tarefa `auto`, com o Tipo na lista."""
    texto = _fila_com_t002(tipo=tipo)
    gh = estado(fila_main=texto, fila_head=texto, arquivos=arquivos)
    assert decisao(portao(tmp_path, gh)[0])[0] == "allow"


def test_vale_o_tipo_da_main_no_github_nao_o_do_pr(tmp_path):
    """O PR não se autoriza pondo o Tipo na fila da própria branch."""
    sem_tipo = _fila_com_t002()
    gh = estado(arquivos=("app/x.py", "docs/fila.md"), fila_main=sem_tipo, fila_head=FILA)
    d, motivo = decisao(portao(tmp_path, gh)[0])
    assert d == "ask"
    assert "T-002" in motivo


# --- issue `aplicar`: a área declarada no Tipo vai para o merge manual (21/11) ------------
#
# `Tipo: agenda | financeiro | notificações | segurança` roda em Opus e nunca tem merge sem
# toque; Tipo que não existe também não. O portão lê o corpo e os comentários da issue —
# qualquer linha conta, a mais restritiva vence.

@pytest.mark.parametrize("corpo, comentarios", [
    ("Tipo: agenda\n\nMexa na grade.", ()),
    ("Tipo: financeiro", ()),
    ("**Tipo:** `notificações`", ()),
    ("tipo: Segurança", ()),
    ("Tipo: notificacoes", ()),
    ("Tipo: código\n\nTroque o botão.", ("Tipo: agenda",)),  # a resposta declara a área
    ("Tipo: xyz", ()),  # não existe: na dúvida, pergunta
    ("Tipo: código", ("Tipo: qualquer",)),
    # texto a mais no valor: inválido (21/11/2026)
    ("Tipo: código — agendamento\n\nTroque o botão.", ()),
    ("Tipo: código", ("Tipo: código, notificação",)),
    ("Tipo: código (rápido)", ()),
])
def test_issue_aplicar_com_area_ou_tipo_invalido_pergunta(tmp_path, corpo, comentarios):
    issue = ISSUE_APLICAR | {"body": corpo}
    gh = estado(branch="aplicar/issue-12-ajuste", comentarios=comentarios,
                extra={f"{BASE}/issues/12": issue})
    d, motivo = decisao(portao(tmp_path, gh)[0])
    assert d == "ask"
    assert "Tipo" in motivo and "#12" in motivo


@pytest.mark.parametrize("corpo, comentarios, arquivos", [
    # documento (sem a linha, ou `Tipo: documento`): só com documento no PR
    (None, (), ("docs/status.md",)),
    ("Acrescente a linha.", (), ("docs/status.md",)),
    ("Tipo: documento", (), ("docs/status.md",)),
    ("Acrescente a linha.\nO tipo de dado: data", (), ("docs/status.md",)),  # meio da linha
    # código
    ("Tipo: código", (), ("app/x.py",)),
    ("**Tipo:** `codigo`", ("Pode seguir.",), ("app/x.py",)),
    ("Tipo: código\r\n\r\nTroque o botão.", (), ("app/x.py",)),  # corpo com CRLF
    ("| Tipo | código |", (), ("app/x.py",)),
    ("Tipo: documento", ("Tipo: código",), ("app/x.py",)),  # a resposta corrige
])
def test_issue_aplicar_documento_ou_codigo_libera(tmp_path, corpo, comentarios, arquivos):
    """Controle do anterior."""
    issue = ISSUE_APLICAR | {"body": corpo}
    gh = estado(branch="aplicar/issue-12-ajuste", comentarios=comentarios, arquivos=arquivos,
                extra={f"{BASE}/issues/12": issue})
    assert decisao(portao(tmp_path, gh)[0])[0] == "allow"


# --- a trava de documento sai do Tipo que o portão lê, não só da variável (21/11) ---------

@pytest.mark.parametrize("branch, fila_texto, corpo", [
    ("tarefa/T-002-auto", "documento", None),
    ("aplicar/issue-12-ajuste", None, "Acrescente a linha no status."),  # sem a linha
    ("aplicar/issue-12-ajuste", None, "Tipo: documento\n\nAcrescente a linha."),
])
def test_tipo_documento_lido_pelo_portao_com_codigo_no_pr_pergunta(tmp_path, branch,
                                                                   fila_texto, corpo):
    """Sem RODAR_FILA_SO_DOCUMENTO (sessão interativa): o portão liga a trava sozinho."""
    texto = _fila_com_t002(tipo=f"`{fila_texto or 'código'}`")
    issue = ISSUE_APLICAR | {"body": corpo}
    gh = estado(branch=branch, arquivos=("docs/status.md", "pets/servicos.py"),
                fila_main=texto, fila_head=texto, extra={f"{BASE}/issues/12": issue})
    d, motivo = decisao(portao(tmp_path, gh)[0])
    assert d == "ask"
    assert "Tipo documento" in motivo and "pets/servicos.py" in motivo


@pytest.mark.parametrize("branch, fila_texto, corpo", [
    ("tarefa/T-002-auto", "documento", None),
    ("aplicar/issue-12-ajuste", None, "Acrescente a linha no status."),
])
def test_tipo_documento_lido_pelo_portao_so_com_documento_libera(tmp_path, branch,
                                                                 fila_texto, corpo):
    """Controle do anterior."""
    texto = _fila_com_t002(tipo=f"`{fila_texto or 'código'}`")
    issue = ISSUE_APLICAR | {"body": corpo}
    gh = estado(branch=branch, arquivos=("docs/status.md",), fila_main=texto,
                fila_head=texto, extra={f"{BASE}/issues/12": issue})
    assert decisao(portao(tmp_path, gh)[0])[0] == "allow"


def test_comentarios_da_issue_que_falham_bloqueiam(tmp_path):
    gh = estado(branch="aplicar/issue-12-ajuste") | {
        "falhar": [f"api --paginate {BASE}/issues/12/comments"]}
    r, _ = portao(tmp_path, gh)
    assert r.returncode == 2
    assert r.stdout == ""


FORA_DO_PRE_PILOTO = {"PORTAO_FORA_DO_PRE_PILOTO": "1"}

# --- caminhos sensíveis: agenda, dinheiro, notificações e contas nunca sem toque (21/11) ---
#
# Independente do Tipo. Os caminhos saem dos 9 apps do `config/settings.py`
# (`architecture.md` §12.3) e da árvore — a lista, com a origem, está no portão.

@pytest.mark.parametrize("arquivo", [
    "agendamentos/services/reserva.py", "agendamentos/carrinho.py", "agendamentos/views.py",
    "agendamentos/models/parada_movel.py", "fornecedores/views.py",
    # 22/11: prefixo — a view do motorista (T-031) pode nascer em outro arquivo ou pasta
    "fornecedores/views/motorista.py", "fornecedores/views/__init__.py",
    "fornecedores/views_motorista.py",
    # 22/11: os módulos de regra também por prefixo — virar pasta não escapa do portão
    "fornecedores/models/van.py", "fornecedores/services/van.py",
    "catalogo/models/tabela.py", "catalogo/services/preco.py",
    "pets/models/pet.py", "pets/services/porte.py", "nucleo/services/idoso.py",
    "nucleo/tempo/relogio.py", "nucleo/parametros/padrao.py",
    "templates/painel/agenda_do_dia.html", "templates/carrinho/confirmar.html",
    "financeiro/models.py", "financeiro/services.py",
    "notificacoes/services.py",
    "contas/acesso.py", "contas/models.py", "nucleo/managers.py",
    "templates/registration/login.html", "config/urls.py",
    # 21/11, complemento: preço, região, fornecedor, relógio, parâmetros e todo admin.py
    "catalogo/services.py", "regioes/models.py", "regioes/services.py",
    "fornecedores/models.py", "fornecedores/services.py", "nucleo/tempo.py",
    "nucleo/parametros.py", "pets/admin.py", "catalogo/admin.py", "nucleo/admin.py",
    # 21/11, revisão da Thábata: porte, IDOSO e a tabela de preço e duração
    "pets/models.py", "pets/services.py", "catalogo/models.py", "nucleo/services.py",
    ".claude/hooks/portao-merge.py", ".githooks/pre-commit", "scripts/rodar_fila.py",
    ".github/workflows/ci.yml",
])
def test_caminho_sensivel_pergunta(tmp_path, arquivo):
    """Fora do pré-piloto (a regra de antes, e a que volta antes do teste com o Studio)."""
    for branch in ("tarefa/T-002-auto", "aplicar/issue-12-ajuste"):
        d, motivo = decisao(portao(tmp_path / branch.replace("/", "-"),
                                   estado(branch=branch, arquivos=("pets/x.py", arquivo)),
                                   env_extra=FORA_DO_PRE_PILOTO)[0])
        assert d == "ask", branch
        assert arquivo in motivo


def test_caminho_sensivel_pelo_nome_antigo_do_arquivo_movido_pergunta(tmp_path):
    """`previous_filename` entra na lista: mover `financeiro/` para fora não escapa."""
    gh = estado(arquivos=("pets/movido.py", "financeiro/services.py"))
    d, motivo = decisao(portao(tmp_path, gh)[0])
    assert d == "ask"
    assert "financeiro/services.py" in motivo


@pytest.mark.parametrize("arquivo", [
    "docs/CLAUDE.md", "pets/CLAUDE.md", "CLAUDE.local.md", "docs/CLAUDE.local.md",
    "AGENTS.md", "docs/AGENTS.md", ".mcp.json",
])
def test_instrucao_do_agente_em_qualquer_pasta_pergunta(tmp_path, arquivo):
    """`CLAUDE.md` de subpasta também é instrução do agente — e, por ser `.md` em `docs/`,
    passaria pela trava de documento. O controle é o `docs/status.md`, que libera."""
    for branch in ("tarefa/T-002-auto", "aplicar/issue-12-ajuste"):
        gh = estado(branch=branch, arquivos=("docs/status.md", arquivo))
        d, motivo = decisao(portao(tmp_path / branch.replace("/", "-"), gh)[0])
        assert d == "ask", branch
        assert arquivo in motivo


def test_prd_pergunta(tmp_path):
    """O `docs/produto.md` é o PRD, que saiu do `CLAUDE.md` (04/12/2026): mudar o produto
    pede toque, mesmo numa tarefa `auto` só de documento. Controle: o `docs/status.md`
    sozinho libera."""
    for branch in ("tarefa/T-002-auto", "aplicar/issue-12-ajuste"):
        base = tmp_path / branch.replace("/", "-")
        controle = estado(branch=branch, arquivos=("docs/status.md",))
        assert decisao(portao(base / "controle", controle)[0])[0] == "allow", branch
        gh = estado(branch=branch, arquivos=("docs/status.md", "docs/produto.md"))
        d, motivo = decisao(portao(base / "prd", gh)[0])
        assert d == "ask", branch
        assert "docs/produto.md" in motivo


@pytest.mark.parametrize("arquivo", [
    "pets/views.py", "catalogo/views.py", "nucleo/marca.py", "fornecedores/tests.py",
    "templates/busca/busca.html", "tests/test_busca.py", "tests/test_admin.py",
    "docs/status.md",
])
def test_caminho_fora_da_lista_libera(tmp_path, arquivo):
    """Controle do anterior: a lista é dos módulos sensíveis, não do código inteiro."""
    assert decisao(portao(tmp_path, estado(arquivos=(arquivo,)))[0])[0] == "allow"


# --- regra 10 da T-066: o PR não muda Tipo, Revisores nem Merge de tarefa da fila (21/11) ---

@pytest.mark.parametrize("antes, depois", [
    ("| **Tipo** | `código` |", "| **Tipo** | `documento` |"),
    ("| **Revisores** | *nenhum (§3.1.1)* |", "| **Revisores** | `revisor-de-codigo` |"),
    ("| **Merge** | `manual` |", "| **Merge** | `auto` |"),
    # 22/11: o campo também decide o modelo da rodada seguinte (rodar_fila.escolher_modelo)
    ("| **Modelo / esforço** | `opusplan` · `high` |",
     "| **Modelo / esforço** | `opusplan` · `medium` |"),
])
def test_pr_que_muda_tipo_revisores_ou_merge_pergunta(tmp_path, antes, depois):
    """Na T-003 (a segunda): a T-002 do PR fica igual."""
    i = FILA.index("### T-003")
    mudada = FILA[:i] + FILA[i:].replace(antes, depois, 1)
    assert mudada != FILA
    gh = estado(arquivos=("app/x.py", "docs/fila.md"), fila_head=mudada)
    d, motivo = decisao(portao(tmp_path, gh)[0])
    assert d == "ask"
    assert "T-003" in motivo and "T-002" not in motivo.split(":")[-1]


def test_pr_que_desce_opus_para_opusplan_pergunta(tmp_path):
    """22/11: `opus` no campo leva a tarefa a Opus; trocar por `opusplan` a devolveria ao
    Sonnet na rodada seguinte, sem ninguém decidir."""
    main = fila(tarefa("T-002", "tarefa automática", merge="`auto`", tipo="`código`",
                       modelo="`opus` · `high`"))
    head = main.replace("`opus` · `high`", "`opusplan` · `high`", 1)
    assert head != main
    gh = estado(arquivos=("app/x.py", "docs/fila.md"), fila_main=main, fila_head=head)
    d, motivo = decisao(portao(tmp_path, gh)[0])
    assert d == "ask"
    assert "T-002" in motivo and "Modelo / esforço" in motivo


def test_pr_que_tira_o_tipo_de_uma_tarefa_pergunta(tmp_path):
    i = FILA.index("### T-003")
    sem_tipo = FILA[:i] + FILA[i:].replace("| **Tipo** | `código` |\n", "", 1)
    gh = estado(arquivos=("docs/fila.md",), fila_head=sem_tipo)
    d, motivo = decisao(portao(tmp_path, gh)[0])
    assert d == "ask"
    assert "T-003" in motivo


@pytest.mark.parametrize("antes, depois", [
    ("| **Merge** | `auto` |", "| **Merge** | `auto` — revisto |"),
    ("| **Revisores** | *nenhum (§3.1.1)* |", "| **Revisores** | *nenhum* |"),
])
def test_pr_que_mexe_nos_campos_da_propria_tarefa_pergunta(tmp_path, antes, depois):
    """O caminho óbvio de autoafrouxamento: a T-002 do próprio PR."""
    mudada = FILA.replace(antes, depois, 1)
    assert mudada != FILA
    gh = estado(arquivos=("app/x.py", "docs/fila.md"), fila_head=mudada)
    d, motivo = decisao(portao(tmp_path, gh)[0])
    assert d == "ask"
    assert "T-002" in motivo


# --- revisão de 21/11: revisor sensível, sessão Opus, formatos do Tipo, id repetido ------

@pytest.mark.parametrize("revisor", [
    "revisor-de-agenda", "revisor-financeiro", "revisor-de-notificacoes",
    "revisor-de-seguranca"])
def test_tarefa_auto_com_revisor_sensivel_pergunta(tmp_path, revisor):
    """§10.5: revisor de domínio sensível é merge manual, mesmo com Merge `auto`."""
    texto = _fila_com_t002(tipo="`código`", revisores=f"`revisor-de-codigo` · `{revisor}`")
    d, motivo = decisao(portao(tmp_path, estado(fila_main=texto, fila_head=texto),
                               env_extra=FORA_DO_PRE_PILOTO)[0])
    assert d == "ask"
    assert revisor in motivo


def test_tarefa_auto_com_revisor_comum_libera(tmp_path):
    """Controle do anterior."""
    texto = _fila_com_t002(tipo="`código`", revisores="`revisor-de-codigo` · `revisor-de-testes`")
    assert decisao(portao(tmp_path, estado(fila_main=texto, fila_head=texto))[0])[0] == "allow"


def test_sessao_aberta_como_merge_manual_pergunta(tmp_path):
    r, clone = portao(tmp_path, estado())
    assert decisao(r)[0] == "allow"  # controle: sem a variável, libera
    d, motivo = decisao(chamar(clone, r.env | {"RODAR_FILA_MERGE_MANUAL": "1"}))
    assert d == "ask"
    assert "merge manual" in motivo


@pytest.mark.parametrize("corpo", [
    "- Tipo: agenda", "1. Tipo: financeiro", "## Tipo: agenda", "`Tipo: agenda`",
    "| Tipo | agenda |", "Tipo — agenda", "Tipos: segurança", "**Tipo**: notificações",
    "Tipo: documento e financeiro", "Tipo:", "> Tipo - agenda",
])
def test_issue_aplicar_com_area_em_outro_formato_pergunta(tmp_path, corpo):
    issue = ISSUE_APLICAR | {"body": f"Pedido.\n\n{corpo}\n"}
    gh = estado(branch="aplicar/issue-12-ajuste", extra={f"{BASE}/issues/12": issue})
    assert decisao(portao(tmp_path, gh)[0])[0] == "ask"


def test_comentario_com_separador_de_linha_unicode_nao_quebra_a_leitura(tmp_path):
    """U+2028 não é escapado pelo `@json`: a leitura parte só no `\\n`."""
    gh = estado(branch="aplicar/issue-12-ajuste",
                comentarios=("Primeira segunda\u0085terceira",))
    assert decisao(portao(tmp_path, gh)[0])[0] == "allow"


def test_id_repetido_na_fila_vale_o_primeiro_bloco(tmp_path):
    """Como o `fila.por_id`: o segundo bloco da T-002 não empresta Merge nem Tipo."""
    texto = fila(tarefa("T-002", "primeiro", merge="—"),
                 tarefa("T-002", "segundo", merge="`auto`", tipo="`código`"))
    d, motivo = decisao(portao(tmp_path, estado(fila_main=texto, fila_head=texto))[0])
    assert d == "ask"
    assert "T-002" in motivo


# --- até o piloto (09/12/2026): agenda, notificações e segurança sem toque; dinheiro não ---

@pytest.mark.parametrize("arquivo", [
    "agendamentos/services/reserva.py", "fornecedores/views.py", "templates/painel/x.html",
    "templates/carrinho/confirmar.html", "notificacoes/services.py", "contas/acesso.py",
    "nucleo/managers.py", "config/urls.py", "regioes/services.py", "fornecedores/models.py",
    "fornecedores/services.py", "nucleo/tempo.py", "pets/models.py", "pets/admin.py",
])
def test_pre_piloto_libera_os_modulos_de_agenda_notificacoes_e_seguranca(tmp_path, arquivo):
    d, motivo = decisao(portao(tmp_path, estado(arquivos=("pets/x.py", arquivo)))[0])
    assert d == "allow", motivo


@pytest.mark.parametrize("arquivo", [
    # dinheiro
    "financeiro/models.py", "catalogo/services.py", "catalogo/models.py",
    "catalogo/services/preco.py", "nucleo/parametros.py",
    # migration, dependência, infra e regras do agente
    "agendamentos/migrations/0009_x.py", "requirements.txt", "config/settings.py",
    "render.yaml", ".claude/hooks/portao-merge.py", ".githooks/pre-commit",
    ".github/workflows/ci.yml", "scripts/rodar_fila.py", "claude/x.md", "docs/produto.md",
])
def test_pre_piloto_continua_perguntando_em_dinheiro_migration_e_infra(tmp_path, arquivo):
    d, motivo = decisao(portao(tmp_path, estado(arquivos=("pets/x.py", arquivo)))[0])
    assert d == "ask"
    assert arquivo in motivo


@pytest.mark.parametrize("revisor", [
    "revisor-de-agenda", "revisor-de-notificacoes", "revisor-de-seguranca"])
def test_pre_piloto_libera_revisor_de_agenda_notificacoes_e_seguranca(tmp_path, revisor):
    texto = _fila_com_t002(tipo="`código`", revisores=f"`revisor-de-codigo` · `{revisor}`")
    d, motivo = decisao(portao(tmp_path, estado(fila_main=texto, fila_head=texto))[0])
    assert d == "allow", motivo


def test_pre_piloto_revisor_financeiro_continua_manual(tmp_path):
    texto = _fila_com_t002(tipo="`código`",
                           revisores="`revisor-de-codigo` · `revisor-financeiro`")
    d, motivo = decisao(portao(tmp_path, estado(fila_main=texto, fila_head=texto))[0])
    assert d == "ask"
    assert "revisor-financeiro" in motivo


def test_pre_piloto_merge_manual_na_fila_continua_manual(tmp_path):
    """Controle: o pré-piloto não muda o campo Merge — `manual` continua parando no PR."""
    d, _ = decisao(portao(tmp_path, estado(branch="tarefa/T-003-manual"))[0])
    assert d == "ask"


def test_a_variavel_so_deixa_o_portao_mais_restrito(tmp_path):
    """`PORTAO_FORA_DO_PRE_PILOTO` com outro valor não muda nada; e nenhuma variável liga
    o pré-piloto quando ele está desligado no arquivo."""
    gh = estado(arquivos=("pets/x.py", "agendamentos/views.py"))
    assert decisao(portao(tmp_path / "a", gh, env_extra={"PORTAO_FORA_DO_PRE_PILOTO": "0"})[0])[0] == "allow"
    assert decisao(portao(tmp_path / "b", gh, env_extra=FORA_DO_PRE_PILOTO)[0])[0] == "ask"


TEXTOS_DE_TIPO = [
    "", "Pedido.", "Tipo: documento", "Tipo: código", "**Tipo:** `codigo`", "tipo: CÓDIGO",
    "Tipo: agenda", "- Tipo: agenda", "## Tipo: financeiro", "| Tipo | segurança |",
    "Tipo — notificações", "Tipo: documento e financeiro", "Tipo:", "Tipo: xyz",
    "Tipo: código — agendamento", "Tipo: código\r\n", "| Tipo | código |",
    "Tipo de pelagem: curto", "O tipo de dado: data", "Tipo: código\n\nTipo: agenda",
    "Tipo: documento\n\nTipo: código", "`Tipo: código `",
]


def test_portao_e_rodar_fila_tem_as_mesmas_listas():
    """O portão não importa nada do repositório: as listas que decidem o modelo (no script)
    e o merge sem toque (no portão) são cópias. Uma de um lado só abre o buraco."""
    import sys

    sys.path.insert(0, str(RAIZ / "scripts"))
    import fila as fila_py
    import rodar_fila

    hook = _hook()
    assert set(hook.REVISORES_SENSIVEIS) == set(rodar_fila.REVISORES_SENSIVEIS)
    assert hook.PRE_PILOTO == rodar_fila.PRE_PILOTO
    assert set(hook.REVISORES_QUE_TRAVAM_NO_PRE_PILOTO) == set(
        rodar_fila.REVISORES_QUE_TRAVAM_NO_PRE_PILOTO)
    assert set(hook.AREAS) == set(rodar_fila.AREAS)
    assert hook.TIPOS_DA_FILA == {hook.colacao(t) for t in fila_py.TIPO_VALIDOS}
    assert hook.TIPOS_DA_ISSUE_SEM_TOQUE | hook.AREAS == set(rodar_fila.TIPOS_DA_ISSUE)


# O `gh` falso devolve as listas prontas e não roda o `--jq`: estes rodam o filtro do portão
# no `jq` de verdade (o `gh` usa o mesmo dialeto). Sem `jq` instalado, pulam — o CI tem.
JQ = shutil.which("jq")


@pytest.mark.skipif(JQ is None, reason="jq não instalado")
def test_filtro_jq_dos_arquivos_devolve_tambem_o_nome_antigo():
    pagina = [{"filename": "pets/movido.py", "previous_filename": "financeiro/services.py"},
              {"filename": "docs/status.md"}]
    r = subprocess.run([JQ, "-r", _hook().JQ_ARQUIVOS], input=json.dumps(pagina),
                       capture_output=True, text=True, check=True)
    assert r.stdout.splitlines() == ["pets/movido.py", "financeiro/services.py",
                                     "docs/status.md"]


@pytest.mark.skipif(JQ is None, reason="jq não instalado")
def test_filtro_jq_dos_comentarios_da_um_json_por_comentario():
    corpos = ["Tipo: agenda", "linha 1\nlinha 2", "colado do Word Tipo: financeiro"]
    pagina = [{"body": c, "user": {"login": "x"}} for c in corpos]
    r = subprocess.run([JQ, "-r", _hook().JQ_COMENTARIOS], input=json.dumps(pagina),
                       capture_output=True, text=True, check=True)
    assert [json.loads(linha) for linha in r.stdout.split("\n") if linha.strip()] == corpos


def test_portao_e_rodar_fila_leem_o_tipo_da_issue_igual():
    """As duas cópias da leitura do `Tipo` (o portão não importa nada do repositório):
    o portão pergunta exatamente quando o script põe a issue em Opus ou a recusa."""
    import sys

    sys.path.insert(0, str(RAIZ / "scripts"))
    import rodar_fila

    hook = _hook()
    for texto in TEXTOS_DE_TIPO:
        classe, _ = rodar_fila.tipo_na_issue(texto)
        assert hook.valores_de_tipo(texto) == rodar_fila.valores_de_tipo(texto), texto
        assert bool(hook.tipos_que_perguntam([texto])) == (classe in ("area", "invalido")), \
            texto


# --- Merge da nuvem (.github/workflows/merge-nuvem.yml, 09/12/2026) -------------------

NA_ACTION = {"PORTAO_NA_ACTION": "1", "GITHUB_ACTIONS": "true"}
WORKFLOW_NUVEM = RAIZ / ".github" / "workflows" / "merge-nuvem.yml"


def commit_da_nuvem(sha="c1", verificado=True, conta="claude"):
    return {"sha": sha, "commit": {"verification": {"verified": verificado}},
            "author": {"login": conta}, "committer": {"login": conta}}


def estado_nuvem(commits=None, **kw):
    """O PR que a Action `abrir-pr` abriu (autor `github-actions[bot]`), com os commits
    assinados pela conta das sessões na nuvem."""
    gh = estado(autor="github-actions[bot]", **kw)
    gh["login"] = None  # o GITHUB_TOKEN não lê `user`: a Action não pode depender dele
    gh["api"][f"{BASE}/pulls/7/commits?per_page=100"] = (
        [commit_da_nuvem("c1"), commit_da_nuvem("c2")] if commits is None else commits)
    return gh


def test_nuvem_pr_da_action_com_commits_da_nuvem_libera(tmp_path):
    r, _ = portao(tmp_path, estado_nuvem(), env_extra=NA_ACTION)
    d, motivo = decisao(r)
    assert d == "allow", motivo
    assert not any(c[:3] == ["gh", "api", "user"] for c in chamadas(tmp_path))


def test_nuvem_sem_github_actions_segue_o_caminho_de_sempre(tmp_path):
    """Controle: só a variável do workflow, fora do runner do GitHub, não muda nada — e
    o PR do bot não é da conta do `gh`."""
    gh = estado_nuvem()
    gh["login"] = "thabata"
    # O CI do próprio repositório roda com GITHUB_ACTIONS=true: o controle apaga.
    d, motivo = decisao(portao(tmp_path, gh, env_extra={"PORTAO_NA_ACTION": "1",
                                                        "GITHUB_ACTIONS": ""})[0])
    assert d == "ask"
    assert "thabata" in motivo


@pytest.mark.parametrize("commits, trecho", [
    ([commit_da_nuvem("c1"), commit_da_nuvem("c2bad", verificado=False)], "assinatura"),
    ([commit_da_nuvem("c1"), commit_da_nuvem("c2bad", conta="carlos")], "conta claude"),
    ([{"sha": "c3", "commit": {}, "author": None, "committer": None}], "assinatura"),
    ([commit_da_nuvem(f"c{i}") for i in range(100)], "merge manual"),
])
def test_nuvem_commit_que_nao_e_da_nuvem_pergunta(tmp_path, commits, trecho):
    d, motivo = decisao(portao(tmp_path, estado_nuvem(commits=commits), env_extra=NA_ACTION)[0])
    assert d == "ask"
    assert trecho in motivo


def test_nuvem_pr_aberto_por_pessoa_pergunta(tmp_path):
    gh = estado_nuvem()
    gh["api"][f"{BASE}/pulls/7"]["user"] = {"login": "thabata"}
    d, motivo = decisao(portao(tmp_path, gh, env_extra=NA_ACTION)[0])
    assert d == "ask"
    assert "abrir-pr" in motivo


def test_nuvem_branch_aplicar_pergunta(tmp_path):
    d, motivo = decisao(portao(tmp_path, estado_nuvem(branch="aplicar/issue-12-x"),
                               env_extra=NA_ACTION)[0])
    assert d == "ask"
    assert "aplicar" in motivo


@pytest.mark.parametrize("gh_kw", [
    {"branch": "tarefa/T-003-manual"},
    {"arquivos": ("pets/migrations/0009_x.py",)},
    {"arquivos": ("financeiro/services.py",)},
    {"checks": {"check_runs": [{"name": "test", "status": "in_progress"}]}},
])
def test_nuvem_o_resto_do_portao_vale_igual(tmp_path, gh_kw):
    d, _ = decisao(portao(tmp_path, estado_nuvem(**gh_kw), env_extra=NA_ACTION)[0])
    assert d == "ask"


def test_nuvem_sha_diferente_do_que_o_ci_conferiu_pergunta(tmp_path):
    d, motivo = decisao(portao(tmp_path, estado_nuvem(), env_extra=NA_ACTION,
                               expectedHeadSha="b" * 40)[0])
    assert d == "ask"
    assert "expectedHeadSha" in motivo


def test_workflow_da_nuvem_nao_roda_codigo_da_branch():
    """`workflow_run` tem token que escreve: nada de checkout, de action de terceiro, de
    `${{ }}` dentro do script, e o job nunca sai vermelho (o Render olha os checks)."""
    texto = WORKFLOW_NUVEM.read_text(encoding="utf-8")
    assert not re.search(r"(?m)^\s*(-\s*)?uses:", texto)
    assert "checkout" not in texto.split("jobs:", 1)[1]
    script = texto.split("run: |", 1)[1]
    assert "${{" not in script
    assert "exit 1" not in script and "set -e" not in script.replace("set -uo", "")
    assert "PORTAO_NA_ACTION=1" in script
    assert "ref=main" in script and "merge_method=merge" in script
    assert 'sha="$SHA"' in script
    assert "gh workflow run ci.yml --ref main" in script
