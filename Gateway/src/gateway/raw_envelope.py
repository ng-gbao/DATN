"""Versioned, bounded raw MQTT delivery frame."""
import json
import re
import struct
from dataclasses import asdict, dataclass

PREFIX = struct.Struct("!4sHH")
MAGIC = b"DRW\x01"
HEADER_LIMIT = 1024
PAYLOAD_LIMIT = 2048
RAW_TOPIC = "experiment/gw_01/raw"


@dataclass(frozen=True)
class Arrival:
    run: str
    gateway: str
    occurrence: str
    topic: str
    qos: int
    retain: bool
    dup: bool
    mid: int
    session: str
    boot: str
    utc_ns: int
    monotonic_ns: int


def encode(arrival, payload):
    header = json.dumps(asdict(arrival), sort_keys=True, separators=(",", ":"),
                        ensure_ascii=False).encode()
    if len(header) > HEADER_LIMIT or len(payload) > PAYLOAD_LIMIT:
        raise ValueError("raw frame size")
    return PREFIX.pack(MAGIC, len(header), len(payload)) + header + payload


def decode(frame, run, gateway):
    if len(frame) < PREFIX.size:
        raise ValueError("short raw frame")
    magic, header, payload = PREFIX.unpack_from(frame)
    if (magic != MAGIC or not 0 < header <= HEADER_LIMIT or payload > PAYLOAD_LIMIT
            or len(frame) != PREFIX.size + header + payload):
        raise ValueError("invalid raw frame prefix")
    boundary = PREFIX.size + header
    try:
        arrival = Arrival(**json.loads(frame[PREFIX.size:boundary].decode()))
        identifiers = (arrival.occurrence, arrival.session, arrival.boot)
        if ((arrival.run, arrival.gateway) != (run, gateway)
                or any(not isinstance(v, str) or not re.fullmatch("[0-9a-f]{32}", v) for v in identifiers)
                or not isinstance(arrival.topic, str) or not arrival.topic or "\x00" in arrival.topic
                or type(arrival.qos) is not int or arrival.qos not in (0, 1, 2)
                or type(arrival.retain) is not bool or type(arrival.dup) is not bool
                or type(arrival.mid) is not int or not 0 <= arrival.mid <= 65535
                or any(type(v) is not int or v < 0 for v in (arrival.utc_ns, arrival.monotonic_ns))
                or encode(arrival, frame[boundary:]) != frame):
            raise ValueError("raw frame metadata")
    except (TypeError, RecursionError, UnicodeError, ValueError) as exc:
        raise ValueError("invalid raw frame metadata") from exc
    return arrival, frame[boundary:]
