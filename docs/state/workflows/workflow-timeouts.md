# Workflow timeouts — godot4-asset-vault (Plan K1)

Plan K1, audit finding **k1** (Docker/DevOps track, Pack 3 §3.2 caps),
consolidated audit report
`godot4-asset-vault-perf-mcp-lens-audit-2026-12-04.md`, Track 9 §k1.
Built 6 Dec 2026 as a **draft file for Glenn to apply via browser** —
the build VM's GitHub token has no workflow scope and cannot push
`.github/workflows/*`. No branch, no PR, nothing pushed.

## Why

No job or step in any workflow had a `timeout-minutes`. GitHub's
default is **360 minutes per job**, and Rule 12 caps CI at
**2,000 min/month** — a single hung run can eat up to **18% of the
month**. The hung-step shape is plausible in all three files (the
forge-check draft runs the MCP self-test and the full 227-test suite;
the release draft runs a full procedural forge plus the same gate;
the live workflow runs `tools/bootstrap_vault.py`, whose runtime was
never baselined on this VM). No step is *known* to hang forever —
the probes all carry timeouts — but nothing bounded a stuck step.
The forge-check draft already had the *log* half of Pack 3
(failure-log artifact, `retention-days: 7`, `set -o pipefail`); this
plan adds the *caps* half.

## Values

| Workflow | Job | Job timeout | Step timeouts |
|---|---|---|---|
| forge-check (draft v2) | `forge-check` | **15 min** | MCP self-test: **10 min** |
| generate-assets (draft v2 = live file) | `build-assets` | **30 min** | — |
| release (draft) | `release` | **30 min** | MCP self-test: **10 min**; forge-build: **5 min** |

### Derivation (measured runtimes)

- MCP self-test: measured **~107 s**. Step cap 10 min ≈ **5.6×**.
- Release forge-build step: measured **35–110 s** (this run:
  forge full ~21 s). Step cap 5 min ≈ **2.7–8.6×** the audit
  measurement, ~14× this run's forge-full time.
- Full unittest suite (227 tests): measured **~200–1100 s depending
  on load** on the build VM this run; `verify_assets` ~0.8 s warm.
  The forge-check job cap of 15 min is ~4.5× the typical ~200 s
  suite run (plus ~3 min of setup/self-test/verify/catalog/ruff
  overhead, a typical job is ~6–7 min), so a green run never trips it.
- `tools/bootstrap_vault.py` (generate-assets job): runtime never
  baselined on this VM (it writes into the tree, so it could not run
  under the audit's read-only constraint). The 30 min job cap is the
  plan's value; **confirm it against CI run history** after the first
  hosted runs and tighten it once a baseline exists.
- Release job: gate steps (self-test + suite + verify + catalog +
  ruff) plus the forge-build step plus publish/download-back. 30 min
  is ~2× the worst-case gate+forge sum, and the step caps bind the
  two slowest legs first.

Every cap is ~3–6× its step's measured runtime (plan acceptance
criterion), except where noted below.

## Caveat — forge-check job cap vs worst-case suite time (flagged, not hidden)

The suite's worst case this run was **~1100 s (18.3 min)** under load.
A job that slow plus the ~107 s self-test plus ~2 min of other steps
totals ~21 min, which would trip the 15 min job cap even though
nothing hung. The 15 min value is the plan's named value and is what
was applied to the draft — it is right for typical (~200 s) runs and
for the audit-time measurements. If the first hosted forge-check runs
approach the cap, raise the job cap to **30 min** (same as the other
two jobs) rather than weakening the step caps. The step-level caps
(10 min self-test) are unaffected by this caveat.

## Exact lines + placement

### 1. `godot4-asset-vault-forge-check-workflow.yml` (draft v2, already edited in place)

Job level — under `jobs:`, after the `runs-on:` line:

```yaml
  forge-check:
    runs-on: ubuntu-latest
    timeout-minutes: 15 # K1 (6 Dec 2026): caps a hung job well below GitHub's 360-min default
```

Step level — on the MCP self-test step, between `name:` and `run:`:

```yaml
      - name: MCP server self-test (strengthened, M25)
        timeout-minutes: 10 # K1: measured ~107 s; 10 min is ~5.6x
        run: |
```

No other step in this file gets a step cap (per plan). The header
comment also gained a K1 bullet recording the values and pointing
here. The G6 composite-action call (`uses: ./.github/actions/setup-python-forge`)
is untouched.

### 2. `godot4-asset-vault-generate-assets-workflow.yml` (draft v2, already edited in place)

Job level — under `jobs:`, after the `runs-on:` line:

```yaml
  build-assets:
    runs-on: ubuntu-latest
    timeout-minutes: 30 # K1 (6 Dec 2026): caps a hung bootstrap run well below GitHub's 360-min default
```

No step caps in this file (per plan — the only step with a measured
runtime worth capping is the bootstrap itself, bounded by the job
cap). The header comment gained a K1 bullet. The G6 composite-action
call (with `cache: ""` + `requirements: "Pillow==10.2.0"`) is untouched.

**Applying to the live file:** the live
`.github/workflows/generate-assets.yml` has the same single
`build-assets` job on `ubuntu-latest`. When Glenn applies this draft,
the same one-line addition lands in the live file; no other line in
the live file changes for K1.

### 3. `godot4-asset-vault-release-workflow.yml` (draft, already edited in place)

Job level — under `jobs:`, after the `runs-on:` line:

```yaml
  release:
    runs-on: ubuntu-24.04 # W2d: pinned runner (was ubuntu-latest)
    timeout-minutes: 30 # K1 (6 Dec 2026): caps a hung release well below GitHub's 360-min default
```

Step level — MCP self-test step:

```yaml
      - name: MCP server self-test
        timeout-minutes: 10 # K1: measured ~107 s; 10 min is ~5.6x
        run: |
```

Step level — forge-build step:

```yaml
      - name: Build one procedural forge bundle
        timeout-minutes: 5 # K1: measured 35-110 s (this run: forge full ~21 s); 5 min is ~2.7-8.6x
        run: |
```

The header comment gained a K1 bullet. The G6 composite-action call
(`uses: ./.github/actions/setup-python-forge`, defaults) is untouched.

## Verification (done on the build VM, 6 Dec 2026)

- All three edited draft files parse with
  `python3 -c "yaml.safe_load(open(...))"` — **PASS** (jobs:
  `forge-check`, `build-assets`, `release`).
- `grep timeout-minutes` on each draft returns exactly the lines
  above — no other timeout lines, no duplicates.
- `grep setup-python-forge` on each draft confirms the G6 composite
  `uses:` line survived in all three files.
- Nothing was pushed, no branch or PR was created, and nothing in
  the repo clone (including `.github/`) was touched. The full test
  suite was not run for this plan (no code changes).

## Acceptance

- [ ] YAML-valid after Glenn applies the drafts (verified pre-apply
  on the VM; re-verify in the browser paste if in doubt).
- [ ] A deliberately hung step (`sleep 999`) is killed at its cap
  instead of running to GitHub's 360-min default — demonstrate once
  on a scratch branch after applying.
- [ ] No cap is below 3× its step's measured runtime (holds for both
  step caps; see the caveat above for the forge-check *job* cap
  under the 1100 s worst-case suite time).
- [ ] Live `generate-assets.yml` job cap confirmed against CI run
  history once hosted runs exist (bootstrap baseline still owed).
