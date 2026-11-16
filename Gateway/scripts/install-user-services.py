import subprocess
from pathlib import Path
root = Path.cwd()
(root/".local/systemd").mkdir(parents=True, exist_ok=True, mode=0o700)
units = Path.home()/".config/systemd/user"
units.mkdir(parents=True, exist_ok=True)
for name, command, after in [
    ("local", f"{root}/scripts/broker.sh local", ""),
    ("server", f"{root}/scripts/broker.sh server", ""),
    ("processing", f"{root}/scripts/run.sh", "After=simugw-local.service simugw-server.service\nWants=simugw-local.service simugw-server.service\n")]:
    text = f"""[Unit]
Description=SimuGW {name} (project isolated)
{after}
[Service]
Type=simple
WorkingDirectory={root}
ExecStart={command}
Restart=on-failure
RestartSec=2
NoNewPrivileges=true
PrivateTmp=true
UMask=0077

[Install]
WantedBy=default.target
"""
    (root/f".local/systemd/simugw-{name}.service").write_text(text)
    target = units/f"simugw-{name}.service"
    if target.exists() and target.read_text() != text:
        raise SystemExit(f"Refusing to replace differing unit: {target}")
    target.write_text(text)
subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
subprocess.run(["systemctl", "--user", "enable", "--now", "simugw-local", "simugw-server"], check=True)
