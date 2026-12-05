# Local AI Complete 10-Pack Masterbook (Dec 2026)

Reference set handed over by Glenn, 5 Dec 2026. Keep in repo so any agent working the vault can read the same source.

- `local_ai_complete_masterbook_3_ib7k.pdf` — Local AI Complete 10-Pack Masterbook, all 10 packs, 24 pp. Packs 1–3 reproduced VERBATIM (same sections, numbers, examples; only visible change is a "KV Cache Preservation Rule" callout on Pack 3 p.1). All four 4-pack errors carried over unchanged: Ollama 11434 in the chooser, "nomic (384d)", "pin n_threads to your 4 performance cores", 3B "mobile sweet spot". Packs 4–9 NEW (2 pp each): 4 KV-Prefix Caching & Sessions; 5 Android NDK llama.cpp; 6 Structured Output & Speculative Decode; 7 Embeddings, VLMs & Rerankers; 8 Model Delivery & SHA-256; 9 Benchmarking & CI. Pack 10 revised gallery: 4 blueprints rewritten; 18-row strict-superset decoder — all 10 original rows preserved + 8 new, no regression.

Fit here: Pack 7 (Embeddings — the vault's Ollama probe is urllib.request.urlopen with timeout=3, correct shape for sync code; the vault stays out of Packs 4, 5, 8, 9 — zero asyncio/httpx/FastAPI/SSE/WebSocket hits in tools/ and studio_service/ — fully sync stdlib), Pack 8 (Model Delivery & SHA-256 — the shape for the vault's model downloads), Pack 10 Template 2 (hostile read-only audit).

Corrections: Pack 2 still shows 11434; 11450 wins (Pack 7 gets the port right). Pack 7's query/doc-prefix claim for EmbeddingGemma needs a model-card check (Ollama /api/embed takes no task parameter). Reranker + VLM are new capabilities with zero presence in any repo.

Decisions for Glenn: D10 llama-bench acceptance run on Moto G + Latitude (still unrun); D9 model swaps (qwen2.5:3b → qwen3.5:4b — hub + TCS, not the vault's probe).

Working notes (tuned to this repo): `~/workspace/research_notes/local-ai-master-handbook-notes.md` (580 → 1,509 lines) on Phoenix's side.
