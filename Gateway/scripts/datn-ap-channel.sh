#!/bin/bash
set -euo pipefail

STA_IF="wlan0"
CONF="/etc/hostapd/hostapd.conf"
FALLBACK_CHANNEL=6

# Read current STA frequency
LINK=$(iw dev "$STA_IF" link)
FREQ=$(awk '/freq:/ {print int($2); exit}' <<< "$LINK")

if [[ -z "$FREQ" ]]; then
    CHANNEL="$FALLBACK_CHANNEL"
    echo "MODE: OFFLINE"
    echo "Fallback AP channel: $CHANNEL"

elif (( FREQ >= 2412 && FREQ <= 2472 && (FREQ - 2407) % 5 == 0 )); then
    CHANNEL=$(( (FREQ - 2407) / 5 ))
    echo "MODE: ONLINE"
    echo "STA frequency: $FREQ MHz"
    echo "STA channel: $CHANNEL"

else
    echo "ERROR: Unsupported frequency: $FREQ MHz" >&2
    exit 1
fi

CURRENT=$(grep '^channel=' "$CONF" | cut -d= -f2)

echo "Target AP channel: $CHANNEL"
echo "Configured AP channel: $CURRENT"

# Dry-run by default
if [[ "${1:-}" != "--apply" ]]; then
    echo "DRY-RUN: No configuration changes"
    exit 0
fi

if [[ "$CURRENT" != "$CHANNEL" ]]; then
    sed -i "s/^channel=.*/channel=$CHANNEL/" "$CONF"
    echo "AP channel updated to $CHANNEL"
else
    echo "AP channel already synchronized"
fi
