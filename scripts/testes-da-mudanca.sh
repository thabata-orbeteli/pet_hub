#!/bin/sh
# Os testes da mudança — a sessão roda ESTE comando, não o pytest direto (20/11/2026).
#
# Quem decide é o diff (scripts/so_documento.py), não a sessão: se a branch inteira, mais o
# que ainda não foi commitado, é só `.md` em docs/ ou claude/, a suíte é pulada e rodam as
# verificações de documento (a leitura da docs/fila.md). Qualquer outro arquivo — ou não dar
# para ler o diff — roda a suíte completa, com os testes `lento`.
#
# O CI roda a suíte completa em todo PR, sempre, e o portão do merge exige o CI verde.
# claude/orquestracao-e-modelos.md §10.1.1.
set -e
cd "$(git rev-parse --show-toplevel)"

if [ -x .venv/bin/python ]; then PY=.venv/bin/python; else PY=python3; fi

CRITERIO=0
"$PY" scripts/so_documento.py --mudanca || CRITERIO=$?
if [ "$CRITERIO" -eq 0 ]; then
    echo "testes-da-mudanca: só documento (.md em docs/ ou claude/) — suíte pulada;" \
         "o CI roda a suíte completa."
    exec "$PY" scripts/fila.py --conferir docs/fila.md
fi

if [ -x .venv/bin/pytest ]; then PYTEST=.venv/bin/pytest; else PYTEST=pytest; fi
if [ "$CRITERIO" -eq 1 ]; then
    echo "testes-da-mudanca: mudança fora de documento — suíte completa."
else
    echo "testes-da-mudanca: não deu para ler o diff — suíte completa, na dúvida."
fi
# Saída curta (04/12/2026): ela entra no contexto da sessão. O CI segue com a saída inteira.
exec "$PYTEST" -q --tb=short --no-header "$@"
