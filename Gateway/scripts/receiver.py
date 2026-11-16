import json
import signal
import threading
from pathlib import Path
from gateway.mqtt import Connection

def main():
    creds=json.loads(Path(".local/runtime/credentials.json").read_text())
    seen=set()
    stop=threading.Event()
    def receive(m):
        data=json.loads(m.payload)
        key=(data["device_id"],data["message_id"])
        print(json.dumps(dict(duplicate=key in seen, payload=data)),flush=True)
        seen.add(key)
    c=Connection("127.0.0.1",8883,"receiver",creds["receiver"],".local/runtime/mock-ca.crt",receive,"gateway/forward")
    signal.signal(signal.SIGTERM,lambda *args:stop.set())
    signal.signal(signal.SIGINT,lambda *args:stop.set())
    c.start()
    try: stop.wait()
    finally: c.close()
if __name__=="__main__": main()
