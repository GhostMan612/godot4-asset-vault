# Media Processing, FFmpeg & yt-dlp Complete 10-Pack Masterbook (Dec 2026)

Reference set handed over by Glenn, 4 Dec 2026. Keep in repo so any agent working the vault can read the same source.

- `media_ffmpeg_ytdlp_complete_masterbook_9_87ry.pdf` — Media Processing, FFmpeg & yt-dlp Complete 10-Pack Masterbook, all 10 packs, 21 pp (FFmpeg core pipeline/containers/codecs; audio/loudness/ID3/cover art; video filters/filter_complex/GPU/HLS; yt-dlp core acquisition/formats; yt-dlp audio/playlists/chapters/tags; yt-dlp Python API/hooks; EXIF/ID3/Mutagen; subtitles/Whisper/waveforms; production pipelines/Media3/security; gallery/decoder/index)

Fit here: Pack 4 (bulk acquisition), Pack 5 (audio masters), Pack 6 (MCP-tool backend — asyncio.to_thread, SSRF guards, quiet + no_warnings for stdio purity), Pack 7 (tagging + GPS scrub on export), Pack 8 (spectrogram QA for incoming assets), Pack 9 (safe_transcode worker belongs in audio_studio_tools.py; path jail + atomic writes). Caveats: loudnorm true-peak is inconsistent inside the book (Pack 2 says -1.5 dBTP, Pack 10 says -1 dBTP); the vault's -16 LUFS target is a product choice (handbook gives -14 music / -16 podcast, no game-audio target); NVENC inert, AV1 unverified; the book's figures are unsourced ranges — guidance, not measurements.

Working notes (tuned to this repo): `~/workspace/research_notes/ffmpeg-master-handbook-notes.md` (1,343 lines) on Phoenix's side.
