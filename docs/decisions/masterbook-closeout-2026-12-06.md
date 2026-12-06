# Masterbook buildout — closeout decisions (Glenn, 6 Dec 2026)

60 sets across all 13 repos. Zero book-sized Matrix gaps left. Buildout closed.

Source: `~/workspace/your_files/masterbook-closeout-decisions-2026-12-06.md`
(the authority; this file is the repo-local placement of those calls).

## Repo-relevant decisions — read these first

**TS MCP D12 — PRIMARY for this repo.** Pin floor =
`@modelcontextprotocol/server@^2.4.0` AND `@modelcontextprotocol/node`.
Flag the v1.1 `toNodeHandler` import line as do-not-paste.

Why it matters here: the vault ships an unauthenticated MCP HTTP endpoint
(`tools/audio_studio_mcp_server.py --http --port 8790`, single-shot
JSON-RPC `POST /mcp`, 1 MiB body cap) next to a keyed REST forge API
(`127.0.0.1:8787`, opt-in `VAULT_API_KEY` via `X-Vault-API-Key`;
see `docs/FORGE_MCP.md`). The v1.1 Pack 3 snippet in the TypeScript MCP
Servers 10-Pack (draft PR #58) is the direct fix shape for the 8790
endpoint — apply it with the D12 import correction (the v1.1
`toNodeHandler` import line is do-not-paste; use the pinned
`@modelcontextprotocol/node` import instead). Any auth/binding work on
8790 is a Glenn-led code build, not part of this docs placement.

**QA D15 — PRIMARY for this repo.** Adopt the v1.2 M15 fields verbatim.
One JSON file per QA run: `docs/qa/runs/<date>_<sha>.json` (avoids git
merge conflicts across PR branches). Status enum:
`pass | fail | flaky | quarantined`.

This overrides the audit's "single accumulating file is fine"
recommendation — Glenn chose one-file-per-run. Applies to the vault's
test/QA runs (see the Testing / QA 10-Pack, draft PR #53) and to any
future device/CI run records for this repo.

**Godot D11 — also repo-relevant.** Adopt the v1.1 in-frustum warmup
wording. Require an active 3D camera frustum; skip on pure-2D
`gl_compatibility` loading screens. Applies to the vault's Godot 4
showcase/profiling surface (see the Godot 4 Profiling 10-Pack,
draft PR #59).

## The six calls in full

- **QA D15:** Adopt the v1.2 M15 fields verbatim. One JSON file per run:
  `docs/qa/runs/<date>_<sha>.json` (avoids git merge conflicts across PR
  branches). Status enum: pass | fail | flaky | quarantined.
- **Geo D14:** Pin the glyph builder to an exact version in package.json
  (never bare npx). Build Latin + extended ranges 0-255 through 768-1023
  for one compact fontstack (Noto Sans Regular/Bold). Extend the Pack 9
  §4 CI check to fail if assets/glyphs/ contains only .keep stubs.
  (Recorded here for the program; no glyph surface in this repo.)
- **TS MCP D12:** Pin floor = `@modelcontextprotocol/server@^2.4.0` AND
  `@modelcontextprotocol/node`. Flag the v1.1 toNodeHandler import line
  as do-not-paste.
- **Godot D11:** Adopt the v1.1 in-frustum warmup wording. Require an active
  3D camera frustum; skip on pure-2D gl_compatibility loading screens.
- **Federal D11:** The v1.1 table row IS the spec — 5% compounded annually
  to Mar 24, 1986, then DOI general rate. Implement the two-phase
  function fresh in code, with tests pinned to both Federal Register
  notices (76 FR 43699; 78 FR 11160).
  (Recorded here for the program; no WELSA surface in this repo.)
- **Flutter D1/C9:** C9 stays parked until the D1 product call — which
  Flutter apps, if any, to monetize.
  (Recorded here for the program; no Flutter surface in this repo.)

## Notes

- QA D15 overrides the audit's "single accumulating file is fine"
  recommendation — Glenn chose one-file-per-run.
- Pivot queued after closeout (not yet authorized as builds): merging
  PRs and fixing the live code catches — Pathfinder/Vault DNS-rebinding
  403, API 31+ data_extraction_rules.xml, IndiOSINT's inbound drop.
  The Vault DNS-rebinding 403 is this repo's live catch; it stays
  queued until Glenn authorizes the build.
- Glenn leads code builds from here. Nothing in this file authorizes
  a code change or a merge — Glenn is sole merge authority.
