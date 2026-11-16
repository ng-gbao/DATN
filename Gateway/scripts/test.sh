#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
export PYTHONPYCACHEPREFIX="$PWD/.local/cache/python"
export UV_CACHE_DIR="$PWD/.local/cache/uv"
mkdir -p .local/test-runs .local/reports
# Own only simugw services; never stop unrelated brokers.
exec 9>.local/runtime/tests.lock
flock -n 9 || { echo "Another suite is running"; exit 1; }
systemctl --user stop simugw-processing
trap 'systemctl --user start simugw-server simugw-processing' EXIT
systemctl --user start simugw-local simugw-server
sleep 1
status=0
.venv/bin/python -m pytest -q --basetemp=".local/test-runs/$(date -u +%Y%m%dT%H%M%S)-$$" --tb=short --junitxml=.local/reports/all-tests.xml 2>&1 | tee .local/reports/all-tests.log || status=$?
journalctl --user -u simugw-local -u simugw-server -u simugw-processing --no-pager > .local/reports/services.log
.venv/bin/python -m pip check > .local/reports/pip-check.txt
.venv/bin/python scripts/report.py
exit "$status"
