"""`scripts/preparar-nuvem.sh` — a VM da sessão na nuvem clona o repositório limpo, e o
script a deixa pronta para os testes da mudança e o pre-commit.

Roda o script de verdade num repositório temporário, com `docker` e o `.venv` falsos (só
registram a chamada): o caminho do Docker. O do apt não roda aqui — instala pacote.
`claude/ambiente-desenvolvimento.md`, *"Sessões na nuvem"*.
"""

import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from tests.apoio_fila import ENV_SEM_GIT

RAIZ = Path(__file__).resolve().parent.parent
SCRIPT = RAIZ / "scripts" / "preparar-nuvem.sh"

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="o script é sh")


def _executavel(caminho, texto):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(texto, encoding="utf-8")
    caminho.chmod(caminho.stat().st_mode | stat.S_IXUSR)


def _chaves(texto):
    return [
        linha.split("=", 1)[0]
        for linha in texto.splitlines()
        if linha.strip() and not linha.lstrip().startswith("#")
    ]


def _valores(texto):
    return dict(linha.split("=", 1) for linha in texto.splitlines() if "=" in linha)


@pytest.fixture
def vm(tmp_path):
    """Um clone "limpo": git sem hooksPath, sem .env; `.venv` e `docker` falsos."""
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    shutil.copy(SCRIPT, repo / "scripts" / SCRIPT.name)
    subprocess.run(["git", "init", "-q"], cwd=repo, env=ENV_SEM_GIT, check=True)

    chamadas = tmp_path / "chamadas.log"
    registra = f'#!/bin/sh\necho "$(basename "$0") $*" >> "{chamadas}"\n'
    _executavel(repo / ".venv" / "bin" / "python", registra)
    _executavel(repo / ".venv" / "bin" / "pytest", registra)
    bin_falso = tmp_path / "bin"
    for comando in ("docker", "sudo", "apt-get", "pg_isready", "runuser", "service"):
        _executavel(bin_falso / comando, registra)
    # `id -u` falso: o resultado do teste não pode depender de quem roda a suíte. Sem
    # isso, como `root` (a VM da nuvem) o script segue o ramo sem `sudo` e chama o
    # `runuser` de verdade — mexe no Postgres real. Padrão 1000; `UID_FALSO=0` é o root.
    _executavel(
        bin_falso / "id",
        '#!/bin/sh\nif [ "$1" = "-u" ]; then echo "${UID_FALSO:-1000}"; else exec /usr/bin/id "$@"; fi\n',
    )

    # Sem DATABASE_URL (o CI define uma) e fora da nuvem, salvo quando o teste pede.
    env = {
        k: v for k, v in ENV_SEM_GIT.items()
        if k not in ("DATABASE_URL", "CLAUDE_CODE_REMOTE")
    } | {"PATH": f"{bin_falso}{os.pathsep}{os.environ['PATH']}"}

    def rodar(**extra):
        return subprocess.run(
            ["sh", "scripts/preparar-nuvem.sh"], cwd=repo, env=env | extra,
            capture_output=True, text=True,
        )

    return repo, chamadas, rodar


def _docker_parado(repo, chamadas):
    """O `docker` existe mas o daemon não responde (o Docker Desktop fechado)."""
    _executavel(
        repo.parent / "bin" / "docker",
        f'#!/bin/sh\necho "docker $*" >> "{chamadas}"\nexit 1\n',
    )


