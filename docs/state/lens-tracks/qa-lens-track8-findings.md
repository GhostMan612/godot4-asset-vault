# Track 8 — Testing / QA 10-pack handbook lens (SEPARATE FINDINGS FILE)

**Repo:** GhostMan612/godot4-asset-vault. **Head audited:** `aacdbe0`
(`chore(nits-sweep): fix or document the P45 minors`), verified via
`git log --oneline -1` + `git status -sb` before reading and again after;
tree clean on `main`, `origin/main`, before and after all reads. Read-only
track: no repo file modified, no branch checked out, no commit/push/PR.

**Lens:** `~/workspace/research_notes/qa-master-handbook-notes.md`
(1,611 lines, read in full), source PDF
`testing_qa_master_complete_masterbook_4_u7fo.pdf` (21 pp, no
date/version/metadata). **In scope ONLY:** the NEW Packs 4–9 and the revised
Pack 10 gallery. Packs 1–3 are UNCHANGED from the 4-pack and were NOT
re-audited. The consolidated report
(`godot4-asset-vault-perf-mcp-lens-audit-2026-12-04.md`, 541 lines, read in
full) was NOT duplicated: where this lens strengthens an existing R/T/W/A
plan it is recorded as an AMENDMENT, not a new finding.

**This file is Track 8's complete section.** It is written to a separate
file because Track 7 (Git/CI-CD lens) is concurrently appending to the
consolidated report. The parent folds this section in after Track 7 lands.

## Verdict contribution

**0 BLOCKER, 1 MAJOR, 4 MINOR.** Light fit, as briefed — but real: the
forge's core invariant (pack → unpack → identical manifest and bytes) has
zero automated proof, and the one test class that would have caught the
B4 manifest-overwrite defect (a ZIP round-trip test) still does not exist.
Everything else in the lens is small hygiene or amendments to plans that
already exist (R2, R13, R16, R23).

**Proposed header-count updates** (consolidated report, currently
0 BLOCKER / 10 MAJOR / 25 MINOR after Track 6):

- BLOCKER: 0 (unchanged)
- MAJOR: 10 → **11** (+1: q1)
- MINOR: 25 → **29** (+4: q2, q3, q4, q5)

**Proposed build-order position:** Q-plans go after A2, before R30
(decision only). Suggested sequence inside the queue:

```
… → R29 → T1 → T2 → W1 → W2 → W3 → A1 → A2
  → Q6 → Q2 → Q5 → Q4 → Q1 → Q3 → Q7 → Q8 → R30
```

Q6, Q2, Q5, Q4 need no new dependency and can run before D11. Q1, Q3,
Q7, and the shuffle half of Q8 are gated on new decision **D11**
(test-runner + dev-dependency policy — see Decisions). The R2 / R13 /
R16 / R23 amendments ride with their host plans, which are already in
the queue.

**Six-way cross-PR flag (D8 update):** PR #53 verified live via `gh api`
— draft, open, head `docs/handbooks-testing-qa-10pack-2026-12-04`,
adds `docs/handbooks/README.md` (11 lines) + its PDF. SIX handbook PRs
now collide on `docs/handbooks/README.md` (it does not exist on main, so
only the first-merged applies cleanly). Suggested order, chronological:
**#48 → #49 → #50 → #51 → #52 → #53.**

## Findings

### q1 — MAJOR — No property-based, fuzz, or mutation testing anywhere; the forge's core round-trip invariants are unproven (Pack 4)

Evidence (all verified by grep over `tools/`, `studio_service/`,
`tests/`, `requirements.txt`, `pyproject.toml`):

- Zero hits for `hypothesis|mutmut|pytest-randomly|syrupy|atheris|
  libfuzzer|fast-check` — no PBT, mutation, shuffle, or snapshot
  framework exists anywhere in the repo.
- `requirements.txt` lists only two runtime deps:
  `numpy==1.26.4`, `Pillow==10.2.0`. There are no test dependencies at
  all; `tests/__init__.py` declares "Stdlib unittest only — no pytest
  dependency (P37 owns dependency declarations)."
- Zero `zipfile|ZipFile` hits in `tests/` — no pack/unpack round-trip
  test exists, although the forge writes ZIPs at
  `studio_service/forge_pipeline.py:345`
  (`with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED,
  compresslevel=6) as zf:`) and the Play Store maker at
  `studio_service/android_apk_bundle.py:864`. The B4 defect (sprite
  `pack_manifest.json` files overwriting each other) was caught by the
  adversarial audit, not by a test — a round-trip test is exactly the
  test that would have caught it.
