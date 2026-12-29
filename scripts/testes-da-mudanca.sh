#!/bin/sh
# Os testes da mudança — a sessão roda ESTE comando, não o pytest direto (20/11/2026).
#
# Quem decide é o diff, não a sessão: a branch inteira, mais o que ainda não foi commitado.
#   só `.md` em docs/ ou claude/ (scripts/so_documento.py)  → as verificações de documento
#   qualquer outra mudança (scripts/testes_afetados.py)     → os testes que ela afeta
#   não dá para saber, settings, dependência, conftest      → a suíte completa
#
#   scripts/testes-da-mudanca.sh --tudo             a suíte completa, com os `lento`
#   scripts/testes-da-mudanca.sh tests/test_x.py    os afetados e mais este
#
# A rede é outra: o pre-commit roda a suíte sem os `lento`, o CI roda a completa em todo PR,
# sempre, e o portão do merge exige o CI verde. claude/orquestracao-e-modelos.md §10.1.1.
set -e
cd "$(git rev-parse --show-toplevel)"

if [ -x .venv/bin/python ]; then PY=.venv/bin/python; else PY=python3; fi
if [ -x .venv/bin/pytest ]; then PYTEST=.venv/bin/pytest; else PYTEST=pytest; fi

TESTES=""
if [ "${1:-}" = "--tudo" ]; then
    shift
    echo "testes-da-mudanca: --tudo — suíte completa."
else
    CRITERIO=0
    "$PY" scripts/so_documento.py --mudanca || CRITERIO=$?
    if [ "$CRITERIO" -eq 0 ]; then
        echo "testes-da-mudanca: só documento (.md em docs/ ou claude/) — suíte pulada;" \
             "o CI roda a suíte completa."
        exec "$PY" scripts/fila.py --conferir docs/fila.md
    fi
    if [ "$CRITERIO" -ne 1 ]; then
        echo "testes-da-mudanca: não deu para ler o diff — suíte completa, na dúvida."
    elif TESTES=$("$PY" scripts/testes_afetados.py); then
        echo "testes-da-mudanca: só os testes afetados; o CI roda a suíte completa:"
        echo "$TESTES"
    else
        TESTES=""
        echo "testes-da-mudanca: suíte completa."
    fi
fi

# Sem aspas em $TESTES de propósito: um arquivo por linha, sem espaço no nome. Na suíte
# completa ele é vazio, e um argumento a mais restringiria o pytest só a ele.
# Saída curta (04/12/2026): ela entra no contexto da sessão. O CI segue com a saída inteira.
# shellcheck disable=SC2086
if [ -n "$TESTES" ]; then
    exec "$PYTEST" -q --tb=short --no-header $TESTES "$@"
fi
exec "$PYTEST" -q --tb=short --no-header
