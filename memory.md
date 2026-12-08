<!-- Genesis: new file, 8 Dec 2026 — godot4-asset-vault repo-root cognitive file, 4-file protocol (second repo after the Vision-Engine pilot, PR #47). Derived from the pilot template + vault-verified state; see brain.md for sources. -->
# memory.md — godot4-asset-vault

**What this file is.** godot4-asset-vault's repo-root cognitive file under
the 4-file Cognitive Root Protocol. A compact snapshot of verified state:
main SHA, test counts, open audit items, hardware quirks, post-mortems.
Updated post-merge or on a milestone — not on every PR. Distinct from
the Codex Brain skill and from the Drive/SQLite Codex store. If this
file disagrees with `docs/decisions/masterbook-closeout-2026-12-06.md`
or the standing merge rule, the decision record wins.

**Snapshot date:** 8 Dec 2026. Main verified live ~02:05 CST.

**For changing state, read `docs/state/README.md`** (PR #110 — draft,
not on main yet). Open-PR states, CI results, and the decision list go
stale within hours; they live there, not here. This file carries only
the slow-moving facts.

## Verified main

- Main: `28a6bbe` — "docs(knowledge-base): closeout decisions + repo
  state snapshot (2026-12-06) (#60)", squash-merged 6 Dec 2026.
- 100 PRs merged (closed-merged count, live 8 Dec 2026); 7 open, all
  drafts (#103, #107, #108, #109, #110, #111, #112). Zero open PRs
  are verified green+clean.
- `docs/REPO_STATE.md` on main is a **stale snapshot** (generated 6 Dec
  at main `aacdbe0`; main has since moved to `28a6bbe`). Do not cite
  its PR table as current — the live open-PR list is in intent.md.
- License: dual **MIT AND CC0-1.0** (`pyproject.toml`, version
  `0.1.0`); `LICENSE` is the MIT text (code & shaders). S4 (#106) put
  the canonical MIT text + license field in; S5 (#105) fixed the
  UNKNOWN rows + vendored google/fonts Apache-2.0 LICENSE.
- Branch protection ruleset `28899774` (`main-branch-protection`)
  active: blocks force-push + deletion, requires PR-head checks.

## Test counts (verified, with the caveat attached)

- Audit baseline (4 Dec 2026, main `aacdbe0`): **227 tests, passing**,
  verifier PASS, MCP self-test PASSED, pack catalog `--check` OK.
- Merge-run head (6 Dec 2026, main `631cb84`): **555 tests, all
  green** — ASSUMED, per the run record; the local-model spec writer
  did not re-run the suite. Delta from audit baseline: +328 tests.
- **At main `28a6bbe`: UNVERIFIED.** The only merge since `631cb84`
  is #60 (docs-only: closeout decisions + REPO_STATE snapshot), so
  555 is the expected count — but no QA run attests `28a6bbe` itself.
  The latest QA run on main attests branch `696d21d` (513 tests,
  `docs/qa/runs/2026-12-07_696d21d.json`). Re-run before citing a
  count in a gate.
- Suite shape: stdlib `unittest` only (`tests/__init__.py` declares
  "Stdlib unittest only — no pytest dependency"). Command:
  `python3 -m unittest discover -s tests`. The R2 stdlib benchmark
  harness is merged (`studio_service/benchmark.py`,
  `tools/run_benchmarks.py`, `tests/test_benchmark_harness.py`).
- CI is effectively the single live workflow
  `.github/workflows/generate-assets.yml` (path-triggered, runs
  `bootstrap_vault.py`, commits generated assets back). It is still
  tag-pinned, still Python 3.11, still installs Pillow unpinned —
  the v2 draft fixing it is unapplied (Glenn's browser step). CI
  "pending" on the open PRs means no conclusive run, not green.

## Open audit items (Dec-4 program; verdict NOT RECONCILED)

- **0 blocker / 16 major / 50 minor** (68 implementation-PR plans +
  decision-grade R30; decisions D1–D24). Detail in the consolidated
  audit report (see brain.md). The 6–7 Dec merge run (#61–#106)
  closed the buildable code half; the remainder is decision-gated
  plans, Godot/live-service legs, browser-applied drafts, and Docker
  (intent.md).
- Sharpest open items: M4 read-path jail bypass (fix in draft PR
  #108, clean, awaiting D7); M1 stdio crash on non-dict JSON-RPC
  lines (R3 — merged in the run; re-verify the mapping in the PR
  body before citing); M3 unauthenticated MCP `--http` on 8790 (R7
  + B1 Origin/Host gate, D18 — the DNS-rebinding 403 is queued,
  not yet authorized as a build); M5 PNG encode 64% of a procedural
  full forge (R8 — merged; re-verify); M8 `_biquad` pure-Python loop
  (R15, gated on D1 scipy); m13 no true-peak measurement (R26,
  gated on D2 — do not silently pick the pin); s-M1 no SBOM (S1,
  gated on D14); s-M2 no weight-license record (S3, gated on D16).
- **UNVERIFIED — one PR number unaccounted for:** the 6 Dec merge
  run lists 45 verified merges (#61–#102 is 42, #104–#106 is 3) but
  the run record says 46 implementation PRs. One PR number is
  missing from the supplied list (local-model spec §12). Do not
  claim "46 merged" until the gap is closed.
- Sound areas — do not re-litigate without new evidence: path jail
  holds on every write path; MCP stdio purity (no `print()` on any
  tool path); duration clamps on generated audio (BGM 1–120 s);
  REST 1 MiB body cap + MCP stdio 1 MiB line cap; zero `shell=True`
  / `os.system` / `os.popen` in `tools/` + `studio_service/`;
  BS.1770 cross-check +0.06 LU vs ffmpeg loudnorm; `list_backends`
  is the only ffmpeg surface (probe only, zero ffmpeg calls);
  TCS `timeout²` trap already fixed (M22); Ollama port 11450
  correct; all 20 `tools/list` schemas valid with descriptions.
- REA: pass 2 DONE 7 Dec (top 12 deep, Diffusers + Ollama added).
  One real bug found: Ollama `keep_alive` is a silent no-op. Open
  drafts #109 (Diffusers cache + offload) and #111 (Material Maker
  P3). REA PRs 3–5 (CFG callback, keep_alive fix, sprite manifest)
  BLOCKED on an execution-risk flag — code in worktrees, needs
  Glenn's plain-words go-ahead to resume.

## Hardware / environment quirks

- **This VM has no Godot binary, no Docker, no live Ollama /
  ComfyUI / TCS.** Godot headless legs (spec §4), live-service legs
  (spec §5), and Docker (spec §8) are laptop-only. Do not claim
  laptop-leg coverage from this VM.
- **This VM has no Java/Android SDK and no device.** Irrelevant to
  this repo (Python-only), recorded so nobody dispatches an Android
  gate here.
- Flutter 3.47.7 exists on the VM (`~/workspace/flutter-sdk/flutter`)
  — also irrelevant here; the vault has no Flutter code.
- `/tmp` on this VM is wiped mid-task and nearly full — keep working
  files under `~/workspace/`, never `/tmp`.
- The GitHub API token available here cannot touch
  `.github/workflows/*`: tree creation 404s on those entries while
  identical calls succeed for other paths. Workflow edits need
  Glenn's browser or a token with workflow scope.

## Post-mortems (durable lessons, earned the hard way)

1. **Never chain a branch delete after a merge.** 4 Dec 2026: a failed
   draft-PR merge was followed by the chained delete, which removed
   the PR's head branch and auto-closed the PR. Prune only after
   confirming the merge succeeded, as a separate step.
2. **Never merge on a fabricated padded SHA.** Twice, merges were
   attempted with invented `--match-head-commit` SHAs; GitHub rejected
   both, nothing merged. Copy SHAs verbatim from tool output only.
3. **A handbook merge silently dropped the index.** PR #25's merge
   (Vision-Engine) dropped the handbook index + 4 entries; the next
   chain audit caught it. Sequential handbook PRs collide on
   `docs/handbooks/README.md`: only the first merges cleanly; the
   rest need rebase + cumulative README handling. The vault's twelve
   handbook PRs (#48–#59) had the same collision; #103 is still
   DIRTY on it. That is the known pattern, not a new problem.
4. **Draft PRs cannot merge via the API.** Mark ready first
   (`gh pr ready N`), then squash-merge.
5. **An execution-risk flag is a hard stop.** If any exec trips it,
   stop that action cleanly — no retry, no route-around, no doing
   the same work through another tool — and report exactly what
   tripped. (REA PRs 3–5 are the live case.)
6. **GitHub trees API: verify nested blobs with `?recursive=1`.**
   The root tree lists only top-level entries, so without it a
   `docs/handbooks/*` lookup silently yields nothing rather than an
   error.
7. **`gh api` `-F tree[][mode]` does NOT nest the array** — tree
   creation 422s with "Must supply a valid tree.mode". Build the JSON
   payload in a file and pass it with `--input` for blobs/trees/
   commits/refs/PRs.

## Decisions still Glenn's (do not settle in a PR body)

- **D1** scipy as a dep? **D2** true-peak pin −1.5 vs −1 dBTP?
  **D3** unknown SFX kind: reject or warn? **D4** FastMCP
  migration? (recommendation: defer) **D5** Streamable HTTP?
  **D6** REST concurrency-guard shape? **D7** any legitimate
  outside-vault cue dir? **D8** handbook PR merge order (superseded
  in scope by #60 + #103 also open). **D9** ship `--onedir`
  executables? **D10** pip → uv? **D11** 40-char SHA pinning +
  Dependabot? **D12** adopt pytest + hypothesis + coverage + mutmut
  as dev-only? (recommendation: adopt) **D13** spec/build/publish a
  vault forge image? (recommendation: spec it, decide publish later)
  **D14** SBOM: CycloneDX 1.7 via syft or SPDX 3.0? **D15**
  license-gate tier: hard-block or warn-only? (recommendation:
  hard-block) **D16** SDXL-Turbo revenue bound: accept or restrict?
  **D17** REUSE dep5 vs manifest-only? (recommendation: dep5)
  **D18** MCP 8790 Origin/Host 403 gate? (recommendation: add it)
  **D19** killpg helper now or in R29 only? (recommendation: now)
  **D20** first TS MCP server: greenfield or port-first?
  (recommendation: port-first) **D21** TS pin floors (closed by
  Glenn's 6 Dec closeout — see intent.md; standing rule only)
  **D22** keep all three MCP decoders? (recommendation: keep all)
  **D23** asset-budget linter in the verifier? (recommendation:
  extend) **D24** `.import` `vram_texture: false`: keep or flip?
  (recommendation: keep for UI, add per-category flag).
- Full question + recommendation + gating per decision:
  local-model reconciliation spec §2
  (`~/workspace/your_files/godot4-asset-vault-local-model-reconciliation-spec-2026-12-06.md`).

## Standing rules (pointers, not copies)

- Shared GGUF store: `Documents/.Sovereign_GGUFs` via SAF, never
  storage root. Vault has zero GGUF surface.
- Merge rule: green CI on the head + MERGEABLE/CLEAN, drafts ready
  first, squash-merge, prune after confirming, red stays open.
- Stdlib-only runtime (numpy + Pillow only). Ollama always 11450.
  QA D15 one-file-per-run. Path jail on every write path.
- `docs/wo-001-onboard-forge` is never touched. No workflow pushes
  from this VM.
