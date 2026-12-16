# Multi-Agent Triad Cross-Audit Protocol

## 1. Role Separation Matrix

| Node | Primary Duty | Hard Boundary |
| :--- | :--- | :--- |
| **Node 1: Repo / Interface Agent** | Edit code/rules, maintain project ledger, run first-pass self-tests | Cannot self-certify release; cannot bypass branch protection |
| **Node 2: Isolated Sandbox Cross-Auditor** | Run deterministic gates on raw real deliverables inside read-only, network-isolated sandboxes | Cannot mutate target repo; must export raw stdout/stderr + `SHA256SUMS` |
| **Node 3: Air-Gap Synthesis & Visual Red Team** | Verify receipt hash integrity, cross-check reports against raw logs, inspect real-device screenshots, probe rule blind spots | Cannot push code; cannot backfill memory; cannot issue verbal release |
| **Human Operator** | Arbitrate value judgments, grant exemptions, execute final merge/release | Holds non-delegable definition power and veto authority |

## 2. Standard Evidence Bundle Layout

A compliant Node 2 handoff archive should contain:

- `audit-report.md`: Sentence-level pre-tagged report passing `gate_report.py`.
- `evidence/SHA256SUMS`: SHA-256 checksums for every file inside `evidence/`.
- `evidence/runs.tsv`: Tab-separated execution ledger (`run`, `branch`, `rc`, `input`, `sha256`, `arguments`).
- `evidence/revisions.txt`: Exact commit hashes of the audited branches or rule kits.
- `evidence/sandbox-wrapper.txt`: Isolation command proving read-only input binding and no network egress.
- `evidence/*.stdout` and `evidence/*.stderr`: Unmodified raw outputs from every gate run.
- `screenshots/` (optional but required before final release): Desktop and mobile real-device renders.

## 3. Standard Output Schema (3-Tier Human Sign-Off)

### 0. Audit Metadata

- **Targets**: `<filenames + byte sizes + SHA-256>`
- **Execution Mode**: `Terminal Hard Gates + Cross-Audit` or `Air-Gap Static Review (No Terminal)`
- **Evidence Integrity**: `SHA256SUMS verified (N/N)` or `Not supplied`

### 1. Sentence-Level Pre-Tagged Findings

- `【实看】` `<visual defect>` `[screenshot · component anchor]`
- `【实读】` `<verbatim fact or gate stdout>` `[file · line/field]`
- `【跨件比对】` `<conflict or delta>` `[anchor A vs anchor B]`
- `【推演】` `<risk or bypass deduction>`

### 2. Three-Tier Sign-Off Table

| Level | Finding | Evidence Anchor / Receipt SHA | Required Action |
| :--- | :--- | :--- | :--- |
| **Blocker (`阻断项`)** | Hard defects (G1 secret hit, truncation, unresolved release compliance, missing baseline, stale receipt) | `[anchor + sha256]` | Return to generation side |
| **Risk (`风险项`)** | Rule blind spots, blank visual inspection, non-fatal arithmetic/copy drift | `[anchor + sha256]` | Assess hardening or explicit tolerance |
| **Human Arbitration (`待人拍板项`)** | Value judgments (default view changes, scope/license exemptions, merge order, threshold definitions) | `[anchor]` | Human decision and sign-off |
