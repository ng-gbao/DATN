#!/usr/bin/env bash
set -euo pipefail
r=$1
e=$2
mode=$3
seed=$4
run=$(cat "$r/pi/.m10-experiment")
[[ "$r" == /tmp/datn-m10-* && "$run" =~ ^m10-[a-z0-9-]{1,48}$ ]]
pi=(ssh -i ~/.ssh/datn_deploy_ed25519 -o HostKeyAlias=192.168.1.240 -o StrictHostKeyChecking=yes -o BatchMode=yes -o ConnectTimeout=5 hikari@lumina.local)
target=/tmp/datn-$run
unit=datn-$run
compose=(docker compose --env-file "$r/compose.env" -p "datn-$run" -f experiments/m10/compose.yaml)
mkdir -p "$e"
health() {
    "${pi[@]}" "cat '$target/gateway.summary.json'" |
        python3 -c 'import json,sys; d=json.load(sys.stdin); sys.exit(d["health"]["status"] != "ready")' &&
    "${compose[@]}" exec -T consumer python -m server.status |
        python3 -c 'import json,sys; d=json.load(sys.stdin); sys.exit(not d["mqtt_ready"])'
}
sample() {
    "${pi[@]}" "cd '$target'; set -- \$(cat /sys/fs/cgroup/system.slice/$unit.service/cgroup.procs); python3 resources.py . gateway.sqlite3 \"\$@\"; cat gateway.summary.json"
    pids=$("${compose[@]}" ps -q | xargs docker inspect --format '{{.State.Pid}}')
    # Host cgroups and process counters plus the isolated Inbox via its own mount.
    python3 experiments/m10/resources.py "$r" "$r/no-host-inbox" $pids
    "${compose[@]}" exec -T consumer python - /state /state/m10-inbox.sqlite3 1 < experiments/m10/resources.py
}
publish() {
    "${pi[@]}" "cd '$target'; set -a; . ./credentials.env; set +a; PYTHONPATH=src /opt/simugw/.venv/bin/python -B publish.py '$run' --seed '$1' ${trace_arg:-}"
}
guard() {
    "${pi[@]}" "cat /sys/class/thermal/thermal_zone0/temp; awk '/MemAvailable/ {print \$2}' /proc/meminfo; cat /sys/fs/cgroup/system.slice/$unit.service/memory.current; sudo -n cat /var/log/simugw/gateway.summary.json" |
        python3 -c 'import json,sys; temp,mem,group=(int(sys.stdin.readline()) for _ in range(3)); d=json.load(sys.stdin); assert temp<70000 and mem>=96*1024 and group<80*1024*1024 and d["health"]["status"]=="ready"'
}
trace_arg=
[[ $(sed -n 's/^M10_TRACE=//p' "$r/compose.env") == 0 ]] || trace_arg=--trace
health
guard
chronyc -n tracking >"$e/ubuntu-clock.txt"
"${pi[@]}" 'chronyc -n tracking' >"$e/pi-clock.txt"
sample >"$e/resource-idle.txt"
raw=$(mktemp /tmp/datn-m10-capture.XXXXXX)
chmod 600 "$raw"
"${pi[@]}" "sudo -n timeout -s INT ${M10_CAPTURE_SECONDS:-45} tcpdump -i wlan0 -U -s 96 -nn -w - 'ip and tcp and host 192.168.1.99 and host 192.168.1.165 and port 18887'" >"$raw" 2>"$e/capture.txt" &
capture=$!
trap 'kill "$capture" 2>/dev/null || true' EXIT
sleep 1
kill -0 "$capture"
publish "$seed" >"$e/offered.jsonl"
sample >"$e/resource-active.txt"
guard
if [[ "$mode" == m0 || "$mode" == m1 ]]; then
    "${compose[@]}" stop broker >"$e/outage.txt" 2>&1
    # Wait for disconnected readiness so the publisher starts inside the outage.
    for _ in {1..20}; do
        if "${pi[@]}" "grep -q '\"status\": \"degraded\"' '$target/gateway.summary.json'"; then break; fi
        sleep .2
    done
    publish "$((seed+1))" >"$e/offered-outage.jsonl"
    "${pi[@]}" "cat '$target/gateway.summary.json'" >"$e/gateway-outage.json"
    if [[ ${M10_RESTART:-0} == 1 ]]; then
        "${pi[@]}" "sudo -n systemctl stop '$unit'; cat '$target/gateway-trace.status.json'" >"$e/restart-before.json"
        "${pi[@]}" "sudo -n systemd-run --unit='$unit' --uid=hikari --property=MemoryMax=80M --property=RuntimeMaxSec=150 --working-directory='$target' /bin/bash '$target/pi-run.sh' '$mode' '$run' 1" >>"$e/outage.txt" 2>&1
    fi
    "${compose[@]}" start broker >>"$e/outage.txt" 2>&1
fi
for _ in {1..32}; do
    if health && "${pi[@]}" "grep -q '\"pending\": 0' '$target/gateway.summary.json'"; then break; fi
    sleep .5
done
health
sleep 2
guard
sample >"$e/resource-after.txt"
"${pi[@]}" "cat '$target/gateway.summary.json'" >"$e/gateway-final.json"
"${compose[@]}" exec -T consumer python -m server.status >"$e/consumer-final.json"
"${compose[@]}" exec -T consumer python - < experiments/m10/query.py >"$e/influx.csv"
"${compose[@]}" exec -T consumer python -c 'import json,sqlite3; d=sqlite3.connect("file:/state/m10-inbox.sqlite3?mode=ro",uri=True); print(json.dumps(d.execute("select device,message,line,delivered from inbox order by rowid").fetchall()))' >"$e/inbox.json"
"${pi[@]}" "sudo -n journalctl -u '$unit' --no-pager -o cat" >"$e/pi-journal.txt"
"${compose[@]}" logs --no-color consumer >"$e/consumer.log"
wait "$capture" || [[ $? == 124 ]]
python3 experiments/m10/pcap_ipv4.py "$raw" 192.168.1.99 192.168.1.165 18887 >"$e/ip-headers.csv"
rm "$raw"
trap - EXIT
"${pi[@]}" "sudo -n systemctl stop '$unit'"
"${compose[@]}" stop consumer
if [[ -n "$trace_arg" ]]; then
    "${pi[@]}" "cd '$target'; tar -cf - -- *trace*.jsonl *trace*.status.json publisher*.jsonl publisher*.status.json" |
        tar -C "$e" -xf -
    # The stopped container is retained only long enough to copy nonsecret results.
    docker cp "${unit}-consumer-1:/state/server-trace.jsonl" "$e/server-trace.jsonl"
    docker cp "${unit}-consumer-1:/state/server-trace.status.json" "$e/server-trace.status.json"
fi
"${compose[@]}" down >>"$e/outage.txt" 2>&1
