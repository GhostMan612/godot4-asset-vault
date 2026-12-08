# godot4-asset-vault — Local-model reconciliation spec (2026-12-06)

> **THIS FILE SUPERSEDES** `godot4-asset-vault-local-model-specs-2026-12-04.md`
> (482 lines, written against main `d6babf1`, 22 PRs merged). That file's S1–S3
> legs are carried forward here in updated form (§4, §5, §6) with the
> post-`d6babf1` state folded in; do not work from the 4 Dec file. Where the
> two disagree, this file wins. The 4 Dec file is retained as history only.

Repo: **GhostMan612/godot4-asset-vault**. Self-contained work orders for a
model running on Glenn's laptop (or any machine with Godot + the live
services). No access to the coordinator chat is assumed: every item names
exact files, quotes the current code where it matters, states what to
change/build, and gives acceptance criteria + verification commands.

Labels used throughout: **VERIFIED** (checked against the repo, a draft
file, or a live `gh` call during this spec write), **ASSUMED** (taken from
the run record supplied to this spec; not re-checked here), **UNTESTED**
(not runnable from the build VM — needs the laptop, a device, or a live
service), **UNVERIFIED** (a gap this spec could not close — see §12).

Standing rules (do not violate while doing this spec):

- Ollama is always port **11450**, never 11434.
- Glenn is the only merge authority. Open PRs as drafts; never merge.
  Standing merge rule (6 Dec 2026): merge only after CI is verified green
  on the PR head AND the PR is MERGEABLE/CLEAN; mark drafts ready first;
  squash-merge; prune the branch only after confirming the merge, as a
  separate step — never chain a branch delete after a merge.
- Never touch the branch `docs/wo-001-onboard-forge` (the WO-001 spec).
- Never push `.github/workflows/*` (or `.github/actions/*`) from a token
  without workflow scope; the VM token 404s on tree creation for those
  paths. Workflow/action files are delivered as drafts under
  `~/workspace/your_files/` and applied by Glenn via browser (§7).
- After pushing a branch, read the PR diff back and check no blob is the
  empty blob (`e69de29bb2d1d6434b8b29ae775ad8c2e48c5391`).
- QA results format (Glenn, QA D15, 6 Dec 2026): one JSON file per run at
  `docs/qa/runs/<date>_<sha>.json`; status `pass | fail | flaky |
  quarantined`. This supersedes the audit Track 19 convention
  (`docs/qa/device_results/<timestamp>_<suite>.json`).

Sources of record for this spec:

- Consolidated audit report (authority for every plan and decision):
  `~/workspace/your_files/godot4-asset-vault-perf-mcp-lens-audit-2026-12-04.md`
  (2,733 lines; verdict NOT RECONCILED — 0 BLOCKER, 16 MAJOR, 50 MINOR;
  68 implementation-PR plans R1–R29 + T1–T2 + W1–W3 + A1–A2 + G1–G6 +
  Q1–Q8 + K1–K3 + L1–L2 + S1–S6 + B1–B3 + PF1–PF4 + decision-grade R30;
  decisions D1–D24). Baseline main `aacdbe0`.
- Superseded spec: `~/workspace/your_files/godot4-asset-vault-local-model-specs-2026-12-04.md`
  (source of the S1/S2/S3 leg text carried into §4–§6).
- Draft files under `~/workspace/your_files/` (§7, §8): forge-check v2,
  generate-assets v2, release.yml, benchmark workflow, setup composite
  action (G6), workflow timeouts doc (K1), `Dockerfile.forge` +
  `.dockerignore.forge` (K2), Godot headless gate workflow (PF3).

## 0. Status as of 6 Dec 2026, 23:29 CST (VERIFIED)

- Main: **`631cb84`** — `chore(license): canonical MIT text + pyproject
  license field (S4) (#106)`. Verified in the local clone
  (`git log --oneline -1`) and against the run record. Baseline at the
  start of this run: `aacdbe0` (4 Dec 2026 audit baseline).
- Suite: **555 tests, all green** on main `631cb84` (ASSUMED — per the run
  record; this spec writer did not re-run the suite). Baseline at audit
  time: 227 tests. Delta: +328 tests across the run.
