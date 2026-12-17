"""Query only the isolated bucket and export the actual typed Influx fields."""
from pathlib import Path
from urllib.request import Request, build_opener, ProxyHandler
import json

token=Path("/runtime/influx-token").read_text().strip()
query='from(bucket:"qualification") |> range(start:-1h) |> filter(fn:(r)=>r._measurement=="telemetry")'
body=json.dumps(dict(query=query, dialect=dict(annotations=["datatype","group","default"]))).encode()
req=Request("http://influx:8086/api/v2/query?org=m10",data=body,
            headers={"Authorization":"Token "+token,"Content-Type":"application/json","Accept":"application/csv"})
with build_opener(ProxyHandler({})).open(req,timeout=20) as reply:
    print(reply.read().decode(),end="")
