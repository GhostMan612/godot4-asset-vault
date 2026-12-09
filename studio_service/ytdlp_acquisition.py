# yt-dlp acquisition helper — minimal, probe-first, offline-testable.
#
# REA pass 3 §2.4 (yt-dlp 2026.12.06, The Unlicense): the vault has NO
# yt-dlp call site; this module is the first one — a library helper, NOT
# an MCP tool and NOT wired into any REST route or job queue. Wiring
# (MCP tool, REST endpoint, job queue, smoke probe) is a follow-up once
# Glenn decides scope / allowlist / playlist / auth / provenance policy.
#
# Design (verified against yt-dlp 2026.12.06 source + a live import):
# - Python API as primary (depend, don't vendor; pin in requirements.txt).
# - Stdio purity: logger injection + quiet + no_warnings + noprogress, and
#   forceprint/forcejson/dump_single_json are never enabled (quiet alone
#   does NOT gate to_stdout — pass 3 §2.4).
# - URL gate: studio_service.path_sandbox.validate_http_url (public-IP DNS
#   check). The book's bare startswith check is NOT used.
# - Probe-first: extract_info(download=False) + match-filter policy BEFORE
#   any bytes move; sanitize_info before anything enters a manifest/response.
# - Audio recipe: 'm4a/bestaudio/best' + FFmpegExtractAudio (preferredcodec
#   m4a) — prefer the source codec; the book's ba/b + mp3 is a lossy
#   re-encode. FFmpeg must exist on the host (the vault already probes for
#   it in tools/audio_studio_tools.py).
# - Downloads run ONLY in a worker thread (asyncio.to_thread by the caller);
#   yt-dlp has no overall call deadline (socket_timeout is per-socket), so
#   run_with_deadline() abandons — it does NOT kill — an over-deadline call,
#   and long downloads must be jobs, not synchronous tool calls.
# - No auth/cookies: cookiefile/cookiesfrombrowser/username/password are
#   never set; there is no parameter that enables them.
# - Rights: downloaded media is NEVER stamped with the vault licence.
#   acquire_audio() records a provenance record with licence "UNKNOWN" and
#   an UNVERIFIED rights_basis the operator must fill in before the file
#   is used; the per-file ledger is the caller's job (pass-2 Suno S5).
#
# No network access happens in this module's tests: every test injects a
# fake YoutubeDL factory. A real probe/download is a manual/forge-machine
# step, never part of the suite.

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Callable, Optional

import yt_dlp
from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadCancelled, DownloadError, ExtractorError

from studio_service.path_sandbox import join_under, validate_http_url

# Pinned release (pass 3 §2.4: pin, don't track; no auto-update — a smoke
# probe alerts on extractor rot and a manual pin-bump is the ops response).
# Whether the pin belongs in requirements.txt/pyproject.toml is Glenn's
# call (D12 pin question) — it IS recorded in both files by this PR, and
# the question is flagged in the PR body.
YTDLP_PIN = "2026.12.06"

# Placeholder source allowlist (Glenn's call — see PR body). Only these
# extractor names may run; everything else is refused by yt-dlp itself.
DEFAULT_ALLOWED_EXTRACTORS = ("youtube",)

# Canonical audio recipe: best audio-only, m4a first, any best as fallback.
DEFAULT_FORMAT = "m4a/bestaudio/best"
# Explicit sort so 'best' means the same thing on every extractor that
# honours a user-provided order (extractors cannot override it).
DEFAULT_FORMAT_SORT = ("acodec", "abr", "asr")

DEFAULT_SOCKET_TIMEOUT_S = 30
# 200 MiB single-file cap — matches the WAV-ingest byte cap precedent
# (studio_service/path_sandbox.py MAX_INPUT_WAV_BYTES).
DEFAULT_MAX_FILESIZE_BYTES = 200 * 1024 * 1024
# 600 s probe policy cap — matches the WAV-ingest duration precedent
# (MAX_INPUT_WAV_SECONDS). Operator-tunable per call.
DEFAULT_MAX_DURATION_S = 600.0
# Default vault-side watchdog for one probe/download call (abandon, not kill).
DEFAULT_DEADLINE_S = 300.0

# yt-dlp option keys that must never be enabled: they write to stdout
# (breaking the MCP stdio stream) or smuggle credentials into the forge.
FORBIDDEN_OPTS = frozenset(
    {
        "forceprint",
        "forcejson",
        "dump_single_json",
        "cookiefile",
        "cookiesfrombrowser",
        "username",
        "password",
    }
)


class YtdlpError(Exception):
    """A yt-dlp call failed (extraction, download, or post-processing)."""


