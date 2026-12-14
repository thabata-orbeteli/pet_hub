#!/bin/sh
# Deixa a VM de uma sessão na nuvem (claude.ai/code) pronta para os testes da mudança e
# para o pre-commit. A VM clona o repositório limpo: sem .env, sem .venv, sem
# core.hooksPath, sem Postgres e sem nenhum segredo.
#
# Idempotente: rodar de novo não refaz o que já está pronto e nunca sobrescreve um .env.
# O .env que ele gera é só de desenvolvimento, com senha e chave aleatórias e descartáveis.
# claude/ambiente-desenvolvimento.md, "Sessões na nuvem".
set -eu
cd "$(git rev-parse --show-toplevel)"

passo() { echo "preparar-nuvem: $*"; }
falha() { echo "preparar-nuvem: $*" >&2; exit 1; }

# Banco só local. Uma DATABASE_URL no ambiente venceria a do .env (o load_dotenv não
# sobrescreve), e o makemigrations e o pytest iriam contra ela sem pedir nada.
if [ -n "${DATABASE_URL:-}" ]; then
    falha "DATABASE_URL está no ambiente — tire-a do ambiente da nuvem; o banco vem do .env."
fi

# 1. Os hooks versionados (pre-commit, pre-push) — config local do clone.
git config core.hooksPath .githooks
passo "core.hooksPath = .githooks"

# 2. O .venv. O marcador é o pytest, não o python: venv criado e pip que falhou no meio
# é retomado na próxima rodada.
if [ ! -x .venv/bin/pytest ]; then
    [ -x .venv/bin/python ] || python3 -m venv .venv
    .venv/bin/pip install -q -r requirements-dev.txt
    passo ".venv com requirements-dev.txt"
else
    passo ".venv já existe"
fi

# 3. O .env de desenvolvimento, só quando não existe. As chaves são as do .env.example.
if [ ! -e .env ]; then
    SENHA=$(python3 -c 'import secrets; print(secrets.token_hex(16))')
    CHAVE=$(python3 -c 'import secrets; print(secrets.token_urlsafe(50))')
    (
        umask 077
        set -C  # noclobber: nunca escreve por cima de nada, nem por um symlink
        {
            echo "POSTGRES_DB=pethub"
            echo "POSTGRES_USER=pethub"
            echo "POSTGRES_PASSWORD=$SENHA"
            echo "POSTGRES_PORT=5432"
            echo "DATABASE_URL=postgresql://pethub:$SENHA@localhost:5432/pethub"  # pragma: allowlist secret
            echo "DJANGO_SECRET_KEY=$CHAVE"
            echo "DJANGO_DEBUG=True"
            echo "PETHUB_AMBIENTE=desenvolvimento"
            # Vazio: o seed_demo recusa qualquer banco. A sessão na nuvem não semeia nada.
            echo "SEED_DEMO_BANCO="
            echo "DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1"
            echo "DJANGO_CSRF_TRUSTED_ORIGINS="
            echo "SENTRY_DSN="
            # T-080 — sem a chave do Resend o e-mail sai no console: a sessão não manda nada.
            echo "EMAIL_HOST_PASSWORD="  # pragma: allowlist secret — vazio: e-mail no console
            echo "DEFAULT_FROM_EMAIL="
            echo "EMAIL_PORT=587"
            echo "EQUIPE_WHATSAPP="  # T-072: vazio, a tela diz só "Fale com a equipe"
            echo "EQUIPE_EMAIL="
        } > .env
    )
    unset SENHA CHAVE
    passo ".env de desenvolvimento criado (valores descartáveis)"
else
    passo ".env já existe — não mexi"
fi

# Lê uma variável do .env sem imprimir nada; ausente ou vazia, vale o padrão (o mesmo do
# docker-compose.yml).
do_env() {
    v=$(sed -n "s/^$1=//p" .env | tail -n 1)
    echo "${v:-$2}"
}
BANCO=$(do_env POSTGRES_DB pethub)
USUARIO=$(do_env POSTGRES_USER pethub)

