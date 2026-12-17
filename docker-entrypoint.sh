#!/usr/bin/env bash
set -euo pipefail

# With arguments, run them instead of the server (e.g. `docker compose run bears chown ...`,
# the fix the startup check prints).
if [ $# -gt 0 ]; then
    exec "$@"
fi

# Before migrations touch bears.db: exit with a one-line fix if any folder isn't writable as
# this uid (e.g. after changing PUID on an existing install).
PYTHONPATH=backend python -m bears.startup_check
alembic upgrade head
exec uvicorn bears.main:app --app-dir backend --host 0.0.0.0 --port 8000
