# As Above, So Below. As Within, So Without.
# The Future Dictates the Past and the Past is Always Present.

"""Shared path sandbox + caller-controlled value clamps for the forge.

Single canonical home for the checks every MCP/REST write path must apply
(M45, M36, M37, m25). Modelled on ``tools/sync_cc0_pbr_api.py:63-74``
(``write_safe_file``): resolve the candidate, then require it to stay
relative to the vault root with :meth:`pathlib.Path.is_relative_to`.
``Path.resolve()`` also collapses ``..`` segments and resolves symlinks, so
a symlink planted inside the vault that points outside it is caught too.

Bounds (all clamps are silent clamps to the documented range, matching the
existing ``forge_backgrounds`` shape of ``min(MAX, max(MIN, value))``):

- Image dimensions: 256-2560 px per side (``MIN/MAX_IMAGE_DIMENSION``).
  Copied from the pre-existing ``forge_backgrounds`` clamp; a 2560x2560 RGBA
  image is ~26 MB, while an unclamped 100000x100000 request allocates a
  ~30 GB NumPy array (M36).
- Sprite grid: cols/rows 1-64, cell 8-512 px. The sheet itself is
  additionally capped at 4096 px per side (``MAX_SPRITE_SHEET_DIMENSION``):
  ``cell`` is reduced when ``cols * cell`` or ``rows * cell`` would exceed
  it, so the normalisation canvas can never exceed 4096x4096 RGBA (~67 MB).
- Audio durations: BGM loops 1.0-120.0 s (``MIN_BGM_DURATION_S`` /
  ``MAX_DURATION_S``); a 120 s mono 16-bit 44.1 kHz loop is ~10.6 MB.
  No prior duration clamp existed in the cue code; 1.0-120.0 is the new
  bound. Procedural SFX specs share the same 120 s max with a 0.05 s
  floor (``MIN_SFX_DURATION_S``), matching the 0.05 floor already used by
  ``studio_service/tcs_audio_bridge.py`` for TCS durations.
- Diffusion sampling (m3 / R18): ``steps`` 1-150
  (``MIN/MAX_DIFFUSION_STEPS``), ``cfg_guidance`` 1.0-30.0
  (``MIN/MAX_CFG_GUIDANCE``). Audio pack lists (m3 / R18): each of
  ``sfx_kinds`` / ``bgm_tracks`` is truncated to its first
  ``MAX_AUDIO_PACK_ITEMS`` (32) entries.
- Ingested WAV input (m16 / R19): a WAV read off disk is refused when
  its on-disk size exceeds ``MAX_INPUT_WAV_BYTES`` (200 MB, matching
  Pack 6's example ``max_filesize``) or its header duration exceeds
  ``MAX_INPUT_WAV_SECONDS`` (600 s). The size check runs on
  ``os.path.getsize`` BEFORE ``wave.open``; the duration check runs on
  the header's frames/rate BEFORE ``readframes`` — so an over-cap file
  is refused before any NumPy allocation. 600 s is 5x the longest
  procedural loop the forge itself produces (``MAX_DURATION_S``,
  120 s), leaving ample headroom for ambience/long cues while bounding
  a single ingest; the byte cap bounds the allocation at any rate
  (600 s of 48 kHz stereo 16-bit is ~115 MB, under the byte cap, and
  a higher-rate file hits the byte cap first).
- Image-API URLs: only ``http``/``https`` with a host. ``file://`` and
  every other scheme are rejected (m25). The host must resolve to a
  public IP: private / loopback / link-local / reserved / multicast
  addresses are refused (A1), so a loopback ``IMAGE_API_URL`` or an
  image-API response URL pointing at an internal host is blocked.
  No host allowlist beyond that — any public endpoint is accepted.
- Atomic deliverables (m15 slice 2 / R21): ``atomic_write_text`` /
  ``atomic_write_bytes`` write to ``<stem>.tmp<suffix>`` next to the
  target and ``os.replace`` into place only after the full payload is
  written, so an interrupted write leaves the previous file intact.

Import rules: this module is stdlib-only, so both ``studio_service/`` and
``tools/`` can import it without circular imports. ``tools/`` scripts must
have the vault root on ``sys.path`` first (they already do this for
``studio_service.foundry_config``).
"""

from __future__ import annotations

import ipaddress
import os
import re
import socket
import urllib.parse
from pathlib import Path

