# Vault → Drive Brain-Gap Audit — godot4-asset-vault

- **Date:** 6 Dec 2026 (evening, CST)
- **Direction:** VAULT → DRIVE. What does this repo know that the Google Drive "coding cheat sheets" masterbook brain does NOT cover? The reverse of the 6 Dec Drive audit (which found Drive complete and the repos behind).
- **Vault baseline:** main `c4592b0` — verified: local main = origin/main, clean, on `main`. Read from a pinned read-only extract at `~/workspace/vault-drive-audit-scratch/` (git archive of `c4592b0`, plus `docs/blueprints/WO-001-onboard-forge.md` from branch `docs/wo-001-onboard-forge`). No branches created, nothing pushed, merged, or modified. A reconciliation coordinator was still running in the same clone during this audit; the pinned extract is unaffected by it.
- **Drive baseline:** root folder "coding cheat sheets" (`1wQZPGownqldKEiP3wJ07ubO2k_02KszP`), listed live 6 Dec ~20:35 CST.
- **Method:** two parallel read-only inventories (vault code/docs at `c4592b0` + lens-audit report; Drive live folder listings + local notes files as the extracted-text proxy for the Drive PDFs), then a diff with grep-verified absence claims. One proxy gap was closed by direct read: the new Adaptive Soundscapes set has no notes file, so 5 of its PDFs (masterbook + Packs 3, 5, 6, 9) were downloaded from Drive and text-extracted.
- **Report sources:** vault inventory `~/workspace/vault-drive-audit-scratch/vault-inventory.md` (941 lines); Drive inventory `~/workspace/vault-drive-audit-scratch/drive-inventory.md` (514 lines); Adaptive Soundscapes PDFs + extracted text at `~/workspace/vault-drive-audit-scratch/drive-pdfs/`.

## Verdict

**13 gaps: 3 MAJOR, 10 MINOR.** The brain covers the vault well on MCP transports, stdlib REST, DAW bridges, frozen packaging, leak scanning, and Godot asset budgets — but it has **zero coverage of the vault's core function**: the image-generation chain (ComfyUI → cloud API → Diffusers → procedural) and deterministic procedural generation. And it never names the three image-model licenses the vault actually ships under (SDXL / Open RAIL / Stability AI Community License).

| # | Gap | Severity | Drive evidence |
|---|-----|----------|----------------|
| G-1 | Image-generation chain (ComfyUI → cloud API → Diffusers → procedural) | MAJOR | Zero hits in all 15 noted sets + zero in 5 directly-read Adaptive Soundscapes PDFs |
| G-2 | Deterministic procedural asset generation (seeded NumPy, seed derivation, byte-identical re-forge) | MAJOR | Only "deterministic fallbacks" as placeholders (Adaptive Soundscapes Pack 9); simulation/QA determinism is not content determinism |
| G-3 | SDXL / Open RAIL++-M / Stability AI Community License (USD 1M/yr bound) | MAJOR | Zero hits in any notes file; OSS Pack 3 names Gemma/Llama/MobileCLIP only |
| G-4 | BS.1770 implementation recipe (K-weighting, gating, in pure NumPy) | MINOR | Standard now named in Adaptive Soundscapes Pack 5 (direct PDF read); no implementation anywhere; absent from FFmpeg/TCS sets |
| G-5 | Play Store asset packages / Play Asset Delivery in vault-relevant sets | MINOR | PAD only in the non-vault-relevant Flutter Play Billing set; zero hits in Godot 4 / Profiling notes |
| G-6 | ZIP round-trip testing as a named practice | MINOR | Codec round-trip invariant (QA Pack 4) + ZIP re-download SHA-256 (Windows Pack 8) are the nearest neighbours |
| G-7 | Security headers for stdlib `http.server` (banner suppression + per-response headers) | MINOR | Only `nosniff` named; book middleware snippets are FastAPI-shaped |
| G-8 | SSRF hardening detail (CGNAT, every-address check, TOCTOU residual) | MINOR | Base guard covered (Python API Pack 6); CGNAT/`is_global`/TOCTOU zero hits |
| G-9 | MCP `--http` per-session token mint (R7) | MINOR | Bearer auth + Origin/Host 403 covered; the mint-to-0600-file pattern is not |
| G-10 | Audio content-QA gates in CI (silence / clip / DC / loudness band) | MINOR | Loudness measurement covered; the fail-gate shape is not |
| G-11 | Determinism test recipe (two processes + sensitivity control) | MINOR | Determinism testing covered in principle (QA §1.4/§7.1); the recipe is not |
| G-12 | Ephemeral-port test pattern (bind 0, read back the bound port) | MINOR | QA notes mention Testcontainers/Port 0 only in a containers row |
| G-13 | Leak-scan test design (dynamic planted tokens, truncated findings) | MINOR | Scanning covered (git-cicd Pack 9); the test design is not |

## §1 — Inventory summary

### Vault areas inventoried (12, all with file:line evidence)

