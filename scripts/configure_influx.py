"""Idempotent one-shot setup of bucket-scoped service authorizations."""

import json
import os
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

from server.mqtt import secret


def configure():
    endpoint = os.environ["INFLUX_URL"].rstrip("/")
    token = secret("INFLUX_TOKEN")
    http = build_opener(ProxyHandler({}))

    def api(path, data=None):
        request = Request(
            endpoint + "/api/v2/" + path,
            data=None if data is None else json.dumps(data).encode(),
            headers={
                "Authorization": "Token " + token,
                "Content-Type": "application/json",
            },
        )
        with http.open(request, timeout=15) as response:
            return json.load(response)

    orgs = api("orgs?" + urlencode({"org": os.environ["INFLUX_ORG"]}))["orgs"]
    if len(orgs) != 1:
        raise RuntimeError("configured Influx organization not found")
    org = orgs[0]["id"]
    buckets = api(
        "buckets?" + urlencode({"orgID": org, "name": os.environ["INFLUX_BUCKET"]})
    )["buckets"]
    if len(buckets) != 1:
        raise RuntimeError("configured Influx bucket not found")
    bucket = buckets[0]["id"]
    existing = api("authorizations?" + urlencode({"orgID": org}))["authorizations"]
    for role, action in (("consumer", "write"), ("grafana", "read")):
        description = f"datn-{role}-{bucket}"
        permissions = [
            {
                "action": action,
                "resource": {"type": "buckets", "id": bucket, "orgID": org},
            }
        ]
        matches = [
            a
            for a in existing
            if a["description"] == description
            and a["status"] == "active"
            and len(a["permissions"]) == 1
            and a["permissions"][0]["action"] == action
            and all(
                a["permissions"][0]["resource"].get(k) == v
                for k, v in permissions[0]["resource"].items()
            )
        ]
        authorization = (
            matches[0]
            if matches
            else api(
                "authorizations",
                {"orgID": org, "description": description, "permissions": permissions},
            )
        )
        directory = Path("/tokens") / role
        temporary = directory / "token.tmp"
        temporary.write_text(authorization["token"] + "\n")
        temporary.chmod(0o444)
        temporary.replace(directory / "token")
    print(
        "Bucket-scoped consumer write and Grafana read tokens configured; no token values logged."
    )


if __name__ == "__main__":
    configure()
