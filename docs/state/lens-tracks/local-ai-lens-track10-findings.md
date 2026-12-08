# Track 10 — Local AI 10-pack handbook lens (SEPARATE FINDINGS FILE)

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
(`godot4-asset-vault-perf-mcp-lens-audit-2026-12-04.md`, 1,119 lines, read
in full) was NOT duplicated: where this lens strengthens an existing
R/T/W/A/G/Q/K plan it is recorded as an AMENDMENT, not a new finding.

**This file is Track 10's complete section.** It is written to a separate
file because Track 9 (Docker/DevOps lens) is concurrently appending to the
consolidated report. The parent folds this section in after Track 9 lands.

## Verdict contribution

**0 BLOCKER, 0 MAJOR, 2 MINOR.** Light fit, as briefed — but real: the
vault's two LLM JSON paths enforce "valid JSON" only, never a schema
(Pack 6's direct upgrade, named in the notes themselves), and its one
model download — Diffusers weights, multi-GB — has no revision pin and no
SHA-256 gate (Pack 8's exact shape). Both gaps are bounded by real
mitigations already in code (strict post-parse + deterministic fallback;
procedural fallback on any backend failure), hence MINOR, not MAJOR.

**Proposed header-count updates** (consolidated report, currently
0 BLOCKER / 12 MAJOR / 34 MINOR after Track 8; Track 9's contribution is
concurrent — apply additively):

- BLOCKER: 0 (unchanged)
- MAJOR: 12 (unchanged)
- MINOR: 34 → **36** (+2: l1, l2)
- Plans: 50 → **52** (+2: L1, L2)
- Decisions: 12 (unchanged — the book's D9/D10 are cross-repo; see below)

**Proposed build-order position:** L-plans go after Q8, before G6/R30
(decision only). Suggested sequence inside the queue:

```
… → A1 → A2 → G3 → G1 → G2 → Q6 → Q2 → Q5 → G5 → Q4 → G4 → Q1 → Q3 → Q7 → Q8
  → L1 → L2 → G6 → R30
```

L1 and L2 are independent of the chain and of each other (L1 first: it
touches the LLM paths the forge uses on every run; L2 is a config pin).
G6 stays last. The R23 amendment rides with its host plan.

**Eight-way cross-PR flag (D8 update):** PR #55 verified live via `gh api`
— draft, open, head `docs/handbooks-local-ai-10pack-2026-12-04`,
adds `docs/handbooks/README.md` (13 lines — note: 13, not 11 like
#51–#54) + `local_ai_complete_masterbook_3_ib7k.pdf`. EIGHT handbook PRs
now collide on `docs/handbooks/README.md` (it does not exist on main, so
only the first-merged applies cleanly). Suggested order, chronological:
**#48 → #49 → #50 → #51 → #52 → #53 → #54 → #55.**

## Findings

### l1 — MINOR — No sampler-enforced JSON schema on either LLM JSON path; both enforce "valid JSON" only, then rely on post-parse validation (Pack 6 §6.1)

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

### l2 — MINOR — Diffusers model download has no revision pin and no SHA-256 gate; weights are trust-on-first-use (Pack 8 §8.1)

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

## L-plans (draft plans only — build decision is Glenn's)

### L1 — Enforce JSON schemas at the sampler on both LLM JSON paths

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

### L2 — Pin the Diffusers model revision + record the weight digest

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

## Amendments to existing plans (not new findings)

- **R23 (golden tool-selection eval, m5/m5c) — Pack 6 schema-contract
  shape.** Track 8's amendment gives R23 its golden-set shape
  (`tests/golden/forge_plan_cases.jsonl`, deterministic mock LLM, never
  live Ollama). Add one line: the eval fixture should assert
  schema-conformant LLM outputs — the L1 schemas are the expected-shape
  assertions for the plan/palette/cue JSON the mock LLM returns, so a
  mock that emits valid-JSON-wrong-shape fails the eval the same way a
  live model would fall back. The schema-contract test half of Pack 9
  §9.2 lands here, not as a separate plan.

## Handbook corrections (verified against the notes and live)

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

## Verified clean (checked, not assumed — do not re-open)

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

## N/A / out of scope (stated explicitly)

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

## Cross-repo notes (NOT vault decisions — do NOT add to the report's Decisions list)

The book's §12 decisions are numbered D1–D11 in the BOOK's own scheme.
The report's D9 and D10 are already taken (Windows `--onedir`, Track 5;
pip → uv, Track 6), and the latest report decision is D12. The book's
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

## Track note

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
