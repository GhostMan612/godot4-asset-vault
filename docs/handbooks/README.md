# Python API Complete 10-Pack Masterbook (Dec 2026)

Reference set handed over by Glenn, 4 Dec 2026. Keep in repo so any agent working the vault can read the same source.

- `python_api_complete_masterbook_0_i0le.pdf` — Python API Complete 10-Pack Masterbook, all 10 packs, 24 pp (Routes, Pydantic v2 & Async; Auth, Databases, Streaming & Background Jobs; Testing, uv/ruff, MCP Tools & Production Pitfalls; SSE Streaming, Backpressure, Heartbeats & WebSockets; Advanced Asyncio: TaskGroups, Semaphores & Offloading; Production Security: JWT, RBAC, Rate Limits & SSRF Defense; Background Jobs, Idempotency, Webhooks & Queues; Resilient httpx, Retries, Circuit Breakers & Ollama Bridges; Observability, structlog, Alembic & SHA-Pinned CI/CD; Architecture Gallery & Master Index). This is the 10-pack EXPANSION of the original 4-pack (Packs 1–3 reproduced verbatim; Packs 4–9 new; Pack 10 revised — all 4 blueprints rewritten).

Fit here: Pack 6 (loopback binds already right; auth does not exist on either surface), Pack 7 (forge jobs — SQLite WAL queue is the right pick; no Redis/Celery needed), Pack 9 (CI shape only — the vault's CI also uses requirements.txt), Pack 10 (blueprints B-adjacent + D stdlib half).

Corrections, verified in code: the vault stays OUT of Packs 4, 5, 8, 9 — zero asyncio/httpx/FastAPI/SSE/WebSocket hits in tools/ and studio_service/; fully sync stdlib. Its Ollama probe is urllib.request.urlopen with timeout=3 (correct shape for sync code). Its two HTTP surfaces are the REST forge API on 127.0.0.1:8787 and the MCP single-shot POST on --port 8790 — two ports, two protocols, do not conflate them. Pack 8 §8.3 ("Stdlib vs FastMCP" row) is the map: vault = stdlib single-shot JSON-RPC POST on --http --port 8790; TCS DAW = FastMCP over stdio; overlay = stdlib NDJSON-RPC. CORRECTION to the MCP book: FastMCP IS real in Glenn's repos — in TCS (mcp/daw_mcp_server.py, a genuine FastMCP server on main) — the MCP book's "both of Glenn's MCP servers are hand-rolled stdlib" covered vault + overlay only and missed the third surface.

Working notes (tuned to this repo): `~/workspace/research_notes/python-api-master-handbook-notes.md` (477 → 1,523 lines) on Phoenix's side.