# --- Frozen-build root / output overrides (W3) ---
# Under a PyInstaller --onedir build, ``__file__`` resolves inside the
# bundle dir, so a ``__file__``-relative ROOT would make default forge
# outputs land next to the exe (Pack 7 decoder row 3: never write state
# to the install dir). ``VAULT_ROOT`` re-roots the whole vault;
# ``VAULT_OUTPUT_DIR`` re-roots only the default output base
# (``generated_bundles/``). Both are honoured before the
# ``__file__``-relative default, and both are empty-or-unset by default,
# so source runs are unchanged. A frozen service points them at
# ``%LOCALAPPDATA%`` (or a caller-chosen dir) instead of the bundle dir.
VAULT_ROOT_ENV = "VAULT_ROOT"
VAULT_OUTPUT_DIR_ENV = "VAULT_OUTPUT_DIR"
VAULT_READ_ALLOWLIST_ENV = "VAULT_READ_ALLOWLIST"


def resolve_vault_root(fallback: str | Path) -> Path:
    """Vault root: ``VAULT_ROOT`` wins, else the ``__file__``-relative fallback.

    An empty/whitespace-only value is treated as unset. The result is
    always resolved; the directory need not exist yet (a frozen service
    may point at a fresh ``%LOCALAPPDATA%`` dir).
    """
    override = os.environ.get(VAULT_ROOT_ENV, "").strip()
    if override:
        return Path(override).resolve()
    return Path(fallback).resolve()


def resolve_default_output_dir(root: str | Path) -> Path:
    """Base dir for default forge outputs (the ``generated_bundles`` parent).

    Precedence: ``VAULT_OUTPUT_DIR`` (used as-is) > ``VAULT_ROOT`` (its
    ``generated_bundles``) > ``<root>/generated_bundles``. Callers append
    their own ``default_rel`` (see :func:`sandboxed_output`).
    """
    override = os.environ.get(VAULT_OUTPUT_DIR_ENV, "").strip()
    if override:
        return Path(override).resolve()
    return resolve_vault_root(root) / "generated_bundles"

# --- Image dimensions (M36; copied from the forge_backgrounds clamp) ---
MIN_IMAGE_DIMENSION = 256
MAX_IMAGE_DIMENSION = 2560

# --- Sprite sheet grid (M36) ---
MIN_SPRITE_COLS = 1
MAX_SPRITE_COLS = 64
MIN_SPRITE_ROWS = 1
MAX_SPRITE_ROWS = 64
MIN_SPRITE_CELL = 8
MAX_SPRITE_CELL = 512
MAX_SPRITE_SHEET_DIMENSION = 4096

# --- Audio durations (M36) ---
MIN_BGM_DURATION_S = 1.0
MAX_DURATION_S = 120.0
MIN_SFX_DURATION_S = 0.05

# --- Diffusion sampling (m3 / R18) ---
# Unclamped ``steps``/``cfg_guidance`` are caller-controlled MCP args; a
# 100000-step request would run the sampler 100000 times (or the ComfyUI
# queue 100000 steps). 1-150 steps and 1.0-30.0 cfg bound the work while
# leaving the whole useful range open (the forge default is 24 / 6.5).
MIN_DIFFUSION_STEPS = 1
MAX_DIFFUSION_STEPS = 150
MIN_CFG_GUIDANCE = 1.0
MAX_CFG_GUIDANCE = 30.0

# --- Audio pack lists (m3 / R18) ---
# A pack list is one WAV render + one manifest entry per item; 500 kinds
# would be 500 renders. 32 bounds a pack to 32 SFX + 32 BGM at most.
MAX_AUDIO_PACK_ITEMS = 32

# --- Ingested WAV input caps (m16 / R19) ---
# A WAV on disk is caller-controlled input: an uncapped ``readframes``
# allocates frames * channels * 2 bytes of PCM (plus the float32 copy),
# so a multi-GB file — or a small file whose header claims hours of
# audio — exhausts memory before any cue work happens. 200 MB matches
# Pack 6's example ``max_filesize``; 600 s is 5x the longest procedural
# loop the forge produces (MAX_DURATION_S, 120 s). Both caps are
# enforced by the two helpers below, in both WAV loaders.
MAX_INPUT_WAV_BYTES = 200 * 1024 * 1024
MAX_INPUT_WAV_SECONDS = 600.0


def check_wav_input_size(path: str | Path) -> None:
    """Refuse an ingested WAV whose on-disk size exceeds MAX_INPUT_WAV_BYTES.

    Runs BEFORE ``wave.open``: an over-cap file is refused without ever
    opening it, so no header parse and no NumPy allocation can happen
    for it (m16 / R19). Raises ``ValueError`` naming the cap.
    """
    size = os.path.getsize(path)
    if size > MAX_INPUT_WAV_BYTES:
        raise ValueError(
            f"refusing WAV {path}: {size} bytes exceeds the "
            f"MAX_INPUT_WAV_BYTES cap of {MAX_INPUT_WAV_BYTES} bytes"
        )


