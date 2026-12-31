#!/usr/bin/env bash
set -euo pipefail

# With arguments, run them instead of the server (e.g. `docker compose run bears chown ...`,
# the fix the startup check prints).
if [ $# -gt 0 ]; then
    exec "$@"
fi

# Before migrations touch bears.db: exit naming what to set if a required setting is missing or
# a removed one is set, or with a one-line fix if any folder isn't writable as this uid (e.g.
# after changing its `user:` on an existing install), or naming the mount to add if a music
# folder isn't mounted from the host. `bears` is an installed package in the image (`uv sync`),
# so no PYTHONPATH or --app-dir is needed.
python -m bears.startup_check --require-mounts
# Migrations: refuses a database a newer Bears wrote, and backs up bears.db before migrating it
# (/app/state/backups, newest 3 kept).
python -m bears.upgrade
# On every interface, at BEARS_PORT (4545 by default).
exec python -m bears.serve
