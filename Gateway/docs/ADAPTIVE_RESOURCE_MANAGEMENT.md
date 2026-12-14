# M07.1 Adaptive Resource Management Design

## M07.2 implementation status

The Gateway implements the approved policy below. The common configuration
ships with `adaptive.enabled = false`, and the Pi override inherits that
setting. An older common configuration without the section still runs the
static limiter. NORMAL inherits both the rate and burst from `rate_limit`.
The reduced rate, interval, thresholds and confirmation durations remain
provisional for M07.3.

To enable the controller for an isolated Gateway run, add the following to
the test-only TOML override passed to `python -m gateway --config`. Use the
isolated run's own loopback brokers, credentials, TLS trust, SQLite and log
paths. The other adaptive keys inherit from `config/common.toml` and can be
overridden in the same table.

```toml
[adaptive]
enabled = true
```

The worker samples once when due, before dequeue. It takes one occupancy
snapshot and uses the larger fill fraction. Each transition settles all
registered buckets at the sample's monotonic timestamp before changing their
refill rate. The callback continues to enforce the existing ingress bounds.
Process restart resets the policy and token buckets and reopens the existing
SQLite replay and Outbox state.

### Verified software behavior

The M07.2 Ubuntu campaign passed ARM-01 through ARM-15 and 268 distinct
Gateway tests, including 48 new Adaptive tests. The isolated runner
deselected two installed-systemd cases. Fake-clock tests verified confirmation
and refill timing. Temporary SQLite and authenticated MQTT/TLS fixtures
verified replay, recovery, exact retained bytes and accounting. The enabled
Gateway subprocess stayed in NORMAL through an isolated upstream broker
outage with low ingress.

### Observability and limitations

The enabled summary records `sample_observed_monotonic` in process-local
monotonic seconds and computes `sample_age_seconds` and `pressure_seconds`
at publication. A failed sample has null fill fractions and
`sample_valid = false`. State changes emit `adaptive_transition` events.
`rate_limit_rejected_in_pressure` counts observed rate denials while in
PRESSURE. Estimating how many denials adaptation adds requires paired runs.

Forwarding waits, including waits for upstream PUBACK, can delay the sampler
and summary publication. When the worker resumes after a gap longer than two
intervals, the next valid sample starts a fresh confirmation period. Samples
measure instantaneous queue occupancy and can miss bursts between reads.
Admission still occurs after enqueue. The Pi resource and latency benefits
described below remain physical hypotheses for M07.3.

## M07 finalization

M07.3 ran 15 matched Static/Adaptive comparisons on a Raspberry Pi Zero 2 W.
All 15 completed Adaptive runs stayed in NORMAL. Their maximum observed
ingress fill was 37.3%, below the 75% threshold. The 1,900-byte Static
calibration at 50 messages/s/device peaked at 52.64%. The 60 messages/s/device
run reached 99.89% and hit the 95% stop guard. The final snapshot recorded
716 ingress-full rejections and 144 committed pending Outbox rows. Visible
controller timestamp gaps reached 3.87 s in summaries polled at one-second
intervals. The poll may miss intermediate worker observations.

A supplementary Static probe at 40 messages/s/device instrumented the
unchanged worker and exercised two authenticated devices through the
isolated TLS path. During its 30 s high phase, the durable Outbox acceptance
operation occupied 14.72 s of worker elapsed time, versus 1.83 s for MQTT
confirmation and 1.90 s for the Outbox acknowledgement operation. In the
one-second interval ending at peak ingress fill of 82.27%, callback admission
took 5.6 ms in aggregate and Outbox acceptance occupied 917 ms of worker
time. The largest one-second rise, from 17.41% to 33.78%, coincided with
972 ms in the same durable acceptance operation. The measurements include scheduling, SQLite
work and I/O waiting. They cannot apportion a specific SQLite operation,
attribute all stalls to storage, or establish a universal bottleneck.

The callback performs size and capacity checks and enqueues the message.
The worker then checks the topic and registry, applies its device's bucket,
and proceeds to payload, identity, freshness, replay and durable acceptance
checks. Existing Outbox rows still require verified TLS forwarding and a
PUBACK before durable acknowledgement. Adaptation can avoid validation
and new durable writes. Callback work and previously committed delivery
remain required. The same worker services forwarding, acceptance and
controller samples, so any long worker operation can delay confirmation.