- `slugify` — the textbook PBT candidate (charset-constrained,
  idempotent) — is covered by 7 hand-picked cases only,
  `tests/test_shared_image_helpers.py:40-43`:
  `SLUG_CASES = ['Hello World!', '  spaced  out  ', '', '!!!',
  'aaaa…(40)', 'UPPER_snake-Case', 'tap']`. Empty, punctuation-only,
  Unicode, and over-long inputs beyond those 7 are unproven.
- The critical guards (path sandbox, REST auth, BS.1770 loudness
  coefficients) have example-based tests but no mutation audit: a
  flipped comparison or off-by-one in `validate_http_url` or the
  loudness table would pass the current suite. The decoder's row 14
  names this exact symptom ("High line coverage but real logic bugs
  slip through → Run mutation testing (mutmut / PITest) + property
  tests").

Plans: Q1 (Hypothesis PBT), Q2 (ZIP round-trip), Q3 (mutmut guard
audit). Q1 and Q3 are gated on D11.

### q2 — MINOR — Golden values live inline with an out-of-repo capture source; no version-controlled golden files or regenerate path (Pack 5)

Evidence:

- `tests/test_shared_image_helpers.py:3-10`:
  ```
  Golden values below were captured from the pre-refactor code
  (~/workspace/vault-wt/p43-goldens.json) and must be reproduced
  byte-for-byte by the shared implementations — except the theme
  normal map, where the old build_theme_packs algorithm (RGB avg,
  strength 1.6) is intentionally replaced by the canonical L-channel
  strength-2 form (the m8 drift).
  ```
  The capture source is a worktree path outside the repo. If that
  worktree is gone, the goldens cannot be re-captured from anything in
  the repo.
- The goldens themselves are inline literals, e.g. `:40-43`
  (`SLUG_CASES` / `SLUG_FORGE` / `SLUG_APK` / `SLUG_AUDIO`), `:50-51`
  (`SOBEL_DEFECT_PNG = ['ffe809a122dc2816', '564154db8a15e81f']`),
  `:52-53` (`WAV_RAW_SHA = '0146e7241004f01c'`). There is no
  `tests/golden/` directory, no `*.jsonl` file anywhere in the repo,
  no snapshot framework (zero `syrupy` hits), and no regenerate
  command.
- Credit where due: the one intentional drift (theme normal map) IS
  documented in the docstring above, so this is a provenance/tooling
  gap, not a correctness gap.

Plan: Q4 (golden files in-repo + regenerate script).

### q3 — MINOR — Forge-output determinism is untested; the seed test covers derivation only (Packs 5, 9)

Evidence:

- `tests/test_seed_determinism.py:51-68` has exactly two tests:
  `test_same_brief_two_processes_same_seed` asserts
  `first["seed"] == second["seed"]` and
  `first["sha256"] == second["sha256"]`; the second asserts inequality
  for a different brief. Both test the brief→seed derivation function
  across two processes. Nothing asserts that a full forge run with a
  fixed seed produces byte-identical PNG/WAV output.
- The known open item "bootstrap PNG non-determinism" (carried from the
  Dec 4 audit) therefore has no failing test attached to it: the
  determinism claim is asserted at the seed layer and unproven at the
  output layer.

Plan: Q5 (forge-output determinism test).

### q4 — MINOR — REST smoke test binds a fixed port (18787) — the decoder's row-6 flake pattern (Pack 9)

Evidence:

- `tests/test_rest_auth_bind.py:284-300`:
  ```python
  env["VAULT_API_PORT"] = "18787"
  proc = subprocess.Popen(
      [sys.executable, "-u", "studio_service/vault_rest_api.py"],
      ...
  ```
  The suite is serial today, so this does not flake today — but two
  parallel runs (or a stale process holding 18787) collide, and the
  decoder's row 6 prescribes the fix verbatim: "Tests pass in order
  A→B but fail in shuffled order → Use isolated `tmp_path`,
  `inMemoryDB` & ephemeral port 0".
- The wait itself is the honest pattern, not the problem: a
  `readline()` poll loop with a 15 s wall-clock deadline
  (`:296-298`, `deadline = time.time() + 15`) and
  `proc.terminate()` + `proc.wait(timeout=10)` in `finally` — see
  Verified clean.

Plan: Q6 (ephemeral port).

### q5 — MINOR — Coverage still unmeasured; no flake-triage/quarantine process; no test-order randomization (Pack 9)

Evidence:

- Coverage: zero `coverage|cov-fail|cov-branch|coveralls|codecov`
  hits anywhere in the repo (code, workflows, docs), and the module
  is not installed on the build VM (`python3 -m coverage --version`
  → `No module named coverage`). The 4-pack load's
  `--cov-fail-under=80` remains aspirational — there is no measured
  number to ratchet from. The suite is 227 tests (grep count,
  `def test` across 26 test files + `__init__.py` = 27 files in
  `tests/`), but line/branch coverage of that suite is unknown.
- Flake triage: zero `quarantine|flaky` hits repo-wide (code, docs,
  workflows). There is no documented procedure for a flaky test —
  no skip + issue + owner + re-run-count rule.
- Order: `unittest` has no built-in shuffle and zero
  `pytest-randomly` hits; suite order is discovery order
  (alphabetical by file). Order-independence is unproven — no
  shuffled-order run has ever been recorded.

Plans: Q7 (coverage measurement + ratchet), Q8 (flake-triage runbook +
rerun/order harness). Q7 and the shuffle half of Q8 are gated on D11.

## Q-plans (draft plans only — build decision is Glenn's)

### Q1 — Hypothesis property-based tests for slugify, path sandbox, seed derivation

- **Branch:** `test/qa-hypothesis-pbt`
- **Scope:** Add `hypothesis` as a dev-only dependency (gated on D11);
  `@given` strategies for `slugify` (empty / punctuation-only /
  Unicode / 40+-char inputs), `validate_http_url` + path-jail
  functions (traversal, absolute, `..`, URL-encoded variants), and
  the brief→seed derivation. Properties: slugify is idempotent and
  charset-constrained; the sandbox rejects every traversal variant;
  seed derivation is stable across processes for a fixed brief.
- **Files:** `tests/test_property_based.py` (new), `requirements.txt`
  or a dev-requirements file (per D11), CI leg (Glenn applies —
  token-blocked for workflows).
- **Acceptance:** `python3 -m unittest discover -s tests` green with
  the new tests; at least one previously-uncovered input class
  (empty/punctuation/Unicode slug, encoded traversal) exercised;
  hypothesis profiles fixed (`derandomize` / explicit seed) so the
  suite stays deterministic in CI.

### Q2 — Forge ZIP pack/unpack round-trip test (highest ROI — the B4 class)

- **Branch:** `test/qa-forge-roundtrip`
- **Scope:** Run `forge_pipeline` on a fixed brief with procedural
  backends into a `tmp_path` dir; unzip the output of
  `studio_service/forge_pipeline.py:345`; assert every manifest entry
  exists with matching bytes and SHA-256; re-pack and assert
  stability; include the sprite `pack_manifest.json` round-trip (the
  B4 class — two packs in one run must not overwrite each other's
  manifest). No new dependency (stdlib `zipfile` + `unittest`).
- **Files:** `tests/test_forge_roundtrip.py` (new).
- **Acceptance:** Test fails if manifest entries collide or a file's
  bytes differ after unpack (verified by temporarily reintroducing
  the B4 overwrite in a scratch run, then reverting); passes on main.

### Q3 — Mutation audit on the critical guards

- **Branch:** `test/qa-mutation-guards`
- **Scope:** Run `mutmut` (dev-only, gated on D11) over
  `studio_service/path_sandbox.py`, the REST auth/bind path in
  `studio_service/vault_rest_api.py`, and
  `studio_service/loudness.py`; triage every surviving mutant.
- **Files:** `tests/` additions for each killed mutant; a short
  mutation report (survived / killed / equivalent) committed under
  `docs/` or in the PR body.
- **Acceptance:** Every surviving mutant is either killed by a new
  test in this PR or documented as equivalent with a one-line reason;
  no equivalent-mutant claim without the reason written down.

### Q4 — Golden values into the repo + a regenerate path

- **Branch:** `test/qa-golden-files`
- **Scope:** Move the inline goldens from
  `tests/test_shared_image_helpers.py:40-53` into version-controlled
  `tests/golden/*.json` files; add a regenerate script (e.g.
  `tools/regen_goldens.py` or a `--regenerate` flag) that re-captures
  them from the current code; remove the
  `~/workspace/vault-wt/p43-goldens.json` reference; keep the
  documented theme-normal-map drift note attached to the golden it
  covers.
- **Files:** `tests/golden/` (new), `tests/test_shared_image_helpers.py`,
  regenerate script (new).
- **Acceptance:** Goldens reproducible from a clean checkout with no
  worktree present; suite green; a deliberate golden change is a
  one-command regenerate + a diff a reviewer can read.

### Q5 — Forge-output determinism test (two processes, fixed seed, byte compare)

- **Branch:** `test/qa-forge-determinism`
- **Scope:** Run the procedural forge twice in separate processes
  with the same brief and fixed seed; byte-compare the PNG and WAV
  outputs (not just the seed — `test_seed_determinism.py:51-68`
  already covers the seed). Any diff localizes the unseeded source;
  fix the leak in the same PR if it is in the forge path.
- **Files:** `tests/test_forge_determinism.py` (new).
- **Acceptance:** WAV outputs byte-identical; PNG outputs
  byte-identical on the procedural forge path, or the diff is
  diagnosed to a named unseeded source and fixed in-PR; the test
  becomes the regression test for the open "bootstrap PNG
  non-determinism" item at the forge layer.

### Q6 — Ephemeral port for the REST smoke test

- **Branch:** `test/qa-ephemeral-port`
- **Scope:** `tests/test_rest_auth_bind.py:284-300`: bind port 0,
  parse the actual port from the server's `listening on http://…`
  line, and hit `/health` on that port. Keep the existing poll-loop
  wait and the `terminate()` + `wait(timeout=10)` teardown.
- **Files:** `tests/test_rest_auth_bind.py`.
- **Acceptance:** Suite green; two concurrent runs of the test no
  longer collide on 18787 (verified by running two instances at
  once).

### Q7 — Measure branch coverage, then ratchet (do not set 80 first)

- **Branch:** `test/qa-coverage-ratchet`
- **Scope:** Install `coverage.py` as a dev-only tool (gated on D11
  for the dependency question; the measurement itself can be done
  locally first). Measure branch coverage of the 227-test suite,
  record the number, set `--cov-fail-under` to the measured floor —
  not to 80 — and record the ratchet rule in `docs/` or the test
  README. The CI gate half needs Glenn's browser (token-blocked for
  `.github/workflows/*`), like the other workflow drafts.
