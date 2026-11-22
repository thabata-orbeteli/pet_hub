# E0 — Testes, CI e Hook (itens 4 e 6 de §12.3) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `pytest` + três testes que guardam as decisões irreversíveis da E0
(custom user model, settings fail-closed, apps instalados) + GitHub Actions
rodando essa suíte em PR/push, e um hook de pre-commit versionado (git hook,
não `.claude/`) que barra commit com teste quebrado.

**Architecture:** `pytest`/`pytest-django` configurados via `pyproject.toml`
(`DJANGO_SETTINGS_MODULE`, `testpaths`). Testes de configuração do projeto
(não de um app de domínio) vivem em `tests/` na raiz. O teste de fail-closed
recarrega `config/settings.py` isolado via `importlib.reload` + `monkeypatch`,
nunca tocando no `.env` real nem em subprocesso, com teardown que sempre
devolve o módulo a um estado consistente. O hook de pre-commit é
`.githooks/pre-commit`, ativado via `git config core.hooksPath .githooks`
(config local por clone).

**Tech Stack:** `pytest`, `pytest-django`, GitHub Actions com service
container `postgres:16`.

**Spec:** `docs/architecture.md` §12.3 (itens 4 e 6), §12.2, `docs/arch/hospedagem.md` §13.7, `architecture.md` §7

## Global Constraints

- `requirements.txt` continua só com dependências de runtime (o que a E4 sobe
  em produção). `pytest`/`pytest-django` vão em `requirements-dev.txt`
  (`-r requirements.txt` + as duas libs), instalado por CI e dev local.
- Nenhum teste toca banco de verdade — os três são de configuração
  (`AUTH_USER_MODEL`, fail-closed, `INSTALLED_APPS`). O service container
  Postgres na CI existe para não desalinhar do que a E1 vai precisar, não
  porque estes testes usem.
- O reload de `config.settings` em teste **nunca** deixa o módulo num estado
  parcial: fixture com `try/yield/finally` que restaura o env original e
  recarrega de volta ao estado bom, mesmo se o teste levantar exceção.
- O hook de pre-commit roda contra a árvore de trabalho, não contra o stage —
  limitação conhecida, documentada, não resolvida agora.
- `git commit --no-verify` pula o hook — documentado, não escondido.
- Gap do `btree_gist` no banco de teste: registrado como **G34** em §7,
  **não implementado** agora.
- Nenhum model novo. Sem Tailwind, HTMX, deploy ou settings de produção
  (itens 3 e 5, outras sessões).

---

### Task 1: `pytest` + testes de decisão + GitHub Actions

**Files:**
- Create: `requirements-dev.txt`, `pyproject.toml`, `tests/__init__.py`,
  `tests/test_settings.py`, `.github/workflows/ci.yml`
- Modify: `docs/architecture.md` §7 (G34)

**Interfaces:**
- Consumes: `config.settings` (Task E0 anterior — `AUTH_USER_MODEL`, `DEBUG`,
  `SECRET_KEY`, `ALLOWED_HOSTS`, `INSTALLED_APPS`).
- Produces: suíte `pytest` que a CI e o hook de pre-commit (Task 2) chamam.

- [ ] **Step 1: Instalar `pytest`/`pytest-django` no `.venv`**

Run: `.venv/bin/pip install "pytest>=8,<9" "pytest-django>=4,<5"`

- [ ] **Step 2: Criar `requirements-dev.txt` com a faixa de resolução**

```
-r requirements.txt
pytest>=8,<9
pytest-django>=4,<5
```

- [ ] **Step 3: Travar as versões exatas**

Run: `.venv/bin/pip freeze | grep -iE '^(pytest|pytest-django)=='`
Substituir as duas últimas linhas de `requirements-dev.txt` pelo resultado
(com `==`), mantendo `-r requirements.txt` como primeira linha.

- [ ] **Step 4: Criar `pyproject.toml`**

```toml
[tool.pytest.ini_options]
DJANGO_SETTINGS_MODULE = "config.settings"
python_files = ["test_*.py", "tests.py"]
testpaths = ["."]
pythonpath = ["."]
```

- [ ] **Step 5: Criar `tests/__init__.py` (vazio)**

- [ ] **Step 6: Criar `tests/test_settings.py`**

