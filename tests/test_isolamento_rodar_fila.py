"""Os testes não herdam as variáveis de uma sessão do `rodar-fila`.

20/11/2026 (PR #33): uma sessão do `rodar-fila` roda o pytest com `RODAR_FILA_ALVO`
e `RODAR_FILA_RESULTADO` no ambiente. O portão do merge lê o `RODAR_FILA_ALVO`, e
28 testes de `tests/test_portao_merge.py` ficavam vermelhos dentro da sessão e
verdes no CI. Quem limpa é o próprio teste: a fixture `autouse` do
`tests/conftest.py` e o ambiente montado em `tests/apoio_fila.py`.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.apoio_fila import IDENTIDADE

RAIZ = Path(__file__).resolve().parent.parent
DE_UMA_SESSAO = {
    "RODAR_FILA_ALVO": "aplicar/issue-30",
    "RODAR_FILA_RESULTADO": "/caminho/que/nao/existe/resultado.json",
}


def test_a_fixture_tira_as_variaveis_do_ambiente_do_teste():
    assert not any(k.startswith("RODAR_FILA_") for k in os.environ)


@pytest.mark.lento
def test_os_testes_do_portao_e_do_rodar_fila_passam_dentro_de_uma_sessao(tmp_path):
    """A prova: os testes que tocam o portão e o rodar-fila, rodados com as variáveis
    de uma sessão no ambiente, passam. Sem a limpeza, 28 do portão falham."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env |= IDENTIDADE | DE_UMA_SESSAO
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
         "tests/test_portao_merge.py", "tests/test_rodar_fila.py", "tests/test_pre_push.py"],
        cwd=RAIZ, env=env, capture_output=True, text=True, timeout=600,
    )
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-2000:]
