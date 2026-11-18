"""Plan reviewed public Pi files; installation needs an exact plan digest and operator gate.

Never runs network/service/firewall commands, creates credentials, or replaces files.
Existing conflicting installations must be reconciled by the operator first.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
from .validate import validate

NETWORK = "/etc/datn-node-network/"
TARGETS = {
    name: NETWORK + name
    for name in (
        "create-ap.sh",
        "hostapd.conf",
        "dnsmasq.conf",
        "mosquitto.conf",
        "local.acl",
    )
}
TARGETS.update(
    {
        name: "/etc/systemd/system/" + name
        for name in (
            "datn-node-ap.service",
            "datn-node-guard.service",
            "datn-hostapd.service",
            "datn-dhcp.service",
            "datn-local-broker.service",
            "simugw-m04.service",
        )
    }
)
TARGETS.update(
    {
        "NetworkManager.conf": "/etc/NetworkManager/conf.d/90-datn-node-ap.conf",
        "chrony.conf": "/etc/chrony/conf.d/datn-node.conf",
        "gateway.toml": "/etc/simugw/gateway.toml",
        "chrony-ap.conf": "/etc/systemd/system/chrony.service.d/90-datn-node-ap.conf",
        "segmentation.nft": "/etc/nftables.d/datn-node-guard.nft",
    }
)
AUTHORIZATION = "INSTALL_M05_REVIEWED_FILES"


def safe_path(root, relative):
    path = Path(root).absolute() / relative.lstrip("/")
    if path != path.resolve():
        raise ValueError("Symlinked installation path refused.")
    return path


def plan(directory, root=Path("/")):
    directory = Path(directory).resolve()
    rows = validate(directory)
    if any(
        r["status"] == "FAIL"
        or (r["check"] in ("resolved_settings", "ap_channel") and r["status"] != "PASS")
        for r in rows
    ):
        raise ValueError(
            "Resolve and validate the public package before planning installation."
        )
    entries = []
    for name, target in sorted(TARGETS.items()):
        source = directory / name
        if source.is_symlink():
            raise ValueError("Symlinked source refused.")
        data = source.read_bytes()
        path = safe_path(root, target)
        status = "CREATE"
        if path.exists():
            if not path.is_file() or path.read_bytes() != data:
                raise ValueError(
                    "Existing configuration conflicts; preserve it and reconcile a reviewed diff before retrying."
                )
            status = "MATCH"
        entries.append(
            dict(
                source=name,
                target=target,
                sha256=hashlib.sha256(data).hexdigest(),
                action=status,
            )
        )
    payload = dict(
        format=1,
        root=str(Path(root).resolve()),
        entries=entries,
        activation="NOT_PERFORMED: inspect existing services/conflicts and authorize activation separately",
    )
    payload["plan_sha256"] = hashlib.sha256(
        json.dumps(payload, sort_keys=True).encode()
    ).hexdigest()
    return payload


def install(directory, root, expected_digest, authorization):
    if authorization != AUTHORIZATION:
        raise ValueError("Explicit operator authorization is required.")
    package = plan(directory, root)
    if package["plan_sha256"] != expected_digest:
        raise ValueError("Plan changed; review the new plan and digest.")
    # All conflicts checked before mutation. Each new file is exclusive; failure
    # leaves previous files intact and can be reconciled by rerunning the plan.
    for entry in package["entries"]:
        if entry["action"] == "MATCH":
            continue
        path = safe_path(root, entry["target"])
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
        data = (Path(directory) / entry["source"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise ValueError("Prepared source changed; stop and review.")
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
    return package


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path("/"),
        help="Alternate root only for a fixture rehearsal",
    )
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--plan-sha256")
    parser.add_argument("--authorize")
    args = parser.parse_args()
    try:
        value = (
            install(args.directory, args.root, args.plan_sha256, args.authorize)
            if args.execute
            else plan(args.directory, args.root)
        )
    except (OSError, ValueError) as error:
        parser.exit(1, str(error) + "\n")
    print(json.dumps(value, indent=2))


if __name__ == "__main__":
    main()
