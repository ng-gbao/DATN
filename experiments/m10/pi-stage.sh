#!/usr/bin/env bash
set -euo pipefail
runtime=$1
remote=$2
ssh_pi=(ssh -i "${M10_SSH_KEY:-$HOME/.ssh/datn_deploy_ed25519}"
        -o "HostKeyAlias=${M10_HOST_KEY_ALIAS:-192.168.1.240}" -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=5 "$remote")
run=$(cat "$runtime/pi/.m10-experiment")
[[ "$runtime" == /tmp/datn-m10-* && "$run" =~ ^m10-[a-z0-9-]{1,48}$ ]]
target=/tmp/datn-$run
"${ssh_pi[@]}" "umask 077; mkdir '$target'; mkdir '$target/config'"
tar -C "$runtime/pi" -cf - . | "${ssh_pi[@]}" "tar -C '$target' -xf -"
tar -cf - -C Gateway src | "${ssh_pi[@]}" "tar -C '$target' -xf -"
tar -cf - -C Gateway/config common.toml node_data.schema.json |
    "${ssh_pi[@]}" "tar -C '$target/config' -xf -"
tar -cf - -C experiments/m10 pi-run.sh publish.py resources.py acl-probe.py |
    "${ssh_pi[@]}" "tar -C '$target' -xf -"
"${ssh_pi[@]}" "sed -i 's@/runtime/@$target/@g' '$target/broker.conf'"