```python
import importlib
import os

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured

ENV_KEYS = ("DJANGO_SECRET_KEY", "DJANGO_DEBUG", "DJANGO_ALLOWED_HOSTS")


@pytest.fixture
def reload_settings(monkeypatch):
    """Recarrega config.settings sob um ambiente controlado pelo teste. No
    teardown, restaura o ambiente original e recarrega de volta ao estado
    bom — mesmo se o teste tiver levantado exceção no meio do caminho,
    porque importlib.reload() reaproveita o mesmo objeto de módulo em
    sys.modules em vez de recriá-lo do zero, e um reload que aborta na
    metade deixa atributos de gerações diferentes misturados no mesmo
    objeto."""
    import config.settings as settings_module

    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: None)
    original = {key: os.environ.get(key) for key in ENV_KEYS}

    def _reload(env_overrides):
        for key in ENV_KEYS:
            monkeypatch.delenv(key, raising=False)
        for key, value in env_overrides.items():
            monkeypatch.setenv(key, value)
        return importlib.reload(settings_module)

    try:
        yield _reload
    finally:
        for key, value in original.items():
            if value is None:
                monkeypatch.delenv(key, raising=False)
            else:
                monkeypatch.setenv(key, value)
        importlib.reload(settings_module)


def test_auth_user_model_is_contas_usuario():
    assert settings.AUTH_USER_MODEL == "contas.Usuario"
    usuario_model = get_user_model()
    assert usuario_model.__name__ == "Usuario"
    assert usuario_model._meta.app_label == "contas"


def test_settings_fail_closed_without_secret_key(reload_settings):
    with pytest.raises(ImproperlyConfigured):
        reload_settings({"DJANGO_DEBUG": "False"})


def test_settings_debug_defaults_to_false_without_env_flag(reload_settings):
    fresh = reload_settings({"DJANGO_SECRET_KEY": "chave-de-teste-qualquer"})
    assert fresh.DEBUG is False


def test_dominio_apps_estao_instalados():
    esperados = {
        "nucleo", "contas", "regioes", "fornecedores", "pets",
        "catalogo", "agendamentos", "financeiro", "notificacoes",
    }
    assert esperados.issubset(set(settings.INSTALLED_APPS))
```

- [ ] **Step 7: Rodar a suíte localmente contra o Postgres do compose**

Run: `.venv/bin/pytest -v`
Expected: 4 testes, todos `PASSED`.

- [ ] **Step 8: Criar `.github/workflows/ci.yml`**

```yaml
name: CI

on:
  pull_request:
  push:
    branches: [main]

jobs:
  test:
    runs-on: ubuntu-latest
    services:
      postgres:
        image: postgres:16
        env:
          POSTGRES_DB: pethub_ci
          POSTGRES_USER: pethub_ci
          POSTGRES_PASSWORD: pethub_ci
        ports:
          - 5432:5432
        options: >-
          --health-cmd "pg_isready -U pethub_ci -d pethub_ci"
          --health-interval 5s
          --health-timeout 5s
          --health-retries 10
    env:
      DATABASE_URL: postgresql://pethub_ci:pethub_ci@localhost:5432/pethub_ci
      DJANGO_SECRET_KEY: chave-somente-para-ci-nao-e-segredo-real
      DJANGO_DEBUG: "False"
      DJANGO_ALLOWED_HOSTS: localhost
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install -r requirements-dev.txt
      - run: pytest
```

- [ ] **Step 9: Validar a sintaxe do workflow**

Run: `.venv/bin/python -c "import yaml; yaml.safe_load(open('.github/workflows/ci.yml'))" && echo OK`
Expected: `OK` (não precisa rodar no GitHub para isso).

- [ ] **Step 10: Registrar G34 em `docs/architecture.md` §7**

Adicionar depois de G33:

```
| G34 | Banco de teste (`test_<dbname>`) não herda `btree_gist` do init script — resolver com `django.contrib.postgres.operations.BtreeGistExtension` numa migration | E2 (primeira exclusion constraint) |
```

- [ ] **Step 11: Commit**

```bash
git add requirements-dev.txt pyproject.toml tests .github docs/architecture.md \
  docs/superpowers/plans/2026-09-10-e0-testes-ci-hook.md
git commit -m "test(E0): pytest + testes de decisao (AUTH_USER_MODEL, fail-closed, apps) + GitHub Actions"
```

---

### Task 2: Hook de pre-commit versionado (`.githooks/`, não `.claude/`)

**Files:**
- Create: `.githooks/pre-commit` (executável)
- Modify: `docs/architecture.md` §12.2 (remove a linha do hook, nota da
  correção)
