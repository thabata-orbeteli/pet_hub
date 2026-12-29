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


def test_pr_de_fork_nunca_chega_ao_runner_local():
    # O script recusa repositório público, mas a trava não pode depender só dele.
    # `workflow_dispatch` só sai de quem escreve no repositório — aqui, a Action
    # `abrir-pr` (§10.7) —, como o `push`.
    assert (
        "if: vars.CI_RUNNER == 'self-hosted' && (github.event_name == 'push' || "
        "github.event_name == 'workflow_dispatch' || "
        "github.event.pull_request.head.repo.full_name == github.repository)"
    ) in LOCAL


def test_o_ci_aceita_o_disparo_da_action_que_abre_o_pr():
    # PR aberto pelo GITHUB_TOKEN não dispara o `pull_request`; a Action `abrir-pr`
    # dispara o CI na branch, e o portão acha o `test` no commit do PR.
    gatilhos = CI.split("\npermissions:")[0]
    assert "\n  workflow_dispatch:\n" in gatilhos


def test_o_postgres_do_job_local_so_atende_por_socket():
    # O serviço bloqueia localhost e rede local (IPAddressDeny): o job não alcança o
    # Postgres de desenvolvimento, e o dele não abre porta.
    assert "listen_addresses=''" in LOCAL
    assert "127.0.0.1" not in LOCAL
    assert "DATABASE_URL=postgresql://pethub_ci@$(" in LOCAL


def test_o_servico_do_runner_nao_alcanca_a_rede_local():
    script = (RAIZ / "scripts" / "runner-local.sh").read_text(encoding="utf-8")
    assert "IPAddressDeny=localhost link-local multicast 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16" in script
    # Só o DNS do WSL passa.
    assert "IPAddressAllow=$DNS/32" in script


def test_o_servico_do_runner_esconde_o_windows_e_enxerga_o_dns():
    script = (RAIZ / "scripts" / "runner-local.sh").read_text(encoding="utf-8")
    assert "\nTemporaryFileSystem=/mnt:ro\n$RESOLV_VISIVEL\n" in script
    # O único bind é o arquivo do DNS, só leitura.
    assert script.count("BindReadOnlyPaths=") == 1
    assert "BindReadOnlyPaths=$RESOLV\"" in script
    assert "BindPaths=" not in script


def test_os_dois_jobs_rodam_o_ruff_e_a_suite_inteira():
    for job in (HOSPEDADO, LOCAL):
        assert "- run: ruff check .\n" in job
        assert "- run: pytest\n" in job


def test_merge_novo_na_main_cancela_o_ci_do_merge_anterior():
    # O verde de um commit já superado faz o Render publicar o mais recente da `main`,
    # ainda sem teste (docs/arch/hospedagem.md §13.7). Fora da `main`, o grupo é único
    # por rodada: nada é cancelado.
    assert (
        "\nconcurrency:\n"
        "  group: ci-${{ github.ref == 'refs/heads/main' && 'main' || github.run_id }}\n"
        "  cancel-in-progress: true\n"
    ) in HOSPEDADO