def test_gera_o_env_de_dev_com_as_chaves_do_env_example(vm):
    repo, _, rodar = vm

    saida = rodar()

    assert saida.returncode == 0, saida.stderr
    env = repo / ".env"
    texto = env.read_text(encoding="utf-8")
    exemplo = (RAIZ / ".env.example").read_text(encoding="utf-8")
    assert sorted(_chaves(texto)) == sorted(_chaves(exemplo))
    assert stat.S_IMODE(env.stat().st_mode) == 0o600
    valores = _valores(texto)
    assert len(valores["POSTGRES_PASSWORD"]) >= 32
    assert len(valores["DJANGO_SECRET_KEY"]) >= 50
    assert valores["DJANGO_DEBUG"] == "True"
    assert valores["PETHUB_AMBIENTE"] == "desenvolvimento"
    assert valores["SEED_DEMO_BANCO"] == ""  # o seed_demo recusa qualquer banco
    assert valores["EMAIL_HOST_PASSWORD"] == ""  # T-080: e-mail no console, nada sai da sessão
    # nada do .env sai no terminal
    assert valores["POSTGRES_PASSWORD"] not in saida.stdout + saida.stderr
    assert valores["DJANGO_SECRET_KEY"] not in saida.stdout + saida.stderr


def test_senha_e_chave_mudam_a_cada_vm(vm):
    repo, _, rodar = vm
    rodar()
    primeira = _valores((repo / ".env").read_text(encoding="utf-8"))
    (repo / ".env").unlink()

    rodar()
    segunda = _valores((repo / ".env").read_text(encoding="utf-8"))

    assert primeira["POSTGRES_PASSWORD"] != segunda["POSTGRES_PASSWORD"]
    assert primeira["DJANGO_SECRET_KEY"] != segunda["DJANGO_SECRET_KEY"]


def test_idempotente_e_nunca_sobrescreve_o_env(vm):
    repo, _, rodar = vm
    assert rodar().returncode == 0
    gerado = (repo / ".env").read_bytes()

    segunda = rodar()

    assert segunda.returncode == 0, segunda.stderr
    assert (repo / ".env").read_bytes() == gerado
    assert ".env já existe" in segunda.stdout


def test_env_que_ja_existia_fica_como_estava(vm):
    repo, _, rodar = vm
    antes = "POSTGRES_USER=outro\nDATABASE_URL=postgresql://outro@localhost/pethub\n"
    (repo / ".env").write_text(antes, encoding="utf-8")

    saida = rodar()

    assert saida.returncode == 0, saida.stderr
    assert (repo / ".env").read_text(encoding="utf-8") == antes


