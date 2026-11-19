#!/bin/sh
# T-061 · fila sem supervisão — casca do scripts/rodar_fila.py.
# Uso, de dentro do repositório:  scripts/rodar-fila.sh [-n N] [--seco]
# Documentação: claude/ambiente-desenvolvimento.md, "Fila sem supervisão".
# Python só stdlib e o `gh` já autenticado — nenhuma dependência nova.
set -e
AQUI=$(cd "$(dirname "$0")" && pwd)
cd "$(git rev-parse --show-toplevel)"
exec python3 "$AQUI/rodar_fila.py" "$@"
