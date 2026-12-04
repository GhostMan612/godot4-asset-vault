# WO-001 — Onboard Forge: any-repo MCP asset forge

Status: SPEC ONLY — no code. Glenn is the only merge authority.
Repo: GhostMan612/godot4-asset-vault. Base: main `86e3c6e` (PR #2 merged 30 Nov 2026).
Author: Phoenix, from Glenn's brief 30 Nov 2026. First work order ever in this repo —
there is no prior WO convention here; numbering starts at 001, home is
`docs/blueprints/` mirroring the Toxic Creationz Studio convention.

Amended 4 Dec 2026: Godot 4 + Python API handbook rules folded in (see §2
corrections, G8–G10, Phase B). Sources:
`~/workspace/research_notes/godot4-master-handbook-notes.md` (359 lines),
`~/workspace/research_notes/python-api-master-handbook-notes.md` (477 lines).

## 1. Vision (Glenn's words, restated)

This repo is the in-house onboard forge for assets — not a folder of sprites.
While building an app in a separate repo, Glenn MCPs to the asset vault (and to
Toxic Creationz Studio) for the juice that makes the app: backgrounds, button-tap
/ click SFX, BGM, splash screens, icons, UI kits. One brief in, a whole pack out,
plus a Play Store-ready bundle at the end. Pipelines and chains wired, forge
does the work, the working repo stays clean.

## 2. What already exists (verified at main `86e3c6e`, code + docs, not run)

The forge is further along than a greenfield. Everything below was read in the
repo, not assumed.

- **MCP server** — `tools/audio_studio_mcp_server.py`: 20 tools, stdio (canonical)
  plus `--http --port 8790` JSON-RPC, `--self-test`. Drop-in client config at
  `mcp-config.example.json`. REST forge API at `studio_service/vault_rest_api.py`
  (`127.0.0.1:8787`). Server is rooted on `__file__`, works from any cwd.
  **Correction (4 Dec 2026, verified in code): this server is NOT FastMCP.**
  It is a hand-rolled dispatcher: `tools/audio_studio_tools.py` holds a `TOOLS`
  registry with an explicit `input_schema` per tool, and the server builds its
  listings from that registry (`call_tool` / `*_tool(arguments: dict)` wrappers).
  Docstrings + type hints are therefore NOT the tool schema — the registry is.
  The only FastMCP mention in the repo is in `studio_service/tcs_audio_bridge.py`,
  and it refers to the TCS side (`mcp/daw_mcp_server.py`), not the vault.
  Likewise the REST API is stdlib `http.server`, not FastAPI.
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
  **No zipalign step exists anywhere in the repo (verified 4 Dec 2026)** — see G8.
- **Forge output shapes today** — `forge_ui_kit` emits image assets, not a
  wired Theme; `Theme` + `StyleBoxFlat` emission exists only in
  `tools/bootstrap_vault.py` for the library, not the forge. `forge_audio_pack`
  emits bare WAVs; no `AudioStreamRandomizer` or named-bus wiring anywhere in
  `studio_service/` or `tools/` — see G9.
- **Packers + gates** — `tools/pack_*.py` (8-dir atlas, audio, CC0 themes,
  defect sheets, Pathfinder pack), `tools/build_all_assets.py`,
  `tools/build_theme_packs.py`, `tools/verify_assets.py`,
  `tools/sync_cc0_pbr_api.py`, `tools/sync_external_vault.py`,
  `tools/bootstrap_vault.py`. Library: 912 files, 5 themes
  (tactical_compound, moonbase_lab, industrial_warehouse, bank_vault,
  ancestral_crypt), verified-CC0 vendor packs, `manifest.json`,
  `ASSET_MANIFEST.json`, `PROVENANCE.md`, `THIRD_PARTY_LICENSES.md`.
  Godot addon dock at `addons/godot4_asset_vault/`.
- **No test suite.** There is no `tests/` directory at all — see G10.
- **Design rule (already in docs/FORGE_MCP.md)** — LLMs decide structure, palette,
  prompts, metadata. Deterministic code produces every byte. Same brief + seed +
  backend state ⇒ reproducible pack. `generated_bundles/` is gitignored; no
  generated ZIP is ever committed.
- **Local LLM** — Ollama `127.0.0.1:11450`, `qwen2.5:3b` (Glenn's standard port).
- **Architecture frame (Python API handbook, Pack 4)** — the forge is blueprint B,
  Local AI & MCP Tool Hub (`FastMCP`-shaped in the handbook; hand-rolled here —
  see the correction above).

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
- **G8. Play Store 16 KB rule unmet (handbook, Godot 4 Pack 2 §2.7).** Android 15+ /
  Google Play requires 16 KB ELF pages: Godot 4.4+ export templates +
  `zipalign -P 16`. The package maker has no zipalign step at all and no
  template-version check, so a forged bundle can fail store upload.
- **G9. Forge outputs are bare, not wired (handbook, Godot 4 Pack 1 §1.6, Pack 2
  §2.6, Pack 4 §4.1).** UI kits must ship as one `.tres` `Theme` +
  `StyleBoxFlat` panels + `NinePatchRect` frames — a single theme resource themes
  every Button/Panel/Slider in the consuming app, no per-node styling. SFX must
  ship as `AudioStreamRandomizer` (`random_pitch = 1.12`) wired to named buses
  (`SFX` / `Music` / `UI`) via `AudioServer` — the forge must emit the randomizer
  + bus wiring, not bare WAVs. Splashes use `TextureRect` +
  `KEEP_ASPECT_COVERED`; loading packages follow the Pack 1 §1.3 pattern
  (Autoload `SceneTransition` + `ResourceLoader.load_threaded_request()` with a
  live `ProgressBar` and `ColorRect` fade curtain).
- **G10. No test suite, and the handbook test pattern needs adapting (handbook,
  Python API Pack 3 §3.1).** There is no `tests/` directory. `TestClient` +
  `dependency_overrides` does not apply as written — the REST layer is stdlib
  `http.server` and the MCP server is a hand-rolled registry, not FastAPI/FastMCP.
  Tests must call `call_tool` / the `*_tool` functions directly with fakes, no
  live server and no live Ollama.

## 4. Scope of this WO (phases, in order)

- **Phase A — Prove it.** End-to-end consumer proof from a scratch repo (NOT a
  real app repo): attach over stdio using `mcp-config.example.json`,
  `forge_full_package` with a sample non-game brief, verify artifacts +
  manifest hashes + Play Store ZIP validate, record exactly what fell back.
- **Phase B — Harden the wiring.** Portable start + health gate (`forge_status`
  as the gate); `list_packs` / `search_packs` tools; pack version pinning in the
  manifest; fallback flag policy (consumer-visible: full / degraded / fallback).
  Handbook rules: template ≥ 4.4 check + `zipalign -P 16` step in the package
  maker (G8); `forge_ui_kit` emits one `Theme` `.tres` + `StyleBoxFlat` /
  `NinePatchRect` (G9); `forge_audio_pack` emits `AudioStreamRandomizer` `.tres`
  files wired to the named `SFX` / `Music` / `UI` buses (G9); splash/loading
  packages follow the `SceneTransition` pattern (G9); Pack 4 prompt-builder
  templates become the `forge_full_package` prompt skeleton; test suite per G10.
- **Phase C — TCS handshake.** Verify every TCS tool name + IPC method in the
  bridge against Toxic Creationz Studio main; fix mismatches in the bridge only
  (no TCS changes in this WO).
- **Phase D — Docs.** Consumer quickstart (attach in 5 minutes), brief-writing
  guide, "backends down" troubleshooting. Fold into `docs/FORGE_MCP.md`.
  Document the hand-rolled `TOOLS` registry as the schema source (docstrings are
  not the schema) and correct any FastMCP-shaped framing.

Out of scope: new art packs, new image backends, Godot addon changes, any change
to TacPlanShooter or its submodule pointer, any TCS-side change. A FastMCP
migration of the MCP server is explicitly NOT in this WO (see §8).

## 5. Files (exact)

Add:
- `tools/forge_consumer_proof.py` — Phase A proof script (scratch-repo attach,
  one `forge_full_package` call, hash + Play Store validation, fallback report).
- `tests/test_forge_tools.py` — Phase B/G10: `call_tool`-level tests with fakes,
  no live server, no live Ollama.
- `.github/workflows/forge-ci.yml` — Phase B/G6 gate: MCP `--self-test` + pipeline
  self-test + `tests/test_forge_tools.py` on push. (Push via normal git branch +
  PR — the API token here cannot create workflow trees; do not fight it.)

Change:
- `tools/audio_studio_mcp_server.py` — add `list_packs` / `search_packs`.
- `tools/audio_studio_tools.py` — `TOOLS` registry is the schema source;
  document per-tool `input_schema` ownership. No FastMCP migration in this WO.
- `studio_service/forge_pipeline.py` — pack version pinning, fallback flag in
  `forge_manifest.json`; `forge_audio_pack` emits `AudioStreamRandomizer` `.tres`
  wired to named buses.
- `studio_service/image_forge.py` — `forge_ui_kit` emits one `Theme` `.tres` +
  `StyleBoxFlat` / `NinePatchRect`; splash uses `TextureRect`
  `KEEP_ASPECT_COVERED`; loading package per the `SceneTransition` pattern.
- `studio_service/android_apk_bundle.py` — template ≥ 4.4 check + `zipalign -P 16`
  step (G8).
- `docs/FORGE_MCP.md` — Phase D quickstart + troubleshooting + registry-as-schema
  note + Pack 4 prompt-builder templates as the `forge_full_package` prompt
  skeleton.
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
- Forge outputs are wired resources, not bare files: UI kits as one `Theme`
  `.tres`, SFX as `AudioStreamRandomizer` on named buses.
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
re-forges identically; the package maker refuses templates < 4.4 and runs
`zipalign -P 16`; a forged UI kit is a single `Theme` `.tres` that themes a test
app with no per-node styling; forged SFX ship as `.tres` randomizers on the named
buses; the test suite passes with no live server and no live Ollama.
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
- FastMCP migration of the MCP server is a follow-up WO if wanted, not part of
  this one — the hand-rolled `TOOLS` registry stays unless you say otherwise.
