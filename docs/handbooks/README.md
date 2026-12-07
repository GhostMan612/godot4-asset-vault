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
