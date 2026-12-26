#!/usr/bin/env bash
# All that has to pass before publishing. Needs uv, Node 22 or later and PostgreSQL.
#
# TEST_DATABASE_URL  uses that database, which the tests empty, instead of a temporary server
# BROWSER_CHANNEL    uses an installed browser, such as chrome, instead of downloading Chromium
set -euo pipefail
cd "$(dirname "$0")/backend"

step() {
  printf '\n== %s\n' "$*"
  "$@"
}

# A server of its own in a temporary folder. It listens on no port, so it cannot meet another one
start_postgres() {
  local bin
  bin=$(command -v pg_ctl || ls /usr/lib/postgresql/*/bin/pg_ctl 2>/dev/null | tail -1)
  if [ -z "$bin" ]; then
    echo "Falta PostgreSQL. Instálalo o pon una base desechable en TEST_DATABASE_URL." >&2
    exit 1
  fi
  bin=$(dirname "$bin")
  folder=$(mktemp -d /tmp/rag-check.XXXXXX)
  trap '"$bin/pg_ctl" -D "$folder/db" -m immediate stop >/dev/null || true; rm -rf "$folder"' EXIT
  "$bin/initdb" -D "$folder/db" -U postgres -A trust -E UTF8 >/dev/null
  "$bin/pg_ctl" -D "$folder/db" -l "$folder/log" -o "-c listen_addresses= -k $folder" -w start >/dev/null
  export TEST_DATABASE_URL="postgresql://postgres@/postgres?host=$folder"
}

step uv sync --locked --group e2e
export UV_NO_SYNC=1
step uv run ruff check .
step uv run ruff format --check .
step uv run mypy
step node --test ../frontend/tests/*.test.js
(unset TEST_DATABASE_URL; step uv run pytest -q --ignore tests/e2e)
[ -n "${BROWSER_CHANNEL:-}" ] || step uv run playwright install chromium
(unset TEST_DATABASE_URL; step uv run pytest -q --no-cov tests/e2e)
step uv run python -m evals search --min-mrr 0.85
[ -n "${TEST_DATABASE_URL:-}" ] || start_postgres
step uv run pytest -q --no-cov --ignore tests/e2e

printf '\nTodo pasa.\n'
