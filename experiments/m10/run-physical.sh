#!/usr/bin/env bash
set -euo pipefail
mode=$1
run=$2
evidence=$3
seed=$4
trace=$5
scenario=$6
[[ "$mode" == m0 || "$mode" == m1 ]]
[[ "$trace" == on || "$trace" == off ]]
[[ "$scenario" == normal || "$scenario" == outage ]]
root=/tmp/datn-$run-vm
remote=${M10_PI_SSH:-hikari@lumina.local}
ssh_pi=(ssh -i "${M10_SSH_KEY:-$HOME/.ssh/datn_deploy_ed25519}"
        -o "HostKeyAlias=${M10_HOST_KEY_ALIAS:-192.168.1.240}" -o StrictHostKeyChecking=yes
        -o BatchMode=yes "$remote")
mkdir -p "$evidence"
tr=()
if [[ "$trace" == off ]]; then tr+=(--no-trace); fi
python3 experiments/m10/provision.py "$root" "$run" "$mode" "${M10_SERVER_IP:-192.168.1.165}" "${tr[@]}"
compose=(docker compose --env-file "$root/compose.env" -p "datn-$run" -f experiments/m10/compose.yaml)
cleanup() {
    "${ssh_pi[@]}" "sudo -n systemctl stop 'datn-$run' 2>/dev/null || true" || true
    "${compose[@]}" stop || true
}
trap cleanup EXIT
"${compose[@]}" up -d >"$evidence/compose-start.log" 2>&1
ready=false
for _ in {1..30}; do
    if "${compose[@]}" exec -T influx influx ping >/dev/null 2>&1 &&
       "${compose[@]}" exec -T consumer python -m server.status 2>/dev/null |
       python3 -c 'import json,sys; sys.exit(not json.load(sys.stdin)["mqtt_ready"])' 2>/dev/null; then
        ready=true
        break
    fi
    sleep 1
done
[[ "$ready" == true ]]
experiments/m10/pi-stage.sh "$root" "$remote"
target=/tmp/datn-$run
number=0
if [[ "$trace" == on ]]; then number=1; fi
"${ssh_pi[@]}" "sudo -n systemd-run --unit=datn-$run --uid=hikari --property=MemoryMax=80M --property=RuntimeMaxSec=150 --working-directory='$target' /bin/bash '$target/pi-run.sh' '$mode' '$run' '$number'" >"$evidence/pi-start.txt" 2>&1
sleep 2
"${ssh_pi[@]}" "cd '$target'; set -a; . ./credentials.env; set +a; PYTHONPATH=src /opt/simugw/.venv/bin/python -B acl-probe.py" >"$evidence/acl-probe.txt"
test_mode=$mode
if [[ "$scenario" == normal ]]; then test_mode=normal; fi
experiments/m10/qualify.sh "$root" "$evidence" "$test_mode" "$seed" >"$evidence/qualification.log" 2>&1
trap - EXIT