def test_liga_os_hooks_sobe_o_postgres_no_docker_e_termina_no_check(vm):
    repo, chamadas, rodar = vm

    saida = rodar()

    assert saida.returncode == 0, saida.stderr
    hooks = subprocess.run(
        ["git", "config", "core.hooksPath"], cwd=repo, env=ENV_SEM_GIT,
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    assert hooks == ".githooks"
    linhas = chamadas.read_text(encoding="utf-8").splitlines()
    assert "docker compose up -d db" in linhas
    assert "docker compose exec -T db pg_isready -U pethub -d pethub" in linhas
    assert linhas[-1] == "python manage.py check"
    # o .venv existia (o pytest é o marcador): nada de pip
    assert not any("pip" in linha for linha in linhas)


def test_o_env_gerado_sobe_o_settings_de_verdade(vm):
    """O `settings.py` só lê o `.env` (load_dotenv): com as variáveis geradas, e
    nenhuma outra, ele sobe em desenvolvimento apontando para o Postgres do compose."""
    repo, _, rodar = vm
    rodar()
    gerado = _valores((repo / ".env").read_text(encoding="utf-8"))
    limpo = {
        k: v for k, v in os.environ.items()
        if k not in gerado and not k.startswith(("DJANGO_", "PETHUB_"))
    }
    codigo = (
        "import django; from django.conf import settings; django.setup(); "
        "db = settings.DATABASES['default']; "
        "print(settings.DEBUG, settings.AMBIENTE, db['NAME'], db['USER'], db['HOST'], "
        "db['PORT'], repr(settings.SEED_DEMO_BANCO))"
    )

    saida = subprocess.run(
        [sys.executable, "-c", codigo], cwd=RAIZ, capture_output=True, text=True,
        env=limpo | gerado | {"DJANGO_SETTINGS_MODULE": "config.settings"},
    )

    assert saida.returncode == 0, saida.stderr
    assert saida.stdout.split() == [
        "True", "desenvolvimento", "pethub", "pethub", "localhost", "5432", "''",
    ]


# --- o que faz o script parar -----------------------------------------------------------


def _chamou(chamadas, comando):
    if not chamadas.exists():
        return False
    return any(linha.split()[0] == comando for linha in chamadas.read_text().splitlines())


def test_database_url_no_ambiente_para_antes_de_tudo(vm):
    """Venceria a do `.env` (o `load_dotenv` não sobrescreve), e o `makemigrations` e o
    pytest iriam contra esse banco."""
    repo, chamadas, rodar = vm

    saida = rodar(DATABASE_URL="postgresql://u@banco.exemplo.invalid/pethub")

    assert saida.returncode != 0
    assert "DATABASE_URL está no ambiente" in saida.stderr
    assert not (repo / ".env").exists()
    assert not _chamou(chamadas, "docker")


@pytest.mark.parametrize("url", [
    "postgresql://pethub@ep-exemplo.sa-east-1.aws.neon.tech/pethub",
    "postgresql://pethub@10.0.0.5:5432/pethub",
    "",
])
def test_env_que_nao_aponta_para_localhost_para(vm, url):
    repo, chamadas, rodar = vm
    (repo / ".env").write_text(f"DATABASE_URL={url}\n", encoding="utf-8")

    saida = rodar()

    assert saida.returncode != 0
    assert "não aponta para localhost" in saida.stderr
    assert not _chamou(chamadas, "docker")


@pytest.mark.parametrize("url", [
    "postgresql://pethub@localhost:5432/pethub",
    "postgresql://pethub@127.0.0.1/pethub",
])
def test_env_local_passa(vm, url):
    """O controle do teste acima."""
    repo, chamadas, rodar = vm
    (repo / ".env").write_text(f"DATABASE_URL={url}\n", encoding="utf-8")

    saida = rodar()

    assert saida.returncode == 0, saida.stderr
    assert _chamou(chamadas, "docker")


def test_sem_docker_fora_da_nuvem_nao_instala_pelo_apt(vm):
    repo, chamadas, rodar = vm
    _docker_parado(repo, chamadas)

    saida = rodar()

    assert saida.returncode != 0
    assert "suba o Docker" in saida.stderr
    assert not _chamou(chamadas, "sudo")
    assert not _chamou(chamadas, "apt-get")


def test_sem_docker_na_nuvem_vai_para_o_apt(vm):
    """O controle do teste acima: com `CLAUDE_CODE_REMOTE=true` o caminho do apt roda
    (`sudo`, `apt-get` e `pg_isready` falsos só registram), sempre com `sudo -n`."""
    repo, chamadas, rodar = vm
    _docker_parado(repo, chamadas)

    saida = rodar(CLAUDE_CODE_REMOTE="true")

    assert saida.returncode == 0, saida.stderr
    sudos = [linha for linha in chamadas.read_text().splitlines() if linha.startswith("sudo ")]
    assert sudos and all(linha.startswith("sudo -n ") for linha in sudos)
    assert any("-u postgres psql" in linha for linha in sudos)
    # a senha vai por -v do psql, nunca para o terminal
    senha = _valores((repo / ".env").read_text(encoding="utf-8"))["POSTGRES_PASSWORD"]
    assert senha not in saida.stdout + saida.stderr


def test_sem_docker_na_nuvem_como_root_vai_para_o_apt_sem_sudo(vm):
    """O outro ramo do script: como `root` não há `sudo`, o psql vai por `runuser`."""
    repo, chamadas, rodar = vm
    _docker_parado(repo, chamadas)

    saida = rodar(CLAUDE_CODE_REMOTE="true", UID_FALSO="0")

    assert saida.returncode == 0, saida.stderr
    linhas = chamadas.read_text().splitlines()
    assert not any(linha.startswith("sudo ") for linha in linhas)
    assert any(linha.startswith("service postgresql start") for linha in linhas)
    assert any(linha.startswith("runuser -u postgres -- psql") for linha in linhas)