class YtdlpRejected(YtdlpError):
    """The URL/probe was refused by vault policy before bytes moved."""


class CapturingLogger:
    """Logger injection for YoutubeDL: captures everything, writes nothing.

    yt-dlp routes to_screen -> debug, report_warning -> warning and
    to_stderr -> error when a logger is set, so stdio stays clean.
    """

    def __init__(self) -> None:
        self.debug_lines: list[str] = []
        self.warning_lines: list[str] = []
        self.error_lines: list[str] = []

    def debug(self, msg: str) -> None:
        self.debug_lines.append(str(msg))

    def warning(self, msg: str) -> None:
        self.warning_lines.append(str(msg))

    def error(self, msg: str) -> None:
        self.error_lines.append(str(msg))

    def text(self) -> str:
        """All captured lines, in capture order per level, joined."""
        return "\n".join(
            self.debug_lines + self.warning_lines + self.error_lines
        )


class RecordingProgressHook:
    """Progress hook: records events, the finished filename, and progress.

    status is checked first and unknown values are ignored (upstream's own
    instruction). total_bytes may be None (live/fragmented streams) — the
    fraction is then None (indeterminate), never a divide-by-zero.
    Guarantee relied on: called at least once with "finished" on success.
    """

    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []
        self.finished_filename: Optional[str] = None
        self.fraction: Optional[float] = None

    def __call__(self, event: dict[str, Any]) -> None:
        status = event.get("status")
        if status not in ("downloading", "error", "finished"):
            return
        self.events.append(dict(event))
        if status == "finished":
            self.finished_filename = event.get("filename")
            self.fraction = 1.0
        elif status == "downloading":
            total = event.get("total_bytes") or event.get(
                "total_bytes_estimate"
            )
            downloaded = event.get("downloaded_bytes")
            if total and downloaded is not None:
                self.fraction = downloaded / total
            else:
                self.fraction = None


class RecordingPostprocessorHook:
    """Postprocessor hook: records (status, postprocessor) and final path.

    Guarantee relied on: called at least twice ("started" + "finished") on
    success — this is how the vault learns the TRUE final path after
    FFmpegExtractAudio converts (e.g. .webm -> .m4a).
    """

    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []
        self.final_filepath: Optional[str] = None

    def __call__(self, event: dict[str, Any]) -> None:
        status = event.get("status")
        if status not in ("started", "processing", "finished"):
            return
        self.events.append(
            {
                "status": status,
                "postprocessor": event.get("postprocessor"),
            }
        )
        if status == "finished":
            info = event.get("info_dict") or {}
            if isinstance(info, dict) and info.get("filepath"):
                self.final_filepath = info["filepath"]


def make_match_filter(
    max_duration_s: float = DEFAULT_MAX_DURATION_S,
    max_filesize_bytes: int = DEFAULT_MAX_FILESIZE_BYTES,
) -> Callable[..., Optional[str]]:
    """Policy gate run before bytes move: message = skip, None = allow.

    Mirrors yt-dlp's match_filter contract (return a message to skip,
    None to download, raise DownloadCancelled to abort the rest). An
    unresolved playlist entry (incomplete=True) is allowed through — the
    probe gate already ran on resolved info.
    """

    def _filter(info_dict: dict[str, Any], *, incomplete: bool = False) -> Optional[str]:
        if incomplete:
            return None
        duration = info_dict.get("duration")
        if duration is not None and duration > max_duration_s:
            return (
                f"skipped: duration {duration}s exceeds "
                f"{max_duration_s}s policy cap"
            )
        size = info_dict.get("filesize") or info_dict.get("filesize_approx")
        if size is not None and size > max_filesize_bytes:
            return (
                f"skipped: size {size} bytes exceeds "
                f"{max_filesize_bytes} byte policy cap"
            )
        return None

    return _filter


