# Performance Profiling Complete 10-Pack Masterbook (Dec 2026)

Reference set handed over by Glenn, 4 Dec 2026. Keep in repo so any agent working the vault can read the same source.

- `performance_profiling_complete_masterbook_7_mxry.pdf` — Performance Profiling Complete 10-Pack Masterbook, all 10 packs, 21 pp (Profiling Mindset/Metrics/Flamegraphs; Android Perfetto/Trace/Frame Jank; Android Startup & Baseline Profiles; Memory/GC/Native Heaps/Leaks; Real-Time C++ & Audio DSP/JUCE; Python/FastAPI/Async I/O; SQLite/Room/sqlite-vec; GPU/Compose/Shaders/Thermals; Benchmarks/Load Tests/CI Gates; Visual Gallery/Decoder/Index)

Fit here: Pack 6 Python/FastAPI (sync FFmpeg/GGUF in a route freezes the hub — asyncio.to_thread), Pack 9 Benchmarks/CI Gates (pytest-benchmark + k6 slot straight into the 227-test suite). Caveats: the k6 example hits port 8787 — the vault's production REST port; run load tests against a test instance, never production. The book's figures are unsourced ranges — guidance, not measurements. Godot-side profiling is NOT covered by the book.

Working notes (tuned to this repo): `~/workspace/research_notes/performance-profiling-master-handbook-notes.md` on Phoenix's side.

---

# MCP Servers & Agent Orchestration Complete 10-Pack Masterbook (Dec 2026)

Reference set handed over by Glenn, 4 Dec 2026. Keep in repo so any agent working the vault can read the same source.

- `mcp_servers_agent_orchestration_complete_masterbook_8_vmad.pdf` — MCP Servers & Agent Orchestration Complete 10-Pack Masterbook, all 10 packs, 21 pp (MCP Architecture/JSON-RPC/Transports; Python FastMCP Servers; TypeScript MCP SDK; Tool Schema Design; Security/Sandboxing/Path Guards/Auth; Hybrid MCP + REST Bridges, DAW/Godot/Ollama; Multi-Agent Orchestration/State Machines/Handoffs; Context Management/RAG/Memory Hygiene; Testing/Debugging/Evaluating MCP Servers; Visual Gallery/Decoder/Index)

Fit here — strongest of all repos: Packs 1, 4, 5, 6, 9. The book's examples ARE this vault (godot_vault.mcp_server, forge_*, DAW IPC 9450, LUFS, ports 8787/11450). HEADLINE CORRECTION: the vault's server is hand-rolled stdlib, NOT FastMCP — Pack 2's templates are a migration target, not current code. The vault pins protocol 2024-11-05 (pre-Streamable-HTTP); a new server should negotiate current. Its --http endpoint is a single-shot JSON-RPC POST, explicitly not MCP Streamable HTTP. Pack 9's create_in_memory_session does not exist (real helper: create_connected_server_and_client_session); Pack 2's PYTHONUNBUFFERED=1 does NOT redirect stdout to stderr. The book gets Ollama's port right (11450).

Working notes (tuned to this repo): `~/workspace/research_notes/mcp-servers-agent-orchestration-master-handbook-notes.md` on Phoenix's side.

---

# Media Processing, FFmpeg & yt-dlp Complete 10-Pack Masterbook (Dec 2026)

Reference set handed over by Glenn, 4 Dec 2026. Keep in repo so any agent working the vault can read the same source.

- `media_ffmpeg_ytdlp_complete_masterbook_9_87ry.pdf` — Media Processing, FFmpeg & yt-dlp Complete 10-Pack Masterbook, all 10 packs, 21 pp (FFmpeg core pipeline/containers/codecs; audio/loudness/ID3/cover art; video filters/filter_complex/GPU/HLS; yt-dlp core acquisition/formats; yt-dlp audio/playlists/chapters/tags; yt-dlp Python API/hooks; EXIF/ID3/Mutagen; subtitles/Whisper/waveforms; production pipelines/Media3/security; gallery/decoder/index)

