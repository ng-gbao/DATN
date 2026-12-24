# DATN experimental results

Start with the [technical handover](m13/THESIS_TECHNICAL_HANDOVER.md) and [target table](m13/M13_target_comparison.csv). At 10 offers/s over 60 seconds, forward confirmations averaged 8.83/s for M0, 8.58/s for M1 and 9.23/s for M2. M0 has one run and M1 and M2 have two each from separate epochs. Treat these observations as descriptive. M2 was isolated. Production retained static Edge.

| Evidence | Interpretation |
|---|---|
| [M11 comparison](m11/M11_FINALIZATION_REPORT.md) · [attempts](m11/run-attempt-ledger.csv) · [metrics](m11/metric-definitions.md) · [charts](m11/charts/) | 48 verified entries, 8 of 13 gates passed. Original PARTIAL, closed with limitations. Check cohort and selection flags before pairing. |
| [G10 replay](g10/G10_TARGETED_REPLAY_REPORT.md) · [production check](g10/production-reconciliation.json) | Historical failure stands. Delivery of 102 original accepted UUIDs remains unknown. Timestamp-adjusted replay and fresh production checks are separate successes. |
| [G12 diagnosis](g12/G12_BOTTLENECK_DIAGNOSIS.md) | Supplementary diagnosis and proposed pacing change. |
| [M12 report](m12/M12_REPORT.md) · [target means](m12/M12_target_means.csv) · [audit](m13/evidence/m12-audit/audit.txt) | Eight verified rows. Two aborted attempts, 31 quota rejects and production interruption remain recorded. 558 original deliveries plus 72 recovered. Original PARTIAL, later closed by authorized exception. |
| [M13 report](m13/M13_REPORT.md) · [comparison](m13/M13_comparison.json) | Retained technical scope passed, including 750 typed M0 deliveries. Separate original roadmap unavailable. |

## Offline review

From the repository root run `cd results` then `sha256sum -c SHA256SUMS`. The list excludes itself. Use the experiment matrices, attempt dispositions and verification JSON under each phase to select runs. Compare the M1 and M2 columns in the M12 means with the corresponding M13 columns using the same window and units. Keep offer-cohort writes separate from all-window writes. IP bytes measure captured traffic, not airtime. PUBACK alone cannot establish database persistence. Short windows, one testbed and variable WLAN timing limit inference.

[Provenance](provenance.tsv) maps each file to its original ZIP member and pre-edit digest. Privacy edits mask workstation paths, operator and host identifiers and LAN addresses. Measurements retain their original precision. Archived paths in reports refer to the historical workspace. Resolve M11 history here under m11, M12 files under m12 and the selected M13 files under m13. The [archive register](m13/references/source-archives.json) includes earlier context. M13 embeds identical M07–M12 resume archives except the separately referenced M12 implementation checkpoint. The final M12 resume includes historical aborted evidence.

For a private audit, verify TRANSFER.sha256 from the frozen evidence root and use Gateway/.local/reports for the ZIPs below. Check ZIP CRCs and relative manifests. M12 and M13 SHA256SUMS require the frozen directories including private files. The release trace subsets retain original member paths for offline inspection. Raw captures, databases and sidecars, payload exports, operational logs, tooling, source copies, backups and interim packages stay local. The private review inventory records omitted member hashes. The archived audit describes earlier verifier runs. No physical rerun is needed for this review.

## Source ZIP SHA-256

```text
e60dd56452c76f5e9b0e079c64616ed4bbe755ff36cebae26e24aae15eb51e59  g10-production-20261220T150415Z.zip
b82a456d8f39429bb077d994fc99078b6317fbf6f36c77a13c5b5fb6cf136d8f  g10-replay-20261220T161506Z.zip
aacbab12b92a1b32f88e26eb0b8a9d993d1fd113ab49adb7f291097de29fa667  g12-bottleneck-diagnosis-20261220T163844Z.zip
e828693f72fa3f227761187a28e240c7678ca6c035ee9d3b1acc30c744373463  m11-finalization-20261217T180004Z.zip
6fbef9413679d8bb502a02da0795fa2ab9e0fcc55f22f26be7daf7773dc2d984  m12-resume-20261221.zip
b85bb1864b851977d7902dc22e8af2a17fef12685fc38ec9303e732f90782612  m13-finalization-20261221.zip
```
