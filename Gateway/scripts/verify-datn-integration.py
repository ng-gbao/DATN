"""Bounded live Milestone 02 checks. Adds telemetry; never resets persistent data.

Run from Gateway with PYTHONPATH=src .venv/bin/python scripts/verify-datn-integration.py.
Requires the installed datn-server profile and sibling Server/ stack.
Restarts only gateway processing and DATN Mosquitto, with no traffic during outage.
All credentials stay in memory; evidence contains telemetry and reason codes only.
"""
import base64
import csv
import hashlib
import io
import json
import os
import random
import socket
import ssl
import subprocess
import sys
import threading
import time
import uuid
from collections import Counter
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.request import Request, ProxyHandler, build_opener

import paho.mqtt.client as mqtt
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gateway.config import load, server_tls
from scripts.node import payload

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT.parent / 'Server'
RUN = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
OUT = ROOT / '.local/reports' / ('milestone02-' + RUN)
OUT.mkdir(mode=0o700, parents=True)
os.umask(0o077)
RESULT = {'run': RUN, 'tests': [], 'commands': [], 'outcome': 'RUNNING'}
CREDS = json.loads((ROOT / '.local/runtime/credentials.json').read_text())
CLIENTS = []
SOURCES = {}
ATTEMPTS = []
LOG = ROOT / '.local/logs/integration-gateway.jsonl'
OFFSET = LOG.stat().st_size if LOG.exists() else 0


def save(name, value):
    (OUT / name).write_text(json.dumps(value, indent=2) + '\n')


def command(args, cwd=ROOT):
    RESULT['commands'].append(args)
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=60)
    if r.returncode:
        # Do not dump arbitrary subprocess output on failure.
        raise RuntimeError('command failed: ' + ' '.join(args[:5]))
    return r.stdout


def compose(*args):
    return command(['docker', 'compose', *args], SERVER)


def wait(check, seconds=25):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        value = check()
        if value:
            return value
        time.sleep(.1)
    raise AssertionError('bounded condition timed out')


def test(name, evidence):
    RESULT['tests'].append({'name': name, 'status': 'PASS', 'evidence': evidence})
    save('result.json', RESULT)
    print(json.dumps({'test': name, 'status': 'PASS', 'evidence': evidence}), flush=True)


def events():
    if not LOG.exists():
        return []
    with LOG.open() as f:
        f.seek(OFFSET)
        return [json.loads(line) for line in f if line.strip()]


def reason_counts():
    counts = Counter()
    for e in events():
        counts[e['reason_code']] += e.get('count', 1)
    return counts


def ready():
    try:
        return json.loads((LOG.with_suffix('.summary.json')).read_text())['health']['status'] == 'ready'
    except (FileNotFoundError, json.JSONDecodeError, KeyError):
        return False


def rows():
    # Token expands only inside the container, never in tool arguments or evidence.
    flux = 'from(bucket: "telemetry") |> range(start: 0) |> filter(fn: (r) => r._measurement == "telemetry")'
    raw = compose('exec', '-T', 'influxdb', 'sh', '-c',
                  'exec influx query --raw --org "$DOCKER_INFLUXDB_INIT_ORG" --token "$(cat /run/secrets/influx_token)" "$1"', 'sh', flux)
    result, header = [], None
    for row in csv.reader(io.StringIO(raw)):
        if not row or row[0].startswith('#'):
            continue
        if '_field' in row:
            header = row
        elif header:
            result.append(dict(zip(header, row)))
    return result


def canonical(row):
    return tuple(row[k] for k in ('_time', '_field', '_value', 'device_id', 'gateway_id', 'message_id'))


def db_ready(ids):
    current = rows()
    return current if {r['message_id'] for r in current} >= set(ids) else None