def check_wav_input_duration(nframes: int, rate: int, path: str | Path) -> None:
    """Refuse an ingested WAV whose header duration exceeds MAX_INPUT_WAV_SECONDS.

    Runs AFTER ``wave.open`` (frames/rate come from the header) but
    BEFORE ``readframes`` / any NumPy allocation, so a header that
    claims hours of audio is refused without allocating for it. A
    zero/negative rate cannot yield a duration, so it is refused too.
    Raises ``ValueError`` naming the cap.
    """
    if rate <= 0:
        raise ValueError(f"refusing WAV {path}: invalid sample rate {rate}")
    duration = nframes / rate
    if duration > MAX_INPUT_WAV_SECONDS:
        raise ValueError(
            f"refusing WAV {path}: {duration:.1f}s exceeds the "
            f"MAX_INPUT_WAV_SECONDS cap of {MAX_INPUT_WAV_SECONDS:.0f}s"
        )


# --- Atomic JSON/text deliverables (m15 slice 2 / R21) ---
# Same shape as R20's write_wav_mono: the payload goes to
# ``<stem>.tmp<suffix>`` in the same directory and is moved into place
# with ``os.replace`` only after it is fully written, so a kill/timeout
# mid-write leaves no partial file at the target path and a previous
# file there stays intact. A failed write unlinks the temp file.
# The temp lives next to the target (same filesystem) so the replace is
# a rename, not a copy; parent directories are created as needed.
def _atomic_tmp_path(path: Path) -> Path:
    return path.with_suffix(".tmp" + path.suffix)


def atomic_write_text(path: str | Path, text: str, encoding: str = "utf-8") -> Path:
    """Atomically write ``text`` to ``path`` (R21).

    Returns the resolved target path. On any failure the target is
    never touched (a previous file there stays byte-identical) and the
    temp file is unlinked.
    """
    target = Path(path)
    tmp_path = _atomic_tmp_path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        tmp_path.write_text(text, encoding=encoding)
        os.replace(tmp_path, target)
    except BaseException:
        # Best-effort temp cleanup; the target path is never touched
        # on failure, so a previous file there stays intact.
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return target


def atomic_write_bytes(path: str | Path, data: bytes) -> Path:
    """Atomically write ``data`` to ``path`` (R21).

    Same contract as :func:`atomic_write_text`: temp file + ``os.replace``
    only after the full payload is written; on failure the target is
    untouched and the temp file is unlinked. Returns the target path.
    """
    target = Path(path)
    tmp_path = _atomic_tmp_path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        tmp_path.write_bytes(data)
        os.replace(tmp_path, target)
    except BaseException:
        # Best-effort temp cleanup; the target path is never touched
        # on failure, so a previous file there stays intact.
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return target

_CUE_ID_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")
_CONTROL_RE = re.compile(r"[\x00-\x1f]")


def sandboxed_path(value: str | Path, root: str | Path) -> Path:
    """Resolve a caller-supplied path and require it to stay under ``root``.

    Relative values are resolved against ``root``; absolute values are
    honoured only when they already live under ``root``. ``..`` escapes
    and symlinks pointing outside ``root`` raise :class:`ValueError`.
    """
    root_resolved = Path(root).resolve()
    path = Path(str(value))
    candidate = (root_resolved / path).resolve() if not path.is_absolute() else path.resolve()
    if not candidate.is_relative_to(root_resolved):
        raise ValueError(f"Blocked path outside vault root {root_resolved}: {value!r}")
    return candidate


def read_allowlist() -> tuple[Path, ...]:
    """Directories outside the vault root that read tools may access (M4 / R6).

    From ``VAULT_READ_ALLOWLIST`` (``os.pathsep``-separated absolute
    paths). Defaults to EMPTY — no outside directory is allowed until
    Glenn adds one. Decision D7 (is there any legitimate outside-vault
    cue dir?) is still open; an empty allowlist is the hard-jail
    default, not a decision. Only absolute entries are honoured;
    relative entries are ignored.
    """
    out: list[Path] = []
    for entry in os.environ.get(VAULT_READ_ALLOWLIST_ENV, "").split(os.pathsep):
        entry = entry.strip()
        if not entry:
            continue
        p = Path(entry)
        if p.is_absolute():
            out.append(p.resolve())
    return tuple(out)


