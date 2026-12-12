#!/bin/bash
set -euo pipefail

# DATN - Initialize virtual Wi-Fi AP interface

STA_IF="wlan0"
AP_IF="wlan1"
AP_ADDR="192.168.50.1/24"
STA_WAIT_SECONDS=15

# Wait briefly for STA association
for ((i=0; i<STA_WAIT_SECONDS; i++)); do
    if iw dev "$STA_IF" link | grep -q "^Connected to"; then
        break
    fi
    sleep 1
done

# Determine upstream status
if iw dev "$STA_IF" link | grep -q "^Connected to"; then
    echo "MODE: ONLINE - STA associated"
else
    echo "MODE: OFFLINE - STA not associated"
    echo "Continuing local AP initialization"
fi

# Create virtual AP interface
if ! ip link show "$AP_IF" >/dev/null 2>&1; then
    iw dev "$STA_IF" interface add "$AP_IF" type __ap
fi

# Assign static IPv4 address
ip addr replace "$AP_ADDR" dev "$AP_IF"

# Enable AP interface
ip link set dev "$AP_IF" up

echo "DATN AP interface initialized successfully"
