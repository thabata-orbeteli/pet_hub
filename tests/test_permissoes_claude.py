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


# --- leitura de arquivo (04/12/2026) -----------------------------------------------------
#
# Regra de arquivo é `Read(./caminho)`, no estilo do gitignore, relativa à raiz do projeto:
# `**` atravessa pastas, `*` não.

RAIZ = SETTINGS.parent.parent


def _casa_arquivo(ferramenta, regra, caminho):
    m = re.fullmatch(rf"{ferramenta}\(\./(.*)\)", regra)
    if not m:
        return False
    padrao = re.escape(m.group(1)).replace(r"\*\*", ".*").replace(r"\*", "[^/]*")
    return re.fullmatch(padrao, caminho) is not None


def decisao_arquivo(ferramenta, caminho):
    permissoes = json.loads(SETTINGS.read_text(encoding="utf-8"))["permissions"]
    for lista in ("deny", "ask", "allow"):
        if any(_casa_arquivo(ferramenta, regra, caminho)
               for regra in permissoes.get(lista, [])):
            return lista
    return None


def decisao_leitura(caminho):
    return decisao_arquivo("Read", caminho)


def regras_de_leitura():
    permissoes = json.loads(SETTINGS.read_text(encoding="utf-8"))["permissions"]
    return [r for r in permissoes.get("deny", []) if r.startswith("Read(")]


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


@pytest.mark.parametrize(
    "caminho",
    [
        "static/css/output.css",
        "static/js/htmx.min.js",
        "package-lock.json",
        "docs/superpowers/plans/2026-09-10-e0-testes-ci-hook.md",
        "docs/superpowers/specs/qualquer.md",
        ".git/rodar-fila/2026-11-20-221420.md",
        ".git/rodar-fila/2026-11-20-221420-sessao-1.jsonl",
        "docs/fila-feitas.md",
    ],
)
def test_arquivo_pesado_e_inutil_tem_leitura_negada(caminho):
    """Gerado, minificado, lock, planos antigos, logs do rodar-fila e a fila arquivada:
    nenhuma sessão precisa ler, e cada um custa milhares de tokens. A fila-feitas é escrita
    pelo `scripts/fila.py --arquivar`, que não passa pelo Read."""
    assert decisao_leitura(caminho) == "deny"


@pytest.mark.parametrize(
    "caminho",
    [
        "docs/fila.md",
        "static/css/input.css",
        "package.json",
        "docs/superpowers.md",
        "docs/arch/telas.md",
        ".git/rodar-fila.lock",
    ],
)
def test_leitura_do_resto_continua_livre(caminho):
    """Controle do anterior: a regra pega o arquivo, não o vizinho."""
    assert decisao_leitura(caminho) is None


def test_mocks_continuam_legiveis():
    """O /designer lê os `docs/mocks/*.html` — nenhuma regra de leitura pode pegá-los."""
    mocks = sorted((RAIZ / "docs" / "mocks").glob("**/*"))
    assert mocks  # o teste não passa vazio
    for arq in mocks:
        assert decisao_leitura(arq.relative_to(RAIZ).as_posix()) is None, arq


def test_regra_de_leitura_sem_coringa_aponta_arquivo_que_existe():
    """Erro de digitação numa regra de `deny` não nega nada, em silêncio."""
    sem_coringa = [r for r in regras_de_leitura() if "*" not in r]
    assert sem_coringa
    for regra in sem_coringa:
        caminho = re.fullmatch(r"Read\(\./(.*)\)", regra).group(1)
        assert (RAIZ / caminho).is_file(), regra


# --- G85 · a trava dos git hooks (04/12/2026) --------------------------------------------
#
# O `.githooks/pre-push` recusa push na `main`, mas só vale com `core.hooksPath` = `.githooks`.
# Na nuvem não há o `deny` do escopo user: desligar o hook (ou reescrevê-lo) não pode ser
# sem toque. A chave do git não diferencia maiúscula, e `git -C <dir>` põe o diretório antes
# do subcomando — as duas formas precisam de regra própria.


@pytest.mark.parametrize(
    "comando",
    [
        "git config core.hooksPath /tmp/vazio",
        "git config --unset core.hooksPath",
        "git config --local core.hooksPath x",
        "git config set core.hooksPath x",
        "git config core.hookspath /tmp/vazio",
        "git config --unset core.hookspath",
        "git -C . config core.hooksPath x",
        "git -C /home/x/pet_hub config --unset core.hookspath",
        "git -C . config core.HooksPath x",
        # 04/12, revisão de segurança do PR #90: maiúsculas misturadas sem -C, e opção global
        # antes do `config`
        "git config core.HooksPath x",
        "git config --unset core.Hookspath",
        "git --git-dir=.git config core.hooksPath x",
        "git --git-dir=/tmp/x/.git config --unset core.hookspath",
        "git --work-tree=. config core.hooksPath x",
        "git --git-dir=.git --work-tree=. config core.HooksPath x",
    ],
)
def test_desligar_os_git_hooks_e_negado(comando):
    """Uma regra só, `git *config *ooks*ath*`: o `*` depois do `git` pega qualquer opção
    global antes do `config`, e `ooks*ath` pega a chave com qualquer maiúscula no `H` e no
    `P`. Chave inteira em maiúsculas (`HOOKSPATH`) escapa — G96."""
    assert decisao(comando) == "deny"


def test_uma_regra_so_para_o_hookspath():
    permissoes = json.loads(SETTINGS.read_text(encoding="utf-8"))["permissions"]
    regras = [r for r in permissoes["deny"] if "ath*" in r and r.startswith("Bash(git")]
    assert regras == ["Bash(git *config *ooks*ath*)"]


@pytest.mark.parametrize(
    "comando",
    [
        "git config user.name teste",
        "git config --get core.editor",
        "git config --list",
    ],
)
def test_resto_do_git_config_nao_cai_no_deny(comando):
    """Controle do anterior: a regra pega o `hooksPath`, não o `git config` inteiro."""
    assert decisao(comando) != "deny"


@pytest.mark.parametrize("ferramenta", ["Edit", "Write"])
@pytest.mark.parametrize("caminho", [".git/config", ".git/hooks/pre-push", ".git/info/exclude"])
def test_editar_a_pasta_git_e_negado(ferramenta, caminho):
    """O `.git/config` guarda o `core.hooksPath`: editá-lo pela ferramenta seria o mesmo que
    o `git config` negado acima."""
    assert decisao_arquivo(ferramenta, caminho) == "deny"


@pytest.mark.parametrize("ferramenta", ["Edit", "Write"])
@pytest.mark.parametrize("caminho", [".githooks/pre-push", ".githooks/pre-commit",
                                     ".githooks/grep-segredo.py"])
def test_editar_os_git_hooks_pergunta(ferramenta, caminho):
    """`.githooks/` é lista de parada (§10.4): a sessão pode propor, não mudar sem toque. O
    `deny` de `.git/**` não pega `.githooks/` — senão nem com toque daria."""
    assert decisao_arquivo(ferramenta, caminho) == "ask"


@pytest.mark.parametrize("ferramenta", ["Edit", "Write"])
@pytest.mark.parametrize("caminho", ["scripts/fila.py", ".gitignore", "docs/fila.md"])
def test_editar_o_resto_continua_sem_regra(ferramenta, caminho):
    """Controle: as regras novas pegam `.git/` e `.githooks/`, não o vizinho."""
    assert decisao_arquivo(ferramenta, caminho) is None