class Peer:
    def __init__(self, user, password, server=False):
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                                  client_id='m02-' + uuid.uuid4().hex, protocol=mqtt.MQTTv311)
        self.client.reconnect_delay_set(1, 4)
        if user is not None:
            self.client.username_pw_set(user, password)
        if server:
            self.client.tls_set_context(ssl.create_default_context(cafile=str(SERVER / 'secrets/ca.crt')))
        self.connected = threading.Event()
        self.subscribed = threading.Event()
        self.messages = []
        self.reason = None
        def connect(c, u, flags, reason, properties):
            self.reason = reason
            self.connected.set()
            if not reason.is_failure and getattr(self, 'topic', None):
                c.subscribe(self.topic, qos=1)
        self.client.on_connect = connect
        self.client.on_subscribe = lambda *args: self.subscribed.set()
        self.client.on_message = lambda c, u, m: self.messages.append(
            {'topic': m.topic, 'raw': m.payload.decode('utf-8', errors='replace'), 'qos': m.qos, 'retain': m.retain})
        self.client.connect('127.0.0.1', 8884 if server else 1883, 20)
        self.client.loop_start()
        CLIENTS.append(self)
        assert self.connected.wait(5), 'MQTT CONNACK timeout'

    def subscribe(self, topic):
        self.topic = topic
        self.subscribed.clear()
        self.client.subscribe(topic, qos=1)
        assert self.subscribed.wait(5), 'MQTT SUBACK timeout'

    def publish(self, data, topic='gateway/forward'):
        info = self.client.publish(topic, data, qos=1, retain=False)
        info.wait_for_publish(5)
        assert info.is_published(), 'PUBACK timeout'

    def close(self):
        self.client.disconnect()
        self.client.loop_stop()


def fresh(device='node_01'):
    obj = json.loads(payload(device, random.Random(uuid.uuid4().int)))
    obj['measurements'] = ({'temperature_c': 26.4, 'humidity_pct': 61.5, 'pressure_hpa': 1008.2}
                           if device == 'node_01' else {'aqi': 2, 'tvoc_ppb': 140, 'eco2_ppm': 710})
    return obj


def send(peer, obj, name, topic=None):
    raw = obj if isinstance(obj, (str, bytes)) else json.dumps(obj)
    ATTEMPTS.append({'case': name, 'topic': topic or 'node/node_01/data', 'payload': raw.decode() if isinstance(raw, bytes) else raw})
    peer.publish(raw, topic or 'node/node_01/data')


def accepted(peer, obj, name, observer):
    send(peer, obj, name, 'node/' + obj['device_id'] + '/data')
    mid = obj['message_id'].lower()
    wait(lambda: any(e.get('message_id') == mid and e['reason_code'] == 'FORWARDED_CONFIRMED' for e in events()))
    wait(lambda: any(json.loads(m['raw'])['message_id'].lower() == mid for m in observer.messages))
    SOURCES[mid] = obj


def grafana(path, data=None):
    password = (SERVER / 'secrets/grafana_password').read_text().strip()
    auth = base64.b64encode(('admin:' + password).encode()).decode()
    request = Request('http://127.0.0.1:3000' + path,
                      data=None if data is None else json.dumps(data).encode(),
                      headers={'Authorization': 'Basic ' + auth, 'Content-Type': 'application/json'})
    with build_opener(ProxyHandler({})).open(request, timeout=30) as r:
        return json.load(r)


