"""Print a Pi activation plan; execution is M05-only and requires operator gates."""

import argparse
import os
import subprocess
from .acceptance import run, Unverified

SERVICES = (
    "datn-node-ap",
    "datn-node-guard",
    "datn-hostapd",
    "datn-dhcp",
    "datn-local-broker",
    "simugw-m04",
)
AUTHORIZATION = "ACTIVATE_M05_WITH_LOCAL_RECOVERY"
COMMANDS = [
    ["systemctl", "daemon-reload"],
    ["systemctl", "enable", *[s + ".service" for s in SERVICES]],
    [
        "systemctl",
        "start",
        "datn-node-ap.service",
        "datn-node-guard.service",
        "datn-hostapd.service",
        "datn-dhcp.service",
        "datn-local-broker.service",
    ],
    ["systemctl", "restart", "chrony.service"],
    ["systemctl", "start", "simugw-m04.service"],
]


def activate(
    execute=False, authorization=None, recovery_confirmed=False, reviewed=False
):
    if not execute:
        return COMMANDS
    if authorization != AUTHORIZATION or not recovery_confirmed or not reviewed:
        raise ValueError(
            "Require operator authorization, reviewed private configuration/backup, and local recovery access."
        )
    if os.geteuid() != 0:
        raise ValueError("M05 activation requires the operator root account on the Pi.")
    for service in ("hostapd", "dnsmasq", "mosquitto", "simugw"):
        # A non-active legacy service is expected. Fail closed on command errors
        # other than systemd's explicit inactive/not-found return codes.
        p = subprocess.run(
            ["systemctl", "is-active", service + ".service"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if p.returncode == 0 or p.returncode not in (3, 4):
            raise ValueError(
                "Legacy service active or ownership unavailable; reconcile it manually before activation."
            )
    run(
        ["chronyc", "tracking"]
    )  # reachable existing time daemon, not a second instance
    for command in COMMANDS:
        subprocess.run(command, check=True, timeout=120)
    return COMMANDS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--authorize")
    parser.add_argument("--local-recovery-confirmed", action="store_true")
    parser.add_argument("--configuration-and-backup-reviewed", action="store_true")
    args = parser.parse_args()
    try:
        commands = activate(
            args.execute,
            args.authorize,
            args.local_recovery_confirmed,
            args.configuration_and_backup_reviewed,
        )
    except (OSError, ValueError, Unverified, subprocess.SubprocessError):
        parser.exit(
            1,
            "Activation refused/failed; preserve state, inspect ownership and dependency logs. No automatic rollback or network reset is performed.\n",
        )
    for command in commands:
        print(" ".join(command))
    if not args.execute:
        print(
            "PLAN ONLY. Requires reviewed files, dependencies, private credentials, backups and local console/SSH recovery. Never run --execute in Cloud."
        )


if __name__ == "__main__":
    main()