At 1 and 2 messages/s/device, all 2,160 offered publications were delivered
across the twelve prior paired runs. Mean paired CPU changes were −0.020
and +0.183 percentage points of one core. Median paired cgroup-memory
changes were −0.012 and −0.029 MiB. The mean paired relative accepted
processing p95 changes were +166.3% and +21.8%, respectively. The provisional
10% latency objective was missed and per-run p95 was variable. The 20
messages/s/device runs offered no useful baseline time above the threshold
for a percentage reduction.

Three isolated functional bursts used temporary 2% and 0.8% thresholds with
the original 1 s cadence and 3 s/10 s confirmations. One entered PRESSURE
after 3.53 s of qualifying samples, lowered both independent bucket refill
rates from 5 to 2 tokens/s, and returned to NORMAL after 10.37 s of
qualifying recovery samples. Timed bucket traces verified fractional balance
preservation in both directions. All 278 accepted payloads in that run
matched the isolated receiver, including original timestamps and
measurements. That run logged 955 rate-limit rejections in PRESSURE. The
other two runs stayed in NORMAL despite fill above the temporary high
threshold, and the worker traces showed interrupted confirmations.

The paired 40 messages/s/device experiment used a frozen temporary 20%/8%
profile. The Static execution completed. The Adaptive execution entered
PRESSURE, and then sustained 95% ingress fill for five seconds, triggering
the unchanged abort guard. It reached 99.89% and left 28 committed test
payloads, preserved in the evidence. One additional PUBACK was logged
after receiver capture closed. Downstream receipt of that UUID is
unverified. The attempt ended before a comparable
pair, so there is no measured comparative valid-message acceptance cost,
queue relief, or recovery speed at that point. No higher workload was
attempted. Physical correctness was demonstrated under a temporary
functional profile. In the lower-load asymmetric run the quiet device
delivered all 25 messages offered during the busy phase. The controller
stayed in NORMAL, so quiet-device service under PRESSURE remains
unverified. Physical effectiveness is inconclusive.

Production remains on Static Rate Limiting at 5 tokens/s/device with a
10-token burst. Adaptive stays disabled by default and is available as an
experimental option. Neither temporary profile was installed in production.
The application, configuration, and service were left in place. The
finalization release leaves the M07.2 runtime, configuration templates,
and tests unchanged. The isolated Gateway suite again passed ARM-01 through
ARM-15 and 268 automated tests with two installed-systemd cases deselected.

## Decision and scope

Prototype one opt-in, two-state controller. Use ingress occupancy to reduce the
refill rate of the existing per-device token buckets when the Gateway is
consistently behind. This can save JSON and schema validation, replay checks,
and SQLite writes; it can shorten queue drain when that work is the bottleneck.
The limiter runs after enqueue, so it cannot throttle arrivals or directly
prevent callback-side saturation. The approved design called for an isolated M07.2
implementation. A meaningful resource benefit on the Pi remains a hypothesis
for M07.3, and production enablement has no approval from this design.

The concrete failure mode is a sustained ingress backlog while a single worker
does validation, durable acceptance and forwarding. Static caps keep queues and
files bounded. Under downstream delay or expensive processing, the queue can
still remain full and drop new messages. The controller should speed recovery
from admission-driven backlog, preserve normal behavior, keep independent
per-device limits, and protect every committed row. A reduction in valid
acceptance is a cost. An experiment must measure that cost alongside queue,
CPU, memory, and latency changes.

## Verified evidence and current limits

The physical baseline is the M06.5 report at qualified main
`0e91a32f62d407231c543d4a145bf7f8c3b480c4`. The raw CSV and recalculation
remain in ignored reports. This was one physical Node with a read-only MQTT
observer overlapping the second half of the sample window.

| Physical Pi baseline | Recomputed result |
|---|---:|
| Duration and samples | 300.003 s by last monotonic offset, 61 snapshots |
| Physical acceptance rate | 30 accepted and 30 confirmed in about 300 s, approximately 0.100 msg/s |
| Gateway CPU average / peak | 1.04% / 1.40% of one core, over 60 tick intervals |
| Gateway RSS average / peak | 32.73 / 32.89 MiB |
| Gateway cgroup memory average / peak | 19.48 / 20.03 MiB |
| Minimum available system memory | 219.76 MiB |
| Peak CPU temperature | 47.24 °C |
| Sampled ingress / application high-water mark | 0 / 681 B |
| Normal / outage Outbox sampled peak | 0 / 5 messages |

The M06.4 isolated **Ubuntu** runs sent 30 messages per device. At 2 and
5 msg/s/device, each run accepted and confirmed 60 with no rejections. At the
nominal 30 msg/s/device point it accepted and confirmed 28, and rejected 32.
These fixtures exercise the limiter and accounting. Neither the Ubuntu stress
results nor the lightly loaded Pi trace establish Pi saturation, service rate,
or a usable control threshold. The Pi normal trace also cannot resolve
sub-five-second queue changes.