def _base_opts(
    *,
    logger: Optional[CapturingLogger] = None,
    progress_hook: Optional[RecordingProgressHook] = None,
    postprocessor_hook: Optional[RecordingPostprocessorHook] = None,
    allowed_extractors: tuple[str, ...] = DEFAULT_ALLOWED_EXTRACTORS,
    format_selector: str = DEFAULT_FORMAT,
    max_filesize_bytes: int = DEFAULT_MAX_FILESIZE_BYTES,
    socket_timeout_s: int = DEFAULT_SOCKET_TIMEOUT_S,
    max_duration_s: float = DEFAULT_MAX_DURATION_S,
) -> dict[str, Any]:
    """Shared opts minus outtmpl (the probe never downloads, so it needs none)."""
    opts: dict[str, Any] = {
        "format": format_selector,
        "format_sort": list(DEFAULT_FORMAT_SORT),
        "restrictfilenames": True,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "logger": logger if logger is not None else CapturingLogger(),
        "progress_hooks": [progress_hook]
        if progress_hook is not None
        else [],
        "postprocessor_hooks": [postprocessor_hook]
        if postprocessor_hook is not None
        else [],
        "match_filter": make_match_filter(
            max_duration_s=max_duration_s,
            max_filesize_bytes=max_filesize_bytes,
        ),
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "m4a",
                "preferredquality": "0",
            }
        ],
        "allowed_extractors": list(allowed_extractors),
        "max_filesize": max_filesize_bytes,
        "socket_timeout": socket_timeout_s,
        "ignoreerrors": False,
    }
    forbidden = FORBIDDEN_OPTS.intersection(opts)
    if forbidden:
        raise AssertionError(f"forbidden yt-dlp opts present: {sorted(forbidden)}")
    return opts


def build_ytdlp_opts(
    output_dir: str | Path,
    *,
    logger: Optional[CapturingLogger] = None,
    progress_hook: Optional[RecordingProgressHook] = None,
    postprocessor_hook: Optional[RecordingPostprocessorHook] = None,
    allowed_extractors: tuple[str, ...] = DEFAULT_ALLOWED_EXTRACTORS,
    format_selector: str = DEFAULT_FORMAT,
    max_filesize_bytes: int = DEFAULT_MAX_FILESIZE_BYTES,
    socket_timeout_s: int = DEFAULT_SOCKET_TIMEOUT_S,
    max_duration_s: float = DEFAULT_MAX_DURATION_S,
) -> dict[str, Any]:
    """The production wrapper opts dict (pass 3 §2.4 + book Pack 6).

    outtmpl is jailed under output_dir (join_under — a '..' escape raises).
    noplaylist=True: single-item only until Glenn decides playlist policy.
    """
    out_dir = Path(output_dir).resolve()
    opts = _base_opts(
        logger=logger,
        progress_hook=progress_hook,
        postprocessor_hook=postprocessor_hook,
        allowed_extractors=allowed_extractors,
        format_selector=format_selector,
        max_filesize_bytes=max_filesize_bytes,
        socket_timeout_s=socket_timeout_s,
        max_duration_s=max_duration_s,
    )
    opts["outtmpl"] = str(join_under(out_dir, "%(title)s-%(id)s.%(ext)s"))
    return opts


def sanitize_info_dict(info_dict: dict[str, Any]) -> dict[str, Any]:
    """YoutubeDL.sanitize_info: JSON-serializable copy of an info dict.

    Upstream warns extract_info's return is not guaranteed serializable or
    even a dict — never json.dumps() raw info into a manifest or response.
    """
    cleaned = YoutubeDL.sanitize_info(info_dict)
    if not isinstance(cleaned, dict):
        raise YtdlpError("sanitize_info did not return a dict")
    return cleaned


def run_with_deadline(fn: Callable[[], Any], deadline_s: float) -> Any:
    """Run fn in a daemon thread; raise TimeoutError past deadline_s.

    yt-dlp has no overall call deadline and cannot be killed in-process:
    on timeout the thread is ABANDONED (it keeps running detached) and the
    call is marked failed. Long downloads must therefore be jobs, not
    synchronous tool calls — this is the vault-side watchdog, not a kill.
    """
    result: dict[str, Any] = {}
    error: dict[str, BaseException] = {}

    def _run() -> None:
        try:
            result["value"] = fn()
        except BaseException as exc:  # noqa: BLE001 — re-raised below
            error["error"] = exc

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()
    thread.join(timeout=deadline_s)
    if thread.is_alive():
        raise TimeoutError(
            f"yt-dlp call exceeded {deadline_s}s deadline "
            "(abandoned, not killed — see module docstring)"
        )
    if "error" in error:
        raise error["error"]
    return result.get("value")