1. Forge MCP server — `tools/audio_studio_mcp_server.py` (565 lines) + `tools/audio_studio_tools.py` (1,146 lines): hand-rolled stdlib JSON-RPC, `PROTOCOL_VERSION = "2024-11-05"`, 20 pinned tools, R3 malformed-line handling, R13 4-worker pool, 1 MiB caps, 30 s socket timeout, single-shot POST `/mcp` (not Streamable HTTP), per-session token auth (R7).
2. REST forge API — `studio_service/vault_rest_api.py` (396 lines): stdlib `http.server` on 8787, 11 endpoints, `X-Vault-API-Key`/Bearer via `hmac.compare_digest`, 1 MiB body → 413, bad input → 422 never 500, 64 KiB chunked downloads.
3. Forge pipeline — `studio_service/forge_pipeline.py` (702 lines), `image_forge.py` (1,107 lines), `image_utils.py` (535 lines): plan → sprites → backgrounds → splash → UI → audio → Play Store → ZIP; ComfyUI → cloud API → Diffusers → procedural; seed = SHA-256(brief); STORED-media ZIP (−91.5% wall time, measured).
4. TCS audio bridge — `studio_service/tcs_audio_bridge.py` (723 lines): order `tcs_daw_ipc → tcs_mcp_http → tcs_mcp_stdio → tcs_rest → numpy_lufs_synth`; DAW `127.0.0.1:9450`; wall-clock deadlines; T2 gates (duration clamped 0.05–10 s; LUFS −70..0 and BPM 40–240 raise).
5. Loudness — `studio_service/loudness.py` (186 lines): real BS.1770-4 in pure NumPy, no scipy; −16 LUFS target; −1 dBFS peak ceiling; seeded-TPDF `write_wav_mono`; cue-sheet sanitisation.
6. Play Store maker — `studio_service/android_apk_bundle.py` (953 lines): listing-assets-only bundle; `play_store_compliant: False` by design (no AAB, no zipalign, no AndroidManifest, no signing); PNG zlib level 3 (6.5× faster encode, measured).
7. Pack catalog + manifests + themes — 6 packs in `packs.json`; 71 assets in `manifest.json`; 352 entries in `ASSET_MANIFEST.json`; 5 themes, 256×64 atlases, 25 tracked `.import` sidecars (fabricated SHA-1 UIDs, `vram_texture: false` hard-coded).
8. Verifier — `tools/verify_assets.py` (694 lines): PNG/WAV/manifest/hash/`.tres`/shader-wiring/provenance checks; **no budget checks at all** (zero `budget|VRAM|2048` hits).
9. Path sandbox + config — `studio_service/path_sandbox.py` (462 lines), `foundry_config.py` (174 lines): `VAULT_ROOT`/`VAULT_OUTPUT_DIR`, all clamps, A1 SSRF guard, Ollama `127.0.0.1:11450` / `qwen3.5:4b`, ComfyUI `:8188`, TCS `:8000`/`:9450`.
10. Merged #87–#98 — W1 SHA256SUMS, W3 `--onedir` spec + frozen fixes, A1 SSRF, A2 banner/nosniff, G2 `.gitattributes`, G3 CONTRIBUTING, Q2 round-trip, Q5 determinism, Q6 ephemeral port, G5 leak-scan + dynamic planted tokens.
11. WO-001 — `docs/blueprints/WO-001-onboard-forge.md` (230 lines, spec branch): gaps G1–G10, forge-as-onboard-service design, phases A–D, locked invariants, open decisions.
12. Lens-audit corrections — stdlib ≠ FastMCP; 2024-11-05 vs 2026-07-28; CVE-2025-66416 / CVE-2026-111770; exact-hostname Origin/Host + port rule; `toNodeHandler` from `@modelcontextprotocol/node`; QA D15 one-JSON-per-run; Godot D11 in-frustum warmup; VRAM arithmetic (verified exact); 16 KB floor = Godot 4.5/NDK r28b (recorded in `docs/VERSION_FLOORS.md`, verified present at `c4592b0`).

### Drive sets inventoried (48 live; 16 vault-relevant)

Live root listing 6 Dec ~20:35 CST: **48 set-folders, 0 non-folder files** — correcting the 6 Dec snapshot's 43. Five folders were added 2026-12-07 ~01:17 UTC: Adaptive Soundscapes, Ebook Reader Engines & Comic-Manga Panel-OCR, Expressive Neural TTS, Metered AI Proxy, Spoiler-Safe Literary RAG. All five are SovereignStoryWeaver-adjacent (that repo was created 6 Dec 19:13 CST).

Vault-relevant sets (16), versions from filenames: Godot 4 Profiling **v1.1**; Testing & QA **v1.1 + v1.2** (latest); OSS Licensing/SBOM **v1.1**; TypeScript MCP/Zod **v1.1**; all others unversioned (dated 4–5 Dec 2026). 15 of 16 have a local notes file (`~/workspace/research_notes/*-master-handbook-notes.md`); Adaptive Soundscapes had none and was verified by direct PDF read instead (see §2).

## §2 — Drive state re-verified live (context)

