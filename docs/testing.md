# Testing — flake-triage runbook (Q8)

Stdlib `unittest` only — no pytest, no new dependencies. The test-runner
decision (D12) belongs to Glenn; do not adopt pytest, coverage,
hypothesis, or mutmut in a PR. See `CONTRIBUTING.md` ("Tests") for the
same rule.

## Running the suite

From the repo root, with the scratch `TMPDIR` (the shared `/tmp` tmpfs
is 512 MB and has filled up during earlier runs, causing `Errno 28`
flakes in tests that use `tempfile`):

```sh
mkdir -p ~/workspace/vault-load-scratch/tmp
TMPDIR=~/workspace/vault-load-scratch/tmp python3 -m unittest discover -s tests -v
```

All tests must pass before opening a PR. Report the count you ran
(513 tests as of the Q8 merge — 491 on main at B3 plus the 22 new Q8
harness tests; the count moves).

## The rerun harness

`scripts/rerun_suite.py` is the Q8 rerun harness. It runs the full
suite N consecutive times (default 5) and, when a run fails, re-runs
ONLY the failing tests instead of the whole suite:

```sh
python3 scripts/rerun_suite.py [--runs N] [--reruns N]
    [--out PATH] [--suite NAME] [--quarantined TEST_ID ...]
```

- `--runs N` — consecutive full-suite runs (default 5).
- `--reruns N` — max reruns of one failing set (default 2). A rerun
  that passes marks the failure a flake; a rerun that still fails
  marks it a real failure and stops further reruns of that set.
- `--quarantined TEST_ID ...` — dotted test ids currently quarantined
  (skipped) per this runbook, e.g.
  `tests.test_nits_sweep.TestMcpHttp.test_http_body_over_1mib_is_413`.
  A green recording with an active quarantine records status
  `quarantined`, not `pass`.
- `--out PATH` — record path. Default:
  `docs/qa/runs/<YYYY-MM-DD>_<sha7>.json`, one file per run.
- `--no-record` — print the outcome without writing a record file.

Exit codes: 0 = all runs green with no quarantine active (clean);
1 = a flake was observed, a real failure remains, or a quarantine is
active (needs triage below); 2 = harness usage error.

The harness captures full unittest output for every run (stdout +
stderr) instead of piping it to `tail`: a failing run's evidence must
never be lost the way R3's first full-suite run was (errors=1,
output piped to `tail`, failure never identified).

The harness sets `TMPDIR` to `~/workspace/vault-load-scratch/tmp`
(creating it) when `TMPDIR` is unset, for itself and every subprocess
it spawns.

## Recording a QA run (QA-M15 shape, closeout QA D15)

Every harness run writes one JSON file per run at
`docs/qa/runs/<date>_<sha>.json` — never a single accumulating file.
The record carries the QA-M15 field shape, adapted for the vault per
the R2 amendment (Tracks 16/19): `timestamp_utc`, `suite_name`,
`machine` (the host/machine identifier, the `device_model` analogue),
`git_sha`, and `status`, plus the run evidence (`runs`, `reruns`,
`flakes`, `quarantined`, `quarantine_notes`). `android_api` is dropped
— no Android in the vault — and the benchmark fields `cold_start_ms` /
`peak_rss_mb` are not carried on QA rerun records; the per-run
evidence replaces them.

`status` is one of `pass | fail | flaky | quarantined`:

| status | meaning |
| ------ | ------- |
| `pass` | every run green, no quarantine active |
| `flaky` | some run failed, but every failing test passed when re-run on its own |
| `fail` | a failing test still failed on rerun (real failure), or a run died with no parseable failures |
| `quarantined` | every run green AND a quarantine list was active with every listed test actually skipped in every run |

## Flake triage — the procedure

When a test fails in a full-suite run but passes in isolation or on
re-run, it is a suspected flake. Triage it; never silently retry it
in CI (there is no silent retry anywhere in this repo — the harness
records reruns explicitly, and CI has no retry step).

1. **Reproduce in isolation.** Run the single test:
   `python3 -m unittest tests.<module>.<Class>.<test>`. Record
   pass/fail.