- **Files:** coverage config (new), docs note (new).
- **Acceptance:** A measured branch-coverage number exists and is
  written down; the fail-under floor equals that number; a follow-up
  raise is a separate, explicit decision.

### Q8 — Flake-triage runbook + rerun / order-shuffle harness

- **Branch:** `test/qa-flake-triage`
- **Scope:** `docs/testing.md` (new) runbook: when a test flakes,
  quarantine it (skip + issue + owner + re-run count), never silently
  retry it in CI; plus a small runner (e.g. `scripts/rerun_suite.py`)
  that runs the suite 5× and once in shuffled order with a recorded
  seed. The shuffle half needs `pytest-randomly` or an equivalent
  unittest order-shuffler — gated on D11.
- **Files:** `docs/testing.md` (new), rerun script (new).
- **Acceptance:** 5 consecutive green runs and one shuffled-order
  green run recorded; any flake found during those runs is
  quarantined per the runbook, not retried silently.

## Amendments to existing plans (not new findings)

- **R2 (benchmark harness) — Pack 8 shape.** Add `tracemalloc`
  peak-RSS + top-10 allocation reporting to the harness; record the
  already-measured `verify_assets.py` baselines (6.21 s cold /
  1.74 s warm, 4-pack load) as the harness's first baseline numbers;
  the k6 smoke must target a test port (ephemeral or 18787-style),
  never production 8787/8790 — Pack 8's example port 8000 is a
  placeholder, and the Perf notes' 8787 production-port warning
  stands. The Godot orphan-node soak is OUT of the vault's Python
  scope: it needs a Godot runner and belongs to the S2 headless-load
  legs (local-model spec), not to R2.