# O DATABASE_URL do .env também tem de ser local: um .env que aponta para o Neon não serve
# de banco de teste. A URL vai pelo ambiente do python, não pela linha de comando.
HOST=$(PREPARAR_URL=$(do_env DATABASE_URL "") python3 -c \
    'import os, urllib.parse; print(urllib.parse.urlsplit(os.environ["PREPARAR_URL"]).hostname or "")')
case "$HOST" in
    localhost | 127.0.0.1 | ::1) ;;
    *) falha "o DATABASE_URL do .env não aponta para localhost — este script só prepara banco local." ;;
esac

esperar() {  # esperar <descrição> <comando…> — até 60 s
    descricao=$1
    shift
    i=0
    until "$@" > /dev/null 2>&1; do
        i=$((i + 1))
        if [ "$i" -ge 60 ]; then
            echo "preparar-nuvem: $descricao não respondeu em 60 s" >&2
            exit 1
        fi
        sleep 1
    done
}

# 4. O Postgres: o container do docker-compose.yml quando há Docker; senão, o do apt, com o
# mesmo usuário e o mesmo banco.
if command -v docker > /dev/null 2>&1 && docker info > /dev/null 2>&1; then
    docker compose up -d db
    esperar "o Postgres do container" \
        docker compose exec -T db pg_isready -U "$USUARIO" -d "$BANCO"
    passo "Postgres no Docker aceitando conexão"
else
    # Instalar Postgres pelo apt (com sudo) só na VM da nuvem — o Claude Code na nuvem
    # define CLAUDE_CODE_REMOTE=true. Na sua máquina, sem Docker de pé, o script para.
    if [ "${CLAUDE_CODE_REMOTE:-}" != "true" ]; then
        falha "o Docker não respondeu. Fora da nuvem eu não instalo Postgres pelo apt:" \
              "suba o Docker (Docker Desktop) e rode de novo."
    fi
    # sudo -n: sem senha liberada, falha na hora em vez de esperar uma resposta.
    if [ "$(id -u)" -eq 0 ]; then SUDO=""; else SUDO="sudo -n"; fi
    como_postgres() {
        if [ "$(id -u)" -eq 0 ]; then runuser -u postgres -- "$@"; else sudo -n -u postgres "$@"; fi
    }
    if ! command -v pg_ctlcluster > /dev/null 2>&1; then
        $SUDO apt-get update -qq
        $SUDO env DEBIAN_FRONTEND=noninteractive \
            apt-get install -y -qq postgresql postgresql-contrib
    fi
    $SUDO service postgresql start
    esperar "o Postgres do apt" pg_isready -h localhost -p 5432
    SENHA=$(do_env POSTGRES_PASSWORD "")
    if [ -z "$SENHA" ]; then
        echo "preparar-nuvem: POSTGRES_PASSWORD vazia no .env" >&2
        exit 1
    fi
    # Papel com SUPERUSER, como o POSTGRES_USER do container: o pytest cria o banco de
    # teste e a migration instala o btree_gist. Os valores vão por variável do psql (-v),
    # citados por :'x' e :"x" — nada de SQL montado no shell —, e o ALTER mantém o papel em
    # dia com o .env. A senha passa pelos argumentos do psql, visível no ps da própria VM:
    # aceito, porque é descartável e a VM é de uma sessão só.
    como_postgres psql -q -v ON_ERROR_STOP=1 \
        -v usuario="$USUARIO" -v banco="$BANCO" -v senha="$SENHA" <<'SQL'
SELECT format('CREATE ROLE %I LOGIN SUPERUSER', :'usuario')
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'usuario') \gexec
ALTER ROLE :"usuario" PASSWORD :'senha'; -- pragma: allowlist secret (variável do psql)
SELECT format('CREATE DATABASE %I OWNER %I', :'banco', :'usuario')
 WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'banco') \gexec
\c :"banco"
CREATE EXTENSION IF NOT EXISTS btree_gist;
SQL
    unset SENHA
    passo "Postgres do apt aceitando conexão (usuário e banco do .env)"
fi

# 5. O Django sobe com esse ambiente.
.venv/bin/python manage.py check
