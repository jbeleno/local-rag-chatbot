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
  pg_ctl=$(command -v pg_ctl || ls /usr/lib/postgresql/*/bin/pg_ctl 2>/dev/null | tail -1 || true)
  if [ -z "$pg_ctl" ]; then
    echo "Falta PostgreSQL. Instálalo o pon una base desechable en TEST_DATABASE_URL." >&2
    exit 1
  fi
  pg_folder=$(mktemp -d /tmp/rag-check.XXXXXX)
  trap stop_postgres EXIT
  "$pg_ctl" -D "$pg_folder/db" -s initdb -o "-U postgres -A trust -E UTF8" >/dev/null
  "$pg_ctl" -D "$pg_folder/db" -l "$pg_folder/log" -s -w -o "-c listen_addresses= -k $pg_folder" start
  export TEST_DATABASE_URL="postgresql://postgres@/postgres?host=$pg_folder"
}

stop_postgres() {
  "$pg_ctl" -D "$pg_folder/db" -m immediate -s stop || true
  rm -rf "$pg_folder"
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
