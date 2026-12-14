#!/bin/sh
# Local concept verification. No Git operations; pnpm only.
# TABLEROS_PYTHON must point to the prepared tableros-web Python interpreter.
set -eu

RAIZ_WEB=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
TABLEROS_PYTHON=${TABLEROS_PYTHON:-python}

command -v pnpm >/dev/null
"$TABLEROS_PYTHON" -c 'import pytest, ruff, argon2, sqlalchemy'

cd "$RAIZ_WEB/frontend"
pnpm install --frozen-lockfile --ignore-scripts
pnpm test
pnpm build

cd "$RAIZ_WEB/api"
"$TABLEROS_PYTHON" -m ruff check .
"$TABLEROS_PYTHON" verificar_local.py "$@"
