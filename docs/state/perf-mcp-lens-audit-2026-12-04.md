# godot4-asset-vault — Performance Profiling / MCP Servers / FFmpeg 10-pack lens audit

**Baseline:** main `aacdbe0` (`chore(nits-sweep): fix or document the P45 minors`), local clone verified synced, clean, on `main`.
**Date:** 4–5 Dec 2026 (tracks ran 5 Dec 00:xx–04:17 UTC).
**Tracks:** 19 read-only tracks — PERF (Performance Profiling, 1,119-line notes), MCP (MCP Servers & Agent Orchestration, 1,099-line notes), FF (Media/FFmpeg/yt-dlp 10-pack, 1,343-line notes), TCS (Tracktion Engine / AI DAW, 1,235-line notes, added 5 Dec), WinPkg (Windows Desktop Packaging, 922-line notes, added 5 Dec), PYAPI (Python API 10-pack, 1,523-line notes, added 5 Dec), GITCI (Git / CI-CD 10-pack, 1,320-line notes, added 5 Dec), QA (Testing / QA 10-pack, 1,611-line notes, added 5 Dec), DOCKER (Docker / DevOps 10-pack, 1,215-line notes, added 5 Dec), LAI (Local AI 10-pack, 1,509-line notes, added 5 Dec), OSSLIC (OSS Licensing / Compliance / SBOM 10-pack, 358-line notes, added 5 Dec), MCPBRIDGES (MCP Tool Bridges / Multiagent 10-pack, 605-line notes, added 5 Dec), TSMCP (TypeScript MCP Servers / Zod Schemas 10-pack, 537-line notes, added 5 Dec), OSSLIC v1.1 (OSS Licensing / Compliance / SBOM v1.1 delta, 5 Dec), QA v1.1 (Testing / QA v1.1 delta, 5 Dec), GODPROF (Godot 4 Profiling / Mobile Frame Budgets 10-pack, 619-line notes, added 5 Dec), GODPROF v1.1 (Godot 4 Profiling v1.1 delta, 6 Dec), TSMCP v1.1 (TypeScript MCP Servers v1.1 delta, 6 Dec), QA v1.2 (Testing / QA v1.2 delta, 6 Dec). No file was modified, no branch checked out, no PR opened, no merge. All plans below are **draft plans only** — Glenn is sole merge authority; nothing is built until he decides.

**Verdict: NOT RECONCILED — 0 BLOCKER, 16 MAJOR, 50 MINOR.** 68 buildable implementation-PR plans (R1–R29 + T1–T2 + W1–W3 + A1–A2 + G1–G6 + Q1–Q8 + K1–K3 + L1–L2 + S1–S6 + B1–B3 + PF1–PF4) + 1 decision-grade item (R30) + 24 decisions (D1–D24). Nothing here re-audits the P01–P45 reconciliation (closed, 45 PRs merged, 227 tests OK, verifier PASS). The Dec 4 audit's FORGE_MCP.md claim-by-claim verification was not redone; only one new doc/code tension was found via the MCP lens (M7/minor m7).

**Headline numbers:** PNG encode is 64% of a procedural full forge (21.3 s of 33.35 s); the MCP stdio server is serial — a `ping` sent behind one slow tool is answered at t=180.48 s; `forge_status` takes 17.17 s against black-holing peers; a non-dict JSON-RPC line kills the stdio server outright (live repro, exit 1); the MCP `--http` endpoint has no auth at all; the MCP read paths bypass the M45 path jail (live repro); the vault's BS.1770 loudness still agrees with ffmpeg loudnorm to +0.06 LU.

## How the three tracks were reconciled

Coordinator spot-verified the headline claims against `aacdbe0` before writing this report (all confirmed): `PROTOCOL_VERSION = "2024-11-05"` and `EXPECTED_TOOL_COUNT = 20` (`tools/audio_studio_mcp_server.py:31,142`); unguarded `message.get("id")` in `handle_message` (`:55`) with `response = handle_message(message)` outside any try/except in `_serve_stdio`; read-path bypass at `tools/audio_studio_tools.py:226` (`source_dir`) and `:334` (`source`), with the write path sandboxed on the very next line (`:335`); pure-Python per-sample `_biquad` loop (`studio_service/loudness.py:91-104`); `ThreadingHTTPServer` on both servers (`studio_service/vault_rest_api.py:339`, `tools/audio_studio_mcp_server.py:315`); `master_audio` not REST-exposed (zero hits in `vault_rest_api.py`); `forge_full_package` at `studio_service/forge_pipeline.py:248`.

**Dedup decisions (one finding, not two):**
- **Read-path jail bypass** — MCP F4 and FF F1 are the same hole (`master_audio` `source_path`, live-repro'd by both tracks); FF F2 (`generate_cue_sheet` `source_dir`) is the same class with smaller impact. Merged into one finding (M4) and one plan (R6).
- **Severity resolved, not voted:** Track 3 rated the read-path bypass MAJOR, Track 2 rated it MINOR. Coordinator keeps **MAJOR**: a jail bypass on an MCP-exposed tool is the class M45 treated as MAJOR, and the fix is one line — with Track 2's bounded-impact analysis preserved as a caveat (not REST-exposed, stats-only response, no exfiltration, MCP-stdio/CLI only).
- **Async work, three layers, one dependency chain:** MCP F1 (malformed line crashes server) → PERF F2 (serial stdio blocks `ping` 180 s) → MCP F2 (no async jobs / progress / idempotency). They are distinct findings, but the fixes stack: R3 (harden) → R13 (worker threads) → R29 (jobs). R29 depends on R3 and R13.
- **Unbounded reads, three code paths, three plans:** PERF F6 (whole-file download/hash), FF F6 (ingested WAV cap), FF F7 (outbound HTTP reads) — same family, different code, kept separate.
- **Shared file `studio_service/loudness.py`:** PERF F4 (vectorize `_biquad`) and FF P-G (true-peak measurement) both modify it — sequence R15 first, then R26, or combine in one PR if Glenn prefers.
- **O1 (Track 2 observation) — RESOLVED:** the leaked `forge_pipeline_selftest_9cxfety1/` dir (mtime 5 Dec 04:09 UTC) is gone; `git status` is clean at `aacdbe0`. It was Track 1's self-test run, cleaned up at the end. Observation carried forward, not a finding: `TemporaryDirectory(prefix="forge_pipeline_selftest_", dir=ROOT)` leaks on kill — if a self-test process is killed mid-run the dir stays. Worth a test-hygiene note, not a ranked plan.

## Measured baselines (PERF track, this VM — 1.5 shared CPUs, noisy)

Medians where repeated; run-to-run variance up to ~2.4× observed, so every PERF acceptance criterion uses median-of-3. Do not quote these as stable numbers — they are the baselines the R2 harness exists to re-capture properly.

| Measurement | Result |
|---|---|
| `integrated_loudness`, 8 s / 44.1 kHz (352,800 samples) | median **0.536 s** (n=5: 0.489–0.568), 1.52 µs/sample |
| PNG save, 1080×1920 gradient+grain | level 6: median **2.61 s** (2,337,286 B); level 3: **0.40 s** (2,440,471 B); level 1: **0.48 s** (2,618,148 B) |
| `render_gradient_backdrop` | 1080×1920: 0.34 s, **+111.5 MB** peak RSS; 2560×2560: 1.81 s, **+300.6 MB** peak RSS |
| `forge_full_package` procedural (cProfile) | **33.35 s**; PNG encode 21.3 s (64%); `_biquad` 2.78 s; zlib 2.93 s; ZIP 29.71 MB, 76 artifacts |
| `forge_pipeline` self-test (plan+audio+full) | **106.93 s** single run (see variance note) |
| `generate_android_apk_package` | 16.81 s / 17.31 s, 47 files, 18.51 MB |
| `forge_plan` / `forge_audio_pack` (NumPy fallback) | 0.04 s / 0.95 s |
| `forge_status` | **0.036 s** (peers refusing) vs **17.17 s** (peers black-holing) |
| `verify_assets.py` | 6.21 s cold cache / **1.74 s** warm, PASS, failures=0 |
| MCP stdio: ping behind a slow call | answered at **t=180.48 s** (full 180 s Ollama timeout) |

**Variance note (Track 1, honest caveat):** the 106.93 s self-test vs the 33.35 s profiled `forge_full_package` is a real discrepancy, not an error — the self-test's forge stage is the same code path, and the loudness micro-measurements varied 2.4× run-to-run on this shared-CPU VM. Both numbers are reported as observed; the R2 harness exists precisely so future PRs judge against medians, not single runs. `bootstrap_vault.py` has **no baseline** — it writes into the repo tree, so it could not run under the read-only constraint; its baseline should be captured in CI (`.github/workflows/generate-assets.yml`).

---

## MAJOR findings (10)

### M1 — Non-object JSON-RPC line crashes the stdio server; no recovery (MCP F1; Packs 1/9)
`tools/audio_studio_mcp_server.py:292`: `response = handle_message(message)` sits outside any try/except in `_serve_stdio`, and `handle_message` (`:55`) does `request_id = message.get("id")` unguarded. **Live repro:** piping `[]` then a `ping` killed the process — `AttributeError: 'list' object has no attribute 'get'`, exit 1, the ping never answered. Same crash for a `"string"`/`42` line and for a truthy non-dict `params` (e.g. `params:[1]` → `params.get` raises). Tests cover only the overlong-line case (`tests/test_nits_sweep.py:315-330`); no test sends a JSON array/string/number line. → **R3**

### M2 — No async job pattern: every long tool blocks with no progress, cancellation, or idempotency (MCP F2; Pack 6 §6.2/§6.4)
Repo-wide grep for `job_id|start_job|get_job_status|report_progress|idempotency` across `tools/` + `studio_service/` returns **zero hits**. `forge_full_package` chains LLM planning + sprite/background/splash/UI generation (each ComfyUI/API/diffusers call up to 120–180 s) + TCS renders (40 s each) + ZIP — minutes under real backends — as one synchronous `tools/call`. `handle_message` returns `None` for `notifications/*` and never emits progress. A client timeout → blind retry → duplicate forge run. Latent under the procedural backend, live under ComfyUI/diffusers/TCS. The REST API is equally synchronous (no per-handler timeout). → **R29** (last; depends on R3 + R13)

### M3 — MCP `--http` endpoint has no auth and no non-localhost warning — unlike the REST API's own M21 fix (MCP F3; Pack 5 §5.5/§5.6)
`ForgeHTTPHandler` has no auth check at all, and `main()` takes `--host` (default `127.0.0.1`) with no validation or warning — contrast `studio_service/vault_rest_api.py:335-346`, which warns when binding non-localhost without `VAULT_API_KEY`. `python tools/audio_studio_mcp_server.py --http --host 0.0.0.0 --port 8790` silently exposes an unauthenticated arbitrary-write forge (all 20 tools). Default bind is loopback-safe; the gap is the missing guardrail + no auth knob at all. Secondary: no socket timeout, so a trickling client holds a `ThreadingHTTPServer` thread indefinitely. → **R7**

### M4 — `master_audio` / `generate_cue_sheet` read paths bypass the M45 path jail (merged MCP F4 + FF F1/F2; Pack 5 §5.2)
`tools/audio_studio_tools.py:334`:
```python
source = ROOT / str(arguments["source_path"])
```
while `:335` sandboxes `out_path` (`out_path = sandboxed_path(str(arguments["out_path"]), ROOT)`). `generate_cue_sheet` `:226` has the same shape (`source_dir = ROOT / str(arguments.get("source_dir", "tacplanshooter/audio/sfx"))`). The sibling packer jails the same class of value (`tools/pack_audio_assets.py:206-208`, `sandboxed_path(sheet["source_dir"], ROOT)` + `join_under` per cue). **Live repro (Track 2):** mastering `/home/hatch/workspace/scratch-outside-vault.wav` (outside ROOT) returned `{"status": "ok", "peak_db": -18.11, ...}`. The M45 sandbox docstring (`studio_service/path_sandbox.py`) says "every MCP/REST write path must apply" — reads were never covered, and this is the hole.
**Impact bounds, stated honestly (Track 2):** not REST-exposed (no `master_audio`/`call_tool` route in `vault_rest_api.py` — verified by coordinator grep); exposure is local MCP-stdio/CLI only; the JSON response leaks statistics, not raw bytes — but the full mastered audio *is* copied into the vault. The cue-sheet half is weaker still: only `*.wav` *names* are globbed (into the LLM prompt and the fallback cue list), no bytes are read, and the downstream packer jails the same value before any read (Track 2 verified live that absolute outside paths raise `ValueError` on `relative_to` and `Path.glob` returns `[]` for `..` paths) — but the code still doesn't jail it, and the outside filenames reach an LLM prompt. No test in `tests/test_path_sandbox.py` covers either read path; the only test touching `source_path` is the happy path (`tests/test_bs1770_loudness.py:132`, `"source_path": "in.wav"`). → **R6**

### M5 — PNG encode is 64% of a procedural full forge (default `compress_level=6`) (PERF F1; Pack 6)
cProfile: `PIL/Image.py:2348(save)` 21.40 s cumulative over 80 saves; `ImagingEncoder.encode` 21.21 s tottime, of 33.35 s total in `forge_full_package` (`studio_service/forge_pipeline.py:248`). Same pixels are re-encoded at multiple sizes: `studio_service/android_apk_bundle.py:829-832` — `title_rgba.convert("RGB").save(... phone_01_title.png)` then `.resize((1200, 1920), LANCZOS).save(... tablet7 ...)` then `.resize((1600, 2560), LANCZOS).save(... tablet10 ...)`; `menu_bg` saved twice (`:810`, `:830`). Measured alternative on the identical image: level 6 median 2.61 s → level 3 median 0.40 s (6.5× faster, +4.4% bytes), level 1 median 0.48 s (+12% bytes). → **R8** (after R2)

### M6 — MCP stdio server is serial: one slow tool blocks `ping` for the full 180 s Ollama timeout (PERF F2; Pack 6)
`tools/audio_studio_mcp_server.py:261` `_serve_stdio` — `while True: chunk = in_stream.readline(...)` … `:292 response = handle_message(message)` — synchronous `call_tool` on the reader thread; `tools/audio_studio_tools.py:197` `urlopen(req, timeout=180)`. **Measured live:** black-holed Ollama (`LOCAL_LLM_URL` → accept-never-reply listener), sent `generate_cue_sheet` (use_llm) then `ping` back-to-back — **both replies arrived at t=180.48 s**. Pack 6 decoder row, stdio edition. → **R13** (after R3)

### M7 — `forge_status` tail latency 17.17 s against black-holing peers, 7 sequential probes (PERF F3; Pack 9)
`studio_service/forge_pipeline.py:75` `forge_status` → `check_environment` (`studio_service/foundry_config.py:109`, 3× `_probe_http` at `timeout=2.0`) + `probe_tcs` (`studio_service/tcs_audio_bridge.py:558`, MCP `timeout=3`, DAW RPC `timeout=3`, REST `/health` `timeout=3`) + `_backend_available` (`studio_service/image_forge.py:185-200`, ComfyUI `system_stats` `timeout=2` at `:188`) — all sequential, no overall deadline. Measured: 17.17 s vs black-hole listeners on all four ports; 0.036 s when connections are refused. This is the unauthenticated `/api/v1/forge/status` liveness surface. → **R12**

### M8 — `_biquad` is a pure-Python per-sample loop: 1.52 µs/sample (PERF F4; Pack 6)
`studio_service/loudness.py:91-104`:
```python
for i in range(len(x)):
    xi = float(x[i])
    yi = b0 * xi + z1
```
called twice per clip by `apply_k_weighting` (`:107-113`), once per `integrated_loudness` (`:140`), once per LUFS `write_wav_mono` (`studio_service/image_utils.py:282-287`). Measured: 0.536 s median per 8 s clip; cProfile: 36 `_biquad` calls = 2.78 s tottime (8.3%) of the 33.35 s forge. Sub-point: `master_audio` (`tools/audio_studio_tools.py:363,378`) measures `integrated_loudness` twice per clip (before + after) although the applied gain is computed from the before value. **Decision needed: scipy is NOT a declared dep** (`requirements.txt`/`pyproject.toml` list only `numpy==1.26.4`, `Pillow==10.2.0`). → **R15** (needs D1)

### M9 — `render_gradient_backdrop` transient memory: +300 MB at max dims, stackable by the threaded server (PERF F5; Pack 4)
`studio_service/android_apk_bundle.py:353-376` — float32 H×W×3 temporaries (`y`, `x`, `img_arr`, `glow`, `grain`, plus intermediate products); `studio_service/path_sandbox.py:47-48` `MAX_IMAGE_DIMENSION = 2560`. Measured: 1080×1920 → +111.5 MB RSS; 2560×2560 → **+300.6 MB**, 1.81 s. Two concurrent `/api/v1/assets/background` calls at max dims on the threaded REST server transiently hold ~600 MB. → **R14**

### M10 — No performance harness exists anywhere (PERF F0; Pack 9)
`requirements.txt` + `pyproject.toml` list only numpy + Pillow; grep for `benchmark|timing|durations` across `.github/workflows/`, `tests/`, `pyproject.toml` → **zero hits**; py-spy/Scalene not installed; pytest itself is not installed on this VM (`python3 -m pytest` → `No module named pytest`), so the 227-test suite has **no local wall-time baseline** — CI only. → **R2** (P0, do first — every other PERF PR's acceptance criteria need it)

---

## MINOR findings (18)

### m1 — REST API key comparison is not constant-time (MCP F5; Pack 5 §5.6)
`studio_service/vault_rest_api.py:66`: `if header == self.api_key or auth == self.api_key:` — plain `==`, no `hmac.compare_digest` anywhere in the REST or MCP server. Opt-in key, localhost default, so low exploitability. → **R4**

### m2 — Schema gaps: missing enums, silent invented-value fallbacks, no actionable required-arg errors (MCP F6; Pack 4)
- `backend` has no enum on `forge_backgrounds` / `forge_splash_screens` / `forge_ui_kit` (`{"type": "string"}`), while `forge_sprite_package`, `forge_full_package`, `generate_sheet_image` have the 5-value enum. `synthesize_ui_sfx` `kind` has no enum though its description lists the six kinds; `synthesize_bgm_loop` `track_type` and `forge_audio_pack` `sfx_kinds`/`bgm_tracks` items likewise free strings.
- Unknown kinds fail **silently with status ok**: `studio_service/android_apk_bundle.py:421-436` — `dur = durations.get(kind, 0.15)` and the `else` branch synthesizes a generic triad chord for any invented kind; `forge_audio_pack` iterates caller-supplied kinds verbatim (`studio_service/forge_pipeline.py:175-183`).
- No `additionalProperties: false` anywhere; no server-side required/type validation — a missing arg surfaces as bare `KeyError: "'brief'"` with no hint naming the arg, tool, or valid values (Pack 4 §4.4). → **R17** (reject-vs-warn is D3)

### m3 — Unclamped numerics/collections reach backends (MCP F7; Pack 5 runaway-resource row)
`generate_sheet_image`'s `steps`/`cfg` pass through `generate_image` (`studio_service/image_forge.py:369-416`, via `:410`/`:416`) with **no clamp** — width/height are clamped (M36) but `steps=100000` goes straight to ComfyUI/diffusers (grep for any steps clamp: zero hits). `forge_audio_pack` has no length cap on `sfx_kinds`/`bgm_tracks`; each kind can cost a 40 s TCS attempt. → **R18**

### m4 — No response-size discipline at the MCP layer (MCP F8; Pack 4 §4.6 / Pack 8)
`forge_full_package` returns the full manifest including the ~90-entry `artifacts` array (`studio_service/forge_pipeline.py:350-355`) — ~138 B/entry ≈ 12.4 KB for that array alone, ~25 KB total with the Play Store compliance dict — with no `truncated` flag, no summary mode, no pagination. Only `pack_cues` caps its own output (20 KB, marked). Estimate from code shape, not a measured run. → **R24**

### m5 — Test gaps (MCP F9; Pack 9)
(a) No stdout-purity gate: importing the server writes 0 bytes today (measured live), but no test pins it — the book's §9.6 test doesn't exist. (b) No test drives a real stdio session end-to-end over pipes; `tests/test_self_test.py` drives `handle_message` in-process, `tests/test_nits_sweep.py:321` drives `_serve_stdio` via `StringIO` for the overlong-line case only. (c) No golden tool-selection eval (§9.4) for the 20 tools. Note: in-memory `ClientSession` testing (§9.2) is N/A as written — the hand-rolled server has no SDK server object; the equivalent is the `_serve_stdio` `StringIO` harness already in `test_nits_sweep.py`. → **R5** (a/b), **R23** (c)

### m6 — A method call without `id` gets a reply with `id: null` (JSON-RPC 2.0 violation) (MCP F10; Pack 1)
**Live repro:** `tools/list` sent with no `id` returned the full tools array with `"id": null`. JSON-RPC 2.0: a request without `id` is a notification and the server MUST NOT reply. (`initialize` ignoring the client's requested protocol version is compliant as written — the server states its version — so not a finding.) → **R3** (with M1)

### m7 — Docs: FORGE_MCP.md §3 overpromises `output_root` (MCP F11)
*"Pass `output_root` to redirect to an absolute staging directory if you want the artifacts copied elsewhere"* — but `resolve_output` (`studio_service/image_forge.py:76-83`) → `sandboxed_path` **raises** for absolute paths outside ROOT (verified live: `'/tmp/outside'` → `"Blocked path outside vault root …"`). Absolute staging must live under the vault root. → **R1**

### m8 — Whole-file reads on the download/hash path scale with bundle size (PERF F6; Pack 4)
`studio_service/vault_rest_api.py:83-84` `_send_file`: `raw = file_path.read_bytes()`; `studio_service/image_forge.py:85-86` `sha256_of`: `return hashlib.sha256(path.read_bytes()).hexdigest()`; `_collect_artifacts` (`studio_service/forge_pipeline.py:222`) hashes every file whole, then `zip_sha256` re-reads the ZIP. Measured scale: forge ZIP 29.71 MB (76 artifacts). → **R9**

### m9 — REST server: unbounded threads, no per-request ceiling; one forge call holds a handler thread 17–107 s (PERF F7; Pack 9)
`studio_service/vault_rest_api.py:339` `ThreadingHTTPServer((host, port), VaultAPIHandler)` — no thread cap, no request timeout; `do_POST` dispatches `forge_full_package` synchronously (`studio_service/forge_pipeline.py:248`). → **R16** (or won't-fix with reasoning — D6)

### m10 — `verify_assets.py` does ~8 full-tree `rglob` walks (PERF F8; Pack 9)
`tools/verify_assets.py:181,190,215,374,417,425,452,489` — one `self.root.rglob(...)` per file kind over the 302 MB tree. Measured: 6.21 s cold / 1.74 s warm, PASS. → **R10**

### m11 — ComfyUI poll loop: fixed 1.0 s sleep + fresh HTTP round-trip per poll (PERF F9; Pack 6)
`tools/local_image_backend.py:111-127` — `_http_json(..., timeout=30)` in a `while` loop with `time.sleep(1.0)` at `:127`. Adds up to 1 s latency per image. (No live ComfyUI here — the PR's first step is a local-stub measurement.) → **R28**

### m12 — `ZIP_DEFLATED` level 6 on already-compressed PNG/WAV: 2.93 s zlib in the forge profile (PERF F10; Pack 6)
`studio_service/forge_pipeline.py:345` `zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6)`; cProfile: `zlib.Compress.compress` 2.93 s tottime over 6,284 calls. → **R11** (may ride with R8)

### m13 — No true-peak measurement anywhere; no true-peak pin exists (FF F3; Pack 2/10)
`studio_service/loudness.py`: `_PEAK_CEILING_DB = -1.0` (sample peak); `tools/audio_studio_tools.py:373` default `target_peak_db=-1.5` (sample peak); cue sheets use `-1.5`/`-3.0` sample peak. Pack 2 demands true peak (-1.5 dBTP); Pack 10 says -1 dBTP — **the handbook contradicts itself here; flagging, not picking a side** (notes changelog item 10). The vault has neither: a master at -1.5 dB *sample* peak can exceed 0 dBTP after lossy encode (AAC/MP3 inter-sample overshoot ~+0.5–1 dB). Also note the vault's own two sample-peak ceilings (-1.0 in `loudness.py`, -1.5 in `master_audio`/cues) are inconsistent with each other, though neither is a defect on its own. (P38's BS.1770 itself verified, not re-audited; cross-check delta +0.06 LU carried.) → **R26** (needs D2)

### m14 — The packer normalizes by peak only; LUFS is never measured or recorded (FF F4; Pack 10 decoder row 12)
`tools/pack_audio_assets.py`: `process_cue()` normalizes to `target_peak_db` only, and the manifest record carries `"peak_db"` / `"rms_db"` / `"duration"` / `"sample_rate"` — zero occurrences of `lufs` in the entire file. `packs.json` (6 packs) and `ASSET_MANIFEST.json` carry no loudness fields either (`"lufs" in s` → False for both). The vault owns a real BS.1770 normalizer (`loudness.py`, used by `master_audio` and `write_wav_mono(target_lufs=...)`) but the actual ship path for game audio — the packer — doesn't use it. Consequence is exactly Pack 10 decoder row 12's symptom class ("volume jumps wildly across album/tracks"): per-cue loudness is unmeasured, so loudness consistency across packed cues is unverified and no downstream consumer can level by LUFS. → **R25**

### m15 — No atomic writes on any media output path (FF F5; Pack 9 §9.2 `.tmp` + `os.replace`)
`studio_service/image_utils.py:303-308` (`write_wav_mono`):
```python
path.parent.mkdir(parents=True, exist_ok=True)
with wave.open(str(path), "wb") as wf:
```
Direct write, no temp file, no `os.replace` — same shape everywhere else: `generate_cue_sheet` (`audio_studio_tools.py`, `sheet_path.write_text(...)`), packer manifest/bus-layout/registry (`pack_audio_assets.py`, three `write_text` calls), `image_forge.py` (`normalized.save(...)`, `output_path.write_bytes(raw)`), `sync_cc0_pbr_api.py:72` (`target.write_bytes(data)`). Concrete trigger: `tts_synthesize` has a 120 s timeout (`audio_studio_tools.py:432/440`) and piper writes *directly* to the sandboxed `out_path` — a timeout or kill leaves a partial WAV at the deliverable path, and a later `master_audio`/`pack_cues` call will happily read it. (Zero `os.replace` / `.tmp` in `tools/` + `studio_service/` by grep.) → **R20** (WAV slice), **R21** (manifest slice)

### m16 — No size/duration cap on `master_audio` input (FF F6; Pack 9 codec/zip-bomb row)
`tools/audio_studio_tools.py:60-66` (`_read_wav`) reads *all* frames into float32 NumPy; `master_audio` (`:333-390`) applies no file-size, duration, or sample-rate check before that. A multi-GB WAV OOMs the single-threaded MCP server. The repo already has the clamp shape for generated audio (`clamp_sfx_duration`, `clamp_bgm_duration` in `path_sandbox.py`; `android_apk_bundle.py:490` clamps BGM to 1–120 s) — it just isn't applied to *ingested* audio. No `max_filesize` (Pack 6 key) anywhere in the repo. → **R19**

### m17 — Unbounded HTTP response reads on the acquisition paths (FF F7; Pack 6)
- `tools/sync_cc0_pbr_api.py:51-58` (`fetch_bytes`): HTTPS-only check is present, but `return resp.read()` has no size cap. Hosts are fixed (ambientcg.com, api.polyhaven.com), so risk is a compromised/lying endpoint or an unexpectedly huge asset, not SSRF.
- `studio_service/image_forge.py:251,257`: `resp.read()` unbounded on both the `b64_json` and `url` branches of the image-API fetch (a base64 image response can be tens of MB).
- `studio_service/image_utils.py:219` (`http_json`): unbounded `resp.read()` (lowest risk — local Ollama/ComfyUI endpoints).
Contrast: the *inbound* side is capped (REST 1 MiB body cap, MCP stdio 1 MiB line cap, both P32/P45). The outbound-read side has no counterpart cap. → **R22**

### m18 — `verify_assets` WAV gate is format-only — no content QA (FF F8; Pack 8)
`tools/verify_assets.py:189-208` (`check_wavs`):
```python
if (channels, sampwidth, framerate) != (1, 2, 44100):
    self.fail("WAV_FORMAT", ...)
```
Parseable + mono/16-bit/44.1 kHz is the whole check. A silent WAV, a clipped-to-the-rails WAV, or a -40 LUFS whisper all pass the gate. This is the Pack 8 (spectrogram/waveform QA for incoming assets) finding in dependency-free form: no ffmpeg exists to call, but silence/clipping/DC/loudness are all computable in NumPy exactly like `loudness.py` already does. → **R27**

---

## Ranked implementation-PR plans (draft plans only, smallest first)

**R1 — Doc fix: `output_root` must live under the vault (m7).** Branch `docs/mcp-output-root-scope`. Scope: one paragraph in `docs/FORGE_MCP.md` §3. Files: `docs/FORGE_MCP.md`. Acceptance: wording matches `resolve_output` behavior (absolute outside ROOT → `ValueError`).

**R2 — Benchmark harness (M10). P0 — DO FIRST; every PERF PR's acceptance criteria need it.** Branch `perf/benchmark-harness`. Scope: add `pytest-benchmark` to test deps; benchmark tests for `integrated_loudness` (8 s clip), `render_gradient_backdrop` (1080×1920), PNG save (levels 6 vs 3), `forge_status` (refused peers), `forge_full_package` procedural; commit the baselines from this report; CI job with `--benchmark-save` + `--benchmark-compare-fail=mean:20%` (Pack 9 §9.2 — note the book's unreconciled threshold spread 15%/20%/20–25%: record the choice as 20% PR gate, 15% nightly-trend alert); k6 smoke script against a **test-port** REST instance (never 8787 — use an ephemeral/18787-style port; `/health` + `/forge/status` only, p(95)<150 ms on `/health`, since forge endpoints are minutes-long by design). Files: `tests/` (new benchmark file), `requirements.txt`/`pyproject.toml`, `.github/workflows/` (CI job — Glenn applies via browser, token-blocked from this VM). Acceptance: `pytest --benchmark-only` runs locally and in CI; k6 script passes against a test-port instance. **Consequence to flag:** `pytest-benchmark` pulls in pytest — the suite is unittest today, so R2 implicitly adopts pytest for benchmark tests. That is a test-runner decision, not just a new dep.

**R3 — Stdio protocol hardening (M1 + m6).** Branch `fix/mcp-stdio-malformed-input`. Scope: in `handle_message`/`_serve_stdio`, reject non-dict messages and non-dict `params` with JSON-RPC `-32600` (Invalid Request) instead of crashing; treat id-less method calls as notifications (no reply). Tests in `TestStdioLineCapNit` for `[]` / `"x"` / `42` lines, truthy non-dict params, id-less `tools/list`, then a following `ping` still answered. Files: `tools/audio_studio_mcp_server.py`, `tests/test_nits_sweep.py`. Acceptance: the M1 repro lines no longer kill the server; pytest green.

**R4 — Constant-time REST auth compare (m1).** Branch `fix/mcp-rest-constant-time-auth`. Scope: `hmac.compare_digest` in `_require_auth`, test asserting wrong-key → 401 and right-key → 200. Files: `studio_service/vault_rest_api.py`, `tests/test_rest_auth_bind.py`. Acceptance: behavior unchanged, compare is constant-time in code, tests green.

**R5 — Stdout-purity gate + real-pipes stdio session test (m5a/b).** Branch `test/mcp-stdout-purity-stdio-e2e`. Scope: `test_import_produces_zero_stdout` (subprocess import, assert `stdout == ""`) + spawn-server-over-pipes test driving initialize → tools/list → tools/call. Files: `tests/test_nits_sweep.py` (extend) or new `tests/test_mcp_stdio.py`. Acceptance: new tests pass; injecting a `print()` into the server fails the gate (demonstrate in PR). Note: pytest-only — no workflow-file change, so no token-scope block.

**R6 — Jail the MCP read paths (M4).** Branch `fix/mcp-read-path-jail`. Scope: route `master_audio` `source_path` (`audio_studio_tools.py:334`) and `generate_cue_sheet` `source_dir` (`:226`) through `sandboxed_path` (same call the write paths already use). Files: `tools/audio_studio_tools.py`, `tests/test_bs1770_loudness.py` (+ new `tests/test_mcp_path_jail.py` or extend the existing file). Acceptance: `master_audio({"source_path": "../outside.wav", ...})` and `generate_cue_sheet({"source_dir": "../../etc", ...})` raise `ValueError`; existing happy-path test still passes; `pytest` green. (Glenn's call — D7 — if any legitimate outside-vault cue dir exists; none is documented.)

**R7 — Auth + bind guard for the MCP `--http` endpoint (M3).** Branch `fix/mcp-http-auth-bind`. Scope: `ForgeHTTPHandler` honors `VAULT_API_KEY` (same `X-Vault-API-Key` / `Bearer` shape as REST, `/health` open) + warn on non-localhost bind without a key, mirroring M21; add a socket timeout. Files: `tools/audio_studio_mcp_server.py`, `tests/test_nits_sweep.py` (or new `tests/test_mcp_http_auth.py`), `docs/FORGE_MCP.md`. Acceptance: unauthenticated `POST /mcp` → 401 when a key is set; `--host 0.0.0.0` without a key warns; localhost default unchanged.

**R8 — PNG compress level (M5). Do second, after the harness.** Branch `perf/png-compress-level`. Scope: add a `PNG_COMPRESS_LEVEL = 3` constant, pass `compress_level=` at every `Image.save(..., format="PNG")` call site (android_apk_bundle, image_forge); keep pixel output identical. Files: `studio_service/android_apk_bundle.py`, `studio_service/image_forge.py`. Acceptance: median of 3 unprofiled `forge_full_package` runs down ≥35% vs the 33.35 s profiled baseline (re-baselined unprofiled in R2); total PNG bytes within +10%; decode-compare pixel-identical; 227 tests pass.

**R9 — Stream file I/O (m8).** Branch `perf/stream-file-io`. Scope: stream `_send_file` in 64 KB chunks; chunked `hashlib` in `sha256_of`. Files: `studio_service/vault_rest_api.py`, `studio_service/image_forge.py`. Acceptance: peak RSS delta while downloading the 29.71 MB ZIP ≤5 MB (vs ~30 MB now); all sha256 values unchanged; tests pass.

**R10 — Verify single walk (m10).** Branch `perf/verify-single-walk`. Scope: collect the file list once, dispatch by suffix. Files: `tools/verify_assets.py`. Acceptance: warm time ≤1.74 s baseline (no regression), identical PASS/failures=0 output.

**R11 — ZIP_STORED for already-compressed entries (m12). May ride with R8.** Branch `perf/zip-store-compressed`. Scope: try `ZIP_STORED` for `.png`/`.wav` entries, measure size/time tradeoff. Files: `studio_service/forge_pipeline.py`. Acceptance: forge ZIP wall time down with size growth <5%, or documented no-change with numbers.

**R12 — forge_status parallel probes (M7).** Branch `perf/forge-status-parallel-probes`. Scope: run the 7 probes concurrently (`ThreadPoolExecutor`), add an overall deadline (~4 s), keep per-probe timeouts. Files: `studio_service/forge_pipeline.py`, `studio_service/foundry_config.py`, `studio_service/tcs_audio_bridge.py`, `studio_service/image_forge.py`. Acceptance: same black-hole fixture → `forge_status` returns in <5 s; refused-peers case <0.5 s; response shape unchanged; REST `/api/v1/forge/status` p95 <5 s under the fixture.

**R13 — MCP stdio worker threads (M6). After R3.** Branch `perf/mcp-stdio-worker-threads`. Scope: dispatch `tools/call` to a bounded `ThreadPoolExecutor` (4 workers); answer `initialize`/`ping`/`tools/list` inline on the reader thread; responses keyed by `id` (JSON-RPC permits out-of-order). Files: `tools/audio_studio_mcp_server.py`, tests. Acceptance: same black-hole probe → `ping` answered in <1 s while the slow call is still running; slow call still completes at ~180 s with the correct result; `--self-test` passes.

**R14 — Gradient backdrop memory (M9).** Branch `perf/gradient-backdrop-memory`. Scope: in-place NumPy ops (`out=` args, single `img_arr`, grain added in place) or row-chunked rendering; no behavior change. Files: `studio_service/android_apk_bundle.py`. Acceptance: 2560×2560 peak RSS delta ≤120 MB (from 300.6 MB); same seed → pixel-identical output; time not worse than the 1.81 s baseline.

**R15 — Vectorize `_biquad` (M8). Needs D1 (scipy decision).** Branch `perf/vectorize-biquad`. Scope: first step is the harness baseline (this report's numbers + a benchmark test); replace the DF-II-transposed loop with `scipy.signal.lfilter`. If scipy is rejected, fallback scope is call-count reduction (drop the `lufs_after` re-measure in `master_audio`, deriving it from gain). Files: `studio_service/loudness.py`, `tools/audio_studio_tools.py`, `requirements.txt`/`pyproject.toml` (if scipy accepted), tests. Acceptance: `integrated_loudness` 8 s/44.1 kHz median ≤0.10 s (5×), OR ≥40% cut in `master_audio` loudness-pass time with LUFS values identical to ±0.01; BS.1770 cross-check vs ffmpeg loudnorm stays within the 4 Dec verified +0.06 LU delta. **Sequencing note:** R15 before R26 — both touch `loudness.py`.

**R16 — REST concurrency guard (m9). Or won't-fix with reasoning.** Branch `perf/rest-concurrency-guard`. Scope: bound concurrent forge jobs with a semaphore (e.g. 2) and answer excess with 503 + `Retry-After` (or record as won't-fix with reasoning). Files: `studio_service/vault_rest_api.py`. Acceptance: 4 concurrent `forge_full_package` calls → max 2 run, the rest get prompt 503s; single-call latency unchanged. (D6 — Glenn's call on the shape.)

**R17 — Schema hardening + actionable errors (m2).** Branch `fix/mcp-tool-schema-enums`. Scope: add `backend` enum to `forge_backgrounds`/`forge_splash_screens`/`forge_ui_kit`; `kind` enum to `synthesize_ui_sfx`; `track_type` enum to `synthesize_bgm_loop`; item enums (or validated rejection with valid-values error) for `forge_audio_pack` kinds/tracks; server-side required/type validation in `tools/call` returning `isError` messages that name the arg, tool, and valid values; unknown SFX kind → error instead of silent generic chord (reject-vs-warn is D3 — PR proposes reject). Files: `tools/audio_studio_tools.py`, `tools/audio_studio_mcp_server.py`, `tests/test_error_envelope.py`. Acceptance: `tools/list` shows the enums; unknown kind → `isError` with the valid list; missing required arg names the arg.

**R18 — Clamp `steps`/`cfg` and list lengths (m3).** Branch `fix/mcp-clamp-steps-kinds`. Scope: clamp `steps` (e.g. 1–150) and `cfg_guidance` (e.g. 1–30) in `generate_image`; cap `sfx_kinds`/`bgm_tracks` length (e.g. 32) in `forge_audio_pack`, reusing the `path_sandbox` clamp-helper shape. Files: `studio_service/image_forge.py`, `studio_service/forge_pipeline.py`, `studio_service/path_sandbox.py`, tests. Acceptance: `steps=100000` clamps; a 500-kind pack is rejected/clamped; tests green.

**R19 — Cap ingested WAV size/duration (m16).** Branch `fix/master-audio-input-cap`. Scope: add a `MAX_INPUT_WAV_BYTES` (suggest 200 MB, matching Pack 6's example `max_filesize`) + duration cap in `_read_wav`/`load_wav` (check `os.path.getsize` before `wave.open`, and frames/rate after open), applied in both `audio_studio_tools.py` and `pack_audio_assets.py:load_wav`. Files: `tools/audio_studio_tools.py`, `tools/pack_audio_assets.py`, tests. Acceptance: a >cap WAV is refused with a clear error before any NumPy allocation; normal cues unaffected; tests with a fake oversized header + a long-but-legal file.

**R20 — Atomic WAV writes (m15, slice 1).** Branch `fix/atomic-wav-writes`. Scope: `write_wav_mono` (`image_utils.py:303-308`) writes to `path.with_suffix(".tmp" + suffix)` then `os.replace`; on exception unlink the temp. Files: `studio_service/image_utils.py`, tests. Acceptance: kill/timeout mid-write leaves no partial file at the target path; byte-identical output for the existing suite; `tts_synthesize` timeout path leaves no partial WAV (piper writes to the temp path, rename only on exit 0).

**R21 — Atomic JSON/text deliverables (m15, slice 2).** Branch `fix/atomic-manifest-writes`. Scope: shared `atomic_write_text`/`atomic_write_bytes` helper (put it in `path_sandbox.py` next to the jail, or `image_utils.py`) and apply to cue sheet, `audio_manifest.json`, bus layout, cue registry, `THIRD_PARTY_LICENSES.md` section update, `write_safe_file`. Files: `studio_service/path_sandbox.py` (or `image_utils.py`), `tools/audio_studio_tools.py`, `tools/pack_audio_assets.py`, `studio_service/image_forge.py`, tests. Acceptance: same as R20 for manifests; interrupted pack leaves the previous manifest intact.

**R22 — Bound outbound HTTP reads (m17).** Branch `fix/bounded-http-reads`. Scope: `resp.read(MAX)` with a `Content-Length` pre-check in `fetch_bytes`, `image_forge.py` API fetch, and `http_json` (suggest 64 MiB for image payloads, 10 MiB for JSON; refuse or truncate-with-error above the cap). Files: `tools/sync_cc0_pbr_api.py`, `studio_service/image_forge.py`, `studio_service/image_utils.py`, tests. Acceptance: a stub server returning an oversized body is refused without unbounded allocation; normal CC0/API flows unaffected.

**R23 — Golden tool-selection eval (m5c).** Branch `test/mcp-golden-tool-eval`. Scope: `tests/test_mcp_golden_eval.py` — 10–20 real prompts → expected tool + required args, checked against `TOOLS` descriptions/schemas without an LLM. Files: new test file (+ prompt/expected JSON fixture). Acceptance: eval passes; deliberately breaking a tool description fails the eval (demonstrate in PR).

**R24 — Response-size discipline for `forge_full_package` (m4).** Branch `feat/mcp-forge-summary-response`. Scope: default `forge_full_package` MCP response becomes a summary (counts, `zip_path`, `zip_sha256`, `output_dir`) with the full manifest still written to `forge_manifest.json` on disk; opt-in `include_artifacts: true` restores the full array. Files: `studio_service/forge_pipeline.py`, `tools/audio_studio_tools.py` (schema), tests. Acceptance: default response <16 KB; full manifest on disk unchanged.

**R25 — Record LUFS per packed cue (m14).** Branch `feat/packer-lufs-metadata`. Scope: `pack_audio_assets.py` — compute `integrated_loudness` per processed cue, add `lufs_before`/`lufs_after` (or single `lufs_db`) to the manifest record; optional `target_lufs_db` in the cue schema (peak target stays the default — no behavior change unless opted in). Files: `tools/pack_audio_assets.py`, `docs/AUDIO_STUDIO.md`. Acceptance: `audio_manifest.json` carries a LUFS value per cue; existing manifests unchanged in shape except the new field; docs note in `docs/AUDIO_STUDIO.md`.

**R26 — True-peak measurement + report (m13). Needs D2.** Branch `feat/true-peak-measurement`. Scope: add oversampled true-peak (4x) measurement to `studio_service/loudness.py`, report `true_peak_db` in `master_audio` results, document the pin. **Decision needed from Glenn before merge:** which TP value to pin — handbook says -1.5 dBTP (Pack 2) and -1 dBTP (Pack 10); do not silently pick one. The PR should pin the chosen value in code + `docs/AUDIO_STUDIO.md` and name the choice. Files: `studio_service/loudness.py`, `tools/audio_studio_tools.py`, `docs/AUDIO_STUDIO.md`, tests. Acceptance: a test signal with known inter-sample overshoot reports TP > sample peak; `master_audio` returns `true_peak_db`. **Sequencing note:** after R15 (both touch `loudness.py`).

**R27 — Content QA in `verify_assets` (m18).** Branch `feat/wav-content-qa`. Scope: extend `check_wavs` with NumPy checks — silence (peak == 0), clipping (fraction of samples at ±32767 above threshold), DC offset, and integrated LUFS via the existing `loudness.py` (fail or warn outside a documented band). Files: `tools/verify_assets.py`, tests. Acceptance: a silent/clipped fixture WAV fails the gate with a distinct code; all 54 existing WAVs still pass; no new dependency.

**R28 — ComfyUI poll interval (m11).** Branch `perf/comfyui-poll-interval`. Scope: poll at 0.25 s initially, back off to 1 s after ~10 s. Files: `tools/local_image_backend.py`, tests. Acceptance: time-to-first-image-pickup on a fast local ComfyUI job drops by up to ~0.75 s; timeout-path behavior unchanged. (No live ComfyUI here — the PR's first step is a local-stub measurement.)

**R29 — Async jobs + progress + idempotency (M2). Sequenced last; depends on R3 (+R13).** Branch `feat/mcp-async-forge-jobs`. Scope: `start_job` / `get_job_status` tools (job registry with progress %, output path, error), `notifications/progress` emission during long tools, optional `idempotency_key` on `forge_full_package`/`forge_audio_pack` (duplicate key returns the existing job). Files: new `studio_service/forge_jobs.py`, `tools/audio_studio_tools.py`, `tools/audio_studio_mcp_server.py`, tests. Acceptance: `forge_full_package` returns a `job_id` immediately; polling shows progress; a second call with the same `idempotency_key` returns the same job instead of re-forging; a client-side 60 s timeout no longer duplicates work.

**R30 — Migration proposals (decision-grade, no build).**
(a) **FastMCP migration:** reimplement on SDK 2.x (`MCPServer`, `Client(server)` tests, protocol `2026-07-28`) for Pydantic validation, lifespan pools, `Context` progress, structured output. **Cost stated:** new `mcp` runtime dependency (stdlib-only is a deliberate feature — the server runs anywhere Python 3.10+ runs today); rewrite of `handle_message`/`_serve_stdio`/`--http`; re-verification of all 20 tools + self-test; protocol-version bump decision. Recommendation: **defer** — M1–M10/m1–m18 are fixable in place for far less. (b) **Spec Streamable HTTP:** implement SSE + sessions (or adopt FastMCP's transport) so compliant clients can use `--http`; cost: session state, SSE framing, auth (ties to M3/R7). Both are Glenn's call (D4/D5); no PR to build until he decides.

**Suggested build order:** R1 → R2 → R3 → R4 → R5 → R6 → R7 → B1 → B2 → R8 → R9 → R10 → R11 → R12 → R13 → R14 → R15 → R16 → R17 → R18 → R19 → R20 → R21 → R22 → R23 → R24 → R25 → R26 → R27 → PF1 → PF2 → PF4 → R28 → R29 → T1 → T2 → W1 → W2 → W3 → A1 → A2 → G3 → G1 → G2 → Q6 → Q2 → Q5 → G5 → Q4 → B3 → G4 → Q1 → Q3 → Q7 → Q8 → L1 → L2 → S5 → S4 → S1 → S2 → S3 → S6 → G6 → K1 → K2 → PF3 → K3 → R30 (decision only). T1 after R20 (both touch `write_wav_mono`); T2 is independent of the R-chain. W1 after R11 (both touch `forge_full_package`'s packaging tail); W2 after W1 (the release publishes the `SHA256SUMS.txt` W1 emits); W3 independent of the R-chain; D9 gates W3's shipping half, not the spec itself. A1 after R22 (both harden the same outbound-fetch paths — R22 bounds the read size, A1 guards the destination; or combine in one PR if Glenn prefers); A2 independent. G3 is docs-only and goes first among the G-plans (it records the loop rules the other G-plans assume); G1 (ruleset) and G2 (`.gitattributes`) are independent of the R-chain; G5's CI step lands in the forge-check draft, so it applies after that draft is live; G4 is gated on D11 (SHA pinning + Dependabot); G6 only pays off once two or more live workflows exist, so it goes after W2 and the forge-check draft are applied. Q6, Q2, Q5, Q4 need no new dependency; Q1, Q3, Q7 and the shuffle half of Q8 are gated on D12 (test-runner + dev-dependency policy). L1 and L2 are independent of the chain and of each other. K1 rides the workflow-application wave (after G6, last among the workflow edits); K2 is the image spec, independent of the R-chain; K3 after K2, gated on D13 (forge image). S5 → S4 are trivial manifest fixes with no dependencies (S5 first — the S6 gate would fail on the UNKNOWN rows until S5 lands); S1 is gated on D14 (SBOM tool/format); S2's `reuse lint` step lands in S6; S3 is gated on D16 (SDXL-Turbo revenue bound); S6 is the license/SBOM gate, needs S1 + S5 + D15, and its steps land in the forge-check draft (after W2). B1 goes immediately after R7 (same endpoint; may land first if R7 stalls; must land before R30b); B2 right after B1 (before R29, whose worker uses the helper); B3 right after Q4 (with Q4's golden fixtures, after R5). TS amendments ride with their host plans (B1 after R7, R17 in the R-chain, B2 after B1, D4/G3 docs-only); no TS-plans exist — the vault has no TS code to build. PF1 goes immediately after R27 (same file as R27's verifier work); PF2 and PF4 right after PF1; PF3 immediately after K2 (needs the Godot stage in the image; gated on D13's image half, same as K3).

---

## Handbook corrections verified (all re-checked against code, not taken on faith)

**MCP book:**
- (a) Hand-rolled stdlib, NOT FastMCP — CONFIRMED. `tools/audio_studio_mcp_server.py:1-22` docstring: *"needs no third-party MCP package"*; imports are `argparse, http.server, json, sys` only, no `mcp` import. The `mcp` package is not even installed on this VM.
- (b) `PROTOCOL_VERSION = "2024-11-05"` (`:31`); live import counts exactly **20** tools in `TOOLS`, matching `EXPECTED_TOOL_COUNT = 20` (`:142`) — CONFIRMED (coordinator re-verified).
- (c) `--http` is a single-shot JSON-RPC POST, not Streamable HTTP — CONFIRMED. Docstring lines 16–22 + `do_POST` answers one JSON-RPC message with one response; no SSE, no session.
- (d) Pack 9 `create_in_memory_session` does not exist — CONFIRMED, with a new nuance (Track 2, web-verified): the real v1 helper was `create_connected_server_and_client_session` from `mcp.shared.memory`. But SDK **2.x (released 2026-07-28, protocol `2026-07-28`) removed that helper too** — replacement is `Client(server)` — and renamed `FastMCP` → `MCPServer`. So the handbook's "real helper" is now itself the v1 spelling; any future migration test must target `Client(server)` (or pin `mcp<2`).
- (e) `PYTHONUNBUFFERED=1` does NOT redirect stdout — CONFIRMED empirically (Track 2). With it set, `print('to-stdout')` still landed in the stdout file; only buffering changes.
- (f) "Serialize writes via SQLite WAL" — N/A, confirmed. Zero `sqlite3` imports repo-wide and no `search_assets` tool anywhere. There is no SQLite store for WAL to (not) serialize, and Pack 8's FTS5 + sqlite-vec hybrid is proposal-only, as the handbook says.
- The book gets Ollama's port right (11450) — the Local AI handbook needed a correction there, this one doesn't.
- Pack 8's FTS5 + sqlite-vec hybrid is a proposal, not installed anywhere (no `search_assets` tool exists — repo-wide grep, zero hits).

**PERF book:**
- Figures are unsourced ranges — guidance, not measurements (debug builds "3–10x", cold-start cut "30–50%", FTS5 "100x", py-spy "~1%"). All numbers in this report are measurements from this VM, not the book's ranges.
- Threshold spread never reconciled: 15% drift alert vs 20% pytest-benchmark gate vs 20–25% shared-runner vs 20% p95 margin — R2 records the choice as 20% PR gate, 15% nightly-trend alert.
- JankStats/FrameMetrics NOT covered (Graphics notes Gap 3 only partly filled); LeakCanary version is a literal `...` placeholder; Valgrind Linux-only; `perf` is Linux-host, simpleperf on Android; VACUUM build-time only; Flutter never mentioned; no Godot content.
- k6 example hits port 8787 (vault production REST port) — R2 targets a test port only, never production.

**FFmpeg 10-pack book:**
- Loudnorm true-peak is INCONSISTENT inside the book (Pack 2 says -1.5 dBTP, Pack 10 says -1 dBTP) — flagged (m13/R26), no side picked silently.
- The vault's -16 LUFS target is a product choice (handbook gives -14 music / -16 podcast, no game-audio target); consistently applied at `android_apk_bundle.py:463,477,523,535` (`target_lufs=-16.0`) and the `synthesize_bgm_loop` tool description — no conflict.
- NVENC inert, AV1 unverified (carried, not re-derived).
- 4-pack verified facts carried, not re-litigated: the only ffmpeg surface is the `list_backends` probe at `tools/audio_studio_tools.py:208` (zero ffmpeg calls); vault loudness -22.99 LUFS vs ffmpeg loudnorm -23.05 LUFS on a -23 dBFS 1 kHz sine, delta +0.06 LU (cross-check script `~/workspace/vault-load-scratch/crosscheck_loudness.py`); no video files exist in the repo, so Template C's video half has no input.
- Other internal inconsistencies carried, not re-derived (no vault surface): contact-sheet cadence 1/10 vs 1/15 vs 1/30; throttle 3 vs 2; SponsorBlock index-only; no yt-dlp version pin anywhere; Media3 1.5.1 undated.
- 2-pass loudnorm recipe is prose-only in the handbook (carried from the 4-pack load).

## Verified clean (checked, not assumed — do not re-open)

- **Both servers already use `ThreadingHTTPServer`** (`studio_service/vault_rest_api.py:7,339`, `tools/audio_studio_mcp_server.py:25,315`); the TCS `timeout²` trap is already fixed (M22, wall-clock deadline at `studio_service/tcs_audio_bridge.py:149-157`).
- **TTS_COMMAND argv handling** (`shlex.split` + per-token substitution + `stdin=DEVNULL`, `tools/audio_studio_tools.py:400-440`); `pack_cues` 120 s timeout + marked 20 KB tail; `_daw_rpc` wall-clock deadline; REST 1 MiB cap + 422 mapping + bundles-download jail; `_sanitize_cues` drop-not-remap; `output_root` sandboxed (M45); `LOCAL_LLM_MODEL` is consumed (`studio_service/foundry_config.py:69`); Ollama port 11450 correct; `tools/list` schemas valid with descriptions on all 20 tools.
- **Zero `shell=True` / `os.system` / `os.popen`** anywhere in `tools/` + `studio_service/`; `tts_synthesize` (`:398-450`) and `pack_cues` (`:452-478`) use argv lists, `stdin=DEVNULL`/explicit input, 120 s timeouts — Pack 9 compliant as written.
- **Path jail holds on every write path**: `sandboxed_path`/`join_under`/`sandboxed_output` on all MCP outputs, forge `output_root`s (`image_forge.py:76-82`, `forge_pipeline.py`), packer dirs, and REST routes (`vault_rest_api.py`, output_dir sandboxed; bundle download jailed under `BUNDLES_DIR`).
- **MCP stdio purity (Pack 6 `quiet + no_warnings`)**: no `print()` on any tool path — prints exist only in CLI `main()` entry points and `--self-test`; `pack_audio_assets.py` prints go through `capture_output` pipes; `warnings.warn` goes to stderr. Vacuously satisfied (no yt-dlp exists to print), but verified, not assumed.
- **Duration clamps on generated audio**: BGM 1–120 s (`android_apk_bundle.py:490`), SFX via `clamp_sfx_duration`; REST 1 MiB body cap, MCP stdio 1 MiB line cap.
- **`list_backends` is still the only ffmpeg surface**: `tools/audio_studio_tools.py:208`, `shutil.which("ffmpeg", ...)` probe only, zero ffmpeg calls. ffmpeg 8.1.2 + ffprobe present on this VM (re-verified). No ffmpeg binary vendored (`vendor/` = cc0_topdown, fonts_tactical, pbr_materials only).
- **BS.1770 verified, not re-audited**; cross-check delta +0.06 LU carried.
- **`docs/AUDIO_STUDIO.md`** (96 lines) makes no false ffmpeg/loudnorm claims — mentions ffmpeg only in the `list_backends` row.
- **`initialize` ignoring the client's requested protocol version is compliant as written** — the server states its version — so not a finding.
- **Protocol pin `2024-11-05`:** deliberate compatibility choice for the hand-rolled server, not a finding.

## N/A / out of scope (stated explicitly)

**PERF lens:**
- Pack 7 SQLite: N/A — verified. Zero `sqlite` hits in any `.py` file. No store, no queries, nothing to `EXPLAIN`. No findings invented.
- Packs 2/3/8 (Android Perfetto, Baseline Profiles, Compose): N/A — no Android code in this repo.
- Pack 5 (C++/DSP): N/A — no C++ in the vault; the NumPy audio is Python-side (Pack 6).
- Godot-side profiling: out of scope, not covered by the book (no Godot profiler/Monitor/GDScript material). No findings claimed about the Godot side.
- Not measured (no live services, per instructions): ComfyUI/API/Diffusers backends, live Ollama/TCS paths. `bootstrap_vault.py` has no baseline (read-only constraint; capture in CI).

**MCP lens:**
- Pack 3 (TypeScript SDK): no TS MCP server exists in any repo — forward-looking only.
- Pack 7 (orchestration): formalizes the council pilot's operating model (WOs, hostile read-only auditors, `max_retries: 2`); the pilot has **not run** — Pack 7 is the spec to build against, no vault code follows from it. No finding.
- Pack 8 FTS5 + sqlite-vec: proposal only, verified absent — a future `search_assets` feature, not a fix. No PR plan.
- Pack 2 (FastMCP): migration target only — see R30, not a defect.

**FFmpeg lens:**
- Pack 4/5/6 yt-dlp: N/A. Zero matches for `yt-dlp|ytdlp|youtube` in any repo code/doc (only a vendor fonts README linking youtube.com). No acquisition surface, no yt-dlp dependency, no MCP grab tool — nothing to harden. The CC0 sync scripts are the closest thing and are covered by m17.
- Pack 7 Mutagen/ID3/EXIF: N/A. No tagger/metadata writer exists in the vault; no MP3/FLAC tagging path; **zero JPEGs in the repo** and every `Image.open` input is a PNG (vendored art or vault-generated) — no EXIF-orientation input and no GPS data handled, so there is nothing to transpose or scrub. Pillow==10.2.0 is pinned (`requirements.txt:16`, `pyproject.toml:15`).
- Pack 8 subtitles/Whisper: N/A. No video, no speech assets, no subtitle handling. Waveform/spectrogram QA has no ffmpeg to call; the fixable slice is m18 (NumPy content QA).
- Pack 3 video/HLS/contact sheets: N/A. Zero video files in the repo (verified by find: no mp4/mkv/webm/mov/avi).
- Pack 9 Media3 / 16 KB ELF / NVENC / AV1: N/A. Python-only repo, no native code or `.so` shipped; NVENC inert (carried); Media3 is a Tagger decision, not a vault one.
- YouTube grabber / cookies / bot-wall: N/A here. No grab surface in the vault; Tagger PR #95's bot-error mapping is a different repo and was not imported.

## Cross-PR flag: the eleven handbook PRs collide on `docs/handbooks/README.md`

Verified live via `gh` (Track 3; coordinator verified #50's file list independently; Track 6 verified #51's file list; Track 7 verified #52's and #53's file lists; Track 9 verified #54's and #55's file lists; Track 11 verified #56's file list, Track 12 verified #57's file list, and Track 13 verified #58's file list and Track 14 verified #59's file list, all live via `gh`): PRs **#48** (Performance Profiling, head `docs/handbooks-performance-profiling-2026-12-04`), **#49** (MCP Servers, head `docs/handbooks-mcp-servers-2026-12-04`), **#50** (Media/FFmpeg/yt-dlp, head `docs/handbooks-media-ffmpeg-ytdlp-2026-12-04`), **#51** (Python API 10-pack, head `docs/handbooks-python-api-10pack-2026-12-04`), **#52** (Git / CI-CD 10-pack, head `docs/handbooks-git-cicd-10pack-2026-12-04`), **#53** (Testing/QA 10-pack, head `docs/handbooks-testing-qa-10pack-2026-12-04`), **#54** (Docker / DevOps 10-pack, head `docs/handbooks-docker-devops-10pack-2026-12-04`), **#55** (Local AI 10-pack, head `docs/handbooks-local-ai-10pack-2026-12-04`), and **#56** (OSS Licensing / Compliance / SBOM 10-pack, head `docs/handbooks-oss-licensing-compliance-sbom-10pack-2026-12-04`), and **#57** (MCP Tool Bridges / Multiagent 10-pack, head `docs/handbooks-mcp-tool-bridges-multiagent-10pack-2026-12-04`), and **#58** (TypeScript MCP Servers / Zod Schemas 10-pack, head `docs/handbooks-typescript-mcp-servers-10pack-2026-12-05`), and **#59** (Godot 4 Profiling / Mobile Frame Budgets 10-pack, head `docs/handbooks-godot4-profiling-10pack-2026-12-05`) **all add `docs/handbooks/README.md`** (9 lines each for #48–#50, #56, and #57, 11 lines each for #51–#54, 13 lines for #55, 58 lines for #58, 52 lines for #59) plus their own PDF. `docs/handbooks/` does not exist on main at all, so each PR independently creates the file — **only the first-merged of the twelve applies cleanly; the other eleven will conflict on `README.md` and need a rebase.** Merge order matters; suggested order is #48 → #49 → #50 → #51 → #52 → #53 → #54 → #55 → #56 → #57 → #58 → #59 (chronological), or merge whichever first and rebase the rest. All twelve are docs-only drafts, open, awaiting Glenn's merge.

## Decisions needed from Glenn (before the affected PRs merge)

- **D1 — scipy as a dependency?** R15 (vectorize `_biquad` with `scipy.signal.lfilter`) vs the fallback (call-count reduction only). scipy is NOT a declared dep today.
- **D2 — True-peak pin: -1.5 dBTP (Pack 2) or -1 dBTP (Pack 10)?** R26 must pin one in code + docs; do not merge without the choice. **TCS-book evidence (Track 4):** the TCS book's split is internally consistent — -14 LUFS / -1.0 dBTP streaming, -16 LUFS / -1.5 dBTP game SFX/VO (notes §7.3 table, §12 item 10) — and the vault's -16 LUFS target matches the game SFX/VO row exactly. The FFmpeg book's Pack 10 row (-1 dBTP) is the outlier per the TCS notes. Evidence favors **-1.5 dBTP** for the vault's game-audio use; the vault's -16 LUFS target now HAS a handbook game-audio target backing it (the FFmpeg notes lacked one). Choice still Glenn's.
- **D3 — Unknown SFX kind: reject or warn?** R17 proposes reject (`isError` with the valid list); warn-and-generic-chord is the current behavior.
- **D4 — FastMCP migration?** R30a. Recommendation: defer — everything in this report is fixable in place for far less. **Track 6 evidence:** FastMCP IS already real in Glenn's repos — TCS `mcp/daw_mcp_server.py` (on main, merge `c14e19b`, PR #27) is a genuine FastMCP server over stdio — so a vault migration would align the vault with the DAW side rather than introduce a new dependency class family-wide. The vault itself still has no `mcp` dependency today, and stdlib-only remains a deliberate property. Recommendation unchanged: defer.
- **D5 — Streamable HTTP for `--http`?** R30b. Ties to M3/R7 (auth first).
- **D6 — REST concurrency guard shape?** R16: semaphore + 503 + `Retry-After`, or won't-fix with reasoning.
- **D7 — Any legitimate outside-vault cue dir?** R6. None is documented; if one exists, the jail needs an allowlist instead of a hard block.
- **D8 — Handbook PR merge order?** #48 → #49 → #50 → #51 → #52 → #53 → #54 → #55 → #56 → #57 → #58 → #59 suggested (chronological); only the first merges cleanly.
- **D9 — Ship the forge services as Windows `--onedir` executables?** W3 (new). The spec + frozen smoke test are buildable without this call; the release.yml Windows job, signing route, and any distribution are gated on it. The WinPkg book itself lives in TCS PR #33 and Pathfinder PR #74, not the vault — no vault handbook PR, so no new README collision.
- **D10 — Migrate vault CI + local dev from pip to uv? (new, Track 6)** Pack 9's CI template assumes `uv sync --frozen` + `uv.lock`; the vault (like the hub) is pip + pinned `requirements.txt` with no `uv.lock`. The SHA-pin half of Pack 9 already matches Glenn's recorded decision; the `uv` half is a tooling migration (lockfile, `uv run` locally, `uv sync --frozen` in CI), not a fix. No plan is blocked on it — R2's CI job uses pip as-is. The Python API book itself lives in this repo as draft PR #51 — one of eight README collisions (see cross-PR flag above).
- **D11 — Adopt 40-char SHA pinning + Dependabot for the vault's workflows? (new, Track 7)** Pack 5's SHA rule vs the live workflow's major-version tags (`actions/checkout@v4`, `actions/setup-python@v5` in `.github/workflows/generate-assets.yml:8,12`). Adopting SHAs means every action bump becomes a workflow-file edit — which this VM's token cannot push (Rule 9), so bumps would flow through Glenn's browser or through Dependabot PRs in the normal merge loop (G4). Dependabot for `github-actions` (weekly) keeps the pins from rotting. Alternative: stay on tags and accept the supply-chain exposure the book flags. G4 is gated on this call; the forge-check v2 and release drafts already use SHAs (their pins verified real 5 Dec).
- **D12 — Test-runner + dev-dependency policy (new, Track 8).** Adopt pytest + hypothesis + coverage + mutmut as dev-only dependencies (CI + local dev, never the runtime or the shipped artifact), or stay stdlib-`unittest`-only and hand-roll the same shapes? Evidence: `tests/__init__.py` declares "Stdlib unittest only — no pytest dependency (P37 owns dependency declarations)"; `requirements.txt` lists only `numpy==1.26.4` and `Pillow==10.2.0`. Q1, Q3, Q7, and the shuffle half of Q8 are gated on this decision. Recommendation (not a decision): adopt the four tools as dev-only — they do not touch the runtime, the forge outputs, or the shipped artifact, and the stdlib-only runtime stays intact.
- **D13 — Spec, build, and publish a vault forge image? (new, Track 9; book's D10, renumbered — the report's D10 is pip → uv).** Pack 1 multi-stage image (`python:3.12-slim`, non-root, exec-form CMD) for (a) running the forge services (REST 8787 + MCP stdio/`--http` 8790) and (b) headless `godot --headless` export runs (S2 legs + S1). K2 (the spec + draft files) is buildable without this call; K3 (the CI job) and any push to GHCR are gated on it. Sub-questions: publish to GHCR (like the hub's `ghcr.io/ghostman612/pathfinder_god-hub`) or local-only builds? Include the Godot headless stage in the same image or a sibling image? Recommendation (not a decision): spec it (K2), decide the publish half after the spec exists — the spec costs nothing to write and the image is the only way the S2 legs ever run in CI.
- **D14 — SBOM tool + format: CycloneDX 1.7 via syft (the book's Pack 7 default) or SPDX 3.0? (new, Track 11).** S1 assumes syft + CycloneDX 1.7 (PURLs, SHA-256 hashes, transitive deps, ML-BOM model entries per the book's Golden Rule 8); SPDX 3.0 only if enterprise legal asks for it. The choice gates S1's tooling, not its existence — either format closes s-M1.
- **D15 — License-gate tier: hard-block or warn-only? (new, Track 11).** The book's Pack 9 tier (Hard Block on GPL-*, AGPL-*, SSPL-*, CC-BY-NC*, NOASSERTION, UNKNOWN) vs warn-only. The vault is MIT/CC0 with no GPL deps, so hard-block costs nothing once S5 lands — but it makes the gate fail-closed on any future UNKNOWN row. Recommendation (not a decision): hard-block (the book's Golden Rule 9: fail closed in CI at PR time). Gates S6.
- **D16 — SDXL-Turbo revenue bound: accept it or restrict the backend? (new, Track 11).** The Diffusers backend downloads `stabilityai/sdxl-turbo`, which is under the Stability AI Community License — free commercial use only under USD 1M annual revenue, enterprise license above (verified web, 5 Dec 2026; s-M2). Accept the bound (Glenn's use is far under $1M; the OpenRAIL++-M base model stays the unrestricted fallback) or restrict the backend to the base model only? Gates S3's manifest wording.
- **D17 — REUSE dep5 vs manifest-only for binary art? (new, Track 11).** Binary assets (PNG/WAV/`.tres`) cannot carry SPDX headers; adopt `.reuse/dep5` for them (machine-readable, `reuse lint` enforces) or rely on the existing `THIRD_PARTY_LICENSES.md` + the pack catalog's provenance string (`tools/build_pack_catalog.py:95`)? Recommendation (not a decision): dep5 — the manifest stays the human record, dep5 is the machine record. Gates S2's shape.
- **D18 — MCP 8790 guard: add the Origin/Host 403 gate, or keep unauthenticated localhost-only and document the risk? (new, Track 12; renumbered from D14 at fold time — Track 11 took D14–D17).** Book D2. Gates B1. Recommendation (not a decision): add the gate — cheap, testable, closes the CVE-2025-66416 class; the token question rides with R7.
- **D19 — killpg helper: build B2 now, or fold it into R29's worker only? (new, Track 12; renumbered from D15 at fold time — Track 11 took D14–D17).** Book D7. Recommendation (not a decision): build B2 now — small, testable, prevents the class everywhere including the TCS stdio child, and R29's worker then just uses it.
- **D20 — First TS MCP server: greenfield build or port-first? (new, Track 13; book D1).** There is no TS MCP server in any repo; the book is a greenfield spec. The live holes (vault 8790, hub C1) are Python and need Pack 3 ported (B1/R7 already planned), not a new TS server. Greenfield TS server second, only if a TS surface is actually wanted. Recommendation (not a decision): port-first.
- **D21 — Pin the versions the book doesn't: `@modelcontextprotocol/server >= 2.3.0`, `zod >= 4.6`? (new, Track 13; book D2).** CVE-2026-111770 (server 2.0.0–2.2.0, CVSS 7.7, fixed 2.3.0 which refuses sharing — factory code change mandatory); zod 4.5 has a recursive-schema memory regression, fixed in 4.6. No TS server exists today, so this is a standing port-target rule: any future TS server PR must carry these floors in `package.json`, not "latest". Recommendation (not a decision): adopt the floors as a standing rule. **Closeout 6 Dec 2026 (Glenn, book D12, PR #60): pin floor raised to `@modelcontextprotocol/server@^2.4.0` + `@modelcontextprotocol/node`; the v1.1 `toNodeHandler` import line is do-not-paste (import it from `@modelcontextprotocol/node` instead, per Track 18's D21 amendment). The >= 2.3.0 security floor (CVE fix version) stands as the rationale; ^2.4.0 is the adopted pin floor.**
- **D22 — Keep all three MCP decoders? (new, Track 13; book D10).** #21 (15 rows), #52 (22 rows), #57 (22 rows). None is a superset of the others; each drops rows the next builder needs. Recommendation (not a decision): keep all three as the reference set for any future TS server / MCP work.
- **D23 — Asset-budget linter in the verifier: extend it, or keep manifest/hash-only? (new, Track 14; renumbered from D20 at fold time — Track 13 took D20–D22).** Book D3. Gates PF1. Recommendation (not a decision): extend the verifier — it already walks every pack; the linter slots into `check_asset_manifest` / `check_pngs` / `check_wavs`, per Prompt 2.
- **D24 — Vault `.import` `vram_texture: false`: keep or flip? (new, Track 14; renumbered from D21 at fold time — Track 13 took D20–D22).** Book D9. Gates PF2. Recommendation (not a decision): keep for UI themes, add the per-category flag — the 25 tracked sidecars stay byte-identical either way.

## Track notes

- PERF track: 5 MAJOR + 5 MINOR + harness MAJOR, all with measured baselines on this VM. Repo left clean at `aacdbe0` (one measurement side effect — `vault/audio/packed/cue_sheet.json`, written by the MCP probe's deterministic cue-sheet fallback — was removed; `git status` verified empty).
- MCP track: 0 BLOCKER, 3 MAJOR, 8 MINOR + 2 migration proposals. Probe artifacts removed (`generated_bundles/probe_*`, `/home/hatch/workspace/scratch-*.wav`).
- FF track: thin but real — 0 BLOCKER, 1 MAJOR, 7 MINOR. Head verified `aacdbe07e022e420740ccb327fcbd3191377cadd`, tree clean before and after all reads.
- Coordinator: deduped the read-path jail (M4), resolved its severity to MAJOR on the M45 precedent with Track 2's impact bounds preserved, chained R3 → R13 → R29, spot-verified headline claims in code, confirmed the three-way README collision, and confirmed O1 resolved (leaked self-test dir gone, repo clean).
- Git / CI-CD track: 0 BLOCKER, 1 MAJOR, 5 MINOR new (G1–G6) + 5 amendments to the delivered release/forge-check drafts (W2a–W2e) + 1 new decision (D11 SHA + Dependabot) + cross-PR flag updated to six PRs. Head verified `aacdbe07e022e420740ccb327fcbd3191377cadd`, tree clean before and after all reads; nothing was run that writes into the repo tree. (Note: a MEMORY.md watcher diff arrived mid-track — other chats' LexiForge/IndiOSINT work, unrelated to this track; no action taken.)
- Docker / DevOps track: 0 BLOCKER, 0 MAJOR, 2 MINOR new (k1 timeout-minutes, k2 no forge image) + 3 draft K-plans (K1 timeouts, K2 image spec, K3 image CI job) + 1 R-plan amendment (R29 `.backup` rule) + 1 S-spec note (S2-runner variant) + 1 new decision (D13 forge image) + cross-PR flag updated to eight PRs. Head verified `aacdbe0`, tree clean before and after all reads; nothing was run that writes into the repo tree. (Note: MEMORY.md watcher diffs arrived mid-track — other chats' LexiForge/Tagger/Pathfinder work, unrelated to this track; no action taken.)

---

## TCS lens (Track 4)

**Baseline:** main `aacdbe0`, same head as Tracks 1–3. **Date:** 5 Dec 2026. **Scope:** TCS / Tracktion Engine / AI DAW masterbook notes (1,235 lines, written from scratch; source `tcs_tracktion_engine_ai_daw_complete_masterbook_10_44y2.pdf`, 21 pp, no date/version/metadata). Fit is LIGHT by design — Packs 7 (Offline Rendering & Stems) and 9 (AI Bridge, Reload, ASAN & CI) only. Packs 1–6, 8, 10 are C++/JUCE/Tracktion Engine material for the TCS repo, not this Python-only vault; no C++ findings were invented. The book itself lives in the TCS repo as draft PR #32 — out of scope, untouched.

**Track 4 contribution: 0 BLOCKER, 0 MAJOR, 2 MINOR (T1, T2)** — verdict counts updated in the header (10 MAJOR, 20 MINOR). Both findings are new; nothing here duplicates M2/R29, m13/R26, m14/R25, M8/R15, or the M22 timeout² fix. No file was modified, no branch checked out, no PR opened, no merge. Repo verified clean at `aacdbe0` before and after all reads.

### MINOR findings (2)

#### t1 — No dither on any 16-bit export; the LUFS path does not even round (Pack 7 §7.3)
Pack 7 §7.3 prescribes `dither = true` — TPDF dither when quantizing to 16-bit WAV. The vault has zero dither anywhere (repo-wide grep for `dither|tpdf` across `tools/` + `studio_service/` + `docs/` + `tests/` → zero hits), and the single quantization choke point is inconsistent with itself. `studio_service/image_utils.py:288` (LUFS path of `write_wav_mono`):
```python
frames = (mastered * 32767.0).astype(np.int16).tobytes()
```
— truncation toward zero, no rounding, no dither. The raw path (`:295`) rounds but does not dither:
```python
pcm = np.rint(np.clip(arr, -1.0, 1.0) * 32767.0).astype("<i2")
```
and the pure-Python fallback (`:257`) rounds via `struct.pack("<h", round(clamped * 32767.0))`, also undithered. Every 16-bit PCM the vault ships flows through this one function — the packer (`tools/pack_audio_assets.py:236`), `master_audio` (`tools/audio_studio_tools.py:329,375`), bootstrap (`tools/bootstrap_vault.py:624`) — so one fix covers all of it. Impact is a quality nicety, not an audible defect for most cues (quantization noise sits at -96 dBFS; the LUFS path's truncation adds a small quantization-distortion term versus rounding/dither) — hence MINOR. Any fix must keep output deterministic: use a seeded TPDF generator so the same input still yields the same bytes (the vault's determinism posture; `tests/test_seed_determinism.py` asserts no WAV bytes today, but the forge's reproducibility story argues for seeded noise anyway). → **T1**

#### t2 — DAW-bound params are not all gated at the bridge boundary (Pack 9 §9.1)
Pack 9 §9.1 puts a schema gate — "Validate Params, Clamp BPM / Paths" — in front of every AI→DAW dispatch. The vault-side bridge (`studio_service/tcs_audio_bridge.py`) gates inconsistently. `_mcp_arguments` (`:258`) clamps `duration_sec` for the SFX batch:
```python
"duration_sec": min(10.0, max(0.05, float(duration_s))),
```
but passes it raw for `generate_ai_audio_stem` (`:283`):
```python
"duration_sec": float(duration_s),
```
and passes `target_lufs` through raw in `export_seamless_game_loop` and `export_adaptive_bgm_stems` (`"target_lufs": target_lufs`). `tcs_generate_pack` (`:541-547`) takes a caller-supplied `bpm: float = 120.0` with no validation before dispatch:
```python
result = _daw_rpc("game.export_godot_pack", {"output_dir": str(output_dir), "include_manifest": True, "bpm": bpm}, timeout=40, cfg=cfg)
```
**Impact bounds, stated honestly:** every current caller is bounded upstream, so this is defense-in-depth, not a live injection path — `tcs_generate_pack`'s only caller is `forge_audio_pack` (`studio_service/forge_pipeline.py:214`) with the default bpm; `synthesize_ui_sfx` durations come from a fixed 6-entry table (0.08–0.42 s, `studio_service/android_apk_bundle.py:422-429`); `synthesize_bgm_loop` clamps before dispatch (`clamp_bgm_duration(duration_s, 8.0)`, with the M36 comment that `duration_s=1e9` would allocate a ~350 GB linspace); `target_lufs` defaults to -16.0 and no vault caller overrides it. The DAW is a trusted local peer on 127.0.0.1, so the worst case from an out-of-range value is a weird render request, not a security hole. The gap is that the *bridge boundary itself* does not enforce the gate Pack 9 requires — a future caller (or a direct MCP/REST exposure of these helpers) inherits no protection. → **T2**

### Amendments to existing R-plans (no new findings)

**Amendment to R29 (M2, async jobs) — mirror the TCS `RenderTask` shape.** Pack 7 §7.2/§7.4 and Pack 9 §9.1: the TCS side already renders as `te::Renderer::RenderTask` — a cancellable background job with a progress float 0..1 (the notes flag that the book's `renderToFile` static is NOT the repo's call; `MixdownExporter.cpp:147,221` drives `RenderTask`). R29's vault-side job registry should use the same shape: progress as a 0..1 float, cancellable, `job_id`-addressable. The DAW render calls (`request_tcs_audio` / `tcs_generate_pack`, 40 s timeout each) should be the first jobs routed through it — they are the longest single blocking calls in the forge after the 180 s Ollama timeout, and the DAW side already speaks the job idiom; the vault side is the missing half. No change to R29's acceptance criteria except: the job record carries `progress` as a 0..1 float and a cancel path, matching `RenderTask`.

**Amendment to R25 (m14, packer LUFS metadata) — a target to compare against.** R25 records per-cue LUFS; until now there was no handbook game-audio target to compare those values against. The TCS book supplies it: -16 LUFS for game SFX/VO (§7.3). R25's acceptance gains one line: per-cue LUFS values are documented against the -16 LUFS game SFX/VO target, so a cue at -16 LUFS reads as on-target rather than as an unanchored number. No code change beyond R25's scope.

**Amendment to D2 (m13/R26, true-peak pin) — evidence, not a decision.** See the updated D2 entry above: the TCS book's split (-14 LUFS / -1.0 dBTP streaming, -16 LUFS / -1.5 dBTP game SFX/VO) is internally consistent where the FFmpeg 10-pack contradicts itself, and the vault's -16 LUFS target matches the game SFX/VO row exactly. Evidence favors -1.5 dBTP for the vault's game-audio use. Choice remains Glenn's.

### TCS-lens PR plans (draft plans only)

**T1 — TPDF dither on 16-bit export (t1). After R20.** Branch `feat/tpdf-dither-16bit-export`. Scope: add seeded TPDF dither to `write_wav_mono`'s quantization — NumPy path (both the LUFS branch, which currently truncates, and the raw branch) and the pure-Python fallback — so all 16-bit PCM the vault ships is dithered; keep the quantizer deterministic (fixed seed per call, derived from the input length or a constant) so identical inputs still produce identical bytes. Files: `studio_service/image_utils.py`, tests (new `tests/test_wav_dither.py` or extend `tests/test_bs1770_loudness.py`). Acceptance: a 1 kHz sine at -60 dBFS quantized with dither shows a noise floor instead of harmonic quantization distortion (spectrum check in the test); LUFS values of the existing BS.1770 fixtures move by <0.05 LU; `verify_assets.py` still passes on all 54 WAVs; byte-identical output across two runs of the same input. **Sequencing note:** after R20 (atomic WAV writes) — both touch `write_wav_mono`; do the write-path change first, then the quantization change, or combine in one PR if Glenn prefers.

**T2 — Gate DAW-bound params at the bridge (t2). Independent.** Branch `fix/tcs-bridge-param-gates`. Scope: apply the SFX branch's clamp shape at the bridge boundary — clamp `duration_sec` in the `generate_ai_audio_stem` branch of `_mcp_arguments` (same 0.05–10.0 s window), validate `target_lufs` to a sane range (suggest -70..0 LUFS) in the `export_*` branches, and validate `bpm` in `tcs_generate_pack` (suggest 40–240 BPM) before `_daw_rpc`. Files: `studio_service/tcs_audio_bridge.py`, tests (extend the bridge self-test or add `tests/test_tcs_bridge_gates.py`). Acceptance: `tcs_generate_pack(..., bpm=0)` / `bpm=100000` raises `ValueError` before any socket activity; a stem request with `duration_s=1e9` is clamped, not forwarded; existing happy-path calls (`forge_audio_pack`, `synthesize_ui_sfx`, `synthesize_bgm_loop`) unchanged; tests green.

### Handbook corrections verified (TCS book, vault-relevant)

- **Loudness split is the one to trust** (notes §7.3, §12 item 10): -14 LUFS / -1.0 dBTP streaming, -16 LUFS / -1.5 dBTP game SFX/VO. The vault's -16 LUFS target matches the game SFX/VO row exactly — this book supplies the game-audio target the FFmpeg notes lacked. The FFmpeg 10-pack's Pack 10 row (-1 dBTP) is the outlier. Carried into D2 as evidence (above).
- **48 kHz vs the vault's 44.1 kHz** (notes §7.3: `sampleRateForAudio` 48000.0 video/game, 44100.0 CD/streaming): the vault's format gate enforces mono/16-bit/44.1 kHz (`tools/verify_assets.py:189-208`). That is the vault's shipped contract and Godot accepts 44.1 kHz; 48 kHz is a recommendation, not a defect. No finding, no plan.
- **Stems:** the vault already consumes TCS stems — `_mcp_arguments` requests `export_adaptive_bgm_stems` with `layers: {"calm": [0], "combat": [1]}` (`studio_service/tcs_audio_bridge.py:296-301`), and `forge_audio_pack` emits per-kind cues. The bitmask stem bounce itself (`te::Renderer`, `tracksToDo`) is TCS-side C++; no vault-side stem gap exists. No finding.
- **The book's own TCS-side flags are NOT vault findings** (carried so nobody applies them here): `DetachablePanelWindow` does not use `setContentNonOwned` (notes §8.2 flag — the repo uses a `Host` wrapper); the 4-step reload sequence is a template, not current TCS code (§9.2 flag — `unbindFromEdit`/`freePlaybackContext` have zero hits in TCS `src/`); `renderToFile` is not the TCS render call (§7.2 flag — `RenderTask` is); `insertMIDIClip`/`SmartThumbnail`/`TimeStretcher` have zero hits in TCS `src/` (§12 item 4). All TCS-repo, all out of scope here.

### N/A / out of scope (stated explicitly)

**TCS lens:**
- Packs 1–6, 8, 10 (Tracktion Engine ownership, tracks/clips, MIDI, VST3/RackType, mixer/automation, real-time DSP, FL-style UI, gallery/decoder): N/A — no C++, no JUCE, no Tracktion Engine in this repo. The 2.66 ms audio budget, `ScopedNoDenormals`, `AbstractFifo`, `setContentNonOwned`, `FontOptions` have no vault surface. No findings invented.
- Pack 7 `te::Renderer` / UVR5 / headless CI smoke (§7.1/7.2/7.4): N/A vault-side — TCS C++ renders; the vault's smoke coverage is `verify_assets.py` + the MCP self-test (already verified). UVR5 has no vault surface (no separation runner, no stem cache).
- Pack 9 `callAsync` / 4-step reload / ASAN / `tcs_core_isolation` / 3-OS CI (§9.1–9.4): N/A vault-side — JUCE Message Thread marshaling and ASAN builds belong to the TCS repo. The vault-side analog of the bridge discipline is the R29 async-job work (amended above) and the T2 param gate.
- Pack 9 decoder rows 1–9, 11–15 (reload UAF, panel double-free, `LevelMeasurer::Client`, Font deprecations, piano-roll beats, VST3 scan, denormals, time/beat drift, X11 CI): N/A — TCS-repo bug classes, no vault code path.
- Pack 7 sample-rate recommendation (48 kHz game): product choice, see above. No finding.

### Track note

- TCS track: 0 BLOCKER, 0 MAJOR, 2 MINOR new (T1 dither, T2 DAW param gates) + 2 R-plan amendments (R29 job shape, R25 LUFS target reference) + D2 evidence. Light fit as briefed — Packs 7 and 9 only — but real: the dither gap is the vault's only unrounded/un-dithered quantization path, and the DAW gate inconsistency is the bridge-side half of the Pack 9 schema-gate rule. Head verified `aacdbe07e022e420740ccb327fcbd3191377cadd`, tree clean before and after all reads; nothing was run that writes into the repo tree.

---

## Windows Desktop Packaging lens (Track 5)

**Baseline:** main `aacdbe0`, same head as Tracks 1–4. **Date:** 5 Dec 2026. **Scope:** Windows Desktop Packaging masterbook notes (922 lines, written from scratch; source `windows_desktop_packaging_complete_masterbook_11_1x8h.pdf`, 21 pp, no date/version/metadata at all). Fit is LIGHT by design — Packs 6 (forge Python services via `--onedir`; Godot export aspirational only), 8 (SHA256SUMS for forge outputs), 9 (release.yml shape). Packs 1–5, 7, 10 are MSVC/Inno/MSIX/signing/manifest material with no vault surface; no C++ findings were invented. The book itself lives in the TCS repo as draft PR #33 and in Pathfinder as PR #74 — out of scope, untouched; no vault handbook PR exists for this set, so there is no new README collision to flag.

**Track 5 contribution: 0 BLOCKER, 0 MAJOR, 3 MINOR (W1, W2, W3)** — verdict counts updated in the header (10 MAJOR, 23 MINOR). All three findings are new; nothing here duplicates the Git/CI-CD load's workflow drafts, the S-spec P44 (real Android export), M5/R8, or m12/R11. No file was modified, no branch checked out, no PR opened, no merge. Repo verified clean at `aacdbe0` before and after all reads.

### MINOR findings (3)

#### w1 — No standalone `SHA256SUMS.txt`; forge outputs carry no version string (Pack 8 §8.1, Pack 1 staging)
Pack 8's rule is a `SHA256SUMS.txt` in the standard two-column format, verifiable with `sha256sum -c` / `certutil -hashfile`, and Pack 1's staging layout includes a `VERSION.txt` (exact SemVer + git commit SHA). The vault has neither — repo-wide grep for `SHA256SUMS` returns zero hits, and no `VERSION.txt` exists anywhere (`ls VERSION*` → no such file; `LICENSE` exists, `VERSION.txt` does not). What DOES exist is the capability underneath: `forge_full_package` already records a per-file SHA-256 for every artifact in `forge_manifest.json` (`studio_service/forge_pipeline.py:242`, `"sha256": sha256_of(fp)`) plus `zip_sha256` (`:354`), under the M19 self-hash rule (the manifest's own entry carries no hash). So this is a formatting/export gap, not a hashing gap — the manifest is JSON, not the standard format a user, a CI download-back check, or WinGet can verify with stock tools. The manifest also records no version: it carries `generated_at`, `seed`, `package_id`, `app_name` (`:319-340`) but no vault version (the version lives only in `pyproject.toml`, `0.1.0`). Impact is release hygiene, not a defect in any shipped bytes — hence MINOR. → **W1**

#### w2 — No release.yml: no published release, no download-back verification, no signing config (Pack 9 §9.1)
`.github/workflows/` contains exactly one file, `generate-assets.yml` (47 lines): it runs `bootstrap_vault.py` on pushes to two paths + dispatch and commits generated assets back. There is no release workflow, no tag-triggered job, no GitHub Release publishing, and no post-upload download verification anywhere in the repo. This is the direct answer to the audit gap the book's Pack 9 describes — and it is the same gap shape the LexiForge audit found (G3-4/G4-4: no release.yml, manual release, no signing config, no automated smoke check), now confirmed for the vault. What a vault release would publish already exists as a build product: `forge_full_package` produces a ZIP + `forge_manifest.json` (per-file SHA-256, `zip_sha256`), and the pack catalog is verifiable (`tools/build_pack_catalog.py --check`). What does not exist is the pipeline that gates it, publishes it, and proves the published bytes are the tested bytes. Two corrections from the book apply to the plan, not the code: (a) the book's example workflow pins `runs-on: windows-latest` **and** `-G "Visual Studio 17 2022"` — the combination fails on today's runners (notes §11 correction #1, TCS's own `windows-build.yml` records that `windows-latest` now resolves to the VS 2026 image with no VS 2022 instance); the vault has no MSVC/CMake build at all (zero `CMakeLists.txt` / `.vcxproj` / `.sln` / `.rc` files repo-wide), so the cmake/ctest steps must not be copied — `windows-latest` alone is fine for a Python-only job, the VS generator pin is the part that fails. (b) The book's examples are tag-pinned (`actions/checkout@v4`, `azure/trusted-signing-action@v0.5.0`) — re-pin to full 40-char SHA per Glenn's recorded decision (notes §11 correction #2). The pins were re-verified live 5 Dec and are unchanged from 4 Dec: checkout@v4 → `11d5960a326750d5838078e36cf38b85af677262`, setup-python@v5 → `a26af69be951a213d495a4c3e4e4022e16d87065`, upload-artifact@v4 → `ea165f8d65b6e75b540449e92b4886f43607fa02`. Note: newer majors now exist (checkout v7.0.1, setup-python v7.1.0) — the v4/v5 pins are still valid SHAs for those tags; upgrading majors is a Dependabot-style decision, not this track's call. Also: `permissions: id-token: write` in the book's example is for OIDC/Azure signing only — the vault has no signing decision, so the draft must use `contents: write` only. Severity is MINOR: nothing is released today, so nothing is broken — it is a missing pipeline, not a defect. → **W2** (draft file for Glenn to apply; workflow files are token-blocked from this VM)

#### w3 — No `--onedir` packaging for the forge Python services; two concrete frozen-build blockers already in code (Pack 6 §6.2)
Pack 6 says Python services ship `--onedir`, never `--onefile` (the `--onefile` self-extracting bootloader is the #1 Defender false-positive trigger). The vault has zero PyInstaller/Nuitka surface — repo-wide grep for `pyinstaller|nuitka|--onedir|--onefile|.spec` returns no hits — the MCP server and the REST API are source-run only. The services are freezable in principle: both have `main()` + `__main__` guards (`tools/audio_studio_mcp_server.py:298,329`; `studio_service/vault_rest_api.py:309,350`), the runtime deps are only `numpy==1.26.4` + `Pillow==10.2.0` (`requirements.txt`, `pyproject.toml`), and `tools/audio_studio_tools.py` imports stdlib + numpy + `studio_service` modules (no Pillow directly). But two blockers are already in code and must be designed around in any spec: (1) `pack_cues` re-invokes a sibling source file through the interpreter — `tools/audio_studio_tools.py:472`:
```python
cmd = [sys.executable, str(ROOT / "tools/pack_audio_assets.py"), "--cue-sheet", str(cue_sheet)]
```
Under a frozen build `sys.executable` is the frozen exe, not a Python interpreter, and `tools/pack_audio_assets.py` as a source file does not exist in the bundle — the call fails. The spec must either bundle `pack_audio_assets` as a second console-script entry point or the code must call it in-process. (2) `ROOT` is `__file__`-relative in all six modules (`tools/audio_studio_tools.py:31`, `studio_service/android_apk_bundle.py:22`, `forge_pipeline.py:24`, `image_forge.py:33`, `tcs_audio_bridge.py:37`, `vault_rest_api.py:14`), and default outputs resolve under it (`studio_service/path_sandbox.py:86-91`: `None`/empty → `<root>/generated_bundles/<default_rel>`). Under `--onedir`, `__file__` resolves inside the bundle dir, so default forge outputs and `BUNDLES_DIR` would land next to the exe — Pack 7 decoder row 3 (never write state to the install dir). There is no `VAULT_ROOT` / output-dir env override anywhere (grep for `VAULT_ROOT|VAULT_OUTPUT` → zero hits; the only relocation is per-call `output_root`, sandboxed under ROOT by M45), and no `sys._MEIPASS` / `sys.frozen` handling anywhere (zero hits). Clean side, verified: zero `os.getcwd` / `Path.cwd` hits repo-wide — decoder row 9 (resolve relative to the executable, never CWD) is already satisfied in source form. Severity is MINOR: nothing is packaged today, so this is a proposal with known blockers, not a defect. The spec + frozen smoke test are buildable without a decision; shipping is gated on D9. → **W3**

### Amendments to existing plans

**No R/T-plan amendments.** The W-plans are additive: no existing plan covers SHA256SUMS export, a release workflow, or service packaging. Consistency notes, recorded here rather than as amendments: (a) W2's release draft must mirror the forge-check v2 draft (`~/workspace/your_files/godot4-asset-vault-forge-check-workflow.yml`) — same SHA pins (re-verified identical 5 Dec, above), same Python 3.12, same gate steps (unittest + `verify_assets.py` + catalog check + MCP `--self-test`) — not a competing workflow shape. (b) The generate-assets v2 draft (`~/workspace/your_files/godot4-asset-vault-generate-assets-workflow.yml`) remains unapplied: the live `generate-assets.yml` is still tag-pinned (`actions/checkout@v4`, `actions/setup-python@v5`), still Python 3.11, still installs Pillow unpinned. That is the known open state of the Git/CI-CD load, not a new finding — carried here so W2 is not mistaken for fixing it.

### WinPkg-lens PR plans (draft plans only)

**W1 — Emit `SHA256SUMS.txt` + version in forge outputs (w1). After R11.** Branch `feat/forge-sha256sums`. Scope: in `forge_full_package`, after the manifest write, emit `SHA256SUMS.txt` next to `forge_manifest.json` in the standard two-column format (`<sha256>  <relative-path>`, one line per artifact from the already-collected list, self-entry excluded per the M19 rule, plus a line for the ZIP itself); record the vault version (from `pyproject.toml`, plus git SHA when available) in `forge_manifest.json` and as a `VERSION.txt` in the output dir. Files: `studio_service/forge_pipeline.py`, tests (extend `tests/test_bs1770_loudness.py` or a new `tests/test_forge_release_artifacts.py`). Acceptance: `sha256sum -c SHA256SUMS.txt` passes on a procedural forge run; every line's hash matches `forge_manifest.json`'s per-artifact `sha256`; the ZIP line matches `zip_sha256`; `VERSION.txt` content matches `pyproject.toml` version + `git rev-parse HEAD`; 227 tests pass. **Sequencing note:** after R11 (both touch `forge_full_package`'s packaging tail); may ride with R11 if Glenn prefers one PR.

**W2 — Draft `release.yml` (w2). After W1. DRAFT FILE, not a pushed workflow.** Branch: none — deliverable is a draft file at `~/workspace/your_files/godot4-asset-vault-release-workflow.yml` for Glenn to apply via browser (same as the forge-check v2 draft; this VM's token cannot push `.github/workflows/*`). Scope: tag-triggered (`v*.*.*`) workflow on `ubuntu-latest`, `permissions: contents: write` only (no `id-token: write` — no signing decision); steps: checkout + setup-python 3.12 at the re-verified SHA pins (checkout `11d5960a326750d5838078e36cf38b85af677262`, setup-python `a26af69be951a213d495a4c3e4e4022e16d87065`, upload-artifact `ea165f8d65b6e75b540449e92b4886f43607fa02`); install from `requirements.txt`; run the forge-check gate steps (unittest, `verify_assets.py`, catalog check, MCP `--self-test`) — same shape as the forge-check v2 draft, no duplication; generate one procedural forge bundle (`forge_full_package` with the default brief) + `SHA256SUMS.txt` (requires W1); publish the ZIP + manifest + `SHA256SUMS.txt` to the GitHub Release; download the published ZIP back and verify its SHA-256 against the local build (Pack 8 rule 9); never mutate an existing tag (ship a new patch version instead). Explicitly NOT included: any cmake/ctest/VS-generator step (no MSVC build exists), any Windows job (the release is Linux-only until D9 decides the `--onedir` build), any signing step (no signing decision). Files: new draft file only (+ a one-paragraph note in the file header recording the SHA-pin re-verification date and the two book corrections). Acceptance: YAML-valid; `gh workflow view` parses after Glenn applies it; a tag push produces a Release whose downloaded ZIP hash matches the local build; the gate fails the release when the verifier fails (demonstrate with a deliberately broken tag on a scratch repo or by dry-running the gate steps). **Sequencing note:** after W1 (the release publishes the `SHA256SUMS.txt` W1 emits).

**W3 — PyInstaller `--onedir` spec for the forge services (w3). Independent; D9 gates the shipping half.** Branch `feat/forge-onedir-spec`. Scope: add a `forge-services.spec` (PyInstaller `--onedir`, `--noconfirm`, console mode) building two executables from one spec — `audio_studio_mcp_server` (`tools/audio_studio_mcp_server.py`) and `vault_rest_api` (`studio_service/vault_rest_api.py`) — with hidden imports for `numpy`/`Pillow`, `--add-data` for `packs.json` and any other runtime-read repo file (audit the read set in the PR; `tools/` is not a package — no `__init__.py` — so the spec must handle the top-level `from audio_studio_tools import ...` import via `pathex`); resolve the two frozen-build blockers in code: (a) `pack_cues` must not shell out to `[sys.executable, ROOT/"tools/pack_audio_assets.py"]` when frozen — either call `pack_audio_assets` in-process or bundle it as a third console script and dispatch to the bundled exe; (b) default outputs must not land in the bundle dir — add a `VAULT_OUTPUT_DIR` (or `VAULT_ROOT`) env override, honored before the `__file__`-relative ROOT default, so a frozen service writes to `%LOCALAPPDATA%` (or a caller-chosen dir) instead of next to the exe; document the frozen layout in `docs/FORGE_MCP.md`. No CI/workflow change in this PR (the Windows build job belongs to the release workflow once D9 is decided); the frozen smoke test runs on Windows (Glenn's laptop or a future windows-latest job) — it cannot run on this Linux VM. Files: new `forge-services.spec`, `tools/audio_studio_tools.py` (pack_cues dispatch), `studio_service/path_sandbox.py` (or the ROOT definition sites — env override), `docs/FORGE_MCP.md`, tests (a test asserting the frozen-output override is honored, runnable unfrozen via the env var). Acceptance: on a Windows machine, `pyinstaller forge-services.spec` produces a `dist/` with both exes; each exe passes its `--self-test`; `pack_cues` works from the frozen MCP server; with `VAULT_OUTPUT_DIR` set, forge outputs land there, not in the bundle dir; source-run behavior unchanged (227 tests pass). **Decision note:** D9 (ship the `--onedir` bundle?) gates the release.yml Windows job and any signing — not this spec.

### Handbook corrections verified (WinPkg book, vault-relevant)

- **(a) Pack 9's `windows-latest` + VS 17 2022 fails on today's runners — CONFIRMED** (notes §9, §11 correction #1). The vault has no MSVC build, so the failing combination is a copying hazard, not a live defect: any vault workflow must not copy the cmake/VS-generator steps. `windows-latest` alone is fine for a Python-only job (a PyInstaller Windows build needs a Windows runner, not a VS generator).
- **(b) The book's workflow examples are tag-pinned, not SHA-pinned — CONFIRMED** (notes §11 correction #2: `actions/checkout@v4`, `azure/trusted-signing-action@v0.5.0`). Glenn's recorded decision is full 40-char SHA pins. Re-verified live 5 Dec: checkout@v4 → `11d5960a326750d5838078e36cf38b85af677262`, setup-python@v5 → `a26af69be951a213d495a4c3e4e4022e16d87065`, upload-artifact@v4 → `ea165f8d65b6e75b540449e92b4886f43607fa02` — identical to the 4 Dec resolution. Newer majors exist (checkout v7.0.1, setup-python v7.1.0); the v4/v5 pins remain valid.
- **Pack 5 §2's signtool snippet is missing its certificate selector — CONFIRMED in the notes** (§11 correction #3: no `/a`, `/f`, or `/sha1` — as written, signtool errors). No vault surface: zero `signtool` hits repo-wide, no signing cert/config/secret exists. Not a finding; the Azure action is the working path if signing is ever adopted (D1 of the WinPkg book, Glenn's call — the vault has no signing decision).
- **Pack 6's Godot export example names a preset that does not exist — CONFIRMED for the vault** (notes §11 correction #10): zero `export_presets.cfg` / `.pck` files repo-wide. N/A, not a finding: the vault is a Python forge, not a game — a Windows Desktop export of the vault itself is meaningless. (Real Android export of generated packs is the S-spec P44, a different thing.)
- **The book's `timestamp.digicert.com` RFC 3161 server and Inno Setup 6 pre-installed on runners — carried, not re-verified** (notes §11 #18). No vault surface today.
- **Windows Sandbox needs Windows 11 Pro — carried** (notes §11 #16). Whether the Latitude 5400 runs Pro or Home was not verified; the `.wsb` step is not part of any W-plan.

### Verified clean (checked, not assumed — do not re-open)

- **Decoder row 9 (resolve relative to the executable, never CWD): SATISFIED in source.** Zero `os.getcwd` / `Path.cwd` / `getcwd` hits in `tools/` + `studio_service/`; `ROOT = Path(__file__).resolve().parent.parent` in all six modules (`audio_studio_tools.py:31`, `android_apk_bundle.py:22`, `forge_pipeline.py:24`, `image_forge.py:33`, `tcs_audio_bridge.py:37`, `vault_rest_api.py:14`). The frozen-build caveat (ROOT becomes the bundle dir) is part of W3, not a separate finding.
- **The forge manifest already IS a per-file SHA-256 manifest** (`forge_pipeline.py:222-242`, M19 self-hash rule; `zip_sha256` at `:354`). W1 adds the standard-format export, not the hashing.
- **No signing surface:** zero `signtool` / certificate / `.pfx` hits in code, docs, or workflows. Signing is downstream of D9 (ship executables?) and the WinPkg book's D1 (signing route) — both Glenn's calls.
- **Live workflow state (carried, not re-reported):** `generate-assets.yml` is still tag-pinned (`actions/checkout@v4`, `actions/setup-python@v5`), still Python 3.11, still installs Pillow unpinned — the v2 draft fixing it exists at `~/workspace/your_files/godot4-asset-vault-generate-assets-workflow.yml` and remains unapplied (Glenn's browser step). The forge-check v2 draft likewise remains unapplied. Neither is a Track 5 finding.
- **`docs/` has no release/packaging docs** (`AUDIO_STUDIO.md`, `FORGE_MCP.md`, `PACKS.md` only) — W3's docs note is the first.
- **The vault's version lives only in `pyproject.toml`** (`0.1.0`); `requirements.txt` / `pyproject.toml` agree on `numpy==1.26.4` + `Pillow==10.2.0` only.

### N/A / out of scope (stated explicitly)

**WinPkg lens:**
- Pack 1 formats & strategy (ZIP vs Inno vs MSIX vs WiX vs Velopack vs WinGet): N/A as a choice — the vault ships no installer; the only live format is the forge ZIP (already produced). The staging-folder rule is satisfied in substance by the per-run `out_dir` + manifest. No finding.
- Pack 2 MSVC / DLLs / portable ZIPs: N/A — no C++, no `CMakeLists.txt` / `.vcxproj` / `.sln` / `.rc` anywhere; no DLLs to audit, no `dumpbin` gate to add, no `/MT` vs `/MD` decision. The decoder rows 1–2 (debug CRT leaks) have no vault surface.
- Pack 3 Inno Setup: N/A — no `.iss` file, no installer; Inno only becomes relevant if D9 ships the `--onedir` bundle (then it is a follow-on, not this track).
- Pack 4 MSIX / Microsoft Store: N/A — no Store target; the book's own rule (DAWs/VST3/CLI bridges → Inno, not MSIX) would apply to the forge services if packaged, but that is downstream of D9.
- Pack 5 signing / SmartScreen: N/A today — nothing is signed because nothing ships as a binary. Downstream of D9 + the WinPkg book's D1.
- Pack 6 Flutter section: N/A — no Flutter code in the vault. Electron/Tauri row: N/A — no such app. Godot export: N/A (see corrections above).
- Pack 7 paths / DPI / UAC: N/A as a GUI concern — the services are console processes with no window, no manifest, no DPI. The applicable slices are decoder rows 3 and 9, both addressed above (row 9 clean; row 3 is the W3 frozen-output caveat). `%APPDATA%` / `%LOCALAPPDATA%` placement is a W3 acceptance item, not a current defect.
- Pack 8 WinSparkle / Velopack / WinGet / attestations: N/A — no installed app to update, no WinGet listing; the applicable slice is SHA256SUMS + download-back verification, covered by W1/W2. GitHub Attestations (SLSA provenance) is a possible W2 follow-on once a release exists — not proposed now.
- Pack 9 `ctest` / 3-OS CI / Windows Sandbox / `wingetcreate`: N/A — no C++ tests, no multi-OS matrix (the 2,000 min/month cap rules it out; the forge-check draft is single-OS by design), Sandbox needs Win 11 Pro (unverified on the Latitude), no WinGet package exists for the vault.
- Pack 10 blueprints A–D: blueprints A (C++/JUCE) and B (signing) have no vault home; C (Python `--onedir`) is W3; D (CI/CD, SHA-256, WinGet) is W1/W2 minus the WinGet step.
- The TCS-side flags in the notes (§11 #4, #5, #7, #8, #9, #10, #14, #16, #17) are TCS-repo items, carried in the notes, not vault findings.

### Track note

- WinPkg track: 0 BLOCKER, 0 MAJOR, 3 MINOR new (W1 SHA256SUMS + version, W2 release.yml draft, W3 --onedir spec) + 1 new decision (D9 ship the `--onedir` bundle?) + 0 R/T-plan amendments (additive only). Light fit as briefed — Packs 6, 8, 9 only — but real: the release pipeline is the last unbuilt piece of the vault's CI story (the forge-check and generate-assets drafts cover the gate and the asset job; nothing covers the tag → publish → verify step), and the two frozen-build blockers in W3 are the kind of thing that only surfaces when someone actually tries to freeze the services. Head verified `aacdbe07e022e420740ccb327fcbd3191377cadd`, tree clean before and after all reads; nothing was run that writes into the repo tree. (Note: a MEMORY.md watcher diff arrived mid-track — other chats' Pathfinder work, unrelated to this track; no action taken.)

---

## Python API 10-pack lens (Track 6)

**Baseline:** main `aacdbe0`, same head as Tracks 1–5. **Date:** 5 Dec 2026. **Scope:** Python API 10-pack masterbook notes (1,523 lines, rewritten in place from 477; source `python_api_complete_masterbook_0_i0le.pdf`, 24 pp, no date/version/metadata). Packs 1–3 unchanged; Packs 4–9 new; Pack 10 revised (all 4 blueprints rewritten). Fit is LIGHT by design — Pack 6 (production security), Pack 7 (background jobs — R29 amendment territory), Pack 9 (CI shape only), Pack 10 (blueprints B-adjacent + D stdlib half). Packs 4, 5, 8 and the bulk of 9 do not apply to a fully sync stdlib codebase — verified by grep, not assumed. The book itself lives in this repo as draft PR #51 — see the updated cross-PR flag (four PRs now collide on `docs/handbooks/README.md`).

**Track 6 contribution: 0 BLOCKER, 0 MAJOR, 2 MINOR (A1, A2)** — verdict counts updated in the header (10 MAJOR, 25 MINOR). Both findings are new; nothing here duplicates M3/R7, m1/R4, m17/R22, M2/R29, M7/R12, or the Git/CI-CD load's workflow drafts. No file was modified, no branch checked out, no PR opened, no merge. Repo verified clean at `aacdbe0` before and after all reads.

### MINOR findings (2)

#### a1 — No SSRF guard: `validate_http_url` checks scheme only, never the resolved IP; the image-API response URL is fetched blind (Pack 6 §6.2)
Pack 6 §6.2 requires validating both the scheme *and* the resolved IP addresses before fetching, because an attacker who controls a fetched URL can probe `127.0.0.1:11450` (Ollama) or cloud metadata `169.254.169.254` — and the book's own warning adds the redirect trap (a 302 to `http://127.0.0.1/` after a clean first validation). The vault's URL validator does the first half only. `studio_service/path_sandbox.py:159-164`:
```python
def validate_http_url(url: str) -> str:
    """Allow only http/https URLs with a host; reject file:// etc. (m25)."""
    parsed = urllib.parse.urlparse(str(url).strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"Blocked non-http(s) URL: {url!r}")
    return str(url)
```
No DNS resolution, no `is_private` / `is_loopback` / `is_link_local` / `is_reserved` / `is_multicast` check anywhere in the repo (grep for `is_private|is_loopback` → zero hits). The validator has exactly two call sites (`studio_service/image_forge.py:237` and `:257`); the live one is the image-API *response* URL:
```python
elif item.get("url"):
    with urllib.request.urlopen(validate_http_url(item["url"]), timeout=120) as resp:
        raw = resp.read()
```
The endpoint itself (`:237`) is env-configured (`IMAGE_API_URL`, operator-trusted), but the `item["url"]` value is supplied by that external API's response — a compromised or malicious image API can point it at any `http(s)` address, and `urlopen` follows redirects by default, so even a benign-looking URL can 302 to loopback. The fetched bytes are written to disk as the image output (`output_path.write_bytes(raw)`, `:259`), so the response body of an internal GET lands in a vault-owned file. **Impact bounds, stated honestly:** the attacker model requires control of the operator-configured image API (an env var, not an MCP caller argument — grep for `"url"` in `tools/audio_studio_tools.py` tool schemas → zero hits, so no caller can inject a URL directly); the fetch is GET-only and carries no credentials (the `Authorization: Bearer` key is sent only to the configured endpoint at `:250`, never to the item URL); the response is written as bytes, never executed; and both servers are loopback-only. This is the Pack 6 §6.2 row, not an exploited hole — hence MINOR. It is distinct from m17/R22, which bounds the *size* of the read; this guards the *destination*. → **A1**

#### a2 — Both HTTP servers send the stdlib `Server` banner and no security headers (Pack 6 §6.3 header-leakage row)
Pack 6 §6.3 lists "Stack traces & server banners in prod" with the control "Custom exception handler + `X-Content-Type-Options: nosniff`". The vault gets the first half right and the second half wrong. No `traceback` is ever returned: both 500 paths return `str(exc)` only (REST `studio_service/vault_rest_api.py:285-286`, MCP `--http` `tools/audio_studio_mcp_server.py:137-138`). But neither handler overrides the banner or sets any security header — grep for `version_string|server_version|X-Content-Type-Options|nosniff|X-Frame-Options|Content-Security-Policy` across `tools/` + `studio_service/` → zero hits. So both surfaces send the stdlib default (verified by calling the stdlib method on this VM: `BaseHTTP/0.6 Python/3.12.3`), i.e. every response from the REST API (8787) and the MCP `--http` endpoint (8790) advertises the exact Python patch version, and no response carries `X-Content-Type-Options: nosniff`. Loopback-only, so the exposure is version disclosure to local processes, not to the internet — hence MINOR. → **A2**

### Amendments to existing plans (no new findings)

**Amendment to R29 (M2, async jobs) — the job registry should be the Pack 7 SQLite WAL queue, not an in-memory dict.** Pack 7 §7.1 names the vault explicitly ("Local desktop/single-node hubs (Pathfinder, Vault, ETL)") for the SQLite WAL pick — no Redis, no Celery, no new infrastructure, and `sqlite3` is stdlib so R29 gains no new dependency (the vault has zero `sqlite3` imports today; this would be its first). R29's `studio_service/forge_jobs.py` registry should be a WAL-mode SQLite file (suggested location `generated_bundles/jobs.db` — gitignored, already the forge's output area) with `PRAGMA journal_mode=WAL; PRAGMA busy_timeout=5000;` on every connect, atomic claiming via `UPDATE jobs SET status='running', lease_until=... WHERE id=(SELECT id FROM jobs WHERE status='queued' ORDER BY id LIMIT 1) RETURNING *` (SQLite 3.35+; this VM's SQLite is 3.45.1 — the PR must assert the floor), `lease_until` + `max_attempts=3` with exponential backoff, and a dead-letter state (`status='dead_letter'` with the error stack) after 3 attempts. Idempotency (§7.2) should follow the book's shape, which the hub already implements verbatim (`campaign.py:751` + `base.py:53`): `Idempotency-Key` header + SHA-256 canonical-payload hash, duplicate key + same hash returns the original `job_id` (`replayed: true`), same key + different hash returns `409 Conflict`. Two corrections to carry into the R29 authoring, not as separate findings: (a) the MCP book's "serialize writes via SQLite WAL" is wrong — WAL alone is one-writer-plus-readers, not serialization; the claim must run inside a `BEGIN IMMEDIATE` transaction or two workers can claim the same job; (b) the webhook HMAC verifier (§7.3, `hmac.compare_digest` + 300 s replay window) is a pattern for when a webhook receiver appears (DAW bridge callbacks, forge completion hooks) — no receiver exists in the vault today (zero `hmac` hits repo-wide), so it is not a finding and R29 must not build one speculatively. No change to R29's acceptance criteria except: the registry is durable SQLite WAL (survives a server restart), and the idempotency/409 behavior above is asserted in tests.

**Amendment to D4 (R30a, FastMCP migration) — evidence, not a decision.** See the updated D4 entry and the FastMCP correction below: FastMCP is already real in Glenn's repos (TCS DAW server, on main), so a vault migration would align the vault with the DAW side rather than introduce a new dependency class family-wide. The vault itself still has no `mcp` dependency today, and stdlib-only remains a deliberate property. Recommendation unchanged: defer.

### Python-API-lens PR plans (draft plans only)

**A1 — SSRF guard on fetched URLs (a1). After R22.** Branch `fix/ssrf-guard-fetched-urls`. Scope: extend `validate_http_url` (`studio_service/path_sandbox.py:159`) to resolve the hostname and reject private / loopback / link-local / reserved / multicast addresses (`ipaddress.ip_address(...).is_private or is_loopback or is_link_local or is_reserved or is_multicast`), applied at both existing call sites; stop blind redirect-following on the item-URL fetch — either refuse 3xx with a clear error or re-validate every hop (the book's redirect trap; the PR picks one and records it). Record the residual DNS-rebinding TOCTOU in the PR (validate-then-fetch can be raced by a rebinding resolver; pinning the resolved IP for the connection closes it — the PR states which shape it takes). Files: `studio_service/path_sandbox.py`, `studio_service/image_forge.py`, tests (new `tests/test_ssrf_guard.py` or extend `tests/test_path_sandbox.py`). Acceptance: `validate_http_url("http://127.0.0.1:11450/api/tags")`, `"http://169.254.169.254/"`, and `"http://localhost:8787/"` all raise `ValueError`; a public URL passes; a stub image API returning a 302 to loopback is refused, not followed; the existing `validate_http_url` scheme tests still pass; 227 tests green. **Sequencing note:** after R22 (both harden the same outbound-fetch paths — R22 bounds the read size, A1 guards the destination; same files `image_forge.py` / `image_utils.py` / `sync_cc0_pbr_api.py` — or combine in one PR if Glenn prefers).

**A2 — Suppress the Server banner; add `nosniff` (a2). Independent.** Branch `fix/http-server-banner-headers`. Scope: override `version_string()` on both handlers (`VaultAPIHandler` in `studio_service/vault_rest_api.py`, `ForgeHTTPHandler` in `tools/audio_studio_mcp_server.py`) to return a static product string with no Python version, and send `X-Content-Type-Options: nosniff` on every JSON/file response (both `_send_json`/`_send_file` and the MCP `_json`). Files: `studio_service/vault_rest_api.py`, `tools/audio_studio_mcp_server.py`, tests (extend `tests/test_rest_auth_bind.py` and the MCP HTTP tests to assert the banner + header on a live local socket). Acceptance: `curl -s -D - http://127.0.0.1:<port>/health` shows no `Python/` token in `Server:` and carries `X-Content-Type-Options: nosniff`; response bodies unchanged; tests green.

### Handbook corrections verified (Python API book, vault-relevant)

- **C1 — FastMCP is real in Glenn's repos — in TCS, not the vault or overlay — CONFIRMED on main.** `~/workspace/toxic-creationz-studio/mcp/daw_mcp_server.py:19` — `from mcp.server.fastmcp import FastMCP`; `:32` — `mcp = FastMCP("Toxic Creationz Studio Co-Producer")`. Verified on the `main` branch directly (`git ls-tree main mcp/daw_mcp_server.py` → blob present; last touching merge `c14e19b`, PR #27, as the notes state). The MCP book's "both of Glenn's MCP servers are hand-rolled stdlib" covered vault + overlay only and missed the third surface. Pack 8 §8.3's "Stdlib vs FastMCP" row is the map — **vault forge = stdlib single-shot JSON-RPC POST (`--http --port 8790`, `PROTOCOL_VERSION = "2024-11-05"`, 1 MiB body cap); TCS DAW = FastMCP over stdio; overlay chain = stdlib NDJSON-RPC (same `2024-11-05` pin)** — and the vault's REST forge API on `127.0.0.1:8787` is a separate surface from its MCP endpoint on 8790. Do not point a Streamable-HTTP client at the vault's `--http` endpoint; do not call the TCS server stdlib. Recorded in D4 (above) as evidence, not a decision.
- **C4 — Pack 9's CI template vs the vault's actual CI: the SHA-pin half matches, the `uv` half is a decision (new D10).** The book's template is 40-char SHA pins + `uv sync --frozen`; the vault's CI (live `generate-assets.yml` + the forge-check v2 draft) is SHA-pinned already and installs with `pip install -r requirements.txt` — no `uv.lock` exists anywhere in the vault. Migrating pip → uv is a decision first (same as the hub), not a command to paste. Two further notes: the book's `actions/checkout` SHA (`11bd7190…`, v4.2.2) differs from the vault's pinned SHA (`11d5960a…`, v4) — both are valid SHAs for their tags, no conflict; the `setup-uv` SHA in the book is as-printed and was NOT re-verified — do not copy it. The book's template also lacks a `paths:` filter and `concurrency: cancel-in-progress` — the vault's forge-check v2 draft already HAS concurrency and deliberately has NO paths filter (the verifier covers `.md` files), so the vault draft is ahead of the template on one and aligned by design on the other. No CI finding.
- **C10 — The book gets Ollama's port right everywhere — no correction needed.** `127.0.0.1:11450` in Template 1, Pack 8 §2, and the Pack 10 vocabulary matrix; zero `11434` in the PDF. The vault's probe (`tools/audio_studio_tools.py:211`, `urlopen(f"{OLLAMA_HOST}/api/tags", timeout=3)`) and default (`studio_service/foundry_config.py:68`, `LOCAL_LLM_URL` → `http://127.0.0.1:11450`) agree.
- **C11 — The vault stays out of Packs 4, 5, 8, 9 — CONFIRMED by my own greps.** Zero `asyncio` / `httpx` / `fastapi` / `uvicorn` / `websocket` / `StreamingResponse` hits in `tools/` + `studio_service/` (grep count 0; the only `socket` hits are stdlib `socket.create_connection` in the TCS bridge). Its Ollama probe is `urllib.request.urlopen` with `timeout=3` — the correct shape for sync code. Its two HTTP surfaces are the REST forge API on `127.0.0.1:8787` (`studio_service/foundry_config.py:93`, `VAULT_API_PORT` default 8787; host default `127.0.0.1` at `:92`) and the MCP single-shot POST on `--port 8790` (`tools/audio_studio_mcp_server.py:307-308`, `--host` default `127.0.0.1`) — two ports, two protocols, not conflated in any finding here.
- **C12 — Book-internal nits carried, not re-derived:** Pack 9's latency budgets (CRUD p95 < 50 ms, SSE first token < 100 ms) are aspirational — the vault has no load-test gate (R2's k6 smoke is the first); Pack 5's `except* httpx.HTTPError as eg` is correct Python 3.11+ syntax, not a typo; Pack 7's HMAC message format (`f"{x_ts}." + raw`) must be verified against the sender before adopting.

### Verified clean (checked, not assumed — do not re-open)

- **Both binds are loopback by default.** REST: `VAULT_API_HOST` default `127.0.0.1` (`foundry_config.py:92`) with the non-localhost-without-key warning (`vault_rest_api.py:327-334`, M21). MCP `--http`: `--host` default `127.0.0.1` (`audio_studio_mcp_server.py:307`). Pack 6's bind rule is satisfied on both surfaces; the missing MCP warn/auth is already M3/R7, not re-reported.
- **`/health` vs `/forge/status` already IS the Pack 9 liveness/readiness split.** `/health` returns a trivial `{"status": "ok", ...}` with no probes (`vault_rest_api.py:115-117`); `/api/v1/forge/status` runs the deep peer probes (`:118-120`, M7/R12). No split to add.
- **Error envelope is consistent and leak-free.** REST: bad body → 422, oversize body → 413, bad auth → 401, unexpected → 500 with `str(exc)` only (`vault_rest_api.py:143-144, 283-286`); MCP `--http`: same shape with `str(exc)` only (`audio_studio_mcp_server.py:137-138`). No traceback is ever returned on either surface.
- **No retry loops exist — compliant with Pack 8 §8.2 by absence.** Zero `retry|backoff` hits in `tools/` + `studio_service/`; no `tenacity`. No non-idempotent POST is ever retried, because nothing is retried. The ComfyUI poll loop (m11/R28) polls GET status, which is idempotent by construction.
- **No CORS surface.** Zero `Access-Control` hits repo-wide — no wildcard CORS, no credentials + `*` combination. The vault serves local agents/CLI, not browsers.
- **No caller-supplied URL fetch.** No tool schema takes a `url` argument; the only fetched URLs are env-configured endpoints and the image-API response URL (a1). The CC0 syncer's hosts are fixed (`ambientcg.com`, `api.polyhaven.com`) with an HTTPS-only check (m17).
- **`validate_http_url` exists for the scheme half (m25).** The gap is the IP half only (a1) — the function itself is not missing.
- **Timeouts are present on every `urlopen` call site.** Ollama probe `timeout=3` (`audio_studio_tools.py:211`), `_ollama_generate` `timeout=180` (`:197`), image API `timeout=120` (`image_forge.py:251,257`), `http_json` explicit `timeout=` (`image_utils.py:219`), TCS bridge `timeout=` (`tcs_audio_bridge.py:92`). Pack 3 pitfall #2 (no HTTP timeout) has no vault instance.
- **Pack 7 webhook HMAC is future-only.** Zero `hmac` hits repo-wide; no webhook receiver exists, so there is nothing to verify. Recorded in the R29 amendment as a pattern to adopt when a receiver appears, not a finding.

### Considered, not ranked

- **REST rate limiting (Pack 6 §6.3 rate-abuse row): not ranked.** Zero rate-limiting code exists, but there is no multi-client abuse model on a loopback-only, single-user forge: any local process that could hammer the REST API could run the forge directly. The abuse surface that does exist — unbounded concurrent forge calls holding handler threads — is already m9/R16 (semaphore + 503 + `Retry-After`). A token-bucket limiter would be a second control on the same surface, not a new gap. If the REST API ever listens beyond loopback, revisit alongside M3/R7.
- **structlog / `X-Request-ID` (Pack 9 §9.1): not ranked.** Zero `structlog` hits; the vault logs plain. The notes themselves state the vault's single-shot MCP server does not need per-request correlation IDs, and the REST API is a loopback single-user service. The cheap half (echoing an `X-Request-ID` header) is not worth a plan on its own; fold it into A2's scope only if Glenn wants it — the A2 plan as written does not include it.

### N/A / out of scope (stated explicitly)

**Python API lens:**
- Pack 4 (SSE/Backpressure/Heartbeats/WebSockets): N/A — zero hits, verified. The vault has no stream to harden; forge jobs are batch work answered by R29 polling, not SSE. The hub's `face.py` unbounded queue / missing heartbeat / accept-before-auth gaps (notes C2/C3) are hub code, not vault code.
- Pack 5 (Advanced Asyncio): N/A — zero `asyncio` hits. No TaskGroup to adopt, no `to_thread` lane needed, no async subprocess rules apply (the `pack_cues` sync subprocess is sync-in-sync; its frozen-build problem is W3). The strong-reference rule for fire-and-forget tasks has no vault instance.
- Pack 8 (httpx/resilience): N/A — zero `httpx` hits. No pooled client to build, no NDJSON stream (the hub's gateway already has it), no circuit breaker to add (the vault's Ollama probe fails fast with `timeout=3` and the forge degrades to the procedural fallback — that is the vault's breaker, in substance). Do not "upgrade" the vault to httpx; it has no async loop to run it in.
- Pack 9 bulk (structlog/Alembic/OTel/mypy): N/A — zero hits for all three, plus zero `mypy`. Alembic has no DB to migrate (zero `sqlite3`); OTel is not installed anywhere in Glenn's Python repos; `structlog` is covered under "considered, not ranked" above. The CI slice is C4/D10, not a finding.
- Pack 6 JWT/RBAC/password-hashing/SQL-injection: N/A — no user model, no passwords, no SQL. JWT `algorithms=[...]` allowlist, `require_role`, Argon2id, and parameterized queries all have no vault surface. The Pack 6 rows that DO have a surface are m1/R4 (timing — covered), M45/M4/R6 (path traversal — covered), m17/R22 (upload/read caps — covered), and a1/a2 (new).
- Pack 7 BackgroundTasks: N/A — no FastAPI, so no `BackgroundTasks`. The vault's long work is synchronous (M2); the durable-queue shape is the R29 amendment, not a BackgroundTasks finding.
- Pack 2 CORS: N/A — no browser clients (see verified-clean). Pack 3 pydantic-settings: N/A as a migration — the vault's hand-rolled `_env_int` config (`foundry_config.py:93`) works, and `pydantic-settings` would be a new dependency for a deliberately stdlib-only repo.
- Pack 10 Blueprint B's SSE shape: N/A as a gap — the vault is B-*adjacent* for its REST API (request/response) and D's stdlib half for its MCP server; the SSE token-stream half of B belongs to the hub's `face.py`, not to a batch forge. Blueprint D's RoomHub WebSocket half: N/A — no 2-way live sync surface in the vault. Blueprint A (SQLAlchemy service) and C (durable ETL worker): N/A — no ORM, no ETL worker in this repo.
- Pack 1 `response_model` / Pydantic validation: N/A as a new finding — the REST API's hand-rolled validation + 422 mapping (M31) and the MCP schema gaps (m2/R17) already cover the validation surface.

### Track note

- Python API track: 0 BLOCKER, 0 MAJOR, 2 MINOR new (A1 SSRF guard, A2 banner/headers) + 1 R-plan amendment (R29 SQLite WAL queue + idempotency shape) + D4 evidence (FastMCP map) + 1 new decision (D10 pip → uv) + cross-PR flag updated to four PRs. Light fit as briefed — Packs 6, 7, 9, 10 only — but real: the SSRF guard is the one Pack 6 row with a live vault surface, and the R29 amendment gives the job registry its durable shape (SQLite WAL, lease, DLQ) instead of leaving it as an in-memory dict. Head verified `aacdbe07e022e420740ccb327fcbd3191377cadd`, tree clean before and after all reads; nothing was run that writes into the repo tree. (Note: a MEMORY.md watcher diff arrived mid-track — other chats' Pathfinder work, unrelated to this track; no action taken.)

---

## Git / CI-CD 10-pack lens (Track 7)

**Baseline:** main `aacdbe0`, same head as Tracks 1–6. **Date:** 5 Dec 2026. **Scope:** Git / CI-CD masterbook notes (1,320 lines, rewritten in place from 595; source `git_github_actions_complete_masterbook_5_xshs.pdf`, 20 pp, no date/version/metadata). Packs 1–3 unchanged; Packs 4–9 new; Pack 10 revised (20-row superset decoder). Fit is LIGHT-to-MEDIUM by design — the vault has one live workflow, two delivered drafts, and a single-author merge loop — but real: the one MAJOR is the same class as LexiForge QA-M12 (process discipline, not enforcement), and three of the five MINORs are committable from this VM once authorized (none are workflow files). The book itself lives in this repo as draft PR #52 — see the updated cross-PR flag (six PRs now collide on `docs/handbooks/README.md`).

**Track 7 verdict contribution: 0 BLOCKER, 1 MAJOR, 5 MINOR** (G1–G6) + 5 amendments to the delivered release/forge-check drafts (W2a–W2e) + 1 new decision (D11). Consolidated verdict is now **0 BLOCKER, 11 MAJOR, 30 MINOR**; 42 buildable plans + R30.

### MAJOR findings (1)

#### G1 — `main` is not branch-protected — every green checkmark is process discipline, not enforcement (Pack 8 §8.2; LexiForge QA-M12 precedent)

`gh api repos/GhostMan612/godot4-asset-vault/branches/main/protection` returns **404 "Branch not protected"** (verified live this track). No ruleset, no required checks, no force-push block, no deletion block. Zero incidents in the 45-PR reconciliation (all merged on verified green head + MERGEABLE/CLEAN), but the same was true of LexiForge — where the identical 404 was rated MAJOR (QA-M12) because a single accidental direct push or force-push rewrites the forge's source of truth for downstream consumers (TacPlanShooter vendored this pack byte-identical). The fix is a ruleset Glenn applies in Settings (or authorizes via API — rulesets are not workflow files, so the API route may work from here once authorized; do not attempt without his explicit go-ahead). Scope it per the book's D3 note: **block force-push + block deletion + require the PR-head checks**; **skip "require branches up to date"** (single-author repo, stale-branch churn is not the risk here) and **do NOT require main green** — Glenn's 4 Dec call (LexiForge) is that main CI is informational only; keep merging on PR-head green. → **G1**

### MINOR findings (5)

#### G2 — No `.gitattributes` — CRLF / binary-conversion risk on the Windows ⇄ Linux checkout pair (Pack 9 §9.1)

Zero hits for `.gitattributes` anywhere in the repo (verified: no file in the tree, no config entry). The vault is developed on a Windows laptop and a Linux VM; without `* text=auto eol=lf`, a Windows checkout with `autocrlf` can land CRLF into `.py`/`.yml`/`.gdshader` files, and without `binary` markers a text conversion could corrupt the PNG/WAV assets the forge writes and the PDFs the handbook PRs add. No corruption is recorded (tracked files are clean today) — this is a one-file preventive fix, committable from this VM once authorized (not a workflow file). → **G2**

#### G3 — No `CONTRIBUTING.md` — the merge loop rules live only in workspace memory, not in the repo (Pack 8 §8.1; Pack 4 §4.3)

`docs/` holds only `AUDIO_STUDIO.md`, `FORGE_MCP.md`, `PACKS.md` — no `CONTRIBUTING.md`, no doc recording the merge loop (draft-first → mark ready → verify green head + MERGEABLE/CLEAN → squash-merge → verify the merge commit on main → delete the branch as a separate step), the token-scope rule, the 2,000 min/month cap, the worktree discipline the reconciliation actually used (`~/workspace/vault-wt/`), or the pre-PR bleed check (`git diff --name-only origin/main...HEAD`). The practice is sound — this is docs hygiene at most, per the brief — but any agent or human cloning the vault sees no procedure, and the loop rules currently exist only in `~/AGENTS.md` and `~/MEMORY.md`. The vault analogue of LexiForge Q7 (different repo, not a duplicate). → **G3**

#### G4 — No `dependabot.yml` — the SHA pins in the drafts will rot (Pack 5 §5.3; gated on D11)

No `.github/dependabot.yml` (verified: `.github/` holds only `workflows/`). The forge-check v2 and release drafts already pin actions to 40-char SHAs (verified real 5 Dec); without a Dependabot `github-actions` feed those pins are frozen at the moment they were written and will silently fall behind upstream security fixes. Note the file lives under `.github/` but NOT `.github/workflows/` — whether this VM's token can push it was never tested (the 30 Nov 404 was scoped to workflow entries); the plan includes a scope test and falls back to Glenn's browser. Dependabot PRs themselves are created by the Dependabot app, not this token, and would flow through the normal merge loop. → **G4**

#### G5 — No leak-scan / pre-commit gate — the secret scan is clean today, but nothing enforces it (Pack 9 §9.3)

No `.pre-commit-config.yaml`, no gitleaks config, no leak-scan step in the live workflow or either draft. A secret-pattern scan this track (ghp_/gho_/sk-/AKIA/xox tokens across tracked files) came back **clean** — no leak is recorded, and the REST API key is env-only. The gap is the missing gate: IndiOSINT's `tools/leak_scan.py` + hook is the portable template (and the LexiForge QA track recorded the same class). Preventive, not a live defect. → **G5**

#### G6 — Repeated setup steps across three workflow files — no composite action (Pack 7 §7.1)

The live `generate-assets.yml` (checkout + setup-python + `pip install Pillow`), the forge-check draft, and the release draft each repeat the same checkout → setup-python → install preamble (~10 lines × 3). The book's DRY step is a composite action at `.github/actions/setup-python-forge/action.yml` (pip shape only — the uv half is blocked on D10). Sequenced last among the G-plans: it only pays off once two or more live workflows exist, and switching the workflows to use it is itself a workflow edit Glenn applies via browser. → **G6**

### G-plans (draft plans only)

#### G1 — Ruleset for `main`: block force-push + deletion, require PR-head checks
- **Branch:** `chore/main-ruleset`
- **Scope:** No code change. A ruleset spec + apply commands, delivered as a draft doc under `~/workspace/your_files/` (and/or applied via API only with Glenn's explicit go-ahead — rulesets are not workflow files). Ruleset: block force-push; block branch deletion; require pull request before merging with the PR-head checks (`etl-tests`, `android-unit-tests` equivalents for the vault — the forge-check job once live); **do NOT** require branches to be up to date; **do NOT** require main green (main CI stays informational per Glenn's 4 Dec call).
- **Files:** `~/workspace/your_files/godot4-asset-vault-main-ruleset.md` (draft spec); nothing committed to the repo.
- **Acceptance:** `gh api repos/GhostMan612/godot4-asset-vault/rulesets` lists the ruleset after Glenn applies it; a test force-push to `main` is rejected; a direct push to `main` is rejected; PR-head merges still work unchanged.

#### G2 — Add `.gitattributes`
- **Branch:** `chore/gitattributes`
- **Scope:** New file only. `* text=auto eol=lf`; `*.png binary`, `*.wav binary`, `*.pdf binary`, `*.zip binary`; `*.gdshader text` (explicit). No `.bat`/`.ps1` `eol=crlf` lines — no such files exist in the vault. Committable from this VM once authorized (not a workflow file).
- **Files:** `.gitattributes` (new).
- **Acceptance:** `git check-attr -a` shows `text`/`eol=lf` on a `.py` file and `binary` on a `.png`; `git status` clean after a fresh clone on the Windows side (Glenn-side check).

#### G3 — Add `CONTRIBUTING.md` with the merge loop rules
- **Branch:** `docs/contributing-loop-rules`
- **Scope:** Docs-only. Records: draft-first → mark ready → verify green head + MERGEABLE/CLEAN → squash-merge → verify the merge commit landed on main → delete the branch as a **separate step** (Rule 11, with the LexiForge PR #23 incident cited); Rule 9 token scope (workflow files are draft-from-here); Rule 10 (mark ready before API merge); Rule 12 (2,000 min/month cap governs matrix size, `fail-fast`, and every new workflow leg); worktree discipline (`git worktree add` per PR, remove after prune); pre-PR bleed check `git diff --name-only origin/main...HEAD`; `git bisect run` as the regression tool. Committable from this VM once authorized (not a workflow file).
- **Files:** `CONTRIBUTING.md` (new).
- **Acceptance:** every rule quoted with its source (AGENTS.md / MEMORY.md); no chained `merge --squash --delete-branch` anywhere in the doc (grep-clean).

#### G4 — Add `dependabot.yml` for `github-actions` (gated on D11)
- **Branch:** `chore/dependabot-actions`
- **Scope:** New file `.github/dependabot.yml`: `package-ecosystem: "github-actions"`, weekly schedule, `directory: "/"`, open-pull-requests-limit 5. First attempt the push from this VM as a scope test (the file is under `.github/` but not `.github/workflows/` — the 30 Nov 404 was scoped to workflow entries); if the token 404s, deliver as a draft file under `~/workspace/your_files/` for Glenn's browser. Dependabot PRs thereafter flow through the normal merge loop.
- **Files:** `.github/dependabot.yml` (new).
- **Acceptance:** file lands on main; Dependabot opens its first bump PR within a week; the bump PR's SHA pin is verified real before merge (same `gh api` check used 5 Dec).

#### G5 — Leak-scan gate: script + pre-commit hook + CI step
- **Branch:** `feat/leak-scan-gate`
- **Scope:** Port the IndiOSINT `tools/leak_scan.py` pattern (secret-pattern scan over tracked files) as `tools/leak_scan.py` + `.pre-commit-config.yaml` (gitleaks `protect --staged` shape), and add a gate step to the forge-check draft (the CI half lands when that draft is applied — Glenn's browser step). No new dependency for the script half; the pre-commit half is opt-in locally.
- **Files:** `tools/leak_scan.py` (new), `.pre-commit-config.yaml` (new), forge-check draft gate step (draft edit, Glenn applies).
- **Acceptance:** `python tools/leak_scan.py` exits 0 on current main; a planted `ghp_` token in a scratch file is caught; the forge-check draft's new step fails CI on the planted token.

#### G6 — Composite action for the setup preamble (pip shape; after W2 + forge-check live)
- **Branch:** `chore/composite-setup-python-forge`
- **Scope:** New composite action `.github/actions/setup-python-forge/action.yml` (checkout is a step, not part of the composite — composites cannot call `actions/checkout` cleanly across the three files' differing `persist-credentials` needs; the composite covers setup-python + pip cache + install of the pinned requirements). Switch the three workflows to use it — the switch is a workflow edit, so it is delivered as a draft file for Glenn's browser. Pip shape only; the uv half waits on D10.
- **Files:** `.github/actions/setup-python-forge/action.yml` (new); draft edits to the three workflow files (Glenn applies).
- **Acceptance:** all three workflows pass with the composite; the setup preamble is one `uses:` line per workflow; no `uv` anywhere in the composite (D10 undecided).

### Amendments to delivered drafts (recorded here — do NOT rewrite the draft files; changes are Glenn's call via W2 / the forge-check application)

**Pack 6 diff vs the release draft** (`~/workspace/your_files/godot4-asset-vault-release-workflow.yml`, read in full this track):

- **W2a — Tighten the tag pattern.** Draft `:31` triggers on `v*.*.*`; Pack 6's tightest pattern is `v[0-9]+.[0-9]+.[0-9]+*` (rejects `vx.y.z` and other non-numeric tags). Amend W2 to use the tight pattern.
- **W2b — Add provenance attestation.** The draft has NO `actions/attest-build-provenance` step and NO `id-token: write` / `attestations: write` permissions (verified: zero `attest`/`id-token` hits in the file). Pack 6's blueprint includes both. Amend W2 to add the attestation step over the published ZIP + manifest, pinned at `actions/attest-build-provenance@c074443f1aee8d4aeeae555aebba3282517141b2` (SHA verified real this track: "pin actions/attest reference by commit sha (#493)"), with `permissions: contents: write, id-token: write, attestations: write`.
- **W2c — Add `--verify-tag`.** The draft's `gh release create` (`:172`) has no `--verify-tag`; the guard step checks for an existing release instead. Pack 6 §6.2 uses `--verify-tag` to refuse a tag that points at an unexpected commit. Amend W2 to add it.
- **W2d — Pin the runner.** Draft runs on `ubuntu-latest` (`:85`); Pack 6 says pin an explicit runner (`ubuntu-24.04`). Amend W2 (and the forge-check draft, `runs-on: ubuntu-latest` at `:82`) to `ubuntu-24.04`.
- **W2e — Add `persist-credentials: false` to the checkout steps (Pack 5).** Absent from BOTH drafts (zero hits in either file). Safe on both: the forge-check draft is read-only (`permissions: contents: read`), and the release draft publishes via `gh` with the `GH_TOKEN` env, not via the persisted checkout credentials. Amend both drafts. **Deliberate exception:** do NOT apply to the live `generate-assets.yml` — its job pushes generated assets back with the checkout token, so `persist-credentials: false` would break the commit-back push.

**What the release draft already gets right (Pack 6, verified — no amendment):** `SHA256SUMS.txt` is generated in staging AFTER the ZIP exists and BEFORE publish, and lists only the ZIP + manifest (never itself); `set -o pipefail` is present in every tee/piped step (`:116–142`); `concurrency: cancel-in-progress: false` is correct for a release (never cancel a publish mid-flight); `permissions: contents: write` only is minimal; the `gh release create … release-assets/*` shape matches Pack 3 §3.2. No `--draft` flag: Pack 6 §6.2 reserves `--draft` for multi-OS matrices; this release is single-OS and does its download-back verification in-run instead — considered, not ranked.

**Pack 5 diff vs the forge-check v2 draft** (already recorded, re-verified): SHA pins present and real (checkout `11d5960a…`, setup-python `a26af69b…`, upload-artifact `ea165f8d…`); `concurrency` cancel-in-progress present; `permissions: contents: read` present; no `paths:` filter by design. The only gaps are W2d (runner pin) and W2e (`persist-credentials`) above. Ruff remains unpinned in the draft (flagged in the draft itself) — not a new finding.

### Handbook corrections (a)–(e)

- **(a) Token-scope limit is in the book itself — CONFIRMED.** Pack 8 §2 names the limit ("standard fine-grained PATs without the workflows scope cannot push edits to `.github/workflows/*.yml`; agents draft workflow patches for human review and local push") — the first handbook to state it (notes §10.4 lists it as Glenn's Rule 9). This validates the draft-from-here workflow this report has used since 4 Dec. Recorded as a handbook correction, not a vault finding.
- **(b) Pack 8 §8.1's lifecycle command VIOLATES Rule 11 — CONFIRMED.** The book prints `gh pr ready && gh pr merge --squash --delete-branch`; the `&&` does not save it — the delete is chained after the merge in the same command (notes §8.1 flags this itself in its → Glenn line). The correct sequence is ready → verify the merge commit on main → delete as a separate step (recorded in `~/AGENTS.md` from the LexiForge PR #23 incident, 4 Dec 2026). Do NOT apply the book's command anywhere. Vault grep this track: **zero** hits for `merge --squash --delete-branch` or `--delete-branch` in any repo doc or script — no vault doc repeats the chained form, so there is no docs-fix finding here; the correction is handbook-only.
- **(c) All three SHAs printed in Packs 5–7 are REAL — RE-VERIFIED live this track** via `gh api` (same method as 5 Dec): `actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683` = "Prepare 4.2.2 Release (#1953)"; `actions/attest-build-provenance@c074443f1aee8d4aeeae555aebba3282517141b2` = "pin actions/attest reference by commit sha (#493)"; `astral-sh/setup-uv@d4b2f3b6ecc6e67c4457f6d3e41ec42d3d0fcb86` = "Make sure uv installed by setup-uv is first in PATH (#373)". Three-for-three. (The vault uses the first two plus `actions/setup-python@a26af69b…` / `actions/upload-artifact@ea165f8d…`, all verified 5 Dec.)
- **(d) Template 2 hostile audit — vault-relevant items confirmed.** Template 2 (notes §10.2) was run against current heads across Glenn's repos; its headline items, re-checked against the vault this track: tag pins flagged (live `generate-assets.yml:8,12` uses `actions/checkout@v4` / `actions/setup-python@v5` — the v2 draft already fixes this, unapplied); missing `concurrency` flagged (live workflow has none — the v2 draft already fixes this, unapplied); missing `.gitattributes` flagged (vault included — now G2); `pull_request_target` clean (zero hits); unquoted `${{}}` clean; `continue-on-error` / `|| true` clean; floating `windows-latest` N/A (vault is ubuntu-only). Nothing Template 2 flagged is unaccounted for: the two live-workflow items are carried in the unapplied v2 drafts, and the `.gitattributes` item is G2.
- **(e) Glenn's Rules 9–12 — LOCATED, not an open item.** Found in the notes §10.4 ("Glenn's Rules 9–12, append when quoting this list to an agent"): **Rule 9** token scope (this VM's token cannot touch `.github/workflows/*`); **Rule 10** draft PRs must be marked ready before API merge; **Rule 11** never chain branch delete after merge — confirm the merge first; **Rule 12** 2,000 min/month cap governs matrix size, `fail-fast`, and every new workflow leg. Only Rule 9 was absorbed into the book itself (Pack 8 §2); Rules 10–12 still need appending whenever the Golden Rules are quoted to an agent — G3 (CONTRIBUTING.md) is where they land in-repo.

### Explicitly N/A (Git / CI-CD lens)

- **Pack 7 §7.3 mawk/gawk trap:** no `awk`/`sed -i`/`strtonum` anywhere in `.github/workflows/` or `tools/*.py` (grep-verified). The release draft parses JSON with `python3`, not `jq`/`awk`. No finding.
- **Pack 7 §7.2 `$GITHUB_OUTPUT` / `$GITHUB_STEP_SUMMARY`:** both drafts already use `$GITHUB_STEP_SUMMARY` (forge-check) and `$GITHUB_ENV` (release); the live workflow uses neither because it has nothing to summarize. No finding.
- **Pack 6 release engineering beyond W2:** no signing config, no multi-OS matrix, no `--draft` — all considered above under the W2 amendments; none is a separate finding. The vault ships one procedural forge bundle per release by design.
- **Pack 4 `git bisect run` / worktrees:** the practice was used in the reconciliation and is sound; the only gap is that it is undocumented, which folds into G3 (docs hygiene at most) — no separate finding.
- **Pack 9 secret purge (`git filter-repo`):** no secret was ever found in the vault's history (secret-pattern scan clean this track); nothing to purge. No finding.
- **Pack 8 CODEOWNERS / rulesets beyond G1:** single-author repo; CODEOWNERS adds nothing Glenn does not already do by being the sole merge authority. Not ranked.
- **Pack 5 `pull_request_target` / script-injection:** zero hits in the live workflow and both drafts; no `${{ github.event }}` interpolation in any `run:` block. Verified clean.
- **Pack 9 `.gitignore`:** `generated_bundles/` is ignored (`:7`); the forge outputs never enter the tree. Verified clean.

### Verified clean (this track, with evidence)

- Live workflow `.github/workflows/generate-assets.yml` (47 lines): `permissions: contents: write` is sanctioned (commit-back push); NO `concurrency` (v2 draft fixes, unapplied); NO `persist-credentials: false` (deliberate exception — see W2e); NO `pull_request_target`, NO `${{}}` interpolation in `run:`, NO `::set-output`, NO `continue-on-error`, NO `|| true`; `paths:` filter present (two paths + dispatch) — the one live workflow that has one, correctly.
- PR #52 verified via `gh`: draft, open, head `docs/handbooks-git-cicd-10pack-2026-12-04`, adds `docs/handbooks/README.md` (11 lines) + `git_github_actions_complete_masterbook_5_xshs.pdf`. PR #53 verified the same way: draft, open, head `docs/handbooks-testing-qa-10pack-2026-12-04`, adds `docs/handbooks/README.md` (11 lines) + `testing_qa_master_complete_masterbook_4_u7fo.pdf`. Six handbook PRs now collide (see cross-PR flag); suggested order #48 → #49 → #50 → #51 → #52 → #53.
- No `.gitattributes`, no `.pre-commit-config.yaml`, no `CONTRIBUTING.md`, no `.github/CODEOWNERS`, no `.github/dependabot.yml` in the vault; no `.ps1`/`.bat` files; `docs/` holds only `AUDIO_STUDIO.md`, `FORGE_MCP.md`, `PACKS.md`.
- Secret-pattern scan (ghp_/gho_/sk-/AKIA/xox) clean across tracked files.

## Testing / QA 10-pack lens (Track 8)

**Repo:** GhostMan612/godot4-asset-vault. **Head audited:** `aacdbe0`
(`chore(nits-sweep): fix or document the P45 minors`), verified via
`git log --oneline -1` + `git status -sb` before reading and again after;
tree clean on `main`, `origin/main`, before and after all reads. Read-only
track: no repo file modified, no branch checked out, no commit/push/PR.

**Lens:** `~/workspace/research_notes/qa-master-handbook-notes.md`
(1,611 lines, read in full), source PDF
`testing_qa_master_complete_masterbook_4_u7fo.pdf` (21 pp, no
date/version/metadata). **In scope ONLY:** the NEW Packs 4–9 and the revised
Pack 10 gallery. Packs 1–3 are UNCHANGED from the 4-pack and were NOT
re-audited. The consolidated report
(`godot4-asset-vault-perf-mcp-lens-audit-2026-12-04.md`, 657 lines, read in
full) was NOT duplicated: where this lens strengthens an existing R/T/W/A
plan it is recorded as an AMENDMENT, not a new finding.

*Folded into this report 5 Dec 2026 after Track 7 landed. Track 8's decision D11 is renumbered D12 below (Track 7's D11 is the SHA-pinning + Dependabot decision). Track 8's full findings file remains at `~/workspace/your_files/godot4-asset-vault-qa-lens-track8-findings.md`.*

### Verdict contribution

**0 BLOCKER, 1 MAJOR, 4 MINOR.** Light fit, as briefed — but real: the
forge's core invariant (pack → unpack → identical manifest and bytes) has
zero automated proof, and the one test class that would have caught the
B4 manifest-overwrite defect (a ZIP round-trip test) still does not exist.
Everything else in the lens is small hygiene or amendments to plans that
already exist (R2, R13, R16, R23).

**Header-count updates applied at fold-in** (consolidated report was
0 BLOCKER / 11 MAJOR / 30 MINOR after Track 7):

- BLOCKER: 0 (unchanged)
- MAJOR: 11 → **12** (+1: q1)
- MINOR: 30 → **34** (+4: q2, q3, q4, q5)

**Build-order position at fold-in:** Q-plans interleave with the G-plans after A2: `… → A1 → A2 → G3 → G1 → G2 → Q6 → Q2 → Q5 → G5 → Q4 → G4 → Q1 → Q3 → Q7 → Q8 → G6 → R30` (both tracks' internal orders preserved). Q6, Q2, Q5, Q4 need no new dependency. Q1, Q3, Q7, and the shuffle half of Q8 are gated on new decision **D12** (test-runner + dev-dependency policy — see Decisions). G4 is gated on D11 (SHA pinning + Dependabot); G5's CI step lands after the forge-check draft is live; G6 goes last. The R2 / R13 / R16 / R23 amendments ride with their host plans, which are already in the queue.

**Six-way cross-PR flag (D8 update):** PR #53 verified live via `gh api`
— draft, open, head `docs/handbooks-testing-qa-10pack-2026-12-04`,
adds `docs/handbooks/README.md` (11 lines) + its PDF. SIX handbook PRs
now collide on `docs/handbooks/README.md` (it does not exist on main, so
only the first-merged applies cleanly). Suggested order, chronological:
**#48 → #49 → #50 → #51 → #52 → #53.**

### Findings

#### q1 — MAJOR — No property-based, fuzz, or mutation testing anywhere; the forge's core round-trip invariants are unproven (Pack 4)

Evidence (all verified by grep over `tools/`, `studio_service/`,
`tests/`, `requirements.txt`, `pyproject.toml`):

- Zero hits for `hypothesis|mutmut|pytest-randomly|syrupy|atheris|
  libfuzzer|fast-check` — no PBT, mutation, shuffle, or snapshot
  framework exists anywhere in the repo.
- `requirements.txt` lists only two runtime deps:
  `numpy==1.26.4`, `Pillow==10.2.0`. There are no test dependencies at
  all; `tests/__init__.py` declares "Stdlib unittest only — no pytest
  dependency (P37 owns dependency declarations)."
- Zero `zipfile|ZipFile` hits in `tests/` — no pack/unpack round-trip
  test exists, although the forge writes ZIPs at
  `studio_service/forge_pipeline.py:345`
  (`with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED,
  compresslevel=6) as zf:`) and the Play Store maker at
  `studio_service/android_apk_bundle.py:864`. The B4 defect (sprite
  `pack_manifest.json` files overwriting each other) was caught by the
  adversarial audit, not by a test — a round-trip test is exactly the
  test that would have caught it.
- `slugify` — the textbook PBT candidate (charset-constrained,
  idempotent) — is covered by 7 hand-picked cases only,
  `tests/test_shared_image_helpers.py:40-43`:
  `SLUG_CASES = ['Hello World!', '  spaced  out  ', '', '!!!',
  'aaaa…(40)', 'UPPER_snake-Case', 'tap']`. Empty, punctuation-only,
  Unicode, and over-long inputs beyond those 7 are unproven.
- The critical guards (path sandbox, REST auth, BS.1770 loudness
  coefficients) have example-based tests but no mutation audit: a
  flipped comparison or off-by-one in `validate_http_url` or the
  loudness table would pass the current suite. The decoder's row 14
  names this exact symptom ("High line coverage but real logic bugs
  slip through → Run mutation testing (mutmut / PITest) + property
  tests").

Plans: Q1 (Hypothesis PBT), Q2 (ZIP round-trip), Q3 (mutmut guard
audit). Q1 and Q3 are gated on D12.

#### q2 — MINOR — Golden values live inline with an out-of-repo capture source; no version-controlled golden files or regenerate path (Pack 5)

Evidence:

- `tests/test_shared_image_helpers.py:3-10`:
  ```
  Golden values below were captured from the pre-refactor code
  (~/workspace/vault-wt/p43-goldens.json) and must be reproduced
  byte-for-byte by the shared implementations — except the theme
  normal map, where the old build_theme_packs algorithm (RGB avg,
  strength 1.6) is intentionally replaced by the canonical L-channel
  strength-2 form (the m8 drift).
  ```
  The capture source is a worktree path outside the repo. If that
  worktree is gone, the goldens cannot be re-captured from anything in
  the repo.
- The goldens themselves are inline literals, e.g. `:40-43`
  (`SLUG_CASES` / `SLUG_FORGE` / `SLUG_APK` / `SLUG_AUDIO`), `:50-51`
  (`SOBEL_DEFECT_PNG = ['ffe809a122dc2816', '564154db8a15e81f']`),
  `:52-53` (`WAV_RAW_SHA = '0146e7241004f01c'`). There is no
  `tests/golden/` directory, no `*.jsonl` file anywhere in the repo,
  no snapshot framework (zero `syrupy` hits), and no regenerate
  command.
- Credit where due: the one intentional drift (theme normal map) IS
  documented in the docstring above, so this is a provenance/tooling
  gap, not a correctness gap.

Plan: Q4 (golden files in-repo + regenerate script).

#### q3 — MINOR — Forge-output determinism is untested; the seed test covers derivation only (Packs 5, 9)

Evidence:

- `tests/test_seed_determinism.py:51-68` has exactly two tests:
  `test_same_brief_two_processes_same_seed` asserts
  `first["seed"] == second["seed"]` and
  `first["sha256"] == second["sha256"]`; the second asserts inequality
  for a different brief. Both test the brief→seed derivation function
  across two processes. Nothing asserts that a full forge run with a
  fixed seed produces byte-identical PNG/WAV output.
- The known open item "bootstrap PNG non-determinism" (carried from the
  Dec 4 audit) therefore has no failing test attached to it: the
  determinism claim is asserted at the seed layer and unproven at the
  output layer.

Plan: Q5 (forge-output determinism test).

#### q4 — MINOR — REST smoke test binds a fixed port (18787) — the decoder's row-6 flake pattern (Pack 9)

Evidence:

- `tests/test_rest_auth_bind.py:284-300`:
  ```python
  env["VAULT_API_PORT"] = "18787"
  proc = subprocess.Popen(
      [sys.executable, "-u", "studio_service/vault_rest_api.py"],
      ...
  ```
  The suite is serial today, so this does not flake today — but two
  parallel runs (or a stale process holding 18787) collide, and the
  decoder's row 6 prescribes the fix verbatim: "Tests pass in order
  A→B but fail in shuffled order → Use isolated `tmp_path`,
  `inMemoryDB` & ephemeral port 0".
- The wait itself is the honest pattern, not the problem: a
  `readline()` poll loop with a 15 s wall-clock deadline
  (`:296-298`, `deadline = time.time() + 15`) and
  `proc.terminate()` + `proc.wait(timeout=10)` in `finally` — see
  Verified clean.

Plan: Q6 (ephemeral port).

#### q5 — MINOR — Coverage still unmeasured; no flake-triage/quarantine process; no test-order randomization (Pack 9)

Evidence:

- Coverage: zero `coverage|cov-fail|cov-branch|coveralls|codecov`
  hits anywhere in the repo (code, workflows, docs), and the module
  is not installed on the build VM (`python3 -m coverage --version`
  → `No module named coverage`). The 4-pack load's
  `--cov-fail-under=80` remains aspirational — there is no measured
  number to ratchet from. The suite is 227 tests (grep count,
  `def test` across 26 test files + `__init__.py` = 27 files in
  `tests/`), but line/branch coverage of that suite is unknown.
- Flake triage: zero `quarantine|flaky` hits repo-wide (code, docs,
  workflows). There is no documented procedure for a flaky test —
  no skip + issue + owner + re-run-count rule.
- Order: `unittest` has no built-in shuffle and zero
  `pytest-randomly` hits; suite order is discovery order
  (alphabetical by file). Order-independence is unproven — no
  shuffled-order run has ever been recorded.

Plans: Q7 (coverage measurement + ratchet), Q8 (flake-triage runbook +
rerun/order harness). Q7 and the shuffle half of Q8 are gated on D12.

### Q-plans (draft plans only — build decision is Glenn's)

#### Q1 — Hypothesis property-based tests for slugify, path sandbox, seed derivation

- **Branch:** `test/qa-hypothesis-pbt`
- **Scope:** Add `hypothesis` as a dev-only dependency (gated on D12);
  `@given` strategies for `slugify` (empty / punctuation-only /
  Unicode / 40+-char inputs), `validate_http_url` + path-jail
  functions (traversal, absolute, `..`, URL-encoded variants), and
  the brief→seed derivation. Properties: slugify is idempotent and
  charset-constrained; the sandbox rejects every traversal variant;
  seed derivation is stable across processes for a fixed brief.
- **Files:** `tests/test_property_based.py` (new), `requirements.txt`
  or a dev-requirements file (per D12), CI leg (Glenn applies —
  token-blocked for workflows).
- **Acceptance:** `python3 -m unittest discover -s tests` green with
  the new tests; at least one previously-uncovered input class
  (empty/punctuation/Unicode slug, encoded traversal) exercised;
  hypothesis profiles fixed (`derandomize` / explicit seed) so the
  suite stays deterministic in CI.

#### Q2 — Forge ZIP pack/unpack round-trip test (highest ROI — the B4 class)

- **Branch:** `test/qa-forge-roundtrip`
- **Scope:** Run `forge_pipeline` on a fixed brief with procedural
  backends into a `tmp_path` dir; unzip the output of
  `studio_service/forge_pipeline.py:345`; assert every manifest entry
  exists with matching bytes and SHA-256; re-pack and assert
  stability; include the sprite `pack_manifest.json` round-trip (the
  B4 class — two packs in one run must not overwrite each other's
  manifest). No new dependency (stdlib `zipfile` + `unittest`).
- **Files:** `tests/test_forge_roundtrip.py` (new).
- **Acceptance:** Test fails if manifest entries collide or a file's
  bytes differ after unpack (verified by temporarily reintroducing
  the B4 overwrite in a scratch run, then reverting); passes on main.

#### Q3 — Mutation audit on the critical guards

- **Branch:** `test/qa-mutation-guards`
- **Scope:** Run `mutmut` (dev-only, gated on D12) over
  `studio_service/path_sandbox.py`, the REST auth/bind path in
  `studio_service/vault_rest_api.py`, and
  `studio_service/loudness.py`; triage every surviving mutant.
- **Files:** `tests/` additions for each killed mutant; a short
  mutation report (survived / killed / equivalent) committed under
  `docs/` or in the PR body.
- **Acceptance:** Every surviving mutant is either killed by a new
  test in this PR or documented as equivalent with a one-line reason;
  no equivalent-mutant claim without the reason written down.

#### Q4 — Golden values into the repo + a regenerate path

- **Branch:** `test/qa-golden-files`
- **Scope:** Move the inline goldens from
  `tests/test_shared_image_helpers.py:40-53` into version-controlled
  `tests/golden/*.json` files; add a regenerate script (e.g.
  `tools/regen_goldens.py` or a `--regenerate` flag) that re-captures
  them from the current code; remove the
  `~/workspace/vault-wt/p43-goldens.json` reference; keep the
  documented theme-normal-map drift note attached to the golden it
  covers.
- **Files:** `tests/golden/` (new), `tests/test_shared_image_helpers.py`,
  regenerate script (new).
- **Acceptance:** Goldens reproducible from a clean checkout with no
  worktree present; suite green; a deliberate golden change is a
  one-command regenerate + a diff a reviewer can read.

#### Q5 — Forge-output determinism test (two processes, fixed seed, byte compare)

- **Branch:** `test/qa-forge-determinism`
- **Scope:** Run the procedural forge twice in separate processes
  with the same brief and fixed seed; byte-compare the PNG and WAV
  outputs (not just the seed — `test_seed_determinism.py:51-68`
  already covers the seed). Any diff localizes the unseeded source;
  fix the leak in the same PR if it is in the forge path.
- **Files:** `tests/test_forge_determinism.py` (new).
- **Acceptance:** WAV outputs byte-identical; PNG outputs
  byte-identical on the procedural forge path, or the diff is
  diagnosed to a named unseeded source and fixed in-PR; the test
  becomes the regression test for the open "bootstrap PNG
  non-determinism" item at the forge layer.

#### Q6 — Ephemeral port for the REST smoke test

- **Branch:** `test/qa-ephemeral-port`
- **Scope:** `tests/test_rest_auth_bind.py:284-300`: bind port 0,
  parse the actual port from the server's `listening on http://…`
  line, and hit `/health` on that port. Keep the existing poll-loop
  wait and the `terminate()` + `wait(timeout=10)` teardown.
- **Files:** `tests/test_rest_auth_bind.py`.
- **Acceptance:** Suite green; two concurrent runs of the test no
  longer collide on 18787 (verified by running two instances at
  once).

#### Q7 — Measure branch coverage, then ratchet (do not set 80 first)

- **Branch:** `test/qa-coverage-ratchet`
- **Scope:** Install `coverage.py` as a dev-only tool (gated on D12
  for the dependency question; the measurement itself can be done
  locally first). Measure branch coverage of the 227-test suite,
  record the number, set `--cov-fail-under` to the measured floor —
  not to 80 — and record the ratchet rule in `docs/` or the test
  README. The CI gate half needs Glenn's browser (token-blocked for
  `.github/workflows/*`), like the other workflow drafts.
- **Files:** coverage config (new), docs note (new).
- **Acceptance:** A measured branch-coverage number exists and is
  written down; the fail-under floor equals that number; a follow-up
  raise is a separate, explicit decision.

#### Q8 — Flake-triage runbook + rerun / order-shuffle harness

- **Branch:** `test/qa-flake-triage`
- **Scope:** `docs/testing.md` (new) runbook: when a test flakes,
  quarantine it (skip + issue + owner + re-run count), never silently
  retry it in CI; plus a small runner (e.g. `scripts/rerun_suite.py`)
  that runs the suite 5× and once in shuffled order with a recorded
  seed. The shuffle half needs `pytest-randomly` or an equivalent
  unittest order-shuffler — gated on D12.
- **Files:** `docs/testing.md` (new), rerun script (new).
- **Acceptance:** 5 consecutive green runs and one shuffled-order
  green run recorded; any flake found during those runs is
  quarantined per the runbook, not retried silently.

### Amendments to existing plans (not new findings)

- **R2 (benchmark harness) — Pack 8 shape.** Add `tracemalloc`
  peak-RSS + top-10 allocation reporting to the harness; record the
  already-measured `verify_assets.py` baselines (6.21 s cold /
  1.74 s warm, 4-pack load) as the harness's first baseline numbers;
  the k6 smoke must target a test port (ephemeral or 18787-style),
  never production 8787/8790 — Pack 8's example port 8000 is a
  placeholder, and the Perf notes' 8787 production-port warning
  stands. The Godot orphan-node soak is OUT of the vault's Python
  scope: it needs a Godot runner and belongs to the S2 headless-load
  legs (local-model spec), not to R2.
- **R13 (MCP stdio worker threads, M6) — Pack 6 race test.** Add the
  test that proves the fix, not just the probe: run the black-hole
  slow call from the Track 1 repro and assert `ping` is answered in
  <1 s while the slow call is still running, and that the slow call
  still completes with the correct result. The decoder's row 16
  ("Single-slot guard or mutex fails under real load → Force
  simultaneous entry with `asyncio.Barrier` / TSan") ports here as
  `threading.Barrier` — there is no asyncio in the repo.
- **R16 (REST concurrency guard, m9) — Pack 6 concurrent-burst test.**
  Add a burst test against the live test server: N threads × slow
  forge call; assert overflow → 503 + `Retry-After`; assert in-flight
  calls complete. Model the harness on the verified-clean
  `test_daw_rpc_deadline.py` socketpair + daemon-thread shape. (The
  guard does not exist yet — R16 is unbuilt — so no race test can
  exist for it today; this amendment is the test half of R16.)
- **R23 (golden tool-selection eval, m5/m5c) — Pack 7 golden-set
  shape.** The eval set should be `tests/golden/forge_plan_cases.jsonl`
  (brief → expected tool sequence + expected plan fields), run
  against a deterministic mock LLM — never live Ollama (hermetic
  rule) — with per-case pass/fail and an aggregate score + CI
  threshold. Reuse the R5 stdout-purity gate inside the eval harness.
  The only `forge_plan` call in tests today is a single fixed brief
  at `tests/test_nits_sweep.py:215` (`plan =
  pipeline.forge_plan("brief", "App", "tactical")`) — no golden set,
  no scoring. Note: Recall@K is N/A for the forge (no retrieval, no
  vector store, no embeddings — the forge's LLM use is plan generation
  via `_ollama_chat`); the golden-set half is the whole of Pack 7
  that applies.

### Handbook corrections (verified against the notes and live)

- **C-Q1 — Pack 9's SHA pins re-verified live (gh api).**
  `actions/checkout` v4.2.2 =
  `11bd71901bbe5b1630ceea73d27597364c9af683`;
  `actions/upload-artifact` v4.6.2 =
  `ea165f8d65b6e75b540449e92b4886f43607fa02` — the same SHA the vault
  already pins. Both real. (The `setup-uv` SHA in the book remains
  unverified — do not copy it; same caveat as Track 6's C4.)
- **C-Q2 — Pack 10 decoder is a strict superset — verified by reading
  the table.** Notes §10.3 (lines 1294–1323): 20 rows; rows 1–13 are
  the 4-pack decoder preserved verbatim, rows 14–20 are new
  (Packs 4–9). No rows dropped, no rows generalised away. The new
  rows map directly onto this audit: row 14 = mutation/PBT (q1),
  row 16 = single-slot guard race (R13/R16 amendments), row 17 =
  golden JSONL Recall@5 (R23 amendment — Recall@K half N/A, see
  above), row 18 = k6 + tracemalloc soak (R2 amendment), row 20 =
  pytest-randomly + SHA-pinned CI (Q8/D12).
- **C-Q3 — 4-pack material retained and still valid.** Notes §10.5
  (line 1363) retains the Top 8 Golden Rules; §10.6 retains
  Templates A–C (discussed lines 1404–1451). Template C's pinning is
  superseded by Pack 9 §2's SHA-pinned template (notes line 1411) —
  carried, not re-derived. The book's internal contradiction is
  resolved in favor of Pack 9, as the handoff stated.
- **C-Q4 — Pack 8's numbers are templates, not baselines.**
  p95 < 150 ms is a template number, not a measured baseline; the k6
  example port 8000 is a placeholder. k6 must target a test port,
  never production 8787/8790.
- **C-Q5 — CI Truth Rule already satisfied on the live workflow.**
  Zero `continue-on-error` / `|| true` hits in `.github/` — the
  live `generate-assets.yml` cannot show a green checkmark over a
  failed step. (The forge-check v2 draft is Track 7's file; only the
  live workflow was verified here.)

### Verified clean (checked, not assumed — do not re-open)

- **The `time.sleep` calls in tests are fake-server simulation, not
  flakiness.** `tests/test_daw_rpc_deadline.py:43,46` sleep inside the
  fake DAW server thread (`delay` between chunks, `hold` for the
  black hole) — deliberate, and the client side uses socketpair +
  deadlines.
- **The REST smoke wait is the honest pattern.**
  `tests/test_rest_auth_bind.py:296-298` polls with a 15 s wall-clock
  deadline and `readline()`, not a fixed sleep; teardown is
  `proc.terminate()` + `proc.wait(timeout=10)` in `finally`.
- **Threading in tests is fake servers only.**
  `tests/test_nits_sweep.py:333`, `tests/test_error_envelope.py:213`,
  `tests/test_config_hygiene.py:92` spin a `ThreadingHTTPServer` /
  socketpair server on a daemon thread; `test_daw_rpc_deadline.py`
  the same. Zero `Barrier`, zero `ThreadPoolExecutor`, zero
  `concurrent.futures` anywhere in `tools/` + `studio_service/` +
  `tests/`.
- **Tests write nothing into the repo tree.** Grep finds no
  `generated_bundles` writes in `tests/`; repo-file accesses in
  tests are reads (`audio/cue_sheet.json`,
  `tacplanshooter/audio/packed/audio_bus_layout.tres`,
  `requirements.txt`). The hermetic rule from the 4-pack load
  (socketpair + mocked Ollama/TCS, `tmp_path`, REST smoke on a test
  port) still holds.
- **Suite shape:** 227 test methods across 26 test files
  (+ `__init__.py`), stdlib `unittest` only, no `conftest.py`.

### N/A / out of scope (stated explicitly)

- **Packs 1–3:** unchanged from the 4-pack — NOT re-audited, per the
  brief.
- **Pack 5 visual regression (Paparazzi / Playwright screenshot
  diffs):** no Godot test harness exists in the vault; visual diff
  belongs to the S2 headless-load legs (local-model spec), not to a
  Python test. The golden-file half of Pack 5 is q2/Q4.
- **Pack 6 asyncio / TSan rows:** zero `asyncio` in the repo; the
  Barrier shape ports as `threading.Barrier` inside the R13/R16
  amendments, not as a standalone plan.
- **Pack 7 Recall@K / RAG eval:** no retrieval in the forge (no
  vector store, no embeddings). Golden-set half only → R23
  amendment.
- **Pack 8 k6 as a standalone plan:** folded into R2 (amendment), not
  a Q-plan. Zero `tracemalloc|k6|locust|pytest-benchmark` hits today
  (verified).
- **Pack 9 pytest-socket / MSW:** no pytest, no browser tests; the
  hermetic rule is already enforced by socketpair + mocks.
- **Pack 9 `uv` half:** D10 (pip → uv) — a decision, not a finding;
  unchanged by this track. Q7's coverage install and Q1/Q3's
  hypothesis/mutmut installs are dev-only and are covered by the new
  D12, not by D10.

### Decisions (new — all Glenn's, none decided)

- **D12 — Test-runner + dev-dependency policy.** Adopt pytest +
  hypothesis + coverage + mutmut as dev-only dependencies (CI +
  local dev, never the runtime or the shipped artifact), or stay
  stdlib-`unittest`-only and hand-roll the same shapes?
  Evidence: `tests/__init__.py` declares "Stdlib unittest only —
  no pytest dependency (P37 owns dependency declarations)";
  `requirements.txt` lists only `numpy==1.26.4` and
  `Pillow==10.2.0`. Q1, Q3, Q7, and the shuffle half of Q8 are
  gated on this decision. Recommendation (not a decision): adopt
  the four tools as dev-only — they do not touch the runtime, the
  forge outputs, or the shipped artifact, and the stdlib-only
  runtime stays intact. The D8 cross-PR flag is now six-way
  (#48 → #49 → #50 → #51 → #52 → #53); the build order above
  assumes the chronological merge order.

### Track note

- Testing/QA 10-pack lens: 0 BLOCKER, 1 MAJOR, 4 MINOR new
  (q1–q5) + 8 draft Q-plans (Q1–Q8) + 4 amendments (R2, R13, R16,
  R23) + 1 new decision (D12) + D8 updated to six PRs. Light fit as
  briefed — Packs 4–9 only — but real: the missing ZIP round-trip
  test is the test that would have caught a BLOCKER-class defect
  (B4), and the PBT/mutation gap is the only place in the report
  where the suite's 227 example tests have no systematic
  edge-case coverage at all. Head verified `aacdbe0`, tree clean
  before and after all reads; nothing was run that writes into the
  repo tree. (Note: two MEMORY.md watcher diffs arrived mid-track —
  other chats' IndiOSINT work, unrelated to this track; no action
  taken.)

---

## Docker / DevOps 10-pack lens (Track 9)

**Baseline:** main `aacdbe0`, same head as Tracks 1–8. **Date:** 5 Dec 2026. **Scope:** Docker / DevOps masterbook notes (1,215 lines, rewritten in place from 469; source `docker_devops_complete_masterbook_0_7kkb.pdf`, 21 pp, no date/version/metadata). Fit is MEDIUM by design — Packs 1 (multi-stage images), 3 (caps / log rotation in CI), 9 (CI shape for a forge-image job) only. The book itself lives in this repo as draft PR #54 — see the updated cross-PR flag (eight PRs now collide on `docs/handbooks/README.md`).

**Track 9 contribution: 0 BLOCKER, 0 MAJOR, 2 MINOR (k1, k2)** — verdict counts updated in the header (12 MAJOR, 36 MINOR). Both findings are new; nothing here duplicates the Git/CI-CD load's workflow drafts, W2/W3, R2, or R29. No file was modified, no branch checked out, no PR opened, no merge. Repo verified clean at `aacdbe0` before and after all reads.

### MINOR findings (2)

#### k1 — No `timeout-minutes` on any job or step in the live workflow or either draft (Pack 3 §3.2 caps)

Pack 3 §3.2 caps RAM, CPU, and log size per container — the CI-side analog is a per-job/per-step `timeout-minutes`, and the vault has none anywhere. Grep for `timeout-minutes` across the live `.github/workflows/generate-assets.yml` (47 lines, read in full), the forge-check v2 draft, the generate-assets v2 draft, and the release.yml draft → **zero hits**. Without one, GitHub's default applies: **360 minutes per job**. The cost bound is what makes this real rather than cosmetic: Rule 12 caps CI at **2,000 min/month**, so a single hung run can eat up to **18% of the month**. The hung-step shape is plausible in all three files: the forge-check draft runs the MCP self-test (measured ~107 s) and the full 227-test suite; the release draft runs a full procedural forge (its own comment says ~35–110 s) plus the same gate; the live workflow runs `tools/bootstrap_vault.py`, whose runtime was never baselined on this VM (it writes into the tree, so it could not run under the read-only constraint). No step is *known* to hang forever in code — the probes all carry timeouts — but nothing bounds a stuck step, and the forge-check draft already has the *log* half of Pack 3 (failure-log artifact, `retention-days: 7`, `set -o pipefail`) while the *caps* half is entirely absent. → **K1**

#### k2 — No containerized form of the forge at all (Pack 1 / Pack 10 Blueprint A)

The vault has **zero Docker files** — `find` for `Dockerfile*` / `.dockerignore` / `docker-compose*` / `compose.y*ml` returns nothing — and the forge runs only as bare-metal source (two stdlib servers + a CLI) on the laptop. The image shape is fully determined by existing code, so this is a spec with known blockers, not a research question. Entry points: `studio_service/vault_rest_api.py:309` `main()` (`--host`/`--port` flags over the config defaults `127.0.0.1:8787`, `foundry_config.py:92-93`); `tools/audio_studio_mcp_server.py:298` `main()` (stdio by default, `--http --host --port` for the 8790 endpoint); `studio_service/forge_pipeline.py:409` `main()` (argparse CLI: `--brief/--app/--package-id/--genre/--backend/--output`). Runtime deps are wheels-only (`numpy==1.26.4` + `Pillow==10.2.0`), so the base is `python:3.12-slim` — the vault's verified version (build VM 3.12.3, forge-check draft pins 3.12), **not** the hub's `python:3.14-slim` (the notes' Template 1 edit is hub-specific; do not copy that pin). Two containerization blockers are already in code and the spec must design around them: (1) **no SIGTERM handler in either server** — zero `signal.` hits repo-wide; both `main()`s catch `KeyboardInterrupt` only (`vault_rest_api.py:342-346`, `audio_studio_mcp_server.py:318-323`), so `docker stop` kills a mid-forge run with no drain and no WAL flush (the R29 lease is the recovery once it exists; until then a killed forge is a lost forge and the client retries); (2) **the Windows-path reality** — `tcs_repo_dir` defaults to `C:\Toxic Creationz Studio` on Windows and `""` on POSIX (`foundry_config.py:84`, `_platform_default` G2), so a Linux image must take the TCS/Ollama/ComfyUI endpoints as env vars, not defaults — the image is a different deployment shape from the laptop run, and the spec must say so. The localhost rule is already satisfied by default (both servers bind `127.0.0.1`); inside a container the REST API must bind `0.0.0.0` with the host mapping to `127.0.0.1` (the `--host` flag already supports this, and the M21 warning fires if no key is set) — and **8790 must not be published on the host by default** (M3/R7: the MCP `--http` endpoint has no auth at all; stdio via `docker exec` is the container's MCP surface until R7 lands). Severity is MINOR: nothing is containerized today, so this is a missing distribution form with known blockers, not a defect — same shape as w3. → **K2** (spec), **K3** (CI job, after K2, gated on D13)

### Docker-lens PR plans (draft plans only)

#### K1 — Add `timeout-minutes` to all three workflows (k1)

- **Branch:** none — deliverable is a draft file at `~/workspace/your_files/godot4-asset-vault-workflow-timeouts.md` (exact lines + placement for all three files) for Glenn to apply via browser; workflow files are token-blocked from this VM.
- **Scope:** job-level `timeout-minutes: 15` on the forge-check job, `30` on the release job, `30` on the live generate-assets job (confirm the live value against CI run history — bootstrap's runtime was never baselined here); step-level `timeout-minutes: 10` on the MCP self-test step in both drafts (measured ~107 s) and `5` on the release draft's forge-build step (measured 35–110 s). Each cap is ~3–6× the measured runtime, so a green run never trips one.
- **Files:** the draft file only (edits the live `.github/workflows/generate-assets.yml` + the two drafts when applied).
- **Acceptance:** YAML-valid after Glenn applies it; a deliberately hung step (`sleep 999`) is killed at the cap instead of running to GitHub's 360-min default; no cap is below 3× its step's measured runtime.

#### K2 — Forge image spec: multi-stage Dockerfile + `.dockerignore` (draft files) (k2)

- **Branch:** none — deliverables are draft files at `~/workspace/your_files/Dockerfile.forge` + `~/workspace/your_files/.dockerignore.forge` for Glenn to place at the repo root (placement is his call; the files are not workflow files, so they could also land via a normal PR once he approves the spec).
- **Scope:** Pack 1 multi-stage, `python:3.12-slim` throughout. Stage 1 builder: `pip wheel` numpy + Pillow from `requirements.txt` (cache-mount shape per Pack 4 §4.1 — `# syntax=docker/dockerfile:1.7` as line 1, `--mount=type=cache,target=/root/.cache/pip`, and NO `--no-cache-dir` where the cache mount is used). Stage 2 runtime: non-root `USER appuser`, wheels-only install (no build-essential — both deps ship cp312 wheels), `COPY` only what the forge reads at runtime (`tools/`, `studio_service/`, `requirements.txt`, `packs.json`, vendored packs — audit the read set in the PR; `generated_bundles/` is output, never baked in). Exec-form CMD `["python", "-m", "studio_service.vault_rest_api", "--host", "0.0.0.0", "--port", "8787"]` (REST is the default entrypoint; the MCP server runs via an override command, `python tools/audio_studio_mcp_server.py`, since `tools/` is not a package). Env: `VAULT_API_HOST`/`VAULT_API_PORT`, `VAULT_API_KEY` (secret — passed at run, never baked in), `IMAGE_API_URL`, TCS/Ollama/ComfyUI endpoints as env vars (Linux image cannot use the Windows defaults). Volumes: `generated_bundles/` as a named volume or bind mount, never a layer. Ports: publish 8787 to `127.0.0.1` only on the host; do NOT publish 8790 by default (M3/R7 — see k2). Logging: `json-file max-size: 10m, max-file: 3` in the run/compose example (Pack 3 §3.2). Graceful shutdown: exec-form CMD + a SIGTERM handler in both servers (or `STOPSIGNAL` + `stop_grace_period`) so `docker stop` drains in-flight forges and flushes the R29 WAL once it exists. `.dockerignore`: `.git`, `.env`, `__pycache__`, `.venv`, `generated_bundles/`, `*.db`, `*.sqlite*`, `.godot/`, `docs/` (audit in the PR — the forge reads no docs at runtime). S2-runner variant (see the amendment below): the spec records the Godot 4.4+ headless stage/sibling image that makes the S2 legs runnable in CI; the forge-only image does not include Godot and must not be bloated by default.
- **Files:** draft `Dockerfile.forge` + `.dockerignore.forge` under `~/workspace/your_files/`; spec notes in the PR body.
- **Acceptance:** `docker build -f Dockerfile.forge .` succeeds; the image runs the REST API and answers `/health` on a mapped port; a procedural forge run inside the container produces a ZIP + manifest identical in shape to a bare-metal run; `docker stop` terminates within the grace period without a corrupt output (no partial ZIP at the deliverable path once R20/R21 land — until then, the residual is noted in the spec); the image contains no `.env`, no `*.db`, no `.git` (verify with `docker history` + a file listing). **Sequencing note:** after R20/R21 (atomic writes) so a killed forge cannot leave a partial deliverable; the spec is writable before them with the residual noted.

#### K3 — Forge-image CI job, Pack 9 shape (k2; after K2; gated on D13)

- **Branch:** none — deliverable is a draft workflow file at `~/workspace/your_files/godot4-asset-vault-forge-image-workflow.yml` for Glenn to apply via browser (token-blocked).
- **Scope:** `docker/build-push-action` job on `ubuntu-latest` (pinned runner per W2d), SHA-pinned actions — checkout `11bd7190…` (v4.2.2), setup-buildx-action `b5ca5143…` (v3.10.0), build-push-action `26343531…` (v6.18.0), all three re-verified real this track (re-verify at build time — both docker actions were ~6–9 months old in Dec 2026) — with `cache-from/to: type=gha`; `push: false` + `load: true` on PRs (push to GHCR only on tags, and only if D13 approves publishing — otherwise `load: true` + smoke test only); hadolint + trivy gates (`--severity HIGH,CRITICAL --ignore-unfixed --exit-code 1`); smoke test that boots the image and hits `/health` on 8787 (**not** `/healthz` — C7; the book's smoke-test paragraph says `/healthz`, Glenn's endpoint is `/health`); `timeout-minutes` per K1's values; `paths:` filter (Dockerfile + `tools/` + `studio_service/` + `requirements.txt`); `concurrency: cancel-in-progress: true`; `permissions: contents: read` (+ `packages: write` only on the tag-push publish leg). Explicitly NOT included: `push: true` on PRs; `:latest` tags (digest or versioned tags only); a distroless base (breaks a curl healthcheck — C8; the K3 smoke test runs from the runner, so no in-image curl is needed, and no `HEALTHCHECK` goes in the image unless a Python probe is added).
- **Files:** draft workflow file only.
- **Acceptance:** YAML-valid; a PR touching the Dockerfile gets a built image + trivy gate + passing `/health` smoke test; a tag push publishes a digest-pinned image to GHCR (only if D13 approves); the job fails when trivy finds a HIGH/CRITICAL CVE (demonstrate with a deliberately vulnerable base tag on a scratch run).

### Amendments to existing plans (no new findings)

**Amendment to R29 (M2, async jobs) — jobs.db backup must use `.backup` / `VACUUM INTO`, never a raw tar/cp of the live WAL (Pack 8 C11).** The R29 amendment (Track 6) gives the registry its durable shape (SQLite WAL at `generated_bundles/jobs.db`, lease, DLQ). Pack 8's rule adds the backup half: any backup/restore runbook for `jobs.db` must use `sqlite3 .backup` or `VACUUM INTO` — a raw `tar`/`cp` of the live WAL-mode files while the server runs can be silently corrupt (the same rule the SQL book states for the hub's rules DB, and the Docker notes' C11). The vault has zero `sqlite3` imports today, so this is future-shape only: no backup code exists to fix, and R29 must not add a backup command speculatively — the amendment is one line in R29's acceptance: the job registry's backup/restore path, when it is written, uses `.backup`/`VACUUM INTO`, and the PR includes a restore test (spin up a throwaway registry from the backup and read a job back). Also: the R29 worker should handle SIGTERM by releasing its lease, so `docker stop` on a containerized forge does not leave a job stuck until lease expiry — the lease already bounds the damage; the handler is the graceful path.

**Amendment to the S2 legs (local-model spec, not an R-plan) — the Dockerized headless-Godot image is the S2 runner shape.** The S-spec's S2 legs (`godot --headless --import` from the repo root, plus `godot --headless --script tools/godot_load_check.gd`) assume a Godot 4.4+ headless binary on the machine — the spec itself records the build VM had none (`which godot godot4 zipalign` empty). K2's spec records the S2-runner variant (Godot headless binary in a third stage or a sibling image) as the mechanism that makes the S2 legs runnable in CI or on any machine without a local Godot install. No change to the S2 legs themselves; the variant is documented in K2's spec, not built here.

### Handbook corrections verified (Docker book, vault-relevant)

- **C-K1 — Pack 9's three SHAs are all REAL, tag-matched (re-verified live via `gh api` this track).** `actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683` = v4.2.2 ("Prepare 4.2.2 Release (#1953)"); `docker/setup-buildx-action@b5ca514318bd6ebac0fb2aedd5d36ec1b5c232a2` = v3.10.0; `docker/build-push-action@263435318d21b8e681c14492fe198d362a7d2c83` = v6.18.0. All three resolve to their tags. Caveat carried from the notes (C2): correct-per-book, not newest — both docker actions were ~6–9 months old as of Dec 2026; re-verify the current release before pinning. This is the fourth book in a row whose printed SHAs check out (Git, QA, now Docker — plus the Python API book's checkout pin).
- **C-K2 — Pack 10 decoder is a strict superset — verified by reading the table** (notes §10.2): 23 rows; rows 1–13 are the 4-pack decoder (multi-stage, `.dockerignore`, exec-form CMD, `service_healthy`, named volume, `host.docker.internal:11450`, `127.0.0.1` binding, GPU capabilities, Caddy `reverse_proxy`, log rotation, OOMKilled, `builder prune`), rows 14–23 are new (cache mounts, secret mounts, buildx multi-arch, compose watch, profiles, `.wslconfig`, mkcert, tailscale/cloudflared, `service_completed_successfully`, hadolint/trivy/SHA pin). No rows dropped. (The 4-pack comparison itself is the notes' own row-by-row claim, not re-derived — the 4-pack notes were not re-read this track.)
- **C-K3 — Pack 8's sqlite3 backup row is the live rule for the vault's future SQLite store (C11).** "Never raw-tar a live SQLite WAL — use `.backup` / `VACUUM INTO`." The vault has zero `sqlite3` imports today; the only SQLite store is R29's planned `jobs.db` WAL queue — carried as the R29 amendment above, not a finding. The book's own example command is broken for Glenn's hub (C3: no service named `api`, no `sqlite3` CLI in the hub image) — that correction is hub-side and does not touch the vault; the Python one-liner form is the portable shape.
- **C-K4 — `/healthz` is wrong for Glenn, third book in a row (C7).** Pack 8 §8.3, Pack 9 §9.2 prose, Pack 10 Template 3 + Golden Rule 8 all say `/healthz`. The vault's endpoint is `/health` (`vault_rest_api.py:115-117`, trivial ok — Track 6 verified). Any future forge-image smoke test (K3) hits `/health`, not `/healthz`.
- **C-K5 — The 4-pack's zero-GHA-content note still holds.** The book has no CI pack; the Git/CI-CD book owns CI shape. Pack 9 here is Docker-in-CI only (buildx/build-push/trivy/smoke test), not general CI — no G-plan territory re-audited. The vault's live workflow (`generate-assets.yml`, 47 lines) has zero Docker hits, so a forge-image job is new work (K3), not a modification.
- **C-K6 — Base pin: the vault is `python:3.12-slim`, not the hub's `python:3.14-slim`.** The notes' Template 1 edit ("base is `python:3.14-slim`, NOT `python:3.12-slim`") is hub-specific. The vault's verified version is 3.12 (build VM 3.12.3; forge-check draft pins 3.12). K2's spec pins `python:3.12-slim` (+ digest at build time per Pack 9). Do not copy the hub's pin into the vault image.

### Verified clean (checked, not assumed — do not re-open)

- **Both servers are loopback-bound by default** (Track 6 verified; carried). REST: `VAULT_API_HOST` default `127.0.0.1` (`foundry_config.py:92`); MCP `--http`: `--host` default `127.0.0.1` (`audio_studio_mcp_server.py:307`). The book's localhost rule is satisfied by default on both surfaces; the container caveat (bind `0.0.0.0` inside, map to `127.0.0.1` on the host) is part of K2, not a new finding.
- **No secrets in the image's build context.** Zero tracked `.env` files (`git ls-files | grep -i .env` → empty); the REST API key is env-only (G5 verified clean). The `.dockerignore` in K2 excludes `.env`, `generated_bundles/`, `*.db`, `.git` regardless — defense in depth, not a fix for a leak.
- **The forge-check draft already has the log half of Pack 3.** Failure-log artifact (`retention-days: 7`), `set -o pipefail` on every tee step, `GITHUB_STEP_SUMMARY`. Only the caps half (`timeout-minutes`) is missing — that is k1/K1.
- **The live workflow's Pillow-unpinned install is the Git/CI-CD load's known open state** (Track 5 carried it; the v2 draft fixes it, unapplied). Not a Docker finding, not re-reported.
- **No `godot` binary is invoked anywhere in the vault.** The `godot` hits in code are comments/docstrings (repo name, Godot project conventions); zero subprocess/exec calls to a Godot binary. The S2/S1 headless legs are spec-only (local-model spec) — K2's S2-runner variant is the first mechanism that would run them anywhere.
- **PR #54 verified via `gh`** (this track): draft, open, head `docs/handbooks-docker-devops-10pack-2026-12-04`, adds `docs/handbooks/README.md` (11 lines) + `docker_devops_complete_masterbook_0_7kkb.pdf`. **PR #55 also verified** (seen in the open-PR list while checking #54, then confirmed via `gh`): draft, open, head `docs/handbooks-local-ai-10pack-2026-12-04`, adds `docs/handbooks/README.md` (**13 lines**) + `local_ai_complete_masterbook_3_ib7k.pdf`. **Eight handbook PRs now collide** (see cross-PR flag); suggested order #48 → #49 → #50 → #51 → #52 → #53 → #54 → #55.

### N/A / out of scope (stated explicitly)

**Docker lens:**
- Pack 2 Compose networking/volumes/GPU: N/A — no compose file exists in the vault; no Postgres, no Ollama service, no GPU anywhere Glenn owns (Latitude CPU-only, Moto G has no NVIDIA GPU). The `host.docker.internal:11450` escape hatch is a Pathfinder compose concern, not a vault one. `profiles: ["gpu"]` is inert (notes C13/C14).
- Pack 5 profiles/watch/secrets: N/A — no compose stack to profile or watch; no file-based `secrets:` surface. The `develop.watch` shape has no vault code to sync (the forge is source-run, not containerized).
- Pack 6 WSL2/disk/GPU: N/A as repo config — host config, not repo config. No `.wslconfig` exists in any repo (notes); the book's numbers do not fit the Latitude (C5) and the relocation moves the wrong distro (C4) — both hub/laptop concerns, not vault findings. The vault's only echo is the Windows-path default in `foundry_config.py:84`, already handled by `_platform_default` (POSIX gets "").
- Pack 7 Tailscale/mkcert/tunnels: N/A — no browser client, no public exposure, both servers loopback-only. Tailscale Serve is the Pathfinder book's D2 decision, not a vault one. Cloudflared is public internet — never for the forge without auth (M3/R7 first).
- Pack 8 Dozzle/cAdvisor/migrations: N/A — no compose stack to observe; no Alembic (zero hits, Track 6); no Postgres. The applicable Pack 8 slices are the `.backup` row (R29 amendment above) and the SIGTERM grace rule (folded into K2's spec, not a separate finding — zero `signal.` hits repo-wide, both servers catch `KeyboardInterrupt` only).
- Pack 9 distroless/rootless/multi-arch: N/A as adoptions — no image exists to harden. Distroless would break a curl healthcheck (C8, hub-side); multi-arch is inert (amd64-only world, C14); rootless/Podman has no Windows Desktop equivalent that fits Glenn's flow. The applicable Pack 9 slices are the SHA pins (C-K1) and the CI job shape (K3).
- Pack 3 reverse proxy (Caddy/Nginx): N/A — no browser/phone client for the forge; the spoke is native Kotlin talking to the hub directly (Pathfinder), and the vault serves local agents/CLI. No proxy to add.
- Pack 4 cache mounts/secrets as CI: N/A as a change — the forge-check draft already has `cache: "pip"` on setup-python (the CI analog of the BuildKit cache mount); the `--no-cache-dir` in its install step is correct alongside the setup-python cache. The BuildKit `--mount=type=cache` shape itself only exists once a Dockerfile does (K2).
- Pack 10 Blueprints B/C: N/A — B is the GPU workstation (inert), C is edge HTTPS (no browser client). Blueprint A is K2; Blueprint D's backup/log slices are the R29 amendment + K1.

### Decisions (new — all Glenn's, none decided)

- **D13 — Spec, build, and publish a vault forge image? (book's D10, renumbered — the report's D10 is pip → uv).** Pack 1 multi-stage image (`python:3.12-slim`, non-root, exec-form CMD) for (a) running the forge services (REST 8787 + MCP stdio/`--http` 8790) and (b) headless `godot --headless` export runs (S2 legs + S1). K2 (the spec + draft files) is buildable without this call; K3 (the CI job) and any push to GHCR are gated on it. Sub-questions: publish to GHCR (like the hub's `ghcr.io/ghostman612/pathfinder_god-hub`) or local-only builds? Include the Godot headless stage in the same image or a sibling image? Recommendation (not a decision): spec it (K2), decide the publish half after the spec exists — the spec costs nothing to write and the image is the only way the S2 legs ever run in CI.

### Track note

- Docker / DevOps track: 0 BLOCKER, 0 MAJOR, 2 MINOR new (k1 timeout-minutes, k2 no forge image) + 3 draft K-plans (K1 timeouts, K2 image spec, K3 image CI job) + 1 R-plan amendment (R29 `.backup` rule) + 1 S-spec note (S2-runner variant) + 1 new decision (D13 forge image) + cross-PR flag updated to eight PRs. Medium fit as briefed — Packs 1, 3, 9 only — but real: the timeout gap is the only uncapped cost in CI against a 2,000 min/month cap, and the image spec is the only path that makes the Godot headless legs runnable anywhere. Head verified `aacdbe0`, tree clean before and after all reads; nothing was run that writes into the repo tree. (Note: MEMORY.md watcher diffs arrived mid-track — other chats' LexiForge/Tagger/Pathfinder work, unrelated to this track; no action taken.)

## Local AI 10-pack lens (Track 10)

**Repo:** GhostMan612/godot4-asset-vault. **Head audited:** `aacdbe0`
(`chore(nits-sweep): fix or document the P45 minors`), verified via
`git log --oneline -1` + `git status -sb` before reading and again after;
tree clean on `main`, `origin/main`, before and after all reads. Read-only
track: no repo file modified, no branch checked out, no commit/push/PR.

**Lens:** `~/workspace/research_notes/local-ai-master-handbook-notes.md`
(1,509 lines, read in full), source PDF
`local_ai_complete_masterbook_3_ib7k.pdf` (24 pp, no
date/version/metadata). **In scope ONLY:** the NEW Packs 4–9 and the revised
Pack 10 gallery. Packs 1–3 are reproduced VERBATIM from the 4-pack and were
NOT re-audited. The consolidated report
(`godot4-asset-vault-perf-mcp-lens-audit-2026-12-04.md`, 1,207 lines, read
in full) was NOT duplicated: where this lens strengthens an existing
R/T/W/A/G/Q/K plan it is recorded as an AMENDMENT, not a new finding.

*Folded into this report 5 Dec 2026 after Track 9 landed. Track 10 adds no new vault decision (the book's D9/D10 are cross-repo; see below). Track 10's full findings file remains at `~/workspace/your_files/godot4-asset-vault-local-ai-lens-track10-findings.md`.*

### Verdict contribution

**0 BLOCKER, 0 MAJOR, 2 MINOR.** Light fit, as briefed — but real: the
vault's two LLM JSON paths enforce "valid JSON" only, never a schema
(Pack 6's direct upgrade, named in the notes themselves), and its one
model download — Diffusers weights, multi-GB — has no revision pin and no
SHA-256 gate (Pack 8's exact shape). Both gaps are bounded by real
mitigations already in code (strict post-parse + deterministic fallback;
procedural fallback on any backend failure), hence MINOR, not MAJOR.

**Header-count updates applied at fold-in** (consolidated report was
0 BLOCKER / 12 MAJOR / 36 MINOR after Track 9):

- BLOCKER: 0 (unchanged)
- MAJOR: 12 (unchanged)
- MINOR: 36 → **38** (+2: l1, l2)
- Plans: 53 → **55** (+2: L1, L2)
- Decisions: 13 (unchanged — the book's D9/D10 are cross-repo; see below)

**Build-order position at fold-in:** L-plans go after Q8, before G6: `… → Q8 → L1 → L2 → G6 → K1 → K2 → K3 → R30` (K-plans ride after G6 per Track 9). L1 and L2 are independent of the chain and of each other (L1 first: it touches the LLM paths the forge uses on every run; L2 is a config pin). G6 stays last among the G/Q group. The R23 amendment rides with its host plan.

**Eight-way cross-PR flag (D8 update):** PR #55 verified live via `gh api`
— draft, open, head `docs/handbooks-local-ai-10pack-2026-12-04`,
adds `docs/handbooks/README.md` (13 lines — note: 13, not 11 like
#51–#54) + `local_ai_complete_masterbook_3_ib7k.pdf`. EIGHT handbook PRs
now collide on `docs/handbooks/README.md` (it does not exist on main, so
only the first-merged applies cleanly). Suggested order, chronological:
**#48 → #49 → #50 → #51 → #52 → #53 → #54 → #55.**

### Findings

#### l1 — MINOR — No sampler-enforced JSON schema on either LLM JSON path; both enforce "valid JSON" only, then rely on post-parse validation (Pack 6 §6.1)

Evidence (all verified in code):

- `_ollama_generate` (`tools/audio_studio_tools.py:159-200`, the cue-sheet
  path) sends Ollama's legacy JSON mode:
  ```python
  "format": "json",
  ```
  (`:185`). That constrains the output to valid JSON — it does NOT
  constrain it to a schema. No `response_format`, no GBNF grammar, no
  `strict`, no `additionalProperties: false` anywhere on this path.
- `_ollama_chat` (`studio_service/android_apk_bundle.py:111-160`) sends
  the OpenAI-compatible shape when `json_mode=True`:
  ```python
  payload["response_format"] = {"type": "json_object"}
  ```
  (`:144`). Again valid JSON only — `json_object` is not `json_schema`.
  Both JSON call sites use it: plan expansion
  (`studio_service/image_forge.py:120`, `json_mode=True`) and palette
  (`android_apk_bundle.py:216`, `json_mode=True`). The SVG-emblem call
  site (`:319`) correctly passes no `json_mode` — it wants free text,
  not JSON.
- Pack 6 §6.1 is the direct upgrade, and the notes name this call
  explicitly (§11.2, vault fit): "`response_format: json_schema` as the
  direct upgrade for `_ollama_generate`'s structured JSON (`:159-174` —
  check whether it uses sampler enforcement or post-parse validation)".
  Answer: **post-parse validation, not sampler enforcement.** The
  post-parse half is real and strict — `_parse_llm_json_object`
  (`android_apk_bundle.py:160-186`, M28) accepts plain JSON, a fenced
  ```` ```json ```` block, or first-`{` to last-`}` and returns `None`
  otherwise, so the caller falls back to the deterministic plan and
  records `llm_error: "json_parse_failed"`; palette keys go through the
  shared hex validator (M27 — an LLM-invented `"#GGGGGG"` keeps the
  default color); cue sheets go through `_sanitize_cues` (drop, not
  remap). So the failure mode today is graceful degradation to
  deterministic output, not corruption — hence MINOR. What the schema
  would add: the model physically cannot emit a wrong key, a wrong
  type, or a missing required field, so the fallback triggers only on
  transport/model failure, not on well-formed-but-wrong JSON.
- The repo-wide `response_format` / `"format":` inventory confirms
  there is no third JSON path: the only other hits are the image API's
  own `"response_format": "b64_json"` (`image_forge.py:244`) and the TCS
  bridge's `"format": "wav"` (`tcs_audio_bridge.py:465`) — neither is an
  LLM call.

Plan: L1 (schema enforcement on both paths). Related: the R23 golden
eval amendment below (the eval asserts schema-conformant outputs).

#### l2 — MINOR — Diffusers model download has no revision pin and no SHA-256 gate; weights are trust-on-first-use (Pack 8 §8.1)

Evidence:

- `tools/local_image_backend.py:167-171`:
  ```python
  pipe = AutoPipelineForText2Image.from_pretrained(model_id, torch_dtype=dtype)
  ```
  with `model_id` defaulting to `stabilityai/sdxl-turbo`
  (`LOCAL_DIFFUSERS_MODEL`, `:215`). No `revision=` argument, no
  SHA-256 verification, no recorded digest anywhere in the vault. Zero
  `revision` hits in `local_image_backend.py` / `image_forge.py`.
  `from_pretrained` downloads multi-GB weights from HuggingFace Hub on
  first use into `~/.cache/huggingface`, outside the vault; a
  `main`-branch update to `stabilityai/sdxl-turbo` changes forge outputs
  with no record beyond the `model_id` string (which IS returned in the
  image meta — `image_forge.py:294-310` wrapper returns `model_id` —
  but not the weight digest or revision). This is Pack 8 §8.1's shape
  (Range resume + SHA-256 + atomic rename + fail-closed) with none of
  the vault-side discipline: no pin, no gate, no record.
- **Fail-closed half: SATISFIED, not a gap.** `generate_image`
  (`studio_service/image_forge.py:416-424`) wraps every backend call in
  try/except and falls back to `_procedural_image`, recording
  `source: "procedural_fallback(<error>)"` in the returned dict. A
  failed Diffusers download degrades to a procedural image, never
  crashes the forge, and the caller sees the fallback in `source`.
- **Impact bounds, stated honestly:** the model is operator-configured
  (env var, not a caller argument); the download happens once per
  machine, then the HF cache serves it; transport integrity is
  huggingface_hub's own (ETag/LFS checks inside `hf_hub_download`) —
  the vault's gap is the missing pin + missing record, i.e. silent
  weight drift, not corruption in transit. This is the vault's ONLY
  Pack 8 surface: zero GGUF downloads, zero Whisper-model downloads
  anywhere in the vault (the Tagger owns those); the ComfyUI
  checkpoint (`COMFYUI_CHECKPOINT`, `sd_xl_base_1.0.safetensors`) is a
  local file the vault never downloads. Hence MINOR.
- Test coverage is backend-selection only
  (`tests/test_image_backend_env.py:49-50` asserts `choose_backend`
  returns `"diffusers"`; `tests/test_sheet_image_backend_chain.py`
  asserts the backend enum) — no test exercises `from_pretrained`
  (torch/diffusers are not installed on this VM), so the L-plan's
  acceptance is mock-based here, with the live leg riding S3.

Plan: L2 (revision pin + recorded digest).

### L-plans (draft plans only — build decision is Glenn's)

#### L1 — Enforce JSON schemas at the sampler on both LLM JSON paths

- **Branch:** `fix/ollama-json-schema-enforcement`
- **Scope:** `_ollama_generate` — pass the cue-sheet JSON schema as
  Ollama `format` (Ollama accepts a full schema object as `format`,
  not just `"json"`); `_ollama_chat` — when `json_mode=True`, pass
  `response_format: {"type": "json_schema", "json_schema": {"name": ...,
  "strict": true, "schema": {...}, "additionalProperties": false}}`
  with a per-call-site schema (plan, palette, cue-sheet — shared schema
  module or per-site literals, PR picks one). Keep the M28 strict
  post-parse + per-field validators + deterministic fallback untouched
  (defense in depth — the schema is the first gate, not the only gate).
- **Files:** `tools/audio_studio_tools.py`, `studio_service/android_apk_bundle.py`,
  `studio_service/image_forge.py` (call sites pass their schemas),
  tests (mock-Ollama tests asserting the outgoing payload carries the
  schema on both paths).
- **Acceptance:** outgoing payloads carry the schema on both paths; a
  mock Ollama returning valid-JSON-wrong-shape is still caught by M28
  (unchanged behavior); a live-Ollama manual check (Glenn-side or S3
  leg) confirms markdown fences no longer appear in plan/palette/cue
  outputs; 227 tests green.

#### L2 — Pin the Diffusers model revision + record the weight digest

- **Branch:** `fix/diffusers-model-pin`
- **Scope:** pass `revision=<pinned commit SHA>` to
  `AutoPipelineForText2Image.from_pretrained` (default
  `stabilityai/sdxl-turbo`; the env override `LOCAL_DIFFUSERS_MODEL`
  must accept a `model@revision` form or a separate
  `LOCAL_DIFFUSERS_REVISION` env — PR picks one); record the resolved
  revision + the HF cache digest in the image meta returned by
  `generate_image` (alongside the existing `model_id`); document the
  pin where the Modelfile-adjacent config is noted. No change to the
  procedural fallback (already exists and is correct).
- **Files:** `tools/local_image_backend.py`,
  `studio_service/image_forge.py` (meta passthrough), tests (mock
  `from_pretrained` asserting `revision=` is passed; config test for
  the env form).
- **Acceptance:** mock test proves the pinned revision is passed on
  every `from_pretrained` call; the image meta carries revision +
  digest; a changed upstream `main` can no longer change forge outputs
  (verified by pointing the pin at an older commit in a scratch run, or
  documented as Glenn-side); 227 tests green. Live verification needs
  torch/diffusers (not installed on this VM) — the live leg rides with
  S3 (local-model spec) on a Godot-equipped machine.

### Amendments to existing plans (not new findings)

- **R23 (golden tool-selection eval, m5/m5c) — Pack 6 schema-contract
  shape.** Track 8's amendment gives R23 its golden-set shape
  (`tests/golden/forge_plan_cases.jsonl`, deterministic mock LLM, never
  live Ollama). Add one line: the eval fixture should assert
  schema-conformant LLM outputs — the L1 schemas are the expected-shape
  assertions for the plan/palette/cue JSON the mock LLM returns, so a
  mock that emits valid-JSON-wrong-shape fails the eval the same way a
  live model would fall back. The schema-contract test half of Pack 9
  §9.2 lands here, not as a separate plan.

### Handbook corrections (verified against the notes and live)

- **C-L1 — Pack 2 still shows Ollama 11434; 11450 wins (book-internal
  contradiction).** Pack 2 §2.1 runtime chooser:
  `http://127.0.0.1:11434/v1`; §2.3 names
  `OLLAMA_HOST=127.0.0.1:11450`; Pack 7 §7.1 code posts to
  `http://127.0.0.1:11450/api/embed`. The book contradicts itself three
  ways; 11450 wins everywhere. The vault already uses 11450 throughout
  (`studio_service/foundry_config.py:68`,
  `tools/audio_studio_tools.py:35,43`) — no vault change. The only
  `11434` occurrence in the vault's Python is the docstring warning at
  `audio_studio_tools.py:35` ("never hardcode 11434") — no code path
  uses it.
- **C-L2 — Pack 7's EmbeddingGemma prefix claim VERIFIED against the
  model card (web, 5 Dec 2026).** The book claims EmbeddingGemma
  expects asymmetric task prefixes. Verified: the model card (Google,
  via multiple corroborating sources — AtomicChat GGUF README,
  turintech README, Agentium docs) recommends queries
  `task: search result | query: {content}` and documents
  `title: {title | "none"} | text: {content}`, with per-task variants
  (question answering, fact checking, code retrieval, classification,
  clustering, similarity). Ollama's `/api/embed` takes no task
  parameter — prefixes are prepended to the input text manually
  (confirmed: the turintech README shows curl to `/api/embed` with
  prefixed strings; Agentium: "Text that already starts with `task:`
  or `title:` is left as written"). The book's "5–12% Recall@5" cost
  figure is the book's own number, not independently measured (one
  independent measurement found — 6 FAQ sentences, 6 queries — kept
  the same top result with and without prefixes, with lower-ranked
  documents shifting). Vault impact: NONE (no embeddings in the vault
  — zero hits, re-verified). Cross-repo note: the hub's spine
  (`embeddinggemma-2:270m`) should be checked for prefix use — that is
  the hub audit's business, not a vault finding.
- **C-L3 — The notes' C6 claim "the qwen3.5:4b swap has not landed
  anywhere" is WRONG for the vault.** The vault's default model is
  `qwen3.5:4b` since PR #30 (commit `f447703`, "feat(ollama): runtime
  options on every LLM call + checked-in Modelfile; default model
  qwen3.5:4b (M29, M30) (#30)"), in
  `studio_service/foundry_config.py:69` and
  `tools/audio_studio_tools.py:229`, and the checked-in `Modelfile`
  (`FROM qwen3.5:4b`, `num_ctx 4096`, `num_predict 512`, `seed 42`,
  `temperature 0.25`). The hub and TCS still pin `qwen2.5:3b` (per the
  notes) — the swap is unlanded THERE, not here. The vault's probe is
  not in scope for the book's D9.
- **C-L4 — All four 4-pack errors carried over unchanged (notes C1).**
  Ollama 11434 in the chooser, "nomic (384d)", "pin n_threads to your
  4 performance cores", 3B "mobile sweet spot". Carried with the
  established corrections (11450 always; nomic-embed-text is 768d;
  n_threads=2 for the Dimensity 6300's 2 perf cores — benchmark, don't
  pin 4; deep-dive swap qwen2.5:3b → qwen3.5:4b — which the vault has
  already done, see C-L3). The "KV Cache Preservation Rule" callout on
  Pack 3 p.1 is the only visible Packs 1–3 change, per the notes'
  changelog (lines 27, 1228).
- **C-L5 — Pack 10 decoder is an 18-row strict superset — verified by
  reading the table (notes §10.2).** 10 original rows preserved
  verbatim + 8 new (`llama_memory_seq_rm`, atomic cancel,
  `onTrimMemory()`, speculative decode, int8 + L2 norm, VLM +
  `--mmproj`, Range + SHA-256 + rename, VmHWM). No rows dropped, no
  rows generalised away. New rows map onto this audit: row 5 GBNF →
  l1; row 17 Range + SHA-256 → l2; rows 11–14, 16, 18 → N/A for the
  vault (no llama.cpp, no VLM, no speculative decode, no on-device
  measurement). Old Templates 1–3 + 5 power phrases retained in §10.5
  — still valid (with the n_threads=2 and 11450 corrections).
- **C-L6 — Pack 9's CI template: checkout SHA real, `uv` assumed, no
  `paths:` / `concurrency:` (same caveats as Tracks 6/7).** The
  template's `actions/checkout@11bd7190…` is the real v4.2.2 SHA
  (verified by Tracks 6–8). It assumes `uv run pytest` (vault has no
  `uv.lock` — D10 undecided) and has no `paths:` / `concurrency:` —
  the vault's forge-check v2 draft already HAS concurrency and
  deliberately NO paths filter, so the vault draft is ahead/aligned,
  same as Track 6's C4. The template's "recorded NDJSON stream test"
  half is hub-only (the vault has no SSE stream — zero hits,
  re-verified). The "prompt-budget test" half is ALREADY SATISFIED in
  the vault: `tests/test_ollama_options.py` pins the 8000-char budget
  (`test_truncate_brief`, `ollama_max_brief_chars == 8000`). The
  "schema-contract test" half is L1's test half (see the R23 amendment
  above).

### Verified clean (checked, not assumed — do not re-open)

- **Ollama port 11450 everywhere.** `foundry_config.py:68`
  (`LOCAL_LLM_URL` → `http://127.0.0.1:11450`),
  `audio_studio_tools.py:35,43` (docstring + default). The only `11434`
  in the vault's Python is the docstring warning — no code path uses it.
- **Modelfile checked in (PR #30).** `Modelfile` at repo root:
  `FROM qwen3.5:4b`, `num_ctx 4096`, `num_predict 512`, `seed 42`,
  `temperature 0.25`, system prompt demanding strict JSON with no
  markdown fences. Pack 2 §2.3's Modelfile pattern is already
  implemented; the code carries the same options explicitly, so
  Modelfile and code agree even when the model is pulled directly.
- **`max_tokens` cap present on every LLM call (M29).**
  `foundry_config.py:75` — `ollama_num_predict: int =
  _env_int("OLLAMA_NUM_PREDICT", 512)` — passed in `options` on both
  `_ollama_generate` and `_ollama_chat`. Pack 6's `max_tokens` row is
  satisfied; Pack 3 pitfall #6's unbounded-loop half has no vault
  instance (one-shot calls, no agent loop).
- **Prompt budget enforced AND tested.** `_truncate_brief`
  (`android_apk_bundle.py:190-198`, M29) caps briefs at 8000 chars
  (`ollama_max_brief_chars`); `tests/test_ollama_options.py:98-101`
  pins it (`test_truncate_brief`: 100 chars pass through, 20,000 chars
  truncate to exactly 8000). Pack 9's prompt-budget test is satisfied.
- **No volatile timestamps/UUIDs at token 0 in any LLM prompt
  (Template 2 KV-cache row).** The only `datetime` hit across the three
  LLM files is the manifest timestamp
  (`android_apk_bundle.py:853`, `"generated_at":
  datetime.now(timezone.utc).isoformat()`) — a manifest field, not a
  prompt token. All three LLM prompt sites (plan, palette, cue sheet)
  build from static instruction text + the truncated brief; `keep_alive`
  is set from config on every call, so Ollama prefix reuse is as good
  as the vault's one-shot call pattern allows.
- **No embeddings, no VLM, no reranker.** Zero hits for
  `rerank|reranker|vlm|vision-language|qwen2-vl|llava|moondream` and
  zero embedding calls across `tools/` + `studio_service/` +
  `tests/` (the only `embed` hits are the words "embedded" in a
  docstring and "`<iframe>`/`<object>` embeds" in an HTML comment).
  Pack 7's embedding/VLM/reranker rows have no vault surface.
- **No model downloads except Diffusers (l2).** Zero GGUF downloads,
  zero Whisper-model downloads, zero `snapshot_download` /
  `hf_hub_download` / `from_pretrained` outside `local_image_backend.py`.
- **Vault stays out of Packs 4, 5, 8, 9 bulk — re-verified by my own
  greps.** Zero `asyncio` / `httpx` / `fastapi` / `uvicorn` /
  `websocket` / `StreamingResponse` hits in `tools/` +
  `studio_service/` (grep count 0, same as Track 6). Its Ollama probe
  is `urllib.request.urlopen` with `timeout=3` — the correct shape for
  sync code.
- **FastMCP caveat (notes F6) already recorded.** The vault's MCP
  server is hand-rolled stdlib, not FastMCP (Track 6 C1/D4) — Pack 6's
  FastMCP templates do not apply verbatim to the vault; they apply to a
  migration or to new servers.

### N/A / out of scope (stated explicitly)

- **Packs 1–3:** reproduced verbatim from the 4-pack — NOT re-audited,
  per the brief. The four carried-over errors are C-L4, not findings.
- **Pack 4 (KV-prefix caching / sessions):** llama-server-only
  (`cache_prompt`, `id_slot`, `llama_memory_seq_rm` are
  llama-server/llama.cpp APIs — the vault runs Ollama). The portable
  half (prefix layout, no volatile state at token 0) is verified clean
  above. No llama.cpp code exists in the vault, so there is nothing to
  pin the API onto.
- **Pack 5 (Android NDK llama.cpp):** no Android code, no `.so`, no JNI
  in the vault. The n_threads correction (2, not 4, on the Dimensity
  6300) and the "<1.2 GB for 1B–3B" contradiction are carried
  corrections (notes C3/C4), not vault findings.
- **Pack 6 speculative decode / DRY sampler:** llama-server flags
  (`-md`, `-ngld`, `--draft-max 8`), not Ollama; the 1.5x–2.5x claim is
  a GPU number (notes C5). No vault surface. The GBNF half is l1.
- **Pack 7 embeddings / VLM / reranker / int8:** zero hits, verified
  above. The prefix-verification half is C-L2 (a correction, not a
  vault finding). The hub's mixed-embedding-spaces problem (notes C9)
  is hub code, not vault code.
- **Pack 8 bulk:** no GGUF downloads, no Whisper models, no Play Asset
  Delivery, no BYO-import path. Only the Diffusers slice is l2.
- **Pack 9 bulk:** llama-bench is device-side (Moto G + Latitude),
  cross-repo (book D10, not a vault decision); VmHWM is on-device
  measurement with no vault surface; the recorded-NDJSON stream test is
  hub-only (no SSE in the vault); the prompt-budget and schema-contract
  halves are verified clean / L1 respectively (see C-L6).
- **Pack 3 agent loop / `max_steps = 5`:** no agent loop in the vault
  — the LLM calls are one-shot (plan, palette, cues, emblem), never a
  ReAct loop. No `max_steps` surface. The allowlist half is the
  Tagger's slice-5 design, not vault code.
- **Pack 2 voice loop (whisper.cpp):** no whisper.cpp in the vault
  (Tagger's domain; the Tagger transcribes via the FFmpegKit `whisper`
  filter, per the notes). Pack 2 RAG pipeline: no retrieval in the
  vault (Track 8).
- **Pack 10 blueprints A / C / D:** A (100% offline Android GGUF app)
  is LexiForge/Tagger; C (offline hybrid RAG vault) is the hub's FTS5
  RAG + Tagger GhostBrain — the vault has no retrieval; D (measured &
  verified pipeline) is the measurement pipeline whose vault halves are
  R2 (harness) and the prompt-budget test (verified clean). Blueprint B
  (Local Studio Hub) is the vault's home — the forge MCP server + Ollama
  11450 — with the slot-pinning half llama-server-only (notes §4.2).
- **Pack 9 `uv` half:** D10 (pip → uv) — a decision, not a finding;
  unchanged by this track.

### Cross-repo notes (NOT vault decisions — do NOT add to the report's Decisions list)

The book's §12 decisions are numbered D1–D11 in the BOOK's own scheme.
The report's D9 and D10 are already taken (Windows `--onedir`, Track 5;
pip → uv, Track 6), and the latest report decision is D13. The book's
D9/D10 must NOT be copied into the report under those numbers, and none
of the book's decisions gate a vault plan:

- **Book D9 — Model swaps (notes F3, C6).** `qwen2.5:3b` → `qwen3.5:4b`
  in the hub (`ollama_client.py`) and TCS (`llm_router.py:18`);
  `phi4-mini` default in the hub; chat-client embeddings nomic →
  EmbeddingGemma-2:270m (ties to book D1). **Vault status: already
  done** — the vault's default is `qwen3.5:4b` since PR #30 (see C-L3).
  Not a vault decision.
- **Book D10 — llama-bench acceptance run (Pack 9).**
  `llama-bench -p 512 -n 128 -t 2 -fa 1 -ctk q8_0 -ctv q8_0 -r 3 -o json`
  on the Moto G (via Termux/adb) and on the Latitude (WSL2), plus VmHWM
  across 5 turns. Still unrun on Glenn's exact hardware; device-side,
  Glenn's call on when. **Vault status: no surface** — the vault has no
  GGUF, no llama.cpp, nothing to bench. Not a vault decision.
- **Book D1–D8, D11** (hub mixed embeddings C9, per-chunk SHA-256 cache,
  hub int8, reranker, LexiForge downloader, Template 1 engine order,
  VLM scope, speculative decode, zero-GPU CI gate): all hub /
  LexiForge / Tagger / Vision-Engine scope. Recorded here only so the
  fold does not lose the numbering warning.

### Track note

- Local AI 10-pack lens: 0 BLOCKER, 0 MAJOR, 2 MINOR new (l1, l2) + 2
  draft L-plans (L1, L2) + 1 amendment (R23 schema-contract shape) + 0
  new vault decisions + D8 updated to eight PRs. Light fit as briefed
  — Packs 6, 7, 8, 9, 10 only — but real: the notes themselves name
  `_ollama_generate` as the Pack 6 upgrade target, and the Diffusers
  download is the vault's only unpinned, unverified model fetch. Head
  verified `aacdbe0`, tree clean before and after all reads; nothing
  was run that writes into the repo tree. (Note: MEMORY.md watcher
  diffs arrived mid-track — other chats' LexiForge/Pathfinder work,
  unrelated to this track; no action taken.)

## OSS Licensing / Compliance / SBOM 10-pack lens (Track 11)

**Book:** OSS Licensing / Compliance / SBOM 10-pack master handbook, notes `~/workspace/research_notes/oss-licensing-compliance-sbom-master-handbook-notes.md` (358 lines; source PDF 12 pp, 1,492,269 bytes, real Title/Subject metadata, Author Gemini, no date/version). Book in this repo as draft PR **#56** (head `docs/handbooks-oss-licensing-compliance-sbom-10pack-2026-12-04`, README.md 9 lines + PDF — file list verified live via `gh` by this track). Pack map: 1 License Taxonomy, 2 Copyleft & Linking, 3 AI Model & Weight Terms, 4 Media/Fonts/Maps, 5 Android Attribution, 6 Polyglot Auditing, 7 SBOM Standards (CycloneDX 1.7, SPDX 3.0, CISA 2026 elements, PURL, ML-BOM), 8 Dual-License & NOTICE, 9 CI License & SBOM Gates, 10 Gallery (4 blueprints, 22-row decoder, 4 agent prompts, 10 Golden Rules).

**Fit, verified:** the book's headline claim holds — the vault IS the most compliant repo in the program (Pack 8 is its model, not its fix): dual `LICENSE` (MIT code & shaders / CC0 art + audio), `THIRD_PARTY_LICENSES.md` with per-pack upstream + commit, per-file provenance in `theme_meta.json` / `ASSET_MANIFEST.json` / `PROVENANCE.md`, 7/7 OFL fonts with `OFL.txt` + `METADATA.pb`, per-material PBR source URLs. The gaps are narrow but real: **no SBOM at all, no weight-license record, zero SPDX headers, a paraphrased MIT text, 8 stale UNKNOWN rows, a vendored fonts slice missing its Apache-2.0 LICENSE, no license/SBOM CI gate, and a sync tool that would clobber the manifest it claims to generate.**

### Verdict contribution

**0 BLOCKER, 2 MAJOR, 7 MINOR new** (s-M1, s-M2; s-m1–s-m7) + **6 draft S-plans** (S1–S6) + **2 amendments** (W2f, W1a) + **4 new vault decisions** (D14–D17). Report totals move to **0 BLOCKER, 14 MAJOR, 45 MINOR; 61 plans; 17 decisions.** Light-to-medium fit: no copyleft anywhere in the tree, so Packs 2/5/8 are mostly N/A — but the SBOM + weight-license gaps are the book's two headline rules (Golden Rules 2 and 8), and both are live here.

### MAJOR findings (2)

### s-M1 — No SBOM anywhere in the tree: no `sbom.json`, no CycloneDX, no SPDX document, no SBOM generation in any tool or workflow (Pack 7; Golden Rule 8; decoder rows 17–18)

- `find . -name "*sbom*" -o -name "*cyclonedx*" -o -name "*.spdx*"` (excluding `.git`) returns **only `.git` refs for the handbook branch** — zero working-tree files.
- `grep -rni "trivy|syft|pip-licenses|reuse lint|license.*scan|sbom" .github/ ~/workspace/your_files/godot4-asset-vault-*-workflow.yml` returns **nothing** — zero license/SBOM CI gates in the live workflow and all three drafts (the book's C13, confirmed for the vault).
- The SBOM's runtime contents are small and fully known: `requirements.txt:17-18` pins `numpy==1.26.4` and `Pillow==10.2.0` (mirrored in `pyproject.toml:14-17`), and `requirements.txt:11-16` documents two **optional lazy deps — `cairosvg` and `diffusers + torch` — that are NOT pinned and whose versions are recorded nowhere** (imported behind `find_spec` guards; `studio_service/image_forge.py` checks `image_forge._backend_available`). An SBOM generated from `requirements.txt` alone would miss the Diffusers/torch pair entirely — the SBOM plan (S1) must cover the optional imports too.
- The book's Golden Rule 8 requires CycloneDX 1.7 with PURLs, SHA-256 hashes, transitive deps, and ML-BOM model entries on every release. The vault ships releases (W2's draft) with ZIP + manifest + `SHA256SUMS.txt` and no SBOM. Decoder rows 17 (CycloneDX 1.7 via syft) and 18 (PURL) both fail.

### s-M2 — No weight/model license record for the two Diffusers weights — and the two weights carry DIFFERENT licenses (Pack 3; Golden Rule 2; decoder rows 7–8)

- `grep -rni "RAIL|Community License|weight_license|model-card|model_card"` across code and docs returns **no license hits** (only false positives: "trailing" prose, `AtlasTexture`). There is no model-card or weight-license manifest anywhere; the Diffusers download path (`studio_service/image_forge.py`, `local_image_backend.generate_via_diffusers`) records no license, and l2 (Track 10) covers only the revision pin / SHA-256 half — the license half is distinct and unrecorded.
- Verified against the web 5 Dec 2026 (two independent sources agree): **`stabilityai/sd_xl_base_1.0` is CreativeML Open RAIL++-M** (dated 2023-07-26, use-based restrictions in Attachment A, no revenue threshold), while **`stabilityai/sdxl-turbo` is the Stability AI Community License** — Hub `license:other` / `license_name: sai-nc-community`, free commercial use only under USD 1M annual revenue, enterprise license above (Hivebook OpenRAIL entry, verified 2026-08-19: "SDXL-Turbo is not CreativeML OpenRAIL++M"; aipotluck Stable Diffusion page, recorded 2026-09-26: "Stability-AI-Community-License (SD3, SD3.5, SDXL-Turbo and SD-Turbo: free below USD 1M annual revenue)"). The ComfyUI checkpoint `sd_xl_base_1.0.safetensors` falls under the base model's OpenRAIL++-M. The Ollama model `qwen3.5:4b` is Apache-2.0 (book notes C20) but is operator-pulled, not bundled — N/A for redistribution, recorded here for completeness.
- The book's Golden Rule 2 ("Audit AI weights separately from code: an Apache-2.0 inference repo can still ship research-only or CC-BY-NC model weights") is the exact shape of this gap: the code is MIT, the weights are RAIL/Community-licensed, and the repo records only the first half. Decoder row 7 (separate weight license check) is partial; row 8 (CycloneDX ML-BOM) fails.

### MINOR findings (7)

### s-m1 — `LICENSE`'s MIT text is a paraphrase, not the canonical MIT license text (Pack 1)

- `LICENSE` opens: `MIT License (Code & Shaders) / CC0 1.0 Universal (2D Art, Tilesets, Sprites, Icons, Audio)`, `Copyright (c) 2026 GhostMan612`. The MIT half is a single paraphrased sentence: `Permission is hereby granted, free of charge, to any person obtaining a copy of this repository to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the assets and code.`
- `grep -c "subject to the following conditions|THE SOFTWARE IS PROVIDED|AS IS" LICENSE` returns **0** — the conditions clause (copyright + permission notice must be included in all copies) and the warranty disclaimer are both absent. The CC0 1.0 full text IS present (vendored from `vendor/cc0_topdown/superpowers/LICENSE.txt`, UTF-16 → UTF-8). A scanner keyed on the canonical MIT text may under-detect the repo's own code license; the file's header claims MIT while its body does not reproduce it.

### s-m2 — `THIRD_PARTY_LICENSES.md:76-83` lists all 8 audio cues as UNKNOWN — but they are first-party procedural audio (Pack 4; Pack 7 Unknowns Rule; decoder row 7)

- The Audio Cues table: `| sfx_breach_charge | sfx | UNKNOWN | tacplanshooter/audio/sfx/sfx_breach_charge.wav | SFX |` — and the same `UNKNOWN` for `sfx_door_unlock`, `sfx_flashbang_pop`, `sfx_suppressed_shot`, `ui_click_tactical`, `ui_confirm_go`, `ui_error_blocked`, `ui_waypoint_place` (lines 76–83).
- The cues are **generated in-repo**: `tools/bootstrap_vault.py:632` — `gen("sfx_breach_charge", 0.42, lambda t, d: (rng.uniform(-1, 1) * math.exp(-t * 9) * 0.75 + math.sin(2 * math.pi * (95 - 55 * (t / d)) * t) * math.exp(-t * 7) * 0.65))` — and `PROVENANCE.md` records that the CI workflow regenerated the eight SFX WAVs (commit `46fb6f6`, swept into main by the P43 squash `172ee53`). The UNKNOWN rows contradict the code, contradict `PROVENANCE.md`'s own line ("No unclear-license art is redistributed."), and contradict `LICENSE`'s blanket "CC0 1.0 for Audio" claim. Under the book's Hard Block tier (UNKNOWN fails the PR immediately) a scanner reading the manifest flags 8 undeclared-license files. **The fix is a manifest correction, not a provenance investigation** — the provenance is already in the repo; the table is stale. (S5.)

### s-m3 — Vendored google/fonts slice omits the google/fonts repo's Apache-2.0 LICENSE (Pack 4; Pack 8)

- `ls vendor/fonts_tactical/ | grep -i "license|notice"` returns **nothing** — no LICENSE file in the slice. The slice contains google/fonts repo scaffolding, not just fonts: `README.md` (google/fonts' own — "The top-level directories indicate the license of all files found within them."), `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `AUTHORS.txt`, `CONTRIBUTORS.txt`, `TRIVIA.md`, `push_from_source.txt`, `to_delist.txt`, `to_production.txt`, `to_sandbox.txt`. The google/fonts repo itself is Apache-2.0; its LICENSE text is not vendored with its files.
- The fonts themselves are covered: 7× `OFL.txt` + 7× `METADATA.pb` under `vendor/fonts_tactical/ofl/<family>/`, each family recorded as SIL OFL 1.1 in the manifest. Caveat (honest): the missing LICENSE covers scaffolding/docs, not fonts — low risk, but Pack 8 says record everything vendored, and Apache-2.0 §4 requires the license text to travel with a redistribution. (S5.)

### s-m4 — Zero `SPDX-License-Identifier` headers anywhere in the tree (Pack 6; decoder row 16)

- `grep -r "SPDX-License-Identifier" --include="*.py" --include="*.gdshader" --include="*.md" --include="*.yml" --include="*.toml" . --exclude-dir=.git` returns **nothing** — zero hits repo-wide.
- Scope: 53 `.py` files in `tools/` + `studio_service/` + `tests/`, and 12 `.gdshader` files (`sovereign_nodes_hd/shaders/` ×3, `tacplanshooter/shaders/` ×4, `tacplanshooter_hd/shaders/` ×5) carry no license header at all — the shaders open directly on `shader_type canvas_item;` with no copyright line. `LICENSE` claims MIT for code & shaders, but no file says so; a scanner reads every source file as NOASSERTION. The book's Pack 6 CLI is explicit: `reuse lint` — every source file header `# SPDX-License-Identifier: ...` (FSFE REUSE 3.2). (S2.)

### s-m5 — `pyproject.toml` `[project]` declares no license field (Pack 6)

- `grep -i "license" pyproject.toml` returns **nothing**. The file declares `name`, `version`, `description`, `requires-python`, `dependencies` (numpy + Pillow) and no `license`. Cosmetic — the repo is not published to PyPI (the file's own header says `pip install -e .` is not supported) — but the dual MIT/CC0 story belongs in metadata as `license = {text = "MIT AND CC0-1.0"}`. (S4.)

### s-m6 — No license/SBOM CI gate anywhere: live workflow, forge-check draft, generate-assets draft, release draft (Pack 9; C13)

- `grep -rni "trivy|syft|pip-licenses|reuse lint|license.*scan|sbom"` across `.github/workflows/generate-assets.yml` and the three drafts (`godot4-asset-vault-forge-check-workflow.yml`, `godot4-asset-vault-generate-assets-workflow.yml`, `godot4-asset-vault-release-workflow.yml`) returns **nothing**.
- What exists is existence-only, not content: the forge-check draft's header comment (`:38-41`) notes that `verify_assets.py` "checks PROVENANCE.md / THIRD_PARTY_LICENSES.md exist — a docs-only push can break the gate", and the check itself is `tools/verify_assets.py:502-505` (fails if neither file exists). Nothing checks the files' *contents* — the 8 UNKNOWN rows in s-m2 pass the gate today, and a missing SBOM passes it too. The book's Pack 9 gate as printed cannot be copied verbatim (see Handbook corrections, C2/C3). (S6.)

### s-m7 — `tools/sync_external_vault.py --force` would clobber the hand-maintained sections of `THIRD_PARTY_LICENSES.md` (Pack 8)

- `write_licenses_and_manifest` (`tools/sync_external_vault.py:203-231`) builds `lines` from a header (`# Third-Party Asset Licenses`, `Generated: ... by tools/sync_external_vault.py.`) plus the pack table only, then `(ROOT / "THIRD_PARTY_LICENSES.md").write_text(md_text, encoding="utf-8")` at `:231` — a wholesale overwrite. `grep -n "OFL|PBR|Audio Cues|pbr_manifest" tools/sync_external_vault.py` returns only the docstring/spec mentions — **the generator knows nothing about the OFL Fonts, PBR Materials, or Audio Cues sections** it would destroy. `vendor/vendor_manifest.json` does not exist (no `--force` run has ever landed), so the hazard is latent — the tool defaults to dry-run — but the manifest's own header says "Generated … by `tools/sync_external_vault.py`", inviting the next `--force` run to wipe three of its four sections. The fix belongs in the generator, not just the manifest. (S5.)

### S-plans (draft plans only — build decision is Glenn's)

### S1 — Generate a CycloneDX 1.7 SBOM via syft, commit `sbom.json`, gate on staleness

- **Branch:** `feat/sbom-cyclonedx`
- **Scope:** run syft over the repo (SHA-pinned binary or SHA-pinned action — the book's `anchore/sbom-action@v0` is NOT acceptable, see C2); emit CycloneDX 1.7 JSON with PURLs + SHA-256 hashes + transitive deps; commit as `sbom.json` at the repo root; add `tools/check_sbom.py` (or extend `verify_assets.py`) to fail when `sbom.json` is missing or stale against `requirements.txt` pins. The SBOM must cover the optional lazy imports too — `diffusers` + `torch` and `cairosvg` versions recorded from the runtime environment, since `requirements.txt` does not pin them (s-M1). ML-BOM entries for the two Diffusers weights ride in the same document once S3 records their licenses.
- **Acceptance:** `sbom.json` validates as CycloneDX 1.7; contains `pkg:pypi/numpy@1.26.4` and `pkg:pypi/Pillow@10.2.0` with hashes; contains entries for the optional deps with their resolved versions; the staleness check fails on a deliberately bumped pin and passes on main. Gated on D14 (tool/format choice; syft + CycloneDX is the assumed default).
- **Files:** `sbom.json` (new), `tools/check_sbom.py` (new) or `tools/verify_assets.py`, `tests/test_sbom.py` (new).

### S2 — SPDX headers across code + shaders, `.reuse/dep5` for binary art, `reuse lint` gate

- **Branch:** `feat/spdx-headers`
- **Scope:** add `# SPDX-License-Identifier: MIT` to the 53 `.py` files in `tools/`, `studio_service/`, `tests/`; add `// SPDX-License-Identifier: MIT` to the 12 `.gdshader` files; add `.reuse/dep5` covering binary art (PNG/WAV/`.tres`) as `CC0-1.0` (or `MIT` for procedural originals) with the per-file provenance the catalog already records. The `reuse lint` step itself lands in S6's gate — this plan is the headers + dep5 only.
- **Acceptance:** `reuse lint` passes with zero files unlicensed; no `.py` or `.gdshader` file lacks an identifier; `.reuse/dep5` covers every binary asset class. Gated on D17 (dep5 vs manifest-only).
- **Files:** `tools/**`, `studio_service/**`, `tests/**`, `.reuse/dep5` (new), 12 `.gdshader` files.

### S3 — Model/weight license manifest (`MODELS.md`) with revision pins + SHA-256

- **Branch:** `docs/model-license-manifest`
- **Scope:** new `MODELS.md` (or `docs/MODEL_LICENSES.md`) recording, per weight: license name + link + revision pin + SHA-256 + the download path in code. Rows: `stabilityai/sd_xl_base_1.0` → CreativeML Open RAIL++-M (2023-07-26, Attachment A use-based restrictions); `stabilityai/sdxl-turbo` → Stability AI Community License (free commercial use < USD 1M/yr revenue; enterprise above); ComfyUI `sd_xl_base_1.0.safetensors` → same as base; Ollama `qwen3.5:4b` → Apache-2.0, operator-pulled, not bundled. This is the license half of l2 (Track 10) — l2 itself covers pin/digest; S3 adds the license + a check that fails if a weight is downloaded without a manifest row. Completes the book's agent prompt 2 ("Create THIRD_PARTY_LICENSES.md separating code license from weight license") for the weights.
- **Acceptance:** every weight the forge can download has a row with license name, link, revision pin, SHA-256; a new weight with no row fails the check; the sdxl-turbo row states the revenue bound explicitly. Gated on D16 (accept the bound vs restrict to base).
- **Files:** `MODELS.md` (new), `studio_service/image_forge.py` (pin/license wiring), `tools/verify_assets.py` (row check), `tests/test_model_licenses.py` (new).

### S4 — Canonical MIT text in `LICENSE` + license field in `pyproject.toml`

- **Branch:** `fix/license-mit-canonical`
- **Scope:** replace the paraphrased MIT grant in `LICENSE` with the canonical MIT license text (keeping `Copyright (c) 2026 GhostMan612`), above the existing CC0 1.0 full text; add `license = {text = "MIT AND CC0-1.0"}` to `pyproject.toml` `[project]`. No other file changes.
- **Acceptance:** `LICENSE` contains `subject to the following conditions` and `THE SOFTWARE IS PROVIDED "AS IS"`; scanners detect MIT + CC0-1.0; `pyproject.toml` parses.
- **Files:** `LICENSE`, `pyproject.toml`.

### S5 — Correct the Audio Cues UNKNOWN rows, vendor the google/fonts Apache-2.0 LICENSE, guard the manifest generator

- **Branch:** `fix/third-party-licenses-corrections`
- **Scope:** (a) change the 8 Audio Cues rows in `THIRD_PARTY_LICENSES.md:76-83` from `UNKNOWN` to `ORIGINAL_PROCEDURAL` (generated by `tools/bootstrap_vault.py:632`, regenerated by CI in `46fb6f6`; CC0 per `LICENSE`'s audio clause), citing `PROVENANCE.md`; (b) vendor the google/fonts Apache-2.0 LICENSE text into `vendor/fonts_tactical/LICENSE` and add a manifest row for the repo scaffolding files; (c) teach `write_licenses_and_manifest` (`tools/sync_external_vault.py:203-231`) to preserve/merge the hand-maintained OFL/PBR/Audio sections on a `--force` run (or split the generated pack table from the hand sections) — the generator must never again be able to wipe three of the manifest's four sections. Do S5 first in the S-sequence: the S6 gate would fail on the UNKNOWN rows until this lands.
- **Acceptance:** zero `UNKNOWN` rows remain in the manifest; `vendor/fonts_tactical/LICENSE` exists and is the Apache-2.0 text; a `--force` dry-run (or a test invoking `write_licenses_and_manifest` on a scratch copy) preserves all four sections.
- **Files:** `THIRD_PARTY_LICENSES.md`, `vendor/fonts_tactical/LICENSE` (new), `tools/sync_external_vault.py`, `tests/test_sync_external_vault.py` (new or extended).

### S6 — Pack 9 license/SBOM CI gate, SHA-pinned rewrite (draft workflow steps for Glenn's browser)

- **Branch:** `ci/license-sbom-gate` (draft file only — this VM's token cannot push `.github/workflows/*`; Glenn applies via browser)
- **Scope:** add the license/SBOM gate steps to the **forge-check v2 draft** (`~/workspace/your_files/godot4-asset-vault-forge-check-workflow.yml`) — not a new workflow file: syft SBOM generation (SHA-pinned) + Trivy license scan (`scanners: "license"`, **no** `severity` filter — see C3) with `exit-code: "1"` on the Hard Block tier (GPL-*, AGPL-*, SSPL-*, CC-BY-NC*, NOASSERTION, UNKNOWN) + `reuse lint` + a fail-on-UNKNOWN-rows check over `THIRD_PARTY_LICENSES.md`. The book's Pack 9 gate as printed is a fragment with mutable pins (`anchore/sbom-action@v0`, `aquasecurity/trivy-action@master`, no `on:`/`name:`/checkout/permissions) — **do NOT copy it verbatim**; rewrite with full 40-char SHA pins per D11 and the vault's existing draft shape. No GPL carve-out is needed (the vault is MIT/CC0; the book's C5 Tagger carve-out does not apply here).
- **Acceptance:** draft YAML validates; every action is SHA-pinned; the gate fails on a deliberately introduced UNKNOWN row and on a GPL-licensed test dep, and passes on main. Needs S1 (sbom.json to scan) + S5 (UNKNOWN rows fixed) + D15 (hard-block tier). Produces a **draft file under `~/workspace/your_files/`** for Glenn to apply via browser — state that explicitly; do not push workflow changes.
- **Files:** `~/workspace/your_files/godot4-asset-vault-forge-check-workflow.yml` (draft update — new version, Glenn applies).

### Amendments to existing plans (no new findings)

- **W2 amendment (W2f) — release assets carry the license files + SBOM.** The release draft (`~/workspace/your_files/godot4-asset-vault-release-workflow.yml:171-192`) publishes ZIP + manifest + `SHA256SUMS.txt` only. Add `LICENSE` + `THIRD_PARTY_LICENSES.md` + `sbom.json` (once S1 lands) to `release-assets/` — Pack 8: attach the SBOM and license files to releases. No new finding; the gap is the release-assets list, W2 owns it.
- **W1 amendment (W1a) — forge outputs carry a license field.** `forge_manifest.json` gains a top-level `license` field (`MIT AND CC0-1.0`) and per-file license where known. Evidence the field is missing today: `manifest.json:368-377` cue entries carry `path`/`category`/`sample_rate`/`duration_sec` only; `ASSET_MANIFEST.json` has exactly one `license` hit (`:290`, a file path to `vendor/cc0_topdown/dungeon/LICENSE`); `grep -i license studio_service/forge_pipeline.py studio_service/android_apk_bundle.py` returns nothing. W1's `SHA256SUMS.txt` is unchanged.
- **Forge-check draft amendment — content check, not just existence.** The existing provenance check (`tools/verify_assets.py:502-505`, draft comment `:38-41`) is existence-only. S6 implements the content half (UNKNOWN-row check + `reuse lint`); record here that the check belongs in the forge-check draft rather than a new workflow.

### Handbook corrections (OSS book, vault-relevant)

- **C2 (book) — Pack 9's CI gate as printed violates Glenn's SHA-pin decision AND is a fragment. Do NOT copy verbatim.** The printed fragment (notes `:185-197`): `actions/checkout@v4`, `anchore/sbom-action@v0`, `aquasecurity/trivy-action@master`, `scanners: "license"`, `severity: "HIGH,CRITICAL"`, `exit-code: "1"` — no `on:`, no `name:`, no checkout step before the scan steps as a complete workflow, no permissions. (a) The pins are mutable (`@v0` major tag, `@master` branch) — Glenn's recorded decision (Git/CI-CD book, resolved for SHA pins) requires full 40-char SHAs; the vault's own drafts already use SHAs (checkout `11d5960a326750d5838078e36cf38b85af677262`, setup-python `a26af69be951a213d495a4c3e4e4022e16d87065`, upload-artifact `ea165f8d65b6e75b540449e92b4886f43607fa02`, all re-verified 5 Dec). (b) It cannot run as printed. Corrected shape: standard `on: pull_request` + `jobs:` + `runs-on:` + checkout at the verified v4 SHA, then re-pin sbom-action and trivy-action to SHAs. The book's own decision D3 (its numbering — "Pack 9 gate adoption order + SHA re-pinning") maps to vault S6 + D15. Workflow-file changes are token-blocked for this VM anyway (draft-from-here, Glenn applies).
- **C3 (book) — `scanners: "license"` + `severity: "HIGH,CRITICAL"` is suspect.** Trivy license-scan findings carry no severity; the severity filter applies to vulnerability scanning. With `scanners: "license"` set, the `severity` line is either ignored or makes the gate silently pass. S6 drops the severity line; verify against Trivy's behavior before trusting any gate that keeps it.
- **C5 (book) — Pack 9's hard-block tier is incompatible with Tagger as printed; N/A for the vault.** Tagger is GPLv3 by design, so the book's Hard Block on GPL-* would fail Tagger's own build — the book's decision D4 (its numbering) is a GPL carve-out. The vault is MIT/CC0 with zero GPL deps (verified: no GPL/AGPL/CC-BY-NC strings in code/docs), so S6 adopts the tier as-is with no carve-out.
- **C15 (book) — "The vault is the most compliant repo in the program; Pack 8 is its model, not its fix" — CONFIRMED, with the exceptions named.** The model holds for packs/fonts/PBR/provenance (verified above); the exceptions are exactly this track's findings: no SBOM (s-M1), no weight-license record (s-M2), 8 stale UNKNOWN rows (s-m2). Pack 8 is the template the other repos should copy — and S1–S6 are what finishes the template.
- **C18 (book) — "CISA 2026 elements" is unsourced framing.** CISA's SBOM minimum-elements guidance is 2021; the "2026" label appears nowhere in the cited source. The elements themselves (serialNumber, lifecycles, PURL, hashes) are real; the year is the book's framing. Do not quote "CISA 2026" as a dated standard.
- **Track 11 verification (not a book correction — the book never names the vault's weights): SDXL-Turbo is NOT CreativeML Open RAIL++-M.** It is the Stability AI Community License, revenue-bounded (< USD 1M/yr free commercial use; enterprise above). SDXL base 1.0 IS OpenRAIL++-M (2023-07-26). The two weights the forge downloads have different licenses and the repo records neither — s-M2. Sources: Hivebook OpenRAIL entry (verified 2026-08-19) and the aipotluck Stable Diffusion page (recorded 2026-09-26); both agree.
- **Decoder mapping (22 rows, count verified in the notes):** vault satisfies rows 1 (MIT chosen), 9 (OFL-1.1 fonts, 7 families), 14's `pip-licenses` shape is the tool S6 uses but the gate itself is missing (s-m6); rows failing: 7 (separate weight license check — partial, s-M2), 8 (ML-BOM — s-M2/S3), 16 (SPDX headers — s-m4), 17 (CycloneDX 1.7 via syft — s-M1), 18 (PURL — s-M1), 21 (fail-closed Trivy gate — s-m6). Row 19 (preserve upstream NOTICE) is N/A — no Apache-2.0 dep (see Verified clean). Row 22 (waivers) is N/A — nothing to waive.

### Verified clean (checked, not assumed — do not re-open)

- **Runtime deps are permissive, no NOTICE obligation.** Installed numpy 1.26.4 (BSD-3-Clause; pip metadata shows the NumPy Developers copyright) and Pillow 10.2.0 (HPND) — the only two runtime deps (`requirements.txt:17-18`, `pyproject.toml:14-17`). No Apache-2.0 dependency exists, so the book's Pack 8 agent prompt 4 (preserve upstream NOTICE in a root NOTICE file) and decoder row 19 are N/A, and no root `NOTICE` file is owed. (The repo records neither license anywhere — that is s-M1, not a contradiction: the *licenses* are permissive, the *record* is missing.)
- **Zero copyleft anywhere.** `grep -rni "gpl|agpl|CC-BY-NC|CC BY-NC"` across `*.py`/`*.md`/`*.toml`/`*.txt`/`*.json` (excluding `.git`, excluding `--enable-gpl` false positives) returns nothing. No GPL/AGPL/CC-BY-NC strings in code or docs; Pack 2 is N/A for this repo.
- **PBR materials: per-material source URLs recorded.** `THIRD_PARTY_LICENSES.md` CC0 PBR table (ambientCG + Poly Haven, per-material URLs) and `vendor/pbr_manifest.json` — the Pack 4 media record is complete for PBR.
- **OFL fonts: 7/7 complete.** 7× `OFL.txt` + 7× `METADATA.pb` under `vendor/fonts_tactical/ofl/<family>/`; each family recorded as SIL OFL 1.1. Reserved Font Names honored by the vendored METADATA.pb files (not re-verified per family — the OFL.txt presence is the check).
- **Per-file provenance is real (Pack 8 model).** `PROVENANCE.md` records provenance per file in each theme's `theme_meta.json` (`files` map) and `ASSET_MANIFEST.json`, including the M3 self-correction ("No theme is wholly CC0 — earlier whole-theme `CC0_CURATED` labels overstated this"), the `ORIGINAL_PROCEDURAL` vs `CC0_CURATED` split, and the HD `.tres` reproducibility note. `tools/build_pack_catalog.py:95` carries the catalog provenance string: `"CC0 1.0 throughout (verified vendor packs); PBR per-material record in vendor/pbr_manifest.json; pack licenses in THIRD_PARTY_LICENSES.md."`
- **No `NOTICE`, `TRADEMARKS.md`, or `LICENSES/` is owed.** No Apache-2.0 dep (above); no third-party trademarks are bundled (Godot is named only as a target engine, not bundled; `TacPlanShooter`/`Sovereign Nodes` are Glenn's own names); no third-party license texts need a `LICENSES/` directory beyond the per-family `OFL.txt` files already vendored.

### N/A / out of scope (stated explicitly)

- **Pack 2 (Copyleft & Linking):** no LGPL/GPL linking in this repo — pure Python + Godot resources, no `.so` bundled. The only native code in the loop is the system `ffmpeg` binary (invoked, not bundled) and the Godot engine (not bundled). Decoder rows 3–6 N/A.
- **Pack 5 (Android Attribution / AboutLibraries 15.3.0):** no Android app in this repo — the Android surface is a listing-assets ZIP + AAB tooling (`studio_service/android_apk_bundle.py`), not an app with a licenses screen. AboutLibraries and the `config/licenses/libraries/*.json` overrides are N/A. Decoder rows 12–13 N/A. (The book's decision D8 — AboutLibraries adoption order + toolchain bumps — is cross-repo, LexiForge/HuntingDog/Atlas, not vault.)
- **Pack 4 maps (ODbL) and GZDoom/freedoom:** no map tiles bundled; no Doom content. Decoder rows 10–11 N/A.
- **Pack 4 FFmpeg `--enable-gpl` check (decoder row 15):** the vault does not build or bundle FFmpeg; it invokes the system binary for WAV/PCM work, no GPL codec involved. N/A as a build check (the system binary's own build is the distro's, not this repo's).
- **Book decisions D1, D2, D4–D9 (the book's numbering):** cross-repo, NOT vault decisions — Atlas #16, root LICENSEs for IndiOSINT/TCS/Vision/Atlas, Tagger GPL carve-out, LexiForge CC-BY-SA lexicon + ML-BOM, HuntingDog MobileCLIP, TCS JUCE/Tracktion commercial license, AboutLibraries order, Atlas OSM tiles. Do NOT add them to this report's Decisions list. The book's D3 (Pack 9 gate + SHA re-pinning) maps to vault S6 + D15; the book's D10 (SBOM-per-release) maps to vault S1 + amendment W2f. (Numbering warning honored: no vault decision is called "D3" or "D10" — the report's D3 is the unknown-SFX-kind call and its D10 is pip → uv.)
- **Pack 10 blueprint 1 (Android AboutLibraries) and blueprint 4 (LGPL .so audit):** Android/Native shapes; N/A for this repo for the same reasons as Pack 5 / Pack 2.

### Cross-repo notes (NOT vault decisions — do NOT add to the report's Decisions list)

- The book's D5 (LexiForge CC-BY-SA lexicon attribution + ML-BOM) and D7 (TCS JUCE/Tracktion commercial license) are live cross-repo items; this track verified nothing about them beyond noting they are not vault work.
- The vault's Pack 8 shape (dual LICENSE + `THIRD_PARTY_LICENSES.md` + per-file provenance) is the template the book points the other repos at — once S1–S6 land, it is complete enough to copy verbatim.

### Track note

- OSS Licensing / Compliance / SBOM 10-pack lens: 0 BLOCKER, 2 MAJOR, 7 MINOR new (s-M1, s-M2, s-m1–s-m7) + 6 draft S-plans (S1–S6) + 2 amendments (W2f, W1a, plus the forge-check content-check home for S6) + 4 new vault decisions (D14–D17) + cross-PR flag to nine (#48 → #56) + D8 updated. Head verified `aacdbe0`, tree clean before and after all reads; nothing was run that writes into the repo tree. (Note: MEMORY.md watcher diffs arrived mid-track — other chats' LexiForge/Pathfinder work, unrelated to this track; no action taken.)

## MCP Tool Bridges / Multiagent lens (Track 12)

**Baseline:** main `aacdbe0` (`aacdbe07e022e420740ccb327fcbd3191377cadd`), same head as Tracks 1–10. **Date:** 5 Dec 2026. **Scope:** MCP Tool Bridges / Multiagent masterbook notes (605 lines, written from scratch; source `mcp_tool_bridges_multiagent_complete_masterbook_3_5mtm.pdf`, no date/version/metadata stated in the notes). Fit is STRONGEST of the two Batch C books — the book's headline pack (Pack 3, bridge hardening) names the vault's MCP `--http` endpoint directly. Packs 1–2 are context, Packs 3–4 are the vault fit, Packs 5–9 are mostly hub/TCS/council-side with vault amendments. The book itself lives in this repo as draft PR #57 — out of scope, untouched; its file list is verified below.

**Track 12 contribution: 0 BLOCKER, 1 MAJOR, 2 MINOR (b1, b2, b3)** + 3 B-plans + 6 amendments to existing R/G/D plans + 2 new decisions (labeled Track 12 — see numbering warning) + 12 handbook corrections. All three findings are new; nothing here duplicates M1/R3, M3/R7, M6/R13, M7/R12, m1/R4, m4/R24, m17/R22, A1, or the R29 job-registry work. No file was modified, no branch checked out, no PR opened, no merge. Repo verified clean at `aacdbe0` before and after all reads. (Note: two MEMORY.md watcher diffs arrived mid-track — other chats' LexiForge work, unrelated to this track; no action taken.)

*Folded into this report 5 Dec 2026 after Track 11 landed. Track 12's decisions D14/D15 are renumbered D18/D19 below (Track 11 took D14–D17). Track 12's full findings file remains at `~/workspace/your_files/godot4-asset-vault-mcp-bridges-lens-track12-findings.md`.*

**Ports, stated once so nothing conflates them:** REST is **8787**, keyed (`X-Vault-API-Key` / `Authorization: Bearer`, `studio_service/vault_rest_api.py:57-72`); MCP `--http` is **8790**, unauthenticated, no Origin/Host check (`tools/audio_studio_mcp_server.py:118-140`, `:307-308`). Two ports, two protocols, two auth postures. Every finding below names which one it is about.

---

### MAJOR findings (1)

#### b1 — MCP `--http` (8790) has no Origin/Host validation: DNS-rebinding pivot to all 20 forge tools (Pack 3 §3.3)

Pack 3 §3.3's rule is Origin validation with a 403 for anything that is not the server's own origin, plus Host-header validation — the fix the MCP spec made mandatory on 2025-11-25 after CVE-2025-66416. The vault's `ForgeHTTPHandler` has neither. `tools/audio_studio_mcp_server.py:118-140` (`do_POST`):

```python
def do_POST(self) -> None:
    if self.path.rstrip("/") != "/mcp":
        self._json(404, {"error": "not_found"})
        return
    try:
        length = int(self.headers.get("Content-Length", "0"))
        if length > MAX_HTTP_BODY_BYTES:
            self._json(413, {...})
            return
        message = json.loads(self.rfile.read(length).decode("utf-8"))
        response = handle_message(message)
```

No `Origin` read, no `Host` read, no auth read anywhere in the handler — a repo-wide grep for `Origin|Authorization|API_KEY|Bearer|token` across the file returns only the `--host` CLI default (`:307`, `default="127.0.0.1"`) and the startup line (`:315-316`). The handler does enforce the 1 MiB body cap (m22/P45, `:122-126`) and serves `/health` + `/tools` on GET (`:110-116`) — the body-cap half of Pack 3 is done; the Origin/Host half is entirely absent. Default bind is loopback-only (`:307`) on port 8790 (`:308`), and `--http` is opt-in (stdio is the default) — those are the only mitigations in place.

**Why this is not a duplicate of M3/R7:** M3 is "no auth on `--http`", and R7's fix is "honor `VAULT_API_KEY` + warn on non-localhost bind". R7's key is opt-in — when no key is configured, R7's auth does nothing and only the warning fires, so after R7 lands as written the endpoint is *still* open to rebinding in the default configuration. The Origin/Host gate is a distinct control that protects even with no key set; with a key set it is defense-in-depth. The two compose (see the R7 amendment below), but neither subsumes the other.

**CVE grounding (verified, not assumed):** CVE-2025-66416 is real — MCP Python SDK < 1.23.0, DNS rebinding protection disabled by default for HTTP-based servers on localhost without authentication using FastMCP with streamable HTTP or SSE transport, fixed in 1.23.0, CVSS 8.1 (v3) / 7.6 (v4), CWE-1188, stdio unaffected (verified via web search 5 Dec 2026; GHSA-9h52-p55h-vw2f; CVE-2025-66414 is the TypeScript twin, fixed 1.24.0). The CVE as a *package* vulnerability is N/A for the vault — the vault has no `mcp` dependency and its server is hand-rolled stdlib — but the *attack class* is live here by hand: an unauthenticated localhost HTTP MCP endpoint with no Origin/Host validation is exactly the vulnerable configuration the CVE describes, minus the SDK.

**Impact bounds, stated honestly:** the attacker needs Glenn to run the server with `--http` (opt-in) and to visit a malicious page while it runs. When both hold, the page can POST any JSON-RPC call to `127.0.0.1:8790/mcp` — `forge_full_package` (arbitrary-write forge), `generate_android_apk_package`, `master_audio`, `tcs_probe` — with zero credentials, bypassing the same-origin policy by DNS rebinding. The path jail (M45) bounds file writes, and the read-path bypass (M4) is stats-only, so this is local forge abuse + DAW/Ollama interaction, not credential theft (no secret is ever returned in a tool result) and not arbitrary file read. Severity is MAJOR — same class as M3 on the same endpoint, and the book's headline vault finding. → **B1**

---

### MINOR findings (2)

#### b2 — No process-group reaping (`killpg`) on any subprocess site; every child inherits the full environment (Pack 3 §3.2, Pack 8 §8.1)

Pack 3's rule is `start_new_session=True` + `killpg` on timeout so a killed child cannot leave grandchildren behind, and Pack 8's is a minimal env for subprocesses. The vault has zero of either: repo-wide grep for `start_new_session|killpg|os.kill` across `tools/` + `studio_service/` + `tests/` returns zero hits, and zero `env=` arguments exist on any subprocess call — every child inherits the full process environment, including `VAULT_API_KEY` and any Ollama/image-API keys. The complete subprocess inventory at `aacdbe0`:

| Site | Call | Timeout | Notes |
|---|---|---|---|
| `tools/audio_studio_tools.py:432,440` (`tts_synthesize`) | `subprocess.run(argv, capture_output=True, text=True, timeout=120, ...)` | 120 s | argv-list, no shell; `subprocess.run` kills the direct child on timeout |
| `tools/audio_studio_tools.py:478` (`pack_cues`) | `subprocess.run(cmd, capture_output=True, text=True, cwd=str(ROOT), timeout=120)` | 120 s | re-invokes `[sys.executable, ROOT/"tools/pack_audio_assets.py"]` (W3's frozen-build blocker) |
| `studio_service/tcs_audio_bridge.py:110` (`_json_rpc_stdio`) | `subprocess.run(cmd, cwd=cwd, input=..., capture_output=True, text=True, timeout=45, check=False)` | 45 s | runs the TCS DAW MCP server (`mcp_cmd.split()`, `:359`); config-derived argv, no shell |
| `tools/sync_external_vault.py:141` (`run_cmd`) | `subprocess.run(cmd, cwd=..., capture_output=True, text=True, check=True)` | **none** | git/rsync sync helper; no timeout at all |
| `tools/verify_assets.py:510` | `subprocess.run(["git", "-C", str(self.root), "ls-files", "*.import"], ..., timeout=30)` | 30 s | read-only git call |
| `tests/test_rest_auth_bind.py:285,310-311` (REST smoke test) | `subprocess.Popen([sys.executable, "-u", "studio_service/vault_rest_api.py"], env=env, ...)` then `proc.terminate()` + `proc.wait(timeout=10)` | 15 s read deadline | the only `Popen` site; terminates + waits the direct child |

Clean side, verified: zero `shell=True` hits repo-wide — every call uses an argv list, so the book's safe-exec rule is already satisfied in shape. And no known orphan exists today: every current child is a single process (piper, `pack_audio_assets.py`, the TCS MCP server, git) that spawns no children of its own, and `subprocess.run` kills the direct child on timeout. The gap is that a future child (or a child that forks — the TCS DAW server is the likeliest) can leave grandchildren no one reaps, and `run_cmd` has no timeout at all. Hence MINOR, preventive. The fix is one shared helper, not five ad-hoc patches — and the helper also carries the minimal-env rule, since the env gap rides the same call sites. → **B2**

#### b3 — No `tools/list` schema snapshot or golden transcript replay (Pack 9 §9.1)

Pack 9's contract CI is a `tools/list` snapshot test plus golden transcript replay. The vault has the count half and nothing else: `tools/audio_studio_mcp_server.py:144` pins `EXPECTED_TOOL_COUNT = 20  # Pinned deliberately (M25)`, and the self-test asserts the protocol version and six canned calls (`:185-190`, `:201-202`) — but nothing asserts the 20 tool *names, descriptions, or input schemas*. A rename, a dropped field, or a description drift in any tool ships silently to every client; the count pin cannot see it. (Tool count itself re-verified: `len(TOOLS) == 20` by import at `aacdbe0`; the entries are not plain dicts, so the count — not the names — is what the import asserted.)

This is distinct from R23 (golden tool-*selection* eval: prompts → expected tool) — B3 is schema *stability* (the tool surface itself) plus replay of recorded request/response pairs. It is also the vault half of the book's decoder row 8 ("Tool name/schema changes silently → snapshot test, lockfile"). The 15-row decoder (set #21) has no snapshot row — this rule exists only in the 22-row table. → **B3**

---

### Amendments to existing plans (no new findings)

**Amendment to R7 (M3, MCP `--http` auth + bind guard) — per-session random token + compose with B1.** Pack 3's token shape is a *per-session random token* (from a 0600 file or env var), not only a static configured key. R7 gains: when `VAULT_API_KEY` is unset, the `--http` server mints a random per-session token at startup (printed once to stderr, optionally written to a 0600 file) so `--http` is never unauthenticated by default. Composition note (records the B1/R7 relationship): with the key/token set, B1's Origin/Host gate is defense-in-depth; without it, B1 is the primary control — which is why B1 may land before R7 if R7's token design stalls. No change to R7's bind-warning half. Also: if the vault ever adopts FastMCP (D4/R30a), the `mcp` pin must be ≥ 1.23.0 — the version that fixes CVE-2025-66416's DNS-rebinding default.

**Amendment to R13 (M6, stdio worker threads) — per-call deadline + killpg helper.** Pack 7's timeout rule is that the server-side execution timeout is slightly *shorter* than the client's, so a hung tool never holds a worker forever. R13's worker dispatch gains a per-call deadline (shorter than the client's timeout) on top of the per-backend timeouts that already exist (Ollama 180 s, TTS/pack 120 s, TCS stdio 45 s). And any subprocess a worker spawns goes through B2's helper (process-group kill on deadline expiry), not a bare `subprocess.run`.

**Amendment to R29 (M2, async jobs) — job worker uses the B2 helper; audit-trail shape already covered.** The Pack 6 audit-trail rule (`request_id` + `idempotency_key` on every mutating call) is already in R29's scope — no change, recorded here so nobody re-files it. New line: the R29 job worker spawns forge subprocesses through B2's helper, so a timed-out job kills the whole process group, not just the direct child. (Track 4's RenderTask-shape amendment — progress as a 0..1 float, cancellable, `job_id`-addressable — stands unchanged.)

**Amendment to R24 (m4, response-size discipline) — adopt the Pack 6 pagination shape.** Pack 6's cap is ≤ 50 rows + `total_matches` with a cursor. R24's summary for `forge_full_package` gains that shape as the pagination contract for list-like outputs: when `include_artifacts` is on, the artifacts array carries `total_matches` and a `next_offset` cursor instead of (or in addition to) the raw array. Optional refinement, not a new acceptance line — R24's summary + opt-in-full-array fix stands.

**Amendment to G3 (G3, `CONTRIBUTING.md`) — record Pack 5 + Pack 6 operating rules.** Pack 5's "1 Git Job per Clone" (one worktree per task, no shared-clone parallel builds) and Pack 6's disk-handoff rule (self-contained prompts, no live-memory handoffs) are already the operating model in this program — G3's `CONTRIBUTING.md` should record them as written rules alongside the merge loop, token-scope rule, 2,000-minute cap, and worktree discipline already scoped there.

**Amendment to D4 (FastMCP migration — defer) — protocol-version evidence.** Spec 2026-07-28 verified real (see C-B3). Any future migration negotiates **2026-07-28**, not 2024-11-05; the vault's current `PROTOCOL_VERSION = "2024-11-05"` (`tools/audio_studio_mcp_server.py:31`) stays a deliberate compatibility pin, not a stale default. Recommendation unchanged: defer.

---

### MCP-bridges-lens PR plans (draft plans only)

**B1 — Origin/Host 403 gate for the MCP `--http` endpoint (b1). After R7 (may land first if R7 stalls).** Branch `fix/mcp-http-origin-host-gate`. Scope: in `ForgeHTTPHandler` (`tools/audio_studio_mcp_server.py:100-140`), validate the `Origin` header on `do_POST /mcp` (reject a non-empty Origin whose host is not the server's own host) and the `Host` header (reject values that are not `localhost` / `127.0.0.1` / `[::1]` / the configured `--host`); return a 403 JSON-RPC error on mismatch; allow requests with no `Origin` (non-browser clients — curl, the MCP self-test, Python clients — send none). Apply the same Host check to `do_GET /tools`. Document the correct auth header in the handler docstring or `FORGE_MCP.md` — `X-Vault-API-Key` or `Authorization: Bearer` (the book's `X-Bridge-Token` is invented; see C-B1). Do NOT copy the book's Pack 3 middleware verbatim — its IPv6 parse is broken (see C-B7). Files: `tools/audio_studio_mcp_server.py`, tests (new `tests/test_mcp_http_rebinding.py`). Acceptance: a POST to `/mcp` with `Origin: https://evil.example` returns 403 and no tool runs; a POST with `Host: evil.example` returns 403; a POST with no Origin and no key (default config) still works; the existing `--self-test` still passes; 227 tests pass. **Sequencing note:** after R7 (same endpoint; B1's 403 test runs against the R7-shaped handler) — but buildable standalone, and may land first if R7's token design stalls, since B1 protects exactly the no-key configuration R7 leaves open. Must land before R30b (Streamable HTTP) — a Streamable endpoint without an Origin gate repeats CVE-2025-66416 in the new transport.

**B2 — Shared subprocess helper: process-group reaping + scrubbed env (b2). Before R29.** Branch `feat/subprocess-group-reaping-helper`. Scope: one helper — e.g. `run_child(argv, timeout, cwd, env=None)` in `studio_service/` — that starts the child in its own process group (`start_new_session=True`), kills the whole group on timeout (`os.killpg`), waits, and passes a minimal env (PATH + `SystemRoot`/`SystemDrive` on Windows + explicitly passed keys; never `VAULT_API_KEY` or Ollama/image-API keys unless the child needs them). Adopt at all five production sites (`tts_synthesize` ×2, `pack_cues`, `_json_rpc_stdio`, `run_cmd`, `verify_assets` git call) and at the REST smoke test's `Popen` (terminate → killpg + wait). `run_cmd` gains a timeout (default 120 s) — it has none today. Files: new helper module, `tools/audio_studio_tools.py`, `studio_service/tcs_audio_bridge.py`, `tools/sync_external_vault.py`, `tools/verify_assets.py`, `tests/test_rest_auth_bind.py`, tests (new `tests/test_subprocess_helper.py`). Acceptance: a child that spawns a grandchild and sleeps past the timeout leaves zero processes (ps check in the test); `tts`/`pack_cues` happy paths unchanged; `run_cmd`'s timeout does not break sync; 227 tests pass. **Sequencing note:** before R29 (R29's job worker uses the helper); otherwise independent — the helper is standalone and can land any time.

**B3 — `tools/list` schema snapshot + golden transcript replay (b3). With Q4; after R5.** Branch `test/mcp-tools-list-snapshot`. Scope: a snapshot test asserting the exact 20 tool names + their `inputSchema` JSON, against a checked-in golden file `tests/golden/mcp_tools_list.json` (regenerated only by an explicit `--update-snapshots` flag, never auto-updated in CI); plus golden transcript replay fixtures — recorded `tools/call` request/response pairs for the six self-test calls (initialize, ping, tools/list, forge_status, tcs_probe, no_such_tool) in `tests/golden/mcp_transcripts.jsonl`, replayed against `handle_message` with byte-stable expected outputs. Files: new `tests/test_mcp_tools_snapshot.py`, `tests/golden/mcp_tools_list.json`, `tests/golden/mcp_transcripts.jsonl`. Acceptance: renaming a tool or changing a schema field fails the snapshot test; replaying the six transcripts against `handle_message` produces the recorded responses; `EXPECTED_TOOL_COUNT = 20` stays as the count pin (the snapshot is the schema pin). **Sequencing note:** with Q4 (golden fixtures live in `tests/golden/`); after R5 (rides the stdio test file R5 creates).

---

### Handbook corrections verified (MCP Tool Bridges book, vault-relevant)

- **C-B1 — Pack 4's JS snippet names the WRONG auth header.** `X-Bridge-Token` is invented: zero hits repo-wide. The vault accepts `X-Vault-API-Key` or `Authorization: Bearer` — `studio_service/vault_rest_api.py:57-72` (`_require_auth`: `header = (self.headers.get("X-Vault-API-Key") or "").strip()`; `auth` stripped of a `Bearer ` prefix; `if header == self.api_key or auth == self.api_key`). Any bridge-client template must use those two headers. Note the REST key is opt-in (`"" = no auth`, `:54`) and `/health` stays open — the MCP endpoint (8790) has no equivalent at all, which is b1.
- **C-B2 — CVE-2025-66416 is real; the CVE is N/A for the vault, the attack class is not.** Verified via web search 5 Dec 2026 (GHSA-9h52-p55h-vw2f; NVD): MCP Python SDK < 1.23.0, DNS rebinding protection disabled by default for HTTP servers on localhost without auth using FastMCP with streamable HTTP or SSE, fixed in 1.23.0, CVSS 8.1 (v3) / 7.6 (v4), CWE-1188, stdio unaffected. CVE-2025-66414 is the TypeScript twin (fixed 1.24.0). The vault has no `mcp` dependency, so there is no package to patch — but the hand-rolled stdlib server reproduces the vulnerable configuration by hand, which is b1. Do not file the CVE as a vault dependency finding.
- **C-B3 — Spec 2026-07-28 verified real.** The current MCP spec version 2026-07-28 (with the 2025-11-25 Origin-validation mandate that followed CVE-2025-66416) is the version a migration negotiates; the vault's `PROTOCOL_VERSION = "2024-11-05"` (`tools/audio_studio_mcp_server.py:31`) is a deliberate compatibility pin. Carried into the D4 amendment above.
- **C-B4 — 20 tools vs the book's 5–15 ceiling is a guideline, not a vault defect.** The vault's 20 tools are a single cohesive forge domain (one server, one purpose); splitting them would add servers, not value. The live consolidation question is TCS's 75 tools (book D4, TCS-side). Vault disposition: keep 20, note the ceiling. No plan.
- **C-B5 — Retry budget: Glenn's 2 wins, but there is no retry code in the vault to apply it to.** Zero `retry|retries|max_retries|backoff` hits across `tools/` + `studio_service/` + `tests/`. Glenn's 2 is a workspace rule (RSI pilot, reconciliation loops), not a vault constant — it stands as the cap for any future retry code (R29 idempotency, R13 workers). The book's 3–5 has no vault surface today.
- **C-B6 — The notes' decoder diff ( §12 C7) is WRONG; the real diff is 3 carried, 1 changed, 11 dropped, 18 new.** The notes claim "10 carried, 5 dropped, 1 changed, 12 new" — but the old side alone (10+5+1) totals 16, not 15. Row-by-row match by symptom, verified against both tables (set #21's 15-row decoder, `mcp-servers-agent-orchestration-master-handbook-notes.md:866-883`; this book's 22-row decoder, `mcp-tool-bridges-multiagent-master-handbook-notes.md` §10.2): **carried 3** — wrong-tool consolidation (15#6 → 22#7, ceiling tightened 8–15 → 5–15), zombie/hung child (15#10 → 22#3 killpg + 22#10 timeout/kill/wait), huge-payload cap (15#13 → 22#9, cap shape differs); **changed 1** — stuck-retrying (15#5 isError+hint → 22#11 retry budget 3–5 + idempotency); **dropped 11** — stdout purity (#1, #2, #15), Node boot (#3), enum constraints (#4), path jail (#7), Wi-Fi bind (#8), async jobs (#9), off-scope drift (#11), compaction SHAs (#12), FTS5+sqlite-vec (#14); **new 18** — Origin/Host 403, concurrency hammering, connection drops, stale token, restart lock, schema snapshot, audit trail, capability registry, SDK pin/deprecation, stale params, contract test, fuzzing, malformed JSON-RPC, checksum, SDK break, browser automation, agent-stops-responding, and the killpg split. The "keep both decoders" conclusion stands and strengthens: the 22-row table drops exactly the rows that map to live vault work — stdout purity (R5), the path jail (M45), async jobs (M2/R29), and the Wi-Fi bind (M3/R7's bind half). The 15-row decoder is the only one naming those classes.
- **C-B7 — Pack 3's IPv6 middleware snippet is broken; do not paste it verbatim.** `host.split(":")[0]` on `"[::1]:8000"` yields `"["`, not `"::1"` — the middleware rejects every IPv6 loopback request. B1's Host check must parse brackets (or compare against the configured `--host`).
- **C-B8 — The secret scrubber's regex gap, and no vault surface to paste it onto.** The book's scrubber covers `ghp_` / `AIza` / `Bearer` but not `github_pat_` / 1Password / MCP tokens — extend the pattern before adopting. No adoption surface exists in the vault today: no secret-bearing tool output was found (the only in-process secret is `VAULT_API_KEY`, never returned in a tool result; Ollama/image-API keys are env, never echoed), and there is no bridge client to paste the scrubber into. Correction only.
- **C-B9 — Golden Rule "0." is a typesetting bug.** The leading "0." in the book's Top 10 Golden Rules is a rendering artifact, not a rule — do not cite a "Rule 0".
- **C-B10 — `/health`, not `/healthz`.** The vault serves `/health` on both servers (MCP `do_GET`, `tools/audio_studio_mcp_server.py:110-111`; REST `/health`). The book's `/healthz` is wrong for Glenn — third book in a row to use it.
- **C-B11 — Pack 2 / Pack 4 / Pack 6 shapes already covered, no new findings.** Pack 4's 202 Accepted + `job_id` is R29's shape; Pack 2's `idempotency_key` is already in R29's scope; Pack 6's disk handoffs / self-contained prompts are already this program's operating model (carried into the G3 amendment). Recorded so nobody re-files them.
- **C-B12 — Pack 7's capability registry / SDK-pin rows are hub- and TCS-side.** The vault has no multi-agent registry surface and no `mcp` dependency, so there is nothing to pin or register here. The council pilot (hub) is the registry's home; TCS is the SDK pin's home.

---

### N/A / out of scope (stated explicitly)

**Bridges lens:**
- Pack 3 TypeScript SDK material + Pack 4's JS bridge client (AbortSignal.timeout, token-lifecycle test): N/A — no TypeScript code and no JS client exist in the vault. The `X-Bridge-Token` correction (C-B1) is the only vault-relevant residue.
- Pack 7 multi-agent orchestration (capability registry, agent handoffs, version checks): N/A vault-side — no registry surface; the council pilot is hub-side and Pack 7 is its spec, not a vault fix.
- Pack 8 FTS5 + sqlite-vec RRF: N/A — proposal-only, already recorded by the MCP track; R29's SQLite WAL queue is the live store. The 22-row decoder's RAG row (#14 in set #21) is likewise dropped, not vault-relevant.
- Pack 9 browser automation for client-side tools: N/A — no client-side tools in the vault.
- MCP resources / prompts primitives: N/A — the vault server is tools-only by design (`initialize`, `ping`, `tools/list`, `tools/call` only, `tools/audio_studio_mcp_server.py:54-72`); no `resources/read` or `prompts/get` surface exists to harden.
- `Mcp-Method` / `Mcp-Name` headers: N/A — the `--http` endpoint is single-shot JSON-RPC POST, not Streamable HTTP; D5/R30b owns the Streamable question, and B1 must land before it.
- Pack 3's middleware as a fix shape: see C-B7 (IPv6 bug). Pack 8's binary-audit material: N/A — no `.so` / native code in the vault (already covered by other tracks).
- The book's own hub/TCS-side flags are NOT vault findings: the hub DNS-rebinding gate (book D1), the TCS 75-tool consolidation (book D4, TCS half), the TCS SDK v1→v2 pin (book D6), the council-pilot worktree rules (book D8), the hub `stage.js` retry budget (book D10). All cross-repo, carried here only so nobody applies them to the vault.

---

### Book decisions — vault disposition

The book's decisions D1–D10 (book numbering) map to the vault as follows:

- **Book D1 (hub DNS-rebinding gate):** hub-side, not vault. Cross-repo note only.
- **Book D2 (vault MCP 8790 guard) → new vault decision D18 (Track 12, first).** Add the Origin/Host 403 gate (+ optional token per R7), or keep unauthenticated localhost-only and document the risk? Gates B1. Recommendation: add the gate — cheap, testable, closes the CVE-2025-66416 class; the token question rides with R7.
- **Book D3 (bridge-client auth header):** correction, not a decision — no bridge client or template exists in the vault to change; B1's docs note records the correct header (`X-Vault-API-Key` / `Authorization: Bearer`). See C-B1.
- **Book D4 (consolidate MCP tools toward 5–15):** correction, not a vault decision — the vault keeps its 20 cohesive tools (C-B4); the live consolidation question is TCS's 75, TCS-side.
- **Book D5 (protocol version on migration):** amendment to D4, not a new decision — negotiate 2026-07-28 on any future migration; keep 2024-11-05 until then. See C-B3.
- **Book D6 (SDK v2 pin):** TCS-side, not vault (no `mcp` dependency here).
- **Book D7 (adopt killpg helper) → new vault decision D19 (Track 12, second).** Build B2 now (helper + adopt at the five production subprocess sites + smoke test), or fold the helper into R29's worker only? Recommendation: build B2 now — small, testable, prevents the class everywhere including the TCS stdio child, and R29's worker then just uses it.
- **Book D8 (council-pilot worktree rules):** hub-side; the vault half is the G3 amendment (record the rule in `CONTRIBUTING.md`).
- **Book D9 (hub stage.js):** hub-side, not vault.
- **Book D10 (retry budget):** correction, not a decision — Glenn's 2 wins over the book's 3–5, and there is no retry code in the vault to apply it to (C-B5).

---

### Verdict contribution, header-count updates, build-order position

**Track 12 verdict contribution: 0 BLOCKER, 1 MAJOR, 2 MINOR** (b1 MAJOR; b2, b3 MINOR). Light-but-real fit: the book's headline pack names the vault's unauthenticated MCP endpoint directly, and b1 is the one finding in this batch that closes a named-CVE attack class by hand.

**Header-count updates applied at fold-in** (consolidated report was 0 BLOCKER / 14 MAJOR / 45 MINOR after Track 11): verdict **0 BLOCKER, 15 MAJOR, 47 MINOR** (+1 MAJOR, +2 MINOR from this track). Plans **64** (Track 11's 61; +3 B-plans from this track). Decisions **D1–D19** (Track 11's D14–D17 plus this track's D18, D19 — renumbered at fold time from the file's D14/D15 labels).

**Proposed build-order position:** **B1 immediately after R7** (same endpoint; B1 may land first if R7's token design stalls, and must land before R30b/Streamable HTTP). **B2 before R29** (R29's job worker uses the helper; otherwise standalone, any time). **B3 with Q4** (golden fixtures live in `tests/golden/`; after R5, whose stdio test file it rides). Fold-in build order: B1 goes immediately after R7 in the R-chain, B2 right after B1 (before R29), B3 right after Q4. Full order: … R7 → B1 → B2 → R8 … → R29 … → Q4 → B3 → G4 … → R30.

---

### Cross-PR flag: TEN handbook PRs collide on `docs/handbooks/README.md`

Verified live via `gh` (5 Dec 2026): PR **#57** (draft, open, head `docs/handbooks-mcp-tool-bridges-multiagent-10pack-2026-12-04`) adds `docs/handbooks/README.md` (9 lines) + `mcp_tool_bridges_multiagent_complete_masterbook_3_5mtm.pdf`. Ten open handbook PRs now collide on that file: **#48** (Performance Profiling), **#49** (MCP Servers), **#50** (Media/FFmpeg/yt-dlp), **#51** (Python API), **#52** (Git/CI-CD), **#53** (Testing/QA), **#54** (Docker/DevOps), **#55** (Local AI), **#56** (OSS Licensing/SBOM), **#57** (MCP Tool Bridges/Multiagent). `docs/handbooks/` does not exist on main at all, so each PR independently creates the file — **only the first-merged applies cleanly; the other nine need rebases.** Suggested order: **#48 → #49 → #50 → #51 → #52 → #53 → #54 → #55 → #56 → #57** (chronological). All ten are docs-only drafts, open, awaiting Glenn's merge.

---

### Track note

- Bridges track: 0 BLOCKER, 1 MAJOR, 2 MINOR new (b1 Origin/Host gate, b2 killpg helper, b3 tools/list snapshot) + 3 draft B-plans (B1, B2, B3) + 6 amendments (R7 per-session token, R13 per-call deadline + killpg, R29 worker uses B2 helper, R24 pagination shape, G3 operating rules, D4 protocol-version evidence) + 2 new decisions (D18 Track 12 first, D19 Track 12 second — renumbered D18/D19 at fold time) + 12 handbook corrections (C-B1–C-B12) + 1 decoder-diff correction (C-B6: the notes' 10/5/1/12 is wrong; real diff is 3 carried, 1 changed, 11 dropped, 18 new). Head verified `aacdbe07e022e420740ccb327fcbd3191377cadd`, tree clean before and after all reads; nothing was run that writes into the repo tree. (The `PYTHONPATH=tools python3 -c "from audio_studio_mcp_server import TOOLS"` import used to verify the 20-tool count reads the module only; no repo file was written.)

## TypeScript MCP Servers / Zod Schemas 10-pack lens (Track 13)

**Book:** TypeScript MCP Servers, Zod Schemas & Local Tool Bridges 10-pack master handbook, notes `~/workspace/research_notes/typescript-mcp-servers-zod-schemas-master-handbook-notes.md` (537 lines; source PDF 12 pp A4, 1,293,541 bytes, real Title/Subject metadata — Subject names "MCP TypeScript SDK v2, Zod 4.6, Streamable HTTP, DNS-Rebinding 403, Safe Subprocess & Vitest CI" — Author "Sovereign Engineering Masterbook Series", no date/version). Book in this repo as draft PR **#58** (head `docs/handbooks-typescript-mcp-servers-10pack-2026-12-05`, README.md **58 lines** + PDF — file list verified live via `gh` by this track; the README is 58 lines, not the usual 9, because it carries a full per-book entry: fit section, C14 correction, corrections list, decoder note, decisions list, merge note — see the cross-PR flag below). Pack map: 10 Gallery/Decoder/Index first, then 1 MCP TS SDK v2 Core, 2 Zod 4.6 Tool Contracts, 3 Streamable HTTP & 403, 4 Resources & Path Jailing, 5 Safe Subprocess Bridges, 6 REST / Ollama Adapters, 7 TS MCP Clients & Hosts, 8 ESM Packaging & Logs, 9 Vitest & Security CI.

**Fit, verified:** HIGH — as a **port target / greenfield spec, not a patch**. C14 (verified in the vault by this track): zero `.ts` files, zero `package.json`, zero `node_modules`, zero `@modelcontextprotocol` references, zero TypeScript mentions in `tools/` + `studio_service/` — there is no TypeScript MCP server anywhere in the program (the notes verify the same for the Pathfinder hub: Python FastAPI, 189 `.py`, 0 `.ts`; and the council overlay: Python `tools/chain-mcp/server.py`). The vault's MCP server (`tools/audio_studio_mcp_server.py`, stdlib, stdio + `--http` 8790, 20 tools) is the port target for the book's Pack 3 hardening rules. The book's example ports are the vault's exact ports — Pack 3 binds **8790**, Pack 6 bridges **127.0.0.1:8787** — so the snippets look paste-ready for the vault and are not (C1, C2, C7).

### Verdict contribution

**0 BLOCKER, 0 MAJOR, 0 MINOR new** + **0 TS-plans** + **5 amendments** (B1, R17, B2, D4, G3) + **3 new vault decisions** (D20–D22) + **14 handbook corrections** (C-TS1–C-TS14). A port-target lens with zero new vault findings is the honest result: the vault has no TypeScript code, and every live vault gap this book names is already a filed finding with a plan (b1/B1 for the 8790 gap, m2/R17 for schema validation, D4/R30a for migration). What the book adds is implementation traps for those plans, a Windows-reaping hole in B2, wire-change evidence for D4, and three decisions. Report totals move to **0 BLOCKER, 15 MAJOR, 47 MINOR; 64 plans; 22 decisions** (decisions only).

**Build-order position:** no TS-plans exist, so nothing is inserted into the chain. The amendments ride with their host plans: B1 after R7 (C1 trap), R17 in the R-chain (strict-key half), B2 after B1 / before R29 (Windows reaping), D4 and G3 are docs/evidence, no build order.

**Eleven-way cross-PR flag (D8 update):** PR #58 verified live via `gh` — draft, open, head `docs/handbooks-typescript-mcp-servers-10pack-2026-12-05`, head SHA `33692682cabb7251eb2dc058e0951d7a5d7447c0`, adds `docs/handbooks/README.md` (**58 lines** — a full per-book entry, not the 9-line stub) + `typescript_mcp_servers_zod_schemas_complete_masterbook.pdf`. ELEVEN handbook PRs now collide on `docs/handbooks/README.md` (it does not exist on main, so only the first-merged applies cleanly). Suggested order, chronological: **#48 → #49 → #50 → #51 → #52 → #53 → #54 → #55 → #56 → #57 → #58.**

### Amendments to existing plans (no new findings)

**Amendment to B1 (b1, MCP `--http` Origin/Host 403 gate) — exact hostname comparison, never prefix matching (notes C1, HIGH).** B1's plan says "reject a non-empty Origin whose host is not the server's own host" but never states how the host is compared — and the book's flagship snippet does it wrong: `req.headers.origin.startsWith("http://127.0.0.1")` passes `http://127.0.0.1.evil.com` (a DNS-rebinding origin) and any port, while rejecting `http://localhost:*` origins even though `localhost:8790` is in the book's own `ALLOWED_HOSTS`. B1 gains: parse the Origin URL (`urllib.parse.urlparse`) and compare `hostname` exactly against the allowed set (`localhost`, `127.0.0.1`, `::1`, the configured `--host`); never `startswith` on the raw Origin string; the Host-header half already uses exact matching (B1's plan) — keep it that way, and keep the C-B7 bracket rule (`[::1]` must parse, not `split(":")[0]`). B1's acceptance gains one test case: a POST to `/mcp` with `Origin: http://127.0.0.1.evil.com` returns 403 and no tool runs (same for `http://localhost.evil.com`); a POST with `Origin: http://localhost:8790` is allowed. Do NOT paste the book's Pack 3 middleware verbatim — it is bypassable as printed, the same way set #52's was broken (C-B7, IPv6) in the same place.

**Amendment to R17 (m2, schema hardening) — `.strict()`-style rejection of unknown argument keys (Pack 2).** m2 already names the gap ("No `additionalProperties: false` anywhere") but R17's scope and acceptance do not include it: R17 adds enums + required/type validation + actionable errors, and its acceptance is "tools/list shows the enums; unknown kind → isError with the valid list; missing required arg names the arg". The uncovered slice is real and verified: `call_tool` (`tools/audio_studio_tools.py:981-985`) dispatches `handler(arguments or {})` with no unknown-key check anywhere (zero `additionalProperties|unknown.*arg|unexpected.*arg|extra.*key` hits in `tools/audio_studio_tools.py` + `tools/audio_studio_mcp_server.py`), and every handler reads only known keys via `arguments.get` / `arguments[...]` — so a client passing a misspelled optional arg (e.g. `outpout_dir` for `output_dir`, `taget_lufs_db` for `target_lufs_db`) gets it silently dropped and the default applied, with no error naming the mistake. That is exactly the hallucinated-key class Zod `.strict()` catches. R17 gains: reject (or, if Glenn prefers the warn half of D3's shape, warn-and-name) any argument key not in the tool's declared `inputSchema.properties`, with an `isError` message naming the unknown key, the tool, and the valid keys. Acceptance gains: `tools/call` with an unknown key returns `isError` naming the key; a call with only valid keys is unaffected; the B3 snapshot test (which pins the schemas) covers the property lists this check reads. No new finding — m2 already files the gap; this completes R17's scope.

**Amendment to B2 (b2, subprocess helper) — the helper must reap process groups on Windows too (notes C11).** B2's plan specifies `start_new_session=True` + `os.killpg` — a POSIX-only shape. `os.killpg` is Unix-only; on Windows the helper needs the Windows path (`CREATE_NEW_PROCESS_GROUP` via `start_new_session=True`, then `taskkill /T /F` or `CTRL_BREAK_EVENT`) or grandchildren leak on the laptop, where the forge actually runs (Windows paths `C:\godot4-asset-vault`; `tts_synthesize` runs piper and `pack_cues` re-invokes the packer there). The TS book's own win32 code has the same hole the other way: its table promises `taskkill /T /F` but the code does `child.kill("SIGKILL")`, which kills only the direct child — table and code disagree, and the book's win32 snippet must NOT be copied either. B2 gains: the helper takes a platform branch (POSIX `killpg`; Windows `taskkill /T /F` or console-control event), and its acceptance gains a Windows-side check (Glenn's laptop or a Windows runner — it cannot run on this Linux VM): a grandchild-spawning child past timeout leaves zero processes on Windows as well as POSIX. The stdout-cap overshoot by one chunk in the book's snippet (`if (out.length < 65536) out += d` appends a whole chunk past the cap) is noted for the helper's own cap, if B2 adopts one.

**Amendment to D4 (FastMCP migration — defer) — 2026-07-28 wire-change evidence (notes C9).** Track 12's amendment already records that any future migration negotiates 2026-07-28 and keeps 2024-11-05 until then. This book supplies what that negotiation actually entails, which no earlier book stated: no `initialize` handshake, no protocol sessions / `Mcp-Session-Id`, new required `server/discover` method, per-request `_meta` carrying protocol version + client capabilities mirrored into `MCP-Protocol-Version` / `Mcp-Method` / `Mcp-Name` headers (mismatch → 400 / `-32020` HeaderMismatch), GET stream removed, `logging/setLevel` removed, list results must carry `ttlMs` + `cacheScope`. A builder following the book would use the right entry points (which negotiate both eras) but would not know to implement `server/discover` if hand-rolling, nor that the Inspector with default flags tests only the old handshake. The book's decoder even drops set #52's `Mcp-Method` / `Mcp-Name` header row — a coverage regression on the new spec's most mechanical requirement, and the third decoder-keeping data point (see D22). D4's evidence gains this list; the R30a migration scope, when it is ever written, must include `server/discover` + header mirroring, not just the entry-point swap. Recommendation unchanged: defer.

**Amendment to G3 (G3, `CONTRIBUTING.md`) — never paste MCP book auth headers unverified (notes D9).** This is the third printing of the wrong-header error class across the MCP books (set #52's invented `X-Bridge-Token`, C-B1; this book's `X-API-Key`, C-TS7 — the notes count three; the two verified in this program are those two). G3's `CONTRIBUTING.md` gains one standing rule alongside the merge loop, token-scope rule, 2,000-minute cap, and worktree discipline: every bridge snippet's auth header must be verified against the target service's code before it is copied (`studio_service/vault_rest_api.py:57-72` for the vault — `X-Vault-API-Key` or `Authorization: Bearer`); a snippet whose header was not verified against code is not paste-ready, however plausible it looks. The rule is process, not code — no file changes beyond G3's doc.

### Handbook corrections verified (TypeScript MCP book, vault-relevant)

- **C-TS1 — Pack 3 Origin check prefix bypass (HIGH, notes C1).** `origin.startsWith("http://127.0.0.1")` passes `http://127.0.0.1.evil.com` and any port; rejects `http://localhost:*` while `localhost:8790` sits in `ALLOWED_HOSTS`. Parse the origin URL and compare `hostname` exactly. Do not paste this snippet — it is the book's flagship security code and it is bypassable as printed. B1 amendment above.
- **C-TS2 — Pack 3 omits `toNodeHandler` (HIGH, notes C2).** `createMcpHandler` returns a framework-agnostic handler; it is not a `node:http` request listener. Verified usage is `toNodeHandler(handler)` from `@modelcontextprotocol/node`; the book never imports that package. As printed, the snippet fails type-check (and the 403 middleware around it never runs, because the handler never gets invoked correctly). Port-target note: the vault's stdlib server does not use `toNodeHandler`; any TS port must include it, and the hub's FastAPI port of Pack 3 needs the equivalent handler wiring (FastAPI middleware, not a Node adapter). Correction, not a vault code finding.
- **C-TS3 — Pack 1 `ping` example is v1-shaped (MEDIUM, notes C3).** Raw shape as `inputSchema` (`{ echo: z.string().max(120) }`); v2 `registerTool` takes a Zod object — wrap it: `z.object({ echo: z.string().max(120) })`. Pack 2's own example does it right; Pack 1 contradicts it. Book-internal, no vault surface (the vault's schemas are hand-written dicts, not Zod).
- **C-TS4 — Pack 9's tests do not run as printed (MEDIUM, notes C4).** The contract test uses `client` without ever instantiating it; the 403 test uses `fetch(url, …)` where `url` is never defined. Both throw `ReferenceError` as printed; the assertions themselves (`.strict()` rejection → `isError`, evil Origin → 403) are the right tests. B1's test file (`tests/test_mcp_http_rebinding.py`) must not copy this scaffolding — define the client and the URL.
- **C-TS5 — "extra.signal" is v1 terminology (MEDIUM, notes C5).** In v2 the handler context is `ServerContext` and the signal is `ctx.mcpReq.signal` (`extra.*` → `ctx.mcpReq.*` is a codemod mapping). Copying "extra.signal" into v2 code gets `undefined` and a subprocess that never cancels. Port-target note: the vault's cancel shapes are B2's helper + R13's per-call deadline (Python-side); a TS port must use `ctx.mcpReq.signal`.
- **C-TS6 — No SDK version pinned; 2.0.0–2.2.0 carry CVE-2026-111770 (HIGH, notes C6).** **Verified via web search 5 Dec 2026** (Tenable GHSA-jm63-cq47-j5jp; OSV; o3.security; arklink — all four agree): `@modelcontextprotocol/server` 2.0.0–2.2.0 (affected range ≥2.0.0 <2.3.0) reintroduced the exact cross-client leak Pack 1 warns about — a shared stateless transport or shared `McpServer`/`Server` instance delivers one HTTP client's responses and notifications to another (messages matched by JSON-RPC id alone; SDK clients number from 0, so ids collide in normal use). Fixed in **2.3.0**, which **refuses to be shared** (second `connect()` rejects with `ALREADY_CONNECTED`; a stateless transport rejects its second request) — upgrading alone breaks a non-factory app, so the factory code change is mandatory, not optional. CVSS 7.7. **Pin `@modelcontextprotocol/server >= 2.3.0` (2.4.0 current as of 8 Nov 2026).** Vault disposition: **no package to patch** — the vault has no TS server and no `mcp` dependency (zero hits, verified) — the pin is D21's standing rule for any future TS server, not a vault dependency finding. Do not file a dependency finding against a dependency that does not exist. The October 2026 advisory wave's siblings (CVE-2026-111767 un-scoped `InMemoryTaskStore`, CVSS 8.6; token-audience checks; `maxToolInputElements`) are **reported, not independently verified** per the notes — do not cite them as verified.
- **C-TS7 — Pack 6 example header wrong for the vault (MEDIUM, notes C7).** The snippet bridges `http://127.0.0.1:8787` with header `"X-API-Key"`. The vault accepts **`X-Vault-API-Key` or `Authorization: Bearer`** — verified in code by this track (`studio_service/vault_rest_api.py:57-72`: `header = (self.headers.get("X-Vault-API-Key") or "").strip()`; `Authorization` stripped of a `Bearer ` prefix; `if header == self.api_key or auth == self.api_key`). Pasted verbatim against the vault, the book's example 401s. Third printing of this error class across the MCP books (set #52's `X-Bridge-Token`, C-B1, was the earlier verified instance). The book's rule ("verify the exact header name") is right; its example is wrong for the one local service whose ports it uses. Never paste the header; copy the shape. G3 amendment above.
- **C-TS8 — 35× misattributed; CSP catch and 4.5 regression unmentioned (MEDIUM, notes C8).** `z.compile()` alone is 3–9× on valid input; 35× is `.validate()` + `z.compile()` on **invalid** input versus `.safeParse().success` — the book's decoder states the pair correctly, but Pack 2's header drops the invalid-input qualifier. Also unmentioned: `z.compile()` **silently no-ops under a strict CSP / no-eval environment** (returns the schema uncompiled, no error) — the speedup just vanishes; and **never pin zod 4.5** (recursive-schema memory regression, fixed in 4.6) — pin **zod ≥ 4.6** (4.6.7 current as of Nov 2026). Port-target rule (D21).
- **C-TS9 — 2026-07-28 wire changes never described (MEDIUM, notes C9).** See the D4 amendment above: no `initialize`, no sessions, `server/discover` required, header mirroring (mismatch → 400 / `-32020`), GET stream removed, `ttlMs` + `cacheScope` on list results. The decoder drops set #52's `Mcp-Method` / `Mcp-Name` row. In-memory tests exercise the old handshake, not the new wire — only the `serveStdio` / `createMcpHandler` entry points negotiate the new revision.
- **C-TS10 — Codemod ≠ spec migration (LOW, notes C10).** Pack 1's matrix lists `npx @modelcontextprotocol/codemod@latest v1-to-v2` as the upgrade path for the spec change; the codemod handles package renames only. Adopting 2026-07-28 is architectural (switch to `serveStdio` / `createMcpHandler` entry points) and explicitly not codemod-automatable per the official codemod docs. Prompt 4's two-step is correct; the matrix is not.
- **C-TS11 — Pack 5 win32 path doesn't reap grandchildren (LOW, notes C11).** Table promises `taskkill /T /F`; code does `child.kill("SIGKILL")` (direct child only). Stdout cap overshoots by one chunk. Table and code disagree. B2 amendment above.
- **C-TS12 — Unsourced numbers (LOW, notes C12).** "Startup from 2.5 seconds down to < 120 ms" has no fixture and no machine. "Running natively on Node 22+" omits that type-stripping needed `--experimental-strip-types` before Node 22.18 — a builder on Node 22.0–22.17 following the book gets a flag error, not a running server.
- **C-TS13 — Decoder is not a superset (LOW, notes C13).** 22 rows; ~12 of set #52's rows dropped (headers, async jobs, worktrees, idempotency, secret scrub, confirm gate), ~13–15 genuinely new; restores set #21's stdout-purity row. Keep all three decoders (D22).
- **C-TS14 — The task brief's repo premises were wrong (BRIEF CORRECTION, notes C14, verified in code by this track).** The Pathfinder hub is **Python FastAPI, not TS/JS** (notes: 189 `.py`, 0 `.ts`; only `hub/app/static/stage.js` + `face.js` are JS). The council overlay "TS MCP server" is **Python** (`tools/chain-mcp/server.py`, stdlib-only, 6 tools, 2024-11-05 over stdio). The vault has **zero TypeScript surface** (zero `.ts`, zero `package.json`, zero `node_modules`, zero `@modelcontextprotocol` refs — this track's greps). The book's fit must be judged as a port target and a greenfield spec, never as a patch to existing TS code — there is none.

### Verified correct (do not re-litigate)

- v2 split packages (`server`/`client`/`core`/`node`/`express` + `fastify`/`hono`), v2 stable 2026-07-27, spec 2026-07-28, v1.x maintenance line (1.32.2, `2025-11-25`) — official SDK README + npm, Nov 2026 (notes; the split is corroborated by the CVE-2026-111770 advisory naming `@modelcontextprotocol/server` 2.x as the v2 line).
- GHSA-345p-7cg4-v4c7 / CVE-2026-25536 (CVSS 7.1, SDK 1.10.0–1.25.3, fixed 1.26.0, 4 Feb 2026) — the factory rule's citation is exact (notes; corroborated by the CVE-2026-111770 write-ups describing the same id-collision mechanism in the v2 rewrite).
- `npx @modelcontextprotocol/codemod@latest v1-to-v2 .` verbatim — official v2 migration guide (notes).
- `createMcpHandler`, `serveStdio`, `McpServer`/`registerTool`/`registerResource`/`ResourceTemplate`, `InMemoryTransport.createLinkedPair()` — official v2 docs + tutorials on SDK 2.4.0 (notes).
- Retry ≤2 matches Glenn's rule — **the first MCP book to encode it** (sets #21/#52 said 3–5; this book says 1–2 jittered for GET/search, 0 for mutating POST, 0 for long LLM/render with progress notifications instead). The standing framing "the MCP books contradict Glenn's retry rule" is now outdated — the TS book agrees with Glenn. No new decision: the rule is already the workspace rule and the vault has zero retry code (C-B5 verified).
- tsup, MCP Inspector, `AbortSignal.any`, `detached: true` + `kill(-pid)` — all real (notes).
- CVE-2025-66416 DNS-rebinding (CVSS 8.1) — already verified in set #52 (Track 12).

### N/A / out of scope (stated explicitly)

**TypeScript MCP lens:**
- Pack 1 v2 SDK code, Pack 2 Zod schemas, Pack 7 TS clients/hosts, Pack 8 tsup/ESM packaging: N/A as vault code — no TS package exists in the vault to migrate, validate, host, or bundle. The portable halves are the amendments above (B1 exact-hostname, R17 strict keys, D4 wire evidence, D21 version floors).
- Pack 4 resources (`registerResource` / `ResourceTemplate`): N/A — the vault server is tools-only by design (`initialize`, `ping`, `tools/list`, `tools/call` only); no `resources/read` surface exists to register. The jail half is already M45 (Python spelling).
- Pack 5 subprocess bridges as TS code: N/A — no TS bridge exists; the Python spelling is B2 (amended above for Windows reaping). The minimal-env allow-list half (`{ PATH, HOME }`) is the same shape as B2's scrubbed env.
- Pack 6 REST/Ollama adapters as TS code: N/A — no TS adapter exists; the vault's REST bridge is Python and its auth header is C-TS7. The timeout/retry discipline ports to the hub's Ollama calls (Python), not to vault code.
- Pack 9 Vitest contract tests: N/A as vault tests — no TS server to test in-process. The vault's Python equivalents are R5 (stdout purity), B1's rebinding test, and B3 (schema snapshot). Pack 9's SHA-pin rule matches Glenn's recorded decision (D11 territory, already recorded).
- Pack 10 blueprints A–D as builds: N/A — all four are TS-server builds (stdio server, Streamable HTTP hub, CLI/REST bridge, multi-server orchestrator). Blueprint B's *shape* is the port target for B1/R7 (8790) and the hub's C1 fix; the builds themselves are D20's second half, not vault PRs.
- The book's hub/TCS/overlay-side flags are NOT vault findings: hub DNS-rebinding fix via FastAPI port (book D3), hub `stage.js:320` `/map/generate` timeout (book D5), overlay protocol 2024-11-05 upgrade-or-leave (book D6), TCS 75 tools vs the 5–15 ceiling (book D7, TCS-side). All cross-repo, carried here only so nobody applies them to the vault. The vault keeps its 20 cohesive tools (C-B4, unchanged).

### Book decisions — vault disposition

The book's decisions D1–D10 (book numbering) map to the vault as follows:

- **Book D1 (first TS MCP server: greenfield or port-first?) → new vault decision D20.** Port-first: the live holes (vault 8790, hub C1) are Python and need Pack 3 ported (B1/R7 already planned), not a new TS server. Greenfield TS server second, only if a TS surface is actually wanted. Recommendation: port-first.
- **Book D2 (pin the versions the book doesn't) → new vault decision D21.** `@modelcontextprotocol/server >= 2.3.0` (CVE-2026-111770), `zod >= 4.6` (never 4.5). Any future TS server PR must carry these floors in `package.json`, not "latest". No TS server exists today, so this is a standing port-target rule, not a code change. Recommendation: adopt the floors as a standing rule.
- **Book D3 (hub DNS-rebinding fix: port Pack 3 to FastAPI):** hub-side, not vault. Cross-repo note only.
- **Book D4 (vault 8790 auth: bearer auth + Host/Origin 403):** covered by existing vault decision D18 (MCP 8790 guard, gates B1) — no new decision. The TS book's Pack 3 shape is the same fix B1 already plans, with the C1 exact-hostname trap added by this track's amendment.
- **Book D5 (`stage.js:320` timeout):** hub-side, not vault. Cross-repo note only.
- **Book D6 (overlay protocol 2024-11-05: upgrade or leave):** overlay-side, not vault. Cross-repo note only.
- **Book D7 (TCS 75 tools vs the 5–15 ceiling):** TCS-side, not vault (no code exists to change yet — a design decision, not a patch). Cross-repo note only.
- **Book D8 (adopt the ≤2 retry table as the program standard):** correction, not a decision — the table already is Glenn's rule, the TS book is the first to encode it, and the vault has zero retry code to apply it to (C-B5). Recorded in Verified correct above.
- **Book D9 (never paste MCP book auth headers):** amendment to G3, not a new decision — a standing process rule in `CONTRIBUTING.md` (see above).
- **Book D10 (keep all three MCP decoders) → new vault decision D22.** #21 (15 rows), #52 (22 rows), #57 (22 rows). None is a superset of the others; each drops rows the next builder needs. Recommendation: keep all three as the reference set for any future TS server / MCP work.

### Track note

- TypeScript MCP Servers / Zod Schemas 10-pack lens: 0 BLOCKER, 0 MAJOR, 0 MINOR new + 0 TS-plans + 5 amendments (B1 exact-hostname, R17 strict unknown-key rejection, B2 Windows reaping, D4 2026-07-28 wire evidence, G3 header-verification rule) + 3 new vault decisions (D20 port-first, D21 version floors, D22 keep all three decoders) + 14 handbook corrections (C-TS1–C-TS14) + cross-PR flag to eleven (#48 → #58) + D8 updated. Thin by design — a port-target lens on a repo with zero TypeScript — but real: the C1 trap would have shipped inside B1 as written, B2 as written does not reap on Windows, and the version floors are the standing rule the next TS PR needs. Head verified `aacdbe0`, tree clean before and after all reads; nothing was run that writes into the repo tree.

## OSS Licensing / Compliance / SBOM v1.1 delta (Track 15)

*Folded into this report 5 Dec 2026 after Track 13 landed. Track 15 adds no counts, plans, or decisions — one S6 amendment only. Track 15's full findings file remains at `~/workspace/your_files/godot4-asset-vault-oss-v11-delta-track15-findings.md`.*

**Baseline:** main `aacdbe0` (`aacdbe07e022e420740ccb327fcbd3191377cadd`), same head as Tracks 1–14. **Date:** 5 Dec 2026. **Scope:** OSS Licensing / Compliance / SBOM masterbook **v1.1** delta — the v1.1 section of `~/workspace/research_notes/oss-licensing-compliance-sbom-master-handbook-notes.md` (462 lines total; v1.1 section lines 17–110; v1.1 PDF 1,494,330 bytes, 12 pp A4, Title "…Masterbook (v1.1 Patched)", Author "Sovereign Engineering Masterbook Series", Subject dropped). Diff method (per the notes): full-text extraction of both PDFs (`pdftotext -layout`) and line diff — exactly **4 change sites, all in Packs 6 and 9**; everything else text-identical. This track does NOT re-audit the v1 findings (Track 11: s-M1, s-M2, s-m1–s-m7; S1–S6; W2f/W1a; D14–D17 — read in full at report lines 1633–1778). The book lives in this repo as draft PR #56 — out of scope, untouched; its head commit is verified below. No file was modified, no branch checked out, no PR opened, no merge. Repo verified clean at `aacdbe0` before and after all reads.

**Track 15 verdict contribution: 0 BLOCKER, 0 MAJOR, 0 MINOR new.** No new findings, no new S-plans, no new vault decisions. One amendment (S6). The v1.1 delta changes one plan's starting shape and the status of four book corrections; it adds no vault work.

**Numbering note:** the book's new decisions are D11/D12 in the BOOK's numbering. In the consolidated report, D11 (SHA pinning + Dependabot) and D12 (test-runner policy) are already taken. This track maps both book decisions below and concludes **neither becomes a vault decision** (book D11 is already inside S6's scope under the report's D11; book D12 is Tagger-side). No "D20 (Track 15, first)" label is created, so the parent has nothing to renumber for this track.

---

### Delta summary — the 4 change sites, mapped

| Site | Book label | What changed in v1.1 | Track 11 mapping | Vault disposition |
|---|---|---|---|---|
| 1 — Pack 6 ecosystem table, C++/DAW/Audio row | C1 FIXED | "JUCE/Tracktion AGPLv3 vs. Commercial" → "GPLv3 vs. Commercial" | Not filed by Track 11 (TCS-side; Track 11 noted book D7 as cross-repo) | N/A — zero JUCE/Tracktion hits, zero AGPL strings in the vault |
| 2 — Pack 6 "Dual-Licensed C++ Frameworks" callout | C1 FIXED | "GPLv3 (not AGPLv3—no SaaS network-use trigger)"; consequence now stated. Wording loss: "and license keys" dropped from the tracking sentence | Same as Site 1 | N/A — same as Site 1; license-key tracking is TCS-side (book D7) |
| 3 — Pack 9 CI workflow | C2 PARTIALLY FIXED | Fragment answered (`on: [pull_request, push]`, complete step list, header "(Complete, SHA-Pinned Fail-Closed CI Gate)"); SHAs still `@<40-char-commit-sha>` placeholders | Track 11's C2 (same: gate fragment + mutable pins) | S6 amendment (below) — template now usable as a starting shape; real SHAs + `permissions:` + `name:` still owed |
| 4 — Pack 9 policy tiers + exit-code comment | C5 PARTIALLY FIXED | Carve-out named in two places ("exempt own GPL-3.0 on GPLv3-by-design repos"; "allowlist own GPL-3.0 in policy") but not designed; NOT carried into Pack 10 | Track 11's C5 (same: hard-block tier vs Tagger) | No change — zero GPL deps in the vault; Tagger lens still owes the mechanism (book D4/D12) |

---

### Correction mapping — C1 / C2 / C3 / C5 (book labels; Track 11 adopted the same numbering for its vault-relevant corrections)

**Book C1 — FIXED (Sites 1–2).** The AGPLv3 mislabel for JUCE/Tracktion Engine is gone from both Pack 6 sites, and the book now states why it matters (no AGPL network-use trigger). Vault verification: `grep -rni "juce|tracktion"` across `tools/` + `studio_service/` + `docs/` + `*.md` + `THIRD_PARTY_LICENSES.md` returns zero hits; `grep -rni "agpl"` across `*.py`/`*.md`/`*.yml` (excluding `.git`) returns zero hits. The vault has no JUCE/Tracktion code and no AGPL strings anywhere — there is nothing in the vault to correct. The one wording loss ("and license keys" dropped from the tracking sentence) is TCS-side: the notes say the TCS lens should keep license-key tracking anyway (book D7); the vault has no license keys to track. **No vault change.**

**Book C2 — PARTIALLY FIXED (Site 3).** The fragment charge is substantially answered: the workflow now has `on: [pull_request, push]` (note: push included, so the gate runs on push to main too, not PR-only), a complete step list, and all three actions pinned as `@<40-char-commit-sha>` placeholders with inline warnings (`# pin exact commit SHA (never @v4)`, `# CycloneDX 1.7 JSON (never @v0)`, `# never @master!`). The SHA charge is only half-answered: a placeholder is not a pin. Still missing: a `name:` line, a `permissions:` block, and step names (step `name:` labels were dropped — steps are now bare `- uses:` lines). No JDK/Android setup was added — correctly, since a pure SBOM/license gate needs none. **Vault change: S6 amendment only (below).** Track 11's C2 stands as "partially fixed", not "fixed".

**Book C5 — PARTIALLY FIXED (Site 4).** The GPL carve-out for a GPL-first repo is now named in Pack 9 in two places — a real improvement over v1, which never considered a GPL-first repo. But it is a parenthetical, not a worked policy: no allowlist snippet, no `.license-waivers.json` entry shape, no statement of how the exemption is expressed in Trivy config. And it is **not carried into Pack 10**: the decoder row ("Block GPL/research deps on pull requests — Fail-closed Trivy SBOM license scan") and Golden Rule 9 ("block GPL-*, AGPL-*, CC-BY-NC*, and NOASSERTION before code merges to main") still read as unconditional. The Tagger lens still has to design the carve-out mechanism (book D4/D12) and reconcile it with the Pack 10 reading. **No vault change:** the vault is MIT/CC0 with zero GPL deps (Track 11 verified: no GPL/AGPL/CC-BY-NC strings in code/docs), so S6 adopts the tier as-is with no carve-out. Track 11's C5 stands as "partially fixed (vault N/A)".

**Book C3 — STILL WRONG.** `severity: "HIGH,CRITICAL"` is retained verbatim next to `scanners: "license"`. The suspect combination survives the revision untouched; the book still never explains the interaction. Track 11's C3 stands unchanged: S6 drops the severity line, and the Trivy behavior verification is still open as part of S6's work (the book's D11 also names it). **No vault change.**

**Still wrong / untouched (for the record, all verified in the notes' v1.1 section):**
- **C17 — STILL WRONG (wording).** Pack 8's Free + Pro Flavors row is unchanged — "never include GPL/CC-BY-NC code in Free if Pro links the same core" still reads as if the flavor boundary contains copyleft. Vault: N/A — the vault has no Free/Pro flavor boundary (the only "free tier" hit repo-wide is vendored third-party prose, `vendor/cc0_topdown/dungeon/README.md:71`, "one free tier from the selodev catalog" — not a vault edition boundary; dual editions are HuntingDog's, not the vault's).
- **C18 — STILL UNSOURCED.** "CISA 2026 elements" framing in Pack 7 is unchanged. Track 11's C18 stands: do not cite "CISA 2026" as a dated standard.
- **C6 / C19 — UNTOUCHED.** Pack 2's clean-room text is unchanged; the Atlas #16 caution (a hand-coded reimplementation is NOT automatically clean-room; the question is the copied schema files) still needs attaching by the lens. Cross-repo (Atlas); Pack 2 is N/A for the vault (Track 11).
- **C7–C16, C20 — stand as filed.** All repo-fact corrections are untouched by the revision; no v1.1 change bears on them.

---

### Book decisions D11/D12 — vault disposition (no new vault decisions)

The book's new decisions are defined in the notes (lines 433–434):

- **Book D11 (v1.1) — "Pack 9 gate is now a usable template, not a fragment — but the lens must resolve real 40-char SHAs for actions/checkout, anchore/sbom-action, and aquasecurity/trivy-action before it lands anywhere, and add `permissions:` + `name:`. Do NOT paste the book's `<40-char-commit-sha>` placeholders. Also verify the C3 severity question (still open) as part of the same work."** → **No new vault decision.** The work it names is already inside S6's scope: S6 is a "SHA-pinned rewrite" that says "rewrite with full 40-char SHA pins per D11" — and the report's D11 IS the vault's SHA-pinning policy decision (adopt 40-char SHA pinning + Dependabot). Resolving the specific SHAs is S6's implementation, not a new choice for Glenn — the policy choice was already made. What v1.1 changes is the starting shape (see the S6 amendment below). The C3 severity verification is likewise already in S6's scope (Track 11's C3).
- **Book D12 (v1.1) — "Tagger GPL carve-out policy shape: the book now names the exemption but gives no mechanism — the lens must specify it (own GPL-3.0 allowlisted by PURL / repo scope in `.license-waivers.json`, or a Trivy policy exception) and reconcile it with Pack 10's unconditional decoder row and Golden Rule 9."** → **Cross-repo (Tagger), no vault decision.** The vault has zero GPL deps; there is no carve-out to design here. The Tagger lens owns the mechanism (book D4/D12).

---

### Amendment to an existing plan (no new findings)

**Amendment to S6 (Pack 9 license/SBOM gate) — v1.1 template is now usable as a starting shape; scope and gating unchanged.** v1.1's Pack 9 gate is no longer a fragment: it has `on: [pull_request, push]`, a complete step list, and all three actions as `@<40-char-commit-sha>` placeholders with "never @v0 / never @master" warnings. S6's rewrite now starts from that structure instead of rebuilding from the v1 fragment. What v1.1 does NOT change:
- (a) The placeholders are not pins — S6 still must resolve real 40-char SHAs for `anchore/sbom-action` and `aquasecurity/trivy-action`. The checkout SHA is already resolved in-repo: the forge-check draft already pins checkout `11d5960a326750d5838078e36cf38b85af677262` (Track 11's C2), so only the two scanner actions are new resolutions.
- (b) Still missing `name:`, a `permissions:` block, and step names — S6 adds them (v1.1 dropped the step `name:` labels; S6 puts them back).
- (c) The trigger adds nothing — the forge-check v2 draft already triggers on `pull_request` + `push` + `workflow_dispatch` (`~/workspace/your_files/godot4-asset-vault-forge-check-workflow.yml:68-71`), which covers v1.1's `on: [pull_request, push]` as a subset.
- (d) The `severity: "HIGH,CRITICAL"` line is still wrong (C3) — S6 still drops it and still owes the Trivy behavior verification.
- S6's gating is unchanged (needs S1 + S5 + D15); its position in the build order is unchanged; it still produces a draft file under `~/workspace/your_files/` for Glenn's browser (token-blocked). No new finding; the gap is the template's starting shape, S6 owns it.

---

### Handbook corrections — status after v1.1 (vault-relevant)

- **C2 — PARTIALLY FIXED** (was: fragment + mutable pins). Fragment answered; SHA placeholders remain. S6 amendment above.
- **C3 — STILL WRONG.** `severity: "HIGH,CRITICAL"` + `scanners: "license"` retained verbatim. S6 drops the severity line (unchanged).
- **C5 — PARTIALLY FIXED, vault N/A.** Carve-out named, not designed; Pack 10 still unconditional. Tagger-side work remains (book D4/D12).
- **C1 — FIXED, vault N/A.** AGPLv3 → GPLv3 for JUCE/Tracktion. Zero vault surface (verified above).
- **C17 — STILL WRONG (wording), vault N/A.** Pack 8 Free/Pro row unchanged. No vault flavor boundary.
- **C18 — STILL UNSOURCED.** "CISA 2026 elements" unchanged. Do not cite as a standard.
- **C6 / C19 — UNTOUCHED.** Pack 2 clean-room / Atlas #16. Cross-repo (Atlas).
- **C7–C16, C20 — stand as filed.** No v1.1 change bears on them.

---

### N/A / out of scope (stated explicitly)

- **Pack 6 JUCE/Tracktion correction (C1):** no JUCE/Tracktion code, no AGPL strings in the vault (verified above). TCS-side only.
- **Pack 9 trigger (`on: [pull_request, push]`):** already covered by the forge-check draft's existing trigger (`:68-71`). Nothing to add.
- **Pack 9 GPL carve-out (C5/D12):** zero GPL deps in the vault; S6 adopts the Hard Block tier as-is. Tagger-side only.
- **Pack 8 Free/Pro flavors (C17):** no flavor boundary in the vault. HuntingDog-side if anywhere.
- **Pack 2 clean-room (C6/C19):** N/A for the vault (Track 11). Atlas-side.
- **Book decisions D1–D10 (the book's numbering):** stand as filed in Track 11's N/A section — cross-repo, NOT vault decisions. The book's D3 maps to vault S6 + D15; the book's D10 maps to vault S1 + W2f. (Numbering warning honored: no vault decision is called "D3" or "D10" — the report's D3 is the unknown-SFX-kind call and its D10 is pip → uv.)

---

### Cross-PR flag: unchanged for #56

Verified live via `gh` (5 Dec 2026): PR **#56** (draft, open, head `docs/handbooks-oss-licensing-compliance-sbom-10pack-2026-12-04`) head SHA is `418a2a31037ea7d6c2c4e553021e474edde0d41e` — the v1.1 update in place, matching the handoff's `418a2a3`. This is an **update, not a new PR**, so the cross-PR flag does NOT change for #56. (The flag overall moves only via #58/#59 — Tracks 13/14's territory, not this track's.)

---

### Verdict contribution, header-count updates, build-order position

**Track 15 verdict contribution: 0 BLOCKER, 0 MAJOR, 0 MINOR new.** No new findings, no new S-plans, no new vault decisions. One amendment (S6). The delta is a book-side correction status update plus one plan-shape amendment.

**Header-count updates applied at fold-in** (consolidated report was 0 BLOCKER / 15 MAJOR / 47 MINOR, 64 plans, 22 decisions after Track 13): **no change.** This track adds 0 to every count. If the report reads 0 BLOCKER / 15 MAJOR / 47 MINOR, 64 plans, 22 decisions when this track folds in, it reads the same afterwards.

**Proposed build-order position:** **no change.** S6 stays in its Track 11 position (after S1 + S5 + D15, steps in the forge-check draft). No new plan is sequenced.

---

### Track note

- OSS v1.1 delta track: 0 BLOCKER, 0 MAJOR, 0 MINOR new + 1 amendment (S6: v1.1 template now usable as a starting shape; real SHAs for the two scanner actions + `permissions:` + `name:` still owed; trigger already covered by the draft) + 0 new decisions (book D11 → S6 scope under the report's D11; book D12 → Tagger-side) + correction statuses updated (C1 fixed N/A, C2 partial, C5 partial N/A, C3 still wrong, C17 still wrong N/A, C18 still unsourced, C6/C19 untouched). Head verified `aacdbe07e022e420740ccb327fcbd3191377cadd`, tree clean before and after all reads; nothing was run that writes into the repo tree. (The only writes were this findings file, outside the repo.)

## Testing / QA v1.1 delta (Track 16)

*Folded into this report 5 Dec 2026 after Track 13 landed. Track 16 adds no counts, plans, or decisions — two amendments (R2, Q8) only. Track 16's full findings file remains at `~/workspace/your_files/godot4-asset-vault-qa-v11-delta-track16-findings.md`.*

**Baseline:** main `aacdbe0` (`chore(nits-sweep): fix or document the P45 minors`), same head as Tracks 1–15. **Date:** 5 Dec 2026. **Scope:** the v1.1 revision of the Testing & QA masterbook, as recorded in the notes' v1.1 changelog (`~/workspace/research_notes/qa-master-handbook-notes.md:29-140`, 1,863 lines total — was 1,611 at v1, +252 lines) and its inline v1.1 amendments. **This is a DELTA TRACK, not a re-audit:** the v1.1 diff is 43 lines total with exactly ONE content change site (two callouts on Pack 9 p.1) plus one typographic re-flow; everything else is byte-identical. Track 8's v1 findings (q1 MAJOR, q2–q5), Q1–Q8 plans, R2/R13/R16/R23 amendments, and decision D12 were NOT re-audited. The book lives in this repo as draft PR #53 — out of scope, untouched; its head commit is verified below. No file was modified, no branch checked out, no PR opened, no merge. Repo verified clean at `aacdbe0` before and after all reads.

**Numbering note:** the book's decisions D11–D14 below are the NOTES' own numbering (first numbered decisions recorded for this set, continuing the batch numbering), NOT the report's — the report's D11 is SHA pinning + Dependabot and D12 is the test-runner policy. This track records NO new vault decisions (see "Book decisions — vault disposition"). Nothing in this file needs a D20+ label.

**Track 16 verdict contribution: 0 BLOCKER, 0 MAJOR, 0 MINOR new.** The delta changes nothing that is a vault defect. It yields two amendments to existing plans (R2, Q8), two verified-unchanged items (C6, C7), and one book-limitation note (decoder has no QA-M14/QA-M15 rows). A no-new-findings delta is the correct result for a 43-line patch diff.

---

### Delta disposition (all nine change sites, verified)

#### C1 — QA-M14 Rotation & Config-Change Resilience (NEW) → N/A for the vault

v1.1 adds the Pack 9 p.1 bottom-left callout (notes `:52-66`): assert `ActivityScenario.recreate()` and Compose `StateRestorationTester` survive screen rotation, dark-mode flips, and process death via `SavedStateHandle` / `rememberSaveable`, with zero duplicate collectors. The notes' own re-verification is LexiForge-scoped (zero hits at LexiForge main `20a91db`; the book's D12 adopts the shape for the LexiForge QA-M14 leg, explicitly Android-native — "the shape is Android-native; Flutter rotation needs a `pumpAndSettle` + `didChangeDependencies` equivalent, which is NOT in this book").

Vault disposition: **N/A — no surface.** The vault has no Android app, no Compose UI, no `ActivityScenario`, no `StateRestorationTester` — the entire API surface the callout names is absent. The vault is Python CLI/MCP/REST + Godot assets with no UI at all; there is no screen to rotate and no `rememberSaveable` state to restore. The closest conceptual echo — config-change resilience — has no vault analogue either: the vault reads config once at import (`studio_service/foundry_config.py`) and has no runtime config-change handling to test. The Godot side has no test harness at all (Track 8's N/A: visual regression belongs to the S2 headless-load legs, not to a Python test), and the book gives no Godot rotation shape. Do NOT file a rotation plan for the vault; do NOT extend the book's D12 to the vault. LexiForge QA-M14 remains open in code and is LexiForge's leg, not this repo's.

#### C2 — QA-M15 Physical-Device Result Format (NEW) → amendment to R2 (no new finding)

v1.1 adds the Pack 9 p.1 bottom-right callout (notes `:67-80`, inline amendment `:627-629`): record every hardware smoke run in a versioned table/JSON with six fields — `device_model`, `android_api`, `git_sha`, `cold_start_ms`, `peak_rss_mb`, and pass/fail evidence. The notes flag two gaps in the format itself: **no timestamp and no test/suite name** ("a result without a time field is unauditable across runs", see the notes' D11), and no storage location, no example JSON, no cadence beyond "every hardware smoke run". The notes' D11 recommends adopting the six fields extended with a timestamp and a test/suite name, stored as versioned JSON in-repo, one file per smoke run.

Vault check (verified by grep over `tools/` + `studio_service/` + `tests/` + `docs/` + `.github/`): **zero `cold_start_ms` / `device_model` / `peak_rss` hits anywhere** — no device-results log exists in the vault, same as LexiForge. The vault home for this format is **R2's benchmark harness**, which already records numbers but specifies no results format: R2's scope (report `:166`) commits baselines and runs a CI job with `--benchmark-save` + `--benchmark-compare-fail`, and Track 8's R2 amendment (report `:972`) adds `tracemalloc` peak-RSS + top-10 allocation reporting and records the already-measured `verify_assets.py` baselines (6.21 s cold / 1.74 s warm) as the harness's first baseline numbers. What neither specifies is the recorded-results format — QA-M15 supplies it. See the R2 amendment below. This is an amendment, not a finding: no vault defect is named, and no new Q-plan is warranted (the format rides the harness that already exists as a plan).

#### C3 — Pack 9 p.1 flake table: typographic re-flow only → no change

The 5-row flake table (Shared State / Wall Clock-TZ / Fixed TCP Ports / Blind `sleep()` / Live Network) is byte-identical in content in v1.1; only column widths shifted (notes `:81-83`). No vault impact. Track 8's q4 (fixed port 18787, decoder row 6) is untouched by this change.

#### C4 — 24-hour quarantine SLA DROPPED → workspace rule carried, NO vault change

v1's Pack 9 p.1 callout ("Fix flakes within 24 hours or quarantine with a tracked issue — never let red builds become normal") appears nowhere in v1.1 (notes `:84-96`, `:1641-1647`). "Quarantine" survives only in Pack 3 §3.2's flaky-test rule ("quarantine with an issue link and SLA") — with **no number attached**. The notes record this as a regression in the book, not a fix, and carry the rule as a standing workspace rule (notes' D13, `:1851-1855`: "Keep the 24-hour quarantine SLA as a standing workspace rule… the book's silence does not repeal it, but do not cite the book for the number anymore").

Vault check (verified by grep over `tools/` + `studio_service/` + `tests/` + `docs/`): **zero `24 hour` / `24-hour` / `24h` hits anywhere in the vault.** Track 8's Q8 runbook (report `:955-968`) says "quarantine it (skip + issue + owner + re-run count), never silently retry it in CI" — **no number attached**. So the dropped SLA changes nothing in the vault: no Q-plan text cites the book for the number, and the v1 notes' Pack 9 §9.1 Glenn line the changelog flags as weakened (PR-B "past that window", notes `:91`) is a LexiForge line, not a vault line — no such phrase exists in Track 8's section. The one delta action is the Q8 amendment below: record the 24h SLA in the runbook as a workspace rule, explicitly NOT citing the book. The rule is carried forward; the citation is corrected.

#### C5 — Test-data builders DROPPED → standing practice, NO vault change

v1's `make_user(role="admin")` factory-function callout is gone entirely from v1.1 — no replacement anywhere (notes `:97-101`, `:1648-1653`). The notes record the pattern as sound and already in use (Tagger golden fixtures, hub factories) and carry it as standing practice (notes' D14, `:1856-1859`).

Vault check (verified by grep over `tests/`): **zero `def make_` / `factory` / `Fixture` hits** — the vault has no giant fixtures and no builders today. Q4's golden-files work moves inline goldens to `tests/golden/*.json` (golden-file, not builder pattern); the regenerate script re-captures goldens from current code, which needs no fixture factory. No Q-plan change. Carried as standing practice; if a future test grows a giant fixture, the builder shape is the pattern to use — that is a practice note, not a plan.

#### C6 — Pack 3 §4 YAML starter still tag-pinned `@v4` → VERIFIED UNCHANGED, no vault change

`actions/checkout@v4` and `actions/upload-artifact@v4` are byte-identical in v1.1 (notes `:102-108`, `:728-730`, `:1578-1579`). The internal contradiction with Pack 9 §2's SHA-pinned template stands, resolved in favor of Pack 9 as before; the v1.1 patch did not touch it. Track 8's C-Q1/C-Q3 already recorded this resolution, and the vault's forge-check v2 draft already uses verified SHAs. No re-verification needed, no change.

#### C7 — `--cov-fail-under=80` still printed as a hard gate in three places → VERIFIED UNCHANGED, no vault change

Pack 3 §3.3 gate table, Pack 3 §4 starter, and Pack 9 §2 template all still print 80; Pack 9 §9.3's 75–85% meaningful-branch nuance also survives unchanged (notes `:109-113`, `:1589-1592`). Q7's ratchet rule (measure first, set the floor at measured coverage, raise per PR — never impose 80 day one) stands exactly as written; the book still presents 80 as a drop-in gate in the templates. No change. D12's gating of Q7 is unaffected.

#### C8 — Everything else UNCHANGED

Pack 9 §2 SHA-pinned template (both pins still as verified in Track 8's C-Q1), Pack 9 §3 coverage sanity check, the Pack 10 20-row decoder (no QA-M14/QA-M15 rows added — see the decoder note below), the four-pillar architecture, the Pack 10 index (still "21 Pages Total"), Packs 1–8 entire, the Top 8 Golden Rules and Templates A–C (still not reprinted, still retained in notes §10.5/§10.6).

#### C9 — No other v1 correction is touched

TQ-M1 (mutation lens), TQ-M12 (golden set / Recall@K), TQ-M13 (tool-call accuracy eval), TQ-M15 (coverage measurement) are all Pack 4 / Pack 7 / Pack 9 content that v1.1 reproduces verbatim — the book neither fixes nor breaks them (notes `:121-123`). The v1 notes' standing corrections (SHA-pin resolution, 80% ratchet, Paparazzi 1.3.5 via the Graphics notes, k6 port warning, p95 template number) all still stand as written.

---

### Amendments to existing plans (no new findings)

**Amendment to R2 (benchmark harness) — QA-M15 results format.** R2's harness records each run in a versioned JSON results file with the QA-M15 field shape, adapted for the vault: host/machine identifier (the `device_model` analogue — the machine the harness ran on: this VM, Glenn's laptop, Moto G for the S2 device legs), `git_sha` (repo head at run time), `cold_start_ms` (the harness's cold timing — R2 already measures cold/warm), `peak_rss_mb` (`tracemalloc` peak from Track 8's R2 amendment), and pass/fail evidence (benchmark pass/fail + `--benchmark-compare` result) — **plus a timestamp and a suite/test name**, the two fields the book's format omits (per the notes' D11 recommendation; a result without a time field is unauditable across runs). Storage: versioned JSON in-repo, one file per run (the notes' D11 recommended shape). `android_api` is dropped — no Android in the vault harness; do not carry a null field for it. R2's existing acceptance (harness runs locally and in CI; k6 against a test port only) gains one line: a completed harness run writes the results JSON in this format, and a second run with the same `git_sha` + suite name is comparable field-by-field. Rides with R2 (P0, do-first — already at the front of the queue); no new plan, no new decision, no build-order change.

**Amendment to Q8 (flake-triage runbook) — record the 24h SLA as a workspace rule.** Q8's `docs/testing.md` runbook gains one line: "Quarantine SLA: fix within 24 hours or quarantine with a tracked issue — 24h is a standing workspace rule (notes D13), NOT book content: v1.1 dropped the number (C4), so the runbook cites the workspace rule, not the book." The runbook's existing scope (skip + issue + owner + re-run count, never silently retry in CI) is unchanged; only the SLA number and its citation are added. Rides with Q8 (already in the queue after Q7); no new plan, no new decision, no build-order change.

---

### Handbook corrections / limitations (verified against the notes)

- **C-QA16-1 — The Pack 10 decoder has no QA-M14/QA-M15 rows.** The decoder is still 20 rows, byte-identical to v1 (notes `:1656-1660`). The two new patterns are findable only via the Pack 9 p.1 callouts, not via the triage sheet — an audit matching a rotation or device-result symptom to a decoder row will not find them there. This is a book limitation, not a vault gap: Track 8's C-Q2 (strict superset, 20 rows) still stands; the decoder simply did not grow with the patch.
- **C-QA16-2 — The v1.1 version marker is metadata-only.** "v1.1" / "Patched" appear in the PDF Title (`Testing & QA Master — Complete 10-Pack Masterbook (v1.1 Patched: QA-M14 & QA-M15)`) and nowhere in the body text (notes `:43-50`, `:1653-1655`). A printed copy is indistinguishable from v1. Placement must retitle PR #53 "… (v1.1 Patched)" — see the cross-PR note below.
- **C-QA16-3 — C6/C7 confirmed still wrong, unchanged.** The Pack 3 `@v4` pins and the `--cov-fail-under=80` hard gate are the same two v1 errors, still present in v1.1 (notes `:102-113`). Track 8's resolutions (copy Pack 9's SHA-pinned template, not Pack 3's starter; ratchet, don't impose 80) stand unchanged.

---

### N/A / out of scope (stated explicitly)

- **QA-M14 rotation (C1):** no vault surface — see the disposition above. Android-native APIs, no Android app in the vault, no Godot rotation shape in the book.
- **Packs 1–8 entire, Pack 9 §2/§3, Pack 10:** byte-identical in v1.1 (C8) — NOT re-audited, per the delta brief.
- **Test-data builders (C5):** no vault fixture to convert — zero builder/factory hits in `tests/`; carried as standing practice only.
- **The 24h SLA as a book citation (C4):** the book no longer carries it; the vault never cited it. The Q8 amendment records it as a workspace rule instead.
- **LexiForge QA-M14 / QA-M15 legs:** still open in LexiForge code (zero hits at main `20a91db`, per the notes) — cross-repo, not vault work. The notes' D12 (rotation shape adoption) is LexiForge-scoped.

---

### Book decisions — vault disposition

The notes' v1.1 decisions D11–D14 (notes `:1838-1859`) map to the vault as follows:

- **Notes D11 (adopt the QA-M15 format + storage place) → R2 amendment, not a vault decision.** The format is adopted as specified in the R2 amendment above (six fields adapted, plus timestamp + suite name, versioned JSON in-repo, one file per run). No Glenn decision is needed beyond R2 itself, which is already in the queue and gated on D12 (test-runner) via its `pytest-benchmark` note.
- **Notes D12 (adopt the QA-M14 rotation shape) → LexiForge, not vault.** Explicitly scoped to the LexiForge QA-M14 leg (orb? EditorScreen?) and the Tagger/Recovery Flutter leg. No vault surface; no vault decision.
- **Notes D13 (keep the 24h quarantine SLA as a standing workspace rule) → Q8 amendment, not a vault decision.** The rule is carried forward; the Q8 amendment records it with the correct citation. No Glenn decision needed.
- **Notes D14 (keep test-data builders as standing practice) → standing practice, not a vault decision.** No vault fixture to convert; no plan, no decision.

No new vault decision is recorded by this track. The report's D12 (test-runner + dev-dependency policy) is untouched by the delta — Q1, Q3, Q7, and the shuffle half of Q8 remain gated on it, and v1.1 changes nothing about the dependency question.

---

### Verdict contribution, header-count updates, build-order position

**Track 16 verdict contribution: 0 BLOCKER, 0 MAJOR, 0 MINOR new.** No new findings; two amendments to existing plans (R2, Q8); no new plans; no new decisions.

**Header-count updates applied at fold-in** (consolidated report was 0 BLOCKER / 15 MAJOR / 47 MINOR, 64 plans, 22 decisions after Track 13): **no change** — this track adds 0 BLOCKER, 0 MAJOR, 0 MINOR, 0 plans, 0 decisions. The R2 and Q8 amendments ride with their host plans, which are already counted.

**Proposed build-order position:** no change — no new plans to sequence. The R2 amendment rides with R2 (P0, do-first, already at the front of the queue); the Q8 amendment rides with Q8 (already in the queue after Q7). Full order otherwise unchanged.

---

### Cross-PR flag: PR #53 verified — NO change for this track

Verified live via `gh` (5 Dec 2026): PR **#53** (draft, open, head `docs/handbooks-testing-qa-10pack-2026-12-04`) has head commit **`f5407f38c56cee0aac01053784d1ca15318c2d87`** — the v1.1 update in place, matching the handoff's `f5407f3`. This is an update to an existing handbook PR, not a new PR: **the cross-PR flag does NOT change for #53.** (PRs #58 and #59 are new handbook PRs — Tracks 13/14 own their flag updates; the parent folds those.) Placement note from the notes (`:1653-1655`, `:1823-1825`): the v1.1 update swaps the PDF in place on the branch and retitles the PR "… (v1.1 Patched)" — the version marker is metadata-only, so without the retitle the revision is invisible.

---

### Track note

- Testing/QA v1.1 delta track: 0 BLOCKER, 0 MAJOR, 0 MINOR new + 2 amendments (R2 results format, Q8 24h SLA as workspace rule) + 0 new plans + 0 new decisions + 3 handbook corrections/limitations (decoder has no QA-M14/QA-M15 rows; version marker metadata-only; C6/C7 still wrong, unchanged). Head verified `aacdbe0`, tree clean before and after all reads; nothing was run that writes into the repo tree. (Note: the v1.1 diff itself is 43 lines with one content change site — a no-new-findings delta is the expected outcome for a patch of this size, and this track does not pad it into findings.)

## Godot 4 Profiling / Mobile Frame Budgets lens (Track 14)

**Baseline:** main `aacdbe0` (`aacdbe07e022e420740ccb327fcbd3191377cadd`), same head as Tracks 1–12. **Date:** 5 Dec 2026. **Scope:** Godot 4 Profiling / Mobile Frame Budgets masterbook notes (619 lines, written from scratch; source `godot4_profiling_mobile_frame_budgets_complete_masterbook.pdf`, 12 pp A4, 1,229,447 bytes, real Title/Subject metadata, Author "Sovereign Engineering Masterbook Series", no date/version metadata). Fit is MEDIUM by design — **Pack 3 + Pack 9 ONLY**. Packs 1, 2, 4–8 are N/A to the vault itself (it is a forge, not a game: no runtime, no frames, no shaders at runtime, no physics). The book itself lives in this repo as draft PR #59 — out of scope, untouched; its file list is verified below.

**Track 14 contribution: 0 BLOCKER, 1 MAJOR, 3 MINOR (pf-M1; pf-m1, pf-m2, pf-m3)** + 4 PF-plans + 4 amendments + 2 new decisions (labeled Track 14 — see numbering warning) + 13 handbook corrections. All four findings are new; nothing here duplicates M5/R8, M9/R14, m10/R10, m18/R27, q1/Q1–Q3, K1/K2/K3, the S2 legs, or the WO-001 spec. No file was modified, no branch checked out, no PR opened, no merge. Repo verified clean at `aacdbe0` before and after all reads. (Note: MEMORY.md watcher diffs arrived mid-track — other chats' IndiOSINT work, unrelated to this track; no action taken.)

*Folded into this report 5 Dec 2026 after Tracks 13/15/16 landed. Track 14's decisions D20/D21 are renumbered D23/D24 below (Track 13 took D20–D22). Track 14's full findings file remains at `~/workspace/your_files/godot4-asset-vault-godot-profiling-lens-track14-findings.md`.*

**The "(D9)" in the handoff is the BOOK's D9, confirmed.** The report's D9 is "ship the forge services as Windows `--onedir` executables" (W3) — which does not fit a VRAM texture flag. The book's decision list (§5) shows D9 as "Vault `.import` `vram_texture: false`: keep or flip?" — the book's D9, mapping to vault decision D24 (Track 14, second) below. No vault decision is called "D9" here.

---

### MAJOR findings (1)

#### pf-M1 — No asset-budget linter: `verify_assets.py` checks manifests/hashes, not budgets; the Pack 3 / Prompt 2 rules are unbuilt

Pack 3's rule is a 20-line validator over every new vault asset asserting max texture dimensions, valid `.import` VRAM mode, and triangle count; Prompt 2 is the same linter as the work order. The vault has none of it. `tools/verify_assets.py`:

- `check_pngs` (`:180-187`) checks parseability only — `png_info(path)`, fail `BAD_PNG` on error. No dims cap, no size cap.
- `check_asset_manifest` (`:250-…`) checks existence, byte size vs manifest, SHA-256 vs manifest, and PNG dims vs the manifest's `rgba` flag — all *consistency*, no *budget*.
- Repo-wide grep for `budget|2048|vram|VRAM|triangle|MAX_` in `verify_assets.py` → **zero hits**. There is no budget constant, no cap, no threshold anywhere in the verifier.
- The verifier **deliberately does NOT check `.import` files** (docstring `:60-88`): the 25 tracked theme sidecars are fabricated by `build_theme_packs.py` (the docstring says lines ~76-78; the template is actually at `:94` — stale line reference, docstring nit), `path` points at `res://.godot/imported/<name>.ctex` (a directory that does not exist in this repo), and `[deps]` is empty. Until the P13/P14 cleanup PR lands, the verifier "neither requires them nor flags their absence" — it only prints an INFO line with the tracked count (`import_sidecar_info`, `:508-…`, via `git ls-files "*.import"`, timeout 30).
- The project setting is absent too: `project.godot` has **zero** `import_etc2_astc` / `vram_compression` hits. The book's Pack 3 rule ("enable `rendering/textures/vram_compression/import_etc2_astc = true` so Android exports strip desktop S3TC/BPTC blobs") is unmet in the vault's own project — TacPlanShooter has it set; the vault project does not. The vault project is the showcase/contract project, not the shipping game, so this is a linter-check item, not a live export defect.
- **No Godot in CI at all:** the only `godot` hits in the live workflow + the three drafts are the word `godot4-asset-vault` in header comments and the forge-check draft's note that "Godot legs are local-model specs, not CI". Zero Godot steps anywhere.

**Why this is MAJOR, not MINOR:** the forge's asset contract is its core invariant for downstream consumers — TacPlanShooter vendored this pack byte-identical — and an over-budget asset ships silently today. The book's budget table names the exact failure signals: a 4096 px lossless RGBA texture in the APK, raw 80k-tri sculpts with no LODs, a 30 MB uncompressed stereo WAV BGM. The notes call the linter "the single highest-value item" for the vault. Same shape as q1 (a core invariant with zero automated proof).

**The flat ">2048 px" cap CANNOT be applied naively — the vault's own outputs exceed it.** The forge emits Play Store screenshots and backdrops taller than 2048 px: tablet10 title/screenshots at **1600×2560** (`studio_service/android_apk_bundle.py:56`, `:662` — "The enforced sizes (1200x1920, 1600x2560 = 5:8) predate that guidance"), and backdrops up to **2560×2560** (`MAX_IMAGE_DIMENSION = 2560`, `studio_service/path_sandbox.py:48`; `MIN/MAX_IMAGE_DIMENSION` documented at `:16-17`). Those are 2D UI/backdrop art — the book's own UI exception class — not VRAM gameplay textures. PF1 must classify by asset class, not apply a flat cap, or the vault fails its own gate on its own Play Store outputs. Two more class rules follow from the same evidence:

- **Audio:** BGM is WAV-only. `synthesize_bgm_loop` writes WAV via `write_wav_mono` (`android_apk_bundle.py:481-535`); there is no Ogg encoding path anywhere (only suffix-list mentions of `.ogg` — `verify_assets.py:112`, `tcs_audio_bridge.py:70`). The book's "music: streamed Ogg Vorbis" rule has no vault implementation path, so the linter's audio rule must be warn-only for BGM WAVs until an Ogg path exists — a hard fail would flag the vault's own BGM output with no fix available.
- **Meshes:** zero `.obj` / `.gltf` / `.glb` / `.fbx` / `.mesh` files in the repo — the 5,000-tri rule has no live surface. It is a forward rule for future 3D assets, not a check that can fail today.

→ **PF1** (gated on D23, Track 14, first)

---

### MINOR findings (3)

#### pf-m1 — `build_theme_packs.py:94` hard-codes `vram_texture: false` for every generated theme `.import`

`tools/build_theme_packs.py:94` writes the `.import` template with a literal:

```python
imp = f'[remap]\n\nimporter="texture"\ntype="CompressedTexture2D"\nuid="{uid}"\npath="res://.godot/imported/{png.name}.ctex"\nmetadata={{\n"vram_texture": false\n}}\n\n[deps]\n\n'
```

All 25 tracked sidecars carry it — sample `themes/ancestral_crypt/floor_atlas.png.import`: `metadata={\n"vram_texture": false\n}`. The theme atlases are **256×64** (verified: `floor_atlas.png`, `floor_atlas_n.png`, `props_atlas.png`, `wall_atlas.png`, `wall_atlas_n.png` all 256×64; built from 64×64 tiles at `build_theme_packs.py:33-38`) — the book's own UI/pixel-art exception class, so current output is correct-by-exception. It is wrong the day an HD-2D gameplay sprite flows through that generator: it ships uncompressed with no flag to change it. This is the book's D9 (keep vs flip) — a decision, not a unilateral fix. → **PF2** (gated on D24, Track 14, second)

#### pf-m2 — S2 headless legs are spec-only and unrun; no CI mechanism exists to run them

The S2 legs live only in `~/workspace/your_files/godot4-asset-vault-local-model-specs-2026-12-04.md:176-334` (`godot --headless --import`, then `godot --headless --script tools/godot_load_check.gd` per leg). The spec itself records the build VM had no Godot binary at all (`:38`, "`which godot godot4 zipalign` empty"). Verified at `aacdbe0`:

- `tools/godot_load_check.gd` **does not exist** — the S2.7 helper (§334) is a skeleton to be written, explicitly "do **not** commit it to the repo root — put it in `generated_bundles/` or `/tmp`, it is a scratch check".
- Zero Godot steps in the live workflow + all three drafts (see pf-M1).
- **K2's draft files were never written.** Track 9's K2 plan lists deliverables at `~/workspace/your_files/Dockerfile.forge` + `~/workspace/your_files/.dockerignore.forge` — both paths return "No such file or directory". The S2-runner variant (Godot headless stage/sibling image) exists only as Track 9 prose in the report, not as any draft file. The runner K2 promised does not exist yet as a file.

Credit where due: the S2.5 leg already uses the correct flag — `timeout 20 godot --headless --quit-after 60 splash_scene.tscn` (spec, S2.5) — the spec is ahead of the book's printed `--frames 300` (see C-PF3). The gap is the missing runner + the missing gate, not a wrong command. → **PF3** (+ K2 amendment below; gated on D13's image half)

#### pf-m3 — Version floors unrecorded: the 16 KB floor is 4.5, not 4.4; the vault's 4.0 contract vs the book's 4.3+/4.4+ advice is nowhere recorded in-repo

WO-001 G8 says "template ≥ 4.4" in **four places** on branch `docs/wo-001-onboard-forge` (read via `git show`, no checkout): `:111-113` ("Godot 4.4+ export templates + `zipalign -P 16`"), `:141` ("template ≥ 4.4 check + `zipalign -P 16` step"), `:180`, `:212-213` ("the package maker refuses templates < 4.4"). The profiling book corrects the floor to **4.5** (NDK r28b) — version table (§2) + Pack 9 matrix, per TacPlanShooter's own `export_presets.cfg` (see C-PF5). The vault's asset contract is **Godot 4.0+** (`project.godot:7`, `config/features=PackedStringArray("4.0")`; `README.md:15`; `tools/verify_assets.py:317`; `tools/build_pack_catalog.py:40`). At that floor, the book's 4.4+ advice is inert: ubershaders/pipeline precompilation (4.4, Forward+/Mobile only), QOA as the default WAV mode (4.4), Jolt as a default (4.6) — none of it transfers to vault-forged 4.0 assets without a contract bump, and nothing in the repo records which advice applies at which floor. The linter (PF1) needs the floor to know whether its QOA/VRAM rules apply. → **PF4** (docs-only; the WO-001 G8 correction is a spec-branch amendment for Glenn's call, not an edit made here)

---

### Amendments to existing plans (no new findings)

**Amendment to K2 (forge image spec) — Godot headless stage + the missing draft files.** K2's spec must include the Godot headless stage/sibling image that makes the S2 legs and the PF3 gate runnable in CI (the S2-runner variant Track 9 already recorded — `godot:4.4+` headless binary in a third stage or a sibling image; the forge-only image stays Godot-free and must not be bloated by default). Second half, new: **the K2 draft files do not exist** (`Dockerfile.forge` + `.dockerignore.forge` missing from `~/workspace/your_files/` — see pf-m2). The spec-writing must actually produce them; PF3 cannot be built until they exist. No change to K2's acceptance except: the spec names the Godot stage explicitly, and the files are delivered.

**Amendment to the S2 legs (local-model spec, not an R-plan) — CI shape for the legs.** The legs themselves are unchanged. The PF3 gate runs them inside the K2 image's Godot stage; the load-check helper is generated by the CI step (heredoc) per S2.7's "do not commit it to the repo root" rule — the gate must not commit a `tools/godot_load_check.gd` to the repo; and the gate scans Godot's output for `SCRIPT ERROR` / `ERROR` lines, because the exit code alone is insufficient (Godot exits 0 even when scripts fail to parse — see C-PF3). The soak shape is resolved per C-PF7: the 300-frame step (`--quit-after 300`) is the headless-gate shape; the 20-cycle reload soak is TacPlan-side.

**Amendment to Q4 (golden files) — PF1's budget fixtures live in `tests/golden/`.** PF1's pass/fail fixtures (an over-budget texture, a VRAM-mode violation, an over-threshold BGM WAV) are golden files in Q4's `tests/golden/` directory, regenerated by Q4's regenerate path. If PF1 lands before Q4, PF1 creates the directory; Q4 reuses it. No change to Q4's scope.

**Amendment to D13 (forge image) — evidence, not a decision.** D13's "same image or sibling image?" sub-question is now load-bearing for PF3, not just a packaging preference: the S2 legs + the PF3 gate need the Godot stage, and the forge-only image must stay Godot-free. K2 remains buildable without the D13 call; PF3 (the gate job) is gated on the image half, same as K3. Recommendation unchanged: spec it (K2), decide the publish half after.

---

### Profiling-lens PR plans (draft plans only)

**PF1 — Asset-budget linter in `verify_assets.py` (Prompt 2 work order; pf-M1). After R27; gated on D23 (Track 14, first).** Branch `feat/asset-budget-linter`. Scope: extend the verifier with per-class budgets — gameplay/3D textures ≤2048 px + VRAM Compressed (`.import` `compress/mode = 2` or `metadata vram_texture: true`); UI/pixel-art exception (theme atlases in the 256×64 class, filter Nearest, mipmaps false — pass); Play Store screenshots/backdrops (up to 2560) pass under an explicit 2D-UI class tag, never a flat cap; `project.godot` `import_etc2_astc = true` asserted (currently absent — the check records the absence as a failure or a documented N/A, PR picks one and states it); audio: uncompressed WAV BGM over a size/duration threshold **warns** (no hard fail — no Ogg path exists); tri-count check present but vacuous (zero meshes in repo — assert zero meshes or skip with a note). Fixtures in `tests/golden/` (Q4 amendment). Files: `tools/verify_assets.py`, tests (new `tests/test_asset_budgets.py`), fixtures in `tests/golden/`. Acceptance: an over-budget fixture (4096 px lossless texture, VRAM-mode violation, over-threshold BGM WAV) fails with a distinct code each; all 414 PNGs + 54 WAVs + 25 sidecars pass on main (the 25 sidecars pass under the UI exception); 227 tests pass. **Sequencing note:** after R27 — both extend the verifier's `check_*` functions (R27 adds content QA to `check_wavs`, PF1 adds budgets to `check_pngs`/`check_asset_manifest`/`check_wavs`); same file, avoid conflicting edits. Do NOT build a second tool — extend the verifier, per Prompt 2.

**PF2 — Per-category `vram_texture` flag in `build_theme_packs.py` (pf-m1). Independent; gated on D24 (Track 14, second).** Branch `feat/theme-vram-category-flag`. Scope: add a per-theme/per-category flag (e.g. a `vram_texture` parameter defaulting `false` for UI themes, `true` for HD-2D gameplay packs); the `.import` template at `:94` uses the flag instead of the hard-coded `false`; document the UI/pixel-art exception in the generator's docstring (and fix the stale line reference in `verify_assets.py:64` — "~76-78" → ":94" — in the same PR). Files: `tools/build_theme_packs.py`, `tools/verify_assets.py` (docstring line only), tests. Acceptance: a UI theme still emits `vram_texture: false`; an HD-2D pack emits `vram_texture: true`; regenerating the 5 themes is byte-identical to the 25 tracked sidecars; 227 tests pass.

**PF3 — Headless Godot gate in CI (S2 legs + Pack 9 soak shape; pf-m2). After K2; gated on D13's image half. DRAFT FILE, not a pushed workflow.** Branch: none — deliverable is a draft workflow file at `~/workspace/your_files/godot4-asset-vault-godot-headless-gate-workflow.yml` for Glenn to apply via browser (token-blocked, same as the other drafts). Scope: CI job running inside the K2 image's Godot stage: `godot --headless --import` on the vault project, then the S2 legs (load-check helper generated by the step per S2.7 — do NOT commit `tools/godot_load_check.gd` to the repo root), then `--quit-after 300` on the showcase scene; gate on an output scan for `SCRIPT ERROR` / `ERROR` (exit code alone is insufficient — see C-PF3); `timeout-minutes` per K1's values (job 30, step 10); never benchmark GPU time in `--headless` (dummy renderer, 0 GPU cost — the book's Pack 9 rule; assert no GPU-ms assertions in the gate). Files: draft workflow file only. Acceptance: YAML-valid; a deliberately broken `.tres` fails the gate (the output scan catches it — demonstrate with a scratch run); the S2 legs pass on main; no `.godot/` or new `.import` files are committed by the run (the gate runs in a throwaway checkout). **Sequencing note:** after K2 (needs the Godot stage in the image); the S2 legs themselves are unchanged.

**PF4 — Version-floor record (pf-m3). Docs-only; independent.** Branch `docs/version-floors`. Scope: record in a new `docs/VERSION_FLOORS.md` (or a README section — PR picks one) + one line in the `verify_assets.py` docstring: the vault's asset contract is Godot 4.0+; ubershaders/pipeline precompilation 4.4+ Forward+/Mobile only (inert under `gl_compatibility`); QOA default WAV mode 4.4+; Jolt built-in 4.4, default for new 3D projects 4.6, 3D-only; 16 KB templates **4.5** (NDK r28b) — correcting WO-001 G8's "template ≥ 4.4" in four places (filed as a spec-branch amendment note for Glenn's call — do NOT edit the `docs/wo-001-onboard-forge` branch here); Shader Baker 4.5 Forward+/Mobile only. Files: new docs file (+ docstring line). Acceptance: every version-gated claim in the book has its floor recorded with its source; the WO-001 G8 correction is filed as an amendment note, not silently applied.

---

### Handbook corrections verified (Godot Profiling book, vault-relevant)

- **C-PF1 — Pack 5's "Ubershader / Pipeline Cache in Godot 4.3+" is wrong twice — INDEPENDENTLY VERIFIED (web, 5 Dec 2026).** The version is **4.4**, not 4.3, and the mechanism covers only the **Forward+ and Mobile** renderers. Sources: the ubershader PR thread ("These improvements will only affect the _Forward+_ and _Mobile_ renderers. No changes are expected for _Compatibility_"); "Godot 4.4+ compiles pipelines in the background with ubershaders on Forward+ and Mobile" (skillsdirectory rendering-pipeline skill); "The Compatibility renderer does not support ubershaders or precompilation" (tryorbye shader-stutter runbook). Vault-verified: `project.godot:11-12` sets `renderer/rendering_method="gl_compatibility"` (desktop + `.mobile`), so the mechanism is inert for the vault as configured — the manual 2-frame warmup is the only tool on Compatibility, and the vault has no warmup code (no vault surface to fix).
- **C-PF2 — Pack 5's warmup snippet cannot work as printed (notes C2).** The quads are called "offscreen" with no camera guarantee — a mesh outside every camera's view is never drawn, so no PSO compiles. The fix is to warm up inside a camera's frustum behind the loading overlay (or a dedicated warmup `SubViewport` with a camera). No vault surface: the vault has no warmup code and no 3D scene. TacPlan-side (Prompt 3), not a vault finding.
- **C-PF3 — Pack 9's `--frames 300` flag does not exist; the real flag is `--quit-after N` — VERIFIED against Godot's docs (web, 5 Dec 2026).** Command-line tutorial: "`--quit-after` | Quit after the given number of iterations. Set to 0 to disable." Unknown CLI args are silently ignored, so the printed soak would run until the script's own `quit()` — or forever. **Vault impact: zero** — grep for `--frames|quit-after` across the vault returns nothing; no vault doc, script, or draft repeats the error. The S2.5 leg already uses the correct `--quit-after 60`. Bonus verified (same docs): `--quit-after` exits 0 even when the main scene's script fails to parse — so the PF3 gate must scan output for `SCRIPT ERROR`/`ERROR`, not just check the exit code.
- **C-PF4 — Pack 7's Jolt advice omits the opt-in (notes C4).** Jolt is built in from 4.4 but the default only for new 3D projects from 4.6, and only via the project manager; Jolt is 3D-only. Vault: no physics, no 3D bodies — N/A vault-side. (TacPlan-side: no 3D physics bodies either; its sim is a deterministic grid sim.)
- **C-PF5 — The 16 KB floor is 4.5, not 4.4 — corrects set #5 AND WO-001 G8.** Per TacPlanShooter's own `export_presets.cfg` (notes §2) + this book's Pack 9 matrix: 16 KB page-size support landed in Godot **4.5** export templates (NDK r28b). Set #5's notes say "Godot 4.4+ export templates + `zipalign -P 16`" — corrected to 4.5+ wherever quoted. WO-001 G8 says "template ≥ 4.4" in four places on branch `docs/wo-001-onboard-forge` (`:111-113`, `:141`, `:180`, `:212-213`, read via `git show`) — filed as a spec-branch amendment in PF4, not silently applied. The vault itself has no `export_presets.cfg` (zero hits, Track 5 verified).
- **C-PF6 — Draw-call budget tension (notes C6).** Pack 1 targets draws < 100–150; Pack 2 says 150–200 "saturates the driver thread". Both can be true (target vs saturation cliff), but the book never reconciles them; Prompt 1 warns at 150 — the top of the target range, i.e. at the cliff edge. Resolution: treat 150 as the hard ceiling, 100 as the target. Vault: no draw calls to count (forge, not game) — N/A vault-side, carried for TacPlan.
- **C-PF7 — Soak-count inconsistency (notes C7).** Pack 6 prescribes a 20-cycle scene-reload soak; Pack 9's gate loops 300 frames of one scene; Prompt 4 says cycle the main scene 10 times. Three soak shapes, no mapping. Resolution recorded in the S2 amendment above: the 300-frame step (`--quit-after 300`) is the headless-gate shape; the 20-cycle reload soak is TacPlan-side.
- **C-PF8 — Pack 3's VRAM arithmetic is VERIFIED EXACTLY CORRECT (notes C9) — recomputed on this VM.** 2048² RGBA8 = **16.0 MiB**; +mipmaps ×4/3 = **21.33 MiB**; ETC2 4 bpp = **2.0 MiB**; ASTC 4×4 8 bpp = **4.0 MiB**; "4–8x" exact. `compress/mode = 2` is VRAM Compressed; `import_etc2_astc` is the real project setting. Vault scale for reference: a theme atlas (256×64 RGBA8) is 0.0625 MiB raw (0.083 MiB with mipmaps) — the book's UI/pixel-art exception class. This is the most numerically solid pack in the book.
- **C-PF9 — The notes' "1024×1024 atlas sheets" is WRONG for the vault's theme packs.** Notes §3 says "The vault's theme packs are pixel-art scale (64×64 tiles, 1024×1024 atlas sheets)". Verified: every theme atlas is **256×64** (all six sampled: `floor_atlas.png`, `floor_atlas_n.png`, `props_atlas.png`, `wall_atlas.png`, `wall_atlas_n.png` across themes; built from 64×64 tiles at `build_theme_packs.py:33-38`). The 1024×1024 figure is `generate_image`'s **default sheet size** (`studio_service/image_forge.py:372-373`, clamped at `:388-389`), not a theme atlas. The budget conclusion (pixel-art exception class) still holds; the number doesn't. (Default sprite sheets are 1024×512 — `SPRITE_CELL = 256`, `SPRITE_COLS = 4`, `SPRITE_ROWS = 2`, `image_forge.py:66-68`.)
- **C-PF10 — "2–3x faster GDScript with static typing" (Pack 4) is an unverified magnitude (notes C8).** Direction is right (typed GDScript emits specialized opcodes), number is uncited and workload-dependent. Vault: no GDScript hot loops in the vault (Python forge) — N/A.
- **C-PF11 — Pack 8's `dumpsys gfxinfo framestats` needs a caveat (notes C10).** Framestats returns data only for debuggable or profileable builds; on a release APK it can come back empty unless `android:profileable` is set. Vault: no device QA, no APK — N/A vault-side, carried for TacPlan.
- **C-PF12 — Pack 1's GPU-time caveat (notes C11).** `viewport_set_measure_render_time` is a RenderingDevice-path feature; under `gl_compatibility` the GPU timer may return 0. Vault: no telemetry — N/A vault-side; the PF3 gate must not assert on GPU ms (and the book's Pack 9 rule already says never benchmark GPU time in `--headless` — dummy renderer, 0 GPU cost).
- **C-PF13 — Pack 10 decoder: 22-row count VERIFIED (counted 22 items in the notes' §Pack 10 listing).** Vault-relevant rows: VRAM 4–8x → VRAM Compressed (PF1); Android compressed export → `import_etc2_astc = true` (PF1); PR gate → `godot --headless` soak + asset budget linter (PF1/PF3). All other rows are TacPlan-side (MultiMesh, PSO warmup, threaded loading, physics, ADB, RenderDoc, thermal).

---

### N/A / out of scope (stated explicitly)

**Profiling lens:**
- Pack 1 (frame budgets, Performance monitors, Visual Profiler, orphans): N/A vault-side — the vault is a Python forge with no game loop. Verified: zero `Performance.` hits across all 17 `.gd` files in the repo. No HUD, no CSV logger, no orphan assertion to build here; Prompt 1 is TacPlan-side (gated on C-PF12 there).
- Pack 2 (MultiMesh, shared materials, overdraw, renderer table): N/A vault-side — no MeshInstance nodes, no materials in the vault's own code. The renderer table is verified correct in the notes; the vault already runs `gl_compatibility` (`project.godot:11-12`), so the "never ship Forward+ on mobile" rule is already the configuration.
- Pack 4 (GDScript hot loops): N/A — the vault's hot loops are Python/NumPy (M8/R15 territory), not GDScript. The `distance_squared_to` / `@onready` / culling patterns have no vault instance.
- Pack 5 (PSO warmup, lighting ladder): N/A vault-side — no shaders at runtime, no 3D scene, no lights. The vault's 12 `.gdshader` files are emitted assets, not runtime materials. C-PF1/C-PF2 are book corrections, not vault findings.
- Pack 6 (threaded loading, pools, soak): N/A vault-side except the emitted template — `load_threaded_request` exists only as an emitted GDScript template string in `studio_service/image_forge.py:723-747` (the `SceneTransition` snippet for forged splash scenes), not as live vault code. The 20-cycle soak is TacPlan-side.
- Pack 7 (physics, Jolt, interpolation): N/A — no physics bodies, no sim tick in the vault. C-PF4 is a book correction.
- Pack 8 (ADB, Perfetto, thermal): N/A vault-side — no device, no APK, no thermal signal. C-PF11 is a book correction, carried for TacPlan.
- Pack 9 bulk (headless soak gate as printed): the 300-frame orphan/RAM gate is a GAME gate — the vault has no benchmark scene to step. The vault-applicable slices are the asset linter (PF1) and the headless import/load-check (PF3, via the S2 legs). The APK Size & 16 KB ELF gate is S1/P44 territory (local-model spec), not this track.
- Pack 10 workflows A/C/D (CPU-vs-GPU triage, zero-hitch loading, hardware QA): TacPlan-side. Workflow B (mobile draw-call & VRAM diet) is PF1's home for the vault half.
- The book's TacPlanShooter findings are NOT vault findings: no in-game telemetry (TacPlan), threaded loading specced-not-built (TacPlan), no device QA (TacPlan), the `|| true` CI gate (TacPlan `headless-ci.yml`), the thermal leg (TacPlan `power_governor.gd`). All carried in the notes §3, none re-filed here. The vault fit ranking stands: TacPlanShooter HIGH, vault MEDIUM (Pack 3 + Pack 9 only), all other repos NO FIT.

---

### Book decisions — vault disposition

The book's decisions D1–D10 (book numbering) map to the vault as follows:

- **Book D1 (Prompt 1 frame-budget HUD + CSV logger in TacPlanShooter):** TacPlan-side, not vault. Cross-repo note only. Gate on C-PF12 (GPU timer under `gl_compatibility`).
- **Book D2 (extend `perf_stress_harness.gd` into the Pack 9 soak gate):** TacPlan-side, not vault.
- **Book D3 (Prompt 2 asset-budget linter in the vault) → new vault decision D23 (Track 14, first).** Extend `tools/verify_assets.py` with the 2048 px / VRAM-mode / 5,000-tri / uncompressed-WAV-BGM rules, or keep the verifier as manifest/hash-only? Gates PF1. Recommendation: extend the verifier — it already walks every pack; the linter slots into `check_asset_manifest` / `check_pngs` / `check_wavs`, per Prompt 2.
- **Book D4 (threaded loading screen):** TacPlan-side, not vault.
- **Book D5 (Jolt: explicitly decline for TacPlanShooter):** TacPlan-side, not vault. Recommend: record "not applicable" there.
- **Book D6 (thermal leg in PowerGovernor):** TacPlan-side, not vault.
- **Book D7 (device QA on the Moto G, Pack 8):** device-side, TacPlan scope, not vault. Resolve the C-PF11 profileable caveat for the release preset first.
- **Book D8 (PSO warmup, corrected version):** TacPlan-side, not vault. The book's snippet is broken (C-PF2); any build warms up inside a camera's frustum.
- **Book D9 (Vault `.import` `vram_texture: false`: keep or flip?) → new vault decision D24 (Track 14, second).** Keep lossless for UI themes and add a per-category flag so HD-2D packs get VRAM compression, or flip the default? Gates PF2. Recommendation: keep for UI themes, add the per-category flag — the 25 tracked sidecars stay byte-identical either way.
- **Book D10 (version-floor record):** not a new decision — PF4's scope (documentation action). Pin the profiling advice to TacPlanShooter's 4.7.2, note the vault's 4.0 contract separately, and record the corrected 16 KB floor (4.5, not 4.4). The WO-001 G8 correction rides as a spec-branch amendment note.

---

### Verdict contribution, header-count updates, build-order position

**Track 14 verdict contribution: 0 BLOCKER, 1 MAJOR, 3 MINOR** (pf-M1 MAJOR; pf-m1, pf-m2, pf-m3 MINOR). Medium fit as briefed — Pack 3 + Pack 9 only — but real: the linter is the book's single highest-value vault item, and the headless gate is the last unbuilt piece of the vault's Godot story (the S2 legs are spec-only, the K2 runner doesn't exist as a file yet).

**Header-count updates applied at fold-in** (consolidated report was 0 BLOCKER / 15 MAJOR / 47 MINOR, 64 plans, 22 decisions after Tracks 13/15/16): verdict **0 BLOCKER, 16 MAJOR, 50 MINOR** (+1 MAJOR, +3 MINOR from this track). Plans **68** (+4 PF-plans from this track). Decisions **D1–D24** (this track's D23, D24 — renumbered at fold time from the file's D20/D21 labels; Track 13 took D20–D22).

**Proposed build-order position:** **PF1 immediately after R27** (same file — both extend the verifier's `check_*` functions; R27's content QA lands first, PF1's budgets second). **PF2 and PF4 right after PF1** (PF2 is the same Pack 3 family, independent file; PF4 is docs-only, independent). **PF3 immediately after K2** (needs the Godot stage in the image; gated on D13's image half, same as K3). Fold-in build order: PF1 immediately after R27, PF2 and PF4 right after PF1, PF3 immediately after K2. Full order: … R27 → PF1 → PF2 → PF4 → R28 … → K2 → PF3 → K3 → R30.

---

### Cross-PR flag: TWELVE handbook PRs collide on `docs/handbooks/README.md`

Verified live via `gh` (5 Dec 2026): PR **#59** (draft, open, head `docs/handbooks-godot4-profiling-10pack-2026-12-05`, head SHA `776fefe40307e6c868e4ea8fa8381b916afdf5a1`) adds `docs/handbooks/README.md` (**+52 lines** — NOT the usual 9/11/13: a full fit/corrections/decisions section, not the terse stub) + `godot4_profiling_mobile_frame_budgets_complete_masterbook.pdf`. The README itself already documents the vault fit (Pack 3 + Pack 9 only; `verify_assets.py` has no budget caps; `build_theme_packs.py:94` hard-codes `vram_texture: false` (book D9); corrections C1/C2/C3/C9; the 16 KB floor at 4.5; decisions D3/D9/D10 in the book's numbering). Twelve open handbook PRs now collide on that file: **#48** (Performance Profiling), **#49** (MCP Servers), **#50** (Media/FFmpeg/yt-dlp), **#51** (Python API), **#52** (Git/CI-CD), **#53** (Testing/QA), **#54** (Docker/DevOps), **#55** (Local AI), **#56** (OSS Licensing/SBOM), **#57** (MCP Tool Bridges/Multiagent), **#58** (TypeScript MCP Servers / Zod Schemas — Track 13's, not verified here), **#59** (Godot 4 Profiling / Mobile Frame Budgets). `docs/handbooks/` does not exist on main at all, so each PR independently creates the file — **only the first-merged applies cleanly; the other eleven need rebases.** Suggested order: **#48 → #49 → #50 → #51 → #52 → #53 → #54 → #55 → #56 → #57 → #58 → #59** (chronological). All twelve are docs-only drafts, open, awaiting Glenn's merge. (PR #58's file list is Track 13's to verify; this track confirms #59 only.)

---

### Track note

- Profiling track: 0 BLOCKER, 1 MAJOR, 3 MINOR new (pf-M1 asset-budget linter, pf-m1 `vram_texture: false` hard-code, pf-m2 S2 legs unrun + no CI mechanism, pf-m3 version floors unrecorded) + 4 draft PF-plans (PF1 linter, PF2 vram flag, PF3 headless gate draft, PF4 version-floor record) + 4 amendments (K2 Godot stage + missing draft files, S2 legs CI shape, Q4 golden fixtures, D13 evidence) + 2 new decisions (D23 Track 14 first, D24 Track 14 second — renumbered D23/D24 at fold time) + 13 handbook corrections (C-PF1–C-PF13) + 1 notes correction (C-PF9: "1024×1024 atlas sheets" is wrong for theme packs — actual 256×64). Head verified `aacdbe07e022e420740ccb327fcbd3191377cadd`, tree clean before and after all reads; nothing was run that writes into the repo tree. (The `python3 -c` PNG-dimension reads and the `git show` of the WO-001 branch read repo files only; no repo file was written.)

## Godot 4 Profiling v1.1 delta (Track 17)


**Baseline:** main `aacdbe0` (`aacdbe07e022e420740ccb327fcbd3191377cadd`), same head as Tracks 1–16. **Date:** 6 Dec 2026. **Scope:** Godot 4 Profiling / Mobile Frame Budgets masterbook notes v1.1 delta record (§7, 744 lines total; source `godot4_profiling_mobile_frame_budgets_complete_masterbook_v1_1_16_cmas.pdf`, 12 pp A4, 1,230,145 bytes, Title "… (v1.1 Patched)", Author "Sovereign Engineering Masterbook Series", Producer pypdf, PDF 1.4; **Subject metadata DROPPED** — see N2). Diff method: full-text extraction of both PDFs, exactly **3 hunks, 28 changed lines** — all other content identical; decoder (22 rows), 4 prompts, 8 golden rules byte-identical. Fit is MEDIUM by design — **Pack 3 + Pack 9 ONLY**. Packs 1, 2, 4–8 are N/A to the vault itself. The book lives in this repo as draft PR #59 — out of scope, untouched; its file list is verified below.

**Track 17 contribution: 0 BLOCKER, 0 MAJOR, 0 MINOR** + 0 new plans + 3 amendments (PF3, PF4, S2-legs note — all citation-only) + 0 new vault decisions. No file was modified, no branch checked out, no PR opened, no merge. Repo verified clean at `aacdbe0` before and after all reads.

*Folded into this report 6 Dec 2026 after Tracks 17/18/19 landed. Track 17 adds no counts, plans, or decisions — three citation-only amendments (PF3, PF4, S2 legs). Track 17's full findings file remains at `~/workspace/your_files/godot4-asset-vault-godot-profiling-v11-delta-track17-findings.md`.*

---

### Delta disposition (all change sites, verified)

#### Site 1 — Pack 5 §1, warmup step 1 (C2 FIXED, with residual N1)

- v1.0: `# 1. At loading screen, instantiate a tiny offscreen warmup quad/mesh for each unique ShaderMaterial`
- v1.1: `# 1. At loading screen, place tiny warmup meshes INSIDE the active camera frustum (behind UI overlay!)`
- Verified against the raw extractions: "offscreen" has zero hits in v1.1 (1 in v1.0); the instruction now prescribes exactly what Track 14's C-PF2 demanded. **Track 14's C-PF2 is CLOSED in v1.1 as an instruction fix.**
- **N1 residual — VERIFIED against the raw extractions:** the warmup snippet's CODE is unchanged. v1.0 raw `:307-308` and v1.1 raw `:307-308` are byte-identical: `mi.position = Vector3(0, 0, -2)` + `add_child(mi); nodes.append(mi)` — no camera creation or verification. A builder copying the snippet verbatim onto a 2D loading screen still warms nothing. This is the second half of v1.0 C2, carried forward as a build requirement (book D11), not a book error.
- **Vault impact: none.** Zero `warmup|warm_up` hits repo-wide (all `.py`/`.gd`/`.md` files, verified at `aacdbe0`) — the vault has no warmup code, no 3D scene, and no loading screen to warm. The emitted `SceneTransition` template string (`studio_service/image_forge.py:723-747`) contains no warmup pass. PF3's gate has no warmup in it (confirmed: PF3's scope is `--import` + S2 legs + `--quit-after 300`; no warmup step). N1 is entirely TacPlan-side (the D8 build). No PF-plan change, no new finding.

#### Site 2 — Pack 5 §2, lighting-cost table, ubershader row (C1 FIXED)

- v1.0: `Use Ubershader / Pipeline Cache in Godot 4.3+` — "…making the second launch 100% hitch-free."
- v1.1: `Use Ubershaders (Godot 4.4+, Vulkan/Mobile Only)` — "Godot 4.4+ ubershaders eliminate Vulkan/Mobile PSO stalls (inert on gl_compatibility); keep the pipeline cache enabled so compiled shaders persist across launches."
- Verified against the v1.1 raw extraction: "4.3" has **zero hits** in v1.1; "100%" has **zero hits** (the absolute "100% hitch-free" claim is gone); "inert on gl_compatibility" is stated in-book (`:323`). Version corrected 4.3 → 4.4, renderer scope corrected to Vulkan/Mobile only, and the exact caveat Track 14's C-PF1 had to attach from outside is now in the book itself. **Track 14's C-PF1 is CLOSED in v1.1.** (Residual wording note, not filed as a correction: "eliminate … PSO stalls" is still an absolute verb, now correctly scoped to Vulkan/Mobile.)
- **Vault impact: citation-only (PF4 amendment, below).** The vault runs `gl_compatibility` (`project.godot:11-12`, re-verified) — the mechanism is inert for the vault as configured, exactly as the book now says. PF1's linter does not touch ubershaders; PF4's version-floor record still records the floor (the record is the vault's, not the book's), but its citation basis changes from "correcting the book" to "recording the book's now-correct floor". No acceptance change, no new finding.

#### Site 3 — Pack 9 §1, headless soak command (C3 FIXED)

- v1.0: `# godot --headless --path . --script res://tests/perf_budget_gate.gd -- --frames 300`
- v1.1: `# godot --headless --quit-after 300 --path . --script res://tests/perf_budget_gate.gd`
- Verified against the v1.1 raw extraction: `--frames` has **zero hits**; `--quit-after 300` is printed at `:452`. The command is now safe to paste. **Track 14's C-PF3 is CLOSED in v1.1.**
- **Vault impact: citation-only (PF3 + S2-legs amendments, below).** PF3's scope already used `--quit-after 300` on the showcase scene (Track 14 noted the S2.5 leg was ahead of the book); the book has now caught up. Zero `--frames|quit-after` hits anywhere in the vault repo (all `.py`/`.gd`/`.yml`/`.md`, verified at `aacdbe0`) — no vault doc, script, or draft ever repeated the error. The exit-code-0 caveat that makes PF3's output scan necessary (Godot exits 0 even when scripts fail to parse) is a Godot behavior, not a book claim, and stands unchanged. No acceptance change, no new finding.

#### C4 — STILL WRONG (Jolt opt-in omitted from Pack 7)

- Pack 7 untouched in v1.1. Verified against the v1.1 raw extraction: line 401 still prints "Godot 4.4+ ships built-in Jolt Physics for 3D," with **zero hits** for "4.6", "opt-in", or "physics_engine" anywhere in the extraction. **Track 14's C-PF4 stands as filed.**
- **Vault impact: PF4 keeps carrying the correction (amendment, below).** The vault has no physics bodies and no sim tick — N/A as a live surface — but PF4's version-floor record already lists "Jolt built-in 4.4, default for new 3D projects 4.6, 3D-only" in scope, and book D12 names the carrier role explicitly (attach the opt-in correction to every Pack 7 citation). PF4's scope does not change; the amendment records that PF4 is the carrier and the book still lacks it. No new finding, no new decision.

#### N2 — Metadata regression: v1.1 dropped the Subject metadata

- v1.0 carried Title + Subject + Author; v1.1 carries Title "(v1.1 Patched)" + Author only — `pdfinfo` shows no Subject line. The v1.0 Subject ("Godot 4 Performance Monitors, Visual Profiler, MultiMesh, ETC2/ASTC VRAM, PSO Warmup, ADB gfxinfo & Headless CI") was the useful one-line index of the book's contents. Same class as the QA v1.1 dropped callouts. **No vault impact** (no vault file cites the PDF's Subject metadata); recorded here so the loss is visible. No action needed.

#### Everything else — unchanged

- Pack 3 byte-identical: C-PF8's VRAM arithmetic stands as verified correct; C-PF9's "1024×1024 atlas sheets" notes error is untouched by v1.1 (it was a notes error, not a book error — the notes' §3 wording is unchanged in v1.1; the vault's theme atlases are still 256×64, re-verified by Track 14).
- 16 KB templates floor 4.5 (NDK r28b): Pack 9 CI matrix byte-identical; C-PF5 stands.
- C5/C6/C7/C8/C10/C11 (QOA default, draw-call tension, soak-count inconsistency, "2–3x" magnitude, framestats caveat, GPU-timer caveat): no diff hunks touch them; they stand exactly as filed in v1.0.
- Decoder (22 rows), 4 prompts, 8 golden rules: byte-identical.

---

### Amendments to existing plans (no new findings)

**Amendment to PF3 (headless Godot gate) — citation only.** The book now prints `--quit-after 300` (v1.1 Site 3), so PF3's scope already matches the book; no acceptance change. PF3's "(see C-PF3)" citation and the S2-legs amendment's "(see C-PF3)" become historical references to a fix that landed in v1.1 — the gate's output scan for `SCRIPT ERROR` / `ERROR` is still required (exit code alone insufficient, Godot behavior, unchanged). PF3's position (immediately after K2, gated on D13's image half) is unchanged.

**Amendment to PF4 (version-floor record) — citation basis + Jolt carrier role.** PF4's scope is unchanged in substance (it already records: vault contract Godot 4.0+; ubershaders/pipeline precompilation 4.4+ Forward+/Mobile only, inert under `gl_compatibility`; QOA default WAV mode 4.4+; Jolt built-in 4.4, default for new 3D projects 4.6, 3D-only; 16 KB templates 4.5). Two citation changes: (a) the ubershader floor is now correct in-book (v1.1 Site 2) — PF4 records it rather than correcting it; (b) the Jolt floor is still a correction the book lacks (C4 still wrong, book D12) — PF4 is the named carrier of that correction in the vault, and its record must include the opt-in (`physics/3d/physics_engine = "Jolt Physics"`), which PF4's scope as printed does not yet spell out. Acceptance gains one line: the Jolt entry names the opt-in setting explicitly.

**Amendment to the S2 legs (local-model spec, not an R-plan) — citation only.** The legs themselves are unchanged. The S2 amendment's "see C-PF3" reference is now historical (book fixed in v1.1); the soak shape resolution per C-PF7 (300-frame step is the headless-gate shape; 20-cycle reload soak is TacPlan-side) is untouched by v1.1.

---

### Book decisions — vault disposition

The book's decisions D11–D13 (book numbering) map to the vault as follows:

- **Book D11 (adopt the v1.1 warmup wording for the D8 build?) → N/A for the vault, no new vault decision.** The D8 build is TacPlan-side (the vault has no warmup code, no 3D scene, no loading screen — zero `warmup` hits repo-wide, verified). The camera-guarantee requirement from N1 (warm up inside the 3D scene or a dedicated warmup `SubViewport` with a camera; assert at least one PSO compile happened) is a TacPlan build requirement. Nothing for the vault to decide.
- **Book D12 (attach the Jolt opt-in correction to every Pack 7 citation) → no new vault decision; PF4 is the carrier.** The correction is already in PF4's scope (Jolt floor recorded); the PF4 amendment above names the carrier role and adds the opt-in setting to the acceptance. No separate decision is needed — the work is inside PF4.
- **Book D13 (delta track, not a full re-audit) → procedural, no vault decision.** This track IS the delta track. Recommendation stands: the v1.0 findings stand as filed; only §7.1–§7.3 were examined.

---

### Verdict contribution, header-count updates, build-order position

**Track 17 verdict contribution: 0 BLOCKER, 0 MAJOR, 0 MINOR.** No new findings, no new plans, no new decisions. The three sharpest v1.0 corrections (C-PF1, C-PF2, C-PF3) are all closed in-book; the one still-wrong item (C-PF4/Jolt) was already carried by PF4's scope; the one residual (N1) has no vault surface.

**Header-count updates applied at fold-in** (consolidated report was 0 BLOCKER / 16 MAJOR / 50 MINOR, 68 plans, 24 decisions after Track 14): **no change.** This track adds 0 BLOCKER, 0 MAJOR, 0 MINOR, 0 plans, 0 decisions.

**Proposed build-order position:** **no change.** No new plans; PF1/PF2/PF3/PF4 positions are unchanged (PF1 after R27, PF2/PF4 after PF1, PF3 after K2).

---

### Cross-PR flag: TWELVE handbook PRs collide on `docs/handbooks/README.md` (unchanged)

Verified live via `gh` (6 Dec 2026): PR **#59** (draft, open, head `docs/handbooks-godot4-profiling-10pack-2026-12-05`, head SHA `7b3e49530f11b3652a27446ed78dfbe673607cb9`, title already "… (v1.1 Patched)") — an update in place, so the flag does NOT change. Current file list: `docs/handbooks/README.md` (**+68 lines** — was +52 in v1.0; the v1.1 section added 16 lines, including a "## v1.1 (6 Dec 2026) — Patched" section naming the v1_1 PDF at 1,230,145 bytes / 12 pp A4, the notes §7 reference, N2, and book decisions D11–D13) + `godot4_profiling_mobile_frame_budgets_complete_masterbook_v1_1.pdf`. Note: the v1.0-named PDF (`godot4_profiling_mobile_frame_budgets_complete_masterbook.pdf`) no longer appears in the PR's changed files — the v1.1 placement swapped the filename; the v1.0 record survives in the notes (§7 method cites both raw extractions). Twelve open handbook PRs still collide on that file: **#48 → #49 → #50 → #51 → #52 → #53 → #54 → #55 → #56 → #57 → #58 → #59** (chronological suggested order). `docs/handbooks/` does not exist on main at all, so each PR independently creates the file — only the first-merged applies cleanly; the other eleven need rebases. All twelve are docs-only drafts, open, awaiting Glenn's merge. (PRs #53/#58 are Tracks 19/18's to verify; this track confirms #59 only.)

---

### Track note

- Profiling v1.1 delta track: 0 BLOCKER, 0 MAJOR, 0 MINOR new + 0 new plans + 3 amendments (PF3 citation-only, PF4 citation basis + Jolt carrier role, S2-legs citation-only) + 0 new vault decisions + 0 new handbook corrections (C-PF1/C-PF2/C-PF3 closed in v1.1, C-PF4 still wrong, N1 residual verified byte-identical in both raw extractions, N2 metadata regression recorded). Head verified `aacdbe07e022e420740ccb327fcbd3191377cadd`, tree clean before and after all reads; nothing was run that writes into the repo tree. (The `gh pr diff` reads and the raw-extraction greps read files only; no repo file was written.)

## TypeScript MCP Servers / Zod Schemas v1.1 delta (Track 18)


**Baseline:** main `aacdbe0` (`aacdbe07e022e420740ccb327fcbd3191377cadd`), same head as Tracks 1–16. **Date:** 6 Dec 2026. **Scope:** TypeScript MCP Servers / Zod Schemas masterbook notes v1.1 section (`~/workspace/research_notes/typescript-mcp-servers-zod-schemas-master-handbook-notes.md`, 595 lines; v1.1 section starts line 541; source `~/workspace/user/files/typescript_mcp_servers_zod_bridges_complete_masterbook_v1_1_19_bqdv.pdf`, 12 pp, 1,294,582 B, Title metadata "… (v1.1 Patched)", Author "Sovereign Engineering Masterbook Series", Producer pypdf, **Subject metadata DROPPED** — see C-TS16). The book itself lives in this repo as draft PR #58 — out of scope, untouched; its head is verified below. No file was modified, no branch checked out, no PR opened, no merge. Repo verified clean at `aacdbe0` before and after all reads.

**Delta scope (from the notes' v1.1 section, independently spot-checked by this track):** exactly 4 content sites. The notes diffed the two full raw extractions (`typescript_mcp_v1_0_raw.txt`, `typescript_mcp_v1_1_raw.txt` — both present, 34,423 / 34,698 bytes): **36 changed lines**, matching the notes' count exactly (this track's `diff` confirms 36 `>`/`<` lines). Everything else — decoder (22 rows), prompts, golden rules, Packs 2, 4, 5, 7, 8, 10, the Pack 9 test code — is byte-identical. This track verified all four change sites directly in the v1.1 extraction: line 139 `npm install @modelcontextprotocol/server@^2.4.0 zod (Pin >=2.3.0: fixes CVE-…`; line 170 CVE named with CVSS 7.7; line 237 the N1 import (`toNodeHandler` from `"@modelcontextprotocol/server"`); line 241 `toNodeHandler(createMcpHandler(() => createServer()))`; line 243 `isLoopbackOrigin` with `new URL(o)`; line 377 `[process.env.LOCAL_AUTH_HDR ?? "X-Vault-API-Key"]`. The v1.0 extraction carries the old forms (`startsWith` 2 hits, `X-API-Key` 2 hits).

*Folded into this report 6 Dec 2026 after Tracks 17/18/19 landed. Track 18 adds no counts, plans, or decisions — two amendments (B1, D21) + two new corrections (C-TS15, C-TS16). Track 18's full findings file remains at `~/workspace/your_files/godot4-asset-vault-typescript-mcp-v11-delta-track18-findings.md`.*

**Track 18 contribution: 0 BLOCKER, 0 MAJOR, 0 MINOR new + 0 TS-plans + 2 amendments (B1, D21) + 0 new vault decisions + 2 new handbook corrections (C-TS15, C-TS16) + 4 correction status updates (C-TS1, C-TS6, C-TS7 FIXED; C-TS2 PARTIALLY FIXED).** A delta lens on a port-target book in a repo with zero TypeScript: the two HIGHs (C1, C6) and C7 are fixed with the prescribed wording, and the one new book error (N1) lands as a standing-rule amendment to D21, not as a vault finding — there is no TS code in the vault to paste the wrong import into. Nothing here duplicates b1/B1, m2/R17, b2/B2, D4/R30a, or D20–D22.

---

### Amendments to existing plans (no new findings)

**Amendment to B1 (b1, MCP `--http` Origin/Host 403 gate) — v1.1's Pack 3 snippet is now the reference shape for B1's logic; the Host check gains the port rule.** Track 13's amendment already prescribes B1's shape (parse the Origin URL, compare `hostname` exactly, never `startswith`; Host half exact-matched; `[::1]` bracket rule). v1.1 now prints exactly that shape: `isLoopbackOrigin` parses the Origin URL with `new URL(o)` and compares `hostname` exactly (`http:` + `127.0.0.1` or `localhost`); the exact-set Host check (`ALLOWED_HOSTS.has(req.headers.host)`, `127.0.0.1:8790` + `localhost:8790`) is retained; `localhost` is now accepted — fixing v1.0's complaint that localhost was rejected while sitting in `ALLOWED_HOSTS`. Two concrete additions to B1's text:

- **The Host check compares the full host:port value against the allowed set** (or parses host and port separately). B1's plan as written lists bare hosts (`localhost` / `127.0.0.1` / `[::1]` / the configured `--host`) with **no port rule stated** — a literal implementation would 403 the `Host: localhost:8790` every browser actually sends. v1.1's `ALLOWED_HOSTS.has(req.headers.host)` with port-inclusive entries supplies the missing rule. B1's acceptance gains: `Host: localhost:8790` allowed; `Host: localhost:9999` → 403; `Host: [::1]:8790` allowed (bracket parse, C-B7). The residual the notes flag — `isLoopbackOrigin` is hostname-only (any loopback port) — needs no new B1 text: the Host check is the port gate, and B1's Host half already covers it.
- **The "do NOT paste the book's Pack 3 middleware verbatim" warning narrows to the code, not the logic.** The *logic* is now confirmed-correct (C1 closed) and is B1's reference shape. The *TS code* is still not pasteable — N1's import line is wrong (C-TS15 below), and B1 is Python anyway; B1 ports the logic, it does not paste the snippet. Track 13's acceptance cases already match v1.1's behavior (`Origin: http://127.0.0.1.evil.com` → 403; `Origin: http://localhost:8790` allowed) — no change there. The B1 gap itself is still live: zero `Origin`/`Host` validation in `tools/audio_studio_mcp_server.py` (only hit is `Content-Length` at `:123`), re-verified at `aacdbe0`.

**Amendment to D21 (pin floors for any future TS server) — add `@modelcontextprotocol/node` to the standing-rule floors + the import rule; the server floor stands.** Book D12 says the pin floor stands (`@modelcontextprotocol/server >= 2.3.0`, `zod >= 4.6`) and the node package is added to it. D21 gains: any future TS server PR must install `@modelcontextprotocol/node` (current 2.1.2, corroborated by four independent sources — see C-TS15) and must import `toNodeHandler` from it, never from `@modelcontextprotocol/server` (the v1.1 import line is wrong; never paste it). The server floor stays **`>= 2.3.0`** — that is the security floor (the CVE-2026-111770 fix version); **`^2.4.0` is the current pin, not a new floor.** 2.4.0 is still latest, re-verified live by this track 6 Dec 2026 (mertozen: "the `latest` tag on npm points to 2.4.0"; max.nardit, flavio.copes, skillmd all show 2.4.0 as latest/current, published 23 Oct 2026). Do not confuse with the *reference servers* repo at v2.5.0 (Nov 18, 2026) — a different package line (`modelcontextprotocol/servers`), not the SDK package. Residual, no vault action: the October advisory siblings are still unnamed by the book (CVE-2026-111768 memory exhaustion, CVE-2026-111771 bearer-auth token-audience, GHSA-f897-62hf-6gxq body-size/batch length) — all fixed in 2.1.0/2.3.0, so the `>= 2.3.0` floor covers them, but the book never names them.

**G3 — no text change.** C7 FIXED means v1.1's header now *passes* the G3 check as printed — the first MCP-book header to do so. The rule itself ("every bridge snippet's auth header must be verified against the target service's code before it is copied") stands unchanged: v1.1 validates the rule rather than changing it. The one remaining `X-API-Key` hit (Pack 6 table, line 367) is a generic scheme contrast, not a wrong example. The fourth printing of this error class is now a correct printing (C-B1 `X-Bridge-Token`, C-TS7 `X-API-Key`, and the notes' third instance — the two verified in this program are the first two).

**D4 — no change.** C9 is still wrong: the 2026-07-28 wire changes are still undescribed in v1.1 (the date appears only as a spec label; no `initialize` removal, no `server/discover`, no header mirroring). D4's evidence list is unchanged.

**R17, B2 — no change.** v1.1 touches nothing in Packs 2 or 5; the byte-identical diff leaves R17's strict-key half and B2's Windows-reaping half exactly as Track 13 filed them.

---

### Handbook corrections verified (TypeScript MCP book v1.1, vault-relevant)

- **C-TS15 — v1.1 N1: `toNodeHandler` imported from the WRONG package (MEDIUM-HIGH, NEW in v1.1).** v1.1 prints `import { createMcpHandler, toNodeHandler } from "@modelcontextprotocol/server"` (extraction line 237). **Independently verified by this track (web, 6 Dec 2026):** four fresh sources unanimously import it from `@modelcontextprotocol/node` — dev.to stateless guide ("On Node, wrap it with `toNodeHandler` from `@modelcontextprotocol/node`"), dayfing (`import { toNodeHandler } from "@modelcontextprotocol/node"`), flavio.copes (same import; install line `npm install @modelcontextprotocol/server @modelcontextprotocol/node zod tsx`), scalar OAuth guide (same import). The book contains zero hits of `@modelcontextprotocol/node` and never installs it. The snippet does not run as printed unless the server package re-exports `toNodeHandler` — no source found showing such a re-export. This is the same error class as v1.0's C2, relocated one line up: the adapter arrived, the package didn't. **Vault disposition: correction + D21 amendment, NOT a vault finding** — the vault has zero TS code (re-verified: zero `.ts`, zero `package.json`, zero `node_modules`, zero `@modelcontextprotocol` refs), so the wrong import line can never be pasted into vault code today. Any future TS server PR imports the adapter from the node package (D21 amendment above); the SDK's built-in `localhostHostValidation` / `localhostOriginValidation` guards (from `@modelcontextprotocol/node`, unmentioned by the book) are the alternative to the hand-rolled `isLoopbackOrigin` + `ALLOWED_HOSTS` pair.
- **C-TS16 — v1.1 N2: Subject metadata dropped (LOW).** v1.0 carried Subject "MCP TypeScript SDK v2, Zod 4.6, Streamable HTTP, DNS-Rebinding 403, Safe Subprocess & Vitest CI"; v1.1 carries Title + Author only. Same class as Godot v1.1's N2 and QA v1.1's dropped callouts — recorded so the loss is visible, not because it changes any finding. No vault impact.
- **C-TS1 (notes C1) — FIXED in v1.1.** Exact URL hostname parse; exact-set Host check retained; localhost accepted. The B1 prefix-bypass trap from Track 13 is closed in the book; B1's amendment above adopts v1.1's snippet as the reference shape (with the Host port rule made explicit).
- **C-TS2 (notes C2) — PARTIALLY FIXED in v1.1.** The adapter is now used (`toNodeHandler(createMcpHandler(...))`, extraction line 241), but imported from the wrong package — see C-TS15. The v1.0 correction (the handler never gets invoked correctly without the adapter) is superseded by the v1.1 correction (the adapter is present but mis-imported).
- **C-TS6 (notes C6) — FIXED in v1.1.** Pin `@^2.4.0` printed (extraction line 139); CVE-2026-111770 named with CVSS 7.7 (line 170). 2.4.0 still latest, re-verified live by this track (see D21 amendment). The October siblings remain unnamed — residual, covered by the floor.
- **C-TS7 (notes C7) — FIXED in v1.1.** Header now `[process.env.LOCAL_AUTH_HDR ?? "X-Vault-API-Key"]` (extraction line 377) — env-overridable, defaulting to the vault's real header, verified against `studio_service/vault_rest_api.py:66` (`self.headers.get("X-Vault-API-Key")`). The fourth printing of the error class is now a correct printing.
- **C-TS3 (notes C3), C-TS4 (notes C4), C-TS5 (notes C5), C-TS8 (notes C8), C-TS9 (notes C9) — STILL WRONG, confirmed.** The byte-identical diff outside the 4 sites leaves them untouched: Pack 1 `ping` still v1-shaped; Pack 9 tests still reference undefined `client`/`url`; "extra.signal" still printed; "up to 35x faster!" still unqualified; 2026-07-28 wire changes still undescribed (decoder still drops #52's `Mcp-Method` / `Mcp-Name` row). Keep attaching the standing corrections to every citation of those packs (book D13).
- **C-TS10–C-TS14 — unchanged.** Codemod ≠ spec migration; win32 reap table/code disagreement; unsourced numbers; decoder not a superset (still 22 rows — the v1.1 decoder is byte-identical, so D22 stands); C14 port-target framing unchanged (zero TS surface re-verified by this track).

---

### Book decisions — vault disposition

The book's decisions D11–D14 (book numbering) map to the vault as follows:

- **Book D11 (adopt the v1.1 Pack 3 snippet shape for the hub/vault ports, with the N1 import correction applied) → B1 amendment, not a new decision.** The vault half is B1's reference shape (exact hostname parse + exact-set Host check + localhost accepted); the N1 correction applies to the TS code, which B1 never pastes. Hub-side D3/D4 keep the shape (cross-repo note only).
- **Book D12 (never paste the v1.1 import line; add `@modelcontextprotocol/node`) → D21 amendment, not a new decision.** D21 is already the standing-rule decision for TS version floors; extending its package list with the node package and the import rule is an amendment to that decision, not a second decision. Any future TS server PR must install the node package and import `toNodeHandler` from it.
- **Book D13 (the MEDIUM tail is untouched) → standing note, not a decision.** C3, C4, C5, C8, C9, C10–C13 are all still wrong in v1.1. Keep attaching the standing corrections to every citation of those packs. The v1.1 patch fixed the two HIGHs (C1, C6) and C7, and left the rest.
- **Book D14 (delta track, not a full re-audit) → process note, not a decision.** This track is the delta track the book recommends; the v1.0 findings stand as filed except where this file says otherwise.

**New vault decisions: 0.** Book D11–D14 all resolve to amendments (B1, D21) or standing notes. No "D25 (Track 18, first)" label is created; the parent has nothing to renumber.

---

### Verdict contribution, header-count updates, build-order position

**Track 18 verdict contribution: 0 BLOCKER, 0 MAJOR, 0 MINOR** + 0 plans + 2 amendments (B1, D21) + 0 new decisions + 2 new corrections (C-TS15, C-TS16) + 4 correction status updates (C-TS1, C-TS6, C-TS7 FIXED; C-TS2 PARTIALLY FIXED). The two HIGHs and C7 are fixed in the book; the one new book error (N1) is a standing-rule amendment, not a vault finding.

**Header-count updates applied at fold-in** (consolidated report was 0 BLOCKER / 16 MAJOR / 50 MINOR, 68 plans, 24 decisions after Track 14): **no change.** This track adds 0 BLOCKER, 0 MAJOR, 0 MINOR, 0 plans, 0 decisions.

**Proposed build-order position: no change.** The B1 and D21 amendments ride with their host plans (B1 after R7; D21 is a standing rule, no build order).

---

### Cross-PR flag: TWELVE handbook PRs collide on `docs/handbooks/README.md` (unchanged)

Verified live via `gh` (6 Dec 2026): PR **#58** (draft, open, head `docs/handbooks-typescript-mcp-servers-10pack-2026-12-05`, head SHA `f32de780d1e0bdbf62d4ae3599f48d26c14cb16b`, title `docs(handbooks): add TypeScript MCP Servers / Zod Schemas 10-Pack Masterbook (v1.1 Patched)`) — an **update in place**, not a new PR, so the cross-PR flag does NOT change: still **TWELVE** (#48 → #59), only the first-merged applies cleanly. The v1.1 placement (PDF + "v1.1 (6 Dec 2026) — Patched" README section + retitle) matches the notes' placement instruction, and the title already carries "(v1.1 Patched)" — unlike QA v1.1, where the retitle was still owed (Track 16, C-QA16-2).

---

### Track note

- TypeScript MCP v1.1 delta track: 0 BLOCKER, 0 MAJOR, 0 MINOR new + 0 plans + 2 amendments (B1 reference shape + Host port rule; D21 node package + import rule) + 0 new decisions + 2 new corrections (C-TS15 N1 wrong-package import, C-TS16 N2 Subject metadata dropped) + 4 correction status updates (C-TS1/C-TS6/C-TS7 FIXED, C-TS2 PARTIALLY FIXED) + 5 confirmed-still-wrong (C-TS3/C-TS4/C-TS5/C-TS8/C-TS9). Head verified `aacdbe07e022e420740ccb327fcbd3191377cadd`, tree clean before and after all reads; nothing was run that writes into the repo tree. (The `diff` of the two raw extractions, the `gh pr view`, and the greps read files only; no repo file was written.)

## Testing / QA v1.2 delta (Track 19)


**Baseline:** main `aacdbe0` (`aacdbe07e022e420740ccb327fcbd3191377cadd`), same head as Tracks 1–18. **Date:** 6 Dec 2026. **Scope:** the v1.2 revision of the Testing & QA masterbook, as recorded in the notes' v1.2 changelog (`~/workspace/research_notes/qa-master-handbook-notes.md:267-365`, 2,061 lines total — was 1,863 at v1.1, +198 lines) and the raw extraction diff (`~/workspace/research_notes/qa-v12-diff/v11-v12.diff`, 26 lines total). **This is a DELTA TRACK, not a re-audit:** the v1.2 diff has exactly ONE content change site (the Pack 9 p.1 QA-M15 callout) plus one typographic re-flow; everything else is byte-identical. Track 8's v1 findings (q1 MAJOR, q2–q5), Q1–Q8 plans, R2/R13/R16/R23 amendments, decision D12, and Track 16's v1.1 delta (R2/Q8 amendments) were NOT re-audited — only the v1.2 change sites and their effect on Track 16's amendments. The book lives in this repo as draft PR #53 — out of scope, untouched; its head commit is verified below. No file was modified, no branch checked out, no PR opened, no merge. Repo verified clean at `aacdbe0` before and after all reads.

*Folded into this report 6 Dec 2026 after Tracks 17/18/19 landed. Track 19 adds no counts, plans, or decisions — two amendment updates (R2, Q8) replacing Track 16's text. Track 19's full findings file remains at `~/workspace/your_files/godot4-asset-vault-qa-v12-delta-track19-findings.md`.*

**Track 19 verdict contribution: 0 BLOCKER, 0 MAJOR, 0 MINOR new.** The delta changes nothing that is a vault defect. It yields two amendment UPDATES to Track 16's amendments (R2, Q8 — the v1.2 revision supersedes Track 16's framing on both), two verified-unchanged items (C6, C7), and one new notes correction (C10, title overstates). A no-new-findings delta is the correct result for a 26-line patch diff.

---

### Delta disposition (all ten change sites, verified)

#### C1 — QA-M14 Rotation & Config-Change Resilience: UNCHANGED in v1.2 → N/A for the vault, no change

The left callout on Pack 9 p.1 (`ActivityScenario.recreate()` + `StateRestorationTester`, `SavedStateHandle` / `rememberSaveable`, zero duplicate collectors) is byte-identical to v1.1 — it appears in the diff only as context, not as a changed line (notes `:295-302`). All v1.1 caveats stand: a callout, not a section; no example test body; no CI placement; no named screens; sits on Pack 9 rather than Pack 3; the Pack 10 decoder gains NO new row (still 20 rows). Vault disposition is unchanged from Track 16: **N/A — no surface** (no Android app, no Compose UI, no screen to rotate; config read once at import, `studio_service/foundry_config.py`). Do NOT file a rotation plan for the vault. LexiForge QA-M14 remains open in code and is LexiForge's leg, not this repo's.

#### C2 — QA-M15 Physical-Device Result Format: FIXED in v1.2 → R2 amendment update (no new finding)

v1.2 revises the Pack 9 p.1 bottom-right callout (notes `:303-318`). The callout now reads "QA-M15: Physical-Device Result Format **(24h Flake SLA)**" and: "Store runs in `docs/qa/device_results.json`: {`timestamp_utc`, `suite_name`, `device_model`, `android_api`, `git_sha`, `cold_start_ms`, `peak_rss_mb`, `status`}. Fix or quarantine flakes within 24 h." Verified verbatim against the raw diff (`v11-v12.diff`, lines 746–761) and the v1.2 extraction (`v12.txt:749-755`).

**Field-by-field against Track 16's R2 amendment** (which adopted the six v1.1 fields, adapted, plus timestamp + suite name):

| v1.2 printed field | Track 16 R2 amendment | Disposition |
|---|---|---|
| `timestamp_utc` | "a timestamp" added, "the book omits" | **Match — framing superseded.** The book now PRINTS the timestamp as `timestamp_utc`. Track 16's parenthetical "the two fields the book's format omits (per the notes' D11 recommendation…)" is now wrong and must be replaced: the fields are printed in-book (v1.2, C2 FIXED). |
| `suite_name` | "a suite/test name" added, "the book omits" | **Match — framing superseded.** Same as above; the name is now pinned as `suite_name`. |
| `device_model` | host/machine identifier (the analogue) | Match in spirit. The book's field is device-specific; the vault adaptation (the machine the harness ran on) stands. |
| `android_api` | dropped — no Android in the vault harness | Deliberate adaptation, no gap. v1.2 keeps the field; the vault does not carry a null field for it. |
| `git_sha` | `git_sha` (repo head at run time) | Match. |
| `cold_start_ms` | `cold_start_ms` (harness's cold timing) | Match. |
| `peak_rss_mb` | `peak_rss_mb` (`tracemalloc` peak) | Match. |
| `status` | "pass/fail evidence" (prose) | **Field name pinned, enum unstated.** v1.2 replaces the prose "pass/fail evidence" with a `status` field; no enum is given in-book (pass/fail/flaky/quarantined is the obvious reading, not stated). The R2 amendment should adopt the `status` field name and the notes' D15 recommended enum `pass \| fail \| flaky \| quarantined`. |
| storage | "versioned JSON in-repo, one file per run" (notes' D11 shape) | **Tension — resolved per repo.** v1.2 names `docs/qa/device_results.json` as a **single accumulating file**, not one file per run — that cuts against D11's recommended shape (a single file grows unboundedly and merges poorly across concurrent device runs). The notes' D15 resolves the shape per repo: adopt the v1.2 field list verbatim, decide the file shape per repo — single file is fine for the LexiForge smoke cadence (one device, few runs), one-file-per-run if the hub/vault ever record device results. The vault KEEPS one-file-per-run (D15's own recommendation for the vault), with the directory convention D15 suggests (`docs/qa/device_results/<timestamp>_<suite>.json`, adapted to the harness's results dir). The amendment must record the tension, not silently keep the old wording. |

Three further v1.1 gaps closed in one stroke: storage location specified (`docs/qa/device_results.json`, in-repo); timestamp added; suite name added. The fourth v1.1 gap (no example JSON) is closed too — the field list IS the example, printed as a JSON object. No cadence beyond "every hardware smoke run" is added, and the callout still sits on Pack 9 with no decoder row.

Vault check (verified by grep over `tools/` + `studio_service/` + `tests/` + `docs/` + `.github/`): **zero `cold_start_ms` / `device_model` / `peak_rss` hits anywhere** — no device-results log exists in the vault, same as LexiForge. The vault home for this format remains **R2's benchmark harness**, which already records numbers but specifies no results format. See the R2 amendment update below. This is an amendment update, not a finding: no vault defect is named, and no new Q-plan is warranted.

#### C3 — Typographic re-flow only — NO CONTENT CHANGE

The Pack 9 p.1 footer line ("Testing & QA Masterbook • Pack 9 … Page 1 of 2") gains a trailing space when the page was re-typeset around the revised right callout (diff, last hunk). Same class as v1.1's C3 (flake-table column re-flow). No vault impact.

#### C4 — 24-hour quarantine SLA: PARTIALLY RESTORED in v1.2 → Q8 amendment update (no new finding)

The standalone "Quarantine Policy (Zero Broken Windows)" callout is **NOT** restored — the strings "Zero Broken Windows" and "Quarantine Policy" appear nowhere in the v1.2 extraction (verified: zero hits in `v12.txt`). But the 24h number **is back in the book** as the last line of the revised QA-M15 callout: "Fix or quarantine flakes within 24 h." (verified: `v12.txt:755`). So the book now states a 24-hour SLA again — but only for flakes, inside the device-result context, not as a standalone red-build policy. The Pack 3 §3.2 flaky-test rule ("quarantine with an issue link and SLA", no number) is unchanged.

Per the notes' D16: cite the book for the 24h **flake** SLA only; keep D13 as the authority for the general rule, and do not claim the book restored the Quarantine Policy — it did not. Track 16's Q8 amendment line ("…24h is a standing workspace rule (notes D13), NOT book content: v1.1 dropped the number (C4), so the runbook cites the workspace rule, not the book") is superseded **for the flake leg only**: the flake leg can now cite the book, while the general red-build rule still cites the workspace rule. See the Q8 amendment update below.

Vault check (verified by grep over `tools/` + `studio_service/` + `tests/` + `docs/`): **zero `24 hour` / `24-hour` / `24h` hits anywhere in the vault.** The vault never cited the book for the number, so the partial restoration changes nothing in vault code — only the Q8 runbook citation.

#### C5 — Test-Data Builders: STILL DROPPED in v1.2 — regression stands, NO vault change

Zero hits for "Test-Data Builders" / "test-data builders" / `make_user` in the v1.2 extraction (verified). No fixture-factory pattern is named anywhere. The notes' D14 (keep as standing practice) still stands. Vault check stands from Track 16: **zero `def make_` / `factory` / `Fixture` hits in `tests/`** — the vault has no giant fixtures and no builders today. No Q-plan change. Carried as standing practice; if a future test grows a giant fixture, the builder shape is the pattern to use — that is a practice note, not a plan.

#### C6 — Pack 3 §4 YAML starter still tag-pinned `@v4` → VERIFIED UNCHANGED, no vault change

`actions/checkout@v4` and `actions/upload-artifact@v4` are byte-identical in v1.2 (verified: 2 hits in `v12.txt`). The internal contradiction with Pack 9 §2's SHA-pinned template stands, resolved in favor of Pack 9 as before. Two patch revisions in a row have now left it untouched (v1.1, v1.2). Track 8's C-Q1/C-Q3 already recorded this resolution, and the vault's forge-check v2 draft already uses verified SHAs. No re-verification needed, no change.

#### C7 — `--cov-fail-under=80` still printed as a hard gate in three places → VERIFIED UNCHANGED, no vault change

Pack 3 §3.3 gate table, Pack 3 §4 starter, and Pack 9 §2 template all still print 80; Pack 9 §9.3's 75–85% meaningful-branch nuance also survives unchanged (notes `:336-343`). Verification note: the flag is **line-wrapped in the raw extraction** (`--cov-fail-` at end of line, `under=80` on the next), so a single-string grep for `cov-fail-under=80` returns 0 hits and must NOT be read as "fixed" — `under=80` appears **3 times** in `v12.txt` (lines 342, 361, and the third print site), confirming all three print sites survive. Q7's ratchet rule (measure first, set the floor at measured coverage, raise per PR — never impose 80 day one) stands exactly as written. No change. D12's gating of Q7 is unaffected.

#### C8 — Everything else UNCHANGED

Pack 9 §2 SHA-pinned template (both pins still as verified in Track 8's C-Q1), Pack 9 §3 coverage sanity check, the Pack 10 20-row decoder (no QA-M14/QA-M15 rows added — see C-QA19-3 below), the four-pillar architecture, the Pack 10 index (still "21 Pages Total"), Packs 1–8 entire, the Top 8 Golden Rules and Templates A–C (still not reprinted, still retained in notes §10.5/§10.6).

#### C9 — No other v1 correction is touched

TQ-M1 (mutation lens), TQ-M12 (golden set / Recall@K), TQ-M13 (tool-call accuracy eval), TQ-M15 (coverage measurement) are all Pack 4 / Pack 7 / Pack 9 content that v1.2 reproduces verbatim — the book neither fixes nor breaks them (notes `:352-356`). The v1 notes' standing corrections (SHA-pin resolution, 80% ratchet, Paparazzi 1.3.5 via the Graphics notes, k6 port warning, p95 template number) all still stand as written.

#### C10 — NEW: title overstates the patch scope → notes correction, NO vault change

Title metadata: "Testing & QA Master — Complete 10-Pack Masterbook (v1.2 Patched: Full QA-M14/QA-M15)". "Full QA-M14/QA-M15" implies both callouts were completed, but the diff shows only the QA-M15 callout changed; QA-M14 is byte-identical to v1.1 (diff context only). The "Full" applies to M15 only. Minor, same class as the QA v1.1 metadata note. Vault impact: none — PR #53 is already retitled "… (v1.2 Patched)" (verified via `gh`, see the cross-PR note below), so the revision is visible; the book's Title metadata overstatement does not touch any vault text. Recorded as C-QA19-1 so nobody cites the title as evidence that M14 was revised.

---

### Amendments to existing plans (updates to Track 16's amendments — no new findings)

**Amendment to R2 (benchmark harness) — QA-M15 results format, UPDATED for v1.2.** This REPLACES Track 16's R2 amendment text in the report (the "the book omits" framing is superseded — v1.2 prints both fields in-book). Replacement text:

> R2's harness records each run in a versioned JSON results file with the QA-M15 field shape as printed in the book's v1.2 (C2 FIXED in v1.2): `timestamp_utc`, `suite_name`, host/machine identifier (the `device_model` analogue — the machine the harness ran on: this VM, Glenn's laptop, Moto G for the S2 device legs), `git_sha` (repo head at run time), `cold_start_ms` (the harness's cold timing — R2 already measures cold/warm), `peak_rss_mb` (`tracemalloc` peak from Track 8's R2 amendment), and `status` (the v1.2 field name for what Track 16 called "pass/fail evidence" — benchmark pass/fail + `--benchmark-compare` result; enum per the notes' D15 recommendation: `pass | fail | flaky | quarantined`, the book leaves the enum unstated). Storage: versioned JSON in-repo, one file per run — NOT the book's single accumulating file `docs/qa/device_results.json`: v1.2 prints a single-file shape, which cuts against the notes' D11 one-file-per-run recommendation, and the notes' D15 resolves the shape per repo (one-file-per-run for the vault; directory convention `docs/qa/device_results/<timestamp>_<suite>.json`, adapted to the harness's results dir). `android_api` is dropped — no Android in the vault harness; do not carry a null field for it. R2's existing acceptance (harness runs locally and in CI; k6 against a test port only) gains one line: a completed harness run writes the results JSON in this format, and a second run with the same `git_sha` + suite name is comparable field-by-field. Rides with R2 (P0, do-first — already at the front of the queue); no new plan, no new decision, no build-order change.

**Amendment to Q8 (flake-triage runbook) — record the 24h SLA, book-citable for flakes only, UPDATED for v1.2.** This REPLACES Track 16's Q8 amendment line (which said the number is NOT book content — v1.2's partial restoration supersedes it for the flake leg only). Replacement text:

> Q8's `docs/testing.md` runbook gains one line: "Quarantine SLA: fix within 24 hours or quarantine with a tracked issue — 24h is a standing workspace rule (notes D13) for red builds generally; the book now corroborates the number for flakes only (v1.2 QA-M15 callout: 'Fix or quarantine flakes within 24 h'), NOT as a standalone Quarantine Policy — the v1 Quarantine Policy callout is still gone, so the runbook cites the workspace rule for the general SLA and the book only for the flake leg." The runbook's existing scope (skip + issue + owner + re-run count, never silently retry in CI) is unchanged; only the SLA number and its citation are corrected. Rides with Q8 (already in the queue after Q7); no new plan, no new decision, no build-order change.

---

### Handbook corrections / limitations (verified against the notes and the v1.2 extraction)

- **C-QA19-1 — The v1.2 title overstates the patch scope (C10, NEW).** "Full QA-M14/QA-M15" with only M15 changed; QA-M14 is byte-identical to v1.1. Minor, notes-only. No vault action — PR #53 is already retitled "(v1.2 Patched)".
- **C-QA19-2 — C6/C7 confirmed still wrong, unchanged.** The Pack 3 `@v4` pins and the `--cov-fail-under=80` hard gate are the same two v1 errors, still present in v1.2 (notes `:334-343`; verified in the extraction — 2 `@v4` hits, `under=80` × 3, line-wrapped). Track 8's resolutions (copy Pack 9's SHA-pinned template, not Pack 3's starter; ratchet, don't impose 80) stand unchanged.
- **C-QA19-3 — The Pack 10 decoder still has no QA-M14/QA-M15 rows.** Still 20 rows, byte-identical to v1 (notes `:344-348`; the v1.2 callout adds no decoder row). The two patterns are findable only via the Pack 9 p.1 callouts, not via the triage sheet. Book limitation, not a vault gap: Track 8's C-Q2 (strict superset, 20 rows) still stands.

---

### N/A / out of scope (stated explicitly)

- **QA-M14 rotation (C1):** no vault surface — see the disposition above. Android-native APIs, no Android app in the vault, no Godot rotation shape in the book.
- **Packs 1–8 entire, Pack 9 §2/§3, Pack 10:** byte-identical in v1.2 (C8) — NOT re-audited, per the delta brief.
- **Test-data builders (C5):** no vault fixture to convert — zero builder/factory hits in `tests/`; carried as standing practice only.
- **The 24h SLA as a general book citation (C4):** the book restores the number for flakes only; the general red-build rule still cites the workspace rule (D13). The Q8 amendment update records the split citation.
- **LexiForge QA-M14 / QA-M15 legs:** still open in LexiForge code (zero hits at main `20a91db`, per the notes) — cross-repo, not vault work. The notes' D12 (rotation shape adoption) is LexiForge-scoped.

---

### Book decisions — vault disposition

The notes' v1.2 decisions D15–D17 (notes `:2034-2061`) map to the vault as follows:

- **Notes D15 (adopt the v1.2 QA-M15 format exactly as printed, or keep D11's one-file-per-run shape?) → R2 amendment update, not a vault decision.** The field list is adopted verbatim (adapted: host/machine id for `device_model`, `android_api` dropped, `status` enum per D15's recommendation); the file shape is decided per repo, and D15's own recommendation for the vault is one-file-per-run — adopted in the R2 amendment update above. No Glenn decision is needed beyond R2 itself, which is already in the queue.
- **Notes D16 (can the book now be cited for the 24h number?) → Q8 amendment update, not a vault decision.** Cite the book for the 24h **flake** SLA only; keep D13 as the authority for the general rule, and do not claim the book restored the Quarantine Policy — it did not. Adopted in the Q8 amendment update above.
- **Notes D17 (delta track for the v1.2 lens, not a full re-audit) → this track itself.** One content change site; everything else byte-identical; v1/v1.1 findings stand as filed. Not a vault decision.

No new vault decision is recorded by this track. The report's D12 (test-runner + dev-dependency policy) is untouched by the delta — Q1, Q3, Q7, and the shuffle half of Q8 remain gated on it, and v1.2 changes nothing about the dependency question.

---

### Verdict contribution, header-count updates, build-order position

**Track 19 verdict contribution: 0 BLOCKER, 0 MAJOR, 0 MINOR new.** No new findings; two amendment updates to existing plans (R2, Q8); no new plans; no new decisions.

**Header-count updates applied at fold-in** (consolidated report was 0 BLOCKER / 16 MAJOR / 50 MINOR, 68 plans, 24 decisions after Track 14): **no change** — this track adds 0 BLOCKER, 0 MAJOR, 0 MINOR, 0 plans, 0 decisions. The R2 and Q8 amendment updates ride with their host plans, which are already counted.

**Proposed build-order position:** no change — no new plans to sequence. The R2 amendment update rides with R2 (P0, do-first, already at the front of the queue); the Q8 amendment update rides with Q8 (already in the queue after Q7). Full order otherwise unchanged.

---

### Cross-PR flag: PR #53 verified — NO change for this track

Verified live via `gh` (6 Dec 2026): PR **#53** (draft, open, head `docs/handbooks-testing-qa-10pack-2026-12-04`) has head commit **`afe49cb6216dd012df5f3539e3391fd835ed2533`** — the v1.2 update in place, matching the placement's `afe49cb`. Title already "… (v1.2 Patched)". This is an update to an existing handbook PR, not a new PR: **the cross-PR flag does NOT change for #53** (stays TWELVE, #48→#59). Placement note from the notes (`:329-332`, `:2047-2050`): the v1.2 update swaps the PDF in place on the branch and retitles the PR — the version marker is metadata-only, so without the retitle the revision is invisible; the retitle has already happened.

---

### Track note

- Testing/QA v1.2 delta track: 0 BLOCKER, 0 MAJOR, 0 MINOR new + 2 amendment updates (R2 results format now cites the printed v1.2 shape with `status` field + one-file-per-run kept per D15; Q8 24h SLA now split-cited: book for flakes only, workspace rule for the general rule) + 0 new plans + 0 new decisions + 3 handbook corrections/limitations (title overstates the patch scope; C6/C7 still wrong, unchanged; decoder still has no QA-M14/QA-M15 rows). Head verified `aacdbe0`, tree clean before and after all reads; nothing was run that writes into the repo tree. (Note: the v1.2 diff itself is 26 lines with one content change site — a no-new-findings delta is the expected outcome for a patch of this size, and this track does not pad it into findings.)


## Buildout closeout (6 Dec 2026)

Masterbook buildout closed 6 Dec 2026: 60 sets across 13 repos, zero book-sized Matrix gaps left. Closeout placed in draft PR #60 (`docs/knowledge-base-2026-12-06`, head `fcbf593`, files `docs/REPO_STATE.md` + `docs/decisions/masterbook-closeout-2026-12-06.md`; source of record `~/workspace/your_files/masterbook-closeout-decisions-2026-12-06.md`). PR #60 is docs-only and does NOT touch `docs/handbooks/README.md`, so the cross-PR flag stays TWELVE for the README collision — but the live open-PR count is now 13 (12 handbook drafts #48–#59 + #60 closeout). `REPO_STATE.md`'s "12 open PRs" was the pre-#60 count. Main `aacdbe0`, 0 open code PRs, 0 open issues (verified live 6 Dec 2026).

Repo-relevant decisions (Glenn, 6 Dec 2026):

- **TS MCP D12 (book) — D21 floor raised.** Pin floor = `@modelcontextprotocol/server@^2.4.0` + `@modelcontextprotocol/node`; the v1.1 `toNodeHandler` import line is do-not-paste. This supersedes Track 18's "floor stays >= 2.3.0" — the >= 2.3.0 security floor (CVE-2026-111770 fix version) stands as the rationale, but the adopted pin floor is ^2.4.0 (D21 bullet updated above). The v1.1 Pack 3 snippet is the direct fix shape for the unauthenticated MCP endpoint on 8790 vs the keyed REST API on 8787 (B1's gap); any auth/binding work on 8790 is a Glenn-led code build.
- **QA D15 (book/notes) — R2 storage path superseded.** One JSON file per QA run at `docs/qa/runs/<date>_<sha>.json` (avoids git merge conflicts across PR branches); status `pass | fail | flaky | quarantined`. This supersedes Track 19's `docs/qa/device_results/<timestamp>_<suite>.json` convention — same one-file-per-run shape, Glenn's path and naming. Correction to the closeout doc's own framing: it states this "overrides the audit's 'single accumulating file is fine' recommendation", but the audit (Tracks 16/19) had already adopted one-file-per-run — the single accumulating file is the book v1.2's printed shape, not the audit's. The override lands on the path, not the shape.
- **Godot D11 (book) — confirms the N/A disposition.** Adopt the v1.1 in-frustum warmup wording; require an active 3D camera frustum; skip on pure-2D `gl_compatibility` loading screens. The vault's loading screens are pure-2D gl_compatibility, so the skip rule applies directly; PF3's gate has no warmup. No plan change.

Live catch queued (NOT authorized as a build): **Vault DNS-rebinding 403 (B1)** — queued after the closeout as part of the merge-and-fix pivot; stays queued until Glenn authorizes the build. Glenn leads code builds from here; nothing in the closeout authorizes a code change or a merge — Glenn is sole merge authority.

## Reconciliation run (6–7 Dec 2026) — COMPLETE, main `aacdbe0` → `28a6bbe`

Glenn authorized the run 6 Dec 2026 (vault side chat + main chat ~10:29 CST): fully reconcile, fix everything buildable from the VM, merge and prune all green PRs, spec the rest for a local model. Code mission, not docs-only. **58 PRs merged, 0 open code PRs at end.** Final verification on `28a6bbe`: full unittest suite **555 tests, OK in 319.127 s** (log `~/workspace/vault-load-scratch/final-main-suite.log`); `docs/handbooks/` holds 12 PDFs + README; clone on main `28a6bbe`, clean.

**Merge gate as adapted (flagged, not hidden):** this repo has NO PR CI by design — the only workflow `.github/workflows/generate-assets.yml` has no `pull_request` trigger and there are zero `pull_request`-event runs in repo history; `gh pr checks` reports "no checks reported" on every PR. The operative gate used was: full local suite green + MERGEABLE/CLEAN + no failing checks (vacuous) + pushed diff read back + no empty blob. This deviates from the letter of Glenn's "CI verified green" rule, forced by the repo's structure.

**Implementation PRs merged (45, #61–#102 + #104–#106):** #61 R1 `bbb738f`, #62 R2 `a8f85e6`, #63 R3 `23e289c`, #64 R4 `795e124`, #65 R5 `cd054c0`, #66 R7 `a462cda`, #67 R8 `d754db4`, #68 R9 `fea3e74`, #69 R10 `a5b0f6e`, #70 R11 `f825982`, #71 R12 `1d52987`, #72 R13 `fccaf9f`, #73 R14 `e32e8cc`, #74 R18 `cf6f43e`, #75 R19 `ad440ab`, #76 R20 `7f3815d`, #77 R21 `ddeebb3`, #78 R22 `e60b64e`, #79 R23 `c5790f6`, #80 R24 `b62b751`, #81 R25 `2b6891b`, #82 R27 `6356dda`, #83 PF4 `81aa3c2`, #84 R28 `64be5de`, #85 T1 `c96690f`, #86 T2 `0ed093e`, #87 W1 `811ed1b`, #88 W3 `87e649f`, #89 A1 `1fad8a6`, #90 W3-test-fix `ef5c8f5`, #91 A2 `30f614d`, #92 G3 `90ed377`, #93 G2 `0da8308`, #94 Q6 `93c1ed0`, #95 Q2 `a719ee3`, #96 Q5 `607d430`, #97 G5 `3090ee3`, #98 G5-self-clean `c4592b0`, #99 Q4 `088ec7b`, #100 B3 `3184783`, #101 Q8-non-shuffle `d138651`, #102 L1 `01a11d1`, #104 L2 `38406f4`, #105 S5 `039b7a9`, #106 S4 `631cb84`. G1 branch protection applied 7 Dec 2026 ~01:23 UTC as ruleset `28899774` (no direct main pushes; PR-only merges; no required status checks). Q5 proved PNG/WAV outputs byte-identical across two seeded processes (only timestamped manifests/ZIP differ); Q2's B4 regression test fails on a reintroduced manifest overwrite.

**Handbook + closeout PRs merged (13, #48–#60, in order, each rebased for the README add/add collision):** #48 `7174051`, #49 `ac6b11e`, #50 `1a9bfcf`, #51 `c86d160`, #52 `7e6a35a`, #53 `ba697aa`, #54 `8694ffa`, #55 `48d0f6b`, #56 `e0328a6`, #57 `772176a`, #58 `bbf9aea`, #59 `58cb08e`, #60 `28a6bbe`. #60's `docs/REPO_STATE.md` snapshot is stale by design (records main `aacdbe0`, "12 open PRs") — a REPO_STATE refresh is owed as a follow-up, not edited into the PR.

**Draft files delivered (Glenn applies via browser — token cannot push `.github/workflows/*`):** `godot4-asset-vault-forge-check-workflow.yml` (v2, incl. G5 leak-scan step), `godot4-asset-vault-generate-assets-workflow.yml` (v2), `godot4-asset-vault-release-workflow.yml` (W2, 17 steps), `godot4-asset-vault-benchmark-workflow.yml`, `godot4-asset-vault-setup-composite-action.yml` (G6; the three drafts above were switched to call it), `godot4-asset-vault-workflow-timeouts.md` (K1; values applied to the drafts), `Dockerfile.forge` + `.dockerignore.forge` (K2; Docker absent on this VM, build unverified), `godot4-asset-vault-godot-headless-gate-workflow.yml` (PF3; do not enable until D13 is decided). K1 caveat: the plan's 15-min forge-check job cap is below the worst-case ~1100 s suite run measured under load — raise to 30 min if hosted runs approach the cap.

**Local-model spec:** `~/workspace/your_files/godot4-asset-vault-local-model-reconciliation-spec-2026-12-06.md` (2,068 lines) — supersedes the 2026-12-04 spec. Covers all gated plans with their decisions, Godot headless legs, live-service legs, P44 Android export, workflow pushes, and run failures (R3 `errors=1` / R21 `errors=3`, both unidentified; known flakes triaged in Q8's runbook).

**Still open:** PR #103 (Godot 4 Cheat Sheets 4-Pack handbook, draft, head `783ec12`) — opened outside this run's merge order, untouched; it also adds `docs/handbooks/README.md` and will need a rebase onto current main. All 24 decisions D1–D24 still await Glenn (D21 updated by the 6 Dec closeout: `@modelcontextprotocol/server@^2.4.0` + `@modelcontextprotocol/node`, `toNodeHandler` do-not-paste). Gated plans unbuilt: B1/B2, PF1/PF2, K3, G4, Q1/Q3/Q7 + Q8 shuffle half, S1/S2/S3/S6, R6/R15/R16/R17/R26/R29/R30. Live legs unverified here: Ollama 11450 (L1 fence leg), TCS, ComfyUI/API, Play Console upload, K2 image build, L2 torch/diffusers load. WO-001 spec branch (`docs/wo-001-onboard-forge`, `45e5647`) still open; the offer to fold the Local AI rules into WO-001 as a second amendment was never tapped by Glenn.
