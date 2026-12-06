# Handbooks

## Godot 4 Profiling, Mobile Frame Budgets & Asset Optimization — Complete 10-Pack Masterbook (set #58, Wave 4)

- **File:** `godot4_profiling_mobile_frame_budgets_complete_masterbook.pdf` (1,229,447 bytes, 12 pp A4)
- **Notes:** `~/workspace/research_notes/godot4-profiling-mobile-frame-budgets-master-handbook-notes.md` (619 lines)
- **Status:** draft PR — Glenn is sole merge authority.

### Fit: MEDIUM — Packs 3 + 9 only

This is a forge, not a game: Packs 1, 2, 4–8 are N/A. What lands here:

- **Pack 3 (VRAM / ETC2 / ASTC budgets + vault linter):** `verify_assets.py`
  checks manifests/hashes/dims but has **no budget caps** — no 2048 px cap, no
  VRAM-mode check, no tri-count check, deliberately no `.import` checks.
  Prompt 2 is the budget-linter work order (D3).
- **Pack 9 (headless + vault CI soak gate):** no Godot in CI at all today.

Also on record: `build_theme_packs.py:94` hard-codes `vram_texture: false` in
generated `.import` files (D9 — keep vs flip).

### Corrections that matter here

- **C1 — Pack 5's "Ubershader / Pipeline Cache in Godot 4.3+" is wrong twice.**
  Ubershaders + pipeline precompilation landed in **4.4**, Forward+/Mobile
  renderers only. The vault's contract is "Godot 4.0+"; under
  `gl_compatibility` the mechanism is inert anyway.
- **C2 — Pack 5's warmup snippet cannot work as printed.** Meshes outside every
  camera's view are never drawn, so no PSO compiles. Warmup must happen in a
  camera's frustum behind the loading overlay.
- **C3 — Pack 9's `--frames 300` flag does not exist.** The real flag is
  `--quit-after N`; Godot silently ignores unknown CLI args, so the printed
  soak would run until the script's own `quit()` — or forever.
- **C9 — Pack 3's VRAM arithmetic verified exactly correct** (2048² RGBA8 =
  16 MiB, 21.3 MiB with mipmaps, ETC2 2 MiB, ASTC 4 MiB, "4–8x" exact). Most
  numerically solid pack in the book.
- The book's Pack 9 16 KB gate corroborates the 16 KB templates landing in
  **4.5** (NDK r28b), correcting set #5's "4.4+" claim wherever it is quoted.

### Decisions (D1–D10 in the notes)

Headline for the vault: D3 extend `verify_assets.py` with the Prompt 2 budget
linter; D9 keep vs flip the hard-coded `vram_texture: false`; D10 pin version
floors (4.7.2 vs the vault's 4.0 contract) and record the corrected 16 KB
floor (4.5).

### Merge note

This branch creates `docs/handbooks/README.md` fresh (main has no
`docs/handbooks/` yet). Other unmerged handbook branches do the same, so the
READMEs will conflict at merge time in any order — pre-existing pattern,
merge-time resolution is Glenn's call.

## v1.1 (6 Dec 2026) — Patched

- **File:** `godot4_profiling_mobile_frame_budgets_complete_masterbook_v1_1.pdf` (1,230,145 bytes, 12 pp A4)
- **Notes:** `~/workspace/research_notes/godot4-profiling-mobile-frame-budgets-master-handbook-notes.md` (§7 v1.1 delta, 744 lines)

Exactly 3 content change sites, all in Packs 5 and 9; everything else
byte-identical (decoder, prompts, golden rules, Packs 1–4, 6–8, 10 unchanged).

- **C1 FIXED** — Pack 5 §2 ubershader table row now reads "Ubershaders
  (Godot 4.4+, Vulkan/Mobile Only)" with "inert on gl_compatibility" stated
  in-book; the "second launch 100% hitch-free" absolute claim is gone.
- **C2 FIXED** — Pack 5 §1 warmup step 1 now says "place tiny warmup meshes
  INSIDE the active camera frustum (behind UI overlay!)".
- **C3 FIXED** — Pack 9 §1 soak command is now `--quit-after 300`, safe to
  paste.
- **C4 STILL WRONG** — Pack 7 untouched; "Godot 4.4+ ships built-in Jolt"
  still printed with no opt-in / no 4.6-default note. Keep attaching the
  Jolt opt-in correction to every Pack 7 citation (D12).
- **N1 (new, residual C2 caveat)** — the warmup snippet *code* is unchanged:
  it still does `mi.position = Vector3(0, 0, -2)` + `add_child(mi)` with no
  camera creation/verification. A builder copying the code verbatim onto a
  2D loading screen still warms nothing. Carried as a build requirement
  (D11 scope), not a new book error.
- **N2 (new, metadata regression)** — v1.1 dropped the Subject metadata
  v1.0 carried (Title + Author only now).

Decisions D11–D13: D11 adopt the v1.1 warmup wording for the D8 build,
keeping the camera-guarantee requirement (warm up under the 3D scene's
camera or a warmup SubViewport; assert a PSO compile happened). D12 keep
attaching the Jolt opt-in correction (D5 explicitly declining Jolt for
TacPlanShooter stands). D13 delta track, not a full re-audit.

Vault fit unchanged: Pack 3 + Pack 9 only.