The static settings below stay authoritative. Audit values are from the common
configuration and M06.5 effective settings, not measurements of capacity.

| Existing protection | Current setting and behavior |
|---|---|
| Rate limiting | 5 tokens/s/device, a 10-token burst, independent buckets for configured devices |
| Ingress and payload | 1,000 messages or 1 MiB estimated bytes, whichever binds first. Payloads above 2,048 B are refused before enqueue. |
| Replay | 120 s past and 30 s future windows, 600 s replay TTL, pending rows protected beyond TTL |
| Outbox | 10,000 pending messages or 8 MiB of payload bytes, no eviction. Max 10 delivery attempts/s, with backoff starting at 1 s and capped at 16 s. |
| SQLite and storage | WAL with full synchronous commits, 64 MiB database page budget, 4 MiB WAL pressure threshold, 16 MiB free-space floor, 256 MiB aggregate application storage budget |
| Process and logs | MemoryHigh 96 MiB, MemoryMax 128 MiB, MemorySwapMax zero. JSONL rotation at 4 MiB with seven backups. |

[Defaults](../config/common.toml) · [Systemd limits and hardening](../config/simugw-pi.service) · [Outbox guards](OUTBOX_CONFIGURATION.md)

## Actual admission and delivery path

| Order | Source and execution context | Work performed |
|---|---|---|
| 1 | `mqtt.Connection.__init__`, `start` and `__main__.main.enqueue`, Paho local network loop | Broker ACLs and authentication precede Gateway receipt. Paho reads and decodes MQTT and dispatches the callback. Local QoS 1 receipt and broker acknowledgment do not represent a durable Gateway commit. |
| 2 | `ingress.Ingress.put`, callback thread | Calculates the queue charge as payload bytes plus topic UTF-8 bytes plus 256 B. Under the ingress lock it checks oversize, byte and slot limits, updates drop counters or enqueues the topic, payload and transport flags. There is no token-bucket decision here. |
| 3 | `__main__.main` and `Ingress.get`, main worker | Removes the item and adjusts queued bytes. `Processor.process` starts its monotonic timer, increments received, matches the topic, extracts the device and verifies registry membership. Those costs occur before `Bucket.take`. |
| 4 | `processing.Processor.process` and `Bucket.take`, main worker | Refills and spends only that device's tokens. A denial takes the existing `RATE_LIMIT_EXCEEDED` accounting path. Admission then checks QoS, retain and payload length, decodes UTF-8/JSON with strict rules, validates schema and registry numbers, parses UUID and UTC time, and checks identity, permitted measurements, diagnostics and freshness. Malformed traffic under a registered topic consumes a token in the existing order. |
| 5 | `outbox.Outbox.accept`, main worker | Serializes forwarded data, checks WAL and disk budget, and starts one SQLite transaction. Pending and replay checks come before the inserts. Replay claim and Outbox row commit together, then the worker records `ACCEPTED`. A failed commit or capacity refusal leaves no claim for the rejected UUID. |
| 6 | `__main__.main`, `Processor.drain`, `Forwarder.publish_stored`, and `Outbox.acknowledge` | The main worker drains the FIFO with pacing and retry, using the Paho upstream network loop for TLS MQTT. The worker itself can wait for PUBACK, up to the configured 10 s, and commits removal only after confirmation. Pending payload bytes are retained across retries and restarts. Forward confirmation is a broker event. Consumer delivery or Influx storage is a separate observation. |
| 7 | `Processor.summary`, `Ingress.summary`, `EventLog`, and `__main__.main` | The loop aggregates callback-side rejects, flushes bounded JSONL and publishes the current process, readiness, acceptance/rejection, ingress and Outbox snapshot. Ordinary summary changes are written at most about once a second, with health changes allowed sooner. Main-loop stalls delay snapshots. |

[Main loop](../src/gateway/__main__.py) · [MQTT](../src/gateway/mqtt.py) · [Ingress](../src/gateway/ingress.py) · [Processor and bucket](../src/gateway/processing.py) · [Atomic Outbox](../src/gateway/outbox.py) · [Event logging](../src/gateway/eventlog.py)

