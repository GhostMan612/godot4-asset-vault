<!-- Genesis: new file, 8 Dec 2026 — godot4-asset-vault repo-root cognitive file, 4-file protocol (second repo after the Vision-Engine pilot, PR #47). Derived from the pilot template + vault-verified state; paths below verified against main's tree (28a6bbe, 8 Dec 2026) unless marked as open-PR paths. -->
# brain.md — godot4-asset-vault

**What this file is.** godot4-asset-vault's repo-root cognitive file under
the 4-file Cognitive Root Protocol. A map, not an encyclopedia: directory /
module topology, entry points, commands, and typed links to external
knowledge. Pointers only — never inline full docs. Every path in the
on-main sections below was verified against main's tree
(`28a6bbe`, 8 Dec 2026). Paths in open PRs are marked as such and are
NOT on main yet. Distinct from the Codex Brain skill and from the
Drive/SQLite Codex store. If this file disagrees with
`docs/decisions/masterbook-closeout-2026-12-06.md` or the standing merge
rule, the decision record wins.

## Read order

`soul.md` → `intent.md` → `memory.md` → `brain.md`, before touching
code.

## Topology (on main)

```
.                               # repo root
├── soul.md / intent.md / memory.md / brain.md
│                               # this protocol — read in order before touching code
├── LICENSE                     # MIT text (code & shaders)
├── pyproject.toml              # version 0.1.0; license "MIT AND CC0-1.0"
├── requirements.txt            # numpy==1.26.4 + Pillow==10.2.0 ONLY (stdlib-only runtime)
├── project.godot               # Godot 4 project — the vault IS a Godot project tree
├── ASSET_MANIFEST.json         # hashed inventory (352 entries, SHA-256)
├── packs.json / manifest.json  # pack catalog (TacPlanShooter pack catalog: 67 entries)
├── PROVENANCE.md / THIRD_PARTY_LICENSES.md
│                               # per-file provenance; vendored-art licenses
├── forge-services.spec         # PyInstaller --onedir spec (W3; D9 gates shipping)
├── mcp-config.example.json     # example MCP client config
├── tools/                      # 19 files — MCP server, packers, verifiers (see Modules)
├── studio_service/             # 12 files — forge pipeline, REST API, loudness, jail
├── tests/                      # 73 entries — stdlib unittest suite (+ golden fixtures)
├── docs/                       # AUDIO_STUDIO.md, FORGE_MCP.md, PACKS.md, REPO_STATE.md
│                               # (STALE snapshot at aacdbe0 — see memory.md),
│                               # VERSION_FLOORS.md, testing.md, golden-files.md,
│                               # decisions/masterbook-closeout-2026-12-06.md,
│                               # qa/runs/ (D15 one-file-per-run), handbooks/
├── docs/handbooks/             # 12 PDFs on main + README.md (see Knowledge links)
├── .github/workflows/          # generate-assets.yml ONLY (live; tag-pinned, Py 3.11)
├── audio/ / themes/ / vendor/  # shipped assets: audio packs, 5 theme atlases,
│                               # CC0 vendor packs (Poly Haven, ambientCG, superpowers, 0x72)
├── tacplanshooter/ / tacplanshooter_hd/ / pathfinder_god_hd/
│   / sovereign_nodes_hd/      # game asset packs (TacPlanShooter, Pathfinder, Nodes)
├── addons/ / showcase/ / scripts/
└── .pre-commit-config.yaml / ruff.toml / .gitattributes
```

## Modules

- `tools/audio_studio_mcp_server.py` — MCP server: stdio + optional
  `--http` on **8790**. `PROTOCOL_VERSION = "2024-11-05"`,
  `EXPECTED_TOOL_COUNT = 20` (pinned deliberately). Hand-rolled
  stdlib, NOT FastMCP — no `mcp` dependency. `--self-test` drives
  initialize → tools/list → tools/call in-process.
- `tools/audio_studio_tools.py` — the 20 tool implementations:
  forge (backgrounds / splash / sprite package / UI kit / audio pack
  / full package), `master_audio` (BS.1770), `generate_cue_sheet`,
  `synthesize_ui_sfx` / `synthesize_bgm_loop`, `tts_synthesize`,
  `pack_cues`, `list_backends` (the ONLY ffmpeg surface — a probe,
  zero ffmpeg calls).
- `studio_service/forge_pipeline.py` — `forge_full_package` (the
  product: brief → ZIP + `forge_manifest.json` with per-file SHA-256
  + `zip_sha256`; emits `SHA256SUMS.txt` + `VERSION.txt` since W1),
  `forge_audio_pack`, `forge_status` (7 sequential probes — M7/R12
  notes the 17.17 s black-hole tail latency).
- `studio_service/vault_rest_api.py` — REST API on **8787**
  (`FoundryConfig.vault_api_port`, default 8787). `ThreadingHTTPServer`;
  opt-in `VAULT_API_KEY` (`X-Vault-API-Key` / `Bearer`, constant-time
  compare is R4 — check whether it landed before citing as done);
  warns on non-localhost bind without a key (M21); 1 MiB body cap.
- `studio_service/foundry_config.py` — one place for every forge
  knob: Ollama URL `http://127.0.0.1:11450` (model `qwen3.5:4b`),
  `vault_api_port` 8787, `LOCAL_LLM_MODEL` consumed here.
- `studio_service/image_forge.py` — image backends: ComfyUI →
  cloud image API → Diffusers → procedural fallback. `resolve_output`
  sandboxes `output_root` under ROOT (absolute outside ROOT raises).
- `studio_service/loudness.py` — BS.1770 integrated loudness
  (`_biquad` pure-Python per-sample loop — M8/R15, gated on D1);
  `_PEAK_CEILING_DB = -1.0` (sample peak; true peak is D2/R26).
- `studio_service/tcs_audio_bridge.py` — TCS DAW bridge, IPC
  `127.0.0.1:9450`. `_mcp_arguments` clamps SFX `duration_sec`
  0.05–10.0 s; `tcs_generate_pack` takes caller `bpm` unvalidated
  (T2, fix planned). `_daw_rpc` has a wall-clock deadline (M22 fix).
- `studio_service/android_apk_bundle.py` — Play Store pack builder:
  screenshots, `target_lufs=-16.0`, BGM clamp 1–120 s, gradient
  backdrops (M9/R14 memory: +300 MB at 2560×2560).
- `studio_service/path_sandbox.py` — the jail: `sandboxed_path` /
  `join_under` / `sandboxed_output`; `MAX_IMAGE_DIMENSION = 2560`.
  Every write path goes through it. The MCP *read* paths did not —
  fix is draft PR #108.
- `studio_service/benchmark.py` + `tools/run_benchmarks.py` — R2
  stdlib benchmark harness (merged); `tests/test_benchmark_harness.py`.
- `tools/verify_assets.py` — the gate: manifest/hash checks, WAV
  format gate (mono/16-bit/44.1 kHz), ~8 full-tree `rglob` walks
  (m10/R10). Content QA (silence/clipping/DC/LUFS) is R27, not yet in.
- `tools/pack_audio_assets.py` — the ship path for game audio:
  normalizes by peak only, manifest carries `peak_db` / `rms_db` —
  no LUFS recorded (m14/R25).
- `tools/leak_scan.py` — G5 leak-scan script (merged; its CI step
  lives only in the forge-check draft, not live).
- `tools/build_pack_catalog.py` / `build_all_assets.py` /
  `build_theme_packs.py` / `pack_cc0_themes.py` — catalog + theme
  builders. `build_theme_packs.py:94` hard-codes
  `vram_texture: false` for every theme `.import` (PF2, gated on D24).
- `tools/sync_cc0_pbr_api.py` / `tools/sync_external_vault.py` —
  network CC0 sync (fixed hosts: ambientcg.com, api.polyhaven.com);
  outbound reads unbounded (m17/R22).
- `studio_service/llm_json_schemas.py` — LLM JSON schemas for the
  forge planning calls.

## Entry points

- `tools/audio_studio_mcp_server.py` — MCP entry. Stdio by default;
  `--http --port 8790` for the single-shot JSON-RPC POST endpoint
  (NOT Streamable HTTP — no SSE, no session). `--self-test` for the
  in-process smoke run.
- `studio_service/vault_rest_api.py` — REST entry (`--port`, default
  from `FoundryConfig`, 8787). `/health` is the liveness endpoint
  (NOT `/healthz`); `/api/v1/forge/status` is the forge liveness
  surface.
- `studio_service/forge_pipeline.py:forge_full_package` — the forge
  itself. `forge_plan` / `forge_audio_pack` for the staged halves.
- `tools/verify_assets.py` — the verifier gate. `tools/bootstrap_vault.py`
  — the asset-generation bootstrap (runs in CI via
  `generate-assets.yml`; writes into the repo tree, so it has no
  local read-only baseline).
- `tools/build_all_assets.py` — regenerates `ASSET_MANIFEST.json`
  byte-for-byte.

## Commands (exact)

- Test suite (runs on this VM): `python3 -m unittest discover -s
  tests` — 555 tests at main `631cb84` (ASSUMED per run record);
  **UNVERIFIED at main `28a6bbe`** — re-run before citing in a gate.
  Stdlib unittest only; no pytest in the runtime or the suite (D12
  decides dev-only adoption).
- Benchmarks: `python3 tools/run_benchmarks.py` (R2 harness; medians
  of 3 — single runs vary up to ~2.4× on this shared-CPU VM, so never
  quote a single run as a baseline).
- Verifier: `python3 tools/verify_assets.py` (expect PASS,
  failures=0; ~6 s cold / ~1.7 s warm). Catalog:
  `python3 tools/build_pack_catalog.py --check`.
- MCP self-test: `python3 tools/audio_studio_mcp_server.py
  --self-test` (expect `SELF-TEST PASSED: … 20 tools listed`).
- REST smoke (test port only, never 8787 in a test — the R2 k6
  script targets a test port): `curl localhost:<test-port>/health`.
- Laptop-only (cannot run on this VM — no Godot binary, no Docker,
  no live services): Godot headless legs (`godot --headless
  --import`), live Ollama/ComfyUI/TCS legs, Docker image builds.
  Do not claim these from VM evidence.

## Knowledge links (typed)

- **Handbooks on main** (`docs/handbooks/`, 12 PDFs + `README.md`):
  Performance Profiling; MCP Servers & Agent Orchestration; Media /
  FFmpeg / yt-dlp; Python API; Git / CI-CD; Testing / QA v1.2;
  Docker / DevOps; Local AI; OSS Licensing / Compliance / SBOM v1.1;
  MCP Tool Bridges / Multi-Agent; TypeScript MCP Servers / Zod
  Schemas v1.1; Godot 4 Profiling / Mobile Frame Budgets v1.1.
  3 more in open draft PRs (#103, #107, #112). Stale vs Drive:
  Media/FFmpeg (re-place #112, D2 open), Local AI 4-pack errors (no
  corrected Drive version), QA v1.2 vs D15, Profiling v1.1 Jolt
  wording (Codex Brain check-in 8 Dec ~00:10 CST).
- **Decisions** (`docs/decisions/`):
  `masterbook-closeout-2026-12-06.md` — Glenn's six closeout calls;
  repo-relevant: TS MCP D12, QA D15, Godot D11.
- **State** (`docs/REPO_STATE.md`) — STALE snapshot at `aacdbe0`
  (6 Dec). The live handoff is draft PR #110 (`docs/state/`).
- **Docs** (`docs/`): `FORGE_MCP.md` (MCP server contract),
  `AUDIO_STUDIO.md` (audio/loudness contract, 96 lines),
  `PACKS.md`, `VERSION_FLOORS.md`, `testing.md` (Q8 runbook),
  `golden-files.md`, `qa/runs/` (D15 one-file-per-run QA records).
- **Drive — "coding cheat sheets" folder** (Google Drive, link only
  — do not move; the Codex Brain skill inventories it by path, 64
  sets live 8 Dec). PDFs are human reading; the canonical agent
  memory is Markdown.
- **Off-repo sources of record** (`~/workspace/your_files/`):
  `godot4-asset-vault-perf-mcp-lens-audit-2026-12-04.md` (the
  consolidated audit — authority for every plan and decision D1–D24;
  verdict NOT RECONCILED) and
  `godot4-asset-vault-local-model-reconciliation-spec-2026-12-06.md`
  (the buildable remainder: decision-gated plans §3, Godot legs §4,
  live-service legs §5, Android export §6, workflow drafts §7,
  Docker §8). Draft workflow files live alongside them
  (`godot4-asset-vault-forge-check-workflow.yml`,
  `godot4-asset-vault-generate-assets-workflow.yml`,
  `godot4-asset-vault-release-workflow.yml`, benchmark workflow,
  Godot headless gate, setup composite action, K1 timeouts doc,
  `Dockerfile.forge` + `.dockerignore.forge`).
- **Codex Brain skill** (`~/workspace/custom-skills/masterbook-codex-brain/`):
  report-only live Drive inventory vs every repo's placed handbooks
  + open handbook PRs. The vault's check-in: NEEDS-UPDATE.

## Pending — in open PRs, NOT on main (do not cite as on-main paths)

- `docs/state/` — VM state handoff snapshot (README index, audits,
  findings, specs, REA reports, triaged notes). PR #110 (draft,
  MERGEABLE/CLEAN, CI pending).
- `docs/handbooks/` additions — Godot 4 base 4-pack (PR #103, draft,
  DIRTY — rebase needed), Generative Asset Forge 10-pack (PR #107,
  draft, clean), Media/FFmpeg v1.1 re-place (PR #112, draft, clean,
  D2 pin still open).
- MCP read-path jail (R6, D7) — PR #108 (draft, MERGEABLE/CLEAN, CI
  pending). `sandboxed_path` on `master_audio` `source_path` +
  `generate_cue_sheet` `source_dir`, behind an allowlist.
- REA Diffusers cache + offload ladder — PR #109 (draft, clean).
  REA Material Maker P3 hash-random core — PR #111 (draft, clean).
  REA PRs 3–5 (CFG callback, keep_alive fix, sprite manifest) —
  BLOCKED on an execution-risk flag; code in worktrees, not PRs.
- `docs/wo-001-onboard-forge` branch (head `45e5647`) — the WO-001
  spec branch. Never touch it.