2. **Re-run only the failing tests** with the harness
   (`python3 scripts/rerun_suite.py --runs 1` after a failure, or let
   the harness's own rerun leg do it). A failure that passes on
   rerun is a flake; a failure that still fails is a real failure —
   fix it, do not quarantine it.
3. **Classify the mechanism** (load race, timing threshold, port or
   file collision, `TMPDIR` exhaustion, emulator-only) and write it
   in the Known flakes register below with the evidence (which run,
   which rerun, counts).
4. **Quarantine it** (skip + issue + owner + re-run count). A
   quarantined test is skipped in the suite with a comment naming the
   issue and the owner, and listed in the register with its re-run
   count. It is never retried silently: the harness's `--quarantined`
   flag records the quarantine in the QA run JSON.
5. **Fix or quarantine within 24 hours.**

> Quarantine SLA: fix within 24 hours or quarantine with a tracked
> issue — 24h is a standing workspace rule (notes D13) for red builds
> generally; the book now corroborates the number for flakes only
> (v1.2 QA-M15 callout: "Fix or quarantine flakes within 24 h"), NOT
> as a standalone Quarantine Policy — the v1 Quarantine Policy callout
> is still gone, so the runbook cites the workspace rule for the
> general SLA and the book only for the flake leg.

(Track 19 amendment, superseding Track 16: the book restores the 24h
number for flakes only; the general red-build rule still cites the
workspace rule D13. Do not claim the book restored the Quarantine
Policy — it did not.)

## Known flakes register

Flakes observed during the reconciliation run. None is quarantined:
each passed in isolation and on re-run, so all four stay live tests
with this register as their triage record. If any of them fails again,
start at step 1 above and update its entry with the new run counts —
do not delete the entry.

### 1. `tests.test_nits_sweep.TestMcpHttp.test_http_body_over_1mib_is_413`

- **Symptom:** `BrokenPipeError` racing the server's 413 close under
  full-suite load. The test POSTs a body 1 byte over the 1 MiB cap
  and expects 413; under load the client write races the server
  closing the connection after the 413.
- **Evidence:** passes in isolation 5/5 and on re-run. Never
  reproduced outside a full-suite run.
- **Mechanism:** load race (client write vs server close), not a
  product defect — the 413 itself is asserted and correct.
- **Status:** live, not quarantined. Re-run count: 5/5 isolated,
  green on rerun.

### 2. `tests.test_forge_status_parallel.RestForgeStatusBlackholeTests.test_status_endpoint_under_blackhole_fixture`

- **Symptom:** p95 5.71 s vs the 5.0 s threshold under load
  (`REST forge/status p95 ... under black-hole fixture`). The test
  asserts p95 < 5.0 s for the REST `/api/v1/forge/status` endpoint
  against four black-holed peers.
- **Evidence:** passes in isolation and on re-run. The 5.71 s
  reading appeared once, under full-suite load.
- **Mechanism:** timing threshold under load (loaded-machine
  scheduling), not a product defect — the probe deadline itself
  (4.0 s) is asserted separately and holds.
- **Status:** live, not quarantined.

### 3. R3's first full-suite run — FAILED (errors=1), unidentified

- **Symptom:** the first full-suite run during the R3 build failed
  with `errors=1`. The failing test was never identified: the run
  output was piped to `tail` and lost.
- **Evidence:** none surviving — that is the finding. The runbook
  rule that harness output is always captured whole (never piped to
  `tail`) exists because of this run.
- **Status:** unidentified, unreproduced. If a lone `errors=1` full-
  suite failure recurs, capture the whole output first, then triage
  per the procedure above.

### 4. R21's baseline run — FAILED (errors=3) on unmodified main

- **Symptom:** the R21 baseline run failed with `errors=3` on
  unmodified main. The three failing tests were never individually
  identified.
- **Evidence:** baseline only; the failures were not reproduced or
  named in the R21 record.
- **Status:** unidentified, unreproduced. Same handling as (3):
  capture whole output, identify the three tests, triage each.

## What Q8 did not build

The **shuffle half** of Q8 — running the suite once in shuffled
order with a recorded seed — is NOT built here. It needs
`pytest-randomly` or an equivalent unittest order-shuffler and is
gated on D12 (test-runner + dev-dependency policy, Glenn's call).
Do not hand-roll a shuffler to work around the gate, and do not add
a `--shuffle` flag to the harness until D12 is decided. When D12
lands, the shuffle leg is: one shuffled-order green run, recorded in
the same QA-M15 shape at `docs/qa/runs/<date>_<sha>.json`, with any
flake found quarantined per this runbook.

## Acceptance evidence (this PR)

- Harness: `scripts/rerun_suite.py` (stdlib only), tested by
  `tests/test_flake_triage_rerun.py`.
- Runbook: this file, including the Known flakes register and the
  split-cited 24h SLA (Track 19).
- 5 consecutive green runs recorded at
  `docs/qa/runs/2026-12-07_696d21d.json` (written 2026-12-07T03:27:05Z,
  6 Dec 2026 21:27 CST; the filename carries the UTC date) — 5 runs ×
  513 tests, 0 failures, 0 flakes. Status `pass`.
