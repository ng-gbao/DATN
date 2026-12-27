"""Reconcile historical M12 broker stops. Run from repository root."""
import csv
import json
import hashlib
from collections import Counter
from pathlib import Path

root = Path('../DATN-evidence/Gateway/.local/reports/m12-resume-20261221')
out = Path('../DATN-evidence/M15-Lite')
out.mkdir(exist_ok=True)
checks = {}

def read(path):
    data = path.read_bytes()
    checks[str(path)] = hashlib.sha256(data).hexdigest()
    return data.decode().splitlines()

def events(name):
    return list(map(json.loads,read(folder/(name+'.jsonl'))))

def save(path, rows):
    with path.open('w') as f:
        w = csv.DictWriter(f,rows[0],lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    read(path)

summary = []
details = []
for name in ('07-m2-outage','08-m2-restart'):
    folder = root/'evidence'/name
    phase = {x['event']:x['utc_ns'] for x in events('phases')}
    pub = [x for x in events('publisher') if x['event']=='source_attempt']
    gateway = events('gateway-trace')
    server = events('server-trace')
    ids = {x['application_id'] for x in pub}
    assert len(ids)==len(pub)==350
    db = {x[-1] for x in csv.reader(read(folder/'influx.csv')) if x and len(x[-1])==36}
    assert ids==db
    counts = {}
    times = {}
    for stage in ('outbox_commit','forward_cleanup_commit','server_commit','server_subscriber_ack','influx_http_success','inbox_delivered_commit'):
        records = [x for x in gateway+server if x['event']==stage]
        counts[stage] = Counter(x['application_id'] for x in records)
        assert counts[stage].keys()==ids
        times[stage] = {x['application_id']:x['utc_ns'] for x in reversed(records)}
    def pending(t):
        return {i for i in ids if times['outbox_commit'][i]<=t<times['forward_cleanup_commit'][i]}
    gap = {i for i in ids if times["forward_cleanup_commit"][i]<=phase["outage_stop_requested"]<times["server_commit"][i]}
    before = pending(phase['outage_stop_requested'])
    after = pending(phase['outage_end'])
    for uid in sorted(ids):
        details.append(dict(run=gateway[0]['run_id'],uuid=uid,pending_request=uid in before,
            pending_end=uid in after,stored=uid in db,**{k:v[uid] for k,v in counts.items()}))
    summary.append(dict(run=gateway[0]['run_id'],outage_s=(phase['outage_end']-phase['outage_start'])/1e9,
        cleanup_without_server_commit=len(gap),pending_request=len(before),pending_end=len(after),stored=len(db),missing=len(ids-db),
        extra_commits=counts['server_commit'].total()-len(ids),
        extra_http=counts['influx_http_success'].total()-len(ids)))
save(out/'recovery_uuid.csv',details)
save(Path('docs/M15/m15_recovery.csv'),summary)
read(Path(__file__))
read(root/'tools/runner.py')
(out/'recovery_manifest.json').write_text(json.dumps(checks,indent=2))
print(summary)
