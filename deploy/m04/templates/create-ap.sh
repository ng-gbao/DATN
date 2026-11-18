#!/bin/sh
# Default inspection only; the separately installed oneshot passes --execute.
set -eu
if [ "${1:---inspect}" != --execute ]; then
    iw dev
    iw phy
    ip -4 address
    exit 0
fi
sta_phy=$(iw dev wlan0 info | awk '$1=="wiphy" {print $2}')
[ -n "$sta_phy" ] || { echo 'STA phy unavailable; refusing creation' >&2; exit 1; }
iw dev wlan0 link | grep -q '^Connected to ' || { echo 'STA is not associated; inspect channel before proceeding' >&2; exit 1; }
if iw dev wlan1 info >/dev/null 2>&1; then
    iw dev wlan1 info | awk '$1=="type" {print $2}' | grep -qx AP
    ap_phy=$(iw dev wlan1 info | awk '$1=="wiphy" {print $2}')
    [ "$sta_phy" = "$ap_phy" ] || { echo 'Existing wlan1 belongs to another phy' >&2; exit 1; }
else
    iw dev wlan0 interface add wlan1 type __ap
fi
case "$(nmcli -g GENERAL.STATE device show wlan1)" in
    '10 (unmanaged)') ;;
    *) echo 'wlan1 is not explicitly unmanaged; reconcile NetworkManager without disconnecting wlan0' >&2; exit 1 ;;
esac
addresses=$(ip -o -4 address show dev wlan1 | awk '{print $4}')
if [ -z "$addresses" ]; then
    ip address add 192.168.50.1/24 dev wlan1
elif [ "$addresses" != 192.168.50.1/24 ]; then
    echo 'Existing wlan1 addresses differ; refusing overwrite' >&2
    exit 1
fi
ip link set wlan1 up
# Never deletes an interface, changes STA, resets addresses, or enables NAT.
