# MCP Tool Bridges / Multiagent lens — Track 12 findings

**Baseline:** main `aacdbe0` (`aacdbe07e022e420740ccb327fcbd3191377cadd`), same head as Tracks 1–10. **Date:** 5 Dec 2026. **Scope:** MCP Tool Bridges / Multiagent masterbook notes (605 lines, written from scratch; source `mcp_tool_bridges_multiagent_complete_masterbook_3_5mtm.pdf`, no date/version/metadata stated in the notes). Fit is STRONGEST of the two Batch C books — the book's headline pack (Pack 3, bridge hardening) names the vault's MCP `--http` endpoint directly. Packs 1–2 are context, Packs 3–4 are the vault fit, Packs 5–9 are mostly hub/TCS/council-side with vault amendments. The book itself lives in this repo as draft PR #57 — out of scope, untouched; its file list is verified below.

**Track 12 contribution: 0 BLOCKER, 1 MAJOR, 2 MINOR (b1, b2, b3)** + 3 B-plans + 6 amendments to existing R/G/D plans + 2 new decisions (labeled Track 12 — see numbering warning) + 12 handbook corrections. All three findings are new; nothing here duplicates M1/R3, M3/R7, M6/R13, M7/R12, m1/R4, m4/R24, m17/R22, A1, or the R29 job-registry work. No file was modified, no branch checked out, no PR opened, no merge. Repo verified clean at `aacdbe0` before and after all reads. (Note: two MEMORY.md watcher diffs arrived mid-track — other chats' LexiForge work, unrelated to this track; no action taken.)

**Numbering warning:** the book's decisions D2/D3/D4/D5/D7 are the BOOK's own numbering, NOT the report's — D2, D3, D4, D5, and D7 are all already taken in the consolidated report, whose latest decision is D13. This track's new vault decisions are labeled **"D14 (Track 12, first)"** and **"D15 (Track 12, second)"** below, and the parent MUST renumber if Track 11 (OSS Licensing/SBOM, running concurrently) already took D14. Do not write a bare "D14" into the report from this file.

**Ports, stated once so nothing conflates them:** REST is **8787**, keyed (`X-Vault-API-Key` / `Authorization: Bearer`, `studio_service/vault_rest_api.py:57-72`); MCP `--http` is **8790**, unauthenticated, no Origin/Host check (`tools/audio_studio_mcp_server.py:118-140`, `:307-308`). Two ports, two protocols, two auth postures. Every finding below names which one it is about.

---

## MAJOR findings (1)

### b1 — MCP `--http` (8790) has no Origin/Host validation: DNS-rebinding pivot to all 20 forge tools (Pack 3 §3.3)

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

## MINOR findings (2)

### b2 — No process-group reaping (`killpg`) on any subprocess site; every child inherits the full environment (Pack 3 §3.2, Pack 8 §8.1)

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

### b3 — No `tools/list` schema snapshot or golden transcript replay (Pack 9 §9.1)

Pack 9's contract CI is a `tools/list` snapshot test plus golden transcript replay. The vault has the count half and nothing else: `tools/audio_studio_mcp_server.py:144` pins `EXPECTED_TOOL_COUNT = 20  # Pinned deliberately (M25)`, and the self-test asserts the protocol version and six canned calls (`:185-190`, `:201-202`) — but nothing asserts the 20 tool *names, descriptions, or input schemas*. A rename, a dropped field, or a description drift in any tool ships silently to every client; the count pin cannot see it. (Tool count itself re-verified: `len(TOOLS) == 20` by import at `aacdbe0`; the entries are not plain dicts, so the count — not the names — is what the import asserted.)

This is distinct from R23 (golden tool-*selection* eval: prompts → expected tool) — B3 is schema *stability* (the tool surface itself) plus replay of recorded request/response pairs. It is also the vault half of the book's decoder row 8 ("Tool name/schema changes silently → snapshot test, lockfile"). The 15-row decoder (set #21) has no snapshot row — this rule exists only in the 22-row table. → **B3**

---

## Amendments to existing plans (no new findings)

**Amendment to R7 (M3, MCP `--http` auth + bind guard) — per-session random token + compose with B1.** Pack 3's token shape is a *per-session random token* (from a 0600 file or env var), not only a static configured key. R7 gains: when `VAULT_API_KEY` is unset, the `--http` server mints a random per-session token at startup (printed once to stderr, optionally written to a 0600 file) so `--http` is never unauthenticated by default. Composition note (records the B1/R7 relationship): with the key/token set, B1's Origin/Host gate is defense-in-depth; without it, B1 is the primary control — which is why B1 may land before R7 if R7's token design stalls. No change to R7's bind-warning half. Also: if the vault ever adopts FastMCP (D4/R30a), the `mcp` pin must be ≥ 1.23.0 — the version that fixes CVE-2025-66416's DNS-rebinding default.

**Amendment to R13 (M6, stdio worker threads) — per-call deadline + killpg helper.** Pack 7's timeout rule is that the server-side execution timeout is slightly *shorter* than the client's, so a hung tool never holds a worker forever. R13's worker dispatch gains a per-call deadline (shorter than the client's timeout) on top of the per-backend timeouts that already exist (Ollama 180 s, TTS/pack 120 s, TCS stdio 45 s). And any subprocess a worker spawns goes through B2's helper (process-group kill on deadline expiry), not a bare `subprocess.run`.

