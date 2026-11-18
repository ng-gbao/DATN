"""Operator probes use temporary fixtures and mocked read-only observations."""

import hashlib
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from deploy.m04 import (
    acceptance as a,
    install as i,
    release as r,
    activate as activation,
)


class AcceptanceTests(unittest.TestCase):
    def test_partial_e2e_visibility_and_wrong_numeric_type(self):
        mid = "ac60582c-d7c2-4567-9a02-84d9ae51e701"
        stamp = "2026-11-18T00:00:00Z"
        raw = (
            "#datatype,string,string,dateTime:RFC3339,string,string,string,string\n,result,_field,_time,_value,device_id,message_id\n,,temperature_c,"
            + stamp
            + ",25.2,node_01,"
            + mid
            + "\n"
        )
        config = {
            "server": {
                "bucket": "fixture",
                "grafana_url": "http://fixture",
                "grafana_username": "fixture",
                "grafana_password_file": "unused",
            }
        }
        with (
            patch.object(a, "compose", return_value=raw),
            patch.object(
                a,
                "http",
                return_value={
                    "results": {"A": {"frames": [{"data": {"values": [[25.2]]}}]}}
                },
            ),
        ):
            values = {
                v["check"]: v["status"]
                for v in a.checks(config, ["e2e"], "node_01", mid, stamp)
            }
        self.assertEqual(values["e2e.gateway_acceptance"], "UNVERIFIED")
        self.assertEqual(values["e2e.forwarding"], "UNVERIFIED")
        self.assertEqual(values["e2e.influx_storage"], "FAIL")
        self.assertEqual(values["e2e.grafana_query"], "PASS")

    def test_partial_visibility_and_missing_configuration(self):
        # Fixture absence must not depend on chrony/ss installed on the CI host.
        with patch.object(a, "run", side_effect=FileNotFoundError()):
            values = a.checks({}, ["server", "gateway", "node", "e2e"])
        self.assertNotIn("PASS", [v["status"] for v in values])
        self.assertIn("UNVERIFIED", [v["status"] for v in values])

    def test_server_healthy_and_failures(self):
        config = {
            "server": {
                "mqtt": {},
                "directory": "/fixture",
                "project": "fixture",
                "grafana_url": "http://fixture",
                "grafana_username": "fixture",
                "grafana_password_file": "unused",
            }
        }

        def commands(command, cwd=None):
            if "config" in command:
                return json.dumps(
                    {
                        "services": {
                            "mosquitto": {
                                "ports": [{"target": 8883, "published": "8884"}]
                            },
                            "influxdb": {},
                        }
                    }
                )
            if "ping" in command:
                return "OK"
            return ""

        with (
            patch.object(a, "run", side_effect=commands),
            patch.object(a, "tls_probe", return_value="verified"),
            patch.object(a, "mqtt_probe", return_value="authenticated"),
            patch.object(
                a,
                "http",
                side_effect=lambda url, *args, **kwargs: {"database": "ok"}
                if url.endswith("/health")
                else {"dashboard": {"panels": [{}]}},
            ),
        ):
            self.assertTrue(
                all(v["status"] == "PASS" for v in a.checks(config, ["server"]))
            )
            for error in (
                socket.timeout(),
                ValueError("malformed"),
                PermissionError(),
                FileNotFoundError(),
            ):
                with patch.object(a, "tls_probe", side_effect=error):
                    status = a.checks(config, ["server"])[0]["status"]
                    self.assertEqual(
                        status,
                        "UNVERIFIED"
                        if isinstance(error, (PermissionError, FileNotFoundError))
                        else "FAIL",
                    )
            with patch.object(a, "run", return_value="{malformed"):
                values = a.checks(config, ["server"])
                self.assertEqual(
                    next(v["status"] for v in values if v["check"] == "server.compose"),
                    "FAIL",
                )
            with patch.object(
                a,
                "run",
                side_effect=lambda command, cwd=None: commands(command, cwd).replace(
                    "8884", "9999"
                ),
            ):
                self.assertEqual(
                    next(
                        v["status"]
                        for v in a.checks(config, ["server"])
                        if v["check"] == "server.compose"
                    ),
                    "FAIL",
                )

    def test_gateway_no_time_missing_ap_service_and_unavailable(self):
        def commands(command, cwd=None):
            if command[:2] == ["chronyc", "tracking"]:
                return "Leap status : Not synchronised"
            if command[:2] == ["chronyc", "sources"]:
                return "^? no source"
            if command[:2] == ["systemctl", "is-active"]:
                raise ValueError("inactive")
            if command[:4] == ["iw", "dev", "wlan1", "info"]:
                raise ValueError("missing AP")
            raise FileNotFoundError()

        with patch.object(a, "run", side_effect=commands):
            values = {v["check"]: v["status"] for v in a.checks({}, ["gateway"])}
        self.assertEqual(values["gateway.ntp"], "FAIL")
        self.assertEqual(values["gateway.ap"], "FAIL")
        self.assertEqual(values["gateway.service.simugw-m04"], "FAIL")

    def test_node_diagnostics_missing_mqtt_is_not_fabricated(self):
        config = {"node": {"url": "http://fixture", "expected_version": "1.2.0"}}
        stats = {
            "chip_model": "ESP32-C3",
            "firmware": "1.2.0",
            "local_ip": "192.168.50.123",
            "sensors": {
                name: {"available": True} for name in ("bme280", "aht2x", "ens160")
            },
        }
        with patch.object(a, "http", return_value=stats):
            values = {v["check"]: v["status"] for v in a.checks(config, ["node"])}
        self.assertEqual(values["node.http"], "PASS")
        self.assertEqual(values["node.mqtt_connected"], "UNVERIFIED")
        self.assertEqual(values["node.time_synchronized"], "UNVERIFIED")

    def test_read_only_commands_and_sanitized_output(self):
        commands = []

        def run(command, cwd=None):
            commands.append(command)
            raise ValueError("private-password-must-not-leak")

        with (
            patch.object(a, "run", side_effect=run),
            patch.object(
                a, "http", side_effect=ValueError("private-password-must-not-leak")
            ),
        ):
            values = a.checks(
                {
                    "server": {
                        "directory": "/fixture",
                        "project": "fixture",
                        "grafana_url": "http://fixture",
                    },
                    "gateway": {"python": "python3.13"},
                },
                ["server", "gateway", "node"],
            )
        self.assertNotIn("private-password", json.dumps(values))
        forbidden = {
            "up",
            "down",
            "start",
            "stop",
            "restart",
            "enable",
            "disable",
            "add",
            "delete",
            "set",
            "flush",
            "publish",
        }
        self.assertFalse(any(forbidden.intersection(command) for command in commands))

    def test_mqtt_auth_failure_and_invalid_trust(self):
        with tempfile.TemporaryDirectory() as tmp:
            password = Path(tmp) / "password"
            password.write_text("temporary-fixture-value")
            password.chmod(0o600)
            settings = {
                "host": "127.0.0.1",
                "port": 8883,
                "username": "fixture",
                "password_file": str(password),
                "tls": False,
            }
            connection = unittest.mock.MagicMock()
            connection.recv.return_value = b"\x20\x02\x00\x05"
            connection.__enter__.return_value = connection
            with patch.object(a.socket, "create_connection", return_value=connection):
                with self.assertRaises(ValueError):
                    a.mqtt_probe(settings)
            ca = Path(tmp) / "ca.crt"
            ca.write_text("not a certificate")
            with self.assertRaises(Exception):
                a.tls_probe({"host": "fixture", "port": 8884, "ca_file": str(ca)})


