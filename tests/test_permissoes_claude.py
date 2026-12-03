"""T-054 · orquestracao-e-modelos.md §4.3 — o que a allowlist do Claude Code
(`.claude/settings.json`) libera, pergunta ou nega.

O Claude Code avalia as regras na ordem deny → ask → allow, e a primeira que
casa vence. O coringa é só `*`, que casa qualquer sequência (inclusive espaço);
regra sem `*` casa o comando exato. Estes testes emulam esse matcher sobre o
arquivo versionado — não rodam o Claude Code. A conferência no próprio Claude
Code é o `/permissions`.

Comando que não casa nenhuma regra devolve `None`: no modo `auto` ele vai para
o classificador, e por isso o que precisa perguntar tem de estar em `ask`, não
apenas fora do `allow`."""

import json
import re
from pathlib import Path

import pytest

SETTINGS = Path(__file__).resolve().parent.parent / ".claude" / "settings.json"


def _casa(regra, comando):
    m = re.fullmatch(r"Bash\((.*)\)", regra)
    if not m:
        return False
    padrao = "".join(".*" if c == "*" else re.escape(c) for c in m.group(1))
    return re.fullmatch(padrao, comando, flags=re.DOTALL) is not None


def decisao(comando):
    permissoes = json.loads(SETTINGS.read_text(encoding="utf-8"))["permissions"]
    for lista in ("deny", "ask", "allow"):
        if any(_casa(regra, comando) for regra in permissoes.get(lista, [])):
            return lista
    return None


MANAGE = [
    "python manage.py",
    "python3 manage.py",
    ".venv/bin/python manage.py",
    ".venv/bin/python3 manage.py",
    "./manage.py",
]
COMANDOS_DE_BANCO = [
    "migrate",
    "migrate pets 0003",
    "seed_demo",
    "seed_demo --teste",
]


@pytest.mark.parametrize("manage", MANAGE)
@pytest.mark.parametrize(
    "comando",
    ["makemigrations", "makemigrations pets", "makemigrations --check --dry-run"],
)
def test_makemigrations_liberado(manage, comando):
    """D1 (orquestracao-e-modelos.md §10.4 item 1) — gera arquivo novo e só lê o
    histórico do banco; a revisão da migration é no PR, com o `sqlmigrate` no corpo e
    merge manual."""
    assert decisao(f"{manage} {comando}") == "allow"


@pytest.mark.parametrize("manage", MANAGE)
@pytest.mark.parametrize(
    "comando",
    [
        "makemigrations --update",
        "makemigrations pets --update",
        "makemigrations --upd",  # o argparse aceita a opção abreviada
        "makemigrations --u pets",
    ],
)
def test_makemigrations_update_continua_pedindo(manage, comando):
    """`--update` reescreve a última migration do app — inclusive uma que já está na
    `main` e aplicada fora dali, e o PR só mostra o `sqlmigrate` das novas."""
    assert decisao(f"{manage} {comando}") == "ask"


@pytest.mark.parametrize("manage", MANAGE)
@pytest.mark.parametrize("comando", COMANDOS_DE_BANCO)
def test_migrate_e_seed_pedem_confirmacao(manage, comando):
    """[D4] — rodam contra o banco que estiver no `.env`. É o controle do teste
    acima: liberar o `makemigrations` não levou o `migrate` junto."""
    assert decisao(f"{manage} {comando}") == "ask"


@pytest.mark.parametrize("manage", MANAGE)
@pytest.mark.parametrize("comando", ["flush", "flush --no-input", "sqlflush"])
def test_flush_negado_em_toda_forma_do_manage(manage, comando):
    assert decisao(f"{manage} {comando}") == "deny"


@pytest.mark.parametrize(
    "comando",
    [
        "git checkout main arquivo.py",
        "git checkout HEAD~1 nucleo/models.py",
        "git checkout arquivo.py",
        "git checkout main",
        "git checkout -b tarefa/T-999-x",
    ],
)
def test_git_checkout_pede_confirmacao(comando):
    """`checkout <ref> <arquivo>` sobrescreve sem `--`, e nenhuma regra com `*`
    separa essa forma de `checkout <branch>` — por isso o `checkout` inteiro
    pergunta, e a troca de branch é com `git switch`."""
    assert decisao(comando) == "ask"


@pytest.mark.parametrize(
    "comando",
    [
        "git restore arquivo.py",
        "git restore --source=HEAD~1 nucleo/models.py",
        "git restore --staged arquivo.py",
    ],
)
def test_git_restore_pede_confirmacao(comando):
    """O par do `switch` para arquivo: sobrescreve o working tree."""
    assert decisao(comando) == "ask"


@pytest.mark.parametrize(
    "comando",
    [
        "git switch main",
        "git switch -c x",
        "git switch -c tarefa/T-999-x",
        "git switch -c tarefa/T-058-fixo-sequencia",
        "git switch -c fix-C --track origin/fix-C",
        "python3 manage.py check",
        ".venv/bin/python manage.py runserver",
        "pytest",
        "scripts/testes-da-mudanca.sh",  # 20/11/2026: os testes da mudança
    ],
)
def test_controle_continua_liberado(comando):
    assert decisao(comando) == "allow"


@pytest.mark.parametrize(
    "comando",
    [
        "python3 manage.py showmigrations",
        "python3 manage.py sqlmigrate pets 0003",
    ],
)
def test_leitura_de_migration_nao_cai_no_ask(comando):
    """`migrate*` é prefixo do subcomando — não pega `showmigrations` nem `sqlmigrate`."""
    assert decisao(comando) != "ask"


@pytest.mark.parametrize(
    "comando",
    [
        "git checkout -- arquivo.py",
        "git checkout main -- arquivo.py",
        "git checkout .",
        "git switch -f main",
        "git switch --discard-changes main",
        "git switch main -f",
        "git switch main --force",
        "git switch main --discard-changes",
        "git switch -c x -C y",
    ],
)
def test_destrutivo_continua_negado(comando):
    """`deny` vence `ask`. O git aceita a opção depois do argumento, então o
    `deny` do `switch` cobre as duas posições — o `switch` é o caminho oficial
    de troca de branch e está em `allow`."""
    assert decisao(comando) == "deny"


@pytest.mark.parametrize(
    "comando",
    [
        "git switch --di main",
        "git switch --disc main",
        "git switch main --di",
        "git switch main --discard",
        "git switch --fo main",
        "git switch --forc main",
        "git switch main --fo",
        "git switch main --force-c y",
        "git switch -c x --force-create y",
    ],
)
def test_opcao_destrutiva_abreviada_continua_negada(comando):
    """O git aceita a opção longa abreviada, desde que sem ambiguidade:
    `--di` é `--discard-changes`, e `--fo`/`--force-c` são `--force`/
    `--force-create`. O `deny` precisa pegar o prefixo, nas duas posições."""
    assert decisao(comando) == "deny"


@pytest.mark.parametrize(
    "comando",
    [
        "git switch --detach main",
        "git switch dicas",
        "git switch -c fix-x",
        "git switch -c x --track origin/fix",
    ],
)
def test_prefixo_do_deny_nao_pega_opcao_inofensiva(comando):
    """O controle do teste acima: `--detach` (`--de`) não é `--di`, e branch
    que começa com "di" ou "f" continua liberada."""
    assert decisao(comando) == "allow"