**Amendment to R29 (M2, async jobs) — job worker uses the B2 helper; audit-trail shape already covered.** The Pack 6 audit-trail rule (`request_id` + `idempotency_key` on every mutating call) is already in R29's scope — no change, recorded here so nobody re-files it. New line: the R29 job worker spawns forge subprocesses through B2's helper, so a timed-out job kills the whole process group, not just the direct child. (Track 4's RenderTask-shape amendment — progress as a 0..1 float, cancellable, `job_id`-addressable — stands unchanged.)

**Amendment to R24 (m4, response-size discipline) — adopt the Pack 6 pagination shape.** Pack 6's cap is ≤ 50 rows + `total_matches` with a cursor. R24's summary for `forge_full_package` gains that shape as the pagination contract for list-like outputs: when `include_artifacts` is on, the artifacts array carries `total_matches` and a `next_offset` cursor instead of (or in addition to) the raw array. Optional refinement, not a new acceptance line — R24's summary + opt-in-full-array fix stands.

**Amendment to G3 (G3, `CONTRIBUTING.md`) — record Pack 5 + Pack 6 operating rules.** Pack 5's "1 Git Job per Clone" (one worktree per task, no shared-clone parallel builds) and Pack 6's disk-handoff rule (self-contained prompts, no live-memory handoffs) are already the operating model in this program — G3's `CONTRIBUTING.md` should record them as written rules alongside the merge loop, token-scope rule, 2,000-minute cap, and worktree discipline already scoped there.

**Amendment to D4 (FastMCP migration — defer) — protocol-version evidence.** Spec 2026-07-28 verified real (see C-B3). Any future migration negotiates **2026-07-28**, not 2024-11-05; the vault's current `PROTOCOL_VERSION = "2024-11-05"` (`tools/audio_studio_mcp_server.py:31`) stays a deliberate compatibility pin, not a stale default. Recommendation unchanged: defer.

---

## MCP-bridges-lens PR plans (draft plans only)

**B1 — Origin/Host 403 gate for the MCP `--http` endpoint (b1). After R7 (may land first if R7 stalls).** Branch `fix/mcp-http-origin-host-gate`. Scope: in `ForgeHTTPHandler` (`tools/audio_studio_mcp_server.py:100-140`), validate the `Origin` header on `do_POST /mcp` (reject a non-empty Origin whose host is not the server's own host) and the `Host` header (reject values that are not `localhost` / `127.0.0.1` / `[::1]` / the configured `--host`); return a 403 JSON-RPC error on mismatch; allow requests with no `Origin` (non-browser clients — curl, the MCP self-test, Python clients — send none). Apply the same Host check to `do_GET /tools`. Document the correct auth header in the handler docstring or `FORGE_MCP.md` — `X-Vault-API-Key` or `Authorization: Bearer` (the book's `X-Bridge-Token` is invented; see C-B1). Do NOT copy the book's Pack 3 middleware verbatim — its IPv6 parse is broken (see C-B7). Files: `tools/audio_studio_mcp_server.py`, tests (new `tests/test_mcp_http_rebinding.py`). Acceptance: a POST to `/mcp` with `Origin: https://evil.example` returns 403 and no tool runs; a POST with `Host: evil.example` returns 403; a POST with no Origin and no key (default config) still works; the existing `--self-test` still passes; 227 tests pass. **Sequencing note:** after R7 (same endpoint; B1's 403 test runs against the R7-shaped handler) — but buildable standalone, and may land first if R7's token design stalls, since B1 protects exactly the no-key configuration R7 leaves open. Must land before R30b (Streamable HTTP) — a Streamable endpoint without an Origin gate repeats CVE-2025-66416 in the new transport.

