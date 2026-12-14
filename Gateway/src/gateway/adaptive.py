"""Main-worker admission policy driven by bounded ingress occupancy samples."""
from .ingress import Occupancy

NORMAL = "NORMAL"
PRESSURE = "PRESSURE"


def occupancy_fractions(sample):
    if not isinstance(sample, Occupancy):
        return None, None, None
    messages, size, message_cap, byte_cap = sample
    for count, capacity in ((messages, message_cap), (size, byte_cap)):
        if type(count) is not int or type(capacity) is not int or capacity <= 0 or not 0 <= count <= capacity:
            return None, None, None
    slots, bytes_used = messages / message_cap, size / byte_cap
    return slots, bytes_used, max(slots, bytes_used)


class Adaptive:
    def __init__(self, settings, normal_rate, clock):
        self.settings = settings
        self.normal_rate = normal_rate
        self.clock = clock
        self.interval = settings["sample_interval_seconds"]
        self.state = NORMAL
        self.next_due = clock()
        self.observed_at = None
        self.fractions = (None, None, None)
        self.hold_from = self.last_valid = None
        self.pressure_started = None
        self.pressure_seconds = 0.0
        self.transition_count = 0
        self.rate_limit_rejected_in_pressure = 0

    @property
    def rate(self):
        return self.settings["reduced_tokens_per_second"] if self.state == PRESSURE else self.normal_rate

    def sample_if_due(self, read_occupancy):
        now = self.clock()
        if now < self.next_due:
            return None
        self.next_due = now + self.interval
        try:
            sample = read_occupancy()
        except (OSError, RuntimeError, ValueError):
            sample = None
        return self.observe(now, sample)

    def observe(self, now, sample):
        """Return the previous state only when a transition occurs."""
        self.observed_at = now
        self.fractions = occupancy_fractions(sample)
        pressure = self.fractions[2]
        if pressure is None:
            self.hold_from = self.last_valid = None
            return None
        if self.last_valid is None or now - self.last_valid > 2 * self.interval:
            self.hold_from = None
        self.last_valid = now
        if self.state == NORMAL:
            qualifies = pressure >= self.settings["high_ingress_fraction"]
            duration = self.settings["pressure_confirmation_seconds"]
        else:
            qualifies = pressure <= self.settings["low_ingress_fraction"]
            duration = self.settings["recovery_confirmation_seconds"]
        if not qualifies:
            self.hold_from = None
            return None
        if self.hold_from is None:
            self.hold_from = now
        if now - self.hold_from < duration:
            return None
        previous = self.state
        if previous == NORMAL:
            self.state = PRESSURE
            self.pressure_started = now
        else:
            self.state = NORMAL
            self.pressure_seconds += now - self.pressure_started
            self.pressure_started = None
        self.hold_from = None
        self.transition_count += 1
        return previous

    def summary(self, *, include_timing=True):
        slots, bytes_used, pressure = self.fractions
        snapshot = dict(state=self.state, effective_tokens_per_second=self.rate,
                        slot_fraction=slots, byte_fraction=bytes_used, pressure_fraction=pressure,
                        sample_valid=pressure is not None, sample_observed_monotonic=self.observed_at,
                        transition_count=self.transition_count,
                        rate_limit_rejected_in_pressure=self.rate_limit_rejected_in_pressure)
        if include_timing:
            now = self.clock()
            elapsed = 0.0 if self.pressure_started is None else now - self.pressure_started
            snapshot.update(sample_age_seconds=None if self.observed_at is None else now - self.observed_at,
                            pressure_seconds=self.pressure_seconds + elapsed)
        return snapshot