def probe_url(
    url: str,
    *,
    ydl_factory: Callable[..., Any] = YoutubeDL,
    logger: Optional[CapturingLogger] = None,
    max_duration_s: float = DEFAULT_MAX_DURATION_S,
    max_filesize_bytes: int = DEFAULT_MAX_FILESIZE_BYTES,
    allowed_extractors: tuple[str, ...] = DEFAULT_ALLOWED_EXTRACTORS,
    deadline_s: Optional[float] = None,
) -> dict[str, Any]:
    """Probe-first: validate the URL, extract metadata WITHOUT downloading.

    Returns the sanitized info dict. Raises ValueError for a blocked URL,
    YtdlpRejected for a probe that violates policy, YtdlpError for an
    extraction failure, TimeoutError past deadline_s.
    """
    validate_http_url(url)
    log = logger if logger is not None else CapturingLogger()
    opts = _base_opts(
        logger=log,
        allowed_extractors=allowed_extractors,
        max_filesize_bytes=max_filesize_bytes,
        max_duration_s=max_duration_s,
    )

    def _probe() -> dict[str, Any]:
        with ydl_factory(opts) as ydl:
            try:
                info = ydl.extract_info(url, download=False)
            except (DownloadError, ExtractorError) as exc:
                raise YtdlpError(f"probe failed for {url!r}: {exc}") from exc
            if not isinstance(info, dict):
                raise YtdlpError(f"probe returned non-dict info for {url!r}")
            cleaned = sanitize_info_dict(info)
        verdict = make_match_filter(
            max_duration_s=max_duration_s,
            max_filesize_bytes=max_filesize_bytes,
        )(cleaned)
        if verdict is not None:
            raise YtdlpRejected(verdict)
        return cleaned

    if deadline_s is not None:
        return run_with_deadline(_probe, deadline_s)
    return _probe()


def acquire_audio(
    url: str,
    output_dir: str | Path,
    *,
    ydl_factory: Callable[..., Any] = YoutubeDL,
    logger: Optional[CapturingLogger] = None,
    max_duration_s: float = DEFAULT_MAX_DURATION_S,
    max_filesize_bytes: int = DEFAULT_MAX_FILESIZE_BYTES,
    allowed_extractors: tuple[str, ...] = DEFAULT_ALLOWED_EXTRACTORS,
    deadline_s: Optional[float] = DEFAULT_DEADLINE_S,
) -> dict[str, Any]:
    """Probe, then download one audio item into output_dir (jailed).

    Must be called from a worker thread (asyncio.to_thread by the caller),
    never on an event/stdio loop. Returns an outcome record with the true
    final path (postprocessor hook) plus a provenance block. The provenance
    block records licence UNKNOWN / rights_basis UNVERIFIED: downloaded
    media is never stamped with the vault licence, and the operator must
    record the source licence before the file is used.
    """
    out_dir = Path(output_dir).resolve()
    log = logger if logger is not None else CapturingLogger()
    progress = RecordingProgressHook()
    postprocessor = RecordingPostprocessorHook()
    opts = build_ytdlp_opts(
        out_dir,
        logger=log,
        progress_hook=progress,
        postprocessor_hook=postprocessor,
        allowed_extractors=allowed_extractors,
        max_filesize_bytes=max_filesize_bytes,
        max_duration_s=max_duration_s,
    )

    # Step 1 — probe-first: refuse policy violations before bytes move.
    # (probe_url re-validates the URL; the double gate is deliberate.)
    probed = probe_url(
        url,
        ydl_factory=ydl_factory,
        logger=log,
        max_duration_s=max_duration_s,
        max_filesize_bytes=max_filesize_bytes,
        allowed_extractors=allowed_extractors,
        deadline_s=deadline_s,
    )

    # Step 2 — download. The match_filter in opts is the second gate.
    def _download() -> None:
        with ydl_factory(opts) as ydl:
            try:
                ydl.download([url])
            except DownloadCancelled as exc:
                raise YtdlpRejected(f"download cancelled by policy: {exc}") from exc
            except (DownloadError, ExtractorError) as exc:
                raise YtdlpError(f"download failed for {url!r}: {exc}") from exc

    if deadline_s is not None:
        run_with_deadline(_download, deadline_s)
    else:
        _download()

    final_path = postprocessor.final_filepath or progress.finished_filename
    if not final_path:
        raise YtdlpError(f"download finished but no final path recorded for {url!r}")
    return {
        "url": url,
        "title": probed.get("title"),
        "extractor": probed.get("extractor"),
        "format_id": probed.get("format_id"),
        "abr": probed.get("abr"),
        "asr": probed.get("asr"),
        "requested_formats": probed.get("requested_formats"),
        "duration": probed.get("duration"),
        "filepath": final_path,
        "yt_dlp_version": yt_dlp.version.__version__,
        "provenance": {
            "licence": "UNKNOWN",
            "rights_basis": "UNVERIFIED — operator must record the source "
            "licence before the file is used; never stamp CC0-1.0",
            "source_url": url,
            "backend": f"yt-dlp {yt_dlp.version.__version__}",
        },
        "log": log.text(),
    }