**B2 — Shared subprocess helper: process-group reaping + scrubbed env (b2). Before R29.** Branch `feat/subprocess-group-reaping-helper`. Scope: one helper — e.g. `run_child(argv, timeout, cwd, env=None)` in `studio_service/` — that starts the child in its own process group (`start_new_session=True`), kills the whole group on timeout (`os.killpg`), waits, and passes a minimal env (PATH + `SystemRoot`/`SystemDrive` on Windows + explicitly passed keys; never `VAULT_API_KEY` or Ollama/image-API keys unless the child needs them). Adopt at all five production sites (`tts_synthesize` ×2, `pack_cues`, `_json_rpc_stdio`, `run_cmd`, `verify_assets` git call) and at the REST smoke test's `Popen` (terminate → killpg + wait). `run_cmd` gains a timeout (default 120 s) — it has none today. Files: new helper module, `tools/audio_studio_tools.py`, `studio_service/tcs_audio_bridge.py`, `tools/sync_external_vault.py`, `tools/verify_assets.py`, `tests/test_rest_auth_bind.py`, tests (new `tests/test_subprocess_helper.py`). Acceptance: a child that spawns a grandchild and sleeps past the timeout leaves zero processes (ps check in the test); `tts`/`pack_cues` happy paths unchanged; `run_cmd`'s timeout does not break sync; 227 tests pass. **Sequencing note:** before R29 (R29's job worker uses the helper); otherwise independent — the helper is standalone and can land any time.

**B3 — `tools/list` schema snapshot + golden transcript replay (b3). With Q4; after R5.** Branch `test/mcp-tools-list-snapshot`. Scope: a snapshot test asserting the exact 20 tool names + their `inputSchema` JSON, against a checked-in golden file `tests/golden/mcp_tools_list.json` (regenerated only by an explicit `--update-snapshots` flag, never auto-updated in CI); plus golden transcript replay fixtures — recorded `tools/call` request/response pairs for the six self-test calls (initialize, ping, tools/list, forge_status, tcs_probe, no_such_tool) in `tests/golden/mcp_transcripts.jsonl`, replayed against `handle_message` with byte-stable expected outputs. Files: new `tests/test_mcp_tools_snapshot.py`, `tests/golden/mcp_tools_list.json`, `tests/golden/mcp_transcripts.jsonl`. Acceptance: renaming a tool or changing a schema field fails the snapshot test; replaying the six transcripts against `handle_message` produces the recorded responses; `EXPECTED_TOOL_COUNT = 20` stays as the count pin (the snapshot is the schema pin). **Sequencing note:** with Q4 (golden fixtures live in `tests/golden/`); after R5 (rides the stdio test file R5 creates).

---

## Handbook corrections verified (MCP Tool Bridges book, vault-relevant)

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

## N/A / out of scope (stated explicitly)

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

## Book decisions — vault disposition

The book's decisions D1–D10 (book numbering) map to the vault as follows:

- **Book D1 (hub DNS-rebinding gate):** hub-side, not vault. Cross-repo note only.
- **Book D2 (vault MCP 8790 guard) → new vault decision D14 (Track 12, first).** Add the Origin/Host 403 gate (+ optional token per R7), or keep unauthenticated localhost-only and document the risk? Gates B1. Recommendation: add the gate — cheap, testable, closes the CVE-2025-66416 class; the token question rides with R7.
- **Book D3 (bridge-client auth header):** correction, not a decision — no bridge client or template exists in the vault to change; B1's docs note records the correct header (`X-Vault-API-Key` / `Authorization: Bearer`). See C-B1.
- **Book D4 (consolidate MCP tools toward 5–15):** correction, not a vault decision — the vault keeps its 20 cohesive tools (C-B4); the live consolidation question is TCS's 75, TCS-side.
- **Book D5 (protocol version on migration):** amendment to D4, not a new decision — negotiate 2026-07-28 on any future migration; keep 2024-11-05 until then. See C-B3.
- **Book D6 (SDK v2 pin):** TCS-side, not vault (no `mcp` dependency here).
- **Book D7 (adopt killpg helper) → new vault decision D15 (Track 12, second).** Build B2 now (helper + adopt at the five production subprocess sites + smoke test), or fold the helper into R29's worker only? Recommendation: build B2 now — small, testable, prevents the class everywhere including the TCS stdio child, and R29's worker then just uses it.
- **Book D8 (council-pilot worktree rules):** hub-side; the vault half is the G3 amendment (record the rule in `CONTRIBUTING.md`).
- **Book D9 (hub stage.js):** hub-side, not vault.
- **Book D10 (retry budget):** correction, not a decision — Glenn's 2 wins over the book's 3–5, and there is no retry code in the vault to apply it to (C-B5).

---

## Verdict contribution, header-count updates, build-order position

**Track 12 verdict contribution: 0 BLOCKER, 1 MAJOR, 2 MINOR** (b1 MAJOR; b2, b3 MINOR). Light-but-real fit: the book's headline pack names the vault's unauthenticated MCP endpoint directly, and b1 is the one finding in this batch that closes a named-CVE attack class by hand.

**Proposed header-count updates (for the parent to apply at fold time, on top of Track 11's numbers — do NOT apply Track 11's counts from this file):** verdict **0 BLOCKER, 13 MAJOR, 40 MINOR** (was 12 MAJOR, 38 MINOR before Track 12; +1 MAJOR, +2 MINOR from this track). Plans **58 + Track 11's S-plans** (was 55; +3 B-plans from this track). Decisions **D1–D13 + D14 (Track 12, first) + D15 (Track 12, second)** — parent renumbers if Track 11 already took D14.

**Proposed build-order position:** **B1 immediately after R7** (same endpoint; B1 may land first if R7's token design stalls, and must land before R30b/Streamable HTTP). **B2 before R29** (R29's job worker uses the helper; otherwise standalone, any time). **B3 with Q4** (golden fixtures live in `tests/golden/`; after R5, whose stdio test file it rides). Suggested order fragment: … R7 → **B1** → **B2** → … → R29 … → Q4 + **B3** … (full order otherwise unchanged).

---

## Cross-PR flag: TEN handbook PRs collide on `docs/handbooks/README.md`

Verified live via `gh` (5 Dec 2026): PR **#57** (draft, open, head `docs/handbooks-mcp-tool-bridges-multiagent-10pack-2026-12-04`) adds `docs/handbooks/README.md` (9 lines) + `mcp_tool_bridges_multiagent_complete_masterbook_3_5mtm.pdf`. Ten open handbook PRs now collide on that file: **#48** (Performance Profiling), **#49** (MCP Servers), **#50** (Media/FFmpeg/yt-dlp), **#51** (Python API), **#52** (Git/CI-CD), **#53** (Testing/QA), **#54** (Docker/DevOps), **#55** (Local AI), **#56** (OSS Licensing/SBOM), **#57** (MCP Tool Bridges/Multiagent). `docs/handbooks/` does not exist on main at all, so each PR independently creates the file — **only the first-merged applies cleanly; the other nine need rebases.** Suggested order: **#48 → #49 → #50 → #51 → #52 → #53 → #54 → #55 → #56 → #57** (chronological). All ten are docs-only drafts, open, awaiting Glenn's merge.

---

## Track note

- Bridges track: 0 BLOCKER, 1 MAJOR, 2 MINOR new (b1 Origin/Host gate, b2 killpg helper, b3 tools/list snapshot) + 3 draft B-plans (B1, B2, B3) + 6 amendments (R7 per-session token, R13 per-call deadline + killpg, R29 worker uses B2 helper, R24 pagination shape, G3 operating rules, D4 protocol-version evidence) + 2 new decisions (D14 Track 12 first, D15 Track 12 second — parent renumbers against Track 11) + 12 handbook corrections (C-B1–C-B12) + 1 decoder-diff correction (C-B6: the notes' 10/5/1/12 is wrong; real diff is 3 carried, 1 changed, 11 dropped, 18 new). Head verified `aacdbe07e022e420740ccb327fcbd3191377cadd`, tree clean before and after all reads; nothing was run that writes into the repo tree. (The `PYTHONPATH=tools python3 -c "from audio_studio_mcp_server import TOOLS"` import used to verify the 20-tool count reads the module only; no repo file was written.)
