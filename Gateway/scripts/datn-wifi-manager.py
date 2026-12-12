#!/usr/bin/env python3

import argparse
import os
import re
import subprocess
import time

STA = "wlan0"
AP = "wlan1"

SCAN_INTERVAL = 15
SIGNAL_MARGIN = 10
SWITCH_DELAY = 30
FAILURE_DELAY = 60
SUCCESS_COOLDOWN = 60

os.environ["LC_ALL"] = "C"


def output(*args, timeout=30):
    return subprocess.check_output(
        args, text=True, timeout=timeout
    ).rstrip("\n")


def run(*args, timeout=60, check=True):
    return subprocess.run(
        args, timeout=timeout, check=check
    ).returncode


def nmcli(*args):
    return output(
        "nmcli", "-t", "--escape", "no", *args
    )


def saved_profiles():
    profiles = []

    rows = nmcli(
        "-f", "UUID,TYPE", "connection", "show"
    )

    for row in rows.splitlines():
        uuid, kind = row.split(":", 1)

        if kind not in ("wifi", "802-11-wireless"):
            continue

        def get(field):
            return nmcli(
                "-g", field, "connection", "show",
                "uuid", uuid
            )

        interface = get("connection.interface-name")
        mode = get("802-11-wireless.mode")

        if interface not in ("", "--", STA):
            continue

        if mode not in ("", "--", "infrastructure"):
            continue

        profiles.append({
            "uuid": uuid,
            "ssid": get("802-11-wireless.ssid"),
            "priority": int(
                get("connection.autoconnect-priority")
            ),
            "locked_bssid": get(
                "802-11-wireless.bssid"
            ).upper(),
        })

    return profiles


def scan_wifi():
    rows = nmcli(
        "-f", "BSSID,CHAN,SIGNAL,SSID",
        "device", "wifi", "list",
        "ifname", STA,
        "--rescan", "yes"
    )

    pattern = (
        r"^((?:[0-9A-Fa-f]{2}:){5}"
        r"[0-9A-Fa-f]{2}):"
        r"(\d+):(\d+):(.*)$"
    )

    networks = []

    for row in rows.splitlines():
        match = re.fullmatch(pattern, row)

        if not match:
            continue

        bssid, channel, signal, ssid = match.groups()
        channel = int(channel)

        if not 1 <= channel <= 13:
            continue

        networks.append({
            "ssid": ssid,
            "bssid": bssid.upper(),
            "channel": channel,
            "signal": int(signal),
        })

    return networks


def candidates():
    result = []

    profiles = saved_profiles()
    networks = scan_wifi()

    for profile in profiles:
        for network in networks:
            if profile["ssid"] != network["ssid"]:
                continue

            locked = profile["locked_bssid"]

            if locked not in ("", "--"):
                if locked != network["bssid"]:
                    continue

            result.append({**profile, **network})

    return sorted(
        result,
        key=lambda item: (
            item["priority"],
            item["signal"]
        ),
        reverse=True
    )


def sta_status():
    link = output("iw", "dev", STA, "link")

    bssid = re.search(
        r"^Connected to ([0-9a-f:]+)",
        link, re.I | re.M
    )

    freq = re.search(r"freq:\s*(\d+)", link)

    if not bssid or not freq:
        return None

    frequency = int(freq.group(1))
    channel = (frequency - 2407) // 5

    uuid = None

    rows = nmcli(
        "-f", "UUID,DEVICE",
        "connection", "show", "--active"
    )

    for row in rows.splitlines():
        profile_uuid, device = row.split(":", 1)

        if device == STA:
            uuid = profile_uuid
            break

    return {
        "uuid": uuid,
        "bssid": bssid.group(1).upper(),
        "channel": channel,
    }


def sync_ap(sta):
    active = run(
        "systemctl", "is-active", "--quiet",
        "hostapd", check=False
    ) == 0

    if not active:
        run("systemctl", "start", "hostapd")
        return

    # Keep the existing AP channel when offline.
    if sta is None:
        return

    info = output("iw", "dev", AP, "info")
    match = re.search(r"channel\s+(\d+)", info)

    if not match or int(match.group(1)) != sta["channel"]:
        print("Synchronizing AP channel")
        run("systemctl", "restart", "hostapd")


