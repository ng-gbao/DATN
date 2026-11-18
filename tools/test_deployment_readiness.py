"""Deployment checks run only against temporary public fixtures and fake commands."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from deploy.m04.validate import validate


HEALTHY = dict(
    ap_present=True,
    ap_managed=False,
    sta_managed=True,
    ap_address="192.168.50.1/24",
    ap_phy=0,
    sta_phy=0,
    sta_channel=6,
    ap_channel=6,
    channel_combination_verified=True,
    dhcp_conflict=False,
    ntp_synchronized=True,
)


class ConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory = Path(self.tmp.name) / "config"
        shutil.copytree(ROOT / "deploy/m04/templates", self.directory)

    def test_public_package_and_hardware_unknown(self):
        rows = validate(self.directory)
        self.assertNotIn("FAIL", [r["status"] for r in rows])
        self.assertEqual(
            next(r["status"] for r in rows if r["check"] == "ap_present"), "UNVERIFIED"
        )

    def test_healthy_observations_and_failure_matrix(self):
        rows = validate(self.directory, HEALTHY)
        self.assertNotIn("FAIL", [r["status"] for r in rows])
        for key, value, name in [
            ("ap_present", False, "ap_present"),
            ("ap_managed", True, "nm_ownership"),
            ("sta_managed", False, "nm_ownership"),
            ("ap_address", "192.168.60.1/24", "ap_subnet"),
            ("ap_channel", 11, "same_radio_channel"),
            ("dhcp_conflict", True, "dhcp_conflict"),
            ("ntp_synchronized", False, "ntp_synchronized"),
            ("ap_address", "broken", "ap_subnet"),
        ]:
            with self.subTest(key=key):
                rows = validate(self.directory, {**HEALTHY, key: value})
                self.assertEqual(
                    next(r["status"] for r in rows if r["check"] == name), "FAIL"
                )

    def test_missing_malformed_and_startup_order(self):
        for file, content in [
            ("gateway.toml", "broken ["),
            (
                "simugw-m04.service",
                "[Unit]\nAfter=network-online.target\n[Service]\nExecStart=/bin/false",
            ),
        ]:
            with self.subTest(file=file):
                path = self.directory / file
                old = path.read_text()
                path.write_text(content)
                self.assertIn("FAIL", [r["status"] for r in validate(self.directory)])
                path.write_text(old)
        (self.directory / "gateway.toml").unlink()
        self.assertEqual(validate(self.directory)[0]["status"], "FAIL")

    def test_unsafe_listener_ntp_and_tls(self):
        for file, old, new in [
            ("mosquitto.conf", "listener 1883 127.0.0.1", "listener 1883 0.0.0.0"),
            ("chrony.conf", "allow 192.168.50.0/24", "local stratum 10"),
            ("gateway.toml", "tls_enabled = true", "tls_enabled = false"),
        ]:
            with self.subTest(file=file):
                path = self.directory / file
                before = path.read_text()
                path.write_text(before.replace(old, new))
                self.assertIn("FAIL", [r["status"] for r in validate(self.directory)])
                path.write_text(before)


class APCommandTests(unittest.TestCase):
    def run_ap(self, mode="existing", execute=True):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            log = directory / "calls"
            fake = directory / "fake"
            fake.write_text("""#!/usr/bin/env python3
import json,os,sys
from pathlib import Path
args=sys.argv[1:]; name=Path(sys.argv[0]).name; mode=os.environ['AP_MODE']
with open(os.environ['AP_LOG'],'a') as f:f.write(json.dumps([name,*args])+'\\n')
if name=='iw':
    if args==['dev','wlan0','info']:print('wiphy 0')
    elif args==['dev','wlan0','link']:print('Not connected.' if mode=='unlinked' else 'Connected to simulated')
    elif args==['dev','wlan1','info']:
        if mode=='missing':sys.exit(1)
        print('wiphy '+('1' if mode=='wrong_phy' else '0')+'\\n type AP')
elif name=='nmcli':print('100 (connected)' if mode=='managed' else '10 (unmanaged)')
elif name=='ip' and args[:3]==['-o','-4','address']:
    if mode!='missing':print('1: wlan1 inet '+('192.168.9.1/24' if mode=='subnet' else '192.168.50.1/24'))
""")
            fake.chmod(0o755)
            for name in ("iw", "ip", "nmcli"):
                (directory / name).symlink_to(fake)
            p = subprocess.run(
                [
                    "sh",
                    str(ROOT / "deploy/m04/templates/create-ap.sh"),
                    *(["--execute"] if execute else []),
                ],
                env={
                    **os.environ,
                    "PATH": str(directory) + os.pathsep + os.environ["PATH"],
                    "AP_MODE": mode,
                    "AP_LOG": str(log),
                },
                capture_output=True,
                text=True,
            )
            return p.returncode, [json.loads(x) for x in log.read_text().splitlines()]

    def test_existing_and_missing_ap(self):
        for mode in ("existing", "missing"):
            code, calls = self.run_ap(mode)
            self.assertEqual(code, 0)
            self.assertEqual(
                any(c[:4] == ["iw", "dev", "wlan0", "interface"] for c in calls),
                mode == "missing",
            )
            self.assertFalse(
                any("del" in c or "flush" in c or "disconnect" in c for c in calls)
            )

    def test_conflicts_fail_before_address_or_link_mutation(self):
        for mode in ("wrong_phy", "managed", "subnet", "unlinked"):
            with self.subTest(mode=mode):
                code, calls = self.run_ap(mode)
                self.assertNotEqual(code, 0)
                self.assertFalse(
                    any(
                        c[:3] in (["ip", "address", "add"], ["ip", "link", "set"])
                        for c in calls
                    )
                )

    def test_default_is_inspection(self):
        code, calls = self.run_ap(execute=False)
        self.assertEqual(code, 0)
        self.assertFalse(any("add" in c or "set" in c for c in calls))


if __name__ == "__main__":
    unittest.main()
