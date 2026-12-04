"""G95 — o CI roda no GitHub ou no runner isolado da máquina da Thábata.

Os minutos grátis do Actions acabaram em 04/12/2026. A variável de repositório
`CI_RUNNER=self-hosted` liga o job `test-local`, que roda num usuário sem acesso à pasta
dela nem ao Docker (`scripts/runner-local.sh`). Sem a variável, roda o job de sempre,
no GitHub, sem nenhuma mudança. Os dois se chamam `test`, o nome que o portão do merge e
o deploy esperam.
"""
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CI = (RAIZ / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
HOSPEDADO, LOCAL = CI.split("\n  test-local:\n")


def test_o_token_do_job_so_le_o_repositorio():
    assert "permissions:\n  contents: read\n" in CI


def test_o_job_do_github_e_o_de_sempre_e_some_com_a_variavel():
    assert "if: vars.CI_RUNNER != 'self-hosted'" in HOSPEDADO
    assert "runs-on: ubuntu-latest" in HOSPEDADO
    assert "image: postgres:16" in HOSPEDADO
    assert "- 5432:5432" in HOSPEDADO
    assert "- uses: actions/setup-python@v5" in HOSPEDADO


def test_o_job_local_so_roda_com_a_variavel_e_no_runner_do_projeto():
    assert "name: test\n" in LOCAL
    assert "if: vars.CI_RUNNER == 'self-hosted'" in LOCAL
    assert "runs-on: [self-hosted, pethub-ci]" in LOCAL


def test_o_job_local_nao_usa_docker_nem_o_python_reaproveitavel():
    # Service container exige o grupo docker, que é root na máquina; o setup-python
    # deixa um Python gravável que passa de um job para o outro.
    assert "services:" not in LOCAL
    assert "setup-python" not in LOCAL
    assert 'python3.12 -m venv "$RUNNER_TEMP/venv"' in LOCAL


def test_nada_do_job_local_sobrevive_para_o_proximo():
    # pip sem cache e sem arquivo de configuração; HOME dentro da pasta temporária do
    # job, que o runner apaga.
    assert 'PIP_NO_CACHE_DIR: "1"' in LOCAL
    assert "PIP_CONFIG_FILE: /dev/null" in LOCAL
    assert 'echo "HOME=$RUNNER_TEMP/home" >> "$GITHUB_ENV"' in LOCAL
    assert 'PGDATA="$RUNNER_TEMP/pg"' in LOCAL
    assert "if: always()" in LOCAL


def test_nenhum_segredo_chega_ao_job_local():
    # Um job anterior pode ter deixado processo vivo como pethub-ci, lendo o ambiente dos
    # seguintes (G95): segredo neste runner vaza em silêncio.
    assert "${{ secrets." not in LOCAL
    assert "secrets: inherit" not in LOCAL


def test_os_dois_jobs_rodam_o_ruff_e_a_suite_inteira():
    for job in (HOSPEDADO, LOCAL):
        assert "- run: ruff check .\n" in job
        assert "- run: pytest\n" in job
