# Godot 4 Profiling v1.1 delta — Track 17 findings

**Baseline:** main `aacdbe0` (`aacdbe07e022e420740ccb327fcbd3191377cadd`), same head as Tracks 1–16. **Date:** 6 Dec 2026. **Scope:** Godot 4 Profiling / Mobile Frame Budgets masterbook notes v1.1 delta record (§7, 744 lines total; source `godot4_profiling_mobile_frame_budgets_complete_masterbook_v1_1_16_cmas.pdf`, 12 pp A4, 1,230,145 bytes, Title "… (v1.1 Patched)", Author "Sovereign Engineering Masterbook Series", Producer pypdf, PDF 1.4; **Subject metadata DROPPED** — see N2). Diff method: full-text extraction of both PDFs, exactly **3 hunks, 28 changed lines** — all other content identical; decoder (22 rows), 4 prompts, 8 golden rules byte-identical. Fit is MEDIUM by design — **Pack 3 + Pack 9 ONLY**. Packs 1, 2, 4–8 are N/A to the vault itself. The book lives in this repo as draft PR #59 — out of scope, untouched; its file list is verified below.

**Track 17 contribution: 0 BLOCKER, 0 MAJOR, 0 MINOR** + 0 new plans + 3 amendments (PF3, PF4, S2-legs note — all citation-only) + 0 new vault decisions. No file was modified, no branch checked out, no PR opened, no merge. Repo verified clean at `aacdbe0` before and after all reads.

**Numbering note:** the book's decisions D11–D13 are the BOOK's own numbering, NOT the report's — D1–D24 are already taken in the consolidated report, whose latest decision is D24. This track files **no new vault decisions**, so no "D25 (Track 17, first)" label is used anywhere below and the parent has nothing to renumber for this track. (Tracks 18/19 run concurrently and will also label from D25; their labels collide with each other, not with this track.)

---

## Delta disposition (all change sites, verified)

### Site 1 — Pack 5 §1, warmup step 1 (C2 FIXED, with residual N1)

- v1.0: `# 1. At loading screen, instantiate a tiny offscreen warmup quad/mesh for each unique ShaderMaterial`
- v1.1: `# 1. At loading screen, place tiny warmup meshes INSIDE the active camera frustum (behind UI overlay!)`
- Verified against the raw extractions: "offscreen" has zero hits in v1.1 (1 in v1.0); the instruction now prescribes exactly what Track 14's C-PF2 demanded. **Track 14's C-PF2 is CLOSED in v1.1 as an instruction fix.**
- **N1 residual — VERIFIED against the raw extractions:** the warmup snippet's CODE is unchanged. v1.0 raw `:307-308` and v1.1 raw `:307-308` are byte-identical: `mi.position = Vector3(0, 0, -2)` + `add_child(mi); nodes.append(mi)` — no camera creation or verification. A builder copying the snippet verbatim onto a 2D loading screen still warms nothing. This is the second half of v1.0 C2, carried forward as a build requirement (book D11), not a book error.
- **Vault impact: none.** Zero `warmup|warm_up` hits repo-wide (all `.py`/`.gd`/`.md` files, verified at `aacdbe0`) — the vault has no warmup code, no 3D scene, and no loading screen to warm. The emitted `SceneTransition` template string (`studio_service/image_forge.py:723-747`) contains no warmup pass. PF3's gate has no warmup in it (confirmed: PF3's scope is `--import` + S2 legs + `--quit-after 300`; no warmup step). N1 is entirely TacPlan-side (the D8 build). No PF-plan change, no new finding.

### Site 2 — Pack 5 §2, lighting-cost table, ubershader row (C1 FIXED)

- v1.0: `Use Ubershader / Pipeline Cache in Godot 4.3+` — "…making the second launch 100% hitch-free."
- v1.1: `Use Ubershaders (Godot 4.4+, Vulkan/Mobile Only)` — "Godot 4.4+ ubershaders eliminate Vulkan/Mobile PSO stalls (inert on gl_compatibility); keep the pipeline cache enabled so compiled shaders persist across launches."
- Verified against the v1.1 raw extraction: "4.3" has **zero hits** in v1.1; "100%" has **zero hits** (the absolute "100% hitch-free" claim is gone); "inert on gl_compatibility" is stated in-book (`:323`). Version corrected 4.3 → 4.4, renderer scope corrected to Vulkan/Mobile only, and the exact caveat Track 14's C-PF1 had to attach from outside is now in the book itself. **Track 14's C-PF1 is CLOSED in v1.1.** (Residual wording note, not filed as a correction: "eliminate … PSO stalls" is still an absolute verb, now correctly scoped to Vulkan/Mobile.)
- **Vault impact: citation-only (PF4 amendment, below).** The vault runs `gl_compatibility` (`project.godot:11-12`, re-verified) — the mechanism is inert for the vault as configured, exactly as the book now says. PF1's linter does not touch ubershaders; PF4's version-floor record still records the floor (the record is the vault's, not the book's), but its citation basis changes from "correcting the book" to "recording the book's now-correct floor". No acceptance change, no new finding.