Additional denials can skip step 4's expensive checks and step 5's database
work. Every dequeued item still incurs the preceding MQTT, queue, topic,
identity, and token-accounting costs. A rejected item still updates metrics
and logs an aggregated reason. Less admitted work may improve dequeue
throughput when parsing or SQLite commits dominate. It cannot directly
reduce bytes arriving at the broker, Paho callback work, FIFO competition,
or latency spent waiting for upstream PUBACK. A slow or stalled forwarding
call can let ingress grow while the controller is unable to sample. Already
committed rows still consume their delivery work. Outbox growth slows only
if new commits decrease relative to confirmed departures. A reconnect,
successful send, or low Outbox count establishes no inbound headroom on its own.

Existing isolation is per registered topic/device **at the bucket**, not at the
shared FIFO. The broker ties identity to its authenticated ACL. A noisy sender
can still compete for pre-admission queue slots. Preserve the current ordering,
including the consumption of tokens before expensive payload validation, and
measure both devices separately.

## Control signal and policy

Use one pressure indicator, the larger of queue slot fill and estimated byte
fill. Either static cap can bind first. Read the count and bytes at one sample
in the existing main loop, via the ingress lock and the existing queue size.
On the normal runtime path the main worker owns dequeue and sampling, and the
callback owns enqueue through the ingress lock. The result is an instantaneous
sample. It can miss bursts between observations, and estimated bytes include
a fixed allowance rather than a direct Python heap measurement. Sample once
per configured interval without scanning queue contents.

| Signal | Value and cost | Role |
|---|---|---|
| Ingress fill | Existing estimated bytes, plus queue size and configured slot cap. One bounded in-process snapshot. | Sole control input. It measures sustained backlog even when bytes or slots bind first. |
| Gateway cgroup memory | `memory.current` for the process's cgroup. A small periodic file read, with cgroup-path discovery once in the benchmark sampler. Includes service memory charges such as cache and is different from RSS. | Observe. A higher amount does not identify work avoidable by lowering message admission. Reconsider only if data isolate a repeatable memory-pressure precursor missed by queue fill. |
| Gateway CPU and RSS | CPU from monotonic intervals and `/proc/<pid>/stat` ticks, RSS from resident pages. Sample outside the controller. | Observe cost and overhead; CPU also depends on callback and forwarding work, RSS does not directly measure queue backlog. |
| System available memory and temperature | `/proc/meminfo` and a thermal-zone read from the sampler. Host-wide and affected by other services. | Observe and use as experiment stop guards. |
| Outbox and delivery | Existing pending count, payload bytes, file sizes, readiness and counters. | Observe durability, downstream lag and recovery. Outbox caps still control capacity; upstream disconnection by itself never changes the admission rate. |

```mermaid
stateDiagram-v2
    [*] --> NORMAL
    NORMAL --> PRESSURE: valid fill at or above high threshold for pressure duration
    PRESSURE --> NORMAL: valid fill at or below low threshold for recovery duration
```

In NORMAL, preserve the configured rate, burst and processing order. In
PRESSURE, lower the refill rate globally while each device keeps its own
balance. Both modes continue draining committed rows. At equality a high
sample qualifies for entry, and a low sample qualifies for recovery. A sample
between thresholds retains the state and clears any pending transition.
Elapsed holds start at the first qualifying sample, not at an assumed earlier
threshold crossing.

All adjustable values below are **provisional M07.3 hypotheses**. Rate and burst
in NORMAL are the existing configuration, not new controls.

| Parameter | Initial value | Interpretation |
|---|---:|---|
| NORMAL refill | Configured 5 msg/s/device | Read from `rate_limit.tokens_per_second`. |
| PRESSURE refill | 2 msg/s/device | Reduces steady-state expensive work if queued demand uses the tokens. Existing balances initially permit bursts. |
| Burst capacity | Configured 10/device | Shared limit across both states; no transition bonus. |
| Sampling interval | 1 s | Best effort on the processing loop. No background sampler or catch-up ticks. |
| High / low occupancy | 75% / 25% | Deliberate gap to reduce state churn. |
| Pressure / recovery confirmation | 3 s / 10 s | Elapsed monotonic time across consecutive qualifying observations. At one-second cadence these require 4 / 11 samples including both ends. |

At a 75% trigger, slot headroom is 250 messages and byte headroom is
256 KiB. At 60 arrivals/s and a stalled worker, the slot headroom lasts
about 4.17 s. With near-maximum payloads charged at about 2.3 KiB each, the
byte headroom lasts about 1.9 s at that same offered rate. At a 681 B charge
the slot cap would bind first. These are illustrative queue arithmetic at given
arrival/exit rates, not observed Pi throughput. A short overload can fill the
queue before pressure confirmation, particularly with larger packets, bursts
or an upstream wait. Even with a healthy cadence, observing the first high
sample can take one additional sampling interval. The hard limits continue to
protect the process regardless of response time.

