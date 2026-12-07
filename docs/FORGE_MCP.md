# Autonomous Asset Forge — MCP setup

`godot4-asset-vault` is not just a folder of sprites. It is a **standalone asset
forge daemon** that any repo can attach to over MCP. The consuming repo never
generates assets in its own working tree: the forge decides what to make with a
local LLM, produces the pixels/audio/bundles, writes them to vault-owned output
directories, and returns Godot-ready paths plus SHA-256 manifests.

```
any repo / agent
      |  MCP (stdio or HTTP JSON-RPC)
      v
godot4-asset-vault forge
      |-- Ollama 127.0.0.1:11450  -> plan, palette, prompts, SVG emblem
      |-- image backends          -> comfyui | api | diffusers | procedural
      |-- Toxic Creationz Studio  -> DAW IPC 9450 / MCP / REST -> NumPy LUFS fallback
      |-- deterministic packers   -> chroma key, atlas, normal/spec, SpriteFrames, WAV
      v
generated_bundles/  (gitignored, under the vault checkout)
```

## 1. Attach from any repo (stdio — canonical MCP)

Add this to your MCP client config (Claude Desktop, OpenCode, Cursor, etc.):

```json
{
  "mcpServers": {
    "asset-forge": {
      "command": "python",
      "args": ["/path/to/godot4-asset-vault/tools/audio_studio_mcp_server.py"],
      "env": {
        "LOCAL_LLM_URL": "http://127.0.0.1:11450",
        "LOCAL_LLM_MODEL": "qwen3.5:4b"
      }
    }
  }
}
```

A copy is checked in at `mcp-config.example.json`. The server is rooted on
`__file__`, not on the caller's cwd, so it works from any directory.

Verify:

```bash
python tools/audio_studio_mcp_server.py --self-test
```

Optional HTTP JSON-RPC endpoint for services that cannot spawn stdio:

```bash
python tools/audio_studio_mcp_server.py --http --port 8790
# GET  /health  -> status
# GET  /tools   -> tool listing
# POST /mcp     -> JSON-RPC 2.0 (initialize, ping, tools/list, tools/call)
```

Note (m24): `POST /mcp` is a single-shot request/response — one JSON-RPC
message in, one JSON-RPC message out. It is **not** MCP streamable HTTP:
there is no SSE stream and no session, so a spec-compliant
streamable-HTTP client will not interoperate with it; use the stdio
transport for that. Request bodies are capped at 1 MiB (413 over the
cap, m22), like the REST API below.

Auth (R7): the `--http` endpoint is authenticated with the same shape
as the REST API — send `X-Vault-API-Key: <key>` or
`Authorization: Bearer <key>`; `/health` stays open, `/tools` and
`POST /mcp` return 401 without a valid key. With `VAULT_API_KEY` set
that key is used. With no key set the server mints a random
per-session token at startup, prints it once to stderr, and writes
it to a 0600 file at `generated_bundles/.mcp_http_token`, so `--http`
is never unauthenticated by default; restart the server for a fresh
token. Never bind a non-localhost address without a key — the server
prints a warning (the endpoint is then guarded only by the ephemeral
per-session token). Accepted connections carry a 30 s socket timeout,
so an idle peer is dropped instead of holding a server thread. There
is no Origin/Host allow-list on this endpoint (tracked separately as
B1, pending decision D18).

The REST forge API is also available on `127.0.0.1:8787`
(`python studio_service/vault_rest_api.py`). Host and port come from
`VAULT_API_HOST` / `VAULT_API_PORT` (CLI `--host` / `--port` override).
Bodies are capped at 1 MiB (413 over the cap); bad input returns 422.
Opt-in auth: set `VAULT_API_KEY` and every `/api/v1/*` call must send
`X-Vault-API-Key: <key>` or `Authorization: Bearer <key>` (401 without
it); `/health` stays open. Never bind a non-localhost address without
a key — the server prints a warning and the forge would be an
unauthenticated arbitrary-write endpoint on the LAN.

## 2. Tool catalog (20 tools)

### Forge — the autonomous pipeline
| Tool | What it does |
| --- | --- |
| `forge_status` | Config, live Ollama/TCS/ComfyUI status, available image backends |
| `forge_plan` | Brief -> LLM asset plan (palette, sprites, backgrounds, splash, UI) |
| `forge_sprite_package` | Brief -> chroma-key sheet, atlas, normal/spec maps, SpriteFrames `.tres` |
| `forge_backgrounds` | Themed backgrounds / feature graphic at exact Play-Store sizes |
| `forge_splash_screens` | Splash screens, Android 12 mask, launcher icon, social preview |
| `forge_ui_kit` | 4-state buttons, panels, icons |
| `forge_audio_pack` | SFX/BGM via TCS with `-16 LUFS` NumPy fallback |
| `forge_full_package` | **One call:** plan + all of the above + Play Store listing-assets ZIP + SHA-256 manifest |
| `tcs_probe` | Probe DAW IPC, REST and MCP; list expected TCS tool names |

