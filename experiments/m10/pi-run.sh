#!/usr/bin/env bash
set -euo pipefail
mode=$1
run=$2
trace=$3
[[ "$PWD" == /tmp/datn-m10-* && "$run" =~ ^m10-[a-z0-9-]{1,48}$ && "$(cat .m10-experiment)" == "$run" ]]
export PYTHONPATH="$PWD/src"
set -a
source credentials.env
set +a
rm -f gateway.summary.json
/usr/sbin/mosquitto -c "$PWD/broker.conf" >broker.log 2>&1 &
broker=$!
child=
cleanup() {
  if [[ -n "$child" ]]; then kill -TERM "$child" 2>/dev/null || true; wait "$child" || true; fi
  kill -TERM "$broker" 2>/dev/null || true
  wait "$broker" || true
}
trap cleanup EXIT
trap 'exit 0' TERM INT
args=()
if [[ "$trace" == 1 ]]; then args+=(--trace); fi
/opt/simugw/.venv/bin/python -B -m gateway.raw_forward "$mode" --run "$run" --config runtime.toml "${args[@]}" &
child=$!
wait -n "$broker" "$child"
