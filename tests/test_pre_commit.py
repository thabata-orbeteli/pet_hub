"""T-001 — o pre-commit pula o pytest quando o stage só tem documento.

Grep de segredo e ruff rodam sempre; o pytest só deixa de rodar quando TODO
arquivo em stage é `.md` em `docs/` ou `claude/` (`scripts/so_documento.py`,
20/11/2026 — antes, qualquer arquivo em `docs/`), e aí roda a verificação da
`docs/fila.md`. Na dúvida (stage vazio, rename vindo de fora), roda.
`claude/ambiente-desenvolvimento.md`, "Git hooks".

Cada teste monta um repo git de verdade em `tmp_path`, com uma cópia do hook
e do grep de segredo, e `ruff`/`pytest` falsos em `.venv/bin/` que só deixam
um arquivo-marca — é a marca que diz se o hook os chamou.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="o hook é sh")

GITHOOKS = Path(__file__).resolve().parent.parent / ".githooks"
SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"

FILA_CERTA = ("# Fila\n\n## Tarefas\n\n### T-001 · x\n\n| **Status** | `a fazer` |\n"
              "| **Merge** | `auto` |\n| **Modelo / esforço** | `opus` · `high` |\n")
FILA_QUEBRADA = FILA_CERTA.replace("`auto`", "`talvez`")

# Partido em dois para o grep de segredo não barrar ESTE arquivo.
CHAVE_AWS = "AKIA" + "ABCDEFGHIJKLMNOP"


def _env_sem_git():
    # Esta suíte também roda DENTRO do pre-commit do repo real, e lá o git
    # exporta GIT_INDEX_FILE, GIT_DIR etc. Herdados, fariam o git do repo
    # temporário ler o índice do repo real.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["HOME"] = os.environ.get("HOME", "/tmp")
    return env


class Repo:
    def __init__(self, raiz):
        self.raiz = raiz
        self.env = _env_sem_git()

    def git(self, *args, check=True):
        return subprocess.run(
            ["git", *args],
            cwd=self.raiz,
            env=self.env,
            capture_output=True,
            text=True,
            check=check,
        )

    def escrever(self, caminho, conteudo):
        arquivo = self.raiz / caminho
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(conteudo, encoding="utf-8")

    def commit(self, *args):
        return self.git("commit", "-q", "-m", "teste", *args, check=False)

    def chamou(self, ferramenta):
        return (self.raiz / f"chamou-{ferramenta}").exists()

    def argumentos(self, ferramenta):
        return (self.raiz / f"chamou-{ferramenta}").read_text().split()


def _ferramenta_falsa(caminho, nome):
    # A marca guarda os argumentos — é por ela que se vê o `-m "not lento"`.
    caminho.write_text(f'#!/bin/sh\necho "$@" > "chamou-{nome}"\nexit 0\n')
    caminho.chmod(0o755)


@pytest.fixture
def repo(tmp_path):
    r = Repo(tmp_path)
    r.git("init", "-q")
    r.git("config", "user.name", "Teste")
    r.git("config", "user.email", "teste@example.com")
    r.git("config", "commit.gpgsign", "false")

    (tmp_path / ".githooks").mkdir()
    shutil.copy2(GITHOOKS / "pre-commit", tmp_path / ".githooks" / "pre-commit")
    shutil.copy2(GITHOOKS / "grep-segredo.py", tmp_path / ".githooks" / "grep-segredo.py")
    # O critério de documento e a verificação da fila (20/11/2026).
    (tmp_path / "scripts").mkdir()
    for nome in ("so_documento.py", "fila.py"):
        shutil.copy2(SCRIPTS / nome, tmp_path / "scripts" / nome)
    (tmp_path / ".venv" / "bin").mkdir(parents=True)
    _ferramenta_falsa(tmp_path / ".venv" / "bin" / "ruff", "ruff")
    _ferramenta_falsa(tmp_path / ".venv" / "bin" / "pytest", "pytest")
    r.escrever(".gitignore", ".venv/\nchamou-*\n")

    # Commit inicial ANTES de ligar o hook — sem precisar de --no-verify.
    r.escrever("docs/leia-me.md", "início\n")
    r.escrever("docs/fila.md", FILA_CERTA)
    r.escrever("agendamentos/servicos.py", "x = 1\n")
    r.git("add", ".")
    r.git("commit", "-q", "-m", "inicial")
    r.git("config", "core.hooksPath", ".githooks")
    return r


def test_commit_so_de_docs_nao_chama_o_pytest(repo):
    repo.escrever("docs/leia-me.md", "início\nmais uma linha\n")
    repo.git("add", "docs/leia-me.md")

    resultado = repo.commit()

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert not repo.chamou("pytest")
    assert repo.chamou("ruff"), "o ruff roda sempre, inclusive em commit só de docs/"


def test_commit_com_py_chama_o_pytest(repo):
    # Controle positivo: sem ele, um hook que nunca chama o pytest passaria
    # no teste acima.
    repo.escrever("agendamentos/servicos.py", "x = 2\n")
    repo.git("add", "agendamentos/servicos.py")

    resultado = repo.commit()

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert repo.chamou("pytest")
    assert repo.chamou("ruff")


def test_commit_com_py_roda_o_pytest_sem_os_lentos(repo):
    # T-046: o hook deixa de fora o que é `lento` (seed_demo e transacionais);
    # o CI roda tudo — `test_marcador_lento.py` guarda esse lado.
    repo.escrever("agendamentos/servicos.py", "x = 4\n")
    repo.git("add", "agendamentos/servicos.py")

    resultado = repo.commit()

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    argumentos = repo.argumentos("pytest")
    assert "-m" in argumentos, argumentos
    assert argumentos[argumentos.index("-m") + 1 :][:2] == ["not", "lento"], argumentos
    # 04/12/2026: saída curta — o traceback e o cabeçalho entram no contexto da sessão.
    assert {"-q", "--tb=short", "--no-header"} <= set(argumentos), argumentos


def test_commit_misto_docs_e_py_chama_o_pytest(repo):
    repo.escrever("docs/leia-me.md", "início\noutra\n")
    repo.escrever("agendamentos/servicos.py", "x = 3\n")
    repo.git("add", "docs/leia-me.md", "agendamentos/servicos.py")

    resultado = repo.commit()

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert repo.chamou("pytest")


def test_mover_codigo_para_docs_chama_o_pytest(repo):
    # Com detecção de rename, o stage mostraria só docs/servicos.py — e o
    # código que SAIU de agendamentos/ passaria sem pytest.
    repo.git("mv", "agendamentos/servicos.py", "docs/servicos.py")

    resultado = repo.commit()

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert repo.chamou("pytest")


def test_docs_com_acento_no_nome_nao_chama_o_pytest(repo):
    # Sem -z, o git devolve "docs/cat\303\241logo.md" entre aspas
    # (core.quotePath), que não começa com docs/.
    repo.escrever("docs/catálogo.md", "serviços\n")
    repo.git("add", "docs/catálogo.md")

    resultado = repo.commit()

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert not repo.chamou("pytest")


def test_commit_vazio_chama_o_pytest(repo):
    # "Só docs/" com zero arquivos seria verdade por vacuidade — na dúvida, roda.
    resultado = repo.commit("--allow-empty")

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert repo.chamou("pytest")


@pytest.mark.parametrize("caminho", ["docs/credenciais.md", "config/chaves.py"])
def test_grep_de_segredo_roda_com_ou_sem_pytest(repo, caminho):
    repo.escrever(caminho, f'AWS_ACCESS_KEY_ID = "{CHAVE_AWS}"\n')
    repo.git("add", caminho)

    resultado = repo.commit()

    assert resultado.returncode != 0, "o grep de segredo tinha que barrar o commit"
    assert not repo.chamou("pytest")
    assert repo.git("rev-list", "--count", "HEAD").stdout.strip() == "1"


# --- 20/11/2026: o critério é o do `scripts/so_documento.py` ----------------------------


def test_md_em_claude_tambem_nao_chama_o_pytest(repo):
    repo.escrever("claude/orquestracao.md", "regra\n")
    repo.git("add", "claude/orquestracao.md")

    resultado = repo.commit()

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert not repo.chamou("pytest")


@pytest.mark.parametrize("caminho", [
    "docs/mocks/carrinho.html", ".claude/commands/x.md", "CLAUDE.md",
])
def test_fora_de_md_em_docs_ou_claude_chama_o_pytest(repo, caminho):
    repo.escrever(caminho, "x\n")
    repo.git("add", caminho)

    resultado = repo.commit()

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert repo.chamou("pytest")


def test_fila_quebrada_barra_o_commit_so_de_docs(repo):
    repo.escrever("docs/fila.md", FILA_QUEBRADA)
    repo.git("add", "docs/fila.md")

    resultado = repo.commit()

    assert resultado.returncode != 0
    assert "T-001: Merge `talvez`" in resultado.stdout + resultado.stderr
    assert not repo.chamou("pytest")


def test_fila_certa_passa_no_commit_so_de_docs(repo):
    """Controle do anterior."""
    repo.escrever("docs/fila.md", FILA_CERTA + "\n")
    repo.git("add", "docs/fila.md")

    resultado = repo.commit()

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert not repo.chamou("pytest")


def test_vale_a_fila_do_stage_nao_a_da_arvore(repo):
    """Quebrada no stage e consertada só na árvore: o commit levaria a quebrada."""
    repo.escrever("docs/fila.md", FILA_QUEBRADA)
    repo.git("add", "docs/fila.md")
    repo.escrever("docs/fila.md", FILA_CERTA)

    resultado = repo.commit()

    assert resultado.returncode != 0
    assert "T-001: Merge `talvez`" in resultado.stdout + resultado.stderr


def test_apagar_a_fila_num_commit_so_de_docs_barra(repo):
    repo.git("rm", "-q", "docs/fila.md")

    resultado = repo.commit()

    assert resultado.returncode != 0
    assert "nenhuma tarefa lida" in resultado.stdout + resultado.stderr


def test_sem_o_criterio_roda_o_pytest_e_diz_por_que(repo):
    """O script do critério sumiu ou falhou: na dúvida, roda — e diz."""
    (repo.raiz / "scripts" / "so_documento.py").unlink()
    repo.escrever("docs/leia-me.md", "início\nmudou\n")
    repo.git("add", "docs/leia-me.md")

    resultado = repo.commit()

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert repo.chamou("pytest")
    assert "não deu para ler o stage" in resultado.stdout + resultado.stderr
