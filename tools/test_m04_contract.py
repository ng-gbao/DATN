"""Contract-artifact regressions, also discovered by Repository Security CI."""

from copy import deepcopy
from datetime import timedelta
from decimal import Decimal
import io
import json
from contextlib import redirect_stdout
import unittest

from check_m04_contract import (
    BUNDLE, Invalid, check_manifest, read, registry, result, stamp,
    valid_number, validate_target, verify_bundle,
)


class M04Contract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = read(BUNDLE / "measurements.json")
        cls.schema = read(BUNDLE / "measurements.schema.json")
        cls.base = read(BUNDLE / "fixtures/mixed-node01-core.json")

    def validate(self, readings, *, device="node_01", **kwargs):
        obj = dict(self.base, measurements=readings, device_id=device)
        raw = json.dumps(obj, allow_nan=False).encode()
        return validate_target(raw, self.manifest, topic=f"node/{device}/data", **kwargs)

    def test_complete_bundle_and_catalog(self):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(verify_bundle(), 0)

    def test_every_registered_bound_and_numeric_type(self):
        for name, field in registry(self.manifest).items():
            with self.subTest(field=name):
                low, high = Decimal(str(field["minimum"])), Decimal(str(field["maximum"]))
                self.assertEqual(valid_number(low, field), field["minimum_inclusive"])
                self.assertEqual(valid_number(high, field), field["maximum_inclusive"])
                self.assertFalse(valid_number(low - 1, field))
                self.assertFalse(valid_number(high + 1, field))
                for wrong in (True, False, None, "1", {}, [], float("inf"), float("nan")):
                    self.assertFalse(valid_number(wrong, field))
                if field["json_type"] == "integer":
                    self.assertFalse(valid_number(low + Decimal("0.5"), field))
                    if field["minimum_inclusive"]:
                        self.assertTrue(valid_number(float(low), field))

    def test_integer_valued_gas_and_field_based_storage_types(self):
        fields = registry(self.manifest)
        for device in ("node_01", "node_02"):
            obj = self.validate({"aqi": 2.0, "tvoc_ppb": 140, "eco2_ppm": 710}, device=device)
            for name in obj["measurements"]:
                self.assertEqual(fields[name]["influx_type"], "integer")
        self.assertEqual(fields["ina219_current_ma"]["influx_type"], "float")
        self.assertTrue(valid_number(-25, fields["ina219_current_ma"]))

    def test_manifest_rejects_duplicate_and_inconsistent_registry(self):
        for mutation in (
            lambda m: m["measurements"].append(deepcopy(m["measurements"][0])),
            lambda m: m["measurements"][0].update(influx_type="integer"),
            lambda m: m["measurements"][0].update(unit="mA"),
            lambda m: m["device_profiles"]["ens160_legacy"]["core_fields"].append("temperature_c"),
        ):
            manifest = deepcopy(self.manifest)
            mutation(manifest)
            with self.assertRaises(AssertionError):
                check_manifest(manifest, self.schema)

    def test_status_contradictions_and_diagnostics_only(self):
        for readings in (
            {"temperature_c": 20, "bme280_available": 0},
            {"bme280_present": 0, "bme280_available": 1},
            {"aqi": 2, "ens160_status": 1},
            {"ens160_available": 1, "ens160_status": 255},
            {"ina219_current_ma": 1, "ina219_out_of_range": 1},
            {"bme280_temperature_offset_c": -2},
            {"environment_sample_age_ms": 10},
        ):
            with self.subTest(readings=readings), self.assertRaises(Invalid):
                self.validate(readings)
        self.validate({"bme280_available": 0})
        self.validate({"ens160_status": 255})
        with self.assertRaises(Invalid):
            self.validate({"bme280_available": 0}, transmission_profile="core")

    def test_freshness_boundaries_and_forwarded_delay(self):
        event = stamp(self.base["timestamp"])
        for seconds, accepted in ((120, True), (-30, True), (120.001, False), (-30.001, False)):
            clock = (event + timedelta(seconds=seconds)).isoformat().replace("+00:00", "Z")
            reason = result(lambda: self.validate({"temperature_c": 20}, clock=clock))
            self.assertEqual(reason, "ACCEPTED" if accepted else "TIMESTAMP_OUT_OF_WINDOW")
        raw = (BUNDLE / "fixtures/forwarded-node01-core.json").read_bytes()
        validate_target(raw, self.manifest, envelope="forwarded", topic="gateway/forward",
                        clock="2030-01-01T00:00:00.000Z")

    def test_strict_raw_json_encoding_and_nonfinite_values(self):
        raw = json.dumps(dict(self.base, measurements={"temperature_c": 20})).encode()
        for bad in (
            raw.decode().encode("utf-16"),
            raw.replace(b'"temperature_c": 20', b'"temperature_c": 20, "temperature_c": 21'),
            raw.replace(b'"temperature_c": 20', b'"temperature_c": NaN'),
            raw.replace(b'"temperature_c": 20', b'"temperature_c": Infinity'),
            raw.replace(b'"temperature_c": 20', b'"temperature_c": 1e309'),
            b'{"device_id":"node_01","device_id":"node_02"}',
        ):
            with self.subTest(raw=bad[:40]), self.assertRaises(Invalid):
                validate_target(bad, self.manifest, topic="node/node_01/data")

    def test_source_size_limit_counts_utf8_bytes_and_whitespace(self):
        raw = json.dumps(dict(self.base, measurements={"temperature_c": 20})).encode()
        padded = raw + b" " * (2048 - len(raw))
        validate_target(padded, self.manifest, topic="node/node_01/data")
        self.assertEqual(result(lambda: validate_target(
            padded + b" ", self.manifest, topic="node/node_01/data")), "PAYLOAD_TOO_LARGE")

    def test_legacy_precision_case_and_profile_permissions(self):
        for name in ("legacy-node01.json", "legacy-node02.json"):
            obj = read(BUNDLE / "fixtures" / name)
            obj["message_id"] = obj["message_id"].upper()
            validate_target(json.dumps(obj).encode(), self.manifest,
                            topic=f"node/{obj['device_id']}/data")
        with self.assertRaises(Invalid):
            self.validate({"temperature_c": 20}, device="node_02")
        with self.assertRaises(Invalid):
            self.validate({"temperature_c": 20}, device="node_03")


if __name__ == "__main__":
    unittest.main()
