import json
from .processing import utc
import os
import ssl
import threading
import uuid
import paho.mqtt.client as mqtt
from .config import server_tls

class Connection:
    def __init__(self, host, port, username=None, password=None, ca=None, on_message=None, topic=None, tls_context=None):
        self.ready = threading.Event()
        self.reason = None
        self.last_error = None
        self.topic = topic
        self.connected = threading.Event()
        self.subscription_mid = None
        self.session = uuid.uuid4().hex
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="simugw-" + str(uuid.uuid4()), protocol=mqtt.MQTTv311)
        self.client.max_queued_messages_set(100)
        self.client.reconnect_delay_set(1, 16)
        if username:
            self.client.username_pw_set(username, password)
        if tls_context is not None or ca:
            self.client.tls_set_context(tls_context or ssl.create_default_context(cafile=ca))
        self.client.on_connect = self._connect
        self.client.on_disconnect = self._disconnected
        self.client.on_connect_fail = self._failed
        self.client.on_subscribe = self._subscribed
        if on_message:
            self.client.on_message = lambda c, u, m: on_message(m)
        self.host, self.port = host, port

    def _event(self, outcome, reason):
        print(json.dumps(dict(timestamp=utc(), outcome=outcome, reason_code=reason, host=self.host, port=self.port)), flush=True)

    def _failed(self, client, userdata):
        self.ready.clear()
        self.connected.clear()
        self.last_error = "CONNECT_FAILED"
        self._event("connection_failed", "CONNECT_FAILED")

    def _disconnected(self, client, userdata, flags, reason, properties):
        self.ready.clear()
        self.connected.clear()
        self.subscription_mid = None
        self.last_error = str(reason)
        self._event("disconnected", str(reason))

    def _connect(self, client, userdata, flags, reason, properties):
        self.reason = reason
        self.last_error = None
        self.ready.clear()
        self._event("connected" if not reason.is_failure else "auth_failed", str(reason))
        if not reason.is_failure:
            self.session = uuid.uuid4().hex
            self.connected.set()
            if self.topic:
                rc, self.subscription_mid = client.subscribe(self.topic, qos=1)
                if rc != mqtt.MQTT_ERR_SUCCESS:
                    self.reason = "SUBSCRIBE_FAILED"
                    self._event("subscription_failed", self.reason)
            else:
                self.ready.set()

    def _subscribed(self, client, userdata, mid, reasons, properties):
        if mid != self.subscription_mid:
            return
        if reasons and all(not r.is_failure for r in reasons):
            self.ready.set()
            self._event("subscribed", "SUBSCRIBED")
        else:
            self.ready.clear()
            self.reason = "SUBSCRIBE_DENIED"
            self._event("subscription_failed", self.reason)

    def status(self):
        return dict(connected=self.connected.is_set(), ready=self.ready.is_set(),
                    subscribed=self.ready.is_set() if self.topic else None,
                    reason_code=str(self.last_error or self.reason))

    def start(self, timeout=5):
        self.client.connect_async(self.host, self.port, 30)
        self.client.loop_start()
        return self.ready.wait(timeout)

    def publish(self, topic, data, timeout=5):
        if not self.ready.is_set():
            return "FORWARD_FAILED"
        info = self.client.publish(topic, data, qos=1, retain=False)
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            return "FORWARD_FAILED"
        return self.confirm(info, timeout)

    @staticmethod
    def confirm(info, timeout):
        try:
            info.wait_for_publish(timeout)
            return "FORWARDED_CONFIRMED" if info.is_published() else "FORWARD_TIMEOUT"
        except RuntimeError:
            return "FORWARD_FAILED"

    def close(self):
        self.client.disconnect()
        self.client.loop_stop()

def configured(section, require_tls=False, **kwargs):
    context = server_tls(section) if require_tls or "tls_enabled" in section else None
    return Connection(section["host"], section["port"],
                      os.environ[section["username_env"]], os.environ[section["password_env"]],
                      tls_context=context, **kwargs)

class Forwarder:
    def __init__(self, config):
        self.c = config
        self.active = None
        self.connection = configured(config, require_tls=True)
        # A server outage must not prevent local processing from starting.
        self.connection.start(config["connect_timeout_seconds"])

    def ready(self):
        return self.connection.ready.is_set()

    def publish_stored(self, topic, payload, *, on_publish_start=None):
        key = (topic, payload)
        if self.active is not None:
            old_key, info = self.active
            if old_key != key:
                raise RuntimeError("Uncertain publish must finish before advancing FIFO")
        else:
            if not self.ready():
                return "FORWARD_FAILED"
            if on_publish_start is not None:
                on_publish_start()
            info = self.connection.client.publish(topic, payload, qos=1, retain=False)
            # Paho retains QoS1 even if the connection drops during publish().
            # Keep the object on NO_CONN too, preventing duplicate RAM enqueues.
            if info.rc not in (mqtt.MQTT_ERR_SUCCESS, mqtt.MQTT_ERR_NO_CONN):
                return "FORWARD_FAILED"
            self.active = (key, info)
        if info.is_published():
            reason = "FORWARDED_CONFIRMED"
        elif not self.ready():
            return "FORWARD_FAILED"
        else:
            reason = self.connection.confirm(info, self.c["publish_ack_timeout_seconds"])
        if reason == "FORWARDED_CONFIRMED":
            self.active = None
        return reason

    def __call__(self, data):
        return self.publish_stored(self.c["topic"], json.dumps(data, allow_nan=False))

    def close(self):
        self.connection.close()
