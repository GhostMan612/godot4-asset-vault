# Repo state snapshot — godot4-asset-vault (8 Dec 2026)

Generated from live GitHub state on 8 Dec 2026 ~02:40 CST, after
reconciliation round 3. Not a build report — a snapshot of where the
repo stands. Supersedes the 6 Dec snapshot (head `aacdbe0`).

- **Repo:** GhostMan612/godot4-asset-vault
- **Default branch:** main
- **Main HEAD:** `28a6bbe7652f53b880f2484929dbc0384ef16db8`
  (`28a6bbe` — "docs(knowledge-base): closeout decisions + repo state
  snapshot (2026-12-06) (#60)")
- **Main pushed at:** 2026-12-08T06:19:45Z (ref timestamp; head SHA
  unchanged since 6 Dec)
- **Open PRs:** 8 — all draft
- **Open code PRs:** 3 (#108, #109, #111)
- **Open issues:** 0

## Reconciliation round 3 (8 Dec 2026 ~01:58–02:40 CST)

Glenn: "do anything and everything... Move forward" (full recursive
reconciliation; fix all VM-doable work, auto-merge + auto-prune green
PRs, spec the rest for the laptop crew; add the 4-file foundation).
A fleet-order correction at ~02:18 CST stopped one leg mid-flight —
see the auto-copy note below.

- **Masterbook re-check:** verdict NEEDS-UPDATE, NEED-NEW none
  (Codex Brain single-repo, re-verified live 8 Dec ~02:02 CST).
  Drive "coding cheat sheets" live at 64 sets + 1 zip; no new set
  since 00:07 CST. 12 handbook PDFs on main.
- **Merge pass:** 0 green / 0 merged / 0 pruned. Six of eight open PRs
  are mergeable/clean, but every head has 0 check runs — this repo
  has no PR CI by design (only `.github/workflows/generate-assets.yml`,
  no `pull_request` trigger), so nothing is verifiably green under
  the standing rule. Unblocker: a forge-check workflow on
  `pull_request` — Glenn's browser/laptop step (the token cannot push
  `.github/workflows/*`).
- **PR #103 rebased** onto current main (new head `02e60170`,
  mergeable clean; was dirty on stale base `01a11d1`).
- **4-file foundation placed** as draft PR #113 (soul.md, intent.md,
  memory.md, brain.md at the repo root; Vision pilot PR #47 template).
- **Spec pack for the laptop crew:** 18 files under
  `~/workspace/vault-load-scratch/reconciliation-3/specs/`
  (00-index + 01–17) — every decision-gated plan and live/device leg,
  decision-ready (options + recommendation, acceptance criteria,
  verification). No decision is settled in any spec.
- **GGUF check:** ZERO consumers in this repo (verified 8 Dec ~02:00
  CST). Canonical shared store is
  `/storage/emulated/0/Documents/.Sovereign_GGUFs`, but the vault has
  no on-device model loading to re-point.

## Open pull requests (all draft)

| # | Title | Head | Mergeable |
|---|-------|------|-----------|
| #103 | docs(handbooks): add Godot 4 Cheat Sheets 4-Pack Masterbook | `02e60170` | clean (rebased 8 Dec) |
| #107 | docs(handbooks): add Generative Asset Forge 10-Pack Masterbook | `1dfa4ad` | clean |
| #108 | fix(mcp): jail MCP read paths behind allowlist (R6) | `13c7a31` | clean — DO NOT MERGE (D7 open) |
| #109 | rea(diffusers): vault-native pipeline cache + offload ladder + install step | `337e6cf` | clean |
| #110 | docs(state): place state handoff snapshot (2026-12-07) | `645cda5` | clean |
| #111 | rea(material-maker): lift P3 hash-random core (GLSL verbatim + NumPy port) | `be46f4b` | clean |
| #112 | docs(handbooks): re-place Media/FFmpeg masterbook from Drive v1.1 (D2 still open) | `8005319` | clean |
| #113 | docs(cognitive-root): add soul/intent/memory/brain repo-root files | `f34a98c` | clean |

Handbook merge order: #103, then #107, then #112 — all three touch
`docs/handbooks/README.md`, so rebase + cumulative index between
merges. #113 touches only repo-root files; no README conflict.

## REA auto-copy — PARTIAL, then STOPPED

- **Done:** #109 Diffusers pipeline cache (suite 569 OK on branch),
  #111 Material Maker P3 hash-random (suite 565 OK on branch).
  Their diffs were read back live 8 Dec ~02:04 CST.
- **Blocked:** PRs 3–5 (Diffusers SDXL CFG cutoff, Ollama `keep_alive`
  fix, sprite manifest tags/durations). Code is written but
  uncommitted in worktrees under
  `~/workspace/vault-load-scratch/autocopy/`
  (`diffusers-sdxl-cfg-cutoff/`, `ollama-keep-alive-fix/`,
  `sprite-manifest-tags-durations/`). A resume was started 8 Dec
  ~02:08 CST and STOPPED by the fleet-order correction at ~02:18 CST:
  the 01:58 "move forward" was NOT Glenn's plain-words go-ahead past
  the execution-risk flag. One partial PR3 suite re-run was cut off
  mid-flight (log `pr3-suite.log`, 1,733 bytes, no summary — the run
  never finished). No pushes, no PRs opened, no merges. The code stays
  in the worktrees until Glenn gives the go-ahead in plain words.
  Resume points: re-run the full suite on each branch (PR3 re-run,
  PR4/PR5 first runs), commit ONLY the listed files (exclude
  `generated_bundles/` output — the partial run left fresh output
  there), push via the API route, open draft PRs, read diffs back.
- Decomp was exercised zero times for this repo. Permissive
  MIT/Apache/BSD only, with attribution; GPL/AGPL clean-room spec
  only; proprietary understanding-only.

## Handbooks on main (12 PDFs + README)

Docker/DevOps, Git/CI-CD, Godot 4 Profiling v1.1, Local AI, MCP
Servers & Agent Orchestration, MCP Tool Bridges, Media/FFmpeg
(pre-v1.1), OSS Licensing v1.1, Performance Profiling, Python API,
Testing/QA v1.2, TypeScript MCP Servers v1.1.

Stale on main: Media/FFmpeg (fix in flight as #112), Local AI
4-pack errors (no corrected Drive version exists), QA v1.2 vs D15,
Profiling v1.1 Jolt wording. No Drive set is missing for this repo.

## Key open decisions (D1–D24)

All still open except D8 (handbook merge order — executed) and D21
(pin floors settled: `@modelcontextprotocol/server@^2.4.0` +
`@modelcontextprotocol/node`; zod ≥4.6; do not paste the book
`toNodeHandler` import). The two gating live PRs: **D2** (true-peak
pin, −1.5 vs −1 dBTP — gates the Media/FFmpeg rows; #112 does not
decide it) and **D7** (legitimate outside-vault cue directory —
gates the #108 merge). The full decision list with options and
recommendations is in the lens audit and the round-3 spec pack
(`specs/07-r15-r26-scipy-truepeak-d1-d2.md` for D2; R6/D7 in the
local-model spec).

Closeout decisions carried: **QA D15** (one JSON file per QA run at
`docs/qa/runs/<date>_<sha>.json`; status `pass | fail | flaky |
quarantined`); **Godot D11** (v1.1 in-frustum warmup; active 3D camera
frustum required, skip on pure-2D `gl_compatibility` loading
screens); **TS MCP D12** (pin floor, see D21).

## QA attestation gap (process, verified)

`docs/qa/runs/` holds only `2026-12-06_bbb738f.json` and
`2026-12-07_696d21d.json`. No run file attests main `28a6bbe`. The
latest run attests branch head `696d21d` (513 tests). Format is
D15-compliant; the attested SHA is not main. Main suite count 555 is
ASSUMED from the 6 Dec run at `631cb84` — UNVERIFIED at this head.

## Live / device legs still owed

Ollama 11450 L1 fence leg, TCS audio bridge leg, ComfyUI/API leg,
Play Console upload leg, K2 image build (Docker absent on the VM),
torch/Diffusers load leg, Godot headless + Android export (P44),
Moto G legs. Specs: `specs/11-leg-ollama-11450-l1.md` through
`specs/17-leg-godot-headless-android-p44-moto-g.md`.

## Repo identity

Python forge. Hand-rolled stdlib MCP server (protocol 2024-11-05,
20 tools, port 8790) + REST forge API on 8787. Image chain:
ComfyUI → cloud API → Diffusers → procedural. TCS audio bridge via
DAW IPC 127.0.0.1:9450. Play Store asset-pack maker. Ollama always
port 11450 (never 11434). Dual license MIT + CC0-1.0
(`FORGE_LICENSE = "MIT AND CC0-1.0"`).

## Standing rules

- Standing merge rule (Glenn, 7 Dec ~17:17 CST): merge ONLY after CI
  is verified green on the PR head AND the PR is mergeable/clean;
  mark drafts ready first (`gh pr ready`), squash-merge
  (`gh pr merge --squash` — the REST merge/ready endpoints 404 on
  this token), prune the branch ONLY after confirming the merge
  succeeded, as a separate step, never chained. Red stays open.
  Local suite green is NOT a substitute. Never merge #108 (D7 open).
- GitHub API data route only for pushes/PRs: no git fetch/checkout.
  JSON payloads in files, `--input`, full 40-char SHAs, verify blob
  SHAs against local `git hash-object`, no empty blobs, read every PR
  diff back live.
- Execution-risk flag is a hard stop per action: stop cleanly, no
  retry, no route-around, report exactly what tripped + resume point.
- G1 ruleset `28899774`. K1: 15-min forge-check cap → 30 min if near
  cap (worst ~1100s suite run under load).
- Working files under `~/workspace/`; never `/tmp`.
