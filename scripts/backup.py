"""Offline volume backup, or restore into a NEW Compose project only.

Archives contain sensitive data and database tokens. Host .env and secrets/ must
be secured separately and must match the restored database. Never commit backups.
"""

import argparse
import hashlib
import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def command(*args):
    return subprocess.check_output(args, cwd=ROOT, text=True).strip()


def config(project=None):
    compose = ["docker", "compose"] + (["-p", project] if project else [])
    return compose, json.loads(command(*compose, "config", "--format", "json"))


def archive(image, volume, directory, name, restore=False):
    # No network, no privileged container, and only the selected volume is writable.
    action = (
        f"tar -xzf /backup/{name} -C /data"
        if restore
        else (
            f"umask 077; tar -czf /backup/{name} -C /data . && chown {os.getuid()}:{os.getgid()} /backup/{name}"
        )
    )
    command(
        "docker",
        "run",
        "--rm",
        "--network",
        "none",
        "--user",
        "0",
        "--mount",
        f"type=volume,src={volume},dst=/data" + ("" if restore else ",readonly"),
        "--mount",
        f"type=bind,src={directory},dst=/backup" + (",readonly" if restore else ""),
        "--entrypoint",
        "sh",
        image,
        "-c",
        action,
    )


def backup(directory):
    compose, settings = config()
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    running = command(*compose, "ps", "--services", "--status", "running").splitlines()
    image = settings["services"]["consumer"]["image"]
    # Fail before stopping anything if the required image or volume is absent.
    command("docker", "image", "inspect", image, "--format", "{{.Id}}")
    for value in settings["volumes"].values():
        command("docker", "volume", "inspect", value["name"], "--format", "{{.Name}}")
    manifest = {"format": 1, "project": settings["name"], "volumes": {}}
    try:
        command(*compose, "stop")
        for key, value in settings["volumes"].items():
            name = key + ".tar.gz"
            archive(image, value["name"], directory, name)
            manifest["volumes"][key] = hashlib.sha256(
                (directory / name).read_bytes()
            ).hexdigest()
        (directory / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        (directory / "manifest.json").chmod(0o600)
    finally:
        if running:
            command(*compose, "start", *running)
    print(
        f"Offline volume backup complete: {directory}. Secure .env and secrets/ separately."
    )


def restore(directory, project):
    compose, settings = config(project)
    manifest = json.loads((directory / "manifest.json").read_text())
    if manifest["format"] != 1 or set(manifest["volumes"]) != set(settings["volumes"]):
        raise ValueError("backup schema differs from this Compose deployment")
    if command(*compose, "ps", "--all", "--quiet"):
        raise ValueError("restore requires a new project with no existing containers")
    for key, digest in manifest["volumes"].items():
        if (
            hashlib.sha256((directory / (key + ".tar.gz")).read_bytes()).hexdigest()
            != digest
        ):
            raise ValueError(f"archive checksum mismatch: {key}")
        result = subprocess.run(
            ["docker", "volume", "inspect", settings["volumes"][key]["name"]],
            capture_output=True,
        )
        if result.returncode == 0:
            raise ValueError("restore refuses to overwrite an existing volume")
    image = settings["services"]["consumer"]["image"]
    command("docker", "image", "inspect", image, "--format", "{{.Id}}")
    for key, value in settings["volumes"].items():
        command(
            "docker",
            "volume",
            "create",
            "--label",
            f"com.docker.compose.project={project}",
            "--label",
            f"com.docker.compose.volume={key}",
            value["name"],
        )
        archive(image, value["name"], directory, key + ".tar.gz", restore=True)
    print(
        f"Restored into new project {project}. Start using docker compose -p {project} up -d --no-build --wait"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("backup", "restore"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--project", help="Required fresh target project for restore")
    args = parser.parse_args()
    if args.action == "restore":
        if not args.project or any(
            c not in "abcdefghijklmnopqrstuvwxyz0123456789-_" for c in args.project
        ):
            parser.error(
                "restore requires --project with a new lowercase Compose project name"
            )
        restore(args.directory.resolve(), args.project)
    else:
        if args.project:
            parser.error(
                "for backup, select the source project using COMPOSE_PROJECT_NAME"
            )
        backup(args.directory.resolve())


if __name__ == "__main__":
    main()
