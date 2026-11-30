# WO-001 — Onboard Forge: any-repo MCP asset forge

Status: SPEC ONLY — no code. Glenn is the only merge authority.
Repo: GhostMan612/godot4-asset-vault. Base: main `86e3c6e` (PR #2 merged 30 Nov 2026).
Author: Phoenix, from Glenn's brief 30 Nov 2026. First work order ever in this repo —
there is no prior WO convention here; numbering starts at 001, home is
`docs/blueprints/` mirroring the Toxic Creationz Studio convention.

## 1. Vision (Glenn's words, restated)

This repo is the in-house onboard forge for assets — not a folder of sprites.
While building an app in a separate repo, Glenn MCPs to the asset vault (and to
Toxic Creationz Studio) for the juice that makes the app: backgrounds, button-tap
/ click SFX, BGM, splash screens, icons, UI kits. One brief in, a whole pack out,
plus a Play Store-ready bundle at the end. Pipelines and chains wired, forge
does the work, the working repo stays clean.

## 2. What already exists (verified at main `bad5ad88`, code + docs, not run)

The forge is further along than a greenfield. Everything below was read in the
repo, not assumed.

- **MCP server** — `tools/audio_studio_mcp_server.py`: 20 tools, stdio (canonical)
  plus `--http --port 8790` JSON-RPC, `--self-test`. Drop-in client config at
  `mcp-config.example.json`. REST forge API at `studio_service/vault_rest_api.py`
  (`127.0.0.1:8787`). Server is rooted on `__file__`, works from any cwd.
- **Forge tools** — `forge_status`, `forge_plan`, `forge_sprite_package`,
  `forge_backgrounds`, `forge_splash_screens`, `forge_ui_kit`, `forge_audio_pack`,
  `forge_full_package` (one call: plan + sprites + backgrounds + splash + UI +
  audio + Play Store ZIP + SHA-256 manifest), `tcs_probe`, plus studio primitives
  (`list_backends`, `generate_cue_sheet`, `synthesize_sfx`, `master_audio`,
  `tts_synthesize`, `pack_cues`, `generate_sheet_image`,
  `generate_android_apk_package`, `generate_background_asset`,
  `synthesize_ui_sfx`, `synthesize_bgm_loop`). Pipeline in
  `studio_service/forge_pipeline.py` (`forge_full_package`, `forge_plan`,
  `forge_status`, `run_self_test`).
- **Image chain** — `studio_service/image_forge.py`, `tools/local_image_backend.py`:
  ComfyUI (`:8188`, SDXL) → cloud image API → local Diffusers (sdxl-turbo) →
  procedural fallback. Any backend error degrades to procedural; the manifest
  records the reason. LLM calls time out at 60 s (CPU inference).
- **TCS audio bridge** — `studio_service/tcs_audio_bridge.py`: transport order
  DAW IPC (`127.0.0.1:9450`) → MCP HTTP → MCP stdio → REST → NumPy `-16 LUFS`
  synth fallback. Doc-claimed TCS tool names (`forge_game_sfx_batch`,
  `forge_ui_sound_bank`, `generate_bgm_arrangement`, `export_seamless_game_loop`,
  `export_adaptive_bgm_stems`, `export_godot_audio_pack`, `generate_ai_audio_stem`)
  — NOT yet verified against Toxic Creationz Studio main (see Phase C).
- **Play Store package maker** — `studio_service/android_apk_bundle.py`:
  512 icon, 1024×500 feature graphic, phone 1080×1920 / tablet7 1200×1920 /
  tablet10 1600×2560 screenshots, `validate_play_store_specs`,
  `generate_android_apk_package`, UI SFX synth, BGM loop, K-weighted LUFS norm.
- **Packers + gates** — `tools/pack_*.py` (8-dir atlas, audio, CC0 themes,
  defect sheets, Pathfinder pack), `tools/build_all_assets.py`,
  `tools/build_theme_packs.py`, `tools/verify_assets.py`,
  `tools/sync_cc0_pbr_api.py`, `tools/sync_external_vault.py`,
  `tools/bootstrap_vault.py`. Library: 912 files, 5 themes
  (tactical_compound, moonbase_lab, industrial_warehouse, bank_vault,
  ancestral_crypt), verified-CC0 vendor packs, `manifest.json`,
  `ASSET_MANIFEST.json`, `PROVENANCE.md`, `THIRD_PARTY_LICENSES.md`.
  Godot addon dock at `addons/godot4_asset_vault/`.
- **Design rule (already in docs/FORGE_MCP.md)** — LLMs decide structure, palette,
  prompts, metadata. Deterministic code produces every byte. Same brief + seed +
  backend state ⇒ reproducible pack. `generated_bundles/` is gitignored; no
  generated ZIP is ever committed.
- **Local LLM** — Ollama `127.0.0.1:11450`, `qwen2.5:3b` (Glenn's standard port).

## 3. Gaps — what "wired" still needs

- **G1. Never proven end-to-end on a real consumer.** No attach-from-another-repo
  run exists. Self-test only checks the server itself.
- **G2. Windows/laptop-bound paths.** `C:\godot4-asset-vault`, `D:\ollama\models`,
  `C:\venv-hub` are baked into the example config and docs. No portable
  start/health script; nothing here runs on this Linux VM (no Ollama, ComfyUI,
  or TCS here).
- **G3. No pack catalog or pinning.** A consumer can forge by brief + seed, but
  cannot list/search existing packs or pin "give me pack X v1.2 again". No
  `list_packs` / `search_packs` tool; reproducibility is by seed, not by version.
- **G4. Silent fallback floor.** When ComfyUI/TCS are down the forge degrades to
  procedural art + synth SFX and records the reason in the manifest — but nothing
  flags it loudly to the consumer. Fallback quality is the floor, not the ceiling.
- **G5. TCS handshake unverified.** The bridge names TCS tools and IPC methods;
  nobody has checked each name against Toxic Creationz Studio main.
- **G6. No CI gate for the forge itself.** The repo's only workflow is
  `.github/workflows/generate-assets.yml` (asset generation). No test gate runs
  the MCP server self-test or the pipeline on push.
- **G7. Library is game-flavored.** The pre-made packs are TacPlan / Sovereign
  Nodes / Pathfinder game art. General-app juice (non-game Android backgrounds,
  tap-SFX sets) has no curated starter packs — it is forge-on-demand only.

## 4. Scope of this WO (phases, in order)

- **Phase A — Prove it.** End-to-end consumer proof from a scratch repo (NOT a
  real app repo): attach over stdio using `mcp-config.example.json`,
  `forge_full_package` with a sample non-game brief, verify artifacts +
  manifest hashes + Play Store ZIP validate, record exactly what fell back.
- **Phase B — Harden the wiring.** Portable start + health gate (`forge_status`
  as the gate); `list_packs` / `search_packs` tools; pack version pinning in the
  manifest; fallback flag policy (consumer-visible: full / degraded / fallback).
- **Phase C — TCS handshake.** Verify every TCS tool name + IPC method in the
  bridge against Toxic Creationz Studio main; fix mismatches in the bridge only
  (no TCS changes in this WO).
- **Phase D — Docs.** Consumer quickstart (attach in 5 minutes), brief-writing
  guide, "backends down" troubleshooting. Fold into `docs/FORGE_MCP.md`.

Out of scope: new art packs, new image backends, Godot addon changes, any change
to TacPlanShooter or its submodule pointer, any TCS-side change.

## 5. Files (exact)

Add:
- `tools/forge_consumer_proof.py` — Phase A proof script (scratch-repo attach,
  one `forge_full_package` call, hash + Play Store validation, fallback report).
- `.github/workflows/forge-ci.yml` — Phase B/G6 gate: MCP `--self-test` + pipeline
  self-test on push. (Push via normal git branch + PR — the API token here
  cannot create workflow trees; do not fight it.)

Change:
- `tools/audio_studio_mcp_server.py` — add `list_packs` / `search_packs`.
- `studio_service/forge_pipeline.py` — pack version pinning, fallback flag in
  `forge_manifest.json`.
- `docs/FORGE_MCP.md` — Phase D quickstart + troubleshooting.
- `mcp-config.example.json` — portable paths (env-overridable, no hard `C:\`).

No change: `generated_bundles/` stays gitignored; library packs untouched.

## 6. Locked invariants

- Consumer repos never receive generated files in their own tree; outputs stay
  vault-owned under `generated_bundles/`.
- LLM plans, deterministic code produces bytes; same brief + seed + backend
  state ⇒ same pack.
- Never hard-fail on a missing service; degrade and record the reason.
- Library packs: verified CC0 sources only, provenance recorded. Generated art
  records the backend used.
- No secrets in the repo; API keys via env vars only.
- Glenn is the only merge authority. Nothing merges without his word.

## 7. Verification (acceptance criteria)

Phase A done when, from a scratch directory on Glenn's laptop:
- `python tools/audio_studio_mcp_server.py --self-test` passes.
- `forge_full_package` with a sample brief returns `status: ok`, artifacts on
  disk match `forge_manifest.json` SHA-256s, `validate_play_store_specs` passes,
  and the report names every fallback that fired (or "none").
Phase B done when `forge_status` gates a missing backend as degraded (not ok),
`list_packs` / `search_packs` answer from the manifest, and a pinned pack
re-forges identically.
Phase C done when every TCS name in §2 maps to a real tool/method on TCS main,
or the mismatch is fixed in the bridge and re-verified.
Phase D done when a fresh consumer can attach and forge using only
`docs/FORGE_MCP.md`, with no other help.

## 8. Open decisions for Glenn

- WO-001 / `docs/blueprints/` — this repo had no WO convention; number and home
  are my pick, overrule freely.
- Phase A uses a scratch repo, not a real app — say the word if you want the
  first real consumer to be a named app instead.
- Pack versioning shape (manifest `pack_version` + git tags like `pack/<slug>-vN`)
  is a proposal inside Phase B, not a decision.