- **R13 (MCP stdio worker threads, M6) — Pack 6 race test.** Add the
  test that proves the fix, not just the probe: run the black-hole
  slow call from the Track 1 repro and assert `ping` is answered in
  <1 s while the slow call is still running, and that the slow call
  still completes with the correct result. The decoder's row 16
  ("Single-slot guard or mutex fails under real load → Force
  simultaneous entry with `asyncio.Barrier` / TSan") ports here as
  `threading.Barrier` — there is no asyncio in the repo.
- **R16 (REST concurrency guard, m9) — Pack 6 concurrent-burst test.**
  Add a burst test against the live test server: N threads × slow
  forge call; assert overflow → 503 + `Retry-After`; assert in-flight
  calls complete. Model the harness on the verified-clean
  `test_daw_rpc_deadline.py` socketpair + daemon-thread shape. (The
  guard does not exist yet — R16 is unbuilt — so no race test can
  exist for it today; this amendment is the test half of R16.)
- **R23 (golden tool-selection eval, m5/m5c) — Pack 7 golden-set
  shape.** The eval set should be `tests/golden/forge_plan_cases.jsonl`
  (brief → expected tool sequence + expected plan fields), run
  against a deterministic mock LLM — never live Ollama (hermetic
  rule) — with per-case pass/fail and an aggregate score + CI
  threshold. Reuse the R5 stdout-purity gate inside the eval harness.
  The only `forge_plan` call in tests today is a single fixed brief
  at `tests/test_nits_sweep.py:215` (`plan =
  pipeline.forge_plan("brief", "App", "tactical")`) — no golden set,
  no scoring. Note: Recall@K is N/A for the forge (no retrieval, no
  vector store, no embeddings — the forge's LLM use is plan generation
  via `_ollama_chat`); the golden-set half is the whole of Pack 7
  that applies.

## Handbook corrections (verified against the notes and live)

- **C-Q1 — Pack 9's SHA pins re-verified live (gh api).**
  `actions/checkout` v4.2.2 =
  `11bd71901bbe5b1630ceea73d27597364c9af683`;
  `actions/upload-artifact` v4.6.2 =
  `ea165f8d65b6e75b540449e92b4886f43607fa02` — the same SHA the vault
  already pins. Both real. (The `setup-uv` SHA in the book remains
  unverified — do not copy it; same caveat as Track 6's C4.)
- **C-Q2 — Pack 10 decoder is a strict superset — verified by reading
  the table.** Notes §10.3 (lines 1294–1323): 20 rows; rows 1–13 are
  the 4-pack decoder preserved verbatim, rows 14–20 are new
  (Packs 4–9). No rows dropped, no rows generalised away. The new
  rows map directly onto this audit: row 14 = mutation/PBT (q1),
  row 16 = single-slot guard race (R13/R16 amendments), row 17 =
  golden JSONL Recall@5 (R23 amendment — Recall@K half N/A, see
  above), row 18 = k6 + tracemalloc soak (R2 amendment), row 20 =
  pytest-randomly + SHA-pinned CI (Q8/D11).
- **C-Q3 — 4-pack material retained and still valid.** Notes §10.5
  (line 1363) retains the Top 8 Golden Rules; §10.6 retains
  Templates A–C (discussed lines 1404–1451). Template C's pinning is
  superseded by Pack 9 §2's SHA-pinned template (notes line 1411) —
  carried, not re-derived. The book's internal contradiction is
  resolved in favor of Pack 9, as the handoff stated.
- **C-Q4 — Pack 8's numbers are templates, not baselines.**
  p95 < 150 ms is a template number, not a measured baseline; the k6
  example port 8000 is a placeholder. k6 must target a test port,
  never production 8787/8790.
- **C-Q5 — CI Truth Rule already satisfied on the live workflow.**
  Zero `continue-on-error` / `|| true` hits in `.github/` — the
  live `generate-assets.yml` cannot show a green checkmark over a
  failed step. (The forge-check v2 draft is Track 7's file; only the
  live workflow was verified here.)

## Verified clean (checked, not assumed — do not re-open)

- **The `time.sleep` calls in tests are fake-server simulation, not
  flakiness.** `tests/test_daw_rpc_deadline.py:43,46` sleep inside the
  fake DAW server thread (`delay` between chunks, `hold` for the
  black hole) — deliberate, and the client side uses socketpair +
  deadlines.
- **The REST smoke wait is the honest pattern.**
  `tests/test_rest_auth_bind.py:296-298` polls with a 15 s wall-clock
  deadline and `readline()`, not a fixed sleep; teardown is
  `proc.terminate()` + `proc.wait(timeout=10)` in `finally`.
- **Threading in tests is fake servers only.**
  `tests/test_nits_sweep.py:333`, `tests/test_error_envelope.py:213`,
  `tests/test_config_hygiene.py:92` spin a `ThreadingHTTPServer` /
  socketpair server on a daemon thread; `test_daw_rpc_deadline.py`
  the same. Zero `Barrier`, zero `ThreadPoolExecutor`, zero
  `concurrent.futures` anywhere in `tools/` + `studio_service/` +
  `tests/`.
- **Tests write nothing into the repo tree.** Grep finds no
  `generated_bundles` writes in `tests/`; repo-file accesses in
  tests are reads (`audio/cue_sheet.json`,
  `tacplanshooter/audio/packed/audio_bus_layout.tres`,
  `requirements.txt`). The hermetic rule from the 4-pack load
  (socketpair + mocked Ollama/TCS, `tmp_path`, REST smoke on a test
  port) still holds.
- **Suite shape:** 227 test methods across 26 test files
  (+ `__init__.py`), stdlib `unittest` only, no `conftest.py`.

## N/A / out of scope (stated explicitly)

- **Packs 1–3:** unchanged from the 4-pack — NOT re-audited, per the
  brief.
- **Pack 5 visual regression (Paparazzi / Playwright screenshot
  diffs):** no Godot test harness exists in the vault; visual diff
  belongs to the S2 headless-load legs (local-model spec), not to a
  Python test. The golden-file half of Pack 5 is q2/Q4.
- **Pack 6 asyncio / TSan rows:** zero `asyncio` in the repo; the
  Barrier shape ports as `threading.Barrier` inside the R13/R16
  amendments, not as a standalone plan.
- **Pack 7 Recall@K / RAG eval:** no retrieval in the forge (no
  vector store, no embeddings). Golden-set half only → R23
  amendment.
- **Pack 8 k6 as a standalone plan:** folded into R2 (amendment), not
  a Q-plan. Zero `tracemalloc|k6|locust|pytest-benchmark` hits today
  (verified).
- **Pack 9 pytest-socket / MSW:** no pytest, no browser tests; the
  hermetic rule is already enforced by socketpair + mocks.
- **Pack 9 `uv` half:** D10 (pip → uv) — a decision, not a finding;
  unchanged by this track. Q7's coverage install and Q1/Q3's
  hypothesis/mutmut installs are dev-only and are covered by the new
  D11, not by D10.

## Decisions (new — all Glenn's, none decided)

- **D11 — Test-runner + dev-dependency policy.** Adopt pytest +
  hypothesis + coverage + mutmut as dev-only dependencies (CI +
  local dev, never the runtime or the shipped artifact), or stay
  stdlib-`unittest`-only and hand-roll the same shapes?
  Evidence: `tests/__init__.py` declares "Stdlib unittest only —
  no pytest dependency (P37 owns dependency declarations)";
  `requirements.txt` lists only `numpy==1.26.4` and
  `Pillow==10.2.0`. Q1, Q3, Q7, and the shuffle half of Q8 are
  gated on this decision. Recommendation (not a decision): adopt
  the four tools as dev-only — they do not touch the runtime, the
  forge outputs, or the shipped artifact, and the stdlib-only
  runtime stays intact. The D8 cross-PR flag is now six-way
  (#48 → #49 → #50 → #51 → #52 → #53); the build order above
  assumes the chronological merge order.

## Track note

- Testing/QA 10-pack lens: 0 BLOCKER, 1 MAJOR, 4 MINOR new
  (q1–q5) + 8 draft Q-plans (Q1–Q8) + 4 amendments (R2, R13, R16,
  R23) + 1 new decision (D11) + D8 updated to six PRs. Light fit as
  briefed — Packs 4–9 only — but real: the missing ZIP round-trip
  test is the test that would have caught a BLOCKER-class defect
  (B4), and the PBT/mutation gap is the only place in the report
  where the suite's 227 example tests have no systematic
  edge-case coverage at all. Head verified `aacdbe0`, tree clean
  before and after all reads; nothing was run that writes into the
  repo tree. (Note: two MEMORY.md watcher diffs arrived mid-track —
  other chats' IndiOSINT work, unrelated to this track; no action
  taken.)