class PackageTests(unittest.TestCase):
    def test_activation_is_gated_and_conflicting_services_are_not_stopped(self):
        with patch.object(activation.subprocess, "run") as command:
            self.assertEqual(activation.activate(), activation.COMMANDS)
            command.assert_not_called()
            with self.assertRaises(ValueError):
                activation.activate(True)
            command.assert_not_called()
            with patch.object(activation.os, "geteuid", return_value=0):
                command.return_value = subprocess.CompletedProcess([], 0, "active", "")
                with self.assertRaises(ValueError):
                    activation.activate(True, activation.AUTHORIZATION, True, True)
                self.assertEqual(command.call_count, 1)
                self.assertEqual(
                    command.call_args.args[0][:2], ["systemctl", "is-active"]
                )

    def test_reviewed_activation_order_uses_mock_commands_only(self):
        calls = []

        def command(args, **kwargs):
            calls.append(args)
            return subprocess.CompletedProcess(
                args, 3 if args[1:2] == ["is-active"] else 0, "inactive", ""
            )

        with (
            patch.object(activation.os, "geteuid", return_value=0),
            patch.object(activation.subprocess, "run", side_effect=command),
            patch.object(activation, "run", return_value="synchronized"),
        ):
            activation.activate(True, activation.AUTHORIZATION, True, True)
        self.assertEqual(calls[-len(activation.COMMANDS) :], activation.COMMANDS)
        self.assertFalse(
            any("disconnect" in c or "reboot" in c or "flush" in c for c in calls)
        )

    def test_private_parent_protects_read_only_compose_secret(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "secret"
            path.write_text("temporary-fixture")
            path.chmod(0o444)
            self.assertEqual(a.secret(path), "temporary-fixture")
            Path(tmp).chmod(0o755)
            with self.assertRaises(ValueError):
                a.secret(path)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "root"
        self.root.mkdir()
        self.package = Path(self.tmp.name) / "package"
        shutil.copytree(ROOT / "deploy/m04/templates", self.package)
        for path in self.package.iterdir():
            text = path.read_text()
            import re

            text = (
                re.sub(r"REPLACE_[A-Z_]+", "reviewed", text)
                .replace("channel=reviewed", "channel=6")
                .replace("country_code=reviewed", "country_code=VN")
            )
            path.write_text(text)

    def test_dry_run_gate_install_and_conflict_preserve_state(self):
        state = self.root / "state.sqlite3"
        state.write_bytes(b"accepted-outbox-bytes")
        plan = i.plan(self.package, self.root)
        self.assertEqual(list(self.root.iterdir()), [state])
        with self.assertRaises(ValueError):
            i.install(self.package, self.root, plan["plan_sha256"], "wrong")
        with self.assertRaises(ValueError):
            i.install(self.package, self.root, "wrong", i.AUTHORIZATION)
        i.install(self.package, self.root, plan["plan_sha256"], i.AUTHORIZATION)
        self.assertEqual(state.read_bytes(), b"accepted-outbox-bytes")
        target = self.root / "etc/datn-node-network/hostapd.conf"
        target.write_text("existing manual AP")
        with self.assertRaises(ValueError):
            i.plan(self.package, self.root)
        self.assertEqual(target.read_text(), "existing manual AP")
        self.assertEqual(state.read_bytes(), b"accepted-outbox-bytes")

    def test_unresolved_and_symlink_refused(self):
        with self.assertRaises(ValueError):
            i.plan(ROOT / "deploy/m04/templates", self.root)
        (self.root / "etc").symlink_to(self.package, target_is_directory=True)
        with self.assertRaises(ValueError):
            i.plan(self.package, self.root)

    def test_firmware_integrity_missing_wrong_checksum_and_size(self):
        directory = Path(self.tmp.name) / "firmware"
        directory.mkdir()
        with self.assertRaises(FileNotFoundError):
            r.firmware(directory)
        lines = []
        for env in ("usb", "ota"):
            path = directory / "build" / env / "firmware.bin"
            path.parent.mkdir(parents=True)
            path.write_bytes(b"fixture-" + env.encode())
            lines.append(
                hashlib.sha256(path.read_bytes()).hexdigest()
                + "  .pio/build/"
                + env
                + "/firmware.bin"
            )
        (directory / "firmware-SHA256SUMS").write_text("\n".join(lines) + "\n")
        (directory / "resolved-packages.txt").write_text("fixture toolchain")
        self.assertEqual(set(r.firmware(directory)), {"usb", "ota"})
        (directory / "build/usb/firmware.bin").write_bytes(b"wrong")
        with self.assertRaises(ValueError):
            r.firmware(directory)

    def test_csv_types_and_malformed_output(self):
        self.assertEqual(
            a.csv_rows(
                "#datatype,string,string,long\n,result,_field,_value\n,,aqi,2\n"
            )[0]["_type"],
            "long",
        )
        with self.assertRaises(ValueError):
            a.csv_rows(",result,_field,_value\n,,aqi,2\n")


if __name__ == "__main__":
    unittest.main()
