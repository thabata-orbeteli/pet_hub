"""T-054 (`docs/status.md` §12 A10) — a allowlist do `.claude/settings.json`.

Migration e seed rodam contra o banco que estiver no `.env`, então pedem
confirmação (D4). `git checkout` pode sobrescrever arquivo sem `--`
(`git checkout <ref> <arquivo>`), então pede confirmação inteiro, e a troca de
branch é feita com `git switch` (`orquestracao-e-modelos.md` §4.3).

O matcher abaixo emula a regra documentada do Claude Code: `*` vale qualquer
sequência, e a ordem é deny → ask → allow — o primeiro que casa decide, então
um `ask` ganha de um `allow` mais específico. O teste prova a configuração
contra essa regra, não o binário do Claude Code; a conferência no binário é
o `/permissions`.
"""

import json
import re
from pathlib import Path

import pytest

SETTINGS = Path(__file__).resolve().parent.parent / ".claude" / "settings.json"


def _casa(regra, ferramenta, comando):
    if ferramenta != "Bash":
        return regra == ferramenta
    achado = re.fullmatch(r"Bash\((.*)\)", regra)
    if achado is None:
        return False
    padrao = ".*".join(re.escape(parte) for parte in achado.group(1).split("*"))
    return re.fullmatch(padrao, comando) is not None


def decisao(comando, ferramenta="Bash"):
    permissoes = json.loads(SETTINGS.read_text(encoding="utf-8"))["permissions"]
    for nivel in ("deny", "ask", "allow"):
        if any(_casa(regra, ferramenta, comando) for regra in permissoes.get(nivel, [])):
            return nivel
    return None


# As grafias que chegam ao `manage.py`. Neste WSL não há `python` no PATH, e a
# forma mais usada pelo agente é `.venv/bin/python3`.
MANAGE_PY = [
    "python3 manage.py",
    "python manage.py",
    ".venv/bin/python manage.py",
    ".venv/bin/python3 manage.py",
    "./manage.py",
]


@pytest.mark.parametrize("manage_py", MANAGE_PY)
@pytest.mark.parametrize(
    "subcomando",
    ["migrate", "migrate agendamentos 0003", "makemigrations", "makemigrations --check", "seed_demo"],
)
def test_migration_e_seed_pedem_confirmacao(manage_py, subcomando):
    assert decisao(f"{manage_py} {subcomando}") == "ask"


@pytest.mark.parametrize(
    "comando",
    [
        "git checkout main src/x.py",  # o caso da A10: sobrescreve sem `--`
        "git checkout main",
        "git checkout -b tarefa/T-1",
        "git restore src/x.py",  # o mesmo efeito do `git checkout -- x`
        "git restore --source main src/x.py",
    ],
)
def test_git_que_sobrescreve_arquivo_pede_confirmacao(comando):
    assert decisao(comando) == "ask"


@pytest.mark.parametrize(
    "comando",
    [
        "git switch main",
        "git switch -c tarefa/T-1",
        "git switch -c fix-algo",  # o `f` do nome não confunde com o `-f`
        "python3 manage.py check",
        ".venv/bin/python manage.py runserver",
        "pytest",
    ],
)
def test_controle_continua_liberado(comando):
    assert decisao(comando) == "allow"


@pytest.mark.parametrize(
    "comando",
    [
        "git checkout -- x",
        "git checkout main -- x",
        "git switch -f main",
        # o flag que descarta mudança, depois do nome da branch (revisor-de-seguranca)
        "git switch main -f",
        "git switch main --force",
        "git switch main --discard-changes",
        # o git aceita opção longa abreviada: `--discard` e `--di` valem `--discard-changes`
        "git switch main --discard",
        "git switch --di main",
        "git switch -c tarefa/x -f",
        "git switch main -C tarefa/x",
    ],
)
def test_deny_continua_ganhando(comando):
    assert decisao(comando) == "deny"


def test_merge_de_pr_continua_perguntando():
    assert decisao("", ferramenta="mcp__github__merge_pull_request") == "ask"
