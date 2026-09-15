"""§4.1 do orquestracao-e-modelos.md — o grep de segredo roda no diff em
STAGE (`git diff --cached -U0`), nunca no working tree inteiro. Estes testes
alimentam o script por stdin com um diff fabricado, sem precisar de um repo
git de verdade — o script não chama `git` sozinho, só lê o que chega."""

import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / ".githooks" / "grep-segredo.py"


def rodar(diff_texto):
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        input=diff_texto,
        capture_output=True,
        text=True,
    )


def diff_de_uma_linha(caminho, conteudo, arquivo_novo=False):
    cabecalho_antigo = "/dev/null" if arquivo_novo else f"a/{caminho}"
    linhas = [f"diff --git a/{caminho} b/{caminho}"]
    if arquivo_novo:
        linhas += ["new file mode 100644", "index 0000000..e69de29"]
    linhas += [f"--- {cabecalho_antigo}", f"+++ b/{caminho}", "@@ -0,0 +1,1 @@", f"+{conteudo}"]
    return "\n".join(linhas) + "\n"


def test_token_github_bloqueia():
    diff = diff_de_uma_linha("config/settings.py", 'GITHUB_TOKEN = "ghp_1234567890abcdef1234567890ABCD"')  # pragma: allowlist secret
    assert rodar(diff).returncode == 1


def test_chave_aws_bloqueia():
    diff = diff_de_uma_linha("config/settings.py", 'AWS_ACCESS_KEY_ID = "AKIAABCDEFGHIJKLMNOP"')  # pragma: allowlist secret
    assert rodar(diff).returncode == 1


def test_chave_de_gateway_bloqueia():
    diff = diff_de_uma_linha("financeiro/services.py", 'ASAAS_API_KEY = "sk_live_abcdefghij1234567890"')  # pragma: allowlist secret
    assert rodar(diff).returncode == 1


def test_connection_string_com_senha_bloqueia():
    diff = diff_de_uma_linha("config/settings.py", 'DATABASE_URL = "postgres://usuario:senha123@localhost:5432/pet_hub"')  # pragma: allowlist secret
    assert rodar(diff).returncode == 1


def test_secret_key_via_os_environ_passa():
    diff = diff_de_uma_linha("config/settings.py", 'SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]')
    assert rodar(diff).returncode == 0


def test_diff_limpo_passa():
    diff = diff_de_uma_linha("catalogo/models.py", "    ativo = models.BooleanField(default=True)")
    assert rodar(diff).returncode == 0


def test_pragma_allowlist_secret_ignora_a_linha():
    diff = diff_de_uma_linha(
        "tests/fixtures.py",
        'AWS_ACCESS_KEY_ID = "AKIAABCDEFGHIJKLMNOP"  # pragma: allowlist secret',
    )
    assert rodar(diff).returncode == 0


def test_arquivo_env_novo_em_stage_bloqueia():
    diff = diff_de_uma_linha(".env", "DEBUG=True", arquivo_novo=True)
    assert rodar(diff).returncode == 1


def test_env_example_em_stage_passa():
    diff = diff_de_uma_linha(".env.example", "DJANGO_SECRET_KEY=")  # pragma: allowlist secret
    assert rodar(diff).returncode == 0


def test_saida_de_erro_nao_contem_o_valor_do_segredo():
    segredo = "ghp_supersecretsegredoquenaopodevazar1234"  # pragma: allowlist secret
    diff = diff_de_uma_linha("config/settings.py", f'GITHUB_TOKEN = "{segredo}"')  # pragma: allowlist secret

    resultado = rodar(diff)

    assert resultado.returncode == 1
    assert segredo not in resultado.stdout
    assert segredo not in resultado.stderr


@pytest.mark.skipif(sys.platform == "win32", reason="bit de execução não existe no Windows")
def test_script_fica_executavel():
    modo = SCRIPT.stat().st_mode
    assert modo & 0o111, "grep-segredo.py precisa do chmod +x — hook sem +x não roda e não reclama"