### Studio — individual primitives
`list_backends`, `generate_cue_sheet`, `synthesize_sfx`, `master_audio`,
`tts_synthesize`, `pack_cues`, `generate_sheet_image`,
`generate_android_apk_package`, `generate_background_asset`,
`synthesize_ui_sfx`, `synthesize_bgm_loop`.

## 3. One-call example

Call `forge_full_package` with:

```json
{
  "brief": "gothic archive investigation tactics game",
  "app_name": "Sovereign Archive",
  "package_id": "com.sovereign.archive",
  "genre": "gothic tactical",
  "backend": "auto",
  "seed": 1337
}
```

Result highlights:

```json
{
  "status": "ok",
  "version": "0.1.0",
  "license": "MIT AND CC0-1.0",
  "play_store": { "play_store_compliant": false, "file_count": 48 },
  "sprite_count": 3,
  "audio_engines": ["numpy_lufs_synth"],
  "artifact_count": 90,
  "zip_path": "generated_bundles/sovereign_archive_forge_pack.zip",
  "zip_sha256": "...",
  "sha256sums_path": "generated_bundles/sovereign_archive_forge_pack/SHA256SUMS.txt",
  "version_txt_path": "generated_bundles/sovereign_archive_forge_pack/VERSION.txt"
}
```

> **What the Play Store bundle is (and is not).** The `android/` ZIP holds
> store-listing assets only — the 512 px app icon, the 1024×500 feature
> graphic, and phone/tablet screenshots at the sizes enforced by
> `validate_play_store_specs` — plus a `bundle_manifest.json`. It is **not**
> a submittable Play Store package: it contains no AAB, no zipalign
> verification, no `AndroidManifest.xml`, and no release signing, so
> `play_store_compliant` is `false` and `play_store_compliance.reasons`
> names each missing item. A real Android export (AAB, zipalign `-P 16`,
> manifest, signing) is future work. Note the tablet screenshots are
> enforced at 1200×1920 / 1600×2560 (5:8), which does not match current
> Play guidance (16:9/9:16, 1080–7680 px) — that mismatch is listed as a
> noncompliance reason and the enforced sizes are unchanged here.

Output layout (`generated_bundles/<slug>_forge_pack/`):

```
forge_manifest.json        # full artifact list + hashes + provenance
SHA256SUMS.txt             # standard two-column checksums (sha256sum -c), incl. the ZIP
VERSION.txt                # vault version (pyproject) + HEAD SHA
sprites/<name>/            # raw/, sprites/ (+ frames/), resources/*.tres
backgrounds/               # phone/tablet/feature images + manifest
splash/                    # splash screens, mask, icon, social preview
ui/                        # buttons, panels, icons + manifest
audio/                     # sfx/, bgm/, pack_manifest.json
android/                   # Play Store listing-assets ZIP (not submittable — no AAB/signing)
```

Pass `output_root` to choose where the artifacts land, but it must stay
under the vault root: relative paths are resolved inside the vault, an
absolute path is honoured only when it already lives under the vault root,
and anything else — an absolute path outside the vault, a `..` escape, or
a symlink pointing outside it — raises `ValueError` (`resolve_output` in
`studio_service/image_forge.py` → `sandboxed_output` / `sandboxed_path`
in `studio_service/path_sandbox.py`). Omit it (or pass an empty value) for
the default `generated_bundles/<pack>/`. There is no way to stage artifacts
outside the vault via `output_root`.

## 4. Image backend chain

`backend: "auto"` selects the first available:

1. **ComfyUI** — `COMFYUI_URL` (default `http://127.0.0.1:8188`),
   `COMFYUI_CHECKPOINT`. Uses the existing SDXL workflow.
2. **API** — `IMAGE_API_URL` + `IMAGE_API_KEY` (or `OPENAI_API_KEY`),
   optional `IMAGE_API_MODEL`. OpenAI-compatible `/images/generations`;
   accepts `b64_json` or `url` responses.
