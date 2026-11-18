"""Operational lifecycle, only in the owned fresh --m04 --rehearsal project."""

import json
import os
import subprocess
import sys

import pytest
from test_grafana import grafana
from test_integration import ROOT, compose, query, stored, wait_for
from test_m04_pipeline import GatewayProcess, source

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("RUN_DEPLOYMENT_REHEARSAL") != "1",
        reason="requires explicit isolated deployment rehearsal",
    ),
]


def test_owned_service_replacement_shutdown_and_persistent_data():
    project = os.environ["COMPOSE_PROJECT_NAME"]
    assert project.startswith("datn-verify-") and ROOT.name == project
    settings = json.loads(compose("config", "--format", "json"))
    assert settings["name"] == project
    names = [v["name"] for v in settings["volumes"].values()]
    assert all(n.startswith(project + "_") for n in names)

    def volumes():
        return json.loads(
            subprocess.check_output(["docker", "volume", "inspect", *names], text=True)
        )

    before = volumes()
    assert all(v["Labels"]["com.docker.compose.project"] == project for v in before)
    obj = source()
    gateway = GatewayProcess()

    def event_rows(rows):
        # Flux range metadata (_stop) changes on each query, unlike stored data.
        return sorted(
            (
                tuple(
                    sorted(
                        (k, v)
                        for k, v in row.items()
                        if k not in ("_start", "_stop", "table", "result", "")
                    )
                )
                for row in rows
            )
        )

    try:
        gateway.send(obj)
        rows = stored([obj["message_id"]], len(obj["measurements"]) + 3)
        wait_for(lambda: not gateway.pending())
        sys.path.insert(0, os.environ["M04_OPERATOR_ROOT"])
        from deploy.m04.acceptance import checks

        config = {
            "server": {
                "directory": str(ROOT),
                "project": project,
                "expected_host_port": int(os.environ["MQTT_PORT"]),
                "bucket": os.environ["INFLUX_BUCKET"],
                "grafana_url": "http://127.0.0.1:" + os.environ["GRAFANA_PORT"],
                "grafana_username": "admin",
                "grafana_password_file": str(ROOT / "secrets/grafana_password"),
                "mqtt": {
                    "host": "localhost",
                    "port": int(os.environ["MQTT_PORT"]),
                    "ca_file": str(ROOT / "secrets/ca.crt"),
                    "username": "gateway",
                    "password_file": str(ROOT / "secrets/gateway_password"),
                },
            },
            "gateway": {"events_file": str(gateway.root / ".local/logs/m04.jsonl")},
        }
        results = checks(
            config,
            ["server", "e2e"],
            obj["device_id"],
            obj["message_id"],
            obj["timestamp"],
        )
        assert all(r["status"] == "PASS" for r in results), json.dumps(results, indent=2)
    finally:
        gateway.stop()

    # Replacing service containers models a software upgrade without resetting state.
    compose(
        "up", "-d", "--no-build", "--force-recreate", "--wait", "--wait-timeout", "180"
    )
    assert event_rows(query([obj["message_id"]])) == event_rows(rows)
    assert grafana("/api/health")["database"] == "ok"
    assert grafana("/api/dashboards/uid/m04-telemetry")["dashboard"]["panels"]

    # Full clean shutdown/recreation keeps accepted rows and the original volumes.
    compose("down", "--remove-orphans")
    assert not compose("ps", "--all", "--quiet").strip()
    assert {v["Name"]: v["CreatedAt"] for v in volumes()} == {
        v["Name"]: v["CreatedAt"] for v in before
    }
    compose("up", "-d", "--no-build", "--wait", "--wait-timeout", "180")
    assert event_rows(query([obj["message_id"]])) == event_rows(rows)
    assert "healthy" in compose("ps", "--format", "{{.Health}}", "consumer")
    gateway = GatewayProcess()
    try:
        prior = gateway.reason("REPLAY_DETECTED")
        gateway.send(obj)
        wait_for(lambda: gateway.reason("REPLAY_DETECTED") > prior)
        assert event_rows(query([obj["message_id"]])) == event_rows(rows)
    finally:
        gateway.stop()