### Site 3 — Pack 9 §1, headless soak command (C3 FIXED)

- v1.0: `# godot --headless --path . --script res://tests/perf_budget_gate.gd -- --frames 300`
- v1.1: `# godot --headless --quit-after 300 --path . --script res://tests/perf_budget_gate.gd`
- Verified against the v1.1 raw extraction: `--frames` has **zero hits**; `--quit-after 300` is printed at `:452`. The command is now safe to paste. **Track 14's C-PF3 is CLOSED in v1.1.**
- **Vault impact: citation-only (PF3 + S2-legs amendments, below).** PF3's scope already used `--quit-after 300` on the showcase scene (Track 14 noted the S2.5 leg was ahead of the book); the book has now caught up. Zero `--frames|quit-after` hits anywhere in the vault repo (all `.py`/`.gd`/`.yml`/`.md`, verified at `aacdbe0`) — no vault doc, script, or draft ever repeated the error. The exit-code-0 caveat that makes PF3's output scan necessary (Godot exits 0 even when scripts fail to parse) is a Godot behavior, not a book claim, and stands unchanged. No acceptance change, no new finding.

### C4 — STILL WRONG (Jolt opt-in omitted from Pack 7)

- Pack 7 untouched in v1.1. Verified against the v1.1 raw extraction: line 401 still prints "Godot 4.4+ ships built-in Jolt Physics for 3D," with **zero hits** for "4.6", "opt-in", or "physics_engine" anywhere in the extraction. **Track 14's C-PF4 stands as filed.**
- **Vault impact: PF4 keeps carrying the correction (amendment, below).** The vault has no physics bodies and no sim tick — N/A as a live surface — but PF4's version-floor record already lists "Jolt built-in 4.4, default for new 3D projects 4.6, 3D-only" in scope, and book D12 names the carrier role explicitly (attach the opt-in correction to every Pack 7 citation). PF4's scope does not change; the amendment records that PF4 is the carrier and the book still lacks it. No new finding, no new decision.

### N2 — Metadata regression: v1.1 dropped the Subject metadata

- v1.0 carried Title + Subject + Author; v1.1 carries Title "(v1.1 Patched)" + Author only — `pdfinfo` shows no Subject line. The v1.0 Subject ("Godot 4 Performance Monitors, Visual Profiler, MultiMesh, ETC2/ASTC VRAM, PSO Warmup, ADB gfxinfo & Headless CI") was the useful one-line index of the book's contents. Same class as the QA v1.1 dropped callouts. **No vault impact** (no vault file cites the PDF's Subject metadata); recorded here so the loss is visible. No action needed.

### Everything else — unchanged

- Pack 3 byte-identical: C-PF8's VRAM arithmetic stands as verified correct; C-PF9's "1024×1024 atlas sheets" notes error is untouched by v1.1 (it was a notes error, not a book error — the notes' §3 wording is unchanged in v1.1; the vault's theme atlases are still 256×64, re-verified by Track 14).
- 16 KB templates floor 4.5 (NDK r28b): Pack 9 CI matrix byte-identical; C-PF5 stands.
- C5/C6/C7/C8/C10/C11 (QOA default, draw-call tension, soak-count inconsistency, "2–3x" magnitude, framestats caveat, GPU-timer caveat): no diff hunks touch them; they stand exactly as filed in v1.0.
- Decoder (22 rows), 4 prompts, 8 golden rules: byte-identical.

---

## Amendments to existing plans (no new findings)

**Amendment to PF3 (headless Godot gate) — citation only.** The book now prints `--quit-after 300` (v1.1 Site 3), so PF3's scope already matches the book; no acceptance change. PF3's "(see C-PF3)" citation and the S2-legs amendment's "(see C-PF3)" become historical references to a fix that landed in v1.1 — the gate's output scan for `SCRIPT ERROR` / `ERROR` is still required (exit code alone insufficient, Godot behavior, unchanged). PF3's position (immediately after K2, gated on D13's image half) is unchanged.

**Amendment to PF4 (version-floor record) — citation basis + Jolt carrier role.** PF4's scope is unchanged in substance (it already records: vault contract Godot 4.0+; ubershaders/pipeline precompilation 4.4+ Forward+/Mobile only, inert under `gl_compatibility`; QOA default WAV mode 4.4+; Jolt built-in 4.4, default for new 3D projects 4.6, 3D-only; 16 KB templates 4.5). Two citation changes: (a) the ubershader floor is now correct in-book (v1.1 Site 2) — PF4 records it rather than correcting it; (b) the Jolt floor is still a correction the book lacks (C4 still wrong, book D12) — PF4 is the named carrier of that correction in the vault, and its record must include the opt-in (`physics/3d/physics_engine = "Jolt Physics"`), which PF4's scope as printed does not yet spell out. Acceptance gains one line: the Jolt entry names the opt-in setting explicitly.