- G1 branch protection: ruleset **`28899774` (`main-branch-protection`)**
  is **active** (VERIFIED via `gh api
  repos/GhostMan612/godot4-asset-vault/rulesets`, 6 Dec 2026 23:31 CST).
  It blocks force-push + deletion and requires PR-head checks. It does
  NOT require branches to be up to date and does NOT require main green
  (main CI stays informational per Glenn's 4 Dec call).
- Live workflow state (VERIFIED in the clone, 6 Dec 2026): the only live
  workflow is `.github/workflows/generate-assets.yml`, still tag-pinned
  (`actions/checkout@v4`, `actions/setup-python@v5`), still Python 3.11,
  still `pip install pillow` unpinned. The v2 draft is unapplied (§7.2).
  No `.github/actions/` directory exists — the G6 composite action is
  not applied (§7.6).
- `docs/testing.md` (Q8 runbook) exists on main (VERIFIED).
  `docs/qa/runs/` contains `2026-12-06_bbb738f.json` and
  `2026-12-07_696d21d.json` (VERIFIED) — the QA D15 one-file-per-run
  shape is already in use by the R2 harness.
- `tests/golden/asset_budgets/` exists on main (VERIFIED) with
  `manifest.json`, `over_budget_texture.png` (+ `.import`),
  `vram_mode_violation.png` (+ `.import`), `over_threshold_bgm.wav`,
  `within_budget_texture.png` (+ `.import`) — the Q4 budget fixtures
  PF1's plan text calls for are already in the tree.
- Handbook merges #48–#60 and #103: **all 14 still open, all DRAFT**,
  as of 6 Dec 2026 23:29 CST (VERIFIED via `gh pr list --state open`).
  They are being merged by a SEPARATE worker in parallel; this spec
  assumes nothing about their outcome. Full list in §11. Every one of
  #48–#59 collides on `docs/handbooks/README.md` (audit cross-PR flag);
  only the first-merged applies cleanly — see §11.
- Audit verdict: **NOT RECONCILED** (0 BLOCKER, 16 MAJOR, 50 MINOR at
  audit time). This run closed the buildable code half; everything in
  this spec is what remains: decision-gated plans, Godot/live-service
  legs, browser-applied drafts, and Docker. Nothing in this spec is
  authorized as a merge — Glenn is sole merge authority.

## 1. What was merged in this run

46 implementation PRs per the run record; **45 rows are listed below
from the verified merge SHAs supplied to this spec** (#61–#102 is 42
PRs, #104–#106 is 3). The count does not reconcile: one PR number is
unaccounted for in the supplied list (UNVERIFIED — see §12). #103 is a
handbook PR, outside this run's build list, still open (draft). All
merges squash, branches pruned per the standing rule. The "Plan" column
is filled only where the run record or a draft-file header verifies the
mapping; a blank means the plan→PR mapping was not re-verified for this
spec — check the PR body before citing it.

| PR | Merge SHA | Plan (only where verified) |
|----|-----------|----------------------------|
| #61 | `bbb738f` | |
| #62 | `a8f85e6` | |
| #63 | `23e289c` | |
| #64 | `795e124` | |
| #65 | `cd054c0` | |
| #66 | `a462cda` | |
| #67 | `d754db4` | |
| #68 | `fea3e74` | |
| #69 | `a5b0f6e` | |
| #70 | `f825982` | |
| #71 | `1d52987` | |
| #72 | `fccaf9f` | |
| #73 | `e32e8cc` | |
| #74 | `cf6f43e` | |
| #75 | `ad440ab` | |
| #76 | `7f3815d` | |
| #77 | `ddeebb3` | |
| #78 | `e60b64e` | |
| #79 | `c5790f6` | |
| #80 | `b62b751` | |
| #81 | `2b6891b` | |
| #82 | `6356dda` | |
| #83 | `81aa3c2` | |
| #84 | `64be5de` | |
| #85 | `c96690f` | |
| #86 | `0ed093e` | |
| #87 | `811ed1b` | W1 — forge emits `SHA256SUMS.txt` + version (verified: release draft header, "forge-emitted since W1 merged, PR #87") |
| #88 | `87e649f` | |
| #89 | `1fad8a6` | |
| #90 | `ef5c8f5` | W3 fix — repaired the 3 tests W3 broke (see §10) |
| #91 | `30f614d` | |
| #92 | `90ed377` | |
| #93 | `0da8308` | |
| #94 | `93c1ed0` | |
| #95 | `a719ee3` | |
| #96 | `607d430` | |
| #97 | `3090ee3` | |
| #98 | `c4592b0` | G5 self-clean follow-up (leak-scan gate follow-up) |
| #99 | `088ec7b` | |
| #100 | `3184783` | |
| #101 | `d138651` | Q8 non-shuffle half — `docs/testing.md` runbook (shuffle half gated on D12, §3.7) |
| #102 | `01a11d1` | |
| #104 | `38406f4` | L2 — Diffusers model revision pin + weight digest |
| #105 | `039b7a9` | S5 — Audio Cues UNKNOWN rows corrected + vendored google/fonts Apache-2.0 LICENSE + manifest-generator guard |
| #106 | `631cb84` | S4 — canonical MIT text + `license` field in `pyproject.toml` (current main) |

Final state (VERIFIED where marked): main `631cb84`; 555 tests green
(ASSUMED, per run record); G1 ruleset 28899774 active (VERIFIED); zero
open code PRs other than the handbook drafts (§11); audit verdict still
NOT RECONCILED — the remainder is this spec.

What the merged run is known to have delivered (from the run record and
the draft headers; plan numbers are the audit's): the R2 stdlib benchmark
harness (`studio_service/benchmark.py`, `tools/run_benchmarks.py`,
`tests/test_benchmark_harness.py`, QA-M15 results JSON at
`docs/qa/runs/<date>_<sha>.json`); the Q4 golden files
(`tests/golden/`, incl. `asset_budgets/` fixtures and
`mcp_tools_list.json` / `mcp_transcripts.jsonl` — B3's snapshot shape);
the Q8 runbook (`docs/testing.md`, non-shuffle half); W1
(`SHA256SUMS.txt` + `VERSION.txt` in forge outputs); L2 (model revision
pin); S4 + S5 (license fixes); the G5 leak-scan script
(`tools/leak_scan.py`, merged; its CI step lives only in the forge-check
draft, §7.1). The full per-PR finding map is in the PR bodies, not
reproduced here.

## 2. Open decisions D1–D24 (all Glenn's; none decided unless marked)

Source: audit report §"Decisions needed from Glenn", plus the 6 Dec 2026
closeout amendments (Track 18/19 + buildout closeout). One-line question,
recommendation where the report gives one, and what it gates. No decision
here is settled by this spec — a decision with no recommendation is specced,
never guessed.

| # | Question | Recommendation (audit's, not a decision) | Gates |
|---|----------|------------------------------------------|-------|
| D1 | scipy as a dependency? | None given. R15 vs the fallback (call-count reduction only). scipy is NOT a declared dep today. | R15 (§3.13) |
| D2 | True-peak pin: −1.5 dBTP (Pack 2) or −1 dBTP (Pack 10)? | **−1.5 dBTP** (evidence favors; see D2 detail below). | R26 (§3.14) |
| D3 | Unknown SFX kind: reject or warn? | R17 proposes reject; warn-and-generic-chord is current behavior. No explicit recommendation recorded. | R17 (§3.15) |
| D4 | FastMCP migration? | **Defer** — everything is fixable in place for far less. (Track 6 evidence: FastMCP IS already real in Glenn's repos — TCS `mcp/daw_mcp_server.py` on main `c14e19b`, PR #27, is a genuine FastMCP server over stdio — so a vault migration would align with the DAW side rather than introduce a new dependency class. The vault itself still has no `mcp` dependency; stdlib-only remains a deliberate property.) | R30a (§3.20) |
| D5 | Streamable HTTP for `--http`? | None given. Ties to M3/R7 (auth first). | R30b (§3.20) |
| D6 | REST concurrency-guard shape? | None given. Semaphore + 503 + `Retry-After`, or won't-fix with reasoning. | R16 (§3.16) |
| D7 | Any legitimate outside-vault cue dir? | None documented. If one exists, the jail needs an allowlist instead of a hard block. | R6 (§3.17) |
| D8 | Handbook PR merge order? | Chronological #48 → #49 → #50 → #51 → #52 → #53 → #54 → #55 → #56 → #57 → #58 → #59 suggested; only the first merges cleanly (README collision, §11). Now superseded in scope by #60 + #103 also being open. | Handbook merges (§11) |
| D9 | Ship the forge services as Windows `--onedir` executables? | None given. The W3 spec + frozen smoke test are buildable without this call; the release.yml Windows job, signing route, and any distribution are gated on it. | W3 shipping half (§10); release Windows job (§7.3) |
| D10 | Migrate vault CI + local dev from pip to uv? | None given. Pack 9's CI template assumes `uv sync --frozen` + `uv.lock`; the vault is pip + pinned `requirements.txt`, no `uv.lock`. No plan is blocked on it — R2's CI job uses pip as-is. | G6 uv half (§7.6); R2 CI job shape (pip stands) |
| D11 | Adopt 40-char SHA pinning + Dependabot for workflows? | None given (Pack 5's SHA rule vs the live workflow's major-version tags). Adopting SHAs means every action bump is a workflow-file edit — which the VM token cannot push, so bumps flow through Glenn's browser or Dependabot PRs in the normal merge loop (G4). Alternative: stay on tags and accept the supply-chain exposure the book flags. | G4 (§3.6); all draft workflows already use SHAs |
| D12 | Test-runner + dev-dependency policy: adopt pytest + hypothesis + coverage + mutmut as dev-only, or stay stdlib-`unittest`-only and hand-roll? | **Adopt the four tools as dev-only** (CI + local dev, never the runtime or shipped artifact; stdlib-only runtime stays intact). Evidence: `tests/__init__.py` declares "Stdlib unittest only — no pytest dependency (P37 owns dependency declarations)"; `requirements.txt` lists only `numpy==1.26.4` and `Pillow==10.2.0`. | Q1, Q3, Q7, Q8 shuffle half (§3.7); R2 pytest-benchmark half (stdlib harness already merged instead) |
| D13 | Spec, build, and publish a vault forge image? Sub-questions: publish to GHCR (like the hub's `ghcr.io/ghostman612/pathfinder_god-hub`) or local-only builds? Include the Godot headless stage in the same image or a sibling image? | **Spec it (K2), decide the publish half after the spec exists** — the spec costs nothing and the image is the only way the S2 legs ever run in CI. | K3 (§3.5, §8); PF3 image half (§4.4); GHCR publish |
| D14 | SBOM tool + format: CycloneDX 1.7 via syft (book's Pack 7 default) or SPDX 3.0? | None given (syft + CycloneDX assumed default; SPDX 3.0 only if enterprise legal asks). The choice gates S1's tooling, not its existence — either format closes s-M1. | S1 (§3.8) |
| D15 | License-gate tier: hard-block or warn-only? | **Hard-block** (book's Golden Rule 9: fail closed in CI at PR time). The vault is MIT/CC0 with no GPL deps, so hard-block costs nothing once S5 lands — but it makes the gate fail-closed on any future UNKNOWN row. | S6 (§3.12) |
| D16 | SDXL-Turbo revenue bound: accept it or restrict the backend? | None given. Accept the bound (Glenn's use is far under $1M; the OpenRAIL++-M base model stays the unrestricted fallback) or restrict the backend to the base model only. | S3 manifest wording (§3.10) |
| D17 | REUSE dep5 vs manifest-only for binary art? | **dep5** — the manifest stays the human record, dep5 is the machine record. | S2 shape (§3.11) |
| D18 | MCP 8790 guard: add the Origin/Host 403 gate, or keep unauthenticated localhost-only and document the risk? | **Add the gate** — cheap, testable, closes the CVE-2025-66416 class; the token question rides with R7. | B1 (§3.1) |
| D19 | killpg helper: build B2 now, or fold it into R29's worker only? | **Build B2 now** — small, testable, prevents the class everywhere including the TCS stdio child, and R29's worker then just uses it. | B2 (§3.2); R29 (§3.19) |
| D20 | First TS MCP server: greenfield build or port-first? | **Port-first.** No TS MCP server exists in any repo; the book is a greenfield spec. The live holes (vault 8790, hub C1) are Python and need Pack 3 ported (B1/R7 already planned), not a new TS server. Greenfield TS server second, only if a TS surface is actually wanted. | Any future TS server (none exists; vault has zero TS code) |
| D21 | Pin the versions the book doesn't: `@modelcontextprotocol/server >= 2.3.0`, `zod >= 4.6`? | **Adopt the floors as a standing rule** — any future TS server PR must carry them in `package.json`, not "latest". **UPDATED by Glenn's 6 Dec 2026 closeout (book D12, PR #60): pin floor raised to `@modelcontextprotocol/server@^2.4.0` + `@modelcontextprotocol/node`; the v1.1 `toNodeHandler` import line is do-not-paste** — import it from `@modelcontextprotocol/node` instead (Track 18, C-TS15). The >= 2.3.0 security floor (CVE-2026-111770 fix version, CVSS 7.7) stands as the rationale; ^2.4.0 is the adopted pin floor. See §2.1. | Standing rule for any future TS server PR; B1's reference shape |
| D22 | Keep all three MCP decoders? (#21: 15 rows; #52: 22 rows; #57: 22 rows.) | **Keep all three** as the reference set — none is a superset; each drops rows the next builder needs. | Future TS/MCP work reference set |
| D23 | Asset-budget linter in the verifier: extend it, or keep manifest/hash-only? | **Extend the verifier** — it already walks every pack; the linter slots into `check_asset_manifest` / `check_pngs` / `check_wavs`, per Prompt 2. | PF1 (§3.3) |
| D24 | Vault `.import` `vram_texture: false`: keep or flip? | **Keep for UI themes, add the per-category flag** — the 25 tracked sidecars stay byte-identical either way. | PF2 (§3.4) |

### 2.1 D21 detail — the TS MCP pin floor and the do-not-paste import (UPDATED 6 Dec 2026)

This is the most-corrected decision in the program; get it exactly right.
The TypeScript MCP book v1.1 prints (extraction line 237):

```ts
import { createMcpHandler, toNodeHandler } from "@modelcontextprotocol/server"
```

That import is **wrong and must never be pasted**. Verified by Track 18
(web, 6 Dec 2026) against four fresh sources, unanimous:

```ts
import { toNodeHandler } from "@modelcontextprotocol/node"
```

(dev.to stateless guide, dayfing, flavio.copes, scalar OAuth guide — all
same import; install line `npm install @modelcontextprotocol/server
@modelcontextprotocol/node zod tsx`). The book contains zero hits of
`@modelcontextprotocol/node` and never installs it. The snippet does not
run as printed unless the server package re-exports `toNodeHandler` — no
source found showing such a re-export. Same error class as v1.0's C2,
relocated one line up: the adapter arrived, the package didn't.

Standing rule (D21 as updated by Glenn's 6 Dec 2026 closeout):

- Pin floor for any future TS server PR:
  `@modelcontextprotocol/server@^2.4.0` +
  `@modelcontextprotocol/node` (install both; `zod >= 4.6` — zod 4.5 has
  a recursive-schema memory regression, fixed in 4.6).
- Rationale floor stays >= 2.3.0: CVE-2026-111770 (server 2.0.0–2.2.0,
  CVSS 7.7, fixed in 2.3.0 which refuses sharing — factory code change
  mandatory). v1.1 prints the ^2.4.0 pin (extraction line 139) and names
  the CVE (line 170); 2.4.0 re-verified latest by Track 18.
- **Never paste the book's v1.1 import line.** Any future TS server PR
  imports `toNodeHandler` from `@modelcontextprotocol/node`.
- The SDK's built-in `localhostHostValidation` /
  `localhostOriginValidation` guards (from `@modelcontextprotocol/node`,
  unmentioned by the book) are the alternative to the hand-rolled
  `isLoopbackOrigin` + `ALLOWED_HOSTS` pair in B1's reference shape.
- Vault disposition: the vault has **zero TS code** (re-verified: zero
  `.ts`, zero `package.json`, zero `node_modules`, zero
  `@modelcontextprotocol` refs), so the wrong import can never be pasted
  into vault code today. D21 is a standing port-target rule only.

### 2.2 D2 detail — why the evidence favors −1.5 dBTP

The TCS book's split is internally consistent: −14 LUFS / −1.0 dBTP
streaming, −16 LUFS / −1.5 dBTP game SFX/VO (notes §7.3 table, §12 item
10) — and the vault's −16 LUFS target matches the game SFX/VO row
exactly. The FFmpeg book's Pack 10 row (−1 dBTP) is the outlier per the
TCS notes. The vault's −16 LUFS target now HAS a handbook game-audio
target backing it (the FFmpeg notes lacked one). Choice still Glenn's;
R26 must not silently pick one.

### 2.3 Decisions already closed that this spec depends on (do not re-open)

- **QA D15 (Glenn, 6 Dec 2026):** one JSON file per QA run at
  `docs/qa/runs/<date>_<sha>.json`; status `pass | fail | flaky |
  quarantined`. Supersedes Track 19's
  `docs/qa/device_results/<timestamp>_<suite>.json` convention (same
  one-file-per-run shape, Glenn's path and naming). Correction to the
  closeout doc's own framing: it states this "overrides the audit's
  'single accumulating file is fine' recommendation", but the audit
  (Tracks 16/19) had already adopted one-file-per-run — the single
  accumulating file is the book v1.2's printed shape, not the audit's.
  The override lands on the path, not the shape.
- **Godot D11 (book, 6 Dec 2026):** adopt the v1.1 in-frustum warmup
  wording; require an active 3D camera frustum; skip on pure-2D
  `gl_compatibility` loading screens. The vault's loading screens are
  pure-2D gl_compatibility, so the skip rule applies directly; PF3's
  gate has no warmup. No plan change.
- **TS MCP D12 (book, 6 Dec 2026):** see D21 above — the v1.1 Pack 3
  snippet is the direct fix shape for the unauthenticated MCP endpoint
  on 8790 vs the keyed REST API on 8787 (B1's gap); any auth/binding
  work on 8790 is a Glenn-led code build.
- **Tablet sizes (Glenn, recorded in the reconciliation brief):** tablet
  screenshots follow current Play guidance (16:9/9:16, 1080–7680 px) —
  P44 owns changing the enforcement (§6).

## 3. Decision-gated plans (the buildable remainder)

Each entry: what it is, the decision it waits on, the report section/plan
that defines it, exact scope/files, acceptance criteria, and sequencing.
Plan text is quoted or closely paraphrased from the audit report — do not
work from memory; the report is the authority. Branch names are the
audit's suggested branches. Nothing here is merged; each needs Glenn's
decision first (or, where noted, the decision is the only blocker).

### 3.1 B1 — Origin/Host 403 gate for the MCP `--http` endpoint (D18)

- **Finding:** b1 (Track 12, MAJOR) — MCP `--http` (8790) has no
  Origin/Host validation: DNS-rebinding pivot to all 20 forge tools
  (Pack 3 §3.3). The book's v1.1 Pack 3 snippet is the direct fix shape
  for the unauthenticated MCP endpoint on 8790 vs the keyed REST API on
  8787 (closeout D12).
- **Decision:** D18 — add the Origin/Host 403 gate, or keep
  unauthenticated localhost-only and document the risk? Recommendation:
  add the gate (cheap, testable, closes the CVE-2025-66416 class; the
  token question rides with R7).
- **Branch:** `fix/mcp-http-origin-host-gate`. **Sequencing:** after R7
  (same endpoint; B1's 403 test runs against the R7-shaped handler) —
  but buildable standalone, and may land first if R7's token design
  stalls, since B1 protects exactly the no-key configuration R7 leaves
  open. **Must land before R30b** — a Streamable endpoint without an
  Origin gate repeats CVE-2025-66416 in the new transport.
- **Scope (audit plan text):** in `ForgeHTTPHandler`
  (`tools/audio_studio_mcp_server.py:100-140`), validate the `Origin`
  header on `do_POST /mcp` (reject a non-empty Origin whose host is not
  the server's own host) and the `Host` header (reject values that are
  not `localhost` / `127.0.0.1` / `[::1]` / the configured `--host`);
  return a 403 JSON-RPC error on mismatch; allow requests with no
  `Origin` (non-browser clients — curl, the MCP self-test, Python
  clients — send none). Apply the same Host check to `do_GET /tools`.
  Document the correct auth header in the handler docstring or
  `FORGE_MCP.md` — `X-Vault-API-Key` or `Authorization: Bearer` (the
  book's `X-Bridge-Token` is invented; see audit C-B1).
- **Do NOT copy the book's Pack 3 middleware verbatim** — its IPv6 parse
  is broken (audit C-B7). Reference shape (Track 18 amendment, v1.1):
  exact hostname parse + exact-set Host check + localhost accepted,
  with the Host port rule made explicit. And **never paste the book's
  v1.1 import line** — `toNodeHandler` comes from
  `@modelcontextprotocol/node`, not `@modelcontextprotocol/server`
  (§2.1); that correction applies to the TS code B1 never pastes, but
  any future TS port of this gate must use it. The SDK's built-in
  `localhostHostValidation` / `localhostOriginValidation` guards (from
  `@modelcontextprotocol/node`) are the alternative to the hand-rolled
  `isLoopbackOrigin` + `ALLOWED_HOSTS` pair.
- **Files:** `tools/audio_studio_mcp_server.py`, tests (new
  `tests/test_mcp_http_rebinding.py`).
- **Acceptance:** a POST to `/mcp` with `Origin: https://evil.example`
  returns 403 and no tool runs; a POST with `Host: evil.example`
  returns 403; a POST with no Origin and no key (default config) still
  works; the existing `--self-test` still passes; suite green (555
  tests at this spec's baseline — the plan text's "227 tests" is the
  audit-time count; re-baseline the count at build time).

### 3.2 B2 — Shared subprocess helper: process-group reaping + scrubbed env (D19)

- **Finding:** b2 (Track 12, MINOR) — no process-group reaping
  (`killpg`) on any subprocess site; every child inherits the full
  environment (Pack 3 §3.2, Pack 8 §8.1).
- **Decision:** D19 — build B2 now, or fold it into R29's worker only?
  Recommendation: build B2 now (small, testable, prevents the class
  everywhere including the TCS stdio child, and R29's worker then just
  uses it). **Do NOT fold the helper into R29** — B2 is a standalone
  plan with its own branch and acceptance; R29 consumes it.
- **Branch:** `feat/subprocess-group-reaping-helper`. **Sequencing:**
  before R29 (R29's job worker uses the helper); otherwise independent.
- **Scope:** one helper — e.g. `run_child(argv, timeout, cwd, env=None)`
  in `studio_service/` — that starts the child in its own process group
  (`start_new_session=True`), kills the whole group on timeout
  (`os.killpg`), waits, and passes a minimal env (PATH +
  `SystemRoot`/`SystemDrive` on Windows + explicitly passed keys; never
  `VAULT_API_KEY` or Ollama/image-API keys unless the child needs them).
  Adopt at all five production sites (`tts_synthesize` ×2, `pack_cues`,
  `_json_rpc_stdio`, `run_cmd`, `verify_assets` git call) and at the REST
  smoke test's `Popen` (terminate → killpg + wait). `run_cmd` gains a
  timeout (default 120 s) — it has none today.
- **Files:** new helper module, `tools/audio_studio_tools.py`,
  `studio_service/tcs_audio_bridge.py`, `tools/sync_external_vault.py`,
  `tools/verify_assets.py`, `tests/test_rest_auth_bind.py`, tests (new
  `tests/test_subprocess_helper.py`).
- **Acceptance:** a child that spawns a grandchild and sleeps past the
  timeout leaves zero processes (ps check in the test); `tts`/`pack_cues`
  happy paths unchanged; `run_cmd`'s timeout does not break sync; suite
  green.

### 3.3 PF1 — Asset-budget linter in `verify_assets.py` (D23)

- **Finding:** pf-M1 (Track 14, MAJOR) — no asset-budget linter:
  `verify_assets.py` checks manifests/hashes, not budgets; the Pack 3 /
  Prompt 2 rules are unbuilt.
- **Decision:** D23 — extend the verifier, or keep manifest/hash-only?
  Recommendation: extend it (it already walks every pack; the linter
  slots into `check_asset_manifest` / `check_pngs` / `check_wavs`, per
  Prompt 2).
- **Branch:** `feat/asset-budget-linter`. **Sequencing:** after R27 —
  both extend the verifier's `check_*` functions (R27 adds content QA
  to `check_wavs`, PF1 adds budgets to `check_pngs` /
  `check_asset_manifest` / `check_wavs`); same file, avoid conflicting
  edits. **Do NOT build a second tool** — extend the verifier, per
  Prompt 2.
- **Scope:** per-class budgets — gameplay/3D textures ≤2048 px + VRAM
  Compressed (`.import` `compress/mode = 2` or `metadata vram_texture:
  true`); UI/pixel-art exception (theme atlases in the 256×64 class,
  filter Nearest, mipmaps false — pass); Play Store screenshots/backdrops
  (up to 2560) pass under an explicit 2D-UI class tag, never a flat cap;
  `project.godot` `import_etc2_astc = true` asserted (currently absent —
  the check records the absence as a failure or a documented N/A, PR
  picks one and states it); audio: uncompressed WAV BGM over a
  size/duration threshold **warns** (no hard fail — no Ogg path exists);
  tri-count check present but vacuous (zero meshes in repo — assert zero
  meshes or skip with a note). Fixtures in `tests/golden/` (Q4
  amendment).
- **Already landed (VERIFIED):** Q4's budget fixtures are in the tree
  (`tests/golden/asset_budgets/` — `manifest.json`,
  `over_budget_texture.png`, `vram_mode_violation.png`,
  `over_threshold_bgm.wav`, `within_budget_texture.png`, each with
  `.import` where applicable). PF1 writes the linter that consumes them;
  it does not need to re-create them.
- **Files:** `tools/verify_assets.py`, tests (new
  `tests/test_asset_budgets.py`), fixtures in `tests/golden/`.
- **Acceptance:** an over-budget fixture (4096 px lossless texture,
  VRAM-mode violation, over-threshold BGM WAV) fails with a distinct
  code each; all 414 PNGs + 54 WAVs + 25 sidecars pass on main (the 25
  sidecars pass under the UI exception); suite green.

### 3.4 PF2 — Per-category `vram_texture` flag in `build_theme_packs.py` (D24)

- **Finding:** pf-m1 (Track 14, MINOR) —
  `build_theme_packs.py:94` hard-codes `vram_texture: false` for every
  generated theme `.import`.
- **Decision:** D24 — keep or flip? Recommendation: keep for UI themes,
  add the per-category flag — the 25 tracked sidecars stay byte-identical
  either way.
- **Branch:** `feat/theme-vram-category-flag`. **Sequencing:**
  independent; PF2 right after PF1 in the fold-in order.
- **Scope:** add a per-theme/per-category flag (e.g. a `vram_texture`
  parameter defaulting `false` for UI themes, `true` for HD-2D gameplay
  packs); the `.import` template at `:94` uses the flag instead of the
  hard-coded `false`; document the UI/pixel-art exception in the
  generator's docstring (and fix the stale line reference in
  `verify_assets.py:64` — "~76-78" → ":94" — in the same PR).
- **Files:** `tools/build_theme_packs.py`, `tools/verify_assets.py`
  (docstring line only), tests.
- **Acceptance:** a UI theme still emits `vram_texture: false`; an HD-2D
  pack emits `vram_texture: true`; regenerating the 5 themes is
  byte-identical to the 25 tracked sidecars; suite green.

### 3.5 K3 — Forge-image CI job, Pack 9 shape (D13)

- **Finding:** k2 (Track 9, MINOR) — no containerized form of the forge
  at all. K2 is the spec + draft files (§8); K3 is the CI job that
  builds and (if D13 approves) publishes the image.
- **Decision:** D13 — spec, build, and publish a vault forge image?
  Sub-questions: GHCR publish vs local-only; Godot stage in the same
  image vs a sibling image. Recommendation: spec it (K2, done — §8),
  decide the publish half after the spec exists. **K3 is gated on D13;
  do not build it until D13 is decided.** The draft file does not exist
  yet — K3's deliverable is a draft workflow file at
  `~/workspace/your_files/godot4-asset-vault-forge-image-workflow.yml`
  for Glenn to apply via browser (token-blocked).
- **Branch:** none (draft file only). **Sequencing:** after K2.
- **Scope:** `docker/build-push-action` job on `ubuntu-latest` (pinned
  runner per W2d — use `ubuntu-24.04`), SHA-pinned actions — checkout
  `11bd7190…` (v4.2.2), setup-buildx-action `b5ca5143…` (v3.10.0),
  build-push-action `26343531…` (v6.18.0), all three re-verified real in
  Track 9 (re-verify at build time — both docker actions were ~6–9
  months old in Dec 2026) — with `cache-from/to: type=gha`;
  `push: false` + `load: true` on PRs (push to GHCR only on tags, and
  only if D13 approves publishing — otherwise `load: true` + smoke test
  only); hadolint + trivy gates (`--severity HIGH,CRITICAL
  --ignore-unfixed --exit-code 1`); smoke test that boots the image and
  hits `/health` on 8787 (**not** `/healthz` — audit C7; the book's
  smoke-test paragraph says `/healthz`, Glenn's endpoint is `/health`);
  `timeout-minutes` per K1's values; `paths:` filter (Dockerfile +
  `tools/` + `studio_service/` + `requirements.txt`); `concurrency:
  cancel-in-progress: true`; `permissions: contents: read` (+
  `packages: write` only on the tag-push publish leg). Explicitly NOT
  included: `push: true` on PRs; `:latest` tags (digest or versioned
  tags only); a distroless base (breaks a curl healthcheck — audit C8;
  the K3 smoke test runs from the runner, so no in-image curl is needed,
  and no `HEALTHCHECK` goes in the image unless a Python probe is
  added).
- **Acceptance:** YAML-valid; a PR touching the Dockerfile gets a built
  image + trivy gate + passing `/health` smoke test; a tag push
  publishes a digest-pinned image to GHCR (only if D13 approves); the
  job fails when trivy finds a HIGH/CRITICAL CVE (demonstrate with a
  deliberately vulnerable base tag on a scratch run).

### 3.6 G4 — Add `dependabot.yml` for `github-actions` (D11)

- **Finding:** G4 (Track 7, MINOR) — no `dependabot.yml`: the SHA pins
  in the drafts will rot (Pack 5 §5.3).
- **Decision:** D11 — adopt 40-char SHA pinning + Dependabot? G4 is
  gated on this call. If D11 says stay on tags, G4 is moot — record
  that instead of building it.
- **Branch:** `chore/dependabot-actions`.
- **Scope:** new file `.github/dependabot.yml`:
  `package-ecosystem: "github-actions"`, weekly schedule,
  `directory: "/"`, `open-pull-requests-limit 5`. First attempt the push
  from the build VM as a scope test (the file is under `.github/` but
  not `.github/workflows/` — the 30 Nov 2026 404 was scoped to workflow
  entries); if the token 404s, deliver as a draft file under
  `~/workspace/your_files/` for Glenn's browser. Dependabot PRs
  thereafter flow through the normal merge loop.
- **Files:** `.github/dependabot.yml` (new).
- **Acceptance:** file lands on main; Dependabot opens its first bump PR
  within a week; the bump PR's SHA pin is verified real before merge
  (same `gh api` check used 5 Dec 2026).

### 3.7 Q1 / Q3 / Q7 + Q8 shuffle half — test-tooling adoption (D12)

All four are gated on D12 (test-runner + dev-dependency policy, §2).
Recommendation: adopt pytest + hypothesis + coverage + mutmut as
**dev-only** dependencies (CI + local dev, never the runtime or the
shipped artifact). Until D12 is decided, none of these four may be
built — the stdlib-only runtime stays intact either way, and the
already-merged R2 stdlib harness (§1) is the interim shape. Note the
split in Q8: the runbook half is MERGED (#101, `docs/testing.md`
exists on main — VERIFIED); only the shuffle half is gated.

#### Q1 — Hypothesis property-based tests

- **Finding:** q1 (Track 8, MAJOR) — no property-based, fuzz, or
  mutation testing anywhere; the forge's core round-trip invariants are
  unproven (Pack 4).
- **Branch:** `test/qa-hypothesis-pbt`.
- **Scope:** add `hypothesis` as a dev-only dependency (gated on D12);
  `@given` strategies for `slugify` (empty / punctuation-only / Unicode
  / 40+-char inputs), `validate_http_url` + path-jail functions
  (traversal, absolute, `..`, URL-encoded variants), and the brief→seed
  derivation. Properties: slugify is idempotent and charset-constrained;
  the sandbox rejects every traversal variant; seed derivation is stable
  across processes for a fixed brief.
- **Files:** `tests/test_property_based.py` (new), `requirements.txt`
  or a dev-requirements file (per D12), CI leg (Glenn applies —
  token-blocked for workflows).
- **Acceptance:** suite green with the new tests; at least one
  previously-uncovered input class (empty/punctuation/Unicode slug,
  encoded traversal) exercised; hypothesis profiles fixed (`derandomize`
  / explicit seed) so the suite stays deterministic in CI.

#### Q3 — Mutation audit on the critical guards

- **Finding:** q1 (same MAJOR) — mutation lens.
- **Branch:** `test/qa-mutation-guards`.
- **Scope:** run `mutmut` (dev-only, gated on D12) over
  `studio_service/path_sandbox.py`, the REST auth/bind path in
  `studio_service/vault_rest_api.py`, and `studio_service/loudness.py`;
  triage every surviving mutant.
- **Files:** `tests/` additions for each killed mutant; a short mutation
  report (survived / killed / equivalent) committed under `docs/` or in
  the PR body.
- **Acceptance:** every surviving mutant is either killed by a new test
  in this PR or documented as equivalent with a one-line reason; no
  equivalent-mutant claim without the reason written down.

#### Q7 — Measure branch coverage, then ratchet (do not set 80 first)

- **Finding:** q5 (Track 8, MINOR) — coverage still unmeasured; no
  flake-triage/quarantine process; no test-order randomization (Pack 9).
- **Branch:** `test/qa-coverage-ratchet`.
- **Scope:** install `coverage.py` as a dev-only tool (gated on D12 for
  the dependency question; the measurement itself can be done locally
  first). Measure branch coverage of the suite, record the number, set
  `--cov-fail-under` to the measured floor — **not to 80** — and record
  the ratchet rule in `docs/` or the test README. The CI gate half needs
  Glenn's browser (token-blocked for `.github/workflows/*`), like the
  other workflow drafts. The book's `--cov-fail-under=80` hard gate is
  still printed in three places in v1.2 (Track 19, C7 — verified
  unchanged); Q7's ratchet rule stands exactly as written. Do not impose
  80 on day one.
- **Files:** coverage config (new), docs note (new).
- **Acceptance:** a measured branch-coverage number exists and is written
  down; the fail-under floor equals that number; a follow-up raise is a
  separate, explicit decision.

#### Q8 shuffle half — order-shuffle harness (rest of Q8 is merged)

- **Finding:** q5 (same MINOR). The runbook half is done: `docs/testing.md`
  (new) runbook — when a test flakes, quarantine it (skip + issue + owner
  + re-run count), never silently retry it in CI — merged as #101
  (VERIFIED: file exists on main). Track 19 update to the runbook text:
  "Quarantine SLA: fix within 24 hours or quarantine with a tracked
  issue — 24h is a standing workspace rule (notes D13) for red builds
  generally; the book now corroborates the number for flakes only (v1.2
  QA-M15 callout: 'Fix or quarantine flakes within 24 h'), NOT as a
  standalone Quarantine Policy — the v1 Quarantine Policy callout is
  still gone, so the runbook cites the workspace rule for the general SLA
  and the book only for the flake leg."
- **Branch:** `test/qa-flake-triage` (shuffle-half follow-up; new PR —
  do not reopen #101).
- **Scope (shuffle half only):** a small runner (e.g.
  `scripts/rerun_suite.py`) that runs the suite 5× and once in shuffled
  order with a recorded seed. The shuffle half needs `pytest-randomly`
  or an equivalent unittest order-shuffler — gated on D12.
- **Files:** rerun script (new); runbook update only if the shuffle
  procedure needs documenting.
- **Acceptance:** 5 consecutive green runs and one shuffled-order green
  run recorded; any flake found during those runs is quarantined per the
  runbook, not retried silently.
- **Known flakes already triaged in Q8's runbook (record, do not
  re-triage from scratch — see §10):** `test_http_body_over_1mib_is_413`
  `BrokenPipeError` race; `test_status_endpoint_under_blackhole_fixture`
  timing flake.

### 3.8 S1 — CycloneDX SBOM via syft, commit `sbom.json`, gate on staleness (D14)

- **Finding:** s-M1 (Track 11, MAJOR) — no SBOM anywhere in the tree:
  no `sbom.json`, no CycloneDX, no SPDX document, no SBOM generation in
  any tool or workflow (Pack 7; Golden Rule 8; decoder rows 17–18).
- **Decision:** D14 — SBOM tool + format: CycloneDX 1.7 via syft (the
  book's Pack 7 default) or SPDX 3.0? S1 assumes syft + CycloneDX 1.7
  (PURLs, SHA-256 hashes, transitive deps, ML-BOM model entries per the
  book's Golden Rule 8); SPDX 3.0 only if enterprise legal asks for it.
  The choice gates S1's tooling, not its existence — either format
  closes s-M1.
- **Branch:** `feat/sbom-cyclonedx`.
- **Scope:** run syft over the repo (SHA-pinned binary or SHA-pinned
  action — the book's `anchore/sbom-action@v0` is NOT acceptable, see
  audit C2); emit CycloneDX 1.7 JSON with PURLs + SHA-256 hashes +
  transitive deps; commit as `sbom.json` at the repo root; add
  `tools/check_sbom.py` (or extend `verify_assets.py`) to fail when
  `sbom.json` is missing or stale against `requirements.txt` pins. The
  SBOM must cover the optional lazy imports too — `diffusers` + `torch`
  and `cairosvg` versions recorded from the runtime environment, since
  `requirements.txt` does not pin them (s-M1). ML-BOM entries for the
  two Diffusers weights ride in the same document once S3 records their
  licenses.
- **Files:** `sbom.json` (new), `tools/check_sbom.py` (new) or
  `tools/verify_assets.py`, `tests/test_sbom.py` (new).
- **Acceptance:** `sbom.json` validates as CycloneDX 1.7; contains
  `pkg:pypi/numpy@1.26.4` and `pkg:pypi/Pillow@10.2.0` with hashes;
  contains entries for the optional deps with their resolved versions;
  the staleness check fails on a deliberately bumped pin and passes on
  main. Gated on D14.
- **Downstream:** the release draft (§7.3) stages `sbom.json` into the
  Release only if present — it is guarded, not required, until S1 lands.
  When S1 lands, delete the guard comment and copy unconditionally.
  S6's gate (§3.12) needs S1.

### 3.9 S3 — Model/weight license manifest (`MODELS.md`) (D16)

- **Finding:** s-M2 (Track 11, MAJOR) — no weight/model license record
  for the two Diffusers weights — and the two weights carry DIFFERENT
  licenses (Pack 3; Golden Rule 2; decoder rows 7–8).
- **Decision:** D16 — SDXL-Turbo revenue bound: accept it or restrict
  the backend? `stabilityai/sdxl-turbo` is under the Stability AI
  Community License — free commercial use only under USD 1M annual
  revenue, enterprise license above (verified web, 5 Dec 2026).
  Accept the bound (Glenn's use is far under $1M; the OpenRAIL++-M base
  model stays the unrestricted fallback) or restrict the backend to the
  base model only? Gates S3's manifest wording.
- **Branch:** `docs/model-license-manifest`.
- **Scope:** new `MODELS.md` (or `docs/MODEL_LICENSES.md`) recording,
  per weight: license name + link + revision pin + SHA-256 + the download
  path in code. Rows: `stabilityai/sd_xl_base_1.0` → CreativeML Open
  RAIL++-M (2023-07-26, Attachment A use-based restrictions);
  `stabilityai/sdxl-turbo` → Stability AI Community License (free
  commercial use < USD 1M/yr revenue; enterprise above); ComfyUI
  `sd_xl_base_1.0.safetensors` → same as base; Ollama `qwen3.5:4b` →
  Apache-2.0, operator-pulled, not bundled. This is the license half of
  l2 (Track 10) — L2 itself (merged #104) covers pin/digest; S3 adds the
  license + a check that fails if a weight is downloaded without a
  manifest row. Completes the book's agent prompt 2 ("Create
  THIRD_PARTY_LICENSES.md separating code license from weight license")
  for the weights.
- **Files:** `MODELS.md` (new), `studio_service/image_forge.py`
  (pin/license wiring), `tools/verify_assets.py` (row check),
  `tests/test_model_licenses.py` (new).
- **Acceptance:** every weight the forge can download has a row with
  license name, link, revision pin, SHA-256; a new weight with no row
  fails the check; the sdxl-turbo row states the revenue bound
  explicitly. Gated on D16.

### 3.10 S2 — SPDX headers + `.reuse/dep5` for binary art (D17)

- **Finding:** s-m4 (Track 11, MINOR) — zero `SPDX-License-Identifier`
  headers anywhere in the tree (Pack 6; decoder row 16). Binary assets
  cannot carry headers — that is the dep5 question.
- **Decision:** D17 — REUSE dep5 vs manifest-only for binary art?
  Recommendation: dep5 — the manifest stays the human record, dep5 is
  the machine record. Alternative: rely on the existing
  `THIRD_PARTY_LICENSES.md` + the pack catalog's provenance string
  (`tools/build_pack_catalog.py:95`). Gates S2's shape.
- **Branch:** `feat/spdx-headers`.
- **Scope:** add `# SPDX-License-Identifier: MIT` to the 53 `.py` files
  in `tools/`, `studio_service/`, `tests/`; add
  `// SPDX-License-Identifier: MIT` to the 12 `.gdshader` files; add
  `.reuse/dep5` covering binary art (PNG/WAV/`.tres`) as `CC0-1.0` (or
  `MIT` for procedural originals) with the per-file provenance the
  catalog already records. The `reuse lint` step itself lands in S6's
  gate — this plan is the headers + dep5 only.
- **Files:** `tools/**`, `studio_service/**`, `tests/**`, `.reuse/dep5`
  (new), 12 `.gdshader` files.
- **Acceptance:** `reuse lint` passes with zero files unlicensed; no
  `.py` or `.gdshader` file lacks an identifier; `.reuse/dep5` covers
  every binary asset class. Gated on D17.
- **Godot legs (UNTESTED, §4):** S2.1/S2.2 (forged-output legs) need a
  forge-generation step first; S2.3/S2.4/S2.6 (tracked-resource legs) are
  covered by the PF3 draft gate file (§7.5). S2 the plan and S2 the
  spec-legs share a label by audit accident — do not confuse them: this
  §3.10 is the SPDX plan; §4 is the headless legs.

### 3.11 S6 — Pack 9 license/SBOM CI gate (needs S1 + S5 + D15)

- **Finding:** s-m6 (Track 11, MINOR) — no license/SBOM CI gate
  anywhere: live workflow, forge-check draft, generate-assets draft,
  release draft (Pack 9; C13).
- **Decision:** D15 — license-gate tier: hard-block or warn-only?
  Recommendation: hard-block (book's Golden Rule 9: fail closed in CI
  at PR time). The vault is MIT/CC0 with no GPL deps, so hard-block
  costs nothing once S5 lands — but it makes the gate fail-closed on any
  future UNKNOWN row.
- **Dependencies:** needs S1 (sbom.json to scan) + S5 (UNKNOWN rows
  fixed — **S5 merged as #105**, `039b7a9`, so this leg is done) + D15.
  S5-first ordering is satisfied; S1 and D15 are the remaining blockers.
- **Branch:** `ci/license-sbom-gate` (draft file only — the VM token
  cannot push `.github/workflows/*`; Glenn applies via browser).
- **Scope:** add the license/SBOM gate steps to the **forge-check v2
  draft** (`~/workspace/your_files/godot4-asset-vault-forge-check-workflow.yml`)
  — not a new workflow file: syft SBOM generation (SHA-pinned) + Trivy
  license scan (`scanners: "license"`, **no** `severity` filter — see
  audit C3) with `exit-code: "1"` on the Hard Block tier (GPL-*, AGPL-*,
  SSPL-*, CC-BY-NC*, NOASSERTION, UNKNOWN) + `reuse lint` + a
  fail-on-UNKNOWN-rows check over `THIRD_PARTY_LICENSES.md`. The book's
  Pack 9 gate as printed is a fragment with mutable pins
  (`anchore/sbom-action@v0`, `aquasecurity/trivy-action@master`, no
  `on:`/`name:`/checkout/permissions) — **do NOT copy it verbatim**;
  rewrite with full 40-char SHA pins per D11 and the vault's existing
  draft shape. No GPL carve-out is needed (the vault is MIT/CC0; the
  book's C5 Tagger carve-out does not apply here).
- **Files:** `~/workspace/your_files/godot4-asset-vault-forge-check-workflow.yml`
  (draft update — new version, Glenn applies).
- **Acceptance:** draft YAML validates; every action is SHA-pinned; the
  gate fails on a deliberately introduced UNKNOWN row and on a
  GPL-licensed test dep, and passes on main. Produces a **draft file
  under `~/workspace/your_files/`** for Glenn to apply via browser —
  state that explicitly; do not push workflow changes.

### 3.12 R15 — Vectorize `_biquad` (D1)

- **Finding:** M8 (PERF F4) — `_biquad` is a pure-Python per-sample loop:
  1.52 µs/sample.
- **Decision:** D1 — scipy as a dependency? R15 (vectorize with
  `scipy.signal.lfilter`) vs the fallback (call-count reduction only).
  scipy is NOT a declared dep today.
- **Branch:** `perf/vectorize-biquad`. **Sequencing:** R15 before R26 —
  both touch `loudness.py`.
- **Scope:** first step is the harness baseline (the audit's numbers + a
  benchmark test — the R2 harness is now merged, so re-baseline against
  it); replace the DF-II-transposed loop with `scipy.signal.lfilter`.
  If scipy is rejected, fallback scope is call-count reduction (drop the
  `lufs_after` re-measure in `master_audio`, deriving it from gain).
- **Files:** `studio_service/loudness.py`,
  `tools/audio_studio_tools.py`, `requirements.txt`/`pyproject.toml`
  (if scipy accepted), tests.
- **Acceptance:** `integrated_loudness` 8 s/44.1 kHz median ≤0.10 s (5×),
  OR ≥40% cut in `master_audio` loudness-pass time with LUFS values
  identical to ±0.01; BS.1770 cross-check vs ffmpeg loudnorm stays
  within the 4 Dec verified +0.06 LU delta.

### 3.13 R26 — True-peak measurement + report (D2)

- **Finding:** m13 (FF F3) — no true-peak measurement anywhere; no
  true-peak pin exists (Pack 2/10).
- **Decision:** D2 — which TP value to pin: −1.5 dBTP (Pack 2) or −1 dBTP
  (Pack 10)? **Do not merge without the choice; do not silently pick
  one.** Evidence favors −1.5 (§2.2); choice still Glenn's.
- **Branch:** `feat/true-peak-measurement`. **Sequencing:** after R15
  (both touch `loudness.py`).
- **Scope:** add oversampled true-peak (4x) measurement to
  `studio_service/loudness.py`, report `true_peak_db` in `master_audio`
  results, document the pin. The PR pins the chosen value in code +
  `docs/AUDIO_STUDIO.md` and names the choice.
- **Files:** `studio_service/loudness.py`,
  `tools/audio_studio_tools.py`, `docs/AUDIO_STUDIO.md`, tests.
- **Acceptance:** a test signal with known inter-sample overshoot reports
  TP > sample peak; `master_audio` returns `true_peak_db`.

### 3.14 R17 — Schema hardening + actionable errors (D3)

- **Finding:** m2 (MCP F6) — schema gaps: missing enums, silent
  invented-value fallbacks, no actionable required-arg errors (Pack 4).
- **Decision:** D3 — unknown SFX kind: reject or warn? R17 proposes
  reject (`isError` with the valid list); warn-and-generic-chord is the
  current behavior.
- **Branch:** `fix/mcp-tool-schema-enums`.
- **Scope:** add `backend` enum to `forge_backgrounds` /
  `forge_splash_screens` / `forge_ui_kit`; `kind` enum to
  `synthesize_ui_sfx`; `track_type` enum to `synthesize_bgm_loop`; item
  enums (or validated rejection with valid-values error) for
  `forge_audio_pack` kinds/tracks; server-side required/type validation
  in `tools/call` returning `isError` messages that name the arg, tool,
  and valid values; unknown SFX kind → error instead of silent generic
  chord (reject-vs-warn is D3 — PR proposes reject).
- **Files:** `tools/audio_studio_tools.py`,
  `tools/audio_studio_mcp_server.py`, `tests/test_error_envelope.py`.
- **Acceptance:** `tools/list` shows the enums; unknown kind → `isError`
  with the valid list; missing required arg names the arg.

### 3.15 R16 — REST concurrency guard (D6)

- **Finding:** m9 (PERF F7) — REST server: unbounded threads, no
  per-request ceiling; one forge call holds a handler thread 17–107 s
  (Pack 9).
- **Decision:** D6 — REST concurrency-guard shape? Semaphore + 503 +
  `Retry-After`, or won't-fix with reasoning.
- **Branch:** `perf/rest-concurrency-guard`.
- **Scope:** bound concurrent forge jobs with a semaphore (e.g. 2) and
  answer excess with 503 + `Retry-After` (or record as won't-fix with
  reasoning).
- **Files:** `studio_service/vault_rest_api.py`.
- **Acceptance:** 4 concurrent `forge_full_package` calls → max 2 run,
  the rest get prompt 503s; single-call latency unchanged. (D6 — Glenn's
  call on the shape.)

### 3.16 R6 — Jail the MCP read paths (D7)

- **Finding:** M4 (MAJOR) — `master_audio` / `generate_cue_sheet` read
  paths bypass the M45 path jail (merged MCP F4 + FF F1/F2; Pack 5 §5.2).
- **Decision:** D7 — any legitimate outside-vault cue dir? None is
  documented; if one exists, the jail needs an allowlist instead of a
  hard block.
- **Branch:** `fix/mcp-read-path-jail`.
- **Scope:** route `master_audio` `source_path`
  (`audio_studio_tools.py:334`) and `generate_cue_sheet` `source_dir`
  (`:226`) through `sandboxed_path` (same call the write paths already
  use).
- **Files:** `tools/audio_studio_tools.py`,
  `tests/test_bs1770_loudness.py` (+ new `tests/test_mcp_path_jail.py`
  or extend the existing file).
- **Acceptance:** `master_audio({"source_path": "../outside.wav", ...})`
  and `generate_cue_sheet({"source_dir": "../../etc", ...})` raise
  `ValueError`; existing happy-path test still passes; suite green.

### 3.17 R29 — Async jobs + progress + idempotency (depends on B2's helper; D19)

- **Finding:** M2 (MAJOR) — no async job pattern: every long tool blocks
  with no progress, cancellation, or idempotency (MCP F2; Pack 6
  §6.2/§6.4). `forge_full_package` chains LLM planning + sprite /
  background / splash / UI generation (each ComfyUI/API/diffusers call
  up to 120–180 s) + TCS renders (40 s each) + ZIP — minutes under real
  backends — as one synchronous `tools/call`. `handle_message` returns
  `None` for `notifications/*` and never emits progress. A client
  timeout → blind retry → duplicate forge run. Latent under the
  procedural backend, live under ComfyUI/diffusers/TCS. The REST API is
  equally synchronous (no per-handler timeout).
- **Decision:** D19 (via B2) — build B2 now (§3.2). **Do NOT fold the
  helper into R29.** R29's job worker *uses* the B2 helper; the helper
  is built, tested, and merged as B2 first. R29 itself is sequenced last
  and depends on R3 (+R13, stdio worker threads — whether R13 landed in
  this run is NOT verified from the PR mapping in §1; re-verify the R13
  landing before building R29).
- **Branch:** `feat/mcp-async-forge-jobs`. **Sequencing:** last; depends
  on R3 (+R13) and on B2.
- **Scope:** `start_job` / `get_job_status` tools (job registry with
  progress %, output path, error), `notifications/progress` emission
  during long tools, optional `idempotency_key` on `forge_full_package` /
  `forge_audio_pack` (duplicate key returns the existing job).
- **Files:** new `studio_service/forge_jobs.py`,
  `tools/audio_studio_tools.py`, `tools/audio_studio_mcp_server.py`,
  tests.
- **Acceptance:** `forge_full_package` returns a `job_id` immediately;
  polling shows progress; a second call with the same `idempotency_key`
  returns the same job instead of re-forging; a client-side 60 s timeout
  no longer duplicates work.

### 3.18 R30a / R30b — Migration proposals (decision-grade, no build) (D4/D5)

- **What it is:** R30 is NOT a build plan. It is two decision-grade
  proposals. No PR is to be built until Glenn decides D4/D5.
- **R30a — FastMCP migration (D4).** Reimplement on SDK 2.x
  (`MCPServer`, `Client(server)` tests, protocol `2026-07-28`) for
  Pydantic validation, lifespan pools, `Context` progress, structured
  output. **Cost stated:** new `mcp` runtime dependency (stdlib-only is
  a deliberate feature — the server runs anywhere Python 3.10+ runs
  today); rewrite of `handle_message` / `_serve_stdio` / `--http`;
  re-verification of all 20 tools + self-test; protocol-version bump
  decision. Recommendation: **defer** — M1–M10/m1–m18 are fixable in
  place for far less. (Track 6 evidence: FastMCP IS already real in
  Glenn's repos — TCS `mcp/daw_mcp_server.py`, main `c14e19b`, PR #27 —
  so a vault migration would align the vault with the DAW side rather
  than introduce a new dependency class family-wide.)
- **R30b — Spec Streamable HTTP (D5).** Implement SSE + sessions (or
  adopt FastMCP's transport) so compliant clients can use `--http`;
  cost: session state, SSE framing, auth (ties to M3/R7). **B1 must land
  before R30b** (§3.1) — a Streamable endpoint without an Origin gate
  repeats CVE-2025-66416 in the new transport.
- **Acceptance:** none — a decision, recorded in `docs/decisions/` or
  the PR body of the deciding discussion, not a code change.

### 3.19 Plans gated on decisions that are NOT in this section (for completeness)

These gated plans were merged in this run or are covered elsewhere in
this spec — listed so the local model does not re-derive them as open:

- R2's pytest-benchmark half (D12): superseded by the merged stdlib
  harness; the pytest question remains open under D12.
- W3's shipping half (D9): spec merged; Windows job + signing route
  still gated (§7.3, §10).
- G6's uv half (D10): pip shape merged as the draft composite action;
  uv waits on D10 (§7.6).
- PF3's image half (D13): draft gate file exists but must NOT be enabled
  until D13 is decided (§4.4, §7.5).
- K3 (D13): §3.5. S6 (D15): §3.11.

## 4. Godot headless legs (UNTESTED — no Godot binary on the build VM)

No Godot binary exists on the build VM (`which godot godot4 zipalign`
empty — VERIFIED again during this spec write; `docker` also absent,
exit 127, §8). Every leg below is UNTESTED and must run on Glenn's
laptop or in the K2 godot-runner image once D13 is decided. The legs
come from the superseded 4 Dec spec (§S2) as updated by audit Track 14
(PF3 amendment) and the 6 Dec closeout (Godot D11). P10/P22–P26 are the
original P01–P45 reconciliation plans; all of them are merged on main
`631cb84` — these legs are the Godot proof that the merged code loads,
not new code.

Canonical import (run from the repo root, which holds `project.godot`):

```bash
godot --headless --import            # first import; generates .godot/ + .import files
godot --headless --quit              # clean exit after import
```

**Do not commit anything under `.godot/` or any new `.import` files
this generates** (`.gitignore` has `*.import`; the 25 tracked theme
`.import` files are a known pre-existing contradiction — leave them
alone). If a leg fails, fix the named file, re-run the leg, and open a
draft PR with the fix — do not weaken the check.

Godot version floor: the S2 spec's floor is **Godot 4.4+ headless**.
PF4/C-PF5 correction: the **16 KB export-template floor is 4.5, not
4.4** (NDK r28b) — the import/load legs run on 4.4+, the export leg
(§6) needs 4.5+ templates. The vault's asset contract is Godot 4.0+
(`project.godot:7`, `config/features=PackedStringArray("4.0")`);
ubershaders/pipeline precompilation (4.4, Forward+/Mobile only), QOA as
the default WAV mode (4.4), Jolt as a default (4.6) are all inert under
the 4.0 contract — PF4 records the floors (whether PF4 landed in this
run is NOT verified from the §1 PR mapping; re-verify
`docs/VERSION_FLOORS.md` exists before citing it).

### 4.1 S2.1 — P10: SpriteFrames `.tres` is well-formed (M20)

- File: `studio_service/image_forge.py:513-516` (merged). The guard
  compared `lines[-1]` to `","` but the line is `"},"` (M20); fixed to
  `if lines[-1] == "},": lines[-1] = "}"`.
- Generate a pack offline, then load its SpriteFrames in Godot:
  ```bash
  python3 - <<'EOF'
  import sys; sys.path.insert(0, '.')
  from studio_service.image_forge import forge_sprite_package
  forge_sprite_package("self test sprite", "test_unit",
      output_root="scratch-godot-s2", backend="procedural", seed=7)
  EOF
  mkdir -p /tmp/godot-s2-proj && cp -r scratch-godot-s2 /tmp/godot-s2-proj/pack
  godot --headless --import
  godot --headless --script tools/godot_load_check.gd  # see §4.7 note
  ```
  (Note: the 4 Dec spec's `/tmp/godot-s2-proj` path is scratch — on this
  VM `/tmp` is wiped mid-task; use a `~/workspace/` scratch dir instead.)
- **Acceptance:** the emitted SpriteFrames `.tres` loads with no parser
  error and its animation/frame counts match the manifest. (Python-side
  checks already passed on the build VM; this leg is the Godot proof.)
- **Status:** forged-output leg — needs a forge-generation step first;
  NOT covered by the PF3 draft gate (§4.4).

### 4.2 S2.2 — P22: Forged SpriteFrames use relative sheet paths (M9)

- File: `studio_service/image_forge.py` (merged). The sheet path emitted
  into forged SpriteFrames `.tres` is relative to the `.tres` file
  (`../sprites/<slug>_sheet.png` via
  `os.path.relpath(sheet_path, res_dir)`), not
  `res://generated_bundles/...`.
- Verification: copy a forged sprite pack into a scratch Godot project
  that has **no** `generated_bundles/` directory, import it, and load
  the SpriteFrames.
- **Acceptance:** the sheet resolves (no missing-texture error) with the
  pack living at an arbitrary project-relative path. This proves the
  relative path works outside the vault.
- **Status:** forged-output leg — needs a forge-generation step first;
  NOT covered by the PF3 draft gate (§4.4).

### 4.3 S2.3 — P23: Forged UI Theme `.tres` + demo scene load (M13, M41)

- Files: `tools/bootstrap_vault.py` (`build_theme_tres()`,
  `TACTICAL_THEME_COLORS`), `studio_service/image_forge.py`
  (`forge_ui_kit` emits `forge_ui_theme.tres` + `ui_kit_demo.tscn`).
  `build_theme_tres()` with defaults reproduces the committed
  `tacplanshooter/ui/themes/tactical_hud_theme.tres` byte-identically.
  (P23 merged in the P01–P45 reconciliation; the 4 Dec spec's
  "merge first, or check out that branch" caveat is spent.)
- Verification: run `forge_ui_kit` offline (procedural backend, supplied
  palette), copy the output dir into a scratch project, import, and load
  `forge_ui_theme.tres` and `ui_kit_demo.tscn`. The PF3 gate covers the
  tracked-resource half of this leg directly (it load-checks
  `res://tacplanshooter/ui/themes/tactical_hud_theme.tres`, §7.5).
- **Acceptance:** the Theme loads (StyleBoxFlat buttons + StyleBoxTexture
  panel present), the demo scene loads (Control + NinePatchRect with
  28 px patch margins + Button), no `icon_set_placeholder` file or
  record exists anywhere in the output, no `res://` path in either
  emitted file. (A Theme cannot contain a NinePatchRect node — that is
  why the demo scene carries the nine-patch part.)

### 4.4 S2.4 — P24: AudioStreamRandomizer + bus layout load (M14, M34)

- Files: `studio_service/forge_pipeline.py` (`forge_audio_pack` emits
  `resources/ui_<kind>_randomizer.tres`, `random_pitch = 1.12`,
  manifest records `bus` per stream: UI for the default UI kinds, SFX
  for caller-supplied non-UI kinds, Music for BGM; BGM loops get no
  randomizer), `tools/pack_audio_assets.py` (`write_bus_layout`
  enumerates from 0 and guarantees bus/0 is Master),
  `tacplanshooter/audio/packed/audio_bus_layout.tres` (bus/0 Master,
  bus/1 Music, bus/2 SFX, bus/3 VOX, bus/4 Ambience, bus/5 UI),
  `project.godot` (`[audio]
  default_bus_layout="res://tacplanshooter/audio/packed/audio_bus_layout.tres"`).
- Verification:
  ```bash
  godot --headless --import
  # then load the layout + one randomizer in a check script and confirm
  # AudioServer has 6 buses with bus 0 == "Master" and bus 5 == "UI",
  # and the randomizer's random_pitch == 1.12 with 1 stream.
  ```
- **Acceptance:** the vault project imports with the default bus layout
  applied (AudioServer bus count 6, names as above); a forged audio
  pack's randomizer `.tres` loads and its stream resolves via the
  relative `../sfx/ui_<kind>.wav` path. Judgment call being verified:
  bus/0's `send` is `&"Master"` (self-send, matching Godot's own
  serialization); if Godot rejects it, change the writer to omit the
  send line on bus 0 only.
- **Status:** the tracked-resource half (bus layout load) IS covered by
  the PF3 draft gate (§7.5); the forged-randomizer half needs a
  forge-generation step first.

### 4.5 S2.5 — P25: Splash scene + SceneTransition load (M15)

- Files: `studio_service/image_forge.py` (`forge_splash_screens` emits
  `splash_scene.tscn` — full-rect TextureRect on `splash_phone.png`
  with `stretch_mode = 5` / KEEP_ASPECT_COVERED — plus
  `scene_transition.gd`, an autoload template using
  `ResourceLoader.load_threaded_request`).
- Verification: run `forge_splash_screens` offline, copy the output
  into a scratch project, register `scene_transition.gd` as an autoload
  named `SceneTransition`, set `splash_scene.tscn` as the main scene,
  and run headless:
  ```bash
  godot --headless --import
  timeout 20 godot --headless --quit-after 60 splash_scene.tscn
  ```
  (or drive `SceneTransition.change_scene()` to a second scene and
  confirm the swap happens after the threaded load completes).
- **Acceptance:** the splash scene loads and renders with no errors; the
  transition script parses (no GDScript errors) and `change_scene()`
  swaps scenes after `THREAD_LOAD_LOADED` — no frame hitch, no error on
  `THREAD_LOAD_FAILED` paths (exercise by requesting a nonexistent scene
  and confirming a clean `push_error`, not a crash).
- **Status:** forged-output leg — needs a forge-generation step first;
  NOT covered by the PF3 draft gate (§4.4). Godot D11 (closeout, §2.3):
  the vault's loading screens are pure-2D `gl_compatibility`, so the
  v1.1 in-frustum warmup skip rule applies; PF3's gate has no warmup.

### 4.6 S2.6 — P26: ShaderMaterial `.tres` files + showcase Shader tab load (M16, m5)

- Files: `tools/bootstrap_vault.py` (`write_shader_materials()`
  generates the 4 `tacplanshooter/materials/*_material.tres` files;
  `manifest.json` asset count 67 → 71), 8 static `.tres` files under
  `tacplanshooter_hd/materials/` and `sovereign_nodes_hd/materials/`,
  `tacplanshooter_hd/shaders/tactical_25d_atmosphere.gdshader` (fixed
  to sample `TEXTURE` and preserve `base.a`),
  `showcase/vault_expansion_showcase.gd` (`SHADER_MATERIALS` const +
  `_build_shaders_tab()`).
- Verification:
  ```bash
  godot --headless --import
  # open the showcase scene that runs vault_expansion_showcase.gd and
  # confirm the Shader Library tab builds: all 12 materials load and
  # apply to their preview TextureRects with no shader compile errors.
  ```
- **Acceptance:** all 12 ShaderMaterial `.tres` files load; the fog
  material's `noise_tex` resolves to
  `tacplanshooter/textures/fog_noise_256.png` and the fog shader
  compiles; the atmosphere shader compiles and a sprite using it
  remains visible (alpha preserved — the m5 erase is gone); the showcase
  tab builds without errors. Audit correction to keep in mind: the
  audit's "`COLOR = vec4(0.0)`" literal never existed — the erase was
  the unsampled `TEXTURE` + `alpha = vig` behaviour, which is what the
  fix addresses.
- **Status:** tracked-resource leg — IS covered by the PF3 draft gate
  (§7.5: fog + atmosphere materials and both showcase scenes are
  load-checked; the Shader tab build itself is S2.6's check, load-check
  only in the gate).

### 4.7 S2.7 — Headless load-check helper (shared)

`tools/godot_load_check.gd` **does not exist** (VERIFIED at audit time,
`aacdbe0`; do not assume it has since appeared — check first). If no
such script exists, write a small GDScript (do **not** commit it to the
repo root — put it in `generated_bundles/` or a `~/workspace/` scratch
dir, it is a scratch check) that `load()`s each resource path given on
the command line and prints `LOAD_OK <path>` or `LOAD_FAIL <path>:
<error>`, then exits non-zero on any failure. Skeleton (from the 4 Dec
spec, unchanged):

```gdscript
# scratch_load_check.gd — run: godot --headless -s scratch_load_check.gd -- <path>...
extends SceneTree

func _init() -> void:
    var failed := false
    for path in OS.get_cmdline_user_args():
        var res := load(path)
        if res == null:
            printerr("LOAD_FAIL ", path)
            failed = true
        else:
            print("LOAD_OK ", path)
    quit(1 if failed else 0)
```

The PF3 gate generates this helper from a heredoc at run time
(§7.5) — never commit it as `tools/godot_load_check.gd`.

### 4.8 PF3 coverage split (what the gate does and does not cover)

- **Covered by the PF3 draft gate (§7.5):** S2.3 (tracked theme),
  S2.4 (tracked bus layout), S2.6 (tracked ShaderMaterials + both
  showcase scenes), plus `godot --headless --import` and a
  `--quit-after 300` soak of the main scene
  (`res://showcase/vault_gallery.tscn`). The gate scans Godot output
  for `SCRIPT ERROR` / `ERROR` — exit code alone is insufficient
  (Godot exits 0 even when scripts fail to parse, audit C-PF3).
- **NOT covered by the gate — stay local-model legs:** S2.1/S2.2
  (forged sprite packs) and S2.5 (forged splash scene) need a
  forge-generation step with a Python environment first; S2.4's
  forged-randomizer half likewise. Do not claim the gate covers them.
- **Never benchmark GPU time in `--headless`** (dummy renderer, 0 GPU
  cost — the book's Pack 9 rule). No GPU-ms assertions anywhere in the
  gate.

## 5. Live-service legs (UNTESTED — need real services on the laptop)

Run from the laptop, with the services up. If a leg fails, record the
exact error and open a draft PR with the fix (or report it back — do not
silently adjust the acceptance). None of these were runnable on the build
VM (no live services, per the audit's read-only constraint).

### 5.1 L1 live leg — Ollama on port 11450 (never 11434)

- **Config (VERIFIED at audit time):** `studio_service/foundry_config.py:68`
  — `LOCAL_LLM_URL` → `http://127.0.0.1:11450`. Default model is
  `qwen3.5:4b` (the standing deep-dive recommendation; the old
  `qwen2.5:3b` default is superseded). The only `11434` occurrence in
  the vault's Python is the docstring warning at
  `tools/audio_studio_tools.py:35` ("never hardcode 11434") — no code
  path uses it. The book gets the port right (11450) in the Local AI
  handbook; Pack 2's `http://127.0.0.1:11434/v1` print is a book-internal
  contradiction — 11450 wins everywhere.
- **What L1 builds (audit plan; landing in this run NOT verified from
  the §1 PR mapping — check the PR bodies before running the leg):** sampler-enforced JSON schemas on
  both LLM JSON paths — `_ollama_generate` passes the cue-sheet JSON
  schema as Ollama `format` (Ollama accepts a full schema object as
  `format`, not just `"json"`); `_ollama_chat` passes
  `response_format: {"type": "json_schema", "json_schema": {"name": ...,
  "strict": true, "schema": {...}, "additionalProperties": false}}`
  with a per-call-site schema (plan, palette, cue-sheet). The M28
  strict post-parse + per-field validators + deterministic fallback are
  untouched (defense in depth — the schema is the first gate, not the
  only gate).
- **Commands:**
  ```bash
  curl -s http://127.0.0.1:11450/api/tags | python3 -m json.tool
  python3 studio_service/image_forge.py --plan --brief "tactical squad game" --app SelfTest
  python3 studio_service/forge_pipeline.py --status
  ```
- **Acceptance:** `plan_assets` returns a real plan with `source`
  `ollama:<model>@http://127.0.0.1:11450` (not
  `deterministic_fallback`); the palette is model-produced, not the
  fallback; **markdown fences no longer appear in plan / palette / cue
  outputs against real Ollama** (this is the L1 live leg — the
  mock-Ollama tests prove the schema is sent; only a live run proves the
  fences are gone). If the model returns malformed JSON, note the exact
  failure — that is the P29 (robust parse) area, unbuilt in the
  P01–P45 wave (see the 4 Dec spec §S4).
- **Ports:** REST 8787, MCP `--http` 8790, Ollama 11450. The SSRF guard
  (A1 — landing in this run NOT verified from the §1 PR mapping) must
  reject `http://127.0.0.1:11450/api/tags` as a *fetched URL* — that is
  the guard working as designed; the Ollama client itself is not a
  fetched URL and is unaffected.

### 5.2 TCS bridge — DAW IPC 127.0.0.1:9450

- **Bridge:** `studio_service/tcs_audio_bridge.py` (DAW IPC
  `127.0.0.1:9450` → MCP → REST → NumPy −16 LUFS synth fallback).
  P08 threaded the SFX `kind` through all three transports; P24 added
  the randomizer/bus routing on the forge side.
- **Commands:**
  ```bash
  python3 studio_service/forge_pipeline.py --self-test
  # then inspect a forged audio pack manifest
  ```
- **Acceptance:** with TCS live, `synthesize_ui_sfx` /
  `synthesize_bgm_loop` return TCS-produced audio (engine field names
  TCS, not the NumPy fallback); the six SFX kinds arrive at TCS as six
  distinct categories (not all `ui_click` — the P08/B6 fix); the forged
  randomizer `.tres` files wrap the TCS WAVs exactly as they wrap the
  synth ones. With TCS down, the NumPy fallback still produces a
  complete pack (that path is already verified on the build VM).
- **Note:** B2's helper (§3.2) covers the TCS stdio child once built —
  the TCS child is one of the five production subprocess sites the
  helper adopts at. R29's async worker is the other TCS-adjacent leg
  (§3.17). The TCS book's split (−14 LUFS / −1.0 dBTP streaming, −16
  LUFS / −1.5 dBTP game SFX/VO) is the evidence for D2 (§2.2).

### 5.3 ComfyUI / cloud image API backends

- **Chain:** (`studio_service/image_forge.py`, `choose_backend`):
  ComfyUI → cloud API → Diffusers → procedural fallback. Defaults in
  the K2 draft: `COMFYUI_URL=http://127.0.0.1:8188`,
  `IMAGE_API_URL` passed at run time, never baked in.
- **Commands:** with ComfyUI (or the image API) up and `COMFYUI_URL` /
  `IMAGE_API_URL` set, forge a sprite pack with `backend="comfyui"`
  (or `"api"`).
- **Acceptance:** `generate_image` records `source` as the live backend
  (not `procedural_fallback(<error>)`); the emitted art is the
  backend's, and the pack manifest records it. With all backends down,
  the procedural fallback still produces a complete pack (that path is
  already verified on the build VM).
- **Known perf item (not a leg):** the ComfyUI poll loop (m11/R28 —
  audit plan; landing in this run NOT verified from the §1 PR mapping) polls at 0.25 s initially,
  backing off to 1 s after ~10 s; the PR's first step was a local-stub
  measurement because no live ComfyUI existed on the build VM. A live
  ComfyUI run should confirm time-to-first-image-pickup drops by up to
  ~0.75 s with timeout-path behavior unchanged.

### 5.4 Play Console upload (W2 release workflow's live half)

- After §6 (P44) lands and the W2 release workflow is applied (§7.3),
  upload the aligned AAB to a Play Console internal track and confirm
  it is accepted (no 16 KB / targeting error). This is the only leg
  that needs Glenn's Play account — do not attempt it without him.
- The W2 download-back verification (`gh release download` +
  `sha256sum -c`) is the CI half of this leg and runs without the Play
  account; the Play upload is the live half and is Glenn-side only.

## 6. Real Android export — P44 (UNTESTED — needs Godot 4.4+/4.5+ templates, SDK, keystore, Play account)

P44 is the S-spec's S1, carried forward from the 4 Dec spec. It is the
only P01–P45 plan that was spec-only at audit time and remains unbuilt:
no Godot, no Android SDK, no keystore, and no Play account exist on the
build VM. Do not attempt it there.

### 6.1 Current state

`studio_service/android_apk_bundle.py:441` —
`check_play_store_compliance()` computes the flag from a real checklist
and the bundle maker is listing-assets-only: it produces store-listing
assets (icon, feature graphic, screenshots) zipped together. It does NOT
produce an Android App Bundle, does NOT run zipalign, does NOT emit an
AndroidManifest, and does NOT configure release signing — so until P44
adds a real Android export, `play_store_compliant` is False. Tablet
screenshots: current Play guidance is 16:9/9:16 at 1080–7680 px. The
enforced sizes (1200x1920, 1600x2560 = 5:8) predate that guidance and are
kept as-is — P44 owns changing the enforcement — but the mismatch is
listed as a reason the bundle is not compliant.

`studio_service/android_apk_bundle.py:540` —
`generate_android_apk_package()` stages adaptive icons (`MIPMAP_SIZES`,
line 36: mdpi 48 / hdpi 72 / xhdpi 96 / …), a 1080×1920 title screen,
and screenshots, then zips them. There is no `export_presets.cfg`, no
`AndroidManifest.xml`, no Gradle invocation, and no `.aab` anywhere in
the repo. (Line numbers are from main `d6babf1` — re-verify them against
main `631cb84` at build time; the file has moved since.)

### 6.2 What to build

1. **Godot Android export preset.** Add `export_presets.cfg` at the repo
   root for the vault project (Godot 4.4+ format), Android preset,
   `export_path` under `generated_bundles/` (gitignored — never commit
   a built bundle), `package/unique_name` left as a placeholder the
   caller overrides per app. Set the project to the 16 KB rule: the
   export must produce a 16 KB-aligned AAB (see step 3).
2. **Export driver.** New function in
   `studio_service/android_apk_bundle.py`, e.g.
   `export_android_aab(app_name, package_id, project_dir, output_dir,
   keystore=..., ...)`, which:
   - stages a minimal Godot project (or uses the vault project itself)
     containing the forged pack (sprites, UI theme, audio, splash),
   - runs `godot --headless --export-release "Android" <out.aab>`
     (capture stdout/stderr; fail loud on non-zero exit — never
     swallow the error and return a success dict),
   - runs `zipalign -P 16 -f 4 <out.aab> <aligned.aab>` (or verifies
     the exporter's own alignment and re-aligns if needed),
   - runs `zipalign -c -P 16 4 <aligned.aab>` and records the result,
   - writes a verification report (e.g. `zipalign_report.txt`) next
     to the AAB.
   - Accepts the keystore path + alias via arguments/env, never
     hardcodes one, never writes secrets into the repo.
3. **16 KB template floor is 4.5, not 4.4 (PF4 / C-PF5 — VERIFIED).**
   16 KB page-size support landed in Godot **4.5** export templates
   (NDK r28b), per TacPlanShooter's own `export_presets.cfg` + the
   profiling book's Pack 9 matrix. WO-001 G8 says "template ≥ 4.4" in
   four places on branch `docs/wo-001-onboard-forge` (`:111-113`,
   `:141`, `:180`, `:212-213`) — filed as a spec-branch amendment in
   PF4 for Glenn's call, **not** silently applied here. Do NOT edit the
   `docs/wo-001-onboard-forge` branch. P44 must require **Godot 4.5+
   templates** for the 16 KB leg; the 4.4+ floor in the 4 Dec spec's
   S1 is superseded on this point. The vault itself has no
   `export_presets.cfg` (zero hits, Track 5 verified).
4. **Tablet sizes.** Change the enforced tablet screenshot sizes (lines
   49–50 in the 4 Dec numbering and the generator that renders them) to
   current Play guidance: 16:9/9:16, 1080–7680 px on the long edge.
   Update `check_play_store_compliance()` so the tablet check passes
   with the new sizes, and remove the "predates guidance" reason once
   the enforcement matches. (Decision already made by Glenn, recorded
   in the reconciliation brief: tablet sizes follow current Play
   guidance — change the enforcement, not just the checklist.)
5. **Wire the compliance flag.** `check_play_store_compliance()` must
   flip to True only when the real artifacts exist: an `.aab` file, a
   passing `zipalign -P 16` verification, an `AndroidManifest.xml` in
   the staged project, signing configured, listing assets valid, tablet
   screenshots current. Keep the existing check-item names
   (`aab_present`, `zipalign_16kb_verified`,
   `android_manifest_present`, `signing_configured`,
   `store_listing_assets_valid`, `tablet_screenshots_current_guidance`)
   — the pipeline self-test asserts exactly that set.
6. **Docs.** Update `docs/FORGE_MCP.md` (and any README Play Store
   claim) to describe the real export: prerequisites (Godot 4.5+
   templates, SDK, JDK 17, keystore), the command, and what
   `play_store_compliant` now means. Do not claim "Play Store-ready"
   anywhere the AAB path has not run.

### 6.3 Acceptance criteria

- `python3 studio_service/forge_pipeline.py --self-test` still passes
  (it asserts the six compliance check items and `play_store_compliant
  is False` for the listing-only path — update that assertion only if
  the self-test itself runs a real export; otherwise the listing-only
  path must keep returning False with reasons).
- A real export run produces an `.aab` that passes
  `zipalign -c -P 16 4 <file>.aab` (exit 0) and the compliance dict
  reports `play_store_compliant: true` with all six checks passed.
- Tablet screenshots are 16:9 or 9:16 at 1080–7680 px; the old
  1200×1920 / 1600×2560 (5:8) sizes are gone from the enforced set.
- No keystore, password, or `.aab` is committed to the repo
  (`git status` clean apart from the intended source files).

### 6.4 How to verify

```bash
# from the repo root, Godot 4.5+ + Android templates installed:
godot --headless --export-release "Android" generated_bundles/<app>/<app>.aab
zipalign -P 16 -f 4 generated_bundles/<app>/<app>.aab generated_bundles/<app>/<app>-aligned.aab
zipalign -c -P 16 4 generated_bundles/<app>/<app>-aligned.aab && echo ZIPALIGN_16K_OK
python3 tools/verify_assets.py          # must still print PASS failures=0
python3 -m unittest discover -s tests   # must still pass
```

Then §5.4 (Play Console internal-track upload, Glenn-side only).

## 7. Workflow pushes / browser applies (UNTESTED in CI — none of these files is live)

Root cause (VERIFIED, standing): the VM's GitHub token has no workflow
scope — GitHub rejects pushes to `.github/workflows/*` (tree creation
404s) and to `.github/actions/*`. Every file below is a draft under
`~/workspace/your_files/` for Glenn to apply via browser, or to push
from a laptop / token that has workflow scope. Until applied, none of
these gates runs in CI; the same steps were run locally on the PR
branches and are recorded in the PR bodies. **Do not attempt to push
these from the VM — the 404 is a hard stop, not a retry prompt.**

Shared conventions (all drafts): SHA-pinned actions per the Pack 3 §3.2
SHA rule (tags can be silently moved) —
`actions/checkout@11d5960a326750d5838078e36cf38b85af677262` (v4),
`actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065` (v5),
`actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02` (v4),
all re-verified real 4–5 Dec 2026. Dependabot bumps these; the VM cannot
maintain them (token scope) — see G4 (§3.6). Python 3.12 everywhere
(build VM is 3.12.3). Single-job, no matrix (the 2,000 min/month cap,
reset Dec 1, 2026, rules out a multi-OS matrix for pure-Python jobs).
`set -o pipefail` in every tee step so a failing tool still fails its
step. Failure-log artifact, `retention-days: 7`.

### 7.0 Apply order (read this first)

1. **G6 composite action first** (§7.6) — the file
   `.github/actions/setup-python-forge/action.yml` must exist on the ref
   before, or in the same commit as, the workflows that call it. A
   workflow calling `./.github/actions/setup-python-forge` fails if the
   action path does not exist on that ref. Land the action file first
   (or together), then the three workflow drafts.
2. **forge-check v2** (§7.1) and **generate-assets v2** (§7.2) — the two
   live-path workflows. Generate-assets replaces the live file; K1's
   one-line addition is the only K1 change to the live file.
3. **release.yml** (§7.3) — after forge-check (it reuses the gate shape)
   and after W1 (it publishes the `SHA256SUMS.txt` W1 emits — W1 merged
   as #87, so this leg is satisfied).
4. **Benchmark workflow** (§7.4) — independent; applies any time after
   the R2 harness (merged).
5. **PF3 headless gate** (§7.5) — LAST, and only after D13 is decided
   and K2's files are placed (§8). Do not enable it before then.
6. **S6 gate steps** (§3.11) — a later edit to the forge-check draft,
   after S1 + D15 land. Not part of this wave.

Browser paths (per the draft headers): repo → Actions → New workflow →
paste the file → Commit (forge-check, release, benchmark, PF3); for
generate-assets, repo → Actions → select "Generate Asset Vault" → edit
the workflow file → paste → Commit; for the G6 action, repo → Add file →
Create new file → path `.github/actions/setup-python-forge/action.yml` →
paste → Commit. Or push from a laptop / token with workflow scope.

### 7.1 forge-check v2 — `.github/workflows/forge-check.yml` (draft)

- **Draft file:** `~/workspace/your_files/godot4-asset-vault-forge-check-workflow.yml`
  (166 lines, VERIFIED read). Target path: `.github/workflows/forge-check.yml`.
  New file — no live forge-check workflow exists.
- **What it contains (11 steps):** checkout (SHA-pinned v4) → G6
  composite setup (`uses: ./.github/actions/setup-python-forge`,
  defaults) → `py_compile` all of `tools studio_service tests` →
  **G5 leak-scan step** (`python3 tools/leak_scan.py`, fails the run on
  a planted secret/API-key token in tracked files; stdlib-only, no
  install step; runs right after py_compile, before the test legs) →
  MCP self-test (`python3 tools/audio_studio_mcp_server.py --self-test`,
  step `timeout-minutes: 10`, K1) → offline unit tests (`python3 -m
  unittest discover -s tests -v`) → `verify_assets.py` → pack catalog
  check (`tools/build_pack_catalog.py --check`) → ruff
  (`ruff check tools studio_service tests`) → upload failure logs
  (`if: failure()`, retention 7 days) → `GITHUB_STEP_SUMMARY` (`if:
  always()`).
- **Triggers:** `pull_request` + `push` (all branches) +
  `workflow_dispatch`. No paths filter, deliberately — `verify_assets.py`
  covers `.md` files, so a docs-only push can break the gate.
  Concurrency group `forge-check-${{ github.ref }}`, cancel-in-progress.
  `permissions: contents: read`. No matrix, deliberately.
- **K1 applied:** job `timeout-minutes: 15`; step 10 min on the MCP
  self-test (measured ~107 s; 10 min ≈ 5.6×). Caveat in §10.
- **G6 applied:** the setup-python + install steps moved to the
  composite action; checkout stays inline (persist-credentials differs
  per workflow).
- **Known gaps in the draft (VERIFIED by reading the file):**
  - `runs-on: ubuntu-latest` — the W2d runner pin to `ubuntu-24.04`
    was applied to the release draft but **NOT** to this file. Apply
    the pin when Glenn applies the draft, or file it as a follow-up.
  - ruff is installed **UNPINNED** (`pip install ruff`). No verified
    ruff version exists on the build VM (ruff is not installed there);
    pin it once a version is recorded from a green run.
  - The v1 draft's "expected-red" note is DELETED — P13/P14 landed, so
    this gate should go GREEN on its first hosted run. Expected state on
    main at audit time: verifier PASS failures=0, 227 tests OK, MCP
    self-test PASSED (6 requests, 20 tools), pack catalog 6/6.
    Re-baseline the test count (555) at first hosted run.
- **Acceptance:** YAML-valid after Glenn applies it; first hosted run
  green on main; a planted `ghp_` token in a scratch file fails the
  leak-scan step (G5 acceptance); `gh workflow view` parses.

### 7.2 generate-assets v2 — `.github/workflows/generate-assets.yml` (draft replacing the live file)

- **Draft file:** `~/workspace/your_files/godot4-asset-vault-generate-assets-workflow.yml`
  (114 lines, VERIFIED read). Target path:
  `.github/workflows/generate-assets.yml` — this REPLACES the live file.
- **Live file state (VERIFIED in the clone):** still tag-pinned
  (`actions/checkout@v4`, `actions/setup-python@v5`), still Python 3.11,
  still `pip install pillow` unpinned. The v2 draft is unapplied.
- **What changes vs live:** SHA pins (same three pins as §7 intro);
  concurrency group (`generate-assets-${{ github.ref }}`,
  cancel-in-progress — a superseded bootstrap run is discarded; the
  commit step is idempotent, so a cancelled run loses nothing); G6
  composite call with `cache: ""` + `requirements: "Pillow==10.2.0"`
  (keeps the old no-cache, Pillow-only behaviour); K1 job
  `timeout-minutes: 30` on `build-assets`; Python 3.11 → 3.12; Pillow
  pinned to `Pillow==10.2.0` (was unpinned; audit m27); commit message
  made honest (the old message claimed the run "populate[s] initial 2D
  textures..." on every regeneration).
- **What does NOT change, deliberately:** paths filter (already correct
  — runs only when `tools/bootstrap_vault.py` or itself changes, or on
  manual dispatch; docs-only pushes already skip it); `permissions:
  contents: write` — REQUIRED, the workflow commits generated assets
  back (Pack 3 §3.2 rule: write only where the job writes); no
  `pull_request` trigger, by design (it commits to main, so it must run
  on push; forge-check is the PR gate); no retention-days (no artifacts
  uploaded); single `ubuntu-latest` job, no matrix; zero `${{
  github.event.* }}` interpolations in run blocks (no script-injection
  hole, Template 3 audit 4 Dec 2026).
- **Do NOT apply `persist-credentials: false` to this file** (W2e
  deliberate exception): its job pushes generated assets back with the
  checkout token; the flag would break the commit-back push.
- **K1 note:** bootstrap's runtime was never baselined on the build VM
  (it writes into the tree, so it could not run under the audit's
  read-only constraint). The 30 min job cap is the plan's value;
  **confirm it against CI run history** after the first hosted runs and
  tighten it once a baseline exists.
- **Acceptance:** YAML-valid after Glenn applies it; a push touching
  `tools/bootstrap_vault.py` regenerates and commits assets with the
  honest message; no asset changes → clean "No asset changes" exit.

### 7.3 release.yml — W2 (draft, 16 steps)

- **Draft file:** `~/workspace/your_files/godot4-asset-vault-release-workflow.yml`
  (286 lines, VERIFIED read). Target path: `.github/workflows/release.yml`.
  New file — the repo had no release.yml, no published release, no
  download-back verification, no signing config (audit w2).
- **Step count (VERIFIED by counting the file): 16 named steps.** The
  run record's "17 steps" does not match the file as written — one step
  is unaccounted for; do not cite 17. Steps: checkout
  (`persist-credentials: false`, W2e) → G6 composite setup (defaults) →
  fail-fast if the tag already has a release → py_compile → MCP
  self-test (step `timeout-minutes: 10`) → offline unit tests → verify
  assets → verify pack catalog → ruff → build one procedural forge
  bundle (step `timeout-minutes: 5`) → stage release assets +
  `SHA256SUMS.txt` → attest build provenance (W2b, tag pushes only) →
  publish GitHub Release (tag pushes only) → download back and verify
  (tag pushes only) → upload failure logs → summarize.
- **Triggers:** tag push `v[0-9]+.[0-9]+.[0-9]+*` (W2a tight pattern —
  rejects `vx.y.z`) + `workflow_dispatch` (dry run: gate + build run,
  nothing published). Concurrency group `release-${{ github.ref }}`,
  **cancel-in-progress: false** (never cancel a publish mid-flight).
  `permissions: contents: write, id-token: write, attestations: write`
  (W2b — SLSA build-provenance attestation; this is provenance, not
  signing — there is still no signing step and no signing decision).
  Runner pinned `ubuntu-24.04` (W2d).
- **What it does:** runs the Forge Check gate (same steps as forge-check
  v2 — same SHA pins, same Python 3.12, same gate steps, no duplication),
  builds ONE procedural forge bundle (`--backend procedural`, explicit —
  `auto` would probe for Ollama/ComfyUI/TCS that do not exist on the
  runner; brief "tactical game starter pack", app
  `SovereignForgeRelease`, package `com.sovereign.forgerelease`, genre
  tactical), publishes the ZIP + `forge_manifest.json` +
  `SHA256SUMS.txt` (forge-emitted since W1 merged, PR #87 — the staging
  step copies the forge-emitted file and FAILS if it is absent) +
  `LICENSE` + `THIRD_PARTY_LICENSES.md` + `sbom.json` (guarded — staged
  only if present; S1 has not landed, §3.8; delete the guard once S1
  lands), attests the published ZIP + manifest with SLSA provenance
  (`actions/attest-build-provenance@c074443f1aee8d4aeeae555aebba3282517141b2`,
  SHA verified real), then downloads the published assets back and
  verifies with `sha256sum -c` (Pack 8 rule 9). The gate fails the
  release when the verifier fails: publish steps run only after every
  gate step passes. Never mutate an existing tag — the guard step fails
  fast if the tag already has a release, and `gh release create
  --verify-tag` (W2c) refuses a tag pointing at an unexpected commit.
  Ship a new patch version instead.
- **Explicitly NOT included:** any cmake/ctest/VS-generator step (no
  MSVC build exists — the book's workflow examples pin windows-latest +
  Visual Studio 17 2022; today's windows-latest is the VS 2026 image,
  so the VS generator pin fails on current runners; this workflow is
  Linux-only); any Windows job (Linux-only until D9 decides the
  `--onedir` build); any signing step (no signing decision — the W2b
  attestation is provenance, not signing).
- **K1 applied:** job `timeout-minutes: 30`; step 10 min self-test
  (measured ~107 s), step 5 min forge-build (measured 35–110 s; this run:
  forge full ~21 s).
- **G6 applied:** setup-python + install moved to the composite action
  (defaults); checkout stays inline (`persist-credentials: false`).
- **W2a–W2f amendments (all applied in the draft — VERIFIED by reading
  the file):** W2a tight tag pattern; W2b attestation + permissions;
  W2c `--verify-tag`; W2d pinned runner `ubuntu-24.04`; W2e
  `persist-credentials: false`; W2f license files + guarded sbom.json.
- **Acceptance:** YAML-valid; `gh workflow view` parses after Glenn
  applies it; a tag push produces a Release whose downloaded ZIP hash
  matches the local build; the gate fails the release when the verifier
  fails (demonstrate with a deliberately broken tag on a scratch repo or
  by dry-running the gate steps). Live half: §5.4 (Play Console upload).

### 7.4 Benchmark workflow — R2 CI job (draft)

- **Draft file:** `~/workspace/your_files/godot4-asset-vault-benchmark-workflow.yml`
  (122 lines, VERIFIED read). Target path:
  `.github/workflows/benchmark.yml`. New file.
- **What it does:** runs the merged R2 stdlib unittest benchmark harness
  (no pytest, no pytest-benchmark — the pytest-benchmark acceptance is
  deferred to test-runner decision D12, §2); runs the harness end to end
  (`python3 tools/run_benchmarks.py --reps 3 --forge-reps 1`) and uploads
  the QA-M15 results JSON (`docs/qa/runs/<date>_<sha>.json`) as a build
  artifact (retention 30 days); PR gate: median-of-3 regression > 20%
  vs the committed baselines fails the job (Pack 9 §9.2; the book's
  unreconciled threshold spread 15%/20%/20–25% is recorded as 20% PR
  gate, 15% nightly-trend alert — nightly `schedule` runs use
  `--threshold 15`).
- **Triggers:** `pull_request` + `push` to `main` on paths
  (`studio_service/benchmark.py`, `loudness.py`,
  `android_apk_bundle.py`, `forge_pipeline.py`, `foundry_config.py`,
  `tools/run_benchmarks.py`, `tools/verify_assets.py`,
  `tests/test_benchmark_harness.py`) + nightly `cron: '0 3 * * *'` +
  `workflow_dispatch`. `permissions: contents: read`. Job cap 30 min,
  harness step cap 15 min (full forge leg is minutes-scale: 33.35 s
  profiled baseline, 106.93 s self-test single run on the audit VM).
- **Discrepancies vs the other drafts (VERIFIED by reading the file —
  flag, do not silently fix):** this draft uses **tag-pinned** actions
  (`actions/checkout@v4`, `actions/setup-python@v5`,
  `actions/upload-artifact@v4`), NOT the 40-char SHA pins the other
  three drafts use; and it does **not** use the G6 composite action
  (it has its own setup-python + `pip install -r requirements.txt`
  steps). If D11 adopts SHA pinning, re-pin this file and switch it to
  the composite before applying — or apply as-is and file the re-pin as
  a follow-up. Do not present it as SHA-pinned.
- **Acceptance:** YAML-valid after Glenn applies it; `python3 -m unittest
  tests.test_benchmark_harness -v` passes in CI; a >20% median
  regression fails a PR run; the results JSON uploads as an artifact.

### 7.5 Godot headless gate workflow — PF3 (draft; DO NOT ENABLE until D13)

- **Draft file:** `~/workspace/your_files/godot4-asset-vault-godot-headless-gate-workflow.yml`
  (256 lines, VERIFIED read). Target path:
  `.github/workflows/godot-headless-gate.yml`. New file.
- **D13 GATE — read before applying:** PF3 is gated on D13's image half
  ("same image or sibling image?" for the Godot stage). The draft is
  ready to apply NOW, but the gate must NOT be enabled until D13 is
  decided:
  - If D13 keeps the Godot stage inside `Dockerfile.forge` (K2's draft
    as written), apply this file as-is: the build step runs
    `docker build -f Dockerfile.forge --target godot-runner`.
  - If D13 splits the stage out into a sibling image
    (`Dockerfile.godot`, same base, same COPY set — see the K2 draft's
    "Sibling-image alternative" note), change ONE line in the build
    step: drop `--target godot-runner` and point `-f` at
    `Dockerfile.godot`.
  Until D13 is decided, do not merge/enable this workflow: a build
  against an undecided image shape would gate on the wrong artifact.
- **Prerequisites (apply first, in order):** (1) K2's draft files at the
  repo root: `Dockerfile.forge` + `.dockerignore.forge` (applied as
  `.dockerignore`, or left as `.dockerignore.forge` — the build step
  copies it into place if no `.dockerignore` exists). Without them the
  docker build step has no Dockerfile and fails fast. (2) D13 decided.
- **What it does:** runs inside the K2 image's Godot stage
  (`godotengine/godot:4.4-stable` headless — the S2 spec's floor is
  Godot 4.4+ headless; the workflow never names a Godot version itself,
  it builds whatever the K2 file pins; note PF4/C-PF5: the 16 KB
  export-template floor is 4.5 — bump the tag in `Dockerfile.forge` to
  `4.5-stable` when the vault's contract moves past 4.4):
  `godot --headless --import` on the vault project → S2 legs via the
  load-check helper → `--quit-after 300` on the showcase scene (the
  project main scene, `res://showcase/vault_gallery.tscn`). The
  load-check helper is GENERATED by a CI step (heredoc, S2.7 skeleton)
  into `generated_bundles/scratch_load_check.gd` — NEVER committed as
  `tools/godot_load_check.gd` — and deleted by the cleanup step. The gate
  scans Godot's output for `SCRIPT ERROR` / `ERROR` lines: exit code
  alone is INSUFFICIENT (Godot exits 0 even when scripts fail to parse,
  C-PF3 — the scan grep IS the gate). NEVER benchmarks GPU time in
  `--headless` (dummy renderer, 0 GPU cost). No `.godot/` or new
  `.import` files are committed by the run: no commit/push step at all,
  throwaway checkout, final step fails the run if any TRACKED file was
  modified.
- **Coverage (honest boundary, per the draft header):** the load-check
  step covers the S2 legs that load TRACKED resources — S2.3
  (`tactical_hud_theme.tres`), S2.4 (`audio_bus_layout.tres`), S2.6
  (ShaderMaterial `.tres` files + both showcase scenes). The
  forged-output legs (S2.1/S2.2 sprite packs, S2.5 forged splash scene)
  need a forge-generation step with a Python environment first; they
  stay local-model-spec legs run from the laptop until that step is
  added — they are NOT silently claimed here. The showcase soak covers
  the main scene; the expansion-showcase scene is load-checked, not
  soaked.
- **Timeouts (K1 values, plan values — NOT measured on a hosted
  runner):** job 30 min; step 10 min on each of the three Godot steps
  (import, load-check, showcase soak). The docker-build step carries no
  step cap (first pull of the Godot image is unbounded work) and is
  bounded by the 30 min job cap instead.
- **Conventions:** SHA-pinned actions (checkout + upload-artifact, same
  pins as §7 intro); NO G6 composite action (the Godot job needs no
  Python setup — everything runs inside the K2 godot-runner image);
  failure-log artifact, retention 7 days, `set -o pipefail`; QA D15
  results-JSON convention NOT applied here (the PF3 plan does not name
  it); concurrency + `permissions: contents: read`; no paths filter,
  deliberately (an asset change anywhere can break the headless import).
- **Acceptance (PF3 plan):** YAML-valid; a deliberately broken `.tres`
  fails the gate (the output scan catches it — demonstrate with a
  scratch run after applying); the S2 legs pass on main; no `.godot/`
  or new `.import` files are committed by the run.
- **Never run on the build VM:** no Godot binary there — the draft was
  written, YAML-parsed, and never executed here. Its first run is
  Glenn-side / CI-side.

### 7.6 Setup composite action — G6 (draft; apply FIRST)

- **Draft file:** `~/workspace/your_files/godot4-asset-vault-setup-composite-action.yml`
  (95 lines, VERIFIED read). Target path:
  `.github/actions/setup-python-forge/action.yml`. New file. **This file
  must exist on the ref before, or in the same commit as, the workflows
  that call it** (§7.0).
- **What it is:** the shared setup preamble the repo's workflows repeat
  (setup-python + pip cache + install of the pinned requirements), as
  one reusable composite action, so forge-check, generate-assets, and
  release each call it instead of duplicating ~10 lines (Plan G6, Pack 7
  §7.1 DRY step). Pins mirrored exactly from the three draft workflows:
  `actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065` (v5),
  Python 3.12, `requirements.txt` pins (`numpy==1.26.4`,
  `Pillow==10.2.0`). Inputs: `python-version` (default `"3.12"`),
  `cache` (default `"pip"`; pass `""` to disable), `requirements`
  (default `"-r requirements.txt ruff"`).
- **What it is NOT:** checkout is NOT part of this composite, by design
  — the three workflows' checkout steps differ in
  `persist-credentials` (release sets `persist-credentials: false`,
  W2e; the others do not), and composites cannot call
  `actions/checkout` cleanly across those needs. Each workflow keeps its
  own checkout step, then calls this action. **Pip shape ONLY. No `uv`
  anywhere in this file — the uv half waits on decision D10
  (undecided). Do not add uv here.**
- **Call sites (already edited in place in the three draft files —
  VERIFIED by grep during this spec write):**
  - forge-check draft: `uses: ./.github/actions/setup-python-forge`
    (defaults: Python 3.12, cache pip, `-r requirements.txt ruff`).
  - release draft: same defaults.
  - generate-assets v2: `with: cache: ""`, `requirements:
    "Pillow==10.2.0"` (no cache: single-package install, nothing for
    the pip cache to key on).
- **Caveat (same as forge-check):** ruff is installed UNPINNED. No
  verified ruff version exists on the build VM; pin it once a version is
  recorded from a green run.
- **Acceptance:** all three workflows pass with the composite; the setup
  preamble is one `uses:` line per workflow; no `uv` anywhere in the
  composite (D10 undecided).

### 7.7 Workflow timeouts doc — K1 (already applied to the drafts)

- **Draft file:** `~/workspace/your_files/godot4-asset-vault-workflow-timeouts.md`
  (168 lines, VERIFIED read). This is a doc, not a workflow — it records
  the exact lines + placement for K1's caps. **The caps are already
  edited into the three draft files in place** (VERIFIED by grep:
  `timeout-minutes` lines present in forge-check, generate-assets, and
  release drafts; `grep setup-python-forge` confirms the G6 `uses:` line
  survived in all three). Glenn does not need to apply K1 separately —
  applying the drafts applies K1. Keep this doc as the derivation record.
- **Values:** forge-check job 15 min, MCP self-test step 10 min;
  generate-assets job 30 min, no step caps; release job 30 min, MCP
  self-test step 10 min, forge-build step 5 min. Derivation: MCP
  self-test measured ~107 s (10 min ≈ 5.6×); release forge-build measured
  35–110 s (this run: forge full ~21 s; 5 min ≈ 2.7–8.6×); full unittest
  suite (227 tests) measured ~200–1100 s depending on load; `verify_assets`
  ~0.8 s warm. Every cap is ~3–6× its step's measured runtime, except
  where noted in §10.
- **Verification done on the build VM (6 Dec 2026):** all three edited
  draft files parse with `python3 -c "yaml.safe_load(open(...))"` —
  PASS (jobs: `forge-check`, `build-assets`, `release`);
  `grep timeout-minutes` returns exactly the lines above — no other
  timeout lines, no duplicates. Nothing was pushed, no branch or PR was
  created, nothing in the repo clone (including `.github/`) was touched.
  The full test suite was not run for this plan (no code changes).
- **Acceptance:** YAML-valid after Glenn applies the drafts; a
  deliberately hung step (`sleep 999`) is killed at its cap instead of
  running to GitHub's 360-min default (demonstrate once on a scratch
  branch after applying); no cap is below 3× its step's measured runtime
  (holds for both step caps; see the §10 caveat for the forge-check
  *job* cap under the 1100 s worst-case suite time); live
  `generate-assets.yml` job cap confirmed against CI run history once
  hosted runs exist (bootstrap baseline still owed).

## 8. K2 / K3 — Docker (UNTESTED — Docker absent on the build VM)

- **Environment fact (VERIFIED during this spec write):** `docker:
  command not found`, exit 127. No image build or run acceptance has
  ever been executed for this repo. Everything below is spec + draft
  files, verified by reading only.

### 8.1 K2 — Forge image spec (draft files exist; placement is Glenn's call)

- **Draft files:** `~/workspace/your_files/Dockerfile.forge` (224 lines,
  VERIFIED read) + `~/workspace/your_files/.dockerignore.forge` (2,431
  bytes, VERIFIED read). Target: repo root as `Dockerfile.forge` +
  `.dockerignore` (or left as `.dockerignore.forge` — the PF3 build step
  copies it into place if no `.dockerignore` exists). The files are not
  workflow files, so they could also land via a normal PR once Glenn
  approves the spec.
- **Shape (Pack 1 multi-stage, `python:3.12-slim` throughout — the
  vault's verified version, build VM 3.12.3; NOT the hub's
  `python:3.14-slim`, audit C-K6):**
  - Stage 1 `builder`: `pip wheel` numpy + Pillow from
    `requirements.txt` (`# syntax=docker/dockerfile:1.7` as line 1,
    `--mount=type=cache,target=/root/.cache/pip`, NO `--no-cache-dir`
    where the cache mount is used).
  - Stage 2 `forge` (DEFAULT target): non-root `USER appuser`,
    wheels-only install (no build-essential — both deps ship cp312
    wheels), `COPY` only what the forge reads at runtime (`tools/`,
    `studio_service/`, `requirements.txt`, `packs.json`, `vendor/` —
    audit the read set in the PR; `generated_bundles/` is output, never
    baked in). Exec-form CMD `["python", "-m",
    "studio_service.vault_rest_api", "--host", "0.0.0.0", "--port",
    "8787"]` (REST is the default entrypoint; the MCP server runs via
    an override command, `python tools/audio_studio_mcp_server.py`,
    since `tools/` is not a package). `EXPOSE 8787` only — 8790 (MCP
    `--http`) is intentionally NOT exposed: no auth until R7, stdio via
    `docker exec` is the container's MCP surface. `VOLUME ["/data"]`;
    `VAULT_OUTPUT_DIR=/data/generated_bundles`. No `HEALTHCHECK` (K3's
    smoke test hits `/health` from the runner).
  - Stage 3 `godot-runner` (S2-runner variant, Track 14 amendment):
    `godotengine/godot:4.4-stable` headless, selected only with
    `--target godot-runner` (a plain `docker build` never pulls Godot).
    Copies the project tree the import needs (`project.godot`,
    `addons/`, `audio/`, `showcase/`, `tacplanshooter/`,
    `tacplanshooter_hd/`, `pathfinder_god_hd/`,
    `sovereign_nodes_hd/`, `themes/`, `tools/`, manifests). Does NOT
    install the forge's Python deps. Whether this stays a stage in this
    file or becomes a sibling `Dockerfile.godot` is D13's sub-question.
- **Env:** `VAULT_API_HOST` / `VAULT_API_PORT`, `VAULT_API_KEY`
  (secret — passed at run, never baked in), `IMAGE_API_URL`, TCS /
  Ollama / ComfyUI endpoints as env vars (Linux image cannot use the
  Windows defaults). Run example in the draft header: `docker run
  --rm -d -p 127.0.0.1:8787:8787 -v vault-bundles:/data -e
  VAULT_API_KEY="$(cat ~/.vault_api_key)" -e
  VAULT_OUTPUT_DIR=/data/generated_bundles -e
  TCS_API_URL=http://host.docker.internal:8000 -e
  COMFYUI_URL=http://host.docker.internal:8188 -e
  LOCAL_LLM_URL=http://host.docker.internal:11450 --log-opt
  max-size=10m --log-opt max-file=3 --stop-timeout 30 vault-forge:dev`,
  then `curl -s http://127.0.0.1:8787/health`. Publish 8787 to
  `127.0.0.1` only on the host; do NOT publish 8790 by default.
- **`.dockerignore.forge`:** `.git`, `.env` (+ `*.env`, `*.key`,
  `*.pem`, `*secret*`, `*credentials*`), `generated_bundles/`,
  `*.db` / `*.sqlite*`, `.godot/`, `__pycache__` / `.venv`, `docs/`,
  `tests/`, `*.md`, `.github/`, editor/OS scratch, plus
  `Dockerfile.forge` / `.dockerignore.forge` themselves.
- **Known containerization blockers (k2 — designed around, not fixed
  here):** (1) **No SIGTERM handler in either server** — zero `signal.`
  hits repo-wide; both `main()`s catch `KeyboardInterrupt` only
  (`vault_rest_api.py:342-346`, `audio_studio_mcp_server.py:318-323`),
  so `docker stop` kills a mid-forge run with no drain and no WAL flush
  (the R29 lease is the recovery once it exists; until then a killed
  forge is a lost forge and the client retries). `STOPSIGNAL` +
  `--stop-timeout 30` give the handler room to work once it exists; they
  do not create it. (2) **Windows-path reality** — `tcs_repo_dir`
  defaults to `C:\Toxic Creationz Studio` on Windows and `""` on POSIX
  (`foundry_config.py:84`), so a Linux image must take the endpoints as
  env vars, not defaults — the image is a different deployment shape
  from the laptop run.
- **Acceptance (K2):** `docker build -f Dockerfile.forge .` succeeds;
  the image runs the REST API and answers `/health` on a mapped port; a
  procedural forge run inside the container produces a ZIP + manifest
  identical in shape to a bare-metal run; `docker stop` terminates
  within the grace period without a corrupt output (no partial ZIP at
  the deliverable path once R20/R21 land — until then, the residual is
  noted in the spec, not hidden); the image contains no `.env`, no
  `*.db`, no `.git` (verify with `docker history` + a file listing).
  **Sequencing note:** after R20/R21 (atomic writes) so a killed forge
  cannot leave a partial deliverable; the spec is writable before them
  with the residual noted. Whether R20/R21 landed in this run is NOT
  verified from the §1 PR mapping — re-verify before running the
  acceptance.
- **First-run commands (laptop, once Docker exists):**
  ```bash
  docker build -f Dockerfile.forge -t vault-forge:dev .
  docker run --rm -d --name vault-forge -p 127.0.0.1:8787:8787 \
    -v vault-bundles:/data -e VAULT_API_KEY="$(cat ~/.vault_api_key)" \
    vault-forge:dev
  curl -s http://127.0.0.1:8787/health
  docker build -f Dockerfile.forge --target godot-runner -t vault-godot-runner:ci .
  ```

### 8.2 K3 — Forge-image CI job (D13)

See §3.5 for the full plan. K3's deliverable (a draft workflow file at
`~/workspace/your_files/godot4-asset-vault-forge-image-workflow.yml`)
**does not exist yet** — it is written only after D13 is decided. GHCR
publish is gated on D13: `push: false` + `load: true` on PRs; push to
GHCR only on tags, and only if D13 approves publishing. Do not invent
the file from the plan text and apply it — the plan names exact SHA pins
(checkout `11bd7190…` v4.2.2, setup-buildx-action `b5ca5143…` v3.10.0,
build-push-action `26343531…` v6.18.0) that must be re-verified at build
time.

## 9. L2 live leg — real torch/diffusers load (UNTESTED)

- **What merged (#104, `38406f4`):** L2 — pin the Diffusers model
  revision + record the weight digest. `revision=<pinned commit SHA>`
  passed to `AutoPipelineForText2Image.from_pretrained` (default
  `stabilityai/sdxl-turbo`; the env override `LOCAL_DIFFUSERS_MODEL`
  must accept a `model@revision` form or a separate
  `LOCAL_DIFFUSERS_REVISION` env — the PR picked one; check the PR
  body for which); the resolved revision + the HF cache digest recorded
  in the image meta returned by `generate_image` (alongside the existing
  `model_id`). Mock tests prove the pinned revision is passed on every
  `from_pretrained` call; a changed upstream `main` can no longer change
  forge outputs.
- **Pinned revision (VERIFIED from the task record — re-verify against
  the merged code before running the leg):**
  `71153311d3dbb46851df1931d3ca6e939de83304` (`stabilityai/sdxl-turbo`
  main head at pin time).
- **Environment fact (VERIFIED during this spec write):** torch /
  diffusers are **not installed** on the build VM (`python3 -c "import
  torch"` fails), and **no weights were downloaded**. The live leg was
  never run here.
- **Live leg (laptop, GPU or CPU torch + diffusers installed):**
  ```bash
  python3 -c "import torch, diffusers; print(torch.__version__, diffusers.__version__)"
  # then run a real image generation through the forge with backend="diffusers"
  # (or the default chain with ComfyUI/API down) and inspect the image meta:
  # it must carry revision 71153311d3dbb46851df1931d3ca6e939de83304 + the HF cache digest.
  ```
- **Acceptance:** a real `from_pretrained` load against the pinned
  revision succeeds; the image meta carries revision + digest; pointing
  the pin at an older commit in a scratch run changes nothing else
  (already covered by mock tests — the live leg proves the weights
  actually load and the digest is real, not mocked). If the upstream
  `main` has moved since the pin, the pin still resolves — that is the
  point of the pin; record the upstream head at leg time for the record.
- **License half:** the revision pin is L2; the license record is S3
  (§3.9, gated on D16). Do not conflate them — L2 proves the pin works,
  S3 proves the license is recorded.

## 10. What failed in this run (exact errors, from the run record)

These are recorded so the local model does not re-discover them as new
failures. Causes marked UNIDENTIFIED were not identified in the run
record supplied to this spec — do not invent a cause.

- **R3 first full-suite run FAILED (`errors=1`), cause UNIDENTIFIED.**
  Plan R3 (stdio protocol hardening, M1 + m6) merged; the first
  full-suite run after it failed with `errors=1` and the error was not
  identified in the run record. Before trusting the R3 area, re-run the
  full suite on main `631cb84` and, if the error reproduces, capture the
  failing test name + traceback — do not assume it was the R3 code.
- **R21 baseline FAILED (`errors=3`), cause UNIDENTIFIED.** Plan R21
  (atomic JSON/text deliverables, m15 slice 2) merged; its baseline run
  failed with `errors=3`, unidentified in the run record. Same
  instruction: re-run, capture names + tracebacks.
- **Known flakes — triaged in Q8's runbook, do not re-triage from
  scratch:**
  - `test_http_body_over_1mib_is_413` — `BrokenPipeError` race.
  - `test_status_endpoint_under_blackhole_fixture` — timing flake.
  Both are recorded in `docs/testing.md` (merged #101). Quarantine
  procedure per the runbook (skip + issue + owner + re-run count; never
  silently retry in CI). The 24h SLA citation is split: workspace rule
  for red builds generally, book (v1.2 QA-M15) for the flake leg only
  (§3.7).
- **W3 broke 3 tests; fixed by #90 (`ef5c8f5`).** W3 (PyInstaller
  `--onedir` spec: `forge-services.spec`, `pack_cues` frozen dispatch,
  `VAULT_OUTPUT_DIR`/`VAULT_ROOT` env override) broke 3 tests on its
  first landing; #90 repaired them and merged. The W3 *spec* is merged;
  the W3 *shipping half* (Windows job in release.yml, signing route, any
  distribution) is still gated on D9 (§2). The frozen smoke test runs on
  Windows (Glenn's laptop or a future windows-latest job) — it cannot
  run on the Linux VM.
- **G5's self-clean follow-up #98 (`c4592b0`).** G5 (leak-scan gate)
  landed with a self-clean follow-up PR #98. The script half
  (`tools/leak_scan.py`) is merged; the CI step lives only in the
  forge-check draft (§7.1) until Glenn applies it.
- **GitHub rate-limit block at R27, reset 21:13:53 UTC 6 Dec 2026.**
  The run hit the GitHub API rate limit during the R27 leg; the reset
  was 21:13:53 UTC 6 Dec 2026. If a later leg hits a rate limit, stop
  and wait for the reset — do not work around it with a second token or
  by hammering the API. (The 4 Dec spec records an earlier, separate
  rate-limit hit: 5 Dec 2026 00:30 UTC while pushing P23.)
- **K1 caveat — 15-min forge-check job cap vs worst-case ~1100 s suite
  run under load (flagged, not hidden).** The suite's worst case this
  run was ~1100 s (18.3 min) under load. A job that slow plus the ~107 s
  self-test plus ~2 min of other steps totals ~21 min, which would trip
  the 15 min job cap even though nothing hung. The 15 min value is the
  plan's named value and is what was applied to the draft — it is right
  for typical (~200 s) runs and for the audit-time measurements. **If
  the first hosted forge-check runs approach the cap, raise the job cap
  to 30 min** (same as the other two jobs) rather than weakening the
  step caps. The step-level caps (10 min self-test) are unaffected by
  this caveat.
- **Release draft step count:** the run record says 17 steps; the file
  as written has **16 named steps** (VERIFIED by counting
  `godot4-asset-vault-release-workflow.yml`). One step is unaccounted
  for — see §12.
- **Forge-check W2d gap:** the runner pin to `ubuntu-24.04` was applied
  to the release draft but NOT to the forge-check draft (§7.1).

## 11. Handbook merges #48–#60 + #103 (separate worker — status only)

As of **6 Dec 2026, 23:29 CST** (VERIFIED via `gh pr list --state open`,
all DRAFT). A separate worker is merging these in parallel; this spec
assumes nothing about their outcome. Do not build anything that depends
on a handbook PR having merged — re-check live before citing one.

| PR | Title (as listed) | Branch |
|----|-------------------|--------|
| #48 | docs(handbooks): add Performance Profiling 10-Pack Masterbook | `docs/handbooks-performance-profiling-2026-12-04` |
| #49 | docs(handbooks): add MCP Servers & Agent Orchestration 10-Pack Masterbook | `docs/handbooks-mcp-servers-2026-12-04` |
| #50 | docs(handbooks): add Media/FFmpeg/yt-dlp 10-Pack Masterbook | `docs/handbooks-media-ffmpeg-ytdlp-2026-12-04` |
| #51 | docs(handbooks): add Python API 10-Pack Masterbook | `docs/handbooks-python-api-10pack-2026-12-04` |
| #52 | docs(handbooks): add Git / CI-CD 10-Pack Masterbook | `docs/handbooks-git-cicd-10pack-2026-12-04` |
| #53 | docs(handbooks): add Testing / QA 10-Pack Masterbook (v1.2 Patched) | `docs/handbooks-testing-qa-10pack-2026-12-04` |
| #54 | docs(handbooks): add Docker / DevOps 10-Pack Masterbook | `docs/handbooks-docker-devops-10pack-2026-12-04` |
| #55 | docs(handbooks): add Local AI 10-Pack Masterbook | `docs/handbooks-local-ai-10pack-2026-12-04` |
| #56 | docs(handbooks): add OSS Licensing / Compliance / SBOM 10-Pack Masterbook (v1.1 Patched) | `docs/handbooks-oss-licensing-compliance-sbom-10pack-2026-12-04` |
| #57 | docs(handbooks): add MCP Tool Bridges / Multi-Agent 10-Pack Masterbook | `docs/handbooks-mcp-tool-bridges-multiagent-10pack-2026-12-04` |
| #58 | docs(handbooks): add TypeScript MCP Servers / Zod Schemas 10-Pack Masterbook (v1.1 Patched) | `docs/handbooks-typescript-mcp-servers-10pack-2026-12-05` |
| #59 | docs(handbooks): add Godot 4 Profiling / Mobile Frame Budgets 10-Pack Masterbook (v1.1 Patched) | `docs/handbooks-godot4-profiling-10pack-2026-12-05` |
| #60 | docs(knowledge-base): closeout decisions + repo state snapshot (2026-12-06) | `docs/knowledge-base-2026-12-06` |
| #103 | docs(handbooks): add Godot 4 Cheat Sheets 4-Pack Masterbook | `docs/handbooks-godot4-base-4pack-2026-12-04` |

Rules that govern these merges (audit cross-PR flag + D8): #48–#59
collide on `docs/handbooks/README.md` — only the first-merged applies
cleanly; the rest need rebase and a cumulative index between merges.
#60 is docs-only and does NOT touch `docs/handbooks/README.md`, so the
README collision count stays twelve for #48–#59 — but the live open-PR
count is 13 handbook/closeout drafts (#48–#60) + #103. D8's suggested
order is chronological (#48 → #59); only the first merges cleanly.
#53 is already retitled "(v1.2 Patched)"; #58 "(v1.1 Patched)"; #56
"(v1.1 Patched)"; #59 "(v1.1 Patched)". PR #60 carries the closeout
decisions (TS MCP D12 → D21 floor raise; QA D15; Godot D11 — see §2.3)
and the `docs/REPO_STATE.md` + `docs/decisions/masterbook-closeout-2026-12-06.md`
snapshot; its `REPO_STATE.md` "12 open PRs" was the pre-#60 count.

## 12. Gaps, unverified items, and suggested build order

### 12.1 Gaps this spec could not close (UNVERIFIED)

1. **Merged-PR count: 46 claimed vs 45 rows listed.** The run record
   says 46 implementation PRs; the verified merge SHAs supplied to this
   spec cover #61–#102 (42) + #104–#106 (3) = 45. One PR number is
   unaccounted for. Do not cite "46" as verified — cite the 45 rows in
   §1 and re-check `gh pr list --state closed` for the missing number
   before publishing a count.
2. **R3 (`errors=1`) and R21 (`errors=3`) failure causes.** Both
   unidentified in the run record. Re-run the full suite on main
   `631cb84` and capture failing test names + tracebacks before doing
   any work that touches the R3/R21 areas.
3. **Release draft step count: 17 (run record) vs 16 (file).** Counted
   from `godot4-asset-vault-release-workflow.yml` — 16 named steps.
   One step is unaccounted for; re-count at apply time.
4. **Plan→PR mapping for #61–#86, #88–#89, #91–#97, #99–#100, #102.**
   Only #87 (W1), #90 (W3 fix), #98 (G5 follow-up), #101 (Q8
   non-shuffle), #104 (L2), #105 (S5), #106 (S4) are mapped in §1.
   The rest need their PR bodies read before the mapping is cited.
5. **555-test green state.** Taken from the run record (ASSUMED); this
   spec writer did not re-run the suite. Re-verify with one full run
   before any new PR branch is cut.
6. **Line numbers quoted from main `d6babf1` / `aacdbe0`** (e.g. §6.1,
   §3.16's `audio_studio_tools.py:334`) may have shifted by main
   `631cb84`. Re-verify each file:line at build time.
7. **K3 SHA pins** (checkout `11bd7190…`, setup-buildx-action
   `b5ca5143…`, build-push-action `26343531…`) were re-verified real in
   Track 9 (Dec 2026) and must be re-verified at build time — both
   docker actions were ~6–9 months old then.

### 12.2 Suggested build order for the local model (audit fold-in order, decision-gated items placed at their gates)

Decisions first (Glenn — §2), then, in audit order:
B1 (after R7; may land first if R7 stalls; must land before R30b) →
B2 (before R29) → R29 (last in the R-chain; uses B2) → PF1 (after R27;
budget fixtures already in tree) → PF2 → R15 (D1) → R26 (D2, after
R15) → R17 (D3) → R16 (D6) → R6 (D7) → Q1 → Q3 → Q7 → Q8-shuffle
(all D12) → S1 (D14) → S2 (D17) → S3 (D16) → S6 (needs S1 + S5-merged
+ D15) → G4 (D11) → K2 (spec done — apply the draft files) → PF3 (after
K2, gated on D13's image half — do not enable before D13) → K3 (after
K2, gated on D13) → R30 (decision only). P44 (§6) is independent of
the chain — it needs Godot 4.5+ templates + SDK + keystore + Play
account, and can run any time those exist. L1/L2 live legs (§5.1, §9)
and the Godot legs (§4) run whenever the laptop + services are up.

### 12.3 Environment checklist for the local-model machine

| Need | Minimum | Used by |
|---|---|---|
| Godot | 4.4+ headless (`godot --headless`); 4.5+ export templates for §6 | §4, §6, §7.5 |
| zipalign | Android SDK build-tools, must support `-P 16` | §6 |
| JDK | 17 | §6 (Gradle build inside the Godot export) |
| Docker | Any recent Docker + BuildKit | §8, §7.5 |
| Ollama | Running on `http://127.0.0.1:11450`, model `qwen3.5:4b` | §5.1 |
| TCS | DAW IPC on `127.0.0.1:9450` and/or MCP/REST up | §5.2 |
| ComfyUI or image API | Reachable from the vault config | §5.3 |
| torch + diffusers | Real install (not on the build VM) | §9 |
| Play account + keystore | A Play Console account and a release keystore; never commit either | §5.4, §6 |
| GitHub | Token with workflow scope, or Glenn's browser | §7 |

Verification commands (run from the repo root before and after every
leg — all must pass unless the leg's own acceptance says otherwise):

```bash
python3 tools/verify_assets.py          # must print VERIFY_ASSETS PASS failures=0
python3 -m unittest discover -s tests   # 555 tests on main 631cb84 (re-verify count first, §12.1.5)
python3 studio_service/image_forge.py --self-test
python3 studio_service/forge_pipeline.py --self-test
python3 tools/audio_studio_mcp_server.py --self-test   # 6 requests, 20 tools
python3 tools/build_pack_catalog.py --check
```

---

*Spec written 6 Dec 2026 (23:29–23:45 CST) from the consolidated audit
report, the superseded 4 Dec spec, the eight draft files listed in §7–§8
(all read in full), and live `gh` checks (open PRs, G1 ruleset 28899774,
main `631cb84`). No code was built, no PR was opened, no repo branch was
touched. Audit verdict remains NOT RECONCILED; this spec is the remainder.*
