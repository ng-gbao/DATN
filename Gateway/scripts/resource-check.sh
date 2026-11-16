#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
export PYTHONPYCACHEPREFIX="$PWD/.local/cache/python"
export PYTHONPATH="$PWD/src:$PWD"
exec 9>.local/runtime/tests.lock
flock -n 9 || { echo 'Another suite/resource check is running'; exit 1; }
systemctl --user stop simugw-processing
trap 'systemctl --user start simugw-local simugw-server simugw-processing' EXIT
systemctl --user start simugw-local simugw-server
.venv/bin/python scripts/resource-check.py "$@"
