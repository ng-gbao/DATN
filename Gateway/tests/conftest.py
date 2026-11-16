import copy
import json
import os
import subprocess
import time
import sys
from pathlib import Path
import pytest
from gateway.config import load
from gateway.mqtt import Connection
from gateway.processing import Processor

def wait_for(predicate, timeout=6):
    until=time.monotonic()+timeout
    while time.monotonic()<until:
        if predicate(): return
        time.sleep(.02)
    assert predicate(), "Timed out waiting for observable condition"

def pytest_addoption(parser):
    parser.addoption('--run-systemd', action='store_true', help='Explicitly permit installed VM service tests')


def pytest_collection_modifyitems(config, items):
    for item in items:
        if 'systemd' in item.keywords and (not config.getoption('--run-systemd') or os.environ.get('GW_TEST_ISOLATED')):
            item.add_marker(pytest.mark.skip(reason='Installed-service check; explicitly use --run-systemd outside CI'))


@pytest.fixture(scope='session')
def brokers():
    if not os.environ.get('GW_TEST_ISOLATED'):
        pytest.skip('Broker tests require scripts/ci-test.py; live brokers are never used implicitly')
    from tests.brokers import Brokers
    stack = Brokers()
    try:
        stack.start('local'); stack.start('server')
        yield stack
    finally:
        stack.close()


@pytest.fixture
def config(tmp_path):
    c=load()
    if os.environ.get('GW_TEST_ISOLATED'):
        settings=json.loads(Path('.local/isolated-tests.json').read_text())
        c['local_mqtt']['port']=settings['local_port']
        c['server_mqtt']['port']=settings['server_port']
    c["replay"]["sqlite_path"]=str(tmp_path/"replay.sqlite3")
    c["logging"]["log_path"]=str(tmp_path/"gateway.jsonl")
    return c

@pytest.fixture
def processor(config):
    out=[]
    p=Processor(config,lambda data:out.append(data) or "FORWARDED_CONFIRMED")
    yield p,out
    p.close()

@pytest.fixture
def credentials():
    class ProtectedCredentials(dict):
        def __repr__(self): return "<protected test credentials>"
    return ProtectedCredentials(json.loads(Path(".local/runtime/credentials.json").read_text()))

class Harness:
    def __init__(self, config, credentials, tmp_path, brokers):
        self.config=config
        self.brokers=brokers
        self.credentials=credentials
        self.received=[]
        self.clients=[]
        self.receiver=self.client("receiver",True,"gateway/forward",lambda m:self.received.append(json.loads(m.payload)))
        # Config env overrides, using JSON-compatible TOML strings for temporary paths.
        self.file=tmp_path/"integration.toml"
        self.file.write_text('[local_mqtt]\nport='+str(config['local_mqtt']['port'])+'\n[replay]\nsqlite_path = '+json.dumps(config["replay"]["sqlite_path"])+'\n[logging]\nlog_path = '+json.dumps(config["logging"]["log_path"])+'\n[server_mqtt]\nport='+str(config['server_mqtt']['port'])+'\nconnect_timeout_seconds=1\npublish_ack_timeout_seconds=1\n')
        self.log=tmp_path/"process.log"
        try:
            self.start()
        except BaseException:
            self.stop()
            for client in self.clients: client.close()
            raise

    def client(self,user,server=False,topic=None,handler=None,password=None):
        c=Connection("127.0.0.1",self.config["server_mqtt" if server else "local_mqtt"]["port"],user,
                     self.credentials.get(user) if password is None else password,
                     ".local/runtime/mock-ca.crt" if server else None,handler,topic)
        self.clients.append(c)
        assert c.start()
        return c

    def start(self):
        env=dict(os.environ,PYTHONPATH=str(Path("src").resolve()),
                 GW_LOCAL_MQTT_USERNAME="gateway_local",GW_LOCAL_MQTT_PASSWORD=self.credentials["gateway_local"],
                 GW_SERVER_MQTT_USERNAME="gateway_server",GW_SERVER_MQTT_PASSWORD=self.credentials["gateway_server"])
        self.handle=self.log.open("a")
        self.env=env
        self.proc=subprocess.Popen([sys.executable,"-m","gateway","--config",str(self.file)],env=env,stdout=self.handle,stderr=subprocess.STDOUT)
        wait_for(lambda:self.proc.poll() is not None or bool(self.summary()), 12)
        assert self.proc.poll() is None,self.log.read_text()

    def stop(self):
        if getattr(self,"proc",None) and self.proc.poll() is None:
            self.proc.terminate()
            try:self.proc.wait(8)
            except subprocess.TimeoutExpired:self.proc.kill();self.proc.wait(5)
        if getattr(self,"handle",None):self.handle.close()

    def events(self):
        path=Path(self.config["logging"]["log_path"])
        return [json.loads(l) for l in path.read_text().splitlines()] if path.exists() else []

    def summary(self):
        path=Path(self.config["logging"]["log_path"]).with_suffix(".summary.json")
        try:
            value=json.loads(path.read_text())
            return value if value.get('process_id')==self.proc.pid else {}
        except FileNotFoundError: return {}

    def send(self,device,payload,topic=None):
        c=self.client(device)
        assert c.publish(topic or f"node/{device}/data",payload)=="FORWARDED_CONFIRMED"
        c.close()

@pytest.fixture
def harness(config,credentials,tmp_path,request,brokers):
    h=Harness(config,credentials,tmp_path,brokers)
    try:
        yield h
    finally:
        h.stop()
        for c in h.clients: c.close()
    target=Path(".local/reports/evidence") / request.node.name.replace("/", "_")
    target.mkdir(parents=True,exist_ok=True)
    for path in [Path(config["logging"]["log_path"]), Path(config["logging"]["log_path"]).with_suffix(".summary.json"), h.log]:
        if path.exists(): (target/path.name).write_text(path.read_text())
    (target/"receiver.json").write_text(json.dumps(h.received,indent=2))
