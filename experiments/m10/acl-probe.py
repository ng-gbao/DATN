"""Verify a different device topic is not delivered to an authorized observer."""
import os
import threading

from gateway.mqtt import Connection

seen=threading.Event()
observer=Connection("127.0.0.1",18885,"experiment-pi",os.environ["GW_LOCAL_MQTT_PASSWORD"],
                    topic="node/node_02/data",on_message=lambda _:seen.set())
publisher=Connection("127.0.0.1",18885,"node_01",os.environ["M10_NODE_01_PASSWORD"])
try:
    assert observer.start() and publisher.start()
    assert publisher.publish("node/node_02/data",b"m10-unauthorized-topic")=="FORWARDED_CONFIRMED"
    assert not seen.wait(1.0), "unauthorized message unexpectedly delivered"
    print("PASS observer saw no forbidden topic delivery despite MQTT 3.1.1 PUBACK")
finally:
    publisher.close()
    observer.close()
