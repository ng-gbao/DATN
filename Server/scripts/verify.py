"""Fresh, isolated Docker verification. Does not touch existing Compose projects."""

import argparse
import os
import shutil
import socket
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-ca", type=Path)
    parser.add_argument(
        "--keep",
        action="store_true",
        help="Keep disposable stack and files for diagnosis",
    )
    parser.add_argument(
        "--m04",
        action="store_true",
        help="Include isolated local broker and locked Gateway process",
    )
    parser.add_argument("--gateway-python", type=Path)
    parser.add_argument("--rehearsal", action="store_true", help="Also qualify isolated service replacement, shutdown and retained volumes")
    args = parser.parse_args()
    if args.rehearsal and not args.m04:
        parser.error("--rehearsal requires --m04 and its isolated Gateway")
    name = "datn-verify-" + uuid.uuid4().hex[:10]
    directory = ROOT / "work" / name
    shutil.copytree(
        ROOT,
        directory,
        ignore=shutil.ignore_patterns(
            ".git",
            "work",
            "secrets",
            ".env",
            "__pycache__",
            ".pytest_cache",
            ".ruff_cache",
            ".venv",
            ".local",
            ".tools",
            ".m04",
        ),
    )
    # Public bind-mounted Grafana assets must be readable by its distinct UID,
    # even when the source checkout uses a private umask. No secret is chmodded.
    for asset in (directory / "grafana").rglob("*"):
        asset.chmod(0o755 if asset.is_dir() else 0o644)
    (directory / "grafana").chmod(0o755)
    # Public contract fixtures only; no parent workspace/runtime state is copied.
    shutil.copytree(
        ROOT.parent / "docs/contracts/m04",
        directory / "tests/fixtures/m04",
    )
    env = {
        **os.environ,
        "COMPOSE_PROJECT_NAME": name,
        "COMPOSE_FILE": str(directory / "compose.yaml"),
        "SERVER_IMAGE": name + ":local",
        "MQTT_PORT": str(free_port()),
        "GRAFANA_PORT": str(free_port()),
        "INFLUX_ORG": "verification",
        "INFLUX_BUCKET": "verification-data",
        "RUN_INTEGRATION": "1",
        "STATUS_INTERVAL": "1",
        "SECRETS_DIR": "./secrets",
        "MQTT_BIND_ADDRESS": "127.0.0.1",
        "GRAFANA_BIND_ADDRESS": "127.0.0.1",
        "MQTT_HOST": "mosquitto",
        "RUN_DEPLOYMENT_REHEARSAL": "1" if args.rehearsal else "0",
        "M04_OPERATOR_ROOT": str(ROOT.parent),
    }

    def run(*command, **kwargs):
        subprocess.run(command, cwd=directory, env=env, check=True, **kwargs)

    print(f"Disposable project {name} in {directory}", flush=True)
    try:
        run(sys.executable, "scripts/provision.py")
        if args.m04:
            from scripts.m04_pipeline import prepare

            gateway_python = Path(
                os.path.abspath(
                    args.gateway_python or ROOT.parent / "Gateway/.venv/bin/python"
                )
            )
            prepare(directory, env, gateway_python, free_port())
        # Keep the disposable project's non-secret settings reproducible for
        # diagnosis with ordinary `cd ...; docker compose ...` commands.
        settings = {
            key: env[key]
            for key in (
                "COMPOSE_PROJECT_NAME",
                "COMPOSE_FILE",
                "SERVER_IMAGE",
                "MQTT_PORT",
                "GRAFANA_PORT",
                "INFLUX_ORG",
                "INFLUX_BUCKET",
                "STATUS_INTERVAL",
                "SECRETS_DIR",
                "MQTT_BIND_ADDRESS",
                "GRAFANA_BIND_ADDRESS",
                "MQTT_HOST",
            )
        }
        if args.m04:
            settings["COMPOSE_PROFILES"] = "m04"
        with (directory / ".env").open("a") as stream:
            stream.write(
                "\n"
                + "\n".join(f"{key}={value}" for key, value in settings.items())
                + "\n"
            )
        run("docker", "compose", "config", "--quiet")
        if args.build_ca:
            run(
                "docker",
                "build",
                "--secret",
                f"id=proxy_ca,src={args.build_ca.resolve()}",
                "-t",
                env["SERVER_IMAGE"],
                ".",
            )
        run(
            "docker",
            "compose",
            "up",
            "-d",
            "--no-build" if args.build_ca else "--build",
            "--wait",
            "--wait-timeout",
            "180",
        )
        run(sys.executable, "-m", "pytest", "-q")
        run(
            sys.executable,
            "-m",
            "scripts.load_smoke",
            "--messages",
            "200",
            "--output",
            "work/load-result.json",
        )
        shutil.copyfile(
            directory / "work/load-result.json", ROOT / "work/load-result.json"
        )
    except BaseException:
        subprocess.run(["docker", "compose", "ps", "-a"], cwd=directory, env=env)
        subprocess.run(
            ["docker", "compose", "logs", "--tail", "40"], cwd=directory, env=env
        )
        raise
    finally:
        if not args.keep:
            subprocess.run(
                ["docker", "compose", "down", "--remove-orphans"],
                cwd=directory,
                env=env,
                check=True,
            )
        else:
            print(
                f"Kept {name}; use COMPOSE_PROJECT_NAME={name} and the printed directory to inspect/clean it."
            )


if __name__ == "__main__":
    main()