def main():
    wait(ready)
    baseline = rows()
    save('baseline-influx.json', baseline)
    save('baseline-compose.json', [json.loads(line) for line in compose('ps', '--format', 'json').splitlines()])
    save('baseline-consumer.json', json.loads(compose('exec', '-T', 'consumer', 'python', '-m', 'server.status')))
    test('baseline', {'stored_messages': len({r['message_id'] for r in baseline}), 'field_rows': len(baseline)})

    section = load('config/datn-server.toml')['server_mqtt']
    ctx = server_tls(section)
    assert ctx.check_hostname and ctx.verify_mode == ssl.CERT_REQUIRED
    assert hashlib.sha256(Path(section['ca_cert_path']).read_bytes()).digest() == hashlib.sha256((SERVER / 'secrets/ca.crt').read_bytes()).digest()
    with socket.create_connection(('127.0.0.1', 8884), timeout=5) as sock:
        with ctx.wrap_socket(sock, server_hostname='127.0.0.1') as tls:
            tls_info = {'version': tls.version(), 'cipher': tls.cipher()[0], 'SAN': tls.getpeercert()['subjectAltName']}
    for name, ca, hostname in [('wrong_CA', ROOT / '.local/runtime/mock-ca.crt', '127.0.0.1'),
                                ('wrong_hostname', SERVER / 'secrets/ca.crt', 'invalid.milestone02.test')]:
        try:
            with socket.create_connection(('127.0.0.1', 8884), timeout=5) as sock:
                with ssl.create_default_context(cafile=str(ca)).wrap_socket(sock, server_hostname=hostname):
                    pass
        except ssl.SSLCertVerificationError:
            test(name, 'SSLCertVerificationError (expected)')
        else:
            raise AssertionError('invalid TLS peer accepted')
    test('TLS_verified', tls_info)

    observer = Peer('consumer', (SERVER / 'secrets/consumer_password').read_text().strip(), True)
    observer.subscribe('gateway/forward')
    local_watch = Peer('gateway_local', CREDS['gateway_local'])
    local_watch.subscribe('node/+/data')
    nodes = {d: Peer(d, CREDS[d]) for d in ('node_01', 'node_02')}
    for server in (False, True):
        for user, password in [(None, None), ('gateway' if server else 'node_01', 'intentionally-invalid-m02'), ('unknown_m02', 'invalid-m02')]:
            bad = Peer(user, password, server)
            assert bad.reason.is_failure
            bad.close()
    test('authentication', {'refused_connections': 6, 'brokers': [1883, 8884]})

    # Existing mock CLI, one publish per device; no deterministic UUID reuse.
    for device in nodes:
        seed = uuid.uuid4().int % (2**32)
        mid = json.loads(payload(device, random.Random(seed)))['message_id']
        command([str(ROOT / '.venv/bin/python'), '-m', 'scripts.node', '--device', device, '--seed', str(seed), '--count', '1', '--rate', '5'])
        wait(lambda: any(json.loads(m['raw'])['message_id'] == mid for m in observer.messages))
        forward = next(json.loads(m['raw']) for m in observer.messages if json.loads(m['raw'])['message_id'] == mid)
        SOURCES[mid] = {k: forward[k] for k in ('device_id', 'message_id', 'timestamp', 'measurements')}
    test('existing_mock_publishers', {'devices': list(nodes), 'messages': 2})
    first = fresh()
    accepted(nodes['node_01'], first, 'BME280_full', observer)
    second = fresh('node_02')
    accepted(nodes['node_02'], second, 'ENS160_full', observer)
    test('both_sensor_sets', {'BME280': first['message_id'], 'ENS160': second['message_id']})

    denied = fresh('node_02')
    local_before = len(local_watch.messages)
    send(nodes['node_01'], denied, 'local_cross_topic_ACL', 'node/node_02/data')
    time.sleep(.5)
    assert len(local_watch.messages) == local_before
    nodes['node_01'].subscribe('node/+/data')
    probe = fresh('node_02')
    accepted(nodes['node_02'], probe, 'node_read_ACL_probe', observer)
    assert not nodes['node_01'].messages
    test('local_ACL', {'cross_topic_delivered': 0, 'node_subscription_delivered': 0, 'denied_id': denied['message_id']})

    invalid_ids = [denied['message_id']]
    def reject(name, obj, expected, raw=None):
        time.sleep(.24)
        before = reason_counts()[expected]
        invalid_ids.append(obj['message_id'])
        send(nodes['node_01'], raw if raw is not None else obj, name)
        wait(lambda: reason_counts()[expected] == before + 1)
        test(name, expected)
    obj = fresh(); obj['device_id'] = 'node_02'
    reject('identity_mismatch', obj, 'DEVICE_ID_MISMATCH')
    obj = fresh(); reject('malformed_JSON', obj, 'INVALID_JSON', json.dumps(obj)[:-1])
    for name, edit in [('missing_field', lambda o: o.pop('timestamp')),
                        ('wrong_type', lambda o: o['measurements'].update(temperature_c='26')),
                        ('out_of_range', lambda o: o['measurements'].update(temperature_c=999)),
                        ('boolean', lambda o: o['measurements'].update(temperature_c=True)),
                        ('extra_field', lambda o: o.update(extra=1))]:
        obj = fresh(); edit(obj); reject(name, obj, 'SCHEMA_INVALID')
    obj = fresh(); obj['measurements'] = {'aqi': 2}; reject('wrong_sensor', obj, 'SENSOR_FIELDS_NOT_ALLOWED')
    obj = fresh(); reject('duplicate_JSON_key', obj, 'INVALID_JSON', json.dumps(obj)[:-1] + ',"device_id":"node_01"}')
    for constant in ('NaN', 'Infinity'):
        obj = fresh(); reject(constant, obj, 'INVALID_JSON', json.dumps(obj).replace('26.4', constant))
    obj = fresh(); obj['padding'] = 'x' * 2100; reject('oversize', obj, 'PAYLOAD_TOO_LARGE')
    for name, delta in [('stale', -180), ('future', 90)]:
        obj = fresh(); obj['timestamp'] = (datetime.now(timezone.utc) + timedelta(seconds=delta)).isoformat().replace('+00:00', 'Z')
        reject(name, obj, 'TIMESTAMP_OUT_OF_WINDOW')

    before = reason_counts()['REPLAY_DETECTED']
    send(nodes['node_01'], first, 'replay')
    wait(lambda: reason_counts()['REPLAY_DETECTED'] == before + 1)
    # Real service restart: replay SQLite and original source time stay intact.
    pid_before = command(['systemctl', '--user', 'show', 'simugw-processing', '-p', 'MainPID', '--value']).strip()
    command(['systemctl', '--user', 'restart', 'simugw-processing'])
    wait(lambda: command(['systemctl', '--user', 'show', 'simugw-processing', '-p', 'MainPID', '--value']).strip() not in ('0', pid_before))
    time.sleep(.8); wait(ready)
    send(nodes['node_01'], {**first, 'message_id': first['message_id'].upper()}, 'replay_after_restart_uppercase')
    wait(lambda: reason_counts()['REPLAY_DETECTED'] == before + 2)
    test('persistent_replay', {'rejected': 2, 'stored_id': first['message_id']})

    time.sleep(2.2)  # Refill the ten-token bucket, then a single bounded burst.
    burst = [fresh() for _ in range(20)]
    before = reason_counts()
    start = time.monotonic()
    infos = []
    for obj in burst:
        ATTEMPTS.append({'case': 'bounded_burst', 'topic': 'node/node_01/data', 'payload': json.dumps(obj)})
        infos.append(nodes['node_01'].client.publish('node/node_01/data', json.dumps(obj), qos=1, retain=False))
    for info in infos:
        info.wait_for_publish(5); assert info.is_published()
    independent = fresh('node_02')
    accepted(nodes['node_02'], independent, 'independent_node_during_burst', observer)
    wait(lambda: (reason_counts()['ACCEPTED'] - before['ACCEPTED'] + reason_counts()['RATE_LIMIT_EXCEEDED'] - before['RATE_LIMIT_EXCEEDED']) == 21)
    counts = reason_counts()
    rejected = counts['RATE_LIMIT_EXCEEDED'] - before['RATE_LIMIT_EXCEEDED']
    assert rejected > 0
    accepted_ids = {e.get('message_id') for e in events() if e['reason_code'] == 'ACCEPTED'}
    for obj in burst:
        if obj['message_id'] in accepted_ids:
            SOURCES[obj['message_id']] = obj
        else:
            invalid_ids.append(obj['message_id'])
    test('bounded_rate_limit', {'sent_node_01': 20, 'accepted_node_01': 20-rejected, 'rejected_node_01': rejected,
                                'node_02_accepted': 1, 'burst_seconds': round(time.monotonic()-start, 3)})

    upstream = Peer('gateway', (SERVER / 'secrets/gateway_password').read_text().strip(), True)
    upstream.subscribe('gateway/forward')
    # Consumer role cannot publish; gateway cannot read its own permitted topic.
    bogus = {**fresh(), 'gateway_id': 'gw_01', 'processed_at': datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')}
    invalid_ids.append(bogus['message_id'])
    observer.publish(json.dumps(bogus))
    valid = fresh('node_02')
    accepted(nodes['node_02'], valid, 'server_gateway_read_ACL_probe', observer)
    time.sleep(.5)
    assert not upstream.messages
    assert all(json.loads(m['raw'])['message_id'] != bogus['message_id'] for m in observer.messages)
    test('server_ACL', {'consumer_publish_delivered': 0, 'gateway_read_delivered': 0, 'denied_id': bogus['message_id']})

    # Replay identical ID at Server with modified readings/case; first payload wins.
    original_forward = next(json.loads(m['raw']) for m in observer.messages if json.loads(m['raw'])['message_id'] == first['message_id'])
    duplicate = {**original_forward, 'message_id': first['message_id'].upper(), 'measurements': {'temperature_c': 80}}
    upstream.publish(json.dumps(duplicate))
    upstream.publish(json.dumps(duplicate))
    time.sleep(.7)
    consumer_logs = compose('logs', '--no-color', '--since', RUN[:4]+'-'+RUN[4:6]+'-'+RUN[6:8]+'T'+RUN[9:11]+':'+RUN[11:13]+':'+RUN[13:15]+'Z', 'consumer')
    assert consumer_logs.count('DUPLICATE device=node_01 message=' + first['message_id']) == 2
    test('server_duplicate_handling', {'duplicate_publications': 2, 'duplicate_log_entries': 2})

    # Pause test traffic while restarting only the upstream MQTT broker.
    upstream.close()
    node_pid = command(['systemctl', '--user', 'show', 'simugw-local', '-p', 'MainPID', '--value']).strip()
    processing_pid = command(['systemctl', '--user', 'show', 'simugw-processing', '-p', 'MainPID', '--value']).strip()
    reconnect_start = time.monotonic()
    compose('restart', 'mosquitto')
    wait(lambda: all(s['Health'] == 'healthy' for s in [json.loads(line) for line in compose('ps', '--format', 'json').splitlines()]), 40)
    wait(ready)
    assert command(['systemctl', '--user', 'show', 'simugw-processing', '-p', 'MainPID', '--value']).strip() == processing_pid
    assert command(['systemctl', '--user', 'show', 'simugw-local', '-p', 'MainPID', '--value']).strip() == node_pid
    # Observer reconnects/resubscribes; await its subscription before new telemetry.
    observer.subscribe('gateway/forward')
    recovery = fresh('node_02')
    accepted(nodes['node_02'], recovery, 'post_broker_reconnect', observer)
    test('upstream_reconnect', {'gateway_pid_unchanged': True, 'local_broker_pid_unchanged': True,
                                'recovery_seconds': round(time.monotonic()-reconnect_start, 3), 'id': recovery['message_id']})

    # Fresh complete readings make all provisioned stat/history/metadata queries useful.
    time.sleep(2.2)
    for device in nodes:
        accepted(nodes[device], fresh(device), 'final_dashboard_sample', observer)
    current = wait(lambda: db_ready(SOURCES))
    forwarded = {}
    for m in observer.messages:
        obj = json.loads(m['raw'])
        mid = obj['message_id'].lower()
        if mid in SOURCES and mid not in forwarded:
            assert set(obj) == {'gateway_id', 'device_id', 'message_id', 'timestamp', 'processed_at', 'measurements'}
            assert m['qos'] == 1 and not m['retain']
            assert obj['gateway_id'] == 'gw_01'
            for k, value in SOURCES[mid].items():
                assert obj[k] == value
            forwarded[mid] = obj
    assert set(forwarded) == set(SOURCES)
    own_rows = [r for r in current if r['message_id'] in SOURCES]
    for mid, obj in forwarded.items():
        own = {r['_field']: r for r in own_rows if r['message_id'] == mid}
        assert set(own) == set(obj['measurements']) | {'source_message_id', 'source_timestamp', 'processed_at'}
        assert len([r for r in own_rows if r['message_id'] == mid]) == len(own)
        for key, value in obj['measurements'].items():
            assert float(own[key]['_value']) == value
        assert own['processed_at']['_value'] == obj['processed_at']
        assert own['source_timestamp']['_value'] == obj['timestamp']
        assert own['source_message_id']['_value'] == obj['message_id']
        for r in own.values():
            assert r['device_id'] == obj['device_id']
            assert base64.urlsafe_b64decode(r['gateway_id'][4:]).decode() == obj['gateway_id']
            assert datetime.fromisoformat(r['_time']) == datetime.fromisoformat(obj['timestamp'])
    assert not {r['message_id'] for r in current} & set(invalid_ids)
    assert set(map(canonical, baseline)) <= set(map(canonical, current))
    test('exact_contract_and_persistence', {'stored_messages': len(SOURCES), 'stored_field_rows': len(own_rows),
                                           'rejected_unique_ids_absent': len(invalid_ids), 'baseline_unchanged_field_rows': len(baseline)})

    assert grafana('/api/datasources/uid/thesis-influx/health')['status'] == 'OK'
    dashboard = grafana('/api/dashboards/uid/iot-thesis')
    assert dashboard['meta']['provisioned']
    queries = [{**p['targets'][0], 'refId': str(p['id']), 'intervalMs': 1000, 'maxDataPoints': 200}
               for p in dashboard['dashboard']['panels']]
    now = int(time.time() * 1000)
    response = grafana('/api/ds/query', {'queries': queries, 'from': str(now-900000), 'to': str(now+1000)})
    assert len(response['results']) == len(queries) == 17
    for r in response['results'].values():
        assert not r.get('error') and r.get('frames')
        assert any(values for frame in r['frames'] for values in frame.get('data', {}).get('values', []))
    expected = {1: 26.4, 3: 61.5, 5: 1008.2, 7: 2, 9: 140, 11: 710}
    for panel, value in expected.items():
        numbers = [n for frame in response['results'][str(panel)]['frames']
                   for schema, values in zip(frame['schema']['fields'], frame['data']['values'])
                   if schema['type'] == 'number' for n in values]
        assert value in numbers
    save('grafana-query-results.json', response)
    test('grafana_actual_dashboard_queries', {'panels_with_data': 17, 'sensor_stat_values': expected})

    counts = reason_counts()
    assert counts['ACCEPTED'] == counts['FORWARDED_CONFIRMED'] == len(SOURCES)
    assert not counts['FORWARD_FAILED'] and not counts['FORWARD_TIMEOUT']
    for e in events():
        assert {'timestamp', 'device_id', 'message_id', 'outcome', 'reason_code', 'latency_ms'} <= set(e)
    secret_values = list(CREDS.values()) + [(SERVER / 'secrets/gateway_password').read_text().strip(),
                                           (SERVER / 'secrets/consumer_password').read_text().strip(),
                                           (SERVER / 'secrets/grafana_password').read_text().strip()]
    text = LOG.read_text() + consumer_logs
    assert not any(s and s in text for s in secret_values)
    test('gateway_security_logging', {'reason_counts': counts, 'secret_scan': 'no credential values found'})
    save('source-messages.json', SOURCES)
    save('node-attempts.json', ATTEMPTS)
    save('forwarded-mqtt.json', observer.messages)
    save('stored-influx.json', own_rows)
    save('gateway-events.json', events())
    save('final-compose.json', [json.loads(line) for line in compose('ps', '--format', 'json').splitlines()])
    wait(lambda: json.loads(compose('exec', '-T', 'consumer', 'python', '-m', 'server.status'))['delivered'] == len({r['message_id'] for r in baseline}) + len(SOURCES))
    save('final-consumer.json', json.loads(compose('exec', '-T', 'consumer', 'python', '-m', 'server.status')))
    RESULT.update(outcome='PASS', counts=dict(counts), accepted=len(SOURCES), stored=len(SOURCES),
                  rejected=sum(e.get('count', 1) for e in events() if e['outcome'] == 'rejected'),
                  baseline_messages=len({r['message_id'] for r in baseline}))


if __name__ == '__main__':
    os.chdir(ROOT)
    try:
        main()
    except Exception as exc:
        RESULT.update(outcome='FAIL', failure_type=type(exc).__name__)
        save('gateway-events.json', events())
        save('source-messages.json', SOURCES)
        save('node-attempts.json', ATTEMPTS)
        # Exception text is intentionally omitted: dependencies may include secrets.
        raise
    finally:
        for peer in CLIENTS:
            peer.close()
        save('result.json', RESULT)
        print(json.dumps({'outcome': RESULT['outcome'], 'evidence': str(OUT)}), flush=True)
