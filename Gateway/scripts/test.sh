#!/usr/bin/env bash
# Portable suite: synthetic brokers/state only. Never controls installed services.
set -euo pipefail
cd "$(dirname "$0")/.."
exec .venv/bin/python scripts/ci-test.py "$@"
