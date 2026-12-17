#!/usr/bin/env bash
set -euo pipefail
action=$1
runtime=$(realpath "$2")
[[ "$runtime" == /tmp/datn-m10-* && -f "$runtime/compose.env" ]]
run=$(sed -n 's/^M10_RUN=//p' "$runtime/compose.env")
[[ "$run" =~ ^m10-[a-z0-9-]{1,48}$ && "$(cat "$runtime/pi/.m10-experiment")" == "$run" ]]
compose=(docker compose --env-file "$runtime/compose.env" -p "datn-$run" -f "$(dirname "$0")/compose.yaml")
case "$action" in
  start) "${compose[@]}" up -d ;;
  stop) "${compose[@]}" stop ;;
  status) "${compose[@]}" ps ;;
  reset)
    [[ "$runtime" == "/tmp/datn-$run-vm" && -d "$runtime/broker-data" && ! -L "$runtime/broker-data" ]]
    "${compose[@]}" down --volumes
    mv "$runtime/broker-data" "$runtime/broker-data.saved-$(date -u +%Y%m%dT%H%M%SZ)"
    mkdir -m 700 "$runtime/broker-data"
    ;;
  *) exit 2 ;;
esac