## Rate transition and failure behavior

`Bucket.take` refills lazily on each call. Assigning a new rate directly would
apply it to elapsed time since the last access. Add a rate-change operation
that settles each bucket at one shared monotonic boundary using its **old**
rate, caps the result at the configured burst, updates `last`, then changes the
rate. No tokens are consumed by this operation. Fractional balances and normal
idle accumulation are retained. With 1 token at t=0, rates 5 then 2, and a
transition at t=0.4, the balance is 3 at the boundary and 4 at t=0.9 before
spending. Recovery applies the same rule in reverse; it gives no instant refill.

The existing main thread owns all rate changes and calls to `take`. The callback
continues to know only the ingress queue, so bucket locks are unnecessary.
Buckets are currently populated once from the device registry at startup. A new
configured device gets the effective rate and the existing startup burst on
creation; there is no live registry reload or automatic device enrollment.
The controller preserves topic and broker security, the validation pipeline,
payload transformations, and persisted acceptance.

| Condition | Deterministic behavior |
|---|---|
| Startup and process restart | Start in NORMAL with the usual per-device startup burst, fresh monotonically timed state and no remembered pressure. Reopen existing SQLite state through the unchanged Outbox. |
| Mode disabled | Leave controller and its rate-change path inactive, with the existing configured rate, counters and acceptance sequence. The benchmark uses the same observation method in both modes. |
| Unknown sample, sampling error, or invalid count/bytes | Keep the current state and effective rate, clear any pending hold, and report sample invalidity. Missing samples cannot raise the admission rate. Do not catch storage or processing failures through the sampler. |
| Sample resumes after a gap | A gap greater than two configured intervals breaks evidence of continuity. Clear the hold, treat the resumed reading as the first possible qualifying sample, and never insert retrospective samples. |
| Sustained overload | Stay in PRESSURE once entered; the ingress, Outbox, storage, logging and cgroup limits remain effective. Report observed drops. No resizing, dynamic unit limits or deletion of accepted telemetry. |
| Sustained recovery | After the low hold, restore the configured rate with old-rate settlement and no token gift. Values in the hysteresis band by themselves cause no transition. |
| Upstream outage or Outbox full | Keep accepting subject to existing policies when ingress allows it. Connectivity and pending size alone are observational. A capacity refusal stays an `OUTBOX_FULL` outcome and retains existing accepted rows. |

This controller is an admission trade-off. It cannot make pre-commit delivery
lossless or defend against every denial-of-service condition. Measure results by
workload cause. If queue pressure is driven by enqueue/envelope work and the
measured downstream saving is immaterial, defer this controller. The smallest
separate candidate for that cause is an opt-in early admission point using the
*same* per-device bucket following topic and registry checks and the existing
payload precheck, before enqueue, with explicitly synchronized ownership.
That changes token timing and queue-full attribution and needs its own
security, fairness and accounting review before any implementation. If
PUBACK waiting is the cause, flag the forwarding wait for separate design
instead of claiming that an earlier rate decision resolves it. No boundary
placement or transport redesign is in M07.2.

## Configuration and observability

Use the common TOML plus environment-override merge already in `config.load`.
The intended default section for M07.2 follows. An absent section is disabled.
The normal rate and burst remain in `rate_limit`. Enabled values must be finite,
numeric and positive where applicable, with `0 <= low < high <= 1` and
`0 < reduced < normal`. Positive holds shorter than the interval add no useful
resolution; reject that configuration for enabled mode. Invalid enabled
configuration fails startup validation. Existing configurations without this
section retain their current behavior.

```toml
[adaptive]
enabled = false
reduced_tokens_per_second = 2.0
sample_interval_seconds = 1.0
high_ingress_fraction = 0.75
low_ingress_fraction = 0.25
pressure_confirmation_seconds = 3.0
recovery_confirmation_seconds = 10.0
```

Extend the existing summary with an `adaptive` block when enabled. Include state,
effective refill rate, last sample's slot and byte fill and effective pressure
fraction, sample validity and observation time, transition count, monotonic
seconds in PRESSURE, and
`rate_limit_rejected_in_pressure`. The last value is an observed subset of
`RATE_LIMIT_EXCEEDED`, since even a static bucket could have denied some of
those messages. A single run cannot infer the incremental count exactly.
Use paired workloads for the cost attributable to the policy. Emit a bounded
structured event on transitions with prior and new state, reason, occupancy,
and effective rate. Coalesce sample failure status in the summary. Avoid
per-sample INFO events. Use the existing summary write cadence. Derive sample
age and open pressure duration when publishing or reading a snapshot so clock
movement alone does not mark it dirty. Keep the original rejection reasons and counters, and
add no rejections to existing totals for state transitions.

