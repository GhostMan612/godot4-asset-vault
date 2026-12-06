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
