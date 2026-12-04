"""`scripts/fila.py --proxima` e `--tarefa T-0xx` (04/12/2026) — o `/proxima-tarefa`, o
`/proxima-tarefa-fila` e o hook de abertura leem só a tarefa da vez, não a `docs/fila.md`
inteira (`claude/orquestracao-e-modelos.md` §10.3).

`--proxima`: a primeira `a fazer` na ordem física, pulando a que tem branch
`origin/tarefa/T-0xx-*` (em andamento noutra sessão), com o bloco completo dela.
`--tarefa`: o bloco de uma tarefa só. Os dois avisam a dependência pulada.

O origin é um repositório bare no `tmp_path` — nada de rede."""

import subprocess
import sys
from pathlib import Path

from tests.apoio_fila import ENV_SEM_GIT, IDENTIDADE, fila, git, tarefa

RAIZ = Path(__file__).resolve().parent.parent
SCRIPT = RAIZ / "scripts" / "fila.py"

FILA = fila(
    tarefa("T-054", "allowlist", status="`feito`"),
    tarefa("T-013", "parada", status="`parado` — falta regra de dinheiro"),
    tarefa("T-055", "testes de borda", objetivo="Borda do horário."),
    tarefa("T-058", "pets em sequência", objetivo="Sequência, depois da T-055."),
    tarefa("T-060", "melhor distribuição", objetivo="Distribuição.", para_se="Toca a agenda."),
    "**— Endurecimento —**\n",
    tarefa("T-066", "endurecimento", objetivo="Travas."),
)


def montar(tmp_path, texto=FILA):
    """Origin bare + o clone desta sessão (com a fila) + o clone da outra sessão."""
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    git(tmp_path, "clone", "-q", str(origin), "outra")
    outra = tmp_path / "outra"
    git(outra, "commit", "-q", "--allow-empty", "-m", "inicial")
    git(outra, "push", "-q", "origin", "HEAD:main")
    git(tmp_path, "clone", "-q", str(origin), "esta")
    esta = tmp_path / "esta"
    (esta / "docs").mkdir()
    (esta / "docs" / "fila.md").write_text(texto, encoding="utf-8")
    return esta, outra


def publicar(outra, nome):
    git(outra, "push", "-q", "origin", f"HEAD:refs/heads/{nome}")


def cli(cwd, *args, env=None):
    return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=cwd, capture_output=True,
                          text=True, env=env or ENV_SEM_GIT | IDENTIDADE, timeout=60)


# --- --proxima ------------------------------------------------------------------------------


def test_proxima_imprime_so_a_primeira_a_fazer_com_o_bloco_completo(tmp_path):
    esta, _ = montar(tmp_path)

    r = cli(esta, "--proxima")

    assert r.returncode == 0, r.stderr
    assert r.stdout.startswith("### T-055 · testes de borda\n")
    assert "| **Status** | `a fazer` |" in r.stdout
    assert "**Objetivo.** Borda do horário." in r.stdout
    assert "**Pronto quando.**" in r.stdout
    for outra in ("T-054", "T-013", "T-058", "T-060", "T-066", "## Formato", "T-000"):
        assert outra not in r.stdout, outra


def test_proxima_pula_a_que_tem_branch_remota_e_diz_qual(tmp_path):
    esta, outra = montar(tmp_path)
    publicar(outra, "tarefa/T-055-testes-borda")

    r = cli(esta, "--proxima")

    assert r.returncode == 0, r.stderr
    assert ("Pulada (branch remota, em andamento noutra sessão): "
            "T-055 (origin/tarefa/T-055-testes-borda)") in r.stdout
    assert "### T-058 · pets em sequência" in r.stdout
    assert "### T-055" not in r.stdout
    # a T-058 depende da pulada: a sessão para
    assert "⚠️ T-058 depende da T-055, pulada (branch remota): não comece." in r.stdout


def test_proxima_sem_dependencia_pulada_nao_avisa(tmp_path):
    """Controle do anterior: pulada a T-058, a T-060 não depende dela."""
    esta, outra = montar(tmp_path)
    publicar(outra, "tarefa/T-055-testes-borda")
    publicar(outra, "tarefa/T-058-sequencia")

    r = cli(esta, "--proxima")

    assert "### T-060 · melhor distribuição" in r.stdout
    assert "**Para se.** Toca a agenda." in r.stdout
    assert "não comece" not in r.stdout


