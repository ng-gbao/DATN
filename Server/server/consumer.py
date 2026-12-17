import logging
import json
import os
import signal
import threading
import time
from pathlib import Path
from urllib.error import HTTPError

import paho.mqtt.client as mqtt

from .mqtt import TOPIC, client, secret
from .storage import Inbox, InfluxWriter
from .validation import InvalidMessage, validate

LOG = logging.getLogger("consumer")


class Consumer:
    topic = TOPIC
    trace = None

    def __init__(self, trace=None):
        self.trace = trace
        self.path = os.environ.get("STATE_PATH", "/state/inbox.sqlite3")
        self.health = Path(os.environ.get("READY_PATH", "/state/ready"))
        self.ready = threading.Event()
        self.stop = threading.Event()
        self.subscription = None
        self.storage_failed = threading.Event()
        self.rejected = 0
        self.mqtt = client(
            os.environ["MQTT_CLIENT_ID"],
            os.environ["MQTT_USERNAME"],
            secret("MQTT_PASSWORD"),
            os.environ["MQTT_CA_FILE"],
            persistent=True,
            manual_ack=True,
        )
        self.mqtt.on_connect = self.on_connect
        self.mqtt.on_disconnect = self.on_disconnect
        self.mqtt.on_subscribe = self.on_subscribe
        self.mqtt.on_message = self.on_message
        self.mqtt.on_connect_fail = lambda *_: LOG.warning(
            "MQTT TCP/TLS connection failed; retrying"
        )

    def on_connect(self, connection, userdata, flags, reason, properties):
        self.ready.clear()
        if reason.is_failure:
            LOG.warning("MQTT connection refused: %s", reason)
            return
        code, self.subscription = connection.subscribe(self.topic, qos=1)
        if code != mqtt.MQTT_ERR_SUCCESS:
            LOG.error("subscribe failed: %s", code)

    def on_subscribe(self, connection, userdata, mid, reasons, properties):
        if mid == self.subscription and len(reasons) == 1 and reasons[0].value == 1:
            self.ready.set()
            LOG.info("READY: subscription acknowledged at QoS 1")
        else:
            self.ready.clear()
            LOG.error("subscription refused or QoS 1 not granted")

    def on_disconnect(self, connection, userdata, flags, reason, properties):
        self.ready.clear()
        self.health.unlink(missing_ok=True)
        LOG.warning("MQTT disconnected: %s; reconnecting", reason)

    def on_message(self, connection, userdata, message):
        trace = self.trace
        if trace:
            from hashlib import sha256
            checksum = sha256(message.payload).hexdigest()
            trace("server_receive", uplink_digest=checksum, bytes=len(message.payload))
        try:
            if message.topic != self.topic or message.retain or message.qos != 1:
                raise InvalidMessage("invalid MQTT delivery flags or topic")
            obj = validate(message.payload)
        except InvalidMessage as exc:
            self.rejected += 1
            if trace:
                trace("server_decision", uplink_digest=checksum, reason="OUTPUT_REJECTED")
            LOG.warning("REJECTED: %s", exc)
            connection.ack(message.mid, message.qos)
            return
        if trace:
            trace("server_commit_start", uplink_digest=checksum, application_id=obj["message_id"].lower())
        inbox = None
        try:
            inbox = Inbox(self.path)
            inserted = inbox.accept(
                obj,
                max_pending=int(os.environ.get("MAX_PENDING_MESSAGES", "10000")),
                min_free_bytes=int(os.environ.get("MIN_FREE_BYTES", "67108864")),
            )
        except Exception:
            # Never ACK data that was not durably accepted. Exit for restart and
            # broker redelivery rather than silently losing a failed callback.
            LOG.exception("durable inbox failed; stopping without PUBACK")
            self.storage_failed.set()
            self.stop.set()
            return
        finally:
            if inbox is not None:
                inbox.close()
        if trace:
            trace("server_commit", uplink_digest=checksum, application_id=obj["message_id"].lower(),
                  reason="ACCEPTED" if inserted else "SINK_DUPLICATE")
        LOG.info(
            "%s device=%s message=%s",
            "ACCEPTED" if inserted else "DUPLICATE",
            obj["device_id"],
            obj["message_id"].lower(),
        )
        # This ACK means durable local acceptance, not InfluxDB commit.
        connection.ack(message.mid, message.qos)
        if trace:
            trace("server_subscriber_ack", uplink_digest=checksum, application_id=obj["message_id"].lower())

    def run(self):
        self.health.unlink(missing_ok=True)
        inbox = Inbox(self.path)
        writer = InfluxWriter(
            os.environ["INFLUX_URL"],
            os.environ["INFLUX_ORG"],
            os.environ["INFLUX_BUCKET"],
            secret("INFLUX_TOKEN"),
        )
        self.mqtt.connect_async(
            os.environ["MQTT_HOST"], int(os.environ.get("MQTT_PORT", "8883")), 30
        )
        self.mqtt.loop_start()
        retry_at = 0.0
        backoff = 1
        last_status = 0.0
        last_write = None
        retries = 0
        status_interval = max(1, int(os.environ.get("STATUS_INTERVAL", "10")))
        try:
            while not self.stop.is_set():
                if self.trace:
                    self.trace.flush()
                if self.ready.is_set():
                    self.health.touch()
                else:
                    self.health.unlink(missing_ok=True)
                if time.monotonic() - last_status >= status_interval:
                    status = {
                        "observed_at": time.time(),
                        "mqtt_ready": self.ready.is_set(),
                        **inbox.counts(),
                        "rejected_since_start": self.rejected,
                        "write_retries_since_start": retries,
                        "last_write_since_start": last_write,
                    }
                    temporary = self.health.with_name("status.tmp")
                    temporary.write_text(json.dumps(status) + "\n")
                    temporary.replace(self.health.with_name("status.json"))
                    LOG.info("STATUS %s", json.dumps(status, sort_keys=True))
                    last_status = time.monotonic()
                row = inbox.pending()
                if row and time.monotonic() >= retry_at:
                    device, message, line = row
                    try:
                        if self.trace:
                            self.trace("influx_write_attempt", application_id=message, device_id=device)
                        writer.write(line)
                    except HTTPError as exc:
                        if exc.code in (400, 413, 422):
                            inbox.quarantine(device, message)
                            if self.trace:
                                self.trace("inbox_quarantine", application_id=message, status=exc.code)
                            LOG.error(
                                "QUARANTINED database-rejected point status=%s device=%s message=%s",
                                exc.code,
                                device,
                                message,
                            )
                            continue
                        retries += 1
                        if self.trace:
                            self.trace("influx_retry", application_id=message)
                        LOG.warning(
                            "database HTTP status=%s; durable retry in %ss",
                            exc.code,
                            backoff,
                        )
                        retry_at = time.monotonic() + backoff
                        backoff = min(backoff * 2, 16)
                    except Exception as exc:
                        retries += 1
                        if self.trace:
                            self.trace("influx_retry", application_id=message)
                        # Log class/status only: HTTP exceptions can contain secrets.
                        LOG.warning(
                            "database write failed (%s); durable retry in %ss",
                            type(exc).__name__,
                            backoff,
                        )
                        retry_at = time.monotonic() + backoff
                        backoff = min(backoff * 2, 16)
                    else:
                        if self.trace:
                            self.trace("influx_http_success", application_id=message, status=204)
                        inbox.delivered(device, message)
                        if self.trace:
                            self.trace("inbox_delivered_commit", application_id=message)
                        last_write = time.time()
                        LOG.info("STORED device=%s message=%s", device, message)
                        backoff = 1
                        retry_at = 0
                        continue
                self.stop.wait(0.2)
        finally:
            self.ready.clear()
            self.health.unlink(missing_ok=True)
            self.mqtt.disconnect()
            self.mqtt.loop_stop()
            inbox.close()
        if self.storage_failed.is_set():
            raise RuntimeError("durable inbox unavailable")


def main():
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    consumer = Consumer()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: consumer.stop.set())
    consumer.run()


if __name__ == "__main__":
    main()