def sandboxed_read_path(
    value: str | Path,
    root: str | Path,
    allowlist: tuple[Path, ...] | None = None,
) -> Path:
    """Resolve a caller-supplied READ path (M4 / R6).

    Same resolution as :func:`sandboxed_path` — relative values resolve
    against ``root``, absolute values are honoured, ``..`` escapes and
    symlinks pointing outside are collapsed by ``Path.resolve()`` —
    but a read path is additionally allowed when it sits under a
    directory on the read allowlist (see :func:`read_allowlist`).
    ``allowlist=None`` reads it from the environment; pass an explicit
    tuple (possibly empty) to override it. Write paths must keep using
    :func:`sandboxed_path` — the allowlist never applies to writes.
    """
    root_resolved = Path(root).resolve()
    path = Path(str(value))
    candidate = (root_resolved / path).resolve() if not path.is_absolute() else path.resolve()
    if candidate.is_relative_to(root_resolved):
        return candidate
    if allowlist is None:
        allowlist = read_allowlist()
    for base in allowlist:
        if candidate.is_relative_to(base):
            return candidate
    raise ValueError(f"Blocked read path outside vault root {root_resolved}: {value!r}")


def sandboxed_output(value: str | Path | None, default_rel: str, root: str | Path) -> Path:
    """Resolve a caller-supplied output root under ``root`` (M45).

    ``None``/empty falls back to ``<default-output-base>/<default_rel>``,
    where the base is ``VAULT_OUTPUT_DIR`` when set, else
    ``<VAULT_ROOT or root>/generated_bundles`` (W3) — so a frozen service
    with the env override set never writes next to the exe. Anything
    else goes through :func:`sandboxed_path`.
    """
    if value is None or str(value).strip() == "":
        return resolve_default_output_dir(root) / default_rel
    return sandboxed_path(value, root)


def join_under(base: str | Path, *parts: str | Path) -> Path:
    """Join ``parts`` onto ``base`` and require the result to stay under it.

    Use for caller-controlled filenames (cue ``source``/``id``) so a
    ``../`` segment can never escape the containing directory (M37).
    """
    base_resolved = Path(base).resolve()
    target = base_resolved.joinpath(*[str(p) for p in parts]).resolve()
    if not target.is_relative_to(base_resolved):
        raise ValueError(f"Blocked path escaping {base_resolved}: {parts!r}")
    return target


def clamp_dimension(value: object, default: int) -> int:
    """Clamp an image dimension to MIN_IMAGE_DIMENSION..MAX_IMAGE_DIMENSION."""
    try:
        return min(MAX_IMAGE_DIMENSION, max(MIN_IMAGE_DIMENSION, int(value)))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return min(MAX_IMAGE_DIMENSION, max(MIN_IMAGE_DIMENSION, default))


