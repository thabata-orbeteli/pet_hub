"""A fila arquivada (04/12/2026) — tarefa feita ou descartada sai da `docs/fila.md` para a
`docs/fila-feitas.md`, uma linha cada: `- T-0xx · título · #N` ou `· descartado: motivo`.

Três regras, cada uma com o controle:
- *"depois da T-0xx"* apontando para tarefa arquivada conta como terminada — e para um id que
  não está em nenhuma das listas, não (a conferência acusa; o `rodar-fila` pula);
- id nunca é reaproveitado: o próximo id considera as duas listas, e id nas duas é erro;
- quem arquiva é o `scripts/fila.py --arquivar`, sem a sessão ler nenhum dos dois arquivos.

O portão (a tarefa que some da fila) e o `rodar-fila` têm os testes deles em
`tests/test_portao_merge.py` e `tests/test_rodar_fila.py`."""

import subprocess
import sys
from pathlib import Path

import pytest

from tests.apoio_fila import ENV_SEM_GIT, IDENTIDADE, fila, tarefa

RAIZ = Path(__file__).resolve().parent.parent
SCRIPT = RAIZ / "scripts" / "fila.py"
sys.path.insert(0, str(RAIZ / "scripts"))
import fila as modulo_fila  # noqa: E402

FEITAS = (modulo_fila.CABECALHO_FEITAS
          + "- T-001 · pre-commit · #8\n"
          + "- T-090 · a mais nova · #29, #31\n"
          + "- T-045 · fechar a E3.5 · descartado: fluxo virou branch por tarefa\n")


def _cli(cwd, *args, entrada=None):
    return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=cwd, input=entrada,
                          capture_output=True, text=True, env=ENV_SEM_GIT | IDENTIDADE)


# --- regra 1: dependência arquivada conta como terminada --------------------------------


def test_dependencia_arquivada_passa_na_conferencia():
    texto = fila(tarefa("T-011", "x", objetivo="Roda depois da T-001."))
    assert modulo_fila.conferir(texto, FEITAS) == []


def test_dependencia_de_id_que_nao_existe_e_acusada():
    """Controle do anterior: a mesma frase, sem a T-001 em lista nenhuma."""
    texto = fila(tarefa("T-011", "x", objetivo="Roda depois da T-001."))
    problemas = modulo_fila.conferir(texto, "")
    assert any("T-011" in p and "T-001" in p and "nenhuma" in p for p in problemas), problemas


def test_terminada_le_as_duas_listas():
    tarefas = modulo_fila.ler_tarefas(fila(tarefa("T-002", "a"), tarefa("T-003", "b",
                                                                         status="`parado`")))
    arquivadas = modulo_fila.ids_feitos(FEITAS)
    assert modulo_fila.situacao_da_dependencia("T-001", tarefas, arquivadas) is None
    assert modulo_fila.situacao_da_dependencia("T-002", tarefas, arquivadas) == "`a fazer`"
    assert modulo_fila.situacao_da_dependencia("T-003", tarefas, arquivadas) == "`parado`"
    assert (modulo_fila.situacao_da_dependencia("T-077", tarefas, arquivadas)
            == "não está na fila nem na fila-feitas")


# --- regra 2: id nunca reaproveitado ------------------------------------------------


def test_proximo_id_considera_as_duas_listas():
    texto = fila(tarefa("T-082", "na fila"))
    assert modulo_fila.proximo_id(texto, FEITAS) == "T-091"


def test_proximo_id_sem_arquivo_de_feitas_le_so_a_fila():
    """Controle: a maior da fila decide quando a fila-feitas não tem nada maior."""
    assert modulo_fila.proximo_id(fila(tarefa("T-082", "x")), "") == "T-083"


def test_id_nas_duas_listas_e_acusado():
    texto = fila(tarefa("T-090", "reaproveitada"))
    problemas = modulo_fila.conferir(texto, FEITAS)
    assert any("T-090" in p and "fila-feitas" in p for p in problemas), problemas


def test_proximo_id_pela_linha_de_comando(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "fila.md").write_text(fila(tarefa("T-082", "x")), encoding="utf-8")
    (tmp_path / "docs" / "fila-feitas.md").write_text(FEITAS, encoding="utf-8")
    r = _cli(tmp_path, "--proximo-id")
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "T-091"


# --- a fila-feitas e a fila depois do arquivamento ----------------------------------------


@pytest.mark.parametrize("status", ["`feito`", "`descartado` — motivo"])
def test_feito_ou_descartado_na_fila_e_acusado(status):
    problemas = modulo_fila.conferir(fila(tarefa("T-002", "x", status=status)), "")
    assert any("T-002" in p and "--arquivar" in p for p in problemas), problemas


@pytest.mark.parametrize("linha, trecho", [
    ("- T-002 · sem destino\n", "T-002"),
    ("- T-002 · título · PR 12\n", "T-002"),
    ("- T-2 · título · #12\n", "T-2"),
])
def test_linha_malformada_na_fila_feitas_e_acusada(linha, trecho):
    problemas = modulo_fila.conferir(fila(tarefa("T-003", "x")), FEITAS + linha)
    assert any(trecho in p and "fila-feitas" in p for p in problemas), problemas


def test_id_repetido_na_fila_feitas_e_acusado():
    problemas = modulo_fila.conferir(fila(tarefa("T-003", "x")),
                                     FEITAS + "- T-001 · de novo · #9\n")
    assert any("T-001" in p and "2 vezes" in p for p in problemas), problemas