def decide(items, sta):
    if sta is None:
        if items:
            return "CONNECT", items[0]
        return "OFFLINE", None

    current = next(
        (
            item for item in items
            if item["uuid"] == sta["uuid"]
            and item["bssid"] == sta["bssid"]
        ),
        None
    )

    if current is None:
        return "HOLD", None

    best = items[0]

    if best["uuid"] == current["uuid"]:
        return "KEEP", current

    if best["priority"] > current["priority"]:
        return "SWITCH", best

    improvement = best["signal"] - current["signal"]

    if (
        best["priority"] == current["priority"]
        and improvement >= SIGNAL_MARGIN
    ):
        return "SWITCH", best

    return "KEEP", current


def connect(target, previous):
    print("Connecting to:", target["ssid"])

    success = False

    try:
        run("systemctl", "stop", "hostapd")

        if previous:
            run(
                "nmcli", "-w", "15",
                "device", "disconnect", STA,
                check=False
            )

        run(
            "nmcli", "-w", "40",
            "connection", "up",
            "uuid", target["uuid"],
            "ifname", STA,
            "ap", target["bssid"]
        )

        success = True

    except (subprocess.SubprocessError, OSError) as exc:
        print("Connection failed:", exc)

        try:
            run(
                "nmcli", "-w", "15",
                "device", "disconnect", STA,
                check=False
            )

            if previous and previous["uuid"]:
                print("Restoring previous connection")

                run(
                    "nmcli", "-w", "40",
                    "connection", "up",
                    "uuid", previous["uuid"],
                    "ifname", STA
                )

        except (subprocess.SubprocessError, OSError) as exc:
            print("Recovery failed:", exc)

    finally:
        # Existing ExecStartPre synchronizes the channel.
        run("systemctl", "start", "hostapd")

    return success


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--run", action="store_true",
        help="Enable continuous Wi-Fi management"
    )
    args = parser.parse_args()

    if not args.run:
        items = candidates()
        sta = sta_status()
        action, target = decide(items, sta)

        print("=== AVAILABLE CANDIDATES ===")
        for item in items:
            print(item)

        print("STA:", sta)
        print("ACTION:", action)
        print("TARGET:", target)
        print("DRY-RUN: No connection changes")
        return

    pending = None
    pending_since = 0
    failed_until = {}
    last_decision = None
    switch_allowed_at = time.monotonic()

    print("DATN Wi-Fi Manager started")

    while True:
        try:
            sta = sta_status()
            sync_ap(sta)

            items = candidates()
            sta = sta_status()

            now = time.monotonic()

            items = [
                item for item in items
                if failed_until.get(
                    (item["uuid"], item["bssid"]), 0
                ) <= now
            ]

            action, target = decide(items, sta)

            decision = (
                action,
                target["ssid"] if target else None
            )

            if decision != last_decision:
                print("Decision:", decision)
                last_decision = decision

            if action in ("CONNECT", "SWITCH"):
                key = (
                    target["uuid"],
                    target["bssid"]
                )

                if key != pending:
                    pending = key
                    pending_since = now

                ready = (
                    action == "CONNECT"
                    or (
                        now - pending_since >= SWITCH_DELAY
                        and now >= switch_allowed_at
                    )
                )

                if ready:
                    if connect(target, sta):
                        switch_allowed_at = time.monotonic() + SUCCESS_COOLDOWN
                    else:
                        failed_until[key] = (
                            time.monotonic() + FAILURE_DELAY
                        )

                    pending = None

            else:
                pending = None

            sync_ap(sta_status())

        except (
            subprocess.SubprocessError,
            OSError,
            ValueError
        ) as exc:
            print("Manager error:", exc)
            pending = None

        time.sleep(SCAN_INTERVAL)


if __name__ == "__main__":
    main()
