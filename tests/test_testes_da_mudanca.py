"""Testes só do que mudou, em mudança só de documento (20/11/2026).

`scripts/so_documento.py` decide pelo diff: só `.md` em `docs/` ou `claude/` é
documento — pula a suíte e roda as verificações de documento (a leitura da
`docs/fila.md`). Nos outros, `scripts/testes_afetados.py` escolhe os testes que citam o que
mudou. Na dúvida (nada mudou, nenhum teste cita, git falhou), roda a suíte.

O CI continua rodando a suíte inteira em todo PR, e o portão continua exigindo o
CI verde — `test_o_ci_continua_rodando_a_suite_inteira_sempre`.
`claude/orquestracao-e-modelos.md` §10.1.1.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.apoio_fila import ENV_SEM_GIT, IDENTIDADE, fila, tarefa

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
import fila as modulo_fila  # noqa: E402
import so_documento  # noqa: E402
import testes_afetados  # noqa: E402

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="o script é sh")


# --- o critério ----------------------------------------------------------------------


@pytest.mark.parametrize("arquivos", [
    ["docs/status.md"],
    ["docs/status.md", "claude/orquestracao-e-modelos.md"],
    ["docs/mocks/telas.md"],
    ["docs/catálogo.md"],
])
def test_so_md_em_docs_ou_claude_e_documento(arquivos):
    assert so_documento.e_documento(arquivos)


@pytest.mark.parametrize("arquivos", [
    ["docs/status.md", "agendamentos/servicos.py"],  # .md + código
    [".claude/commands/proxima-tarefa.md"],  # .claude/ não é claude/
    ["docs/status.md", ".claude/settings.json"],
    ["docs/mocks/carrinho.html"],  # em docs/, mas não é .md
    ["scripts/fila.py"],
    ["tests/test_x.py"],
    ["CLAUDE.md"],  # .md fora de docs/ e claude/
    ["README.md"],
    ["pyproject.toml"],
    [],  # nada mudou: na dúvida, suíte
])
def test_qualquer_outro_arquivo_e_suite(arquivos):
    assert not so_documento.e_documento(arquivos)


# --- o diff, num repositório de verdade -------------------------------------------------


def _git(cwd, *args):
    return subprocess.run(["git", "-c", "commit.gpgsign=false", *args], cwd=cwd,
                          env=ENV_SEM_GIT | IDENTIDADE, check=True, capture_output=True,
                          text=True).stdout


@pytest.fixture
def repo(tmp_path):
    """Origin bare + clone com a `main` publicada e uma branch de tarefa, com o
    `testes-da-mudanca.sh` e os scripts dele copiados, e um pytest falso que deixa
    uma marca com os argumentos."""
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    _git(tmp_path, "clone", "-q", str(origin), "clone")
    clone = tmp_path / "clone"
    (clone / "scripts").mkdir()
    for nome in ("so_documento.py", "testes_afetados.py", "fila.py", "testes-da-mudanca.sh"):
        shutil.copy2(RAIZ / "scripts" / nome, clone / "scripts" / nome)
    (clone / "docs").mkdir()
    (clone / "docs" / "fila.md").write_text(fila(tarefa("T-001", "x")), encoding="utf-8")
    (clone / "docs" / "status.md").write_text("início\n", encoding="utf-8")
    (clone / "app.py").write_text("x = 1\n", encoding="utf-8")
    bin_ = clone / ".venv" / "bin"
    bin_.mkdir(parents=True)
    (bin_ / "pytest").write_text('#!/bin/sh\necho "$@" > "$(dirname "$0")/../../chamou-pytest"\n')
    (bin_ / "pytest").chmod(0o755)
    (bin_ / "python").symlink_to(sys.executable)
    (clone / ".gitignore").write_text(".venv/\nchamou-*\n__pycache__/\n", encoding="utf-8")
    _git(clone, "add", ".")
    _git(clone, "commit", "-q", "-m", "inicial")
    _git(clone, "push", "-q", "-u", "origin", "HEAD:main")
    _git(clone, "switch", "-q", "-c", "tarefa/T-001-x")
    return clone


def rodar_testes(clone, *args):
    return subprocess.run(["scripts/testes-da-mudanca.sh", *args], cwd=clone,
                          env=ENV_SEM_GIT | IDENTIDADE, capture_output=True, text=True,
                          timeout=60)


def test_so_md_em_docs_pula_a_suite(repo):
    (repo / "docs" / "status.md").write_text("início\nlinha nova\n", encoding="utf-8")
    _git(repo, "commit", "-q", "-am", "docs")

    r = rodar_testes(repo)

    assert r.returncode == 0, r.stdout + r.stderr
    assert not (repo / "chamou-pytest").exists()
    assert "suíte pulada" in r.stdout and "o CI roda a suíte completa" in r.stdout
    assert "docs/fila.md: 1 tarefas lidas" in r.stdout  # a verificação de documento rodou


def test_md_e_codigo_roda_a_suite_completa(repo):
    (repo / "docs" / "status.md").write_text("início\nlinha nova\n", encoding="utf-8")
    (repo / "app.py").write_text("x = 2\n", encoding="utf-8")  # sem commit: conta igual

    r = rodar_testes(repo)

    assert r.returncode == 0, r.stdout + r.stderr
    marca = (repo / "chamou-pytest").read_text().split()
    assert "-m" not in marca  # a suíte completa, com os `lento`
    # 04/12/2026: saída curta — o traceback e o cabeçalho entram no contexto da sessão.
    assert {"-q", "--tb=short", "--no-header"} <= set(marca), marca
    assert "suíte completa" in r.stdout


def test_arquivo_em_claude_oculto_roda_a_suite(repo):
    (repo / ".claude").mkdir()
    (repo / ".claude" / "settings.json").write_text("{}\n", encoding="utf-8")  # não versionado

    r = rodar_testes(repo)

    assert r.returncode == 0, r.stdout + r.stderr
    assert (repo / "chamou-pytest").exists()


def test_codigo_ja_commitado_na_branch_roda_a_suite_mesmo_com_o_ultimo_so_docs(repo):
    """O critério é a branch inteira contra a `origin/main`, não o último commit."""
    (repo / "app.py").write_text("x = 3\n", encoding="utf-8")
    _git(repo, "commit", "-q", "-am", "código")
    (repo / "docs" / "status.md").write_text("só docs agora\n", encoding="utf-8")
    _git(repo, "commit", "-q", "-am", "docs")

    rodar_testes(repo)

    assert (repo / "chamou-pytest").exists()


def test_mover_codigo_para_docs_roda_a_suite(repo):
    _git(repo, "mv", "app.py", "docs/app.md")
    _git(repo, "commit", "-q", "-m", "move")

    rodar_testes(repo)

    assert (repo / "chamou-pytest").exists()


def test_sem_mudanca_roda_a_suite(repo):
    rodar_testes(repo)
    assert (repo / "chamou-pytest").exists()


def test_fila_quebrada_numa_mudanca_so_de_docs_falha(repo):
    quebrada = fila(tarefa("T-001", "x", merge="`talvez`"))
    (repo / "docs" / "fila.md").write_text(quebrada, encoding="utf-8")

    r = rodar_testes(repo)

    assert r.returncode != 0
    assert "T-001: Merge `talvez`" in r.stdout + r.stderr
    assert not (repo / "chamou-pytest").exists()


def test_sem_origin_main_roda_a_suite_e_diz_por_que(repo):
    """Não dá para ler o diff (sem a base): na dúvida, a suíte."""
    (repo / "docs" / "status.md").write_text("só docs\n", encoding="utf-8")
    _git(repo, "update-ref", "-d", "refs/remotes/origin/main")

    r = rodar_testes(repo)

    assert (repo / "chamou-pytest").exists()
    assert "não deu para ler o diff" in r.stdout


def test_chamado_de_uma_subpasta_ve_o_arquivo_novo_da_raiz(repo):
    (repo / "docs" / "status.md").write_text("só docs\n", encoding="utf-8")
    (repo / "novo.py").write_text("x = 1\n", encoding="utf-8")  # não rastreado, na raiz

    r = subprocess.run([sys.executable, "../scripts/so_documento.py", "--mudanca"],
                       cwd=repo / "docs", env=ENV_SEM_GIT | IDENTIDADE, capture_output=True)

    assert r.returncode == 1  # suíte


def test_fila_apagada_numa_mudanca_so_de_docs_falha(repo):
    _git(repo, "rm", "-q", "docs/fila.md")
    _git(repo, "commit", "-q", "-m", "sem fila")

    r = rodar_testes(repo)

    assert r.returncode != 0
    assert "não existe" in r.stderr
    assert not (repo / "chamou-pytest").exists()


def test_vermelho_da_suite_sai_vermelho(repo):
    """O código de saída do pytest atravessa o script (nada de `| tail`)."""
    (repo / ".venv" / "bin" / "pytest").write_text("#!/bin/sh\nexit 3\n")
    (repo / "app.py").write_text("x = 9\n", encoding="utf-8")

    assert rodar_testes(repo).returncode == 3


# --- só os testes afetados ----------------------------------------------------------------


@pytest.fixture
def repo_com_testes(repo):
    (repo / "tests").mkdir()
    (repo / "tests" / "test_app.py").write_text("import app\n", encoding="utf-8")
    (repo / "tests" / "test_outro.py").write_text("x = 1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "testes")
    _git(repo, "push", "-q", "origin", "HEAD:main")
    return repo


def _argumentos(repo):
    return [a for a in (repo / "chamou-pytest").read_text().split() if not a.startswith("-")]


def test_codigo_roda_so_os_testes_que_o_citam(repo_com_testes):
    (repo_com_testes / "app.py").write_text("x = 2\n", encoding="utf-8")

    r = rodar_testes(repo_com_testes)

    assert r.returncode == 0, r.stdout + r.stderr
    assert _argumentos(repo_com_testes) == ["tests/test_app.py"]
    assert "o CI roda a suíte completa" in r.stdout


def test_argumento_acrescenta_um_teste_aos_afetados(repo_com_testes):
    (repo_com_testes / "app.py").write_text("x = 2\n", encoding="utf-8")

    rodar_testes(repo_com_testes, "tests/test_outro.py")

    assert _argumentos(repo_com_testes) == ["tests/test_app.py", "tests/test_outro.py"]


def test_tudo_roda_a_suite_completa(repo_com_testes):
    (repo_com_testes / "app.py").write_text("x = 2\n", encoding="utf-8")

    r = rodar_testes(repo_com_testes, "--tudo")

    assert _argumentos(repo_com_testes) == []
    assert "suíte completa" in r.stdout


def test_dependencia_nova_roda_a_suite_completa_mesmo_com_argumento(repo_com_testes):
    (repo_com_testes / "app.py").write_text("x = 2\n", encoding="utf-8")
    (repo_com_testes / "requirements.txt").write_text("django\n", encoding="utf-8")

    r = rodar_testes(repo_com_testes, "tests/test_outro.py")

    assert _argumentos(repo_com_testes) == []
    assert "requirements.txt afeta todos os testes" in r.stderr


TESTES_FALSOS = {
    "test_a.py": "from agendamentos import (\n    services, views)\n",
    "test_b.py": "from agendamentos.services import reserva\n",
    "test_c.py": "import pets.views\n",
    "test_d.py": "assert 'painel/agenda.html'\n",
    "test_frontend.py": "",
}


@pytest.mark.parametrize("arquivos, testes, sem_teste", [
    (["agendamentos/views.py"], ["test_a.py"], []),  # `views` de outro app não conta
    (["agendamentos/services/reserva.py"], ["test_b.py"], []),
    (["agendamentos/services/__init__.py"], ["test_a.py", "test_b.py"], []),
    (["templates/painel/agenda.html"], ["test_d.py", "test_frontend.py"], []),
    (["tests/test_c.py", "docs/status.md"], ["test_c.py"], []),
    (["pets/views.py", "pets/migrations/0002_x.py", "pets/urls.py"], ["test_c.py"], []),
    (["pets/views.py", "agendamentos/novo.py"], ["test_c.py"], ["agendamentos/novo.py"]),
])
def test_quais_testes_a_mudanca_afeta(tmp_path, arquivos, testes, sem_teste):
    (tmp_path / "tests").mkdir()
    for nome, texto in TESTES_FALSOS.items():
        (tmp_path / "tests" / nome).write_text(texto, encoding="utf-8")

    assert testes_afetados.afetados(arquivos, tmp_path) == (
        [f"tests/{t}" for t in testes], sem_teste)


@pytest.mark.parametrize("arquivos", [
    ["config/settings.py", "tests/test_a.py"],
    ["requirements-dev.txt"],
    ["tests/conftest.py"],
    ["agendamentos/novo.py"],  # nenhum teste fala da mudança
    ["pets/migrations/0002_x.py"],
    ["tests/test_apagado.py"],
])
def test_na_duvida_a_suite_completa(tmp_path, arquivos):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_a.py").write_text("", encoding="utf-8")

    with pytest.raises(testes_afetados.SuiteCompleta):
        testes_afetados.afetados(arquivos, tmp_path)


# --- a verificação da fila -------------------------------------------------------------


def test_a_fila_real_passa_na_conferencia():
    texto = (RAIZ / "docs" / "fila.md").read_text(encoding="utf-8")
    feitas = (RAIZ / "docs" / "fila-feitas.md").read_text(encoding="utf-8")
    assert modulo_fila.conferir(texto, feitas) == []


@pytest.mark.parametrize("tarefas, trecho", [
    ([tarefa("T-001", "x", status="`talvez`")], "T-001: Status `talvez`"),
    ([tarefa("T-001", "x", merge="—")], "T-001: Merge sem valor"),
    ([tarefa("T-001", "x", modelo="`opus`")], "T-001: Modelo / esforço"),
    ([tarefa("T-001", "x", tipo="`teste`")], "T-001: Tipo `teste`"),
    ([tarefa("T-001", "x", tipo="código")], "T-001: Tipo sem valor entre crases"),
    ([tarefa("T-001", "x"), tarefa("T-001", "y")], "T-001 aparece 2 vezes"),
    ([], "nenhuma tarefa"),
])
def test_fila_quebrada_e_apontada(tarefas, trecho):
    problemas = modulo_fila.conferir(fila(*tarefas))
    assert any(trecho in p for p in problemas), problemas


def test_fila_vazia_so_passa_quando_diz_que_acabou():
    """T-051: a última tarefa arquivada deixa a fila sem nenhuma. A linha declara; sem ela,
    ou com um título que o script não leu, segue sendo erro."""
    vazia = fila() + modulo_fila.FILA_VAZIA + "\n"
    assert modulo_fila.conferir(vazia) == []
    assert modulo_fila.conferir(fila())
    assert modulo_fila.conferir(vazia + "\n### T-001: título fora do formato\n")
    assert modulo_fila.conferir(vazia.replace("## Tarefas", "## A fazer"))


def test_tipo_documento_e_codigo_passam():
    texto = fila(tarefa("T-001", "x", tipo="`documento`"), tarefa("T-002", "y", tipo="`código`"))
    assert modulo_fila.conferir(texto) == []


# --- o CI e o portão não mudam -----------------------------------------------------------


def test_o_ci_continua_rodando_a_suite_inteira_sempre():
    """Pular a suíte vale para a sessão e o pre-commit, nunca para o CI: ele roda em todo
    PR e todo push na main, sem filtro de caminho, e roda o `pytest` sem `-m`."""
    ci = (RAIZ / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "pull_request:" in ci
    assert "paths" not in ci and "paths-ignore" not in ci
    assert "- run: pytest\n" in ci
    portao = (RAIZ / ".claude" / "hooks" / "portao-merge.py").read_text(encoding="utf-8")
    assert 'CHECK_OBRIGATORIO = "test"' in portao


def test_o_criterio_do_portao_e_o_mesmo_do_script():
    """O portão é autocontido (não importa nada do repositório) e copia a regra."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "portao_merge", RAIZ / ".claude" / "hooks" / "portao-merge.py")
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)
    casos = ["docs/a.md", "claude/b.md", ".claude/c.md", "docs/d.html", "CLAUDE.md",
             "docs/sub/e.md", "app/f.py", "claude/g.txt", "docs.md", "xdocs/h.md"]
    assert hook.DOCUMENTO.pattern == so_documento.DOCUMENTO.pattern
    for caminho in casos:
        assert bool(hook.DOCUMENTO.match(caminho)) == so_documento.e_documento([caminho]), \
            caminho


def test_script_e_executavel():
    assert os.access(RAIZ / "scripts" / "testes-da-mudanca.sh", os.X_OK)
