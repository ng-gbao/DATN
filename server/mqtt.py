import os
import ssl
from pathlib import Path

import paho.mqtt.client as mqtt

TOPIC = "gateway/forward"


def secret(name):
    return Path(os.environ[name + "_FILE"]).read_text().strip()


def client(client_id, username, password, ca, *, persistent=False, manual_ack=False):
    connection = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=client_id,
        protocol=mqtt.MQTTv311,
        clean_session=not persistent,
        manual_ack=manual_ack,
    )
    connection.username_pw_set(username, password)
    context = ssl.create_default_context(cafile=ca)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    connection.tls_set_context(context)
    connection.reconnect_delay_set(1, 16)
    return connection