After the worker and ingress drop events have been reconciled, `received =
accepted + total rejected` still holds. For one process invocation, under
quiescent sampling `recovered_pending + accepted = forwarded_confirmed +
pending`; retries count attempts separately. Compare per-device totals and
fixture UUIDs without claiming that the early rate denial log parsed an ID.

## M07.2 implementation plan

| Existing path and entry point | Change proposed for M07.2 | Reason and checks |
|---|---|---|
| `config/common.toml`, `config.py::load` | Add an optional disabled section, merge defaults and validate enabled bounds after merging. | Existing profiles keep the static policy. ARM-01, ARM-10, ARM-15. |
| `ingress.py::Ingress` | Add one bounded occupancy read using the existing lock, byte count and queue size. Use the configured caps as denominators. | Detect either bottleneck without changing `put`, `get`, or rejection order. ARM-03, ARM-04, ARM-06. |
| `processing.py::Bucket`, `Processor.process` | Share the refill calculation between `take` and a timestamped rate setter. Switch all registered buckets from the processing thread. Count existing rate denials in PRESSURE as a subset. | Preserve tokens, per-device budgets and existing reason codes. ARM-02, ARM-05, ARM-08, ARM-09, ARM-12, ARM-15. |
| `__main__.py::main` and one small pure controller module under `src/gateway/` | Run a due sample before dequeue at most once per interval. The controller tracks the state, hold, sample health and counters with an injected monotonic clock. Attach events and state to existing logging/summary. | The pure policy can be tested without I/O or sleeps. ARM-03, ARM-04, ARM-06, ARM-07, ARM-10, ARM-11, ARM-14, ARM-15. |
| Existing Gateway unit and broker fixtures | Add fake-clock policy tests and focused integration assertions to existing test layout. | Reuse temporary SQLite, configured broker/TLS fixtures and existing transport contracts. ARM-01 through ARM-15. |

No changes are planned to Mosquitto, the Node, the Outbox implementation or
schema, the Server, or the systemd unit for this prototype.

```text
start state NORMAL, next_due = monotonic(), hold_from = none
each processing-loop iteration, before dequeue:
    if enabled and monotonic() >= next_due:
        t = monotonic()
        next_due = t + interval
        sample = ingress_occupancy() or invalid_result
        if invalid:
            hold_from = none
            clear continuity
            report sample invalid; keep state and rates
        else:
            if last valid sample is absent or t - last_valid > 2 * interval:
                hold_from = none
            last_valid = t
            fill = max(sample.queued_bytes / byte_cap, sample.queued_messages / slot_cap)
            qualifies = fill >= high if NORMAL else fill <= low
            if not qualifies:
                hold_from = none
            else:
                if hold_from is none: hold_from = t
                duration = pressure_confirmation if NORMAL else recovery_confirmation
                if t - hold_from >= duration:
                    destination = PRESSURE if NORMAL else NORMAL
                    new_rate = reduced if destination is PRESSURE else configured_rate
                    for each existing bucket:
                        settle at t using the old rate, clamp to existing burst
                        set last = t and rate = new_rate
                    set state = destination and clear hold_from
                    record transition, time under pressure, and occupancy
    perform existing dequeue, process, drain and summarize operations
```

The sampler validates both measurements before division. The implementation
must initialize with caps already validated and limit ordinary sample failures to
the sampling path. Rate transitions, state counts and pressure-time accounting
use monotonic time. UTC remains available for event labels and source freshness.

## M07.2 deterministic verification

Use injected monotonic time, existing `test_processing.py` patterns, temporary
SQLite and the isolated Gateway broker harness. Each fixture advances the
clock explicitly. No sleep is needed in controller or token accounting tests.

