# Repo state snapshot — godot4-asset-vault (6 Dec 2026)

Generated from live GitHub state on 6 Dec 2026. Not a build report —
a snapshot of where the repo stands at the Masterbook closeout.

- **Repo:** GhostMan612/godot4-asset-vault
- **Default branch:** main
- **Main HEAD:** `aacdbe07e022e420740ccb327fcbd3191377cadd`
  (`aacdbe0` — "chore(nits-sweep): fix or document the P45 minors")
- **Main pushed at:** 2026-12-06T11:05:19Z
- **Open PRs:** 12 — all draft, all docs-only handbook 10-packs
- **Open code PRs:** 0
- **Open issues:** 0

## Open pull requests (all draft handbook 10-packs)

| # | Title | Branch |
|---|-------|--------|
| #59 | docs(handbooks): add Godot 4 Profiling / Mobile Frame Budgets 10-Pack Masterbook (v1.1 Patched) | docs/handbooks-godot4-profiling-10pack-2026-12-05 |
| #58 | docs(handbooks): add TypeScript MCP Servers / Zod Schemas 10-Pack Masterbook (v1.1 Patched) | docs/handbooks-typescript-mcp-servers-10pack-2026-12-05 |
| #57 | docs(handbooks): add MCP Tool Bridges / Multi-Agent 10-Pack Masterbook | docs/handbooks-mcp-tool-bridges-multiagent-10pack-2026-12-04 |
| #56 | docs(handbooks): add OSS Licensing / Compliance / SBOM 10-Pack Masterbook (v1.1 Patched) | docs/handbooks-oss-licensing-compliance-sbom-10pack-2026-12-04 |
| #55 | docs(handbooks): add Local AI 10-Pack Masterbook | docs/handbooks-local-ai-10pack-2026-12-04 |
| #54 | docs(handbooks): add Docker / DevOps 10-Pack Masterbook | docs/handbooks-docker-devops-10pack-2026-12-04 |
| #53 | docs(handbooks): add Testing / QA 10-Pack Masterbook (v1.2 Patched) | docs/handbooks-testing-qa-10pack-2026-12-04 |
| #52 | docs(handbooks): add Git / CI-CD 10-Pack Masterbook | docs/handbooks-git-cicd-10pack-2026-12-04 |
| #51 | docs(handbooks): add Python API 10-Pack Masterbook | docs/handbooks-python-api-10pack-2026-12-04 |
| #50 | docs(handbooks): add Media/FFmpeg/yt-dlp 10-Pack Masterbook | docs/handbooks-media-ffmpeg-ytdlp-2026-12-04 |
| #49 | docs(handbooks): add MCP Servers & Agent Orchestration 10-Pack Masterbook | docs/handbooks-mcp-servers-2026-12-04 |
| #48 | docs(handbooks): add Performance Profiling 10-Pack Masterbook | docs/handbooks-performance-profiling-2026-12-04 |

## Key open decisions

- Masterbook closeout decisions (Glenn, 6 Dec 2026):
  `docs/decisions/masterbook-closeout-2026-12-06.md`.
  Repo-relevant: **TS MCP D12** (pin floor
  `@modelcontextprotocol/server@^2.4.0` + `@modelcontextprotocol/node`;
  v1.1 `toNodeHandler` import is do-not-paste) and **QA D15** (one JSON
  file per QA run at `docs/qa/runs/<date>_<sha>.json`;
  status `pass | fail | flaky | quarantined`); also repo-relevant:
  **Godot D11** (v1.1 in-frustum warmup; active 3D camera frustum
  required, skip on pure-2D `gl_compatibility` loading screens).
- Main at `aacdbe0` is the last implementation PR of the audit plan
  (P45 nits sweep: 227 tests OK, verifier PASS, MCP self-test PASSED,
  pack catalog `--check` OK).

## Live catches (queued, not authorized as builds)

- **Vault DNS-rebinding 403** — queued after the closeout as part of
  the merge-and-fix pivot; not yet authorized as a build.
- API 31+ `data_extraction_rules.xml` and IndiOSINT's inbound drop are
  the same pivot's other legs (other repos); listed here only because
  the pivot was recorded program-wide.

## Standing rules

- Docs only in this snapshot. Glenn leads code builds from here and is
  sole merge authority.
- QA runs going forward: one JSON file per run at
  `docs/qa/runs/<date>_<sha>.json` (QA D15).
