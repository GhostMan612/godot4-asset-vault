# Audio Studio Tool Surface

The vault exposes its audio pipeline as plain Python callables with JSON
Schemas, plus a stdio MCP server. Deterministic DSP works offline; generative
tools connect to local backends when available.

## Deterministic tools (no backend needed)

| Tool | Purpose |
|---|---|
| `list_backends` | Report ffmpeg / sox / piper / Ollama availability |
| `synthesize_sfx` | Seeded procedural WAVs: `noise_burst`, `sweep`, `impact`, `hum` |
| `master_audio` | Optional K-weighted LUFS targeting, peak ceiling, soft limiting, fades |
| `pack_cues` | Run `tools/pack_audio_assets.py` on a cue sheet |

## AI-assisted tools

| Tool | Backend |
|---|---|
| `generate_cue_sheet` | Ollama `/api/generate`; deterministic fallback when unreachable |
| `tts_synthesize` | `piper` on PATH, or a command set in `TTS_COMMAND` |
| `generate_sheet_image` | Forge image chain: ComfyUI → API → Diffusers → procedural fallback (works with nothing configured) |

## Ollama

`OLLAMA_HOST` is normalized automatically, with or without a scheme. Example:

```
OLLAMA_HOST=http://127.0.0.1:11450
```

The default model is `qwen3.5:4b`. CPU inference needs a generous timeout
(180 s in the tool). LLM cue output is sanitized: bus aliases are mapped to
`SFX`/`VOX`/`Music`/`Ambience`, peak is clamped to `-12..-1 dBFS`, fades to
`0..20 ms`, source filenames must exist, and IDs are slugified.

## MCP client configuration

```json
{
  "mcpServers": {
    "vault-audio": {
      "command": "python",
      "args": ["/path/to/godot4-asset-vault/tools/audio_studio_mcp_server.py"]
    }
  }
}
```

The server implements `initialize`, `tools/list`, `tools/call`, and `ping`
over newline-delimited JSON-RPC 2.0 on stdio. Verify locally with:

```
python tools/audio_studio_mcp_server.py --self-test
```

## Offline image generation

`tools/local_image_backend.py` generates chroma-keyed sprite sheets through
ComfyUI (stdlib HTTP) or lazy-imported Diffusers. It is exposed to MCP as
`generate_sheet_image`, which routes through the same backend chain as the
forge (`studio_service.image_forge.generate_image`): an explicit `backend`
argument wins, then the `IMAGE_BACKEND` env knob, then auto-detect
(ComfyUI → API → Diffusers → procedural). With nothing configured the tool
succeeds procedurally instead of refusing; a failed backend degrades to
procedural with the reason recorded in the result's `source` field. No
paid-API path is invoked unless `IMAGE_BACKEND=api` (or `backend: "api"`)
with `IMAGE_API_URL`/`IMAGE_API_KEY` set.

```
IMAGE_BACKEND=comfyui
COMFYUI_URL=http://127.0.0.1:8188
COMFYUI_CHECKPOINT=sd_xl_base_1.0.safetensors
# or
IMAGE_BACKEND=diffusers
LOCAL_DIFFUSERS_MODEL=stabilityai/sdxl-turbo
# The Diffusers model is pinned to commit 71153311d3dbb46851df1931d3ca6e939de83304
# (sdxl-turbo main head, live-verified 2026-12-06); override the pin with
# LOCAL_DIFFUSERS_REVISION or a model@revision form of LOCAL_DIFFUSERS_MODEL.
# Image meta records model_id + model_revision + weight_digest (sha256 over
# the cached weights, or "unavailable" when the snapshot is not cached).
```

Self-test: `python tools/local_image_backend.py --self-test`.

## Vault integration

`generate_cue_sheet` writes the cue sheet it builds (default
`<output_dir>/cue_sheet.json`, overridable via `cue_sheet_path`) and returns
that path as `cue_sheet_path`; `pack_cues` packs exactly the sheet passed
as `cue_sheet` — there is no default sheet, so the stale committed
`audio/cue_sheet.json` is never packed by the tool chain. Packed output
lands in the target game's `audio/packed/` folder with:

- normalized WAV clips
- `audio_bus_layout.tres` (Master / Music / SFX / UI / VOX / Ambience; bus/0 is Master)
- `audio_cue_registry.gd` with `has_cue()` and `stream_for()`
- `audio_manifest.json` with deterministic hashes

Raw stems and generated masters should stay out of Git; only deliverables and
the lightweight manifest are committed.

## Packed cue loudness (LUFS)

Each record in `audio_manifest.json` carries `lufs_before` and
`lufs_after`: BS.1770-4 integrated loudness in LUFS, measured with the
shared `studio_service/loudness.py` (`integrated_loudness`) on the
source audio and on the packed clip respectively. Digital silence has
no finite loudness and is recorded as `null`. No other manifest field
changes shape.

The values are anchored against the game SFX/VO target of **-16 LUFS**
(TCS handbook §7.3): a cue at -16 LUFS reads as on-target, not as an
unanchored number. The anchor is documentation only — the packer still
normalizes to the cue's peak target (`target_peak_db`, default
-1.5 dBFS) unless the cue opts in with `target_lufs_db`, in which case
the packed clip is then normalized to that LUFS target instead (shared
`apply_k_weighted_lufs_norm`, -1 dBFS peak ceiling, silence unchanged),
and the manifest record echoes the chosen `target_lufs_db`.
