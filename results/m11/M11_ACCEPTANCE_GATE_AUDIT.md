# M11 acceptance gate audit

## M11-G01 · PASS

Qualified baseline and current production protection. Compare Git trees, runtime identities, journals, production guard coverage and fresh typed persistence.

Verified entries 0 / 0.

Evidence paths `safety-verification.json`, `evidence/preflight/production-reconciliation.json`.

## M11-G02 · PASS

Physical normal-operation reference. 60 physical source records; validate complete source-to-Influx accounting.

Verified entries 0 / 0.

Evidence paths `evidence/original/evidence/physical/results.json`.

## M11-G03 · PARTIAL

Three verified Clean/Mixed/Noisy pairs each. Validate ordered matrix coverage and typed store reconciliation.

Verified entries 18 / 18.

Evidence paths `paired-comparison.csv`, `run-attempt-ledger.csv`.

Eight comparable composition pairs. Noisy repetition 3 uses historical M0 and power-saving-OFF M1. Both stored 180 valid records, with identical rejection counts. Timing and traffic differences require evidence of cohort equivalence.

## M11-G04 · PARTIAL

Full load sweep and service limit analysis. Check seven paired rates and measured achieved rates against quota and forwarding evidence.

Verified entries 14 / 14.

Evidence paths `throughput-results.csv`, `M1_BOTTLENECK_ANALYSIS.md`.

Seven verified within-cohort pairs. The 0.1–5/s, 8–12/s and two-device 10/s segments span three cohorts. A common-condition service curve or demonstrated cohort equivalence is missing.

## M11-G05 · PASS

Verified burst and recovery. Verify peak queues, burst recovery and reconciliation across both models.

Verified entries 2 / 2.

Evidence paths `reliability-results.csv`, `resource-results.csv`.

## M11-G06 · PASS

Isolated outage and restart verified. Check isolated outage/reconnect events and cross-PID durable recovery.

Verified entries 4 / 4.

Evidence paths `reliability-results.csv`, `experiment-results.json`.

## M11-G07 · PASS

Reconciled filtered bidirectional network measurements. Recompute IP bytes and packet counts and compare zero kernel drops.

Verified entries 48 / 48.

Evidence paths `traffic-results.csv`, `evidence/final-run-verification.json`.

## M11-G08 · PASS

Supported latency stages and clock uncertainty. Independent occurrence joins, percentiles and Chrony bound checks.

Verified entries 46 / 46.

Evidence paths `latency-results.csv`, `evidence/final-run-verification.json`.

## M11-G09 · PASS

Pi and Ubuntu CPU, RAM, queue and storage metrics. Verify process coverage and monotonic CPU windows with separate RSS and cgroup scopes.

Verified entries 48 / 48.

Evidence paths `resource-results.csv`.

## M11-G10 · FAIL

Typed data quality and durable acceptance accounting. Validate match of source oracle, accepted UUIDs, delivered Inbox rows and typed Influx records.

Verified entries 48 / 48.

Evidence paths `data-quality-results.csv`, `reliability-results.csv`, `evidence/final-run-verification.json`, `evidence/attempts/sweep-two-1-m1/attempt-01/g10-reconciliation.json`.

Historical accepted UUIDs unresolved across retained findings: 102. 48/48 selected completed runs pass individual accounting, including calibration and smoke entries. The historical abort remains unresolved.

## M11-G11 · PARTIAL

Paired comparison, variability and calibration. Check full paired population, all four calibration entries and uncertainty-aware differences.

Verified entries 42 / 42.

Evidence paths `paired-comparison.csv`, `M11_COMPARATIVE_EVALUATION_REPORT.md`.

All four trace calibration entries passed. Eight composition pairs support variability analysis and seven sweep pairs support within-rate comparisons. The third Noisy pair and a common-condition sweep comparison remain unsupported.

## M11-G12 · PARTIAL

Evidence-based bottleneck diagnosis and recommendation. Verify trace evidence for forwarding overlap, measured workload limits and candidate tradeoffs.

Verified entries 38 / 38.

Evidence paths `M1_BOTTLENECK_ANALYSIS.md`, `M2_OPTIMIZATION_RECOMMENDATION.md`.

Per-run traces support forwarding and spool contention observations, including the two-device pair. A comparable service curve and evidence isolating hardware capacity from policy and pacing remain unavailable.

## M11-G13 · PASS

Reproducibility, all attempt evidence, safety, cleanup and archive validation. Check source integrity, all execution attempts, isolated teardown and ZIP payload coverage.

Verified entries 48 / 48.

Evidence paths `M11_EXPERIMENT_RUNBOOK.md`, `run-attempt-ledger.csv`, `safety-verification.json`, `manifest.tsv`.