def test_fila_e_fila_feitas_certas_passam():
    """Controle dos três anteriores."""
    assert modulo_fila.conferir(fila(tarefa("T-003", "x")), FEITAS) == []


def test_a_fila_real_e_a_fila_feitas_real_passam():
    texto = (RAIZ / "docs" / "fila.md").read_text(encoding="utf-8")
    feitas = (RAIZ / "docs" / "fila-feitas.md").read_text(encoding="utf-8")
    assert modulo_fila.conferir(texto, feitas) == []
    assert modulo_fila.ler_feitas(feitas)[0]  # a fila-feitas real tem linhas lidas


# --- regra 3: quem arquiva é o script ------------------------------------------------------

GRUPOS = """# Fila

## Tarefas

**— Base —**

### T-001 · primeira

| **Status** | `a fazer` |

**Objetivo.** Uma frase.

```
### T-999 · dentro de bloco de código não é tarefa
```

**Para se.** —

**— Fixo —**

### T-002 · segunda

| **Status** | `a fazer` |

### T-003 · terceira

| **Status** | `a fazer` |
"""


def test_arquivar_tira_o_bloco_e_acrescenta_a_linha():
    nova, feitas = modulo_fila.arquivar(GRUPOS, "", "T-002", "#12")
    assert "### T-002" not in nova
    assert "### T-001 · primeira" in nova and "### T-003 · terceira" in nova
    assert "**— Fixo —**\n\n### T-003" in nova
    assert feitas.startswith(modulo_fila.CABECALHO_FEITAS)
    assert feitas.endswith("- T-002 · segunda · #12\n")


def test_arquivar_o_ultimo_do_grupo_tira_o_divisor():
    nova, _ = modulo_fila.arquivar(GRUPOS, "", "T-001", "#8")
    assert "— Base —" not in nova
    assert "T-999" not in nova  # o bloco de código ia junto com a tarefa
    assert nova.startswith("# Fila\n\n## Tarefas\n\n**— Fixo —**\n\n### T-002")


def test_arquivar_mantem_o_divisor_que_ainda_tem_tarefa():
    """Controle do anterior."""
    nova, _ = modulo_fila.arquivar(GRUPOS, "", "T-003", "#13")
    assert "**— Fixo —**\n\n### T-002 · segunda" in nova
    assert nova.endswith("| **Status** | `a fazer` |\n")


def test_arquivar_descartada_e_acrescenta_no_fim():
    _, feitas = modulo_fila.arquivar(GRUPOS, FEITAS, "T-003", "descartado: virou a T-004")
    assert feitas == FEITAS + "- T-003 · terceira · descartado: virou a T-004\n"


@pytest.mark.parametrize("tid, destino, trecho", [
    ("T-077", "#12", "não está na docs/fila.md"),
    ("T-002", "12", "destino"),
    ("T-002", "descartado:", "destino"),
])
def test_arquivar_recusa(tid, destino, trecho):
    with pytest.raises(ValueError, match=trecho):
        modulo_fila.arquivar(GRUPOS, "", tid, destino)


def test_arquivar_recusa_id_ja_arquivado():
    texto = fila(tarefa("T-001", "de volta"))
    with pytest.raises(ValueError, match="já está na docs/fila-feitas.md"):
        modulo_fila.arquivar(texto, FEITAS, "T-001", "#40")


def test_arquivar_pela_linha_de_comando_escreve_os_dois_arquivos(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "fila.md").write_text(GRUPOS, encoding="utf-8")

    r = _cli(tmp_path, "--arquivar", "T-002", "#12")

    assert r.returncode == 0, r.stderr
    assert "T-002" in r.stdout
    assert "### T-002" not in (docs / "fila.md").read_text(encoding="utf-8")
    assert (docs / "fila-feitas.md").read_text(encoding="utf-8").endswith(
        "- T-002 · segunda · #12\n")


def test_arquivar_recusado_nao_escreve_nada(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "fila.md").write_text(GRUPOS, encoding="utf-8")

    r = _cli(tmp_path, "--arquivar", "T-077", "#12")

    assert r.returncode != 0
    assert (docs / "fila.md").read_text(encoding="utf-8") == GRUPOS
    assert not (docs / "fila-feitas.md").exists()


# --- a conferência pela linha de comando lê a fila-feitas -----------------------------------


def test_conferir_pelo_caminho_le_a_fila_feitas_ao_lado(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "fila.md").write_text(fila(tarefa("T-011", "x", objetivo="Roda depois da T-001.")),
                                  encoding="utf-8")
    assert _cli(tmp_path, "--conferir", "docs/fila.md").returncode == 1
    (docs / "fila-feitas.md").write_text(FEITAS, encoding="utf-8")
    r = _cli(tmp_path, "--conferir", "docs/fila.md")
    assert r.returncode == 0, r.stderr


def test_conferir_do_stdin_le_a_fila_feitas_do_stage(tmp_path):
    """O pre-commit passa a fila do stage pelo stdin; a fila-feitas vem do stage também."""
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True, env=ENV_SEM_GIT)
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "fila-feitas.md").write_text(FEITAS, encoding="utf-8")
    subprocess.run(["git", "add", "docs/fila-feitas.md"], cwd=tmp_path, check=True,
                   env=ENV_SEM_GIT)
    (docs / "fila-feitas.md").write_text("", encoding="utf-8")  # a árvore não vale
    texto = fila(tarefa("T-011", "x", objetivo="Roda depois da T-001."))

    r = _cli(tmp_path, "--conferir", "-", entrada=texto)

    assert r.returncode == 0, r.stderr