def test_proxima_bloco_para_no_divisor_de_grupo(tmp_path):
    esta, outra = montar(tmp_path)
    for nome in ("tarefa/T-055-a", "tarefa/T-058-b", "tarefa/T-060-c"):
        publicar(outra, nome)

    r = cli(esta, "--proxima")

    assert "### T-066 · endurecimento" in r.stdout
    assert "— Endurecimento —" not in r.stdout


def test_proxima_na_branch_da_propria_tarefa_nao_pula(tmp_path):
    """Retomar (ou /clear) na branch da tarefa: a branch remota é desta sessão."""
    esta, _ = montar(tmp_path)
    git(esta, "switch", "-q", "-c", "tarefa/T-055-testes-borda")
    git(esta, "push", "-q", "origin", "HEAD")

    r = cli(esta, "--proxima")

    assert "### T-055 · testes de borda" in r.stdout
    assert "Pulada" not in r.stdout


def test_proxima_sem_tarefa_livre_avisa_e_sai_1(tmp_path):
    esta, _ = montar(tmp_path, fila(tarefa("T-013", "parada", status="`parado` — motivo"),
                                    tarefa("T-054", "x", status="`feito`")))

    r = cli(esta, "--proxima")

    assert r.returncode == 1
    assert "Nenhuma tarefa `a fazer` sem branch remota em docs/fila.md." in r.stdout
    assert "Paradas, esperando decisão: T-013." in r.stdout


def test_proxima_com_fetch_que_falha_avisa_e_segue(tmp_path):
    esta, _ = montar(tmp_path)
    git(esta, "remote", "set-url", "origin", str(tmp_path / "nao-existe.git"))

    r = cli(esta, "--proxima")

    assert r.returncode == 0, r.stderr
    assert "⚠️ git fetch falhou" in r.stdout
    assert "### T-055 · testes de borda" in r.stdout


# --- --tarefa -------------------------------------------------------------------------------


def test_tarefa_imprime_so_aquela(tmp_path):
    esta, _ = montar(tmp_path)

    r = cli(esta, "--tarefa", "T-060")

    assert r.returncode == 0, r.stderr
    assert r.stdout.startswith("### T-060 · melhor distribuição\n")
    assert "**Para se.** Toca a agenda." in r.stdout
    for outra in ("T-055", "T-058", "T-066", "— Endurecimento —"):
        assert outra not in r.stdout, outra


def test_tarefa_com_branch_remota_e_dependencia_pulada_avisa(tmp_path):
    """Com a tarefa escolhida, as checagens de branch remota e de dependência continuam."""
    esta, outra = montar(tmp_path)
    publicar(outra, "tarefa/T-055-testes-borda")
    publicar(outra, "tarefa/T-058-sequencia")

    r = cli(esta, "--tarefa", "T-058")

    assert r.returncode == 0, r.stderr
    assert ("⚠️ T-058 já tem branch remota (origin/tarefa/T-058-sequencia): "
            "em andamento noutra sessão.") in r.stdout
    assert "⚠️ T-058 depende da T-055, pulada (branch remota): não comece." in r.stdout
    assert "### T-058 · pets em sequência" in r.stdout


def test_tarefa_que_nao_esta_na_fila_sai_1(tmp_path):
    esta, _ = montar(tmp_path)

    r = cli(esta, "--tarefa", "T-999")

    assert r.returncode == 1
    assert "T-999 não está na docs/fila.md" in r.stderr
    assert r.stdout == ""


def test_tarefa_do_bloco_de_codigo_do_formato_nao_conta(tmp_path):
    """O modelo T-000 do *Formato* fica num bloco de código, antes de `## Tarefas`."""
    esta, _ = montar(tmp_path)

    assert cli(esta, "--tarefa", "T-000").returncode == 1


def test_os_comandos_usam_o_fila_py_e_nao_leem_a_fila_inteira():
    for nome in ("proxima-tarefa.md", "proxima-tarefa-fila.md"):
        texto = (RAIZ / ".claude" / "commands" / nome).read_text(encoding="utf-8")
        assert "Pegue a próxima tarefa `a fazer` em docs/fila.md" not in texto, nome
    texto = (RAIZ / ".claude" / "commands" / "proxima-tarefa.md").read_text(encoding="utf-8")
    assert "python3 scripts/fila.py --proxima" in texto
    assert "python3 scripts/fila.py --tarefa T-0xx" in texto
    assert "não leia a `docs/fila.md` inteira" in texto
    texto = (RAIZ / ".claude" / "commands" / "proxima-tarefa-fila.md").read_text(encoding="utf-8")
    assert "python3 scripts/fila.py --tarefa T-0xx" in texto