- Modify: `claude/ambiente-desenvolvimento.md` (setup do hook + limitações)

**Interfaces:**
- Consumes: a suíte `pytest` da Task 1.
- Produces: `git commit` bloqueado quando a suíte falha, para qualquer autor
  (Claude Code ou terminal), em qualquer clone com `core.hooksPath`
  configurado.

- [ ] **Step 1: Criar `.githooks/pre-commit`**

```sh
#!/bin/sh
set -e
if [ -x .venv/bin/pytest ]; then
    PYTEST=.venv/bin/pytest
elif command -v pytest > /dev/null 2>&1; then
    PYTEST=pytest
else
    echo "pre-commit: pytest não encontrado. Ative o venv ou rode:"
    echo "  python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt"
    exit 1
fi
exec "$PYTEST" -q
```

- [ ] **Step 2: Tornar executável**

Run: `chmod +x .githooks/pre-commit`

- [ ] **Step 3: Corrigir §12.2 em `docs/architecture.md`**

Remover a linha `| **Hook de pre-commit** | roda pytest, barra commit
vermelho | **E0** |` da tabela do `.claude/`. Adicionar nota abaixo da
tabela:

```
> ⚠️ **Corrigido em 10/09/2026: o hook de pre-commit não é `.claude/`, é git
> hook versionado (`.githooks/`).** Hook em `.claude/` só intercepta commit
> feito pelo Claude Code — commit direto no terminal passaria direto. Git
> hook cumpre "barra commit vermelho" dos dois lados.
```

- [ ] **Step 4: Documentar em `claude/ambiente-desenvolvimento.md`**

Nova seção com:
- Comando de setup (uma vez por clone): `git config core.hooksPath .githooks`
- Limitação 1: o hook roda contra a árvore de trabalho, não contra o stage —
  commit parcial testa em cima de código que não é exatamente o que foi
  commitado. Resolver exige stash no hook, com os próprios modos de falhar;
  fica como limitação conhecida.
- Limitação 2: `git commit --no-verify` pula o hook — documentado para não
  virar "desabilitar o hook de vez" numa madrugada de trabalho pela metade.
- Nota: quando a suíte passar de ~10s, o hook deixa de ser barato — a regra
  vira "hook roda subconjunto rápido, CI roda tudo". Não é agora.

- [ ] **Step 5: Ativar e validar o bloqueio**

Run: `git config core.hooksPath .githooks`

Quebrar um teste de propósito (ex.: `assert False` temporário em
`tests/test_settings.py`), tentar commitar.
Expected: commit bloqueado, saída do `pytest -q` visível.

Desfazer a quebra, commitar de novo.
Expected: commit passa.

- [ ] **Step 6: Commit**

```bash
git add .githooks docs/architecture.md claude/ambiente-desenvolvimento.md
git commit -m "chore(E0): hook de pre-commit versionado (.githooks), corrige §12.2"
```

---

## Self-Review

**Spec coverage:**
- Item 4 (`pytest` + testes + Actions) → Task 1. ✅
- Item 6 (hook de pre-commit) → Task 2. ✅
- `requirements-dev.txt` separado, com justificativa → Global Constraints +
  Task 1 Steps 2–3. ✅
- Teste de `AUTH_USER_MODEL` → Task 1 Step 6. ✅
- Teste de fail-closed, com teardown que sobrevive a exceção no meio →
  fixture `reload_settings`, `try/yield/finally`. ✅
- Smoke test dos 9 apps → Task 1 Step 6. ✅
- GitHub Actions com service container `postgres:16`, PR + push main → Task 1
  Step 8. ✅
- Gap do `btree_gist` no banco de teste registrado, não implementado → G34,
  Task 1 Step 10. ✅
- Hook com fallback e mensagem clara quando falta `.venv` → Task 2 Step 1. ✅
- Duas limitações do hook + nota do custo de ~10s documentadas → Task 2 Step
  4. ✅
- Correção do §12.2 (`.claude/` → `.githooks/`), com data → Task 2 Step 3. ✅
- `core.hooksPath` é config local, documentado o comando → Task 2 Steps 4–5. ✅

**Placeholder scan:** nenhum "TBD" — todo step tem comando ou conteúdo
completo.

**Escopo confirmado fora:** Tailwind, HTMX, deploy, settings de produção,
qualquer model novo — nenhum step acima toca isso.
