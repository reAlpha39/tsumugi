#!/usr/bin/env bash
# The macOS and Linux counterpart of start.bat: creates the virtualenv, installs the backend requirements,
# builds the frontend if it is stale and starts the server. The game tools are Windows only, so Install,
# Uninstall, Launch, dump and extract do not work here; everything else does.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d backend/.venv ]; then
    if ! python3 -c "import sys; sys.exit(sys.version_info < (3, 12))"; then
        echo "Python 3.12 or newer is required." >&2
        exit 1
    fi
    python3 -m venv backend/.venv
fi

PY=backend/.venv/bin/python

"$PY" -m pip install -r backend/requirements.txt

# frontend_stale.py exits 1 when frontend/dist is missing or older than its sources.
if ! "$PY" backend/frontend_stale.py frontend; then
    (cd frontend && npm ci && npm run build)
fi

exec "$PY" backend/main.py "$@"
