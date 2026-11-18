"""Sanitized source/package inventory and firmware checksum verification; never builds or deploys."""

import argparse
import configparser
import hashlib
import json
import re
import subprocess
from pathlib import Path
from .validate import validate

ROOT = Path(__file__).resolve().parents[2]


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def firmware(directory):
    directory = Path(directory).resolve()
    checksum = directory / "firmware-SHA256SUMS"
    records = {}
    for line in checksum.read_text().splitlines():
        match = re.fullmatch(
            r"([0-9a-f]{64})  (?:\.pio/)?build/(usb|ota)/firmware\.bin", line
        )
        if not match or match[2] in records:
            raise ValueError("Malformed or duplicate firmware checksum record.")
        path = directory / "build" / match[2] / "firmware.bin"
        if path.is_symlink() or path != path.resolve():
            raise ValueError("Symlinked firmware refused.")
        data = path.read_bytes()
        if not 0 < len(data) <= 1966080:
            raise ValueError(
                "Firmware is empty or exceeds the OTA application partition."
            )
        digest = hashlib.sha256(data).hexdigest()
        if digest != match[1]:
            raise ValueError("Firmware checksum mismatch.")
        records[match[2]] = dict(sha256=digest, bytes=len(data))
    if set(records) != {"usb", "ota"}:
        raise ValueError("Both USB and OTA firmware artifacts are required.")
    if not (directory / "resolved-packages.txt").read_text().strip():
        raise ValueError("Resolved toolchain evidence missing.")
    return records


def inventory(firmware_directory=None, artifact_commit=None, image=None):
    head = git("rev-parse", "HEAD")
    if git("diff", "--name-only", "HEAD"):
        raise ValueError(
            "Tracked source is dirty; commit the reviewed source before packaging."
        )
    checks = validate(ROOT / "deploy/m04/templates")
    if any(r["status"] == "FAIL" for r in checks):
        raise ValueError("Public deployment template validation failed.")
    for script in (
        "check_m04_contract.py",
        "generate_m04_runtime.py",
        "generate_node_contract.py",
        "generate_m04_dashboard.py",
    ):
        import sys

        subprocess.run(
            [
                sys.executable,
                "-B",
                str(ROOT / "tools" / script),
                *(["--check"] if script.startswith("generate") else []),
            ],
            cwd=ROOT,
            check=True,
            capture_output=True,
        )
    paths = [
        p
        for p in git(
            "ls-files",
            "deploy/m04",
            "Server/compose.yaml",
            "Server/Dockerfile",
            "Node/platformio.ini",
            "Node/partitions.csv",
            "Gateway/requirements.lock",
            "Server/requirements.txt",
            "docs/contracts/m04/measurements.json",
        ).splitlines()
        if p
    ]
    hashes = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in paths}
    platform = configparser.ConfigParser(interpolation=None)
    platform.read(ROOT / "Node/platformio.ini")
    version = re.search(
        r'FIRMWARE_VERSION\[\] = "([^"]+)"', (ROOT / "Node/src/main.cpp").read_text()
    )[1]
    value = dict(
        format=1,
        source_commit=head,
        source_tree=git("rev-parse", "HEAD^{tree}"),
        firmware_version=version,
        node_platform=platform["env"]["platform"],
        service_images=re.findall(
            r"^\s+image: (?!\$)(\S+)$", (ROOT / "Server/compose.yaml").read_text(), re.M
        ),
        python="3.13",
        paho=(ROOT / "Server/requirements.txt").read_text().splitlines()[0],
        template_checks="PASS (configuration only; hardware UNVERIFIED)",
        files=hashes,
        ci_reference="https://github.com/ng-gbao/DATN/actions?query=" + head,
        required_clis=[
            "python3.13",
            "docker compose",
            "openssl",
            "iw",
            "ip",
            "nmcli",
            "chronyc",
            "ss",
            "systemctl",
        ],
        firmware_status="UNVERIFIED",
        image_status="UNVERIFIED",
    )
    if firmware_directory:
        if artifact_commit != head:
            raise ValueError(
                "Artifact provenance must match the actual source HEAD; verify the GitHub run head SHA."
            )
        value["firmware"] = firmware(firmware_directory)
        value["firmware_status"] = "PASS"
    if image:
        data = json.loads(
            subprocess.check_output(["docker", "image", "inspect", image], text=True)
        )[0]
        value["docker_image"] = dict(
            id=data["Id"], repo_digests=data.get("RepoDigests", [])
        )
        value["image_status"] = "PASS"
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--firmware-directory", type=Path)
    parser.add_argument("--artifact-commit")
    parser.add_argument("--image")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        value = inventory(args.firmware_directory, args.artifact_commit, args.image)
        data = json.dumps(value, indent=2) + "\n"
        if args.output:
            if args.output.absolute() != args.output.resolve():
                raise ValueError("Symlinked output path refused.")
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open("x") as stream:
                stream.write(data)
        else:
            print(data, end="")
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(
            1,
            "Release integrity failed: "
            + type(error).__name__
            + "; inspect source/artifact provenance, checksums and prerequisites.\n",
        )


if __name__ == "__main__":
    main()