**Amendment to the S2 legs (local-model spec, not an R-plan) — citation only.** The legs themselves are unchanged. The S2 amendment's "see C-PF3" reference is now historical (book fixed in v1.1); the soak shape resolution per C-PF7 (300-frame step is the headless-gate shape; 20-cycle reload soak is TacPlan-side) is untouched by v1.1.

---

## Book decisions — vault disposition

The book's decisions D11–D13 (book numbering) map to the vault as follows:

- **Book D11 (adopt the v1.1 warmup wording for the D8 build?) → N/A for the vault, no new vault decision.** The D8 build is TacPlan-side (the vault has no warmup code, no 3D scene, no loading screen — zero `warmup` hits repo-wide, verified). The camera-guarantee requirement from N1 (warm up inside the 3D scene or a dedicated warmup `SubViewport` with a camera; assert at least one PSO compile happened) is a TacPlan build requirement. Nothing for the vault to decide.
- **Book D12 (attach the Jolt opt-in correction to every Pack 7 citation) → no new vault decision; PF4 is the carrier.** The correction is already in PF4's scope (Jolt floor recorded); the PF4 amendment above names the carrier role and adds the opt-in setting to the acceptance. No separate decision is needed — the work is inside PF4.
- **Book D13 (delta track, not a full re-audit) → procedural, no vault decision.** This track IS the delta track. Recommendation stands: the v1.0 findings stand as filed; only §7.1–§7.3 were examined.

---

## Verdict contribution, header-count updates, build-order position

**Track 17 verdict contribution: 0 BLOCKER, 0 MAJOR, 0 MINOR.** No new findings, no new plans, no new decisions. The three sharpest v1.0 corrections (C-PF1, C-PF2, C-PF3) are all closed in-book; the one still-wrong item (C-PF4/Jolt) was already carried by PF4's scope; the one residual (N1) has no vault surface.

**Proposed header-count updates (for the parent to apply at fold time, on top of the current report numbers — do NOT take the report's counts from this file):** verdict, plans, and decisions **unchanged by this track** — add 0 BLOCKER, 0 MAJOR, 0 MINOR, 0 plans, 0 decisions to 0 BLOCKER / 16 MAJOR / 50 MINOR, 68 plans, 24 decisions.

**Proposed build-order position:** **no change.** No new plans; PF1/PF2/PF3/PF4 positions are unchanged (PF1 after R27, PF2/PF4 after PF1, PF3 after K2).

---

## Cross-PR flag: TWELVE handbook PRs collide on `docs/handbooks/README.md` (unchanged)

Verified live via `gh` (6 Dec 2026): PR **#59** (draft, open, head `docs/handbooks-godot4-profiling-10pack-2026-12-05`, head SHA `7b3e49530f11b3652a27446ed78dfbe673607cb9`, title already "… (v1.1 Patched)") — an update in place, so the flag does NOT change. Current file list: `docs/handbooks/README.md` (**+68 lines** — was +52 in v1.0; the v1.1 section added 16 lines, including a "## v1.1 (6 Dec 2026) — Patched" section naming the v1_1 PDF at 1,230,145 bytes / 12 pp A4, the notes §7 reference, N2, and book decisions D11–D13) + `godot4_profiling_mobile_frame_budgets_complete_masterbook_v1_1.pdf`. Note: the v1.0-named PDF (`godot4_profiling_mobile_frame_budgets_complete_masterbook.pdf`) no longer appears in the PR's changed files — the v1.1 placement swapped the filename; the v1.0 record survives in the notes (§7 method cites both raw extractions). Twelve open handbook PRs still collide on that file: **#48 → #49 → #50 → #51 → #52 → #53 → #54 → #55 → #56 → #57 → #58 → #59** (chronological suggested order). `docs/handbooks/` does not exist on main at all, so each PR independently creates the file — only the first-merged applies cleanly; the other eleven need rebases. All twelve are docs-only drafts, open, awaiting Glenn's merge. (PRs #53/#58 are Tracks 19/18's to verify; this track confirms #59 only.)

---

## Track note

- Profiling v1.1 delta track: 0 BLOCKER, 0 MAJOR, 0 MINOR new + 0 new plans + 3 amendments (PF3 citation-only, PF4 citation basis + Jolt carrier role, S2-legs citation-only) + 0 new vault decisions + 0 new handbook corrections (C-PF1/C-PF2/C-PF3 closed in v1.1, C-PF4 still wrong, N1 residual verified byte-identical in both raw extractions, N2 metadata regression recorded). Head verified `aacdbe07e022e420740ccb327fcbd3191377cadd`, tree clean before and after all reads; nothing was run that writes into the repo tree. (The `gh pr diff` reads and the raw-extraction greps read files only; no repo file was written.)
