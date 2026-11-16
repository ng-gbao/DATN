#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONPYCACHEPREFIX="$PWD/.local/cache/python"
export UV_CACHE_DIR="$PWD/.local/cache/uv"
set -a
source .local/runtime/gateway.env
set +a
export PYTHONPATH="$PWD/src"
exec .venv/bin/python -m gateway "$@"
