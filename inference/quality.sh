#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/env.sh"
test -x "$VIRTUAL_ENV/bin/python"
exec python -u inference/quality_batch.py "$@"
