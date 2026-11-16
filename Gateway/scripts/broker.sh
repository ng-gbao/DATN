#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export LD_LIBRARY_PATH="$PWD/.tools/mosquitto/usr/lib/$(dpkg-architecture -qDEB_HOST_MULTIARCH):${LD_LIBRARY_PATH:-}"
if command -v mosquitto >/dev/null; then
    exec mosquitto -c "$PWD/.local/runtime/$1.conf"
fi
exec .tools/mosquitto/usr/sbin/mosquitto -c "$PWD/.local/runtime/$1.conf"