def clamp_sprite_grid(
    cols: object, rows: object, cell: object
) -> tuple[int, int, int]:
    """Clamp a sprite-sheet grid; also cap the sheet at 4096 px per side."""
    try:
        cols_i = int(cols)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        cols_i = 4
    try:
        rows_i = int(rows)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        rows_i = 2
    try:
        cell_i = int(cell)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        cell_i = 256
    cols_i = min(MAX_SPRITE_COLS, max(MIN_SPRITE_COLS, cols_i))
    rows_i = min(MAX_SPRITE_ROWS, max(MIN_SPRITE_ROWS, rows_i))
    cell_i = min(MAX_SPRITE_CELL, max(MIN_SPRITE_CELL, cell_i))
    # The normalisation canvas is cell*cols by cell*rows; keep it bounded
    # even when every individual value is in range (64 cols x 512 cell
    # would otherwise be a 32768 px wide canvas).
    sheet_cap = max(1, MAX_SPRITE_SHEET_DIMENSION // max(cols_i, rows_i))
    cell_i = min(cell_i, sheet_cap)
    return cols_i, rows_i, cell_i


def clamp_bgm_duration(value: object, default: float = 8.0) -> float:
    """Clamp a BGM loop duration to MIN_BGM_DURATION_S..MAX_DURATION_S."""
    try:
        return min(MAX_DURATION_S, max(MIN_BGM_DURATION_S, float(value)))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return min(MAX_DURATION_S, max(MIN_BGM_DURATION_S, default))


def clamp_sfx_duration(value: object, default: float = 0.25) -> float:
    """Clamp a procedural SFX duration to MIN_SFX_DURATION_S..MAX_DURATION_S."""
    try:
        return min(MAX_DURATION_S, max(MIN_SFX_DURATION_S, float(value)))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return min(MAX_DURATION_S, max(MIN_SFX_DURATION_S, default))


def clamp_diffusion_steps(value: object, default: int = 24) -> int:
    """Clamp diffusion ``steps`` to MIN_DIFFUSION_STEPS..MAX_DIFFUSION_STEPS."""
    try:
        return min(MAX_DIFFUSION_STEPS, max(MIN_DIFFUSION_STEPS, int(value)))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return min(MAX_DIFFUSION_STEPS, max(MIN_DIFFUSION_STEPS, default))


def clamp_cfg_guidance(value: object, default: float = 6.5) -> float:
    """Clamp diffusion ``cfg_guidance`` to MIN_CFG_GUIDANCE..MAX_CFG_GUIDANCE."""
    try:
        return min(MAX_CFG_GUIDANCE, max(MIN_CFG_GUIDANCE, float(value)))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return min(MAX_CFG_GUIDANCE, max(MIN_CFG_GUIDANCE, default))


def clamp_pack_list(items: object, max_items: int = MAX_AUDIO_PACK_ITEMS) -> list:
    """Truncate a caller-supplied pack list to its first ``max_items`` entries.

    Silent truncation, matching the other clamps in this module: a 500-kind
    pack forges its first 32 kinds instead of rendering 500 WAVs (m3).
    Non-list input yields an empty list (callers pass the defaults when
    the argument is ``None`` before calling this).
    """
    try:
        return list(items)[: max(1, int(max_items))]  # type: ignore[arg-type]
    except TypeError:
        return []


def _reject_non_public_ip(ip: ipaddress._BaseAddress, url: str) -> None:
    """Refuse a resolved address that is not a public unicast address (A1).

    Private, loopback, link-local, reserved and multicast addresses are
    all refused: a fetched URL must never resolve to an internal host
    (Ollama on 127.0.0.1:11450, cloud metadata on 169.254.169.254, or
    any RFC 1918 address). ``not is_global`` is checked too: it catches
    CGNAT shared space (100.64.0.0/10), which ``is_private`` misses on
    Python 3.12. Raises ``ValueError`` naming the address.
    """
    if (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or not ip.is_global
    ):
        raise ValueError(
            f"Blocked URL resolving to non-public address {ip}: {url!r}"
        )


def validate_http_url(url: str) -> str:
    """Allow only http/https URLs whose host resolves to a public IP (m25, A1).

    Scheme check first (``file://`` etc. rejected), then the destination
    check: an IP-literal host is checked directly, a hostname is resolved
    with :func:`socket.getaddrinfo` and EVERY resolved address must be
    public — one private address in the answer is enough to refuse, since
    the fetch may land on it. An unresolvable host is refused (fail
    closed: the fetch would fail anyway).

    Residual TOCTOU (A1 plan): this validates and the caller then fetches,
    so a rebinding resolver could swap the answer between the two calls.
    Closing it means pinning the resolved IP for the connection (custom
    connect + Host/SNI handling) — deliberately NOT done here: the
    operator-configured image API is the only URL source, and the
    validate-then-fetch shape is the plan's stated scope. Recorded, not
    hidden.
    """
    parsed = urllib.parse.urlparse(str(url).strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"Blocked non-http(s) URL: {url!r}")
    host = parsed.hostname
    if not host:
        raise ValueError(f"Blocked non-http(s) URL: {url!r}")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None:
        _reject_non_public_ip(ip, url)
        return str(url)
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError as exc:
        raise ValueError(
            f"Blocked URL with unresolvable host {host!r}: {url!r}"
        ) from exc
    if not infos:
        raise ValueError(f"Blocked URL with unresolvable host {host!r}: {url!r}")
    for info in infos:
        _reject_non_public_ip(ipaddress.ip_address(info[4][0]), url)
    return str(url)


def sanitize_cue_id(cue_id: object) -> str:
    """Validate a cue id for use as a filename and GDScript key (M37).

    Allows letters, digits, ``_``, ``-`` and ``.`` (leading char must not
    be ``-``/``.``); rejects ``/``, ``\\``, ``..`` and absolute paths.
    """
    text = str(cue_id).strip()
    if not text or ".." in text or not _CUE_ID_RE.match(text):
        raise ValueError(f"Blocked unsafe cue id: {cue_id!r}")
    return text


def escape_gdscript_string(value: object) -> str:
    """Escape a value interpolated into a double-quoted GDScript string (M37)."""
    text = str(value)
    text = text.replace("\\", "\\\\").replace('"', '\\"')
    text = text.replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")
    text = _CONTROL_RE.sub(lambda m: f"\\u{ord(m.group(0)):04x}", text)
    return text
