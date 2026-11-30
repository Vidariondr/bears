#!/usr/bin/env bash
set -euo pipefail

alembic upgrade head
exec uvicorn bears.main:app --app-dir backend --host 0.0.0.0 --port 8000
