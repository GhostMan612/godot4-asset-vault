# State handoff — godot4-asset-vault

**Repo:** GhostMan612/godot4-asset-vault · **Placed:** 2026-12-07 (evening CST), as draft PR from live main `28a6bbe7652f53b880f2484929dbc0384ef16db8`
**Inventory:** `~/workspace/inventory-2026-12-07/INVENTORY.md` §2 — verdict READY TO PLACE, verified 2026-12-07 ~18:35 CST. Every file below was re-verified (size + SHA-256) immediately before placement; hashes match the inventory.

This directory is the live-state index for the repo. It is a snapshot, not a build report. Nothing here was rewritten for placement except this README.

## Live state as of placement (verified via GitHub API, 2026-12-07 evening CST)

- **Main head:** `28a6bbe7652f53b880f2484929dbc0384ef16db8` — "docs(knowledge-base): closeout decisions + repo state snapshot (2026-12-06) (#60)"
- **Open PRs (4, all draft):**
  - #103 — docs(handbooks): add Godot 4 Cheat Sheets 4-Pack Masterbook — head `783ec12` — **DIRTY / mergeable false** (needs rebase onto current main)
  - #107 — docs(handbooks): add Generative Asset Forge 10-Pack Masterbook — head `1dfa4ad` — **CLEAN**
  - #108 — fix(mcp): jail MCP read paths behind allowlist (R6) — head `13c7a31` — **CLEAN** (merge decision-gated on D7, see below)
  - #109 — rea(diffusers): vault-native pipeline cache + offload ladder + install step — head `337e6cf` — **CLEAN**