| ID | Test and assertion |
|---|---|
| ARM-01 | Omit the section and explicitly disable it. Run identical scripted topics and timer inputs. Decisions, quota, existing counters, and stored payloads match the static fixture. |
| ARM-02 | Feed low occupancy with a configured rate and burst different from defaults. Verify that the normal settings are used unchanged. |
| ARM-03 | Cross high briefly. Include an invalid gap and a later isolated high sample. No transition occurs. |
| ARM-04 | Hold high for the exact duration, testing both byte-full and slot-full vectors. The boundary changes state once, with no change just beforehand. |
| ARM-05 | Exhaust balances in PRESSURE. Advance fake time and verify reduced refill/spend decisions on both buckets. |
| ARM-06 | Alternate values around both thresholds and in the band. Verify holds reset, state is retained in the band, and transitions require consecutive qualifying evidence. |
| ARM-07 | Keep valid samples at or below low until the exact recovery boundary. Rate returns to configured normal once and not earlier. |
| ARM-08 | Test piecewise refill, fractional balance, a nearly full bucket, idle buckets, and both transition directions. Clamp at burst without adding extra tokens. |
| ARM-09 | Exhaust one bucket while the other still admits. At the state change use one timestamp and retain different device balances, and confirm unknown-device handling. |
| ARM-10 | Supply missing, NaN, negative and over-cap samples, and a sample gap. Freeze the effective rate and clear the hold in either state. A resumed sample starts a fresh hold. |
| ARM-11 | Restart while in PRESSURE. The new controller starts NORMAL with the static startup balance, and existing replay/Outbox state remains. |
| ARM-12 | In both modes where tokens permit, verify transport flags, topic/payload identity, sensor permissions, timestamp windows and replay. Confirm a rate-denied UUID has no new durable claim. |
| ARM-13 | Commit rows, enter/exit PRESSURE and recover forwarding. Compare accepted SQLite payload bytes and original timestamps and check the no-confirmation retention path. |
| ARM-14 | Stop only the isolated upstream, let pending grow while ingress remains low, then recover. State stays NORMAL, pending drains and stored UUIDs match. |
| ARM-15 | Check snapshots and transition events, elapsed pressure time, sample health, and subset accounting. Reconcile accepted/rejected/pending/forwarded counts across both states and include counter reset at restart. |

[Bucket unit fixtures](../tests/unit/test_processing.py) · [Broker fixtures](../tests/conftest.py) · [Outbox cases](../tests/unit/test_outbox.py) · [Isolated runner](../scripts/ci-test.py)

## M07.3 paired Pi experiment

Test the same M07.2 program, Pi Zero 2 W environment, and static caps with only
`adaptive.enabled` differing. Use an isolated Pi test process, separate state,
bindings and least-privilege test credentials. A dedicated equivalent Pi is
preferred. If only the production Pi is available, explicitly establish
coexistence and an authorized window with attributable resource isolation before
testing. Defer if isolation or protection of production traffic cannot be
established. Run the two synthetic Node publishers, TLS upstream broker and
receiver on Ubuntu. The dedicated ingress MQTT listener must be reachable only
through an approved isolated path, such as an authorized test-only tunnel on
loopback. Record link/tunnel costs and keep the path the same in both modes.
No production broker trust setting, database, credentials, Docker volumes or
InfluxDB receiver is used. Use fresh SQLite test state, separate ports and
independent JSONL output per run. Attest the actual subscriber endpoints and
broker ACLs before sending. TLS/certificate validation remains on upstream.

Use `scripts/node.py::payload` for contract-shaped samples and the monotonic
deadline pacing style in the existing stress fixture. The stock CLI has a
loopback/default-port endpoint and sleeps after publish. Reuse its payload
helper and the existing bounded fixture pacing with the isolated endpoint
instead of treating CLI pacing as measured offered load. Keep independent
clients, device-appropriate measurements, fresh UTC and fresh UUIDs per run,
equivalent field order and payload-size distributions, and matched scripted
arrival times. Record actual send and broker-confirm counts by device; retain a
fixture UUID list. Verify clock synchronization and TLS before running the
workload. Exclude production telemetry from every result.

| Workload | Initial offered rate per device | Duration |
|---|---:|---:|
| Low | 1 msg/s | 60 s |
| Normal | 2 msg/s | 60 s |
| Configured limit | 5 msg/s | 60 s |
| Excess | 20 msg/s | 60 s |
| Burst and recovery | 30 msg/s then 1 msg/s | 30 s then 60 s |

Start with a short idle warm-up until both connections are ready, Outbox and
ingress are empty and the sampler cadence is stable. Use the same initial state
and warm-up in both modes. Run at least three paired repetitions per selected
scenario and alternate the Static/Adaptive order. Between runs allow both
queues, CPU load and temperature to settle to comparable starting values.
Use the same observer in both modes and report peak sample interval and missed
samples. The experimental ingress observer may capture the same queue slot and
byte snapshots in both modes without enabling control. Report state recovery
time from the change in offered load to NORMAL and first sustained low
occupancy, with undefined values when no transition occurred. Use the isolated
upstream-outage case separately to verify durable acceptance and recovery;
upstream disconnection alone is not a calibration tool.

