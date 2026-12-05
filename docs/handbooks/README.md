# Performance Profiling Complete 10-Pack Masterbook (Dec 2026)

Reference set handed over by Glenn, 4 Dec 2026. Keep in repo so any agent working the vault can read the same source.

- `performance_profiling_complete_masterbook_7_mxry.pdf` — Performance Profiling Complete 10-Pack Masterbook, all 10 packs, 21 pp (Profiling Mindset/Metrics/Flamegraphs; Android Perfetto/Trace/Frame Jank; Android Startup & Baseline Profiles; Memory/GC/Native Heaps/Leaks; Real-Time C++ & Audio DSP/JUCE; Python/FastAPI/Async I/O; SQLite/Room/sqlite-vec; GPU/Compose/Shaders/Thermals; Benchmarks/Load Tests/CI Gates; Visual Gallery/Decoder/Index)

Fit here: Pack 6 Python/FastAPI (sync FFmpeg/GGUF in a route freezes the hub — asyncio.to_thread), Pack 9 Benchmarks/CI Gates (pytest-benchmark + k6 slot straight into the 227-test suite). Caveats: the k6 example hits port 8787 — the vault's production REST port; run load tests against a test instance, never production. The book's figures are unsourced ranges — guidance, not measurements. Godot-side profiling is NOT covered by the book.

Working notes (tuned to this repo): `~/workspace/research_notes/performance-profiling-master-handbook-notes.md` on Phoenix's side.