Fit here: Pack 4 (bulk acquisition), Pack 5 (audio masters), Pack 6 (MCP-tool backend — asyncio.to_thread, SSRF guards, quiet + no_warnings for stdio purity), Pack 7 (tagging + GPS scrub on export), Pack 8 (spectrogram QA for incoming assets), Pack 9 (safe_transcode worker belongs in audio_studio_tools.py; path jail + atomic writes). Caveats: loudnorm true-peak is inconsistent inside the book (Pack 2 says -1.5 dBTP, Pack 10 says -1 dBTP); the vault's -16 LUFS target is a product choice (handbook gives -14 music / -16 podcast, no game-audio target); NVENC inert, AV1 unverified; the book's figures are unsourced ranges — guidance, not measurements.

Working notes (tuned to this repo): `~/workspace/research_notes/ffmpeg-master-handbook-notes.md` (1,343 lines) on Phoenix's side.

---

# Python API Complete 10-Pack Masterbook (Dec 2026)

Reference set handed over by Glenn, 4 Dec 2026. Keep in repo so any agent working the vault can read the same source.

- `python_api_complete_masterbook_0_i0le.pdf` — Python API Complete 10-Pack Masterbook, all 10 packs, 24 pp (Routes, Pydantic v2 & Async; Auth, Databases, Streaming & Background Jobs; Testing, uv/ruff, MCP Tools & Production Pitfalls; SSE Streaming, Backpressure, Heartbeats & WebSockets; Advanced Asyncio: TaskGroups, Semaphores & Offloading; Production Security: JWT, RBAC, Rate Limits & SSRF Defense; Background Jobs, Idempotency, Webhooks & Queues; Resilient httpx, Retries, Circuit Breakers & Ollama Bridges; Observability, structlog, Alembic & SHA-Pinned CI/CD; Architecture Gallery & Master Index). This is the 10-pack EXPANSION of the original 4-pack (Packs 1–3 reproduced verbatim; Packs 4–9 new; Pack 10 revised — all 4 blueprints rewritten).

