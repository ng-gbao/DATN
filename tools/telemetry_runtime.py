"""Template for packaged M04 telemetry validation; generate_m04_runtime.py owns copies."""

import json
from decimal import Decimal

# REGISTRY_DEFINITIONS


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


def valid_diagnostics(readings):
    """Call after registered numeric fields and device permissions are checked."""
    physical = {name for name in readings if MEASUREMENTS[name]["physical_value"]}
    if not physical and not any(
        MEASUREMENTS[name]["diagnostics_only_anchor"] for name in readings
    ):
        return False
    for sensor in ("bme280", "aht2x", "ens160", "ina219"):
        values = any(MEASUREMENTS[name]["sensor"] == sensor for name in physical)
        present = readings.get(sensor + "_present")
        available = readings.get(sensor + "_available")
        if present == 0 and (available == 1 or values):
            return False
        if available == 0 and values:
            return False
    if "ens160_status" in readings and readings["ens160_status"] != 0:
        if readings.get("ens160_available") == 1 or any(
            MEASUREMENTS[name]["sensor"] == "ens160" for name in physical
        ):
            return False
    if readings.get("ina219_out_of_range") == 1:
        if readings.get("ina219_available") == 1 or any(
            MEASUREMENTS[name]["sensor"] == "ina219" for name in physical
        ):
            return False
    return True


def dumps_forwarded(obj):
    """Serialize validated flat measurements without rounding Decimal boundaries.

    SQLite still commits one immutable payload string; retry logic is unchanged.
    Other fields retain the standard JSON escaping and representation.
    """
    def number(value):
        if isinstance(value, Decimal):
            if not value.is_finite():
                raise ValueError("nonfinite measurement")
            return str(value)
        return json.dumps(value, allow_nan=False)

    fields = []
    for key, value in obj.items():
        encoded = ("{" + ", ".join(json.dumps(k) + ": " + number(v)
                                  for k, v in value.items()) + "}"
                   if key == "measurements" else json.dumps(value, allow_nan=False))
        fields.append(json.dumps(key) + ": " + encoded)
    return "{" + ", ".join(fields) + "}"
