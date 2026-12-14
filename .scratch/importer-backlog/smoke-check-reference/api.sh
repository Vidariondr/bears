#!/usr/bin/env bash
# usage: api.sh <run-name>  -- (re)start the 8107 API on a fresh copy of run-04-snap
S=/tmp/claude-1000/-home-user-Documents-bears/e4a43fea-b5cd-43f9-965c-db683c456687/scratchpad
W=/home/user/Documents/bears/.claude/worktrees/agent-af86c5a349cbb5d27
pkill -f "uvicorn bears.main:app --app-dir backend --port 810[7]"
sleep 1
R=$S/$1; chmod -R u+rwX "$R" 2>/dev/null; rm -rf "$R"; cp -a $S/run-04-snap "$R"; rm -f "$R"/*.log "$R"/bears.db; chmod 000 "$R/import/Locked - Unreadable.mp3"
cd $W
BEARS_IMPORT_DIR=$R/import BEARS_LIBRARY_DIR=$R/library BEARS_DB_PATH=$R/bears.db setsid nohup nix develop . -c bash -c 'uv run alembic upgrade head && uv run uvicorn bears.main:app --app-dir backend --port 8107' > $R/api.log 2>&1 < /dev/null &
for i in $(seq 40); do curl -sf localhost:8107/api/importer/pending >/dev/null && break; sleep 1; done
echo started $R
