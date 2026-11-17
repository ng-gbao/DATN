"""Offline M04 documentation checks; never connect to MQTT or open a state DB."""

import argparse
from collections import Counter
from datetime import datetime
from decimal import Decimal, DecimalException
import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace
from uuid import UUID, RFC_4122

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "docs/contracts/m04"
SOURCE_KEYS = {"device_id", "message_id", "timestamp", "measurements"}
FORWARD_KEYS = SOURCE_KEYS | {"gateway_id", "processed_at"}
UTC = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?Z"
MILLISECONDS = UTC.replace(r"(?:\.[0-9]+)?", r"\.[0-9]{3}")
UUID4 = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-4[0-9a-fA-F]{3}-[89abAB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}"


class Invalid(ValueError):
    def __init__(self, reason):
        self.reason = reason
        super().__init__(reason)


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise Invalid("INVALID_JSON")
        result[key] = value
    return result


def invalid_constant(_):
    raise Invalid("INVALID_JSON")


def decode(raw, *, decimals=False):
    try:
        options = {"parse_float": Decimal, "parse_int": Decimal} if decimals else {}
        return json.loads(
            raw.decode("utf-8"), object_pairs_hook=unique_object,
            parse_constant=invalid_constant, **options,
        )
    except (ValueError, UnicodeError, RecursionError, DecimalException) as exc:
        raise Invalid("INVALID_JSON") from exc


def read(path):
    return decode(path.read_bytes())


def stamp(value, pattern=UTC):
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise Invalid("SCHEMA_INVALID")
    try:
        return datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise Invalid("SCHEMA_INVALID") from exc


def valid_number(value, field):
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        return False
    number = Decimal(str(value))
    if not number.is_finite():
        return False
    if field["json_type"] == "integer" and number != number.to_integral_value():
        return False
    low, high = Decimal(str(field["minimum"])), Decimal(str(field["maximum"]))
    if number < low or (number == low and not field["minimum_inclusive"]):
        return False
    if number > high or (number == high and not field["maximum_inclusive"]):
        return False
    return "enum" not in field or number in field["enum"]


def registry(manifest):
    return {field["name"]: field for field in manifest["measurements"]}


def devices(manifest):
    return {
        device: set(profile["core_fields"] + profile["extended_fields"])
        for profile in manifest["device_profiles"].values()
        for device in profile["device_ids"]
    }


