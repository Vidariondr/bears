#!/usr/bin/env bash
set -euo pipefail

# Before migrations touch bears.db: exit with a one-line fix if any folder isn't writable as
# this uid (e.g. after changing PUID on an existing install).
PYTHONPATH=backend python -m bears.startup_check
alembic upgrade head
exec uvicorn bears.main:app --app-dir backend --host 0.0.0.0 --port 8000