3. **Diffusers** — `LOCAL_DIFFUSERS_MODEL` (default `stabilityai/sdxl-turbo`),
   requires `torch` + `diffusers` in the active Python. The model is
   pinned to a specific commit, not a floating branch/tag: every
   `from_pretrained` call passes `revision=<pinned SHA>` (default
   `71153311d3dbb46851df1931d3ca6e939de83304`, the `sdxl-turbo` main
   head live-verified 2026-12-06). Override with
   `LOCAL_DIFFUSERS_REVISION`, or a `model@revision` form of
   `LOCAL_DIFFUSERS_MODEL` (the env var wins over the `@` suffix).
   The image meta records `model_id`, `model_revision`, and
   `weight_digest` (`sha256:<hex>` over the cached weight files, or
   `unavailable` when the pinned snapshot is not in the local HF
   cache); pack manifests carry the same triple as `image_model`.
4. **Procedural** — always available. Deterministic gradient + geometric motif,
   with magenta chroma-key background for sprites.

Any backend error degrades to procedural and the manifest records the reason.
LLM calls (planning, palette, emblem SVG) time out at 60 s for CPU inference.

## 5. Toxic Creationz Studio audio

The bridge uses the **real TCS tool names and argument shapes**. Every row
below is a path the forge actually calls (M24) — no aspirational rows:

| Purpose | TCS MCP tool | DAW IPC method |
| --- | --- | --- |
| Game SFX batch (incl. all UI kinds) | `forge_game_sfx_batch` | `game.forge_sfx_batch` |
| BGM arrangement + seamless loop | `generate_bgm_arrangement` | `bgm.generate`, then `audio.export_seamless_loop` |
| Godot audio pack | `export_godot_audio_pack` | `game.export_godot_pack` |

TCS exposes additional tools the forge does **not** call — `forge_ui_sound_bank`,
`export_seamless_game_loop`, `export_adaptive_bgm_stems`, `generate_ai_audio_stem`.
The bridge can address them by category over MCP (`request_tcs_audio` accepts
the `ui`/`loop`/`adaptive`/`stem` categories), but the forge's synth functions
only ever request `sfx` and `bgm`: UI kinds go through `forge_game_sfx_batch`,
and BGM looping goes through the `bgm.generate` + `audio.export_seamless_loop`
path above. Two claims the old table made are false and are removed here: there
is no `sfx.render_ui_bank` IPC method anywhere, and there is no out-of-process
worker for AI stems in this repo — that was unverified.

Transport order: **direct DAW IPC (`127.0.0.1:9450`) -> MCP HTTP -> MCP stdio ->
REST -> NumPy LUFS fallback**. The direct IPC path needs no `fastmcp` install —
it speaks the DAW's newline-delimited JSON-RPC itself. Override with
`TCS_DAW_HOST`, `TCS_DAW_PORT`, `TCS_MCP_URL`, `TCS_MCP_CMD`, `TCS_MCP_TOOL`,
`TCS_RENDER_ENDPOINT`.

When the DAW is closed, every audio request cleanly falls back to deterministic
`-16 LUFS` synthesis, so the forge never fails on a missing service.

## 6. Environment reference

| Variable | Default | Purpose |
| --- | --- | --- |
| `LOCAL_LLM_URL` | `http://127.0.0.1:11450` | Ollama endpoint |
| `LOCAL_LLM_MODEL` | `qwen3.5:4b` | installed local model |
| `COMFYUI_URL` / `COMFYUI_CHECKPOINT` | `...:8188` / SDXL | diffusion backend |
| `IMAGE_API_URL` / `IMAGE_API_KEY` / `IMAGE_API_MODEL` | unset | cloud image API |
| `LOCAL_DIFFUSERS_MODEL` | `stabilityai/sdxl-turbo` | local diffusion (accepts a `model@revision` form) |
| `LOCAL_DIFFUSERS_REVISION` | `71153311d3dbb46851df1931d3ca6e939de83304` (pinned `sdxl-turbo` commit) | Diffusers revision pin; wins over the `@revision` suffix |
| `TCS_REPO_DIR` | unset on Linux/macOS; `C:\Toxic Creationz Studio` on Windows | TCS repo for MCP stdio |
| `TCS_API_URL` | `http://127.0.0.1:8000` | TCS REST |
| `TCS_DAW_HOST` / `TCS_DAW_PORT` | `127.0.0.1` / `9450` | DAW IPC |
| `VAULT_API_HOST` / `VAULT_API_PORT` | `127.0.0.1` / `8787` | REST forge |
| `VAULT_API_KEY` | unset (per-session token for MCP `--http`; no auth for REST) | REST + MCP `--http` API key (401 without it) |
| `VAULT_ROOT` | unset (repo checkout) | Vault root override (W3): re-roots `ROOT` in every forge module, so a frozen service reads/writes under this dir instead of the bundle dir |
| `VAULT_OUTPUT_DIR` | unset (`<vault>/generated_bundles`) | Default output base override (W3): default forge outputs land here instead of `<vault>/generated_bundles`; wins over `VAULT_ROOT` for outputs |