- **Open issues:** 0 (the 4 open items on the issues endpoint are the 4 PRs above)
- **PR CI:** none by design. The only workflow on main is `.github/workflows/generate-assets.yml`, with no `pull_request` trigger. Nothing in this PR can become verifiably green until a forge-check workflow is placed (Glenn's browser/laptop step — the GitHub token here cannot touch `.github/workflows/*`). The workflow drafts under `workflows/` below are reference copies, not live workflows.
- **Suite:** 555 tests OK in 319.127s on final main `28a6bbe` (reconciliation #2, coordinator-verified 2026-12-06).
- **Handbooks on main:** 11 masterbook PDFs + README under `docs/handbooks/` (already placed — not re-placed here).

## Placed files

Sizes and SHA-256 are of the source file as verified before placement. Source paths are VM paths; destination is under `docs/state/` in this repo.

### Core state

| File | Source | Size | SHA-256 |
|---|---|---|---|
| `REPO_STATE.md` | `~/workspace/repos/godot4-asset-vault/docs/REPO_STATE.md` | 3,503 B | `5e797ef6d1f6432d64e9fd8ceecc1e1d0073936d0a462351774f5ff576a422d8` |
| `rea-pass-2-2026-12-07.md` | `~/workspace/your_files/godot4-asset-vault-rea-pass-2-2026-12-07.md` | 65,614 B | `129450aa0af244d6575c515aa38413580d58ed5f94b3c54cdf6bf08187135906` |
| `rea-pass-1-2026-12-07.md` | `~/workspace/your_files/godot4-asset-vault-rea-pass-1-2026-12-07.md` | 45,905 B | `56f7dd3fa980a0b85cc40a30750563f5527676ea363d78e79f3f09788130ce1a` |
| `local-model-reconciliation-spec-2026-12-06.md` | `~/workspace/your_files/godot4-asset-vault-local-model-reconciliation-spec-2026-12-06.md` | 124,192 B | `3b1f6afa8cb307287741f9614076135aa2f888e97d8fa1ae1bb66161273a1179` |
| `perf-mcp-lens-audit-2026-12-04.md` | `~/workspace/your_files/godot4-asset-vault-perf-mcp-lens-audit-2026-12-04.md` | 424,276 B | `d9fca202a572ea51635efa09ddf409794899d0ff7f00290cb3cb8439907f7b44` |
| `adversarial-audit-2026-12-04.md` | `~/workspace/your_files/godot4-asset-vault-adversarial-audit-2026-12-04.md` (symlink → `~/workspace/goals/godot4-asset-vault-adversarial-audit-and-reconciliation/files/godot4-asset-vault-adversarial-audit-2026-12-04.md`) | 76,890 B | `fe9ebbb4528f762e597e03447c8fc6ab975e8033aab02959bf2ab0a0f178b94b` |
| `drive-brain-gap-audit-2026-12-06.md` | `~/workspace/your_files/godot4-asset-vault-drive-brain-gap-audit-2026-12-06.md` | 40,971 B | `cd26b7932ef1efcfb9f3b48343a201df47d0f9020f85b2133375305ad64a442b` |
| `sweep-2026-12-07.md` | `~/workspace/sweeps/2026-12-07/godot4-asset-vault.md` | 30,981 B | `683834b32d8d46548f691349c8289efa0007e0317a36be6e8b2b248a779aa345` |

**REPO_STATE staleness (by design):** the placed `REPO_STATE.md` is a snapshot generated 2026-12-06 from main `aacdbe07e022e420740ccb327fcbd3191377cadd` (`aacdbe0`, "chore(nits-sweep): fix or document the P45 minors"), i.e. pre-reconciliation-#2. It lists 12 open draft handbook PRs #48–#59, all since merged. It was placed AS-IS, not refreshed. **A REPO_STATE refresh is owed** — it should be regenerated from live state after the handbook queue (#103, #107) and the R6/auto-copy PRs settle.

### Lens-track findings (`lens-tracks/`, 10 files)

Standalone per-track findings folded into the consolidated lens audit above. Count is **10, not 12**: tracks 1–7, 9, and 11 never had standalone findings files — their content lives only in the consolidated audit (`perf-mcp-lens-audit-2026-12-04.md`, 2,749 lines). No file was substituted to force a count of 12.

| File | Source | Size | SHA-256 |
|---|---|---|---|
| `lens-tracks/qa-lens-track8-findings.md` | `~/workspace/your_files/godot4-asset-vault-qa-lens-track8-findings.md` | 24,246 B | `9e70aa6a02304d9b763dd3a7a0467c2d4b09659c0de698ac6c2c6288384a2641` |
| `lens-tracks/local-ai-lens-track10-findings.md` | `~/workspace/your_files/godot4-asset-vault-local-ai-lens-track10-findings.md` | 24,712 B | `ec65ed60d44c0d7c99d3f801e552d2613879b12ddaec3f418ec589083dfd49a9` |
| `lens-tracks/mcp-bridges-lens-track12-findings.md` | `~/workspace/your_files/godot4-asset-vault-mcp-bridges-lens-track12-findings.md` | 30,221 B | `d858d5145f08928e53d8c3bbfdc2ce3ec7d901499130d14cc4d11eb18f95e282` |
| `lens-tracks/ts-mcp-lens-track13-section.md` | `~/workspace/your_files/godot4-asset-vault-ts-mcp-lens-track13-section.md` | 24,612 B | `af4a0cecafd7c95fdb769e286a2197eb7b2175018e66dfcef17b02ec2dfac74d` |
| `lens-tracks/godot-profiling-lens-track14-findings.md` | `~/workspace/your_files/godot4-asset-vault-godot-profiling-lens-track14-findings.md` | 33,011 B | `4810f699eee996d277ee361863ada053b0d593380e08c6de051a587e0f1dcce9` |
| `lens-tracks/oss-v11-delta-track15-findings.md` | `~/workspace/your_files/godot4-asset-vault-oss-v11-delta-track15-findings.md` | 14,825 B | `ef004b19c8b1daab633c8740ec01287eff099d8032134bc86855ef9d4451be3a` |
| `lens-tracks/qa-v11-delta-track16-findings.md` | `~/workspace/your_files/godot4-asset-vault-qa-v11-delta-track16-findings.md` | 17,614 B | `2b8b1e197446bee3a0bd7e151fd59582682ed72fe22e6cecfe3f9bef84331084` |
| `lens-tracks/godot-profiling-v11-delta-track17-findings.md` | `~/workspace/your_files/godot4-asset-vault-godot-profiling-v11-delta-track17-findings.md` | 13,724 B | `35e1ca4adaeba5cf71937c582654ec8953b5a5dad478d21beebd059408236503` |
| `lens-tracks/typescript-mcp-v11-delta-track18-findings.md` | `~/workspace/your_files/godot4-asset-vault-typescript-mcp-v11-delta-track18-findings.md` | 15,839 B | `9491b821f16877da53c0fea8daedef447109a277ee0f17f5d88ba5fc5ebe547c` |
| `lens-tracks/qa-v12-delta-track19-findings.md` | `~/workspace/your_files/godot4-asset-vault-qa-v12-delta-track19-findings.md` | 21,260 B | `c704122664cd1a94e6df04ce7cc61f7868621b0c37344df1b7ba31473dc5f833` |

### CI workflow drafts + timeouts (`workflows/`, 9 files)

Drafts for Glenn's browser/laptop step. **Not live workflows** — none of these is placed under `.github/workflows/` by this PR, and no PR CI exists until the forge-check workflow is placed there.

| File | Source | Size | SHA-256 |
|---|---|---|---|
| `workflows/forge-check-workflow.yml` | `~/workspace/your_files/godot4-asset-vault-forge-check-workflow.yml` (v2, incl. G5 leak-scan step) | 8,065 B | `ae9df82d11dcf4a8f7a98d6158fafa47c101baf1d33bc94c8fbf1bf657ec8515` |
| `workflows/generate-assets-workflow.yml` | `~/workspace/your_files/godot4-asset-vault-generate-assets-workflow.yml` (v2) | 5,798 B | `87765ed03575e8a6a020083bde3d849a7cdd1000c1474bb20d284605bd28def8` |
| `workflows/release-workflow.yml` | `~/workspace/your_files/godot4-asset-vault-release-workflow.yml` (W2; 16 named steps) | 13,679 B | `e01f84974e9d95b50bb103577e1099f124a8e78dae47d9aa21cbe93e238ba2d8` |
| `workflows/benchmark-workflow.yml` | `~/workspace/your_files/godot4-asset-vault-benchmark-workflow.yml` (R2; tag-pinned, skips G6 composite) | 4,682 B | `8b0c91be5dd9f8f386e6c055d7410c08cbf590fb778ca8dea320cac6134fd02b` |
| `workflows/setup-composite-action.yml` | `~/workspace/your_files/godot4-asset-vault-setup-composite-action.yml` (G6) | 4,650 B | `c902a65a06338a64358c2becf23fe19833b5d6a7d1653d7fb9466aa3d09e8e0a` |
| `workflows/godot-headless-gate-workflow.yml` | `~/workspace/your_files/godot4-asset-vault-godot-headless-gate-workflow.yml` (PF3; do not enable until D13 decided) | 13,662 B | `a3f9037222dbf3028ac97cae8e274171252ef35ba9eb6353171597c485f698c5` |
| `workflows/workflow-timeouts.md` | `~/workspace/your_files/godot4-asset-vault-workflow-timeouts.md` (K1; 15-min cap is below worst-case ~1100s suite run — raise to 30 min if hosted runs approach cap) | 7,212 B | `bc9521a384e2de487974431072e5c1a4c51878c630ce04af29a8ce898dc26f22` |
| `workflows/Dockerfile.forge` | `~/workspace/your_files/Dockerfile.forge` (K2; Docker absent on VM, build unverified) | 11,479 B | `fc4298740b0978f50720295c419c94946875c221d2375a97435334ce794c88f4` |
| `workflows/.dockerignore.forge` | `~/workspace/your_files/.dockerignore.forge` (K2) | 2,431 B | `2837e9fe5f449fc0acd02dda15a17731d4dd3b3d08393ed364ddbc2ab09f2b0c` |

### QA runs — referenced, not duplicated

Both QA run files already exist on main; they were NOT copied under `docs/state/`.

| File (on main) | Size | SHA-256 | Git blob |
|---|---|---|---|
| `docs/qa/runs/2026-12-06_bbb738f.json` | 7,820 B | `37975073fa14762c6e982d5c7414e95b1183018a099f342ead502ce21cd47ca7` | `cc65136075e76a59550ae4abe1ec526a74485bd2` |
| `docs/qa/runs/2026-12-07_696d21d.json` | 1,269 B | `939dc0ab5ed09820339fdd1e6249b950e244e4e645d5de38849cdb45e084cadf` | `c64b9609d505c911519d4c010d991a85f22ab523` |

## Open items carried forward

- **D7 (MCP read-path jail) — OPEN.** PR #108 builds R6 (jail MCP read paths behind an allowlist) as a draft; whether any legitimate outside-vault cue directory exists is undecided. Do not merge #108 until Glenn answers D7 or approves the hard-block behavior.
- **Auto-copy work — LIVE, snapshot only.** REA pass-2 auto-copy is running in `~/workspace/vault-load-scratch/autocopy/` (another worker actively writing there at inventory time). Snapshot at placement: PR #109 open (Diffusers pipeline cache + offload ladder, head `337e6cf`, clean); four more items staged with bodies and suite logs but no PR yet — Material Maker P3 hash-random core, Diffusers SDXLCFGCutoffCallback, Ollama keep_alive fix, Sprite manifest tags/durations. The autocopy working files themselves were NOT placed in this PR.
- **REPO_STATE staleness** — see above; refresh owed after the handbook queue and R6/auto-copy PRs settle.
- **Handbook merge order** — #103 first (it is DIRTY and needs a rebase onto current main; it is ahead in the queue), then #107 (clean). Whichever merges second needs a README rebase — both touch `docs/handbooks/README.md`.
- **Decisions still open (D1–D24, lens audit):** D1 scipy dependency, D2 true-peak pin, D3 unknown-SFX-kind reject vs warn, D4 FastMCP migration, D5 Streamable HTTP, D6 REST concurrency-guard shape, D9 Windows `--onedir` executables, D10 pip → uv, D11 SHA pinning + Dependabot, D12 test-runner policy, D13 forge image/GHCR/Godot stage, D14 SBOM tool/format, D15 license-gate tier, D16 SDXL-Turbo revenue bound, D17 `.reuse/dep5` vs manifest-only, D18 MCP 8790 Origin/Host 403 gate, D19 killpg helper, D20 first TS MCP server, D22 keep all three MCP decoders, D23 asset-budget linter, D24 `vram_texture: false`. D8 (handbook merge order) executed #48→#60; D21 (pin floors) settled. Gated/unbuilt plans: B1/B2, PF1/PF2, K3, G4, Q1/Q3/Q7 + Q8 shuffle half, S1/S2/S3/S6, R15/R16/R17/R26/R29/R30.
- **No decompiled content.** REA pass 2 exercised decomp zero times (§7 decomp ledger): neither proprietary candidate ships a binary the tooling can decompile; no clean room was created, no decompiled source exists in any placed file (verified by grep before placement — the only "decomp" mentions are the ledger itself stating zero use).
- **Not placed (deliberately):** the 11 masterbook PDFs + README under `docs/handbooks/` (already on main); the QA run JSONs (already on main, referenced above); the autocopy working files (live work); `godot4-asset-vault-local-model-specs-2026-12-04.md` (superseded by the 2026-12-06 reconciliation spec placed here); `godot4-asset-vault-drive-brain-additions-g1-g3-2026-12-06.md` (draft G1–G3 amendments, partly superseded by the Generative Asset Forge book in PR #107); adversarial-audit track-2/track-5 working files and vault-wt/drive-scratch intermediates (working scratch, not handoff-grade).
