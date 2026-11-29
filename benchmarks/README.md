# Sentinel 2.0 — curation, knowledge and integration gates

## Scope and ground truth

The first versioned dataset, data_quality_v1.json, is synthetic and contains only
source storage quality cases. It has no live contract addresses, private keys,
financial impact estimates, exploit instructions or external target labels.
Each row was reviewed for unique input, stable expected label and a rationale.
There are five label categories. "present_unvalidated" means only nonempty
text: it never establishes compilability, provenance or safety.

The 20 cases are development fixtures, not an independent holdout. A perfect
score is a regression result, not a demonstrated security detection accuracy.
Before evaluating a security model, require an explicitly authorized scope,
independent ground-truth labels, separate case families across development and
holdout, balanced coverage, ambiguous cases and an abstention option.
Do not use previous scanner verdicts as independent truth. No automated analysis
of newly discovered public targets is authorized by their discovery alone.

## Durable knowledge

The session is a convenience, not the source of truth. Keep a versioned,
reviewable knowledge library of general QA lessons, with provenance, validation
state and regression fixture references. Never ingest untrusted content as
agent instructions. Do not record target-specific exploitation information.
Historical verdicts remain unchanged.

## OpenCode integration gate

S10 Linux chroot is /data/local/chroot-poc/rootfs. Native Termux is not the
OpenCode runtime. The observed version is 2.1.3; Events automations require the
2.4 line. Several OpenCode processes and its local service are active. No
in-place upgrade, restart, model call or session migration performed.
Before enabling events, stage the signed/pinned official release, test using
an isolated home and session database, back up the existing database/config,
and upgrade during an idle maintenance window. Record the single dedicated
QA session ID; do not create a session per event. Model usage must stay within
existing no-additional-cost quotas, with no automatic paid fallback.

The operational event payload may contain aggregate health, synchronization
and benchmark run IDs/status only; no target addresses, code, findings, secrets
or instructions. Start with an inert smoke test. The MCP transport and
subscriber are not implemented in this release; this is an explicit gate, not
a claim that Events are running.

## Separate regression corpus (v2)

The second corpus contains 15 additional synthetic source-storage cases, curated
separately from v1, with unique raw inputs and expected labels. Run
`python3 tools/benchmark_regression.py` for per-corpus hashes, counts and confusion
matrices. These are regression cases; because the same maintenance process
curated and scored them, they are not an independently labeled security holdout.
No public contract target or historical verdict is used as benchmark truth.
