#!/usr/bin/env bash
set -eu
source "$(dirname "$0")/env.sh"
test -x "$VIRTUAL_ENV/bin/python"
exec python -m uvicorn worker:app --host 127.0.0.1 --port 8787