**Calibration.** Run the prescribed points first, in Static, to find
repeatable backlog. Verify that the offered pace was attained. Use CPU, queue
shape, admissions and forwarding timing to distinguish admission cost from
callback-only or upstream-stall pressure. If the static limiter absorbs the
loads without observable backlog, use only bounded prescreen probes under the
same stop guards. Try representative valid payloads within 2,048 B, then
short 30 s increases of 10 msg/s/device from the 30 msg/s point, up to
60 msg/s/device, only if the previous probe stayed inside the guards. This
ceiling is an experimental safety bound, not a capacity estimate. For useful
prescreen data compare the refill-rate candidates, actual queue charge and
binding cap, sampling delays and time from threshold to saturation. Calibrate
high/low thresholds, sample/confirmation timing and reduced rate from
repeatable traces. Choose a recovery duration that avoids switching back
within the measured recurrent bursts. Include both devices and, if
needed, a bounded asymmetric pair to measure a quiet peer during a noisy
peer's overload. Freeze all selected values and predeclare the paired analysis
before final comparisons. If no safe repeatable pressure is observed, report
the benefit as unverified and do not enable production adaptation.

**Measures.** Compare actual offered, accepted, rejected by reason and
forward-confirmed rates. Record process CPU average/peak, RSS, cgroup memory,
system available memory, ingress max/percentiles/time above high, Outbox
pending messages/bytes, transitions, enabled-mode overhead, and per-device
delivery counts. Compare CPU time per offered and per accepted message, plus
the valid-message acceptance cost and recovery time. Measure processing
latency from entry to `Processor.process` after dequeue through its result
timestamp before emitting the event. Split accepted and rejected distributions
and report median, p95 and p99 with sample counts. Existing aggregated
rejection rows do not carry a per-message latency distribution; only use a
matched bounded test observer for those percentiles, or report the gap.
Forward `latency_ms` is one attempt from immediately before publish through
ACK/failure bookkeeping. If queue residence is needed in calibration, capture
enqueue-to-dequeue monotonic timestamps in an identical bounded test probe in
both modes. Never subtract source UTC from `processed_at` as a CPU or worker
latency measure. Broker confirmation and persistence are separate.

**Decision criteria.** Normal operation should retain per-device delivery and
show no sustained transitions at 1 and 2 msg/s/device. Start with provisional
overhead bounds of +1 percentage point of one CPU core on average, +2 MiB
median cgroup memory and +10% accepted processing p95, with measurement
precision and sample size reported. At an empirically repeatable high-load
point, require a paired improvement in sustained ingress pressure, initially
targeting at least 20% shorter time above the frozen high threshold or faster
recovery by the same proportion across comparable pairs. Use percentages only
when the static denominator is measurable and positive. Report the paired
valid-message acceptance difference, queue-full drops and tail latency rather
than attributing a win to rejecting traffic. The quiet device should retain
its actual offered service in the asymmetric probe. Review total losses and
CPU/memory trade-offs together. Condition the result on the type of pressure
observed, and leave disabled if the candidate only lowers accepted throughput.

**Stop guards.** Verify disk headroom against the isolated stack and test file
budgets on both hosts before allocating. M06.5 reported only about 491 MiB free
on Ubuntu. Do not reuse that observation as a current free-space value. Agree
a free-space budget for the intended test paths and a fixed log size before
starting, without cleaning production volumes. Use provisional early stops
such as 80 MiB in the isolated Gateway cgroup before the 96 MiB high limit,
available system memory below 96 MiB in two consecutive samples, temperature
at or above 70 °C, ingress at or above 95% for five seconds, new memory
pressure/limit events, resource sampler failure, readiness loss, or suspected
production interference. These are conservative experiment abort points and
must be reviewed with the hardware setup. Stop both publishers on an abort,
let the test Outbox drain if safe, and preserve the trace and stopping reason.
Never pursue a deliberate production OOM or remove static bounds. Count aborts
as outcomes; do not silently discard them.

[Synthetic payloads](../scripts/node.py) · [Existing bounded load pacing](../tests/stress/test_stress.py) · [Isolated regression procedure](../../docs/REPOSITORY_CHECKS.md)

## Acceptance and next milestone

The source audit establishes a causal case for reducing avoidable downstream
work under ingress pressure, with clear limits where work precedes admission.
M07.2 can implement and verify this off by default without touching transport,
security ordering or durable delivery. M07.3 must establish whether the
prototype helps on the physical target and at what acceptance cost. No
controller, production change, or physical experiment was made for M07.1.
