import base64
import json
import os
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, ProxyHandler, build_opener

import pytest

from scripts.mock_gateway import telemetry
from test_integration import Peer, compose, stored, wait_for

ROOT = Path(__file__).resolve().parents[1]
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("RUN_INTEGRATION") != "1", reason="live Docker stack required"
    ),
]


def grafana(path, data=None, authenticated=True):
    headers = {"Content-Type": "application/json"}
    if authenticated:
        password = (ROOT / "secrets/grafana_password").read_text().strip()
        auth = base64.b64encode(
            (os.environ.get("GRAFANA_USERNAME", "admin") + ":" + password).encode()
        ).decode()
        headers["Authorization"] = "Basic " + auth
    request = Request(
        f"http://127.0.0.1:{os.environ.get('GRAFANA_PORT', '3000')}" + path,
        data=None if data is None else json.dumps(data).encode(),
        headers=headers,
    )
    with build_opener(ProxyHandler({})).open(request, timeout=30) as response:
        return json.load(response)


def test_provisioned_dashboard_datasource_and_all_queries():
    peer = Peer()
    try:
        first = telemetry("node_01")
        second = telemetry("node_01", first["timestamp"])
        third = telemetry("node_02", first["timestamp"])
        for obj in (first, second, third):
            peer.publish(json.dumps(obj))
        stored([o["message_id"] for o in (first, second, third)], 18)
    finally:
        peer.close()
    assert grafana("/api/datasources/uid/thesis-influx/health")["status"] == "OK"
    dashboard = grafana("/api/dashboards/uid/iot-thesis")
    assert dashboard["meta"]["provisioned"]
    panels = dashboard["dashboard"]["panels"]
    queries = [
        {
            **p["targets"][0],
            "refId": str(p["id"]),
            "intervalMs": 1000,
            "maxDataPoints": 200,
        }
        for p in panels
    ]
    now = int(time.time() * 1000)
    results = grafana(
        "/api/ds/query",
        {"queries": queries, "from": str(now - 900000), "to": str(now + 1000)},
    )["results"]
    assert len(results) == len(queries)
    for result in results.values():
        assert not result.get("error"), result
        assert result.get("frames"), result
        assert any(frame.get("data", {}).get("values") for frame in result["frames"])
    expected = {
        "temperature_c": 26.4,
        "humidity_pct": 61.5,
        "pressure_hpa": 1008.2,
        "aqi": 2,
        "tvoc_ppb": 150,
        "eco2_ppm": 500,
    }
    for panel in panels:
        if panel["type"] == "stat" and "source age" not in panel["title"]:
            field = next(
                k for k in expected if f'"{k}"' in panel["targets"][0]["query"]
            )
            numbers = [
                value
                for frame in results[str(panel["id"])]["frames"]
                for schema, values in zip(
                    frame["schema"]["fields"], frame["data"]["values"]
                )
                if schema["type"] == "number"
                for value in values
            ]
            assert expected[field] in numbers
    # No readings in a future event-time window: missing data must not become zero.
    empty = grafana(
        "/api/ds/query",
        {
            "queries": queries[:1],
            "from": str(now + 86400000),
            "to": str(now + 86460000),
        },
    )
    assert not any(
        values
        for frame in empty["results"][queries[0]["refId"]].get("frames", [])
        for values in frame.get("data", {}).get("values", [])
    )


def test_grafana_requires_login_and_hides_token():
    with pytest.raises(HTTPError) as exc:
        grafana("/api/dashboards/uid/iot-thesis", authenticated=False)
    assert exc.value.code == 401
    datasource = grafana("/api/datasources/uid/thesis-influx")
    assert datasource["secureJsonFields"]["token"]
    assert "secureJsonData" not in datasource or not datasource["secureJsonData"]
    assert datasource["readOnly"]


def test_service_tokens_are_scoped_and_setup_is_idempotent():
    # Strip all tokens before output leaves the container, including test failures.
    code = """import json,urllib.request,pathlib
t=pathlib.Path('/run/secrets/influx_token').read_text().strip()
r=urllib.request.Request('http://influxdb:8086/api/v2/authorizations',headers={'Authorization':'Token '+t})
d=json.load(urllib.request.build_opener(urllib.request.ProxyHandler({})).open(r))
print(json.dumps([{k:a[k] for k in ('id','description','permissions','status')} for a in d['authorizations']]))
"""
    before = compose(
        "run", "--rm", "--no-deps", "--entrypoint", "python", "influx-setup", "-c", code
    )
    compose("run", "--rm", "--no-deps", "influx-setup")
    after = compose(
        "run", "--rm", "--no-deps", "--entrypoint", "python", "influx-setup", "-c", code
    )
    assert len(json.loads(before)) == len(json.loads(after))
    for item in json.loads(after):
        if item["description"].startswith("datn-"):
            role = (
                "read" if item["description"].startswith("datn-grafana-") else "write"
            )
            assert len(item["permissions"]) == 1
            assert item["permissions"][0]["action"] == role
            assert item["permissions"][0]["resource"]["id"]
    # Exercise permissions against the real API using each mounted service token.
    code = """import urllib.request, urllib.error, urllib.parse, pathlib, os, json
token=pathlib.Path('/tokens/consumer/token').read_text().strip()
url='http://influxdb:8086/api/v2/query?'+urllib.parse.urlencode({'org':os.environ['INFLUX_ORG']})
data=json.dumps({'query':'from(bucket: '+json.dumps(os.environ['INFLUX_BUCKET'])+') |> range(start: -1h)'}).encode()
req=urllib.request.Request(url,data=data,headers={'Authorization':'Token '+token,'Content-Type':'application/json'})
try:
 urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req)
except urllib.error.HTTPError as exc:
 assert exc.code in (401,403,404), exc.code
else:
 raise AssertionError('write-only token could read telemetry')
"""
    compose("exec", "-T", "consumer", "python", "-c", code)
    readonly = """import urllib.request, urllib.error, urllib.parse, pathlib, os
token=pathlib.Path('/tokens/grafana/token').read_text().strip()
url='http://influxdb:8086/api/v2/write?'+urllib.parse.urlencode({'org':os.environ['INFLUX_ORG'],'bucket':os.environ['INFLUX_BUCKET'],'precision':'ns'})
req=urllib.request.Request(url,data=b'denied value=1i 1',headers={'Authorization':'Token '+token})
try:
 urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req)
except urllib.error.HTTPError as exc:
 assert exc.code in (401,403), exc.code
else:
 raise AssertionError('read-only Grafana token could write telemetry')
"""
    compose(
        "run",
        "--rm",
        "--no-deps",
        "--entrypoint",
        "python",
        "influx-setup",
        "-c",
        readonly,
    )


def test_consumer_status_snapshot():
    def current():
        status = json.loads(
            compose("exec", "-T", "consumer", "python", "-m", "server.status")
        )
        return (
            status
            if status["mqtt_ready"] and status["snapshot_age_seconds"] < 20
            else None
        )

    status = wait_for(current)
    assert status["delivered"] > 0
    assert status["pending"] == 0
    assert status["quarantined"] >= 0
    assert "token" not in json.dumps(status)