- **48 set-folders live** (full list with IDs + modifiedTimes in the Drive inventory, §1). The 6 Dec "43 sets" snapshot is stale — 5 sets landed overnight.
- **Orphan sets — status unchanged (context only, not this audit's findings):** ZDoom-GZDoom (11 PDFs, no version, no notes file) is still Drive-only with no repo placement; **Godot 4 base (4-Pack) is still Drive-only — the vault holds only the Profiling set**, so the base set's likely home is still the vault and it is still unplaced; Jetpack Compose (11 PDFs, no version, no notes file) is still Drive-only with no single obvious home.
- **Adaptive Soundscapes proxy gap — CLOSED by direct read.** Its masterbook PDF (405,511 bytes, 396 lines extracted text) contains all 10 packs' text; Packs 3, 5, 6, 9 were also downloaded and extracted individually. Verified content: Pack 5 names ITU-R BS.1770 and true-peak limiting; Pack 9 covers manifest + procedural fallbacks as a data contract; Pack 6 covers Godot embedding + 16 KB ELF alignment; Pack 3 covers a hybrid soundbank + generative SFX API cache. Zero hits for ComfyUI / Diffusers / SDXL / Open RAIL / MCP / JSON-RPC / SSRF / Ollama in all five extracted texts. The set is targeted at GhostMan612/SovereignStoryWeaver, not the vault — but it is the newest Drive content and the closest thing on Drive to the vault's audio/manifest knowledge, so it was checked first.

## §3 — Gaps

### G-1 — Image-generation chain: ComfyUI → cloud API → Diffusers → procedural (MAJOR)

**Vault knowledge.** `studio_service/image_forge.py` — the chain is the vault's core function. Docstring `:10-13`: "ComfyUI → cloud API → Diffusers → procedural; every backend failure degrades to the procedural renderer, so a forge call 'succeeds with nothing configured'." `choose_backend` (`:229-258`, M33): explicit `requested` wins; else `IMAGE_BACKEND` env wins (including `procedural`, which returns procedural even when ComfyUI is up); else auto-detect comfyui → api → diffusers → procedural; `"auto"` is never returned. Backend probes (`_backend_available`, `:213-227`): comfyui = `GET <comfyui_url>/system_stats` (2 s timeout); api = `IMAGE_API_KEY` or `OPENAI_API_KEY` set; diffusers = `diffusers` **and** `torch` importable; procedural always True. ComfyUI via `tools/local_image_backend.py` (workflow builder + poll; checkpoint default `COMFYUI_CHECKPOINT=sd_xl_base_1.0.safetensors`, `image_forge.py:357`). Cloud API (`:277-332`): OpenAI-compatible `POST {IMAGE_API_URL}/images/generations`, model default `IMAGE_API_MODEL=gpt-image-1`, `response_format=b64_json`, 120 s timeout, 64 MiB bound, SSRF-validated endpoint + response URLs with a no-redirect opener. Diffusers (`:362-386`): model default `LOCAL_DIFFUSERS_MODEL=stabilityai/sdxl-turbo`. Dimensions clamped **before** any backend (M36 — `width=100000` would allocate ~30 GB); steps clamped 1–150, cfg 1.0–30.0.

**Drive evidence.** Zero hits for ComfyUI, Diffusers, Stable Diffusion, text-to-image, or image generation in **all** local notes files (grep over `*-master-handbook-notes.md` re-verified 6 Dec evening: the only ComfyUI hit in the whole library is one passing clause in `docker-devops-master-handbook-notes.md:563` — "point Ollama, ComfyUI, and local AI [weights at] one volume"). Zero hits in the five directly-read Adaptive Soundscapes PDFs either. No set has an image-generation pack.

**Proposed addition.** New pack — "Generative Image Forge: ComfyUI → Cloud API → Diffusers → Procedural" — in the Python & API 10-pack (Pack 11 slot) or as a new "Generative Asset Forge" set with G-2. Contents: the backend ladder + auto-detect order, the probe shapes, the clamp-before-backend rule with the 30 GB worked example, the SSRF + no-redirect rules for image APIs, the model defaults (`sd_xl_base_1.0`, `sdxl-turbo`, `gpt-image-1`), and the degrade-and-record fallback discipline. Evidence: `studio_service/image_forge.py:10-13,213-258,277-386`, `tools/local_image_backend.py:36`.

### G-2 — Deterministic procedural asset generation (MAJOR)

**Vault knowledge.** Procedural renderer (`image_forge.py:388-435`): NumPy gradient backdrop + seeded `np.random.default_rng(seed)` grain/shapes; `chroma_key` adds flat magenta `#FF00FF`. Seed derivation (`generate_image`, `:463-466`): default seed = first 4 bytes of `SHA-256("{prompt}:{width}x{height}")`; per-stage seeds are `final_seed + {0..3 sprites, +100 backgrounds, +200 splash, +300 UI}` (`forge_pipeline.py:483-486`); forge seed defaults to first 4 bytes of `SHA-256(brief)`. Determinism is **tested**, not asserted: Q5 (`tests/test_forge_determinism.py:119-200`) runs two **separate processes**, same brief + fixed seed → byte-identical PNG and WAV outputs, with a sensitivity control (a different seed must change at least one PNG). ZIP: STORED-media entries (`.png`/`.wav`/`.zip` stored, rest DEFLATED level 6) — measured 6 Dec 2026 on the 31 MB procedural pack: all-DEFLATED 11.42 s / 32,755,634 B vs STORED-media 0.97 s / 32,935,781 B (−91.5% wall time, +0.55% size) (`forge_pipeline.py:69-79`).

**Drive evidence.** No coverage of content-generation determinism. Nearest neighbours are the wrong kind of determinism: QA notes §1.4/§6.1/§7.1 (deterministic coroutine/timeout testing, deterministic gates vs live LLM evals); godot4-profiling notes (TacPlanShooter's deterministic grid sim + determinism check as a CI gate). Adaptive Soundscapes Pack 9 mentions "deterministic fallbacks" (3 hits in extracted text) but means placeholder assets swapped in by manifest, not seeded generation — its "Procedural Loops" row is DSP/Oboe synth (rain/wind/fire), < 50 KB of code, with no seed story. ZDoom Pack 5 ("UDMF Procedural TEXTMAP") has no notes file and is a different domain (level geometry).

**Proposed addition.** Same new pack as G-1 (or its second half): "Seeded procedural generation" — seed derivation from content hash, per-stage seed offsets, the two-process byte-compare test with sensitivity control, and the STORED-media ZIP rule with the measured −91.5%/+0.55% numbers. Evidence: `studio_service/image_forge.py:388-435,463-472`, `studio_service/forge_pipeline.py:69-79,483-486`, `tests/test_forge_determinism.py:119-200`.

### G-3 — SDXL / Open RAIL++-M / Stability AI Community License (MAJOR)

**Vault knowledge.** The vault ships two Diffusers weights with **different** licenses (Track 11, s-M2): `sd_xl_base_1.0` = CreativeML Open RAIL++-M; `sdxl-turbo` = **Stability AI Community License — free commercial use only under USD 1M/yr revenue**. This is a license/compliance fact about the vault's own shipped weights, recorded in the lens-audit report and in the vault's SBOM work (S3, gated on D16).

**Drive evidence.** OSS Licensing Pack 3 ("AI Models, Weights & Research-Only Traps") has the framework — three-layer AI license check (inference runtime, model weights, tokenizer/dataset), "an Apache-2.0 inference repo can still ship research-only or CC-BY-NC model weights", "Quantized GGUF inherits upstream terms", CycloneDX ML-BOM as `machine-learning-model` with SHA-256 + verified weight-license URL — and names Gemma Terms of Use, Llama Community License, MobileCLIP Apple AMLR research-only. But **SDXL, Open RAIL, and Stability AI Community License score zero hits in every notes file** (re-verified by grep 6 Dec evening). No image-model weight license is named anywhere in the library.

**Proposed addition.** Amendment to OSS Pack 3: an image-model row in the weights table — `sd_xl_base_1.0` → CreativeML Open RAIL++-M; `sdxl-turbo` → Stability AI Community License, free commercial use only under USD 1M/yr revenue, with the vault's S3 manifest wording as the worked example. This is the highest-leverage small addition in this audit: a wrong license assumption on a shipped weight is a legal exposure, and the framework pack already exists to hold it. Evidence: lens-audit report s-M2/S3; `studio_service/image_forge.py:357,383` (the two model defaults).

### G-4 — BS.1770 implementation recipe (MINOR)

**Vault knowledge.** `studio_service/loudness.py` — real BS.1770-4 in pure NumPy, no scipy. K-weighting constants (`:33-40`): shelf f0 1681.974450955533 Hz, +3.999843853973347 dB, Q 0.7071752369554196; RLB f0 38.13547087602444 Hz, Q 0.5003270373238773; biquads derived by bilinear transform (`k_weighting_coeffs`, `:56-…`), reproducing the spec's Table 1 at 48 kHz (verified in `tests/test_bs1770_loudness.py`). Integrated loudness (`:140-…`): 400 ms blocks, 75% overlap, absolute gate −70 LUFS, relative gate 10 LU below ungated, calibration offset −0.691 LUFS. The old implementation was a single-pole 38 Hz high-pass + RMS — "so the 'mastered to −16 LUFS' claim in docs and manifests was false" (P38/M35). Cross-check vs ffmpeg loudnorm on a −23 dBFS 1 kHz sine: vault −22.99 LUFS vs ffmpeg `input_i` −23.05 LUFS, delta +0.06 LU.

**Drive evidence.** The "BS.1770 never named" finding is now **partly closed at Drive level**: Adaptive Soundscapes Pack 5 names it in the directly-read PDF — "ITU-R BS.1770 normalization, true-peak limiting" (Pack 5 index line) — and its ffmpeg ETL uses `loudnorm=I=-28:TP=-2.0:LRA=7` / `I=-22:TP=-1.5:LRA=5`. But "BS.1770" still scores **zero hits in all 15 noted sets** (re-verified), including the two sets where a vault reader would look: FFmpeg Pack 2 (loudnorm pipeline, −14 LUFS music / −16 LUFS stereo, true peak −1.0 to −1.5 dBTP, "LUFS (EBU R128)" named) and TCS Pack 7 §7.3 (streaming −14/−1.0; **Game SFX/VO −16 LUFS/−1.5 dBTP** — the vault's −16 target matches that row exactly). And **no book anywhere gives the implementation** — K-weighting biquads, block/gate recipe, calibration offset — in code, with or without scipy. K-weighting is mentioned only in passing in cpp-juce notes (`LoudnessMeter.h` IIR shelf/highpass).

**Proposed addition.** Sidebar in FFmpeg Pack 2 or Adaptive Soundscapes Pack 5: "BS.1770 from scratch (no scipy)" — the two biquad constant sets, 400 ms / 75% blocks, −70/−10 gates, −0.691 offset, plus the loudnorm cross-check (+0.06 LU on the sine) as the verification recipe. Also backfill the standard's name into FFmpeg Pack 2 (one line: loudnorm implements ITU-R BS.1770 / EBU R128). Evidence: `studio_service/loudness.py:33-53,56-…,91-…,140-…`, `tests/test_bs1770_loudness.py`.

### G-5 — Play Store asset packages / Play Asset Delivery in vault-relevant sets (MINOR)

**Vault knowledge.** `studio_service/android_apk_bundle.py:720-818` — `check_play_store_compliance` always reports `play_store_compliant: False` in this tree, because the bundle is **listing assets only**: no `.aab`, no `zipalign` step / no `zipalign -P 16` verification, no `AndroidManifest.xml`, no signing. `README.md:7` and `docs/FORGE_MCP.md:149-152` state it plainly: "not a submittable Play Store package: it contains listing assets only — no AAB, no zipalign, no AndroidManifest, no signing (a real Android export is future work)". Tablet screenshots are checked against current Play guidance (16:9/9:16, 1080–7680 px) while the enforced 1200×1920 / 1600×2560 (5:8) sizes predate it (`:784-805`).

**Drive evidence.** Play Asset Delivery appears **only in the non-vault-relevant Flutter Play Billing set** (Pack 8, PAD 2.3.0: install-time / fast-follow / on-demand, `asset-delivery-ktx:2.3.0`, 512 MB per-pack ceiling, `AssetPackManager`). Zero hits in Godot 4 / Godot 4 Profiling notes. The 16 KB / zipalign half **is** covered (godot4-profiling Pack 9: `zipinfo` + `readelf` gate, `zipalign -P 16`; godot4 Pack 2 §2.7; android-gradle Pack 6 full treatment) — but the "listing-assets-only vs real AAB" distinction and the PAD delivery shapes are not in any vault-relevant set.

**Proposed addition.** Cross-reference, not new content: one row in Godot 4 Profiling Pack 9 (headless/CI gate pack) — "listing-assets bundle ≠ submittable package; PAD shapes live in Flutter Play Billing Pack 8" — plus the vault's four-item compliance checklist (AAB / zipalign / manifest / signing) as the gate. Evidence: `studio_service/android_apk_bundle.py:720-818`, `docs/FORGE_MCP.md:149-152`.

### G-6 — ZIP round-trip testing as a named practice (MINOR)

**Vault knowledge.** Q2 (`tests/test_forge_roundtrip.py:59-242`, merged #95): `TestForgeZipRoundTrip` — ZIP valid + manifest records its hash; every manifest artifact exists in the ZIP with matching hash; extracted tree matches on-disk byte-for-byte; sprite pack manifests survive distinct per pack; all pack manifests in the ZIP parse; repack is stable.

**Drive evidence.** Absent as a named practice. Nearest neighbours: QA Pack 4 property-based testing covers the codec **round-trip invariant** (serialize → parse must equal original, L911–978) — but no ZIP extract-and-compare test; Windows Pack 1/8 covers ZIP *creation* + SHA-256 + **re-download verification** (download back the published ZIP, verify SHA-256 — proves the uploaded bytes, not an unzip round-trip).

**Proposed addition.** One row in QA Pack 4 (property-based testing) or Pack 5 (golden files): "archive round-trip invariant — zip → unzip → byte-compare against the on-disk tree, manifest hash checked, repack stable." Evidence: `tests/test_forge_roundtrip.py:59-242`.

### G-7 — Security headers for stdlib `http.server` (MINOR)

**Vault knowledge.** A2 (merged #91): REST — `SERVER_BANNER = "godot4-asset-vault-forge"`, `version_string()` returns it so no `BaseHTTP/0.6 Python/x.y.z` leaks (`studio_service/vault_rest_api.py:48-50,74-78`); `_send_security_headers` sends `X-Content-Type-Options: nosniff` on **every** response (`:80-83`). MCP — `version_string()` returns `SERVER_NAME`, nosniff on every response (`tools/audio_studio_mcp_server.py:217-226`). Pinned by tests (`tests/test_rest_auth_bind.py:240-258`: health / error JSON / file download all assert suppressed banner + nosniff). No CSP/HSTS header is set anywhere in the vault — only nosniff.

**Drive evidence.** Covered but thin: python-api notes cite `SecurityHeadersMiddleware` in `hub/app/main.py` and one named header, `X-Content-Type-Options: nosniff` (Pack 6 table, L864). No full header set is enumerated. More importantly, the books' middleware snippets are FastAPI-shaped — and the mcp-tool-bridges notes already flag the port problem (§12 C2: the FastAPI `@app.middleware` snippet "needs a `BaseHTTPRequestHandler` port" for the stdlib MCP endpoint).

**Proposed addition.** Amendment to Python API Pack 6: the stdlib pattern — override `version_string()`, send headers per-response in the handler — with the vault's A2 as the worked example, and the explicit note that the FastAPI middleware shape does not drop in. Evidence: `studio_service/vault_rest_api.py:48-50,74-83`, `tools/audio_studio_mcp_server.py:217-226`.

### G-8 — SSRF hardening detail: CGNAT, every-address check, TOCTOU residual (MINOR)

**Vault knowledge.** A1 (`studio_service/path_sandbox.py:377-442`, merged #89): `_reject_non_public_ip` refuses private, loopback, link-local, reserved, multicast, and non-`is_global` addresses — the `not is_global` check catches **CGNAT 100.64.0.0/10, which `is_private` misses on Python 3.12**. `validate_http_url`: scheme must be http/https; IP-literal hosts checked directly; hostnames resolved with `socket.getaddrinfo` and **every** resolved address must be public (one private address refuses the whole URL); unresolvable host refused (fail-closed). Applied at the image-API endpoint and at API-response item URLs, combined with a no-redirect opener (`image_forge.py:260-275,291,323-326`). **Residual TOCTOU recorded in the docstring, not hidden:** validation and fetch are separate calls, so a rebinding resolver could swap the answer between them; closing it would need IP pinning — deliberately not done. Tests: `tests/test_ssrf_guard.py:66-288` (private/mixed/public IPv4+IPv6 literals, unresolvable host, redirect-to-loopback refused).

**Drive evidence.** Base guard covered: Python API Pack 6 §6.2 — `ipaddress.ip_address().is_private` / `is_loopback` guard, block private/loopback targets, disable blind redirects — and the notes flag the vault's Ollama-on-127.0.0.1:11450 as exactly the SSRF target class Pack 6 guards. But **CGNAT / `is_global` / 100.64 score zero hits in every notes file** (re-verified), as do the every-resolved-address rule and the TOCTOU residual.

**Proposed addition.** Amendment to Python API Pack 6 §6.2: three lines — (1) `is_private` misses CGNAT 100.64.0.0/10 on 3.12, add `not is_global`; (2) check **every** resolved address, one private address refuses the URL; (3) name the validation/fetch TOCTOU and the IP-pinning fix. Evidence: `studio_service/path_sandbox.py:377-442`.

### G-9 — MCP `--http` per-session token mint (MINOR)

**Vault knowledge.** R7 (`tools/audio_studio_mcp_server.py:82-111`): `VAULT_API_KEY` wins when set, else a random per-session token is minted (`secrets.token_urlsafe`), printed once to stderr, and written **0600** to `generated_bundles/.mcp_http_token`. `--http` is "never unauthenticated by default" (`:540-544`). Auth shape = `X-Vault-API-Key` or `Authorization: Bearer`, compared with `hmac.compare_digest` (`_require_auth`, `:228-249`); `/health` open.

**Drive evidence.** Bearer auth and Origin/Host 403 are covered (bridges Pack 3; TS Pack 3; mcp-servers §5). The mint-to-0600-file bootstrap pattern for a stdlib server — a server that is never unauthenticated even with zero configuration — is not in any book. This also corrects a staleness in the notes (see §5): the bridges notes §12 C1–C2 describe the vault's 8790 endpoint as having "no Origin/Host check and no auth," which was true at audit time (`aacdbe0`) and is now wrong on the auth half at `c4592b0`. The Origin/Host 403 half (B1) is still genuinely missing from the vault, gated on Glenn's decision D18.

**Proposed addition.** One pattern row in MCP Tool Bridges Pack 3 (localhost security): "ephemeral credential bootstrap — mint a per-session token to a 0600 file when no key is configured; never serve unauthenticated by default." Evidence: `tools/audio_studio_mcp_server.py:80-111,228-249`.

### G-10 — Audio content-QA gates in CI (MINOR)

**Vault knowledge.** Verifier R27 (`tools/verify_assets.py`): vault-owned 16-bit WAVs get content QA — silence (`WAV_SILENT`, peak == 0), clipping (`WAV_CLIPPED`, >1% of samples at ±32767), DC offset (`WAV_DC_OFFSET`, |mean| > 2% of full scale), integrated loudness outside **[−36, −6] LUFS** (`WAV_LUFS_MIN/MAX = -36.0/-6.0`, BS.1770-4 via `studio_service/loudness.py`; existing vault WAVs measure −23.98..−11.49 LUFS; the packer targets −16). Vault-owned audio must be mono 16-bit 44.1 kHz PCM; vendored audio under `vendor/` only has to parse.

**Drive evidence.** Loudness measurement is covered (FFmpeg Pack 2 loudnorm; Adaptive Soundscapes Pack 5). The **fail-gate shape** — silence/clip/DC/loudness-band as CI checks on shipped WAVs — is not in any book. QA Pack 9 covers flaky-test triage and coverage strategy, not audio content gates.

**Proposed addition.** One gate table in QA Pack 9 or FFmpeg Pack 2: silence / clip fraction / DC offset / loudness band as CI checks, with the vault's thresholds as the worked example. Evidence: `tools/verify_assets.py` (WAV content QA), `studio_service/loudness.py`.

### G-11 — Determinism test recipe: two processes + sensitivity control (MINOR)

**Vault knowledge.** Q5 (`tests/test_forge_determinism.py:119-200`, merged #96): two **separate processes**, same brief + fixed seed → byte-identical PNG and WAV outputs; only the known timestamped/path-bearing layer (manifests, ZIPs, `VERSION.txt`) may differ; a different seed must change at least one PNG (**sensitivity control** — proves the byte compare is not vacuous). WAVs are brief-seeded, not forge-seeded, so the control asserts on PNGs only.

**Drive evidence.** Determinism testing is covered in principle — QA §1.4 (deterministic coroutine/timeout testing), §6.1 (forcing real races deterministically), §7.1 (deterministic gates vs live LLM evals; `Deterministic Seed`), godot4-profiling notes (determinism check as a CI gate input). But "sensitivity control" and "two-process/separate-process" score **zero hits in the QA notes** (re-verified). The recipe — cross-process compare plus a control proving the compare can fail — is not written down anywhere.

**Proposed addition.** One recipe box in QA Pack 4 or §7.1: "two-process byte compare + sensitivity control (a changed seed must change at least one output, or the test is vacuous)." Evidence: `tests/test_forge_determinism.py:119-200`.

### G-12 — Ephemeral-port test pattern (MINOR)

**Vault knowledge.** Q6 (`studio_service/vault_rest_api.py:384-390` + `tests/test_rest_auth_bind.py:387-430`, merged #94): `main()` prints the **actually bound** port from `server.server_address[1]`, not the configured one; the test binds `VAULT_API_PORT=0` (ephemeral) so two concurrent test runs cannot collide, parses the `listening on http://127.0.0.1:<port>` line, asserts the port is not 0 and `/health` answers 200.

**Drive evidence.** Not covered as a named test practice. The QA notes mention "Testcontainers / Port 0" only in a containers row (Pack 2) — container port mapping, not the stdlib-server pattern. Python API notes mention "ephemeral sockets under load" (pooled client) — a runtime concern, not a test pattern.

**Proposed addition.** One line in QA Pack 2 (integration testing) or Python API Pack 3 (testing): "bind port 0 in tests; assert on the actually-bound port, never the configured one." Evidence: `tests/test_rest_auth_bind.py:387-430`.

### G-13 — Leak-scan test design: dynamic planted tokens, truncated findings (MINOR)

**Vault knowledge.** G5 (`tools/leak_scan.py`, 229 lines; `tests/test_leak_scan.py:55-125`, merged #97–#98): the scanner's tests **dynamically plant tokens per pattern** — tokens are generated in the test, never stored as literals — so the test suite itself never contains a live-shaped secret. False-positive controls: full token shapes only, placeholder markers suppressed, generic secret-assignment requires a digit or capital, binary files skipped. Findings print **only the first 4 chars** of the match — the secret never lands in a log. The gate runs as a pre-commit hook and as the forge-check leak-scan CI step.

**Drive evidence.** Scanning itself is covered: git-cicd Pack 9 §9.2 (rotate/revoke first, `git filter-repo`, GitHub Secret Scanning + Push Protection, `gitleaks protect --staged` as the pre-commit gate); docker Pack 4 (BuildKit `--mount=type=secret`); QA L684 (release gate includes "R8 + Secret Scan"). But "planted token" / "dynamic token in test" score **zero hits** in the git-cicd notes (re-verified) — the test design (how to test a scanner without storing secrets) is not written down.

**Proposed addition.** One box in Git & CI-CD Pack 9 §9.2: "test the scanner with dynamically generated tokens, never literals; findings print a prefix only." Evidence: `tools/leak_scan.py`, `tests/test_leak_scan.py:55-125`.

## §4 — Not gaps (vault knowledge already covered — checked and cleared)

These were checked against the Drive sets and are **not** findings. Listed so Glenn can see what was cleared.

- **(a) Hand-rolled stdlib MCP vs FastMCP; stdio vs Streamable HTTP; Origin/Host 403.** Covered extensively: mcp-servers notes §1.4 (stdio vs Streamable HTTP), §2 (FastMCP template), §11.1 ("Both of Glenn's MCP servers are hand-rolled stdlib, NOT FastMCP"); python-api §3.4 (vault `audio_studio_mcp_server.py` is hand-rolled stdlib, `PROTOCOL_VERSION = "2024-11-05"`, single-shot JSON-RPC POST on 8790); bridges Pack 1 (stdio vs stateless Streamable HTTP, spec 2026-07-28), Pack 3 (Origin/Host 403, `ALLOWED_ORIGINS`, "CORS does not stop side-effect attacks"), Pack 9 (`test_streamable_http_blocks_dns_rebinding`). The vault's R3 malformed-line fix and R13 worker pool are implementation detail, not brain material. The B1 Origin/Host gate itself is still unbuilt in the vault (D18) — the book already holds the fix shape.
- **(b) Stdlib REST + auth headers + SSRF base guard.** Covered: Python API Pack 6 §6.2 (SSRF guard, `is_private`/`is_loopback`, disable blind redirects; the vault's Ollama-on-11450 named as the exact target class); auth headers (`Authorization: Bearer`; vault accepts `X-Vault-API-Key` or Bearer — bridges §12.3, which also flags Pack 4's `X-Bridge-Token` as invented/wrong for the vault). Hardening deltas are G-7/G-8.
- **(c) LUFS / true-peak targets.** Covered: FFmpeg Pack 2 (§2.1–2.2, −14 music / −16 stereo, true peak −1.0 to −1.5 dBTP); TCS Pack 7 §7.3 (Game SFX/VO −16 LUFS/−1.5 dBTP — the vault's target matches exactly); Adaptive Soundscapes Pack 5 (Voice −16, Bed −28, SFX −22, −1.0 dBFS ceiling; ffmpeg loudnorm ETL lines). Residual is G-4 (the implementation recipe).
- **(d) `.import` / vram_texture / texture budgets / 16 KB / zipalign.** Covered: godot4-profiling Pack 3 (VRAM budgets, `compress/mode = 2`, `import_etc2_astc = true`, VRAM math — verified exactly correct in the lens audit: 2048² RGBA8 = 16.0 MiB, +mipmaps 21.33 MiB, ETC2 2.0 MiB, ASTC 4×4 4.0 MiB); Pack 9 (APK/ELF gate via `zipinfo` + `readelf`, `zipalign -P 16`); godot4 Pack 2 §2.7; android-gradle Pack 6 (linker `-Wl,-z,max-page-size=16384`). The vault's `.import` sidecar fabrication (SHA-1 UIDs, nonexistent `res://.godot/imported/` path, `.gitignore` contradiction) is vault-internal debt, not brain knowledge. Residual is G-5.
- **(g) DAW IPC / audio bridges.** Covered: TCS Pack 9 (`DawIpcServer` listening on 9450, loopback IPC, verified in code); mcp-servers §6.6/§6.1–6.2 (hybrid MCP+REST bridge). Caveat (vault-side, not a Drive gap): the vault's TCS tool/IPC names were never verified against TCS main (WO-001 G5) — that is a vault verification debt.
- **(i) PyInstaller `--onedir` frozen packaging.** Covered: Windows Pack 6 ("ALWAYS prefer --onedir over --onefile", `--noconfirm --onedir`, `dist/<app>/` + `_internal/` layout, `--collect-data`, frozen path resolution). The vault's frozen-build fixes (in-process packer dispatch, `VAULT_ROOT` re-rooting — W3) are implementation detail.
- **(j) Leak scanning in CI.** Covered: git-cicd Pack 9 §9.2 (gitleaks, push protection, filter-repo playbook); docker Pack 4 (BuildKit secrets). Test design is G-13.
- **M19 manifest self-hash rule.** Covered in principle: git-cicd notes L410–413 — "`sha256sum *` runs *before* the redirect creates `SHA256SUMS.txt`, so the manifest does not hash itself. Correct as written." The vault's forge-manifest self-entry (`{"path": …, "self": true}`, no sha256/bytes) is the same rule applied to forge manifests.
- **QA D15 one-JSON-per-run.** Covered — it came from the book: QA v1.2 Pack 9 QA-M15 callout, adopted by the closeout as `docs/qa/runs/<date>_<sha>.json`, status `pass | fail | flaky | quarantined`; a real run file exists in-tree (`docs/qa/runs/2026-12-06_bbb738f.json`, verified present at `c4592b0`).
- **WO-001 G1–G10 disposition.** G8's "template ≥ 4.4" floor is corrected by the profiling book itself (Pack 9: 4.5/NDK r28b); the Godot 4 base 4-pack still prints "4.4+" — a Drive-internal inconsistency, not a vault gap (see §5). G1–G7, G9–G10 are vault verification/implementation items (end-to-end proof, Windows-bound paths, pack catalog/pinning, fallback flag policy, TCS handshake, CI gate, wired Theme/randomizer outputs, test suite) — the books describe the patterns; the vault has to build them. Not Drive gaps.
- **Verifier checks (PNG IHDR, WAV format/content, `.tres` ext_resource, shader wiring, GD Color bytes).** The books cover CI gates for assets in general (Profiling Pack 9); the vault's check list is the implementation. Not brain material, except G-10's audio content-QA gate shape.

## §5 — Notes staleness / Drive-side corrections surfaced (not gaps, for the record)

- **Bridges notes §12 C1–C2 are stale on the vault's auth half.** They describe the vault's 8790 MCP endpoint as having "no Origin/Host check and no auth." True at audit time (`aacdbe0`); at `c4592b0` R7 has landed (per-session token, never unauthenticated by default). The Origin/Host 403 half (B1) is still genuinely missing from the vault. A one-line correction in the bridges notes would prevent a future reader from "fixing" auth that already exists.
- **Godot 4 base 4-pack still prints "4.4+"** for the 16 KB floor (Pack 2 §2.7), while the Profiling book's Pack 9 prints the corrected 4.5/NDK r28b. Drive contradicts itself; the vault's `docs/VERSION_FLOORS.md` (verified present at `c4592b0`) records the correction for Glenn's call. One-line amendment to the base 4-pack.
- **FFmpeg Pack 2 is internally inconsistent on true-peak** (notes L52/L284: −1.5 dBTP in one place, −1 dBTP in another). Worth one line in a future FFmpeg revision; the vault's position (peak ceiling −1 dBFS; −1.5 dBTP game target per TCS Pack 7) is recorded in the lens audit, decision D2 still open.

## §6 — Proposed additions summary (for Glenn's call — nothing placed on Drive)

| Priority | Addition | Target set/pack | Gap |
|----------|----------|-----------------|-----|
| 1 | New pack: Generative Image Forge (ComfyUI → cloud API → Diffusers → procedural) | Python & API 10-pack (new Pack 11) or new "Generative Asset Forge" set | G-1, G-2 |
| 2 | Amendment: image-model license row (SDXL / Open RAIL++-M / Stability AI CL, USD 1M/yr) | OSS Pack 3 | G-3 |
| 3 | Sidebar: BS.1770 from scratch (no scipy) + name the standard in FFmpeg Pack 2 | FFmpeg Pack 2 / Adaptive Soundscapes Pack 5 | G-4 |
| 4 | Cross-ref: PAD lives in Flutter Play Billing Pack 8; listing-assets ≠ submittable | Godot 4 Profiling Pack 9 | G-5 |
| 5 | Row: archive round-trip invariant | QA Pack 4 or Pack 5 | G-6 |
| 6 | Amendment: stdlib `http.server` header pattern (version_string + per-response) | Python API Pack 6 | G-7 |
| 7 | Amendment: CGNAT + every-address + TOCTOU to the SSRF guard | Python API Pack 6 §6.2 | G-8 |
| 8 | Pattern row: ephemeral credential bootstrap (mint to 0600 file) | MCP Tool Bridges Pack 3 | G-9 |
| 9 | Gate table: audio content-QA (silence/clip/DC/loudness band) | QA Pack 9 or FFmpeg Pack 2 | G-10 |
| 10 | Recipe box: two-process byte compare + sensitivity control | QA §7.1 / Pack 4 | G-11 |
| 11 | Line: bind port 0, assert the actually-bound port | QA Pack 2 / Python API Pack 3 | G-12 |
| 12 | Box: test scanners with dynamically generated tokens; prefix-only findings | Git & CI-CD Pack 9 §9.2 | G-13 |

## §7 — Method limits & caveats

- **Notes-as-proxy.** Drive PDF content was judged through the local notes files (`~/workspace/research_notes/*-master-handbook-notes.md`), which are faithful extractions made by prior tracks — except Adaptive Soundscapes, verified by direct PDF download + `pdftotext`. A zero-hit in the notes is strong evidence, not proof, for the 15 noted sets; the three MAJOR gaps were additionally re-verified by grep over all notes files on 6 Dec evening (ComfyUI/Diffusers: 1 passing clause in docker-devops only; SDXL/Open RAIL/Stability AI CL: zero everywhere; BS.1770: zero in all notes files, present only in the directly-read Adaptive Soundscapes Pack 5).
- **What counts as a gap.** The brain is a cheat-sheet library, not a code mirror. Repo-specific implementation (line-level fixes, test files, verifier check lists, fabricated `.import` sidecars) is not a gap just because the books don't print it. Every gap above is generalizable knowledge the vault has proven — a pattern, a number, a license, or a recipe another repo (or a future agent) would need.
- **Vault verification debts are not Drive gaps.** WO-001 G5 (TCS names unverified vs TCS main), the verifier's known 87-finding failure on main, and the open decisions D1–D24 stay vault-side; they are recorded in the lens-audit report and the reconciliation spec, not here.
- **Drive raw listings.** The Drive agent's raw JSONs were left in `/tmp` (ephemeral); this report does not depend on them. Live listing was done 6 Dec ~20:35 CST; folder IDs for the 48 sets are in the Drive inventory file.
- **Nothing was written to Google Drive.** Proposing additions is the job; placing them is Glenn's call.
