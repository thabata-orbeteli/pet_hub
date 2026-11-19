"""T-061 — o pre-push recusa todo push para a `main` (orquestração §4.3).

A `main` só recebe código pelo merge de PR, que passa pelo portão do merge. O
deny de comando no `.claude/settings.json` não pega `git push` sem argumento na
`main`; o hook pega, porque olha a ref remota que o git vai escrever.

Repo de verdade em `tmp_path`: origin bare + clone com `core.hooksPath`
apontando para uma cópia do `.githooks/pre-push`.
"""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.apoio_fila import ENV_SEM_GIT, IDENTIDADE

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="o hook é sh")

HOOK = Path(__file__).resolve().parent.parent / ".githooks" / "pre-push"


def git(cwd, *args, check=True):
    return subprocess.run(
        ["git", "-c", "commit.gpgsign=false", *args], cwd=cwd,
        env=ENV_SEM_GIT | IDENTIDADE | {"GIT_CONFIG_NOSYSTEM": "1"},
        capture_output=True, text=True, check=check,
    )


@pytest.fixture
def clone(tmp_path):
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    git(tmp_path, "clone", "-q", str(origin), "clone")
    c = tmp_path / "clone"
    git(c, "commit", "-q", "--allow-empty", "-m", "inicial")
    git(c, "push", "-q", "-u", "origin", "HEAD:main")  # antes de ligar o hook
    (c / ".githooks").mkdir()
    shutil.copy2(HOOK, c / ".githooks" / "pre-push")
    git(c, "config", "core.hooksPath", ".githooks")
    git(c, "commit", "-q", "--allow-empty", "-m", "direto na main")
    return c


def main_no_origin(c):
    return git(c, "rev-parse", "origin/main").stdout.strip()


@pytest.mark.parametrize("args", [
    ["push", "origin", "main"],
    ["push"],  # sem argumento, estando na main com upstream — o deny não pega
    ["push", "origin", "HEAD:main"],
    ["push", "origin", "HEAD:refs/heads/main"],
    ["push", "-f", "origin", "main"],
    ["push", "origin", "+main"],
    ["push", "origin", "--delete", "main"],
])
def test_push_para_a_main_recusado(clone, args):
    antes = main_no_origin(clone)
    r = git(clone, *args, check=False)
    assert r.returncode != 0
    assert "push direto para a main recusado" in r.stderr
    git(clone, "fetch", "-q", "origin")
    assert main_no_origin(clone) == antes


def test_push_de_branch_de_tarefa_passa(clone):
    """Controle: o push de todo dia continua."""
    git(clone, "switch", "-q", "-c", "tarefa/T-099-x")
    r = git(clone, "push", "-u", "origin", "tarefa/T-099-x", check=False)
    assert r.returncode == 0, r.stderr
    git(clone, "fetch", "-q", "origin")
    assert git(clone, "rev-parse", "origin/tarefa/T-099-x").returncode == 0


def test_push_de_varias_refs_com_a_main_no_meio_recusa_tudo(clone):
    git(clone, "branch", "tarefa/T-099-x")
    r = git(clone, "push", "origin", "tarefa/T-099-x", "main", check=False)
    assert r.returncode != 0
    assert git(clone, "ls-remote", "--heads", "origin", "tarefa/T-099-x").stdout == ""