def measurement_table(manifest):
    mark = chr(96)
    rows = [
        "| Field | Category | Sensor | JSON / Influx | Unit | Range |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for field in manifest["measurements"]:
        bounds = (
            ("[" if field["minimum_inclusive"] else "(")
            + str(field["minimum"]) + ", " + str(field["maximum"])
            + ("]" if field["maximum_inclusive"] else ")")
        )
        if "enum" in field:
            bounds += "; enum " + ", ".join(map(str, field["enum"]))
        rows.append(
            f"| {mark}{field['name']}{mark} | {field['category']} | {field['sensor']} "
            f"| {field['json_type']} / {field['influx_type']} | {field['unit']} | {bounds} |"
        )
    return "\n".join(rows)


def check_manifest(manifest, schema):
    """Structural checks without dependencies; --current also runs JSON Schema."""
    require(set(manifest) == set(schema["required"]), "manifest top-level structure")
    for key, rule in schema["properties"].items():
        if "const" in rule:
            require(manifest[key] == rule["const"], f"manifest constant: {key}")
    require(re.fullmatch(r"[0-9a-f]{40}", manifest["baseline_commit"]), "baseline SHA")
    expected_policy = schema["properties"]["policy"]["properties"]
    require(set(manifest["policy"]) == set(expected_policy), "policy keys")
    for key, rule in expected_policy.items():
        expected = rule["const"]
        require(type(manifest["policy"][key]) is type(expected)
                and manifest["policy"][key] == expected, f"policy: {key}")
    require(type(manifest["measurements"]) is list and manifest["measurements"],
            "measurement list")
    definition = schema["$defs"]["measurement"]
    names = [field["name"] for field in manifest["measurements"]]
    require(len(names) == len(set(names)), "duplicate measurement name")
    fields = registry(manifest)
    for name, field in fields.items():
        require(set(definition["required"]) <= set(field)
                <= set(definition["properties"]), f"field keys: {name}")
        require(re.fullmatch(r"[a-z][a-z0-9_]*", name), f"field name: {name}")
        for key in ("meaning", "availability"):
            require(isinstance(field[key], str) and field[key], f"{name}.{key}")
        for key, rule in definition["properties"].items():
            if key in field and "enum" in rule:
                require(field[key] in rule["enum"], f"{name}.{key}")
        for key in ("minimum_inclusive", "maximum_inclusive", "physical_value",
                    "diagnostics_only_anchor"):
            require(type(field[key]) is bool, f"{name}.{key} must be boolean metadata")
        low, high = field["minimum"], field["maximum"]
        require(type(low) in (int, float) and type(high) in (int, float)
                and Decimal(str(low)).is_finite() and Decimal(str(high)).is_finite()
                and low <= high, f"finite ordered bounds: {name}")
        physical_units = {"degC", "%RH", "hPa", "V", "mV", "mA", "mW"}
        expected_kind = "number" if field["unit"] in physical_units else "integer"
        require(field["json_type"] == expected_kind, f"unit/type mismatch: {name}")
        require(field["influx_type"] == ("float" if expected_kind == "number" else "integer"),
                f"Influx type mismatch: {name}")
        suffixes = {"_c": "degC", "_pct": "%RH", "_hpa": "hPa", "_ppb": "ppb",
                    "_ppm": "ppm", "_v": "V", "_mv": "mV", "_ma": "mA",
                    "_mw": "mW", "_ms": "ms"}
        expected_unit = next((unit for suffix, unit in suffixes.items()
                              if name.endswith(suffix)), None)
        if expected_unit:
            require(field["unit"] == expected_unit, f"field/unit mismatch: {name}")
        if field["unit"] == "1":
            require(field.get("enum") == [0, 1], f"flag values: {name}")
        if "enum" in field:
            require(field["enum"] and len(field["enum"]) == len(set(field["enum"])),
                    f"enum uniqueness: {name}")
            require(all(valid_number(value, field) for value in field["enum"]),
                    f"enum bounds: {name}")
        require(bool(field["current_device_ids"]) == (field["compatibility"] == "existing"),
                f"compatibility metadata: {name}")
    profiles = manifest["device_profiles"]
    require(isinstance(profiles, dict) and profiles, "device profile structure")
    all_devices = []
    for profile_name, profile in profiles.items():
        require(set(profile) == {"device_ids", "core_fields", "extended_fields"},
                f"profile structure: {profile_name}")
        require(profile["device_ids"], f"profile needs device: {profile_name}")
        all_devices.extend(profile["device_ids"])
        for category, key in (("core", "core_fields"), ("extended", "extended_fields")):
            values = profile[key]
            require(type(values) is list and len(values) == len(set(values)),
                    f"profile field uniqueness: {profile_name}")
            require(all(name in fields and fields[name]["category"] == category
                        for name in values), f"profile fields: {profile_name}")
        for name, field in fields.items():
            require((profile_name in field["device_profiles"])
                    == (name in profile["core_fields"] + profile["extended_fields"]),
                    f"permission mismatch: {profile_name}/{name}")
    require(len(all_devices) == len(set(all_devices)), "device profile overlap")
    require(all(re.fullmatch(r"node_[0-9]{2}", device) for device in all_devices),
            "logical device format")
    for name, field in fields.items():
        require(field["device_profiles"] and len(field["device_profiles"])
                == len(set(field["device_profiles"]))
                and set(field["device_profiles"]) <= set(profiles),
                f"unknown/repeated profile: {name}")
        require(set(field["current_device_ids"]) <= set(all_devices),
                f"unknown current device: {name}")
    require(set(all_devices) == {"node_01", "node_02"}, "M04 registration set")
    current_schema = read(ROOT / "Gateway/config/node_data.schema.json")
    current_fields = current_schema["properties"]["measurements"]["properties"]
    legacy_names = {name for name, f in fields.items() if f["compatibility"] == "existing"}
    require(len(legacy_names) == 6 and legacy_names <= set(current_fields),
            "legacy field inventory")
    import tomllib
    config = tomllib.loads((ROOT / "Gateway/config/common.toml").read_text())
    for name in legacy_names:
        rule = current_fields[name]
        f = fields[name]
        require(f["json_type"] == rule["type"] and f["minimum"] == rule["minimum"]
                and f["maximum"] == rule["maximum"] and f["minimum_inclusive"]
                and f["maximum_inclusive"], f"legacy bounds/type changed: {name}")
        owners = {device for device, p in config["devices"].items()
                  if name in p["allowed_fields"]}
        require(set(f["current_device_ids"]) <= owners, f"legacy permission removed: {name}")


def validate_target(raw, manifest, *, envelope="source", topic=None, clock=None,
                    transmission_profile="core_extended"):
    """Contract oracle for documentation only; no replay, rate or durable storage."""
    fields, registered = registry(manifest), devices(manifest)
    if envelope == "source":
        match = re.fullmatch(r"node/([^/]+)/data", topic or "")
        if not match:
            raise Invalid("INVALID_TOPIC")
        if match[1] not in registered:
            raise Invalid("UNKNOWN_DEVICE")
        if len(raw) > manifest["policy"]["node_payload_max_bytes"]:
            raise Invalid("PAYLOAD_TOO_LARGE")
    elif envelope != "forwarded":
        raise Invalid("SCHEMA_INVALID")
    obj = decode(raw, decimals=True)
    if not isinstance(obj, dict) or set(obj) != (SOURCE_KEYS if envelope == "source" else FORWARD_KEYS):
        raise Invalid("SCHEMA_INVALID")
    device = obj["device_id"]
    if not isinstance(device, str) or device not in registered:
        raise Invalid("SCHEMA_INVALID")
    mid = obj["message_id"]
    if not isinstance(mid, str) or not re.fullmatch(UUID4, mid):
        raise Invalid("SCHEMA_INVALID")
    uid = UUID(mid)
    if uid.version != 4 or uid.variant != RFC_4122:
        raise Invalid("SCHEMA_INVALID")
    event = stamp(obj["timestamp"])
    if envelope == "forwarded":
        if topic != "gateway/forward" or not isinstance(obj["gateway_id"], str):
            raise Invalid("SCHEMA_INVALID")
        stamp(obj["processed_at"], MILLISECONDS)
    readings = obj["measurements"]
    if not isinstance(readings, dict) or not readings:
        raise Invalid("SCHEMA_INVALID")
    for name, value in readings.items():
        if name not in fields or not valid_number(value, fields[name]):
            raise Invalid("SCHEMA_INVALID")
    if envelope == "source" and obj["device_id"] != match[1]:
        raise Invalid("DEVICE_ID_MISMATCH")
    if not set(readings) <= registered[device]:
        raise Invalid("SENSOR_FIELDS_NOT_ALLOWED")
    categories = manifest["transmission_profiles"][transmission_profile]["categories"]
    if any(fields[name]["category"] not in categories for name in readings):
        raise Invalid("SCHEMA_INVALID")
    physical = {name for name in readings if fields[name]["physical_value"]}
    if not physical and not any(fields[name]["diagnostics_only_anchor"] for name in readings):
        raise Invalid("SCHEMA_INVALID")
    for sensor in ("bme280", "aht2x", "ens160", "ina219"):
        sensor_values = any(fields[name]["sensor"] == sensor for name in physical)
        present, available = readings.get(sensor + "_present"), readings.get(sensor + "_available")
        if (present == 0 and (available == 1 or sensor_values)) or (available == 0 and sensor_values):
            raise Invalid("SCHEMA_INVALID")
    if "ens160_status" in readings and readings["ens160_status"] != 0:
        if readings.get("ens160_available") == 1 or any(fields[n]["sensor"] == "ens160" for n in physical):
            raise Invalid("SCHEMA_INVALID")
    if readings.get("ina219_out_of_range") == 1:
        if readings.get("ina219_available") == 1 or any(fields[n]["sensor"] == "ina219" for n in physical):
            raise Invalid("SCHEMA_INVALID")
    if envelope == "source" and clock is not None:
        age = (stamp(clock) - event).total_seconds()
        if not -manifest["policy"]["max_future_seconds"] <= age <= manifest["policy"]["max_past_seconds"]:
            raise Invalid("TIMESTAMP_OUT_OF_WINDOW")
    return obj


def result(call):
    try:
        call()
        return "ACCEPTED"
    except Invalid as exc:
        return exc.reason


def forwarded_bytes(raw):
    """Hypothetical source projection for Server tests, never a publication."""
    try:
        obj = decode(raw)
    except Invalid:
        # Preserve duplicate members so the actual Server parser can reject them.
        return b'{"gateway_id":"gw_01","processed_at":"2026-01-01T00:00:00.145Z",' + raw.lstrip()[1:]
    obj.update(gateway_id="gw_01", processed_at="2026-01-01T00:00:00.145Z")
    return json.dumps(obj, allow_nan=False).encode("utf-8")


def current_adapters(manifest, manifest_schema, *, target=False):
    """Import pure validators; bypass Processor construction and every DB/client."""
    from jsonschema import Draft202012Validator
    import tomllib
    sys.path[:0] = [str(ROOT / "Gateway/src"), str(ROOT / "Server")]
    from gateway.processing import Processor, Bucket, timestamp_checker
    from server.validation import validate, InvalidMessage
    from server.storage import line_protocol
    Draft202012Validator.check_schema(manifest_schema)
    Draft202012Validator(manifest_schema).validate(manifest)
    config = tomllib.loads((ROOT / "Gateway/config/common.toml").read_text())
    if target:
        from gateway.processing import telemetry_validator
        validator = telemetry_validator(decode(
            (ROOT / "Gateway/config/node_data.schema.json").read_bytes(), decimals=True))
    else:
        validator = Draft202012Validator(
            read(ROOT / "Gateway/config/node_data.schema.json"),
            format_checker=timestamp_checker(),
        )

    def gateway(raw, topic, clock):
        owner = SimpleNamespace(
            c=config, counts=Counter(), rejected=Counter(), latencies=[],
            clock=lambda: 0.0, wall=lambda: stamp(clock).timestamp(),
            buckets={d: Bucket(5, 10, lambda: 0.0) for d in config["devices"]},
            validator=validator, log=SimpleNamespace(event=lambda _: None),
            outbox=SimpleNamespace(accept=lambda *_: True), auto_forward=False,
        )
        return Processor.process(owner, topic, raw)

    def server(raw):
        try:
            validate(raw)
            return "ACCEPTED"
        except InvalidMessage:
            return "REJECTED"

    return gateway, server, validate, line_protocol


def verify_bundle(*, current=False, target=False):
    manifest, schema = read(BUNDLE / "measurements.json"), read(BUNDLE / "measurements.schema.json")
    check_manifest(manifest, schema)
    documentation = (BUNDLE / "README.md").read_text(encoding="utf-8")
    table = documentation.split("<!-- measurement-table:start -->\n", 1)[1].split(
        "\n<!-- measurement-table:end -->", 1)[0]
    require(table == measurement_table(manifest), "README registry table drift")
    catalog = read(BUNDLE / "fixtures/index.json")
    cases = catalog["fixtures"]
    paths = [case["path"] for case in cases]
    require(len(paths) == len(set(paths)), "duplicate fixture path")
    actual = {str(p.relative_to(BUNDLE / "fixtures")) for p in (BUNDLE / "fixtures").rglob("*.json")}
    require(actual == set(paths) | {"index.json"}, "uncatalogued/missing fixture")
    adapters = current_adapters(manifest, schema, target=target) if current or target else None
    fields_seen = set()
    sizes = {}
    for case in cases:
        path = (BUNDLE / "fixtures" / case["path"]).resolve()
        require(path.is_relative_to(BUNDLE / "fixtures"), "fixture path escape")
        raw = path.read_bytes()
        # All files have valid UTF-8 JSON syntax; only the raw duplicate case has
        # deliberately non-unique object members.
        syntax = json.loads(raw.decode("utf-8"), parse_constant=invalid_constant)
        require(isinstance(syntax, dict), "fixture must be JSON object")
        expect = case["expected"]
        unknown = set(syntax.get("measurements", {})) - set(registry(manifest))
        require(unknown == set(case.get("intentional_unknown_fields", [])),
                f"undocumented unknown fixture field: {case['path']}")
        observed = result(lambda: validate_target(
            raw, manifest, envelope=case["envelope"], topic=case["topic"],
            clock=catalog["clock"], transmission_profile=case["transmission_profile"],
        ))
        require(observed == expect["target"],
                f"{case['path']}: target {observed}, expected {expect['target']}")
        for name in case["intended_tests"]:
            require((ROOT / name).is_file(), f"missing intended test: {name}")
        if observed == "ACCEPTED":
            readings = syntax["measurements"]
            fields_seen.update(readings)
            compact = json.dumps(syntax, separators=(",", ":"), allow_nan=False).encode("utf-8")
            sizes[case["path"]] = len(compact)
            if case["envelope"] == "source":
                require(len(raw) <= 2048 and len(compact) <= 2048, "fixture payload limit")
        if adapters:
            gateway, server, _, _ = adapters
            gw = gateway(raw, case["topic"], catalog["clock"]) if case["envelope"] == "source" else "NOT_APPLICABLE"
            srv = server(forwarded_bytes(raw) if case["envelope"] == "source" else raw)
            if target:
                expected_gw = expect["target"] if case["envelope"] == "source" else "NOT_APPLICABLE"
                projected = forwarded_bytes(raw) if case["envelope"] == "source" else raw
                expected_srv = result(lambda: validate_target(
                    projected, manifest, envelope="forwarded", topic="gateway/forward"))
                expected_srv = "ACCEPTED" if expected_srv == "ACCEPTED" else "REJECTED"
                require(gw == expected_gw, f"{case['path']}: target Gateway {gw}, expected {expected_gw}")
                require(srv == expected_srv, f"{case['path']}: target Server {srv}, expected {expected_srv}")
            else:
                require(gw == expect["current_gateway"], f"{case['path']}: baseline Gateway {gw}")
                require(srv == expect["current_server"], f"{case['path']}: baseline Server {srv}")
    require(fields_seen == set(registry(manifest)), "positive fixtures do not cover registry")
    core = read(BUNDLE / "fixtures/mixed-node01-core.json")
    full = read(BUNDLE / "fixtures/mixed-node01-extended.json")
    profile = manifest["device_profiles"]["esp32_c3_combined"]
    require(set(core["measurements"]) == set(profile["core_fields"]), "Core fixture inventory")
    require(set(full["measurements"]) == set(profile["core_fields"] + profile["extended_fields"]),
            "Extended fixture inventory")
    forwarded = read(BUNDLE / "fixtures/forwarded-node01-core.json")
    require({key: forwarded[key] for key in SOURCE_KEYS} == core, "forward source preservation")
    if current:
        gateway, _, validate, line_protocol = adapters
        legacy = read(BUNDLE / "fixtures/legacy-node01.json")
        for encoding in ("utf-16", "utf-32", "utf-8-sig"):
            encoded = json.dumps(legacy).encode(encoding)
            require(gateway(encoded, "node/node_01/data", catalog["clock"]) == "ACCEPTED",
                    f"baseline {encoding} behavior changed; re-audit UTF-8 enforcement gap")
            require(result(lambda: validate_target(encoded, manifest, topic="node/node_01/data"))
                    == "INVALID_JSON", "target UTF-8/no-BOM requirement")
        gas = read(BUNDLE / "fixtures/legacy-node02.json")
        existing = validate(forwarded_bytes(json.dumps(gas).encode()))
        require("aqi=2i" in line_protocol(existing), "legacy integer storage")
        hypothetical = dict(existing, device_id="node_01")
        require("aqi=2.0" in line_protocol(hypothetical),
                "baseline device-based writer changed; re-audit")
    counts = Counter(field["category"] for field in manifest["measurements"])
    print(f"PASS: {len(manifest['measurements'])} fields ({counts['core']} Core + {counts['extended']} Extended), {len(cases)} fixture cases; UTF-8/JSON, registry, profiles, bounds, units and forwarding projection")
    print("PASS: target acceptance/rejection expectations; no network or state database access")
    if current:
        print("PASS: manifest JSON Schema; actual baseline Processor.process and Server validate; legacy types and encoding gap confirmed in memory")
    if target:
        print("PASS: manifest JSON Schema; all fixtures through actual target Gateway and Server validators in memory")
    print("Compact accepted fixture sizes:", json.dumps(sizes, sort_keys=True))
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--current", action="store_true",
                        help="Also check baseline validators in memory; requires existing Gateway jsonschema dependency")
    modes.add_argument("--target", action="store_true",
                       help="Check implemented M04.2 validators against target expectations in memory")
    args = parser.parse_args()
    return verify_bundle(current=args.current, target=args.target)


if __name__ == "__main__":
    raise SystemExit(main())
