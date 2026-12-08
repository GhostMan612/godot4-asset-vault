<!-- Genesis: new file, 8 Dec 2026 — godot4-asset-vault repo-root cognitive file, 4-file protocol (second repo after the Vision-Engine pilot, PR #47). Derived from the pilot template + vault-verified state; see brain.md for sources. -->
# intent.md — godot4-asset-vault

**What this file is.** godot4-asset-vault's repo-root cognitive file under
the 4-file Cognitive Root Protocol. The north star, the locked decisions,
the active milestone and its Work Orders, and the explicit non-goals.
Updated per milestone or ADR lock; finished phases move to history, not
to the bin. Distinct from the Codex Brain skill and from the Drive/SQLite
Codex store. If this file disagrees with
`docs/decisions/masterbook-closeout-2026-12-06.md` or the standing merge
rule, the decision record wins.

## North star

A forge an agent can verify end to end: one brief in, one hashed,
manifest-described Play Store asset pack out — sprites, backgrounds,
splash, UI kit, audio — that a Godot 4 project imports without
surprises. Nothing ships on a claim the gates did not prove. The
longer arc (Glenn, 8 Dec 2026): a fully self-aware, self-healing,
self-teaching, self-building, self-improving repo — these four root
files are the self-awareness layer; the healing/improving chains
build on them, they do not replace them.

## Where the product stands (verified live 8 Dec 2026 ~02:05 CST)

- Main: `28a6bbe` ("docs(knowledge-base): closeout decisions + repo
  state snapshot (2026-12-06) (#60)"). 100 PRs merged (closed-merged
  count, live); 7 open, all drafts.
- Open PRs: **#108** R6 read-path jail (MERGEABLE/CLEAN, CI pending —
  no conclusive run; the only live workflow is `generate-assets.yml`,
  path-triggered, so do not read "pending" as green); **#109** REA
  Diffusers cache + offload (clean); **#111** REA Material Maker P3
  hash-random (clean); **#110** state handoff snapshot `docs/state/`
  (clean); **#107** Generative Asset Forge 10-pack handbook (clean);
  **#112** Media/FFmpeg v1.1 re-place, D2 pin still open (clean);
  **#103** Godot 4 base 4-pack handbook (DIRTY — rebase needed).
  Zero open PRs are verified green+clean; nothing merges until one is.
- Handbooks: **12 PDFs on main** (`docs/handbooks/`, merged #48–#59
  + #60's closeout) + 3 in open draft PRs (#103, #107, #112).
  Stale vs Drive (Codex Brain check-in 8 Dec ~00:10 CST): Media/FFmpeg
  vs Drive v1.1 (re-place is #112, D2 pin open), Local AI 4-pack
  errors (no corrected Drive version), QA v1.2 vs D15, Profiling v1.1
  Jolt wording. No QA run attests main `28a6bbe` (latest attests
  branch `696d21d`, 513 tests — see memory.md).
- Reconciliation: the 4 Dec 2026 lens audit verdict is **NOT
  RECONCILED** (0 blocker / 16 major / 50 minor; 68 implementation-PR
  plans R1–R29 + T1–T2 + W1–W3 + A1–A2 + G1–G6 + Q1–Q8 + K1–K3 +
  L1–L2 + S1–S6 + B1–B3 + PF1–PF4 + decision-grade R30; decisions
  D1–D24). The 6–7 Dec merge run (#61–#106, 45 verified + 1
  unaccounted — see memory.md) closed the buildable code half. What
  remains is decision-gated plans, Godot/live-service legs,
  browser-applied workflow drafts, and Docker.
- `docs/REPO_STATE.md` on main is a **stale snapshot** (generated 6 Dec
  at main `aacdbe0`; main has since moved to `28a6bbe`). The live
  state handoff is draft PR #110 (`docs/state/`), not on main yet.

## Locked decisions

- **QA D15 — one JSON file per QA run** at
  `docs/qa/runs/<date>_<sha>.json`; status `pass | fail | flaky |
  quarantined`. Settled by Glenn, 6 Dec 2026. Already in use
  (`2026-12-06_bbb738f.json`, `2026-12-07_696d21d.json` on main).
- **GGUF store — `Documents/.Sovereign_GGUFs` via SAF, never storage
  root.** Canonical for ALL Sovereign Android apps (Glenn, 6 Dec 2026,
  re-confirmed 7 Dec). The vault has zero GGUF surface; the rule is
  recorded for completeness, not active here.
- **TS MCP D12 (Glenn, 6 Dec 2026 closeout):** pin floor
  `@modelcontextprotocol/server@^2.4.0` + `@modelcontextprotocol/node`
  for any future TS MCP server; the book v1.1 `toNodeHandler` import
  line (from `@modelcontextprotocol/server`) is **do-not-paste** —
  import it from `@modelcontextprotocol/node`. The vault has zero TS
  code today, so this is a standing port-target rule only.
- **Godot D11 (6 Dec 2026):** v1.1 in-frustum warmup wording; active 3D
  camera frustum required; skip on pure-2D `gl_compatibility` loading
  screens. The vault's loading screens are pure-2D, so the skip rule
  applies directly.
- **Auto-merge order (Glenn, 7 Dec 2026 ~17:17 CST):** merge only after
  CI is verified green on the PR head AND the PR is MERGEABLE/CLEAN;
  mark drafts ready first; squash-merge; prune the branch only after
  confirming the merge, as a separate step, never chained; red stays
  open. Applies to handbook and knowledge-base draft PRs too. Repos
  with no CI (or a billing block) have nothing verifiably green, so
  nothing merges there until CI exists.
- **G1 ruleset `28899774` (`main-branch-protection`) is active**
  (verified 6 Dec 2026): blocks force-push + deletion, requires
  PR-head checks. It does NOT require branches to be up to date and
  does NOT require main green (main CI stays informational per Glenn's
  4 Dec call).
- **S5 merged (#105):** audio-cue UNKNOWN rows corrected, vendored
  google/fonts Apache-2.0 LICENSE added, manifest-generator guard in.
  **S4 merged (#106):** canonical MIT text + `license` field in
  `pyproject.toml`. **W1 merged (#87):** forge emits `SHA256SUMS.txt`
  + version. **L2 merged (#104):** Diffusers model revision pin +
  weight digest. **Q8 runbook half merged (#101):** `docs/testing.md`.

## Active milestone — the reconciliation remainder

The Dec-4 audit program's buildable code half is landed. The milestone
now is: decide D1–D24, land the gated plans in order, and prove the
Godot/live-service legs on the laptop. Nothing here is authorized as a
merge — Glenn is sole merge authority; each plan needs his decision
first (or, where noted, the decision is the only blocker).

- **Decision-gated plans (local-model spec §3, the authority):**
  B1 Origin/Host 403 gate for MCP 8790 (D18) → B2 subprocess
  killpg helper (D19) → PF1 asset-budget linter (D23) → PF2
  per-category `vram_texture` flag (D24) → K3 forge-image CI job
  (D13) → G4 `dependabot.yml` (D11) → Q1/Q3/Q7 + Q8 shuffle half
  (D12) → S1 CycloneDX SBOM (D14) → S3 model-license manifest
  (D16) → S2 SPDX headers + `.reuse/dep5` (D17) → S6 license/SBOM
  gate (needs S1 + D15; S5 already merged) → R15 vectorize `_biquad`
  (D1) → R26 true-peak (D2) → R17 schema hardening (D3) → R16 REST
  concurrency guard (D6) → R6 read-path jail (D7; draft PR #108
  open) → R29 async jobs (D19, after B2) → R30a/R30b migrations
  (D4/D5, decision-grade, no build).
- **Godot headless legs (spec §4, UNTESTED — no Godot binary on this
  VM):** S2.1–S2.7 — SpriteFrames `.tres` well-formed, forged
  SpriteFrames relative sheet paths, UI theme `.tres` + demo scene,
  AudioStreamRandomizer + bus layout, splash scene + SceneTransition,
  ShaderMaterial `.tres` + showcase Shader tab, headless load-check
  helper. PF3 gate draft exists; do not enable until D13.
- **Live-service legs (spec §5, UNTESTED — need real services on the
  laptop):** L1 Ollama on 11450, TCS bridge DAW IPC
  `127.0.0.1:9450`, ComfyUI / cloud image API backends, Play Console
  upload (W2 release workflow's live half).
- **Real Android export — P44 (spec §6, UNTESTED):** needs Godot
  4.4+/4.5+ templates, SDK, keystore, Play account. Never claimed
  done; the forge ZIP is not a Play-compliant export.
- **Workflow drafts (spec §7, UNTESTED in CI — none live):** forge-check
  v2, generate-assets v2, release.yml (W2), benchmark workflow (R2 CI
  job), Godot headless gate (PF3), setup composite action (G6), K1
  timeouts doc. All under `~/workspace/your_files/`; Glenn applies
  via browser. The only live workflow is `generate-assets.yml` —
  still tag-pinned (`actions/checkout@v4`, `actions/setup-python@v5`),
  still Python 3.11, still installs Pillow unpinned.

## Work Orders (build instructions, not authorization)

- **WO-001 onboard forge** — branch `docs/wo-001-onboard-forge`
  (head `45e5647`, live). The spec branch; never touch it. The forge
  onboarding spec lives there, not in this file.
- **REA auto-copy (7 Dec 2026):** top-12 deep pass done; Diffusers +
  Ollama added. Open drafts: #109 (Diffusers pipeline cache +
  offload ladder + install step) and #111 (Material Maker P3
  hash-random core). One real bug found by the pass: Ollama
  `keep_alive` is a silent no-op. REA PRs 3–5 (CFG callback,
  keep_alive fix, sprite manifest) are **BLOCKED on an
  execution-risk flag** — code written in worktrees, needs Glenn's
  plain-words go-ahead to resume. Do not route around the flag.
- **State handoff (PR #110, draft, clean):** `docs/state/` snapshot
  (README index, audits, findings, specs, REA reports, triaged
  notes) for the laptop agents to pull. Merging it puts the VM's
  knowledge on main.
- **Vault DNS-rebinding 403** — queued after the closeout as part of
  the merge-and-fix pivot; not yet authorized as a build. (B1 is the
  plan that closes it, gated on D18.)

## Explicit non-goals

- No release yet. No `release.yml` live, no published release, no
  download-back verification, no signing config. W2 is a draft for
  Glenn to apply; D9 (ship `--onedir` executables?) gates the
  Windows job and any distribution.
- No SBOM yet (S1, gated on D14). No license/SBOM CI gate yet (S6,
  needs S1 + D15). No `MODELS.md` weight-license manifest yet (S3,
  gated on D16 — SDXL-Turbo's Stability AI Community License revenue
  bound: free commercial use under USD 1M/yr, enterprise above).
- No FastMCP migration (R30a, D4 — recommendation: defer; everything
  is fixable in place). No Streamable HTTP for `--http` (R30b, D5 —
  auth first, B1 before any new transport).
- No pytest/hypothesis/coverage/mutmut adoption until D12. The
  stdlib-unittest suite + stdlib benchmark harness (R2, merged) is
  the interim shape.
- No uv migration until D10. Pip + pinned `requirements.txt`, no
  `uv.lock`.
- No Docker image until D13 (K2 spec + draft files exist; K3 CI job
  gated). No GHCR publish decision.
- No TS MCP server (D20 — port-first; the live holes are Python).
  No Room/SQLite store, no FTS5 `search_assets` (proposal only).
- No re-freeze or retirement of anything the audit has not closed;
  the Dec-4 audit verdict stays NOT RECONCILED until the remainder
  above lands.
