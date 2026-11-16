"""T-046 — o marcador `lento` tira testes do pre-commit, nunca do CI.

O hook roda `pytest -m "not lento"` (`test_pre_commit.py` guarda isso); o CI
roda a suíte inteira e é a porta do deploy. O risco que importa aqui é um teste
não rodar em LUGAR NENHUM — por isso o CI e o `addopts` são conferidos.

`lento` hoje é: todo `test_seed_demo.py` (cada teste roda o comando inteiro) e
todo `django_db(transaction=True)` — marcado sozinho pelo `conftest.py`, para
que transacional novo já nasça lento. `claude/ambiente-desenvolvimento.md`,
"Git hooks".

Os testes de marcação olham `request.session.items` — os itens que ESTA sessão
vai rodar. Na suíte inteira (CI) provam que todo transacional e todo teste do
seed estão marcados; rodando só este arquivo, não há o que conferir e passam.
Quem não depende de como a sessão foi chamada é `test_o_filtro_do_hook_...`:
coleta a suíte de verdade num subprocesso, com o mesmo `-m` do hook.
"""

import os
import subprocess
import sys
import tomllib
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

# Qualquer um destes numa linha de pytest do CI deixa teste de fora.
FILTROS = ("-m", "-k", "--ignore", "--deselect")


def _e_transacional(item):
    marcador = item.get_closest_marker("django_db")
    return marcador is not None and marcador.kwargs.get("transaction", False)


def _e_lento(item):
    return item.get_closest_marker("lento") is not None


def _coletar(marcador):
    env = {k: v for k, v in os.environ.items() if k != "PYTEST_ADDOPTS"}
    resultado = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", "-m", marcador],
        cwd=RAIZ,
        env=env,
        capture_output=True,
        text=True,
    )
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    return [ln for ln in resultado.stdout.splitlines() if "::" in ln]


def test_o_filtro_do_hook_deixa_de_fora_o_seed_e_a_concorrencia():
    # Coleta de verdade (sem banco, ~2 s), com o `-m` do hook. Pega o que os
    # testes de `session.items` não pegam: a marca chegar DEPOIS da
    # deseleção (o `tryfirst` do conftest) — aí os transacionais rodariam no
    # hook e a marca, vista no fim, pareceria certa. Os de concorrência são
    # todos `transaction=True` e se chamam `test_concorrencia_*`.
    hook = _coletar("not lento")

    assert not [n for n in hook if n.startswith("tests/test_seed_demo.py::")]
    assert not [n for n in hook if "::test_concorrencia_" in n]
    # Controle positivo: o filtro não esvaziou o arquivo da concorrência.
    assert [n for n in hook if n.startswith("tests/test_reserva.py::")]


def test_o_ci_roda_a_suite_inteira():
    texto = (RAIZ / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    # Filtro por variável de ambiente não aparece na linha do `run:`.
    assert "PYTEST_ADDOPTS" not in texto
    linhas = texto.splitlines()
    comandos = [ln.split("run:", 1)[1].strip() for ln in linhas if "run:" in ln and "pytest" in ln]

    assert comandos, "o CI precisa rodar o pytest"
    for comando in comandos:
        palavras = comando.split()
        filtros = [p for p in palavras if p.split("=", 1)[0] in FILTROS]
        assert not filtros, f"o CI filtra testes em {comando!r}: {filtros}"


def test_o_addopts_nao_filtra_marcador():
    # Um `-m "not lento"` no addopts valeria para o CI também, sem aparecer no ci.yml.
    config = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))
    addopts = config["tool"]["pytest"]["ini_options"].get("addopts", "")
    if isinstance(addopts, list):
        addopts = " ".join(addopts)
    palavras = addopts.split()
    assert not [p for p in palavras if p.split("=", 1)[0] in FILTROS], addopts


def test_todo_teste_transacional_e_lento(request):
    sem_marca = [i.nodeid for i in request.session.items if _e_transacional(i) and not _e_lento(i)]

    assert not sem_marca, sem_marca


def test_todo_teste_do_seed_demo_e_lento(request):
    sem_marca = [
        i.nodeid
        for i in request.session.items
        if i.nodeid.startswith("tests/test_seed_demo.py::") and not _e_lento(i)
    ]

    assert not sem_marca, sem_marca


def test_teste_comum_nao_e_lento(request):
    # Controle positivo: sem ele, marcar a suíte INTEIRA de lento passaria nos
    # dois testes acima — e o hook não rodaria nada.
    assert not _e_lento(request.node)
    assert not _e_transacional(request.node)
