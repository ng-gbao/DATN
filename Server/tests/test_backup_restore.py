import json
import os
import subprocess
import sys
import uuid

import pytest

import test_integration
from scripts.verify import free_port
from test_grafana import grafana
from test_integration import Peer, ROOT, stored, telemetry

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("RUN_INTEGRATION") != "1", reason="live Docker stack required"
    ),
]


def test_offline_backup_and_restore_into_new_project(monkeypatch):
    objects = [telemetry("node_01"), telemetry("node_02")]
    peer = Peer()
    try:
        for obj in objects:
            peer.publish(json.dumps(obj))
        stored([o["message_id"] for o in objects], 12)
    finally:
        peer.close()
    uid = "restore-" + uuid.uuid4().hex[:12]
    grafana(
        "/api/dashboards/db",
        {
            "dashboard": {
                "uid": uid,
                "title": "Disposable restore verification",
                "schemaVersion": 41,
                "panels": [],
            },
            "overwrite": False,
        },
    )
    directory = ROOT / "work" / uid
    subprocess.run(
        [sys.executable, "-m", "scripts.backup", "backup", str(directory)],
        cwd=ROOT,
        check=True,
    )
    target = "datn-restore-" + uuid.uuid4().hex[:10]
    env = {
        **os.environ,
        "COMPOSE_PROFILES": "",
        "MQTT_PORT": str(free_port()),
        "GRAFANA_PORT": str(free_port()),
    }
    compose = ["docker", "compose", "-p", target]
    try:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "scripts.backup",
                "restore",
                str(directory),
                "--project",
                target,
            ],
            cwd=ROOT,
            env=env,
            check=True,
        )
        subprocess.run(
            [*compose, "up", "-d", "--no-build", "--wait", "--wait-timeout", "180"],
            cwd=ROOT,
            env=env,
            check=True,
        )
        with monkeypatch.context() as patch:
            patch.setenv("GRAFANA_PORT", env["GRAFANA_PORT"])
            patch.setattr(test_integration, "PORT", int(env["MQTT_PORT"]))
            assert grafana("/api/dashboards/uid/" + uid)["dashboard"]["uid"] == uid
            assert (
                grafana("/api/datasources/uid/thesis-influx/health")["status"] == "OK"
            )
            peer = Peer()
            try:
                for obj in objects:
                    peer.publish(
                        json.dumps({**obj, "message_id": obj["message_id"].upper()})
                    )
            finally:
                peer.close()
            ids = [o["message_id"] for o in objects]
            sql = "import sqlite3,json,sys; c=sqlite3.connect('/state/inbox.sqlite3'); ids=json.loads(sys.argv[1]); print(c.execute('SELECT count(*) FROM inbox WHERE message IN (?,?) AND delivered=1',ids).fetchone()[0])"
            count = subprocess.check_output(
                [
                    *compose,
                    "exec",
                    "-T",
                    "consumer",
                    "python",
                    "-c",
                    sql,
                    json.dumps(ids),
                ],
                cwd=ROOT,
                env=env,
                text=True,
            )
            assert count.strip() == "2"
            result = grafana(
                "/api/ds/query",
                {
                    "from": "now-1h",
                    "to": "now",
                    "queries": [
                        {
                            "refId": "A",
                            "datasource": {"uid": "thesis-influx", "type": "influxdb"},
                            "query": f'from(bucket: v.defaultBucket) |> range(start: -1h) |> filter(fn:(r)=> r._field == "source_message_id" and contains(value:r.message_id,set:{json.dumps(ids)})) |> group() |> count()',
                            "intervalMs": 1000,
                            "maxDataPoints": 10,
                        }
                    ],
                },
            )
            frames = result["results"]["A"]["frames"]
            assert any(
                2 in values for frame in frames for values in frame["data"]["values"]
            )
    finally:
        subprocess.run(
            [*compose, "down", "--remove-orphans"], cwd=ROOT, env=env, check=True
        )