Fit here: Pack 6 (loopback binds already right; auth does not exist on either surface), Pack 7 (forge jobs — SQLite WAL queue is the right pick; no Redis/Celery needed), Pack 9 (CI shape only — the vault's CI also uses requirements.txt), Pack 10 (blueprints B-adjacent + D stdlib half).

Corrections, verified in code: the vault stays OUT of Packs 4, 5, 8, 9 — zero asyncio/httpx/FastAPI/SSE/WebSocket hits in tools/ and studio_service/; fully sync stdlib. Its Ollama probe is urllib.request.urlopen with timeout=3 (correct shape for sync code). Its two HTTP surfaces are the REST forge API on 127.0.0.1:8787 and the MCP single-shot POST on --port 8790 — two ports, two protocols, do not conflate them. Pack 8 §8.3 ("Stdlib vs FastMCP" row) is the map: vault = stdlib single-shot JSON-RPC POST on --http --port 8790; TCS DAW = FastMCP over stdio; overlay = stdlib NDJSON-RPC. CORRECTION to the MCP book: FastMCP IS real in Glenn's repos — in TCS (mcp/daw_mcp_server.py, a genuine FastMCP server on main) — the MCP book's "both of Glenn's MCP servers are hand-rolled stdlib" covered vault + overlay only and missed the third surface.

Working notes (tuned to this repo): `~/workspace/research_notes/python-api-master-handbook-notes.md` (477 → 1,523 lines) on Phoenix's side.

---

# Git / GitHub Actions Complete 10-Pack Masterbook (Dec 2026)

Reference set handed over by Glenn, 4 Dec 2026. Keep in repo so any agent working the vault can read the same source.

- `git_github_actions_complete_masterbook_5_xshs.pdf` — Git / GitHub Actions Complete 10-Pack Masterbook, all 10 packs, 20 pp (Git Mastery, Branching, Undo/Rescue & gh CLI; Actions Workflows, Matrix & Caching; Security, OIDC, Releases & Reusable; Worktrees, Bisect & Clean Rebase; Supply-Chain & 40-Char SHA Pinning; Release Engineering & Attestations; Portability & Composite Actions; Rulesets, CODEOWNERS & PR Hygiene; .gitattributes, Hooks & Secret Purge; Gallery & Master Index). This is the 10-pack EXPANSION of the original 4-pack (Packs 1–3 reproduced verbatim — footers still read "Pack n of 4"; Packs 4–9 new; Pack 10 revised — 20-row superset decoder, all 13 original rows preserved + 7 new).

Fit here: Pack 6 (release.yml — a draft already exists at ~/workspace/your_files/godot4-asset-vault-release-workflow.yml — diff Pack 6 against it before applying), Pack 5 (SHA pinning), Pack 9 (CI shape — the vault's CI also uses requirements.txt), Pack 7 (composite shape only — the uv half is blocked until the pip → uv migration is decided).

Corrections: Pack 8 §2 names the token-scope limit IN THE BOOK ITSELF (first handbook to state it: standard fine-grained PATs without the workflows scope cannot push edits to .github/workflows/*.yml — agents draft workflow patches for human review and local push). Pack 8's draft-PR lifecycle command VIOLATES Glenn's Rule 11 (gh pr ready && gh pr merge --squash --delete-branch chains the branch delete after the merge — the && does not save it — ready → verify the merge commit on main → delete as a separate step). All three SHAs printed in Packs 5–7 are REAL (verified live via gh api). Template 2's hostile audit was run against current heads — headline items clean. Glenn's Rules 9–12 still need appending (the 10-pack absorbed only one — the token limit).

Working notes (tuned to this repo): `~/workspace/research_notes/git-cicd-master-handbook-notes.md` (595 → 1,320 lines) on Phoenix's side.

---

# Testing / QA Master Complete 10-Pack Masterbook (Dec 2026)

Reference set handed over by Glenn, 4 Dec 2026. Keep in repo so any agent working the vault can read the same source.

- `testing_qa_complete_masterbook_v1_2.pdf` — Testing / QA Master Complete 10-Pack Masterbook **(v1.2 Patched: Full QA-M14/QA-M15, 6 Dec 2026)**, 21 pp. Replaces the v1.1 file (removed from the branch).

Fit here: Pack 4 (adoption — zero PBT/mutation tooling anywhere; highest ROI: vault pack/unpack round-trip), Pack 8 (k6 + tracemalloc soak — zero hits today; Godot orphan-node soak), Pack 9 (flake triage + SHA CI). 227 tests OK, verifier PASS, MCP self-test PASSED; reconciliation COMPLETE.

Corrections: internal contradiction resolved in favor of Pack 9 (Pack 3 §4 CI starter is tag-pinned @v4 while Pack 9 §2 template is SHA-pinned — both Pack 9 pins VERIFIED real: checkout v4.2.2, upload-artifact v4.6.2 19 Mar 2025; first CI template in any handbook SHA-pinned as printed). Decoder is a strict superset — no regression. Pack 8's p95<150 ms is a template number, not a measured baseline; its k6 example port 8000 is a placeholder — the Perf notes' 8787 production-port warning still stands.

Working notes (tuned to this repo): `~/workspace/research_notes/qa-master-handbook-notes.md` (627 → 1,611 lines; v1.1 section added, 1,611 → 1,863 lines) on Phoenix's side.

## v1.1 (5 Dec 2026) — Patched (QA-M14 & QA-M15)

A full revised book at the same 21-page count (v1 was already 21 pp). The
whole diff is 43 lines with **one content change site**; everything else is
byte-identical including the decoder, index, and both CI templates.
"v1.1"/"Patched" appear nowhere in the body text — the revision is
identifiable only via metadata or the filename, so the PR is retitled.

- **QA-M14 callout, Pack 9 p.1 — NEW, gap FIXED.** Assert
  `ActivityScenario.recreate()` + `StateRestorationTester` survive rotation,
  dark-mode flips, process death via `SavedStateHandle`/`rememberSaveable`,
  zero duplicate collectors. All four APIs are real. Caveats: a callout, not
  a section — no example test body, no CI placement; sits on Pack 9 rather
  than Pack 3; the decoder gains no row for it.
- **QA-M15 callout, Pack 9 p.1 — NEW, gap FIXED.** Versioned table/JSON:
  `device_model`, `android_api`, `git_sha`, `cold_start_ms`, `peak_rss_mb`,
  pass/fail evidence. Caveats: no storage location, no example JSON, **no
  timestamp and no test/suite name** in the field list.
- **REGRESSIONS — dropped from the book, carried as workspace rules:**
  the "Quarantine Policy (Zero Broken Windows)" 24-hour SLA ("fix flakes
  within 24 hours or quarantine") appears nowhere in v1.1, and the
  "Test-Data Builders Over Giant Fixtures" (`make_user(role="admin")`)
  pattern was dropped entirely.
- **Still wrong, unchanged:** Pack 3 §4 YAML starter still pins
  `actions/checkout@v4` / `actions/upload-artifact@v4` (internal
  contradiction with Pack 9 §2 stands, resolved in favor of Pack 9 as
  before); `--cov-fail-under=80` still printed as a hard gate (ratchet rule
  stands).

**Delta track, not a full re-audit** — verify the QA-M14 shape against the
still-open rotation gap and the QA-M15 format against the still-open
device-result gap, and record the two dropped callouts as regressions to
carry as workspace rules.

## v1.2 (6 Dec 2026) — Patched (Full QA-M14/QA-M15)

A full revised book at the same 21-page count (v1 and v1.1 were already
21 pp). Exactly **ONE content change site**; everything else byte-identical.

- **C2 FIXED — the Pack 9 p.1 QA-M15 callout is revised.** The field list
  now names a concrete storage location (`docs/qa/device_results.json`) and
  adds the two missing fields: `timestamp_utc` and `suite_name`. A full JSON
  object is now printed as an example. The QA-M15 gap is now closed in-book
  in full, not thinly.
- **C4 PARTIALLY RESTORED** — the 24-hour quarantine SLA is back, but for
  flakes only ("fix within 24 hours or quarantine") — the broken-windows
  framing is not restored. Still carried as a workspace rule for the
  broader policy.
- **C5 STILL DROPPED** — "Test-Data Builders Over Giant Fixtures" remains
  absent entirely; still carried as standing practice.
- **C6/C7 STILL WRONG, unchanged** — Pack 3 §4 YAML starter still pins
  `actions/checkout@v4` / `actions/upload-artifact@v4`; `--cov-fail-under=80`
  still printed as a hard gate (ratchet rule stands).
- **C10 (new)** — the v1.2 title overstates: "Full QA-M14/QA-M15" implies
  full sections, but QA-M14 is still only a callout (no example test body,
  no CI placement, no decoder row) and the QA-M15 example is a single
  object, not a schema. Do not quote the title as the scope.

Decisions D15–D17 (new): D15 adopt the v1.2 `docs/qa/device_results.json`
format (with `timestamp_utc` + `suite_name`) as the vault's device-result
recording shape; D16 keep the 24-hour flake SLA as a workspace rule
(broader broken-windows policy unchanged); D17 delta track, not a full
re-audit.

**Delta track, not a full re-audit** — verify the revised QA-M15 callout
against the still-open device-result gap and confirm the C4 partial
restoration covers only flakes.

---

# Docker / DevOps Complete 10-Pack Masterbook (Dec 2026)

Reference set handed over by Glenn, 5 Dec 2026. Keep in repo so any agent working the vault can read the same source.

- `docker_devops_complete_masterbook_0_7kkb.pdf` — Docker / DevOps Complete 10-Pack Masterbook, all 10 packs, 21 pp (Core, Images & Dockerfiles; Compose, Network & GPU; Proxies, Hardening & Logs; BuildKit, Cache & Multi-Arch; Profiles, Watch & Secrets; WSL2, Disk Isolation & GPU; Local TLS, Tunnels & Ports; Backups, Migrations & Logs; Scanning, Pinning & CI; Gallery, Decoder & Index). This is the 10-pack EXPANSION of the original 4-pack (Packs 1–3 reproduced verbatim — footers still read "Pack n of 4"; Packs 4–9 new; Pack 10 revised — 23-row strict-superset decoder, all 13 original rows preserved + 10 new).

Fit here, medium: Pack 1 multi-stage for headless godot --headless export runs (spec-only today — zero Docker files in the vault), Pack 3 caps/log rotation in CI, Pack 9 CI shape (generate-assets.yml has zero Docker hits — a forge-image job would be new). Decisions D10 (spec a vault forge image — headless godot --headless multi-stage) is the live one here.

Corrections, verified: Pack 9's three SHAs are all REAL (checkout v4.2.2; setup-buildx-action v3.10.0; build-push-action v6.18.0). Pack 8's sqlite3 backup row is the shape for the vault's SQLite stores — never raw-tar a live SQLite WAL (use .backup / VACUUM INTO). The 4-pack's zero-GHA-content note still holds (Git/CI-CD book owns that).

Working notes (tuned to this repo): `~/workspace/research_notes/docker-devops-master-handbook-notes.md` (469 → 1,215 lines) on Phoenix's side.

---

# Local AI Complete 10-Pack Masterbook (Dec 2026)

Reference set handed over by Glenn, 5 Dec 2026. Keep in repo so any agent working the vault can read the same source.

- `local_ai_complete_masterbook_3_ib7k.pdf` — Local AI Complete 10-Pack Masterbook, all 10 packs, 24 pp. Packs 1–3 reproduced VERBATIM (same sections, numbers, examples; only visible change is a "KV Cache Preservation Rule" callout on Pack 3 p.1). All four 4-pack errors carried over unchanged: Ollama 11434 in the chooser, "nomic (384d)", "pin n_threads to your 4 performance cores", 3B "mobile sweet spot". Packs 4–9 NEW (2 pp each): 4 KV-Prefix Caching & Sessions; 5 Android NDK llama.cpp; 6 Structured Output & Speculative Decode; 7 Embeddings, VLMs & Rerankers; 8 Model Delivery & SHA-256; 9 Benchmarking & CI. Pack 10 revised gallery: 4 blueprints rewritten; 18-row strict-superset decoder — all 10 original rows preserved + 8 new, no regression.

Fit here: Pack 7 (Embeddings — the vault's Ollama probe is urllib.request.urlopen with timeout=3, correct shape for sync code; the vault stays out of Packs 4, 5, 8, 9 — zero asyncio/httpx/FastAPI/SSE/WebSocket hits in tools/ and studio_service/ — fully sync stdlib), Pack 8 (Model Delivery & SHA-256 — the shape for the vault's model downloads), Pack 10 Template 2 (hostile read-only audit).

Corrections: Pack 2 still shows 11434; 11450 wins (Pack 7 gets the port right). Pack 7's query/doc-prefix claim for EmbeddingGemma needs a model-card check (Ollama /api/embed takes no task parameter). Reranker + VLM are new capabilities with zero presence in any repo.

Decisions for Glenn: D10 llama-bench acceptance run on Moto G + Latitude (still unrun); D9 model swaps (qwen2.5:3b → qwen3.5:4b — hub + TCS, not the vault's probe).

Working notes (tuned to this repo): `~/workspace/research_notes/local-ai-master-handbook-notes.md` (580 → 1,509 lines) on Phoenix's side.

---

# Open-Source Licensing, Commercial Compliance & SBOM Governance — Complete 10-Pack Masterbook (Dec 2026)

Reference set handed over by Glenn, 5 Dec 2026. Keep in repo so any agent working the vault can read the same source.

- `oss_licensing_compliance_sbom_complete_masterbook_v1_1.pdf` — Open-Source Licensing, Compliance & SBOM — Complete 10-Pack Masterbook **(v1.1 Patched, 5 Dec 2026)**, 12 pp A4. Replaces the v1 file (removed from the branch).

Fit here — the vault is the MOST compliant repo in the program: `LICENSE` (MIT code & shaders / CC0 1.0 art) + `THIRD_PARTY_LICENSES.md` (CC0 packs, Poly Haven/ambientCG PBR materials with per-material source URLs). Pack 8 is this repo's model, not its fix — the repo to copy the THIRD_PARTY_LICENSES pattern from. Remaining gaps: zero SPDX headers in `tools/` + `studio_service/`, and no SBOM. Corrections: C2 — Pack 9's CI gate as printed violates Glenn's SHA-pin decision (`anchore/sbom-action@v0`, `aquasecurity/trivy-action@master`) and is a fragment (no `on:`, no checkout) — needs a SHA-pinned rewrite before it lands anywhere (workflow edits are token-blocked for this VM; draft-from-here, Glenn applies). C3 — Pack 9's `scanners: "license"` + `severity: "HIGH,CRITICAL"` combination is suspect (license findings carry no severity); verify before copying. C13 — zero license/SBOM CI gates in ANY repo; Pack 9 is greenfield everywhere. Decisions: D3 Pack 9 gate adoption order + SHA re-pinning; D10 SBOM-per-release (CycloneDX 1.7 + SHA256SUMS.txt) — which repos first.

Working notes (tuned to this repo): `~/workspace/research_notes/oss-licensing-compliance-sbom-master-handbook-notes.md` on Phoenix's side.

## v1.1 (5 Dec 2026) — Patched

Exactly 4 change sites, all in Packs 6 and 9; Packs 1–5, 7, 8, 10 are
text-identical (all 22 decoder rows, 4 prompts, 10 Golden Rules unchanged).
No new content beyond the corrections.

- **C1 FIXED** — Pack 6 table and dual-license callout now read GPLv3 (not
  AGPLv3) for JUCE/Tracktion. Minor wording loss: "and license keys" dropped
  from the tracking sentence — keep license-key tracking anyway (D7).
- **C2 PARTIALLY FIXED** — Pack 9's CI workflow now has `on:
  [pull_request, push]` and all three actions as `@<40-char-commit-sha>`
  placeholders with "(never @v4/@v0/@master!)" warnings. A placeholder is not
  a pin — the workflow still can't be copied verbatim; real SHAs must be
  resolved. Still missing: `name:`, `permissions:`, step names.
- **C5 PARTIALLY FIXED** — Pack 9's hard-block tier now reads "Fails PR
  (exempt own GPL-3.0 on GPLv3-by-design repos)" with an allowlist comment —
  but it's a parenthetical, not a worked policy (no allowlist snippet, no
  waiver-entry shape), and Pack 10's decoder row and Golden Rule 9 still read
  as unconditional "block GPL-*".
- **Still wrong:** C3 (`severity: "HIGH,CRITICAL"` retained verbatim next to
  `scanners: "license"`), C17 (Pack 8 Free+Pro muddled wording), C18 ("CISA
  2026" unsourced framing), C6/C19 (Pack 2 clean-room text unchanged — Atlas
  #16 caution still needs attaching). All other v1 findings stand as filed.

New decisions: D11 (lens must resolve real 40-char SHAs + add
`permissions:`/`name:` before the Pack 9 gate lands; never paste the
placeholders), D12 (Tagger carve-out mechanism must be designed and
reconciled with Pack 10's unconditional rows). **Delta track, not a full
re-audit** — the remaining open items (C3 severity, SHA placeholders,
carve-out mechanism) are narrow questions.

---

# MCP Servers, Local Tool Bridges & Multi-Agent Orchestration — Complete 10-Pack Masterbook (Dec 2026)

Reference set handed over by Glenn, 5 Dec 2026. Keep in repo so any agent working the vault can read the same source. This book OVERLAPS set #21 (MCP Servers & Agent Orchestration, 21 pp) heavily — it is the hardened 2026 revision of the same territory, not a replacement; read the overlap diff (§10 of the notes) before re-teaching anything.

- `mcp_tool_bridges_multiagent_complete_masterbook_3_5mtm.pdf` — MCP Servers, Local Tool Bridges & Multi-Agent Orchestration — Complete 10-Pack Masterbook, all 10 packs, 12 pp A4 (Pack 10 first, then Packs 1–9; real Title/Subject metadata, Author Gemini, no date/version; names the protocol version 2026-07-28). Packs: 1 MCP Transports (2026); 2 Tools, Resources & Schemas; 3 Localhost Security; 4 Studio REST/MCP Bridges; 5 Multi-Agent Orchestration; 6 Context & Compaction; 7 Timeouts & Process Groups; 8 Injection & Sandboxing; 9 Inspector & Contract CI; 10 Gallery, Decoder & Index (4 blueprints, 22-row decoder, 4 agent prompts, 10 Golden Rules).

Fit here — STRONGEST FIT of any repo: the vault runs a stdlib single-shot JSON-RPC POST MCP server (`--http`, port 8790) plus a REST forge API on 127.0.0.1:8787. Do NOT conflate the two ports: REST 8787 is keyed (`X-Vault-API-Key` or `Authorization: Bearer`), while MCP 8790 has no Origin/Host check and no auth at all (C2 — Pack 3's middleware is the fix shape, but it needs a `BaseHTTPRequestHandler` port, not the FastAPI snippet; the vault is hand-rolled stdlib, not FastMCP). Corrections: C3 — Pack 4's JS snippet names the WRONG auth header (`X-Bridge-Token`; the vault accepts `X-Vault-API-Key` or Bearer). C4 — the vault has 20 tools vs the book's 5–15 ceiling (TCS has 75). C9 — spec 2026-07-28 VERIFIED real; CVE-2025-66416 DNS rebinding, CVSS 8.1, fixed in SDK 1.23.0; the vault pins 2024-11-05. C10 — `start_new_session` + `os.killpg()` zombie-free subprocess pattern is new ground everywhere. C6 — the book's retry budget (3–5) contradicts Glenn's rule (2); Glenn's wins. The 22-row decoder is NOT a strict superset of set #21's 15-row decoder (5 rows dropped) — keep both. Decisions: D2 vault MCP 8790 guard; D3 bridge-client auth header; D4 tool consolidation (20 vs 5–15); D5 protocol version 2026-07-28 migration; D7 killpg adoption.

Working notes (tuned to this repo): `~/workspace/research_notes/mcp-tool-bridges-multiagent-master-handbook-notes.md` on Phoenix's side.

---

# Handbooks

## TypeScript MCP Servers, Zod Schemas & Local Tool Bridges — Complete 10-Pack Masterbook (set #57, Wave 4)

- **File:** `typescript_mcp_servers_zod_schemas_complete_masterbook.pdf` (1,293,541 bytes, 12 pp A4)
- **Notes:** `~/workspace/research_notes/typescript-mcp-servers-zod-schemas-master-handbook-notes.md` (537 lines)
- **Status:** draft PR — Glenn is sole merge authority.

### Fit: HIGH — port target

The vault's MCP endpoint on **8790 has no auth while REST 8787 is keyed**. Pack 3
(Origin/Host middleware + 403 test) is the fix shape for 8790.

**Correction — there is no TypeScript MCP server anywhere in the program.**
The vault's server is Python; the Pathfinder hub is Python FastAPI; the council
overlay's server is Python. This book is a **port target**, not a spec of existing
TS code: port Pack 3's middleware to the vault's Python server, or build a TS
server greenfield (decision D1: port-first over greenfield).

### Corrections that matter here

- **C6 (HIGH) — CVE-2026-111770 (CVSS 7.7).** `@modelcontextprotocol/server`
  2.0.0–2.2.0 reintroduced the exact cross-client leak Pack 1 warns about. Fixed
  in 2.3.0, which *refuses* sharing — the factory code change is mandatory.
  Pin server **≥2.3.0** (2.4.0 current).
- **C1 (HIGH) — Pack 3's Origin check has a prefix bypass.**
  `startsWith("http://127.0.0.1")` passes `http://127.0.0.1.evil.com`. Parse and
  compare the hostname exactly — never `startsWith`.
- **C2 (HIGH) — Pack 3's HTTP snippet omits `toNodeHandler`** from
  `@modelcontextprotocol/node`; `createMcpHandler` is not a `node:http` listener
  as printed.
- **C7 — the example header `X-API-Key` is wrong for the vault.** The vault
  accepts `X-Vault-API-Key` or `Authorization: Bearer`. Third printing of this
  error class across the MCP books — never paste MCP book auth headers
  unverified (D9).
- **C9 — the book never describes what 2026-07-28 changed on the wire**
  (no `initialize`, `server/discover` required, header mirroring, `ttlMs` /
  `cacheScope`); its decoder drops set #52's `Mcp-Method` / `Mcp-Name` row.
- First MCP book to encode Glenn's retry rule (**≤2**) instead of contradicting
  it (set #52 said 3–5) — adopt the ≤2 table program-wide (D8).

### Decoder

22 rows, **not** a superset of either earlier decoder (~13–15 genuinely new,
~12 of set #52's rows dropped). Keep all three decoders (#21, #52, #57).

### Decisions (D1–D10 in the notes)

Headline: D1 port-first over greenfield; D2 pin server ≥2.3.0 / zod ≥4.6;
D4 vault 8790 auth; D8 adopt the ≤2 retry table program-wide; D9 never paste
MCP book auth headers unverified; D10 keep all three decoders.

### Merge note

This branch creates `docs/handbooks/README.md` fresh (main has no
`docs/handbooks/` yet). Other unmerged handbook branches do the same, so the
READMEs will conflict at merge time in any order — pre-existing pattern,
merge-time resolution is Glenn's call.

## v1.1 (6 Dec 2026) — Patched

- **File:** `typescript_mcp_servers_zod_schemas_complete_masterbook_v1_1.pdf` (1,294,582 bytes, 12 pp A4)
- **Notes:** `~/workspace/research_notes/typescript-mcp-servers-zod-schemas-master-handbook-notes.md` (v1.1 delta section)

Exactly 4 content change sites; everything else byte-identical.

- **C6 FIXED** — the pin `@^2.4.0` is now printed and CVE-2026-111770 is
  named in-book; 2.4.0 verified still latest live 6 Dec 2026.
- **C1 FIXED** — Pack 3's Origin check is now an exact URL hostname parse
  with an exact-set Host check, and localhost is accepted.
- **C7 FIXED** — the example header is now env-overridable, defaulting to
  `X-Vault-API-Key` — the vault's real header.
- **C2 PARTIALLY FIXED, with NEW N1** — the `toNodeHandler` import is now
  present, but from the **WRONG package**: the book prints
  `@modelcontextprotocol/server`, and every source says
  `@modelcontextprotocol/node`. **Never paste the v1.1 import line.** The
  install line must add `@modelcontextprotocol/node` (D12).
- **C3/C4/C5/C8/C9 STILL WRONG** — the `ping` raw-shape inputSchema, the
  Pack 9 undefined-variable tests, the IPv6 middleware bug, the "35×"
  Zod-4.5 pin, and the undescribed 2026-07-28 wire changes all stand as
  filed in v1.0.

The v1.1 Pack 3 snippet is the direct fix shape for the vault's unauthenticated
8790 endpoint — **with the N1 import correction applied, not pasted from the
book**.

Decisions D11–D14 (new): D11 adopt the v1.1 Pack 3 middleware shape for 8790
with the N1 correction; D12 install `@modelcontextprotocol/node` alongside the
server package; D13 keep the CVE pin ≥2.4.0 and re-check it at build time;
D14 delta track, not a full re-audit.

---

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

---

# Generative Asset Forge: Image-Gen Pipelines, Deterministic Procedural Art & Audio QA — Complete 10-Pack Masterbook (Dec 2026)

Reference set built 6 Dec 2026 to close the vault→Drive brain gaps (G-1–G-13) found in the reverse audit — the vault's own image chain, procedural generation, and audio QA, which no earlier book covered. Keep in repo so any agent working the vault can read the same source.

- `generative_asset_forge_complete_masterbook.pdf` — Generative Asset Forge Complete 10-Pack Masterbook, all 10 packs, 12 pp A4 (Image-Gen Backend Ladder & Auto-Detection; ComfyUI, Cloud Image APIs, Diffusers & Clamping; Image-API SSRF Hardening & SDXL Weight Licensing; Deterministic Procedural Art & SHA-256 Seed Derivation; Fast Packaging STORED-Media ZIPs & PNG Tuning; Zero-SciPy ITU-R BS.1770-4 Loudness in Pure NumPy; Audio Content-QA CI Gates & Mastering Ceilings; Two-Process Determinism & ZIP Round-Trip Testing; Hardened Local Services, Store Bundles & Leak-Scan CI; Visual Capstone, Architecture Gallery & Prompt-Builder)

Fit here — STRONGEST FIT of any repo, this book IS the vault: Pack 1–2 the image chain (ComfyUI → API → Diffusers → Procedural precedence, probes, `sd_xl_base_1.0` / `gpt-image-1` / `sdxl-turbo` defaults, clamping); Pack 3 SSRF hardening (not-`is_global` CGNAT check, every-DNS check, TOCTOU) + SDXL licensing (Open RAIL++-M vs Stability AI Community License, free commercial use only under $1M/yr); Pack 4–5 deterministic procedural art (SHA-256[:4] seeds, stage offsets +0/+100/+200/+300) + STORED-media ZIPs (−91.5% wall time, +0.55% size) and PNG tuning; Pack 6 pure-NumPy BS.1770-4 (zero-SciPy K-weighting biquads, +0.06 LU vs ffmpeg loudnorm); Pack 7 audio content-QA gates; Pack 8 two-process determinism + ZIP round-trip testing (the Q5/Q2 test recipes); Pack 9 hardened local services (stdlib headers, ephemeral-port tests, token mint, listing ≠ AAB). Caveats: the book was built from the vault's code and the gap audit — its snippets describe the vault, they are not independent corroboration of it; the SDXL license rows state the G-3 bound but do not settle D16 (accept vs restrict).

Working notes (tuned to this repo): none yet — the gap mapping is the vault→Drive brain-gap audit at `~/workspace/your_files/godot4-asset-vault-drive-brain-gap-audit-2026-12-06.md` (G-1–G-13) and the G-1/G-2/G-3 drafts at `~/workspace/your_files/godot4-asset-vault-drive-brain-additions-g1-g3-2026-12-06.md`.