**Platform defaults (G2).** The path setting above (`TCS_REPO_DIR`) keeps
its Windows default on Windows only; on Linux/macOS it defaults to unset.
An unset or missing path is not silent: `python
studio_service/foundry_config.py --check` prints a `warnings` list (also
surfaced by `forge_status`, with no paths — the strings name the field,
not the directory), and `forge_status` reports each path only as a
`*_exists` boolean.

> **Removed in P42:** `OLLAMA_MODELS` and `VENV_HUB_DIR` were deleted —
> nothing in the forge ever loaded a model or a venv from them (Ollama
> serves models over HTTP; the forge runs in its own venv). Setting them
> has no effect.

## 7. Design rule

LLMs decide **structure, palette, prompts and metadata**. Deterministic code
produces **every byte** of the shipped assets. Same brief + seed + backend
state => reproducible pack. `generated_bundles/` is gitignored; no generated
ZIP is ever committed.

## 8. Frozen (`--onedir`) builds — Windows (W3)

The forge services ship as PyInstaller `--onedir` executables once D9
(ship the `--onedir` bundle?) is decided. The spec is built already;
shipping — the Windows build job, signing, distribution — is gated on
D9 and is explicitly out of scope for W3.

### Build

```powershell
pyinstaller --noconfirm forge-services.spec
```

This produces `dist/forge-services/` with both executables sharing one
bundle directory:

- `audio_studio_mcp_server.exe` — MCP stdio + HTTP JSON-RPC server
- `vault_rest_api.exe` — REST API

`--noconfirm` is a command-line flag (no spec-file equivalent);
`--onedir` is the spec's `COLLECT` step; console mode is
`console=True` on both `EXE` entries. The spec bundles the runtime-read
repo files (`packs.json`, `pyproject.toml`, `THIRD_PARTY_LICENSES.md`,
`audio/cue_sheet.json`) and the `numpy` / `Pillow` hidden imports, plus
`pack_audio_assets` as a hidden import (see below).

### Frozen layout

Under `--onedir`, `__file__` resolves inside the bundle dir, so the
`__file__`-relative `ROOT` every forge module computes points at the
bundle dir. Two consequences, both fixed in code (W3):

1. **`pack_cues` runs in-process.** It used to re-invoke
   `[sys.executable, ROOT/"tools/pack_audio_assets.py"]` via subprocess;
   under a frozen build `sys.executable` is the frozen exe, not a
   Python interpreter, and the packer source file does not exist in the
   bundle. `pack_cues` now calls `pack_audio_assets.main(argv)`
   in-process with stdout/stderr captured, and the packer is bundled
   as a hidden import — no subprocess spawn, same return envelope.
   (One behaviour change: the old 120 s subprocess timeout is gone;
   a hung pack now hangs the MCP call, as it did before the timeout
   was added. Packs are bounded work — one WAV render per cue, 32 cues
   max per sheet.)
2. **Default outputs do not land next to the exe.** Set
   `VAULT_OUTPUT_DIR` (e.g. `%LOCALAPPDATA%\GodotAssetVault`) or
   `VAULT_ROOT` before launching either exe; `ROOT` honours
   `VAULT_ROOT`, and the default output base (`generated_bundles/`)
   honours `VAULT_OUTPUT_DIR` first, then `VAULT_ROOT`. Without either
   variable the frozen services behave exactly like source runs, with
   outputs under the bundle dir. Source-run behaviour is unchanged:
   both variables are unset by default. There is no `sys._MEIPASS` /
   `sys.frozen` handling anywhere — the env override is the mechanism,
   not frozen detection.

### Frozen smoke test (Windows only — cannot run on this Linux VM)

```powershell
$env:VAULT_OUTPUT_DIR = "$env:LOCALAPPDATA\GodotAssetVault"
.\dist\forge-services\audio_studio_mcp_server.exe --self-test
.\dist\forge-services\vault_rest_api.exe --self-test
```

Each exe must pass its `--self-test`; `pack_cues` must work from the
frozen MCP server; and with `VAULT_OUTPUT_DIR` set, forge outputs must
land there, not in `dist\forge-services\`.
