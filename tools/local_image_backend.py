# As Above, So Below. As Within, So Without.
# The Future Dictates the Past and the Past is Always Present.

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import shutil
from collections import OrderedDict
from pathlib import Path
import random
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio_service.image_utils import http_json as _http_json

DEFAULT_NEGATIVE = (
    "grid lines, text, watermark, labels, drop shadow, floor shadow, gradient background, "
    "blurry, anti-aliased halo, photorealistic background"
)

# R28 (m11): ComfyUI history poll cadence. Poll fast while a local job is
# most likely to finish quickly, then back off so a long job does not
# hammer the local server with a fresh HTTP round-trip every 0.25 s.
POLL_INTERVAL_FAST_S = 0.25
POLL_INTERVAL_SLOW_S = 1.0
POLL_FAST_WINDOW_S = 10.0


def poll_interval_s(elapsed_s: float) -> float:
    """Sleep between ComfyUI history polls after ``elapsed_s`` of polling.

    0.25 s for the first ~10 s (a fast local job is picked up up to
    ~0.75 s sooner than the old fixed 1.0 s cadence), then 1.0 s — the
    old cadence — for the rest of the job. The overall deadline is
    untouched: only the spacing between polls changes.
    """
    return POLL_INTERVAL_FAST_S if elapsed_s < POLL_FAST_WINDOW_S else POLL_INTERVAL_SLOW_S

CHROMA_SUFFIX = (
    "Completely flat uniform solid magenta (#FF00FF) background with zero grid lines, "
    "zero text, zero labels, and zero floor shadows."
)


# L2: Diffusers model revision pin. from_pretrained used to float on the
# repo's default branch, so an upstream push to `main` could silently
# change forge outputs. Every Diffusers load now passes an explicit
# commit SHA. The default is the stabilityai/sdxl-turbo `main` head
# live-verified 2026-12-06 via the Hugging Face API (`sha` field,
# lastModified 2024-07-10) — a real commit, not a branch/tag.
DEFAULT_DIFFUSERS_MODEL = "stabilityai/sdxl-turbo"
DEFAULT_DIFFUSERS_REVISION = "71153311d3dbb46851df1931d3ca6e939de83304"

# Weight-digest sentinel recorded in the image meta when the pinned
# snapshot is not in the local HF cache (weights never downloaded on
# this machine, or a fresh checkout). The forge run still succeeds —
# the manifest is honest that no weight hash was available instead of
# inventing one.
WEIGHT_DIGEST_UNAVAILABLE = "unavailable"

# Weight-file suffixes hashed into the digest. `.onnx_data` is the
# weight payload behind an `.onnx` graph. Config/tokenizer JSON and
# scheduler files are covered by the revision pin, not the digest.
WEIGHT_FILE_SUFFIXES = frozenset({".safetensors", ".bin", ".pt", ".onnx", ".onnx_data"})


def parse_diffusers_model_spec(spec: str) -> tuple[str, str | None]:
    """Split a ``model[@revision]`` spec into ``(model_id, revision|None)``.

    Model IDs never contain ``@``, so the last ``@`` is the separator.
    A trailing ``@`` with nothing after it means "no revision given".
    """
    spec = (spec or "").strip()
    if "@" in spec:
        model_id, revision = spec.rsplit("@", 1)
        return model_id.strip(), revision.strip() or None
    return spec, None


def resolve_diffusers_model() -> tuple[str, str]:
    """Resolve ``(model_id, revision)`` for the Diffusers backend.

    Precedence: ``LOCAL_DIFFUSERS_REVISION`` > the ``@revision`` suffix
    of ``LOCAL_DIFFUSERS_MODEL`` > the pinned default revision. The
    revision is always a concrete commit SHA in the default case, so a
    changed upstream ``main`` can no longer change forge outputs.
    """
    model_spec = os.environ.get("LOCAL_DIFFUSERS_MODEL", DEFAULT_DIFFUSERS_MODEL)
    model_id, spec_revision = parse_diffusers_model_spec(model_spec)
    revision = (
        os.environ.get("LOCAL_DIFFUSERS_REVISION", "").strip()
        or spec_revision
        or DEFAULT_DIFFUSERS_REVISION
    )
    return model_id or DEFAULT_DIFFUSERS_MODEL, revision


def _hf_hub_cache_dir() -> Path:
    """HF hub cache root, honouring huggingface_hub's own env knobs."""
    override = os.environ.get("HF_HUB_CACHE", "").strip()
    if override:
        return Path(override)
    home = os.environ.get("HF_HOME", "").strip()
    if home:
        return Path(home) / "hub"
    return Path.home() / ".cache" / "huggingface" / "hub"


def diffusers_snapshot_dir(model_id: str, revision: str) -> Path | None:
    """Local HF cache snapshot dir for ``(model_id, revision)``, or None.

    Layout: ``<hub>/models--<org>--<name>/snapshots/<revision>/``.
    """
    cache_name = "models--" + model_id.replace("/", "--")
    snap = _hf_hub_cache_dir() / cache_name / "snapshots" / revision
    return snap if snap.is_dir() else None


def _weight_file_sha256(path: Path) -> str:
    """SHA-256 of one cached weight file.

    Prefers the HF blob metadata etag when the file is a symlink into
    the hub cache's ``blobs/`` dir and its ``<blob>.json`` sidecar
    carries a 64-hex etag (for LFS uploads that etag IS the blob
    SHA-256) — the digest then costs no weight-byte reads. Otherwise
    streams the file.
    """
    resolved = path.resolve()
    if resolved.parent.name == "blobs":
        meta_path = Path(str(resolved) + ".json")
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            etag = str(meta.get("etag", "")).strip().strip('"')
            if len(etag) == 64 and all(c in "0123456789abcdef" for c in etag.lower()):
                return etag.lower()
        except (OSError, ValueError):
            pass
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def compute_weight_digest(snapshot_dir: Path) -> str | None:
    """Deterministic ``sha256:<hex>`` digest of a snapshot's weight files.

    Hashes the sorted ``(relative path, per-file sha256)`` manifest, so
    the digest changes iff a weight file's bytes (or the file set)
    change. Returns None when the snapshot holds no weight files.
    """
    entries: list[tuple[str, str]] = []
    for path in sorted(snapshot_dir.rglob("*")):
        if not path.is_file():
            continue
        if path.suffix not in WEIGHT_FILE_SUFFIXES:
            continue
        entries.append((path.relative_to(snapshot_dir).as_posix(), _weight_file_sha256(path)))
    if not entries:
        return None
    digest = hashlib.sha256()
    for rel, file_sha in entries:
        digest.update(f"{rel}\0{file_sha}\n".encode("utf-8"))
    return f"sha256:{digest.hexdigest()}"


def diffusers_weight_digest(model_id: str, revision: str) -> str:
    """Weight digest for the pinned snapshot, or ``WEIGHT_DIGEST_UNAVAILABLE``.

    No multi-GB download is ever attempted: the digest is computed from
    the weights already in the local HF cache, and reports unavailable
    when they are not there.
    """
    snap = diffusers_snapshot_dir(model_id, revision)
    if snap is None:
        return WEIGHT_DIGEST_UNAVAILABLE
    return compute_weight_digest(snap) or WEIGHT_DIGEST_UNAVAILABLE


# ---------------------------------------------------------------------------
# REA pass 2, Diffusers §2.4 — vault-native pipeline cache (P1), explicit
# install via snapshot_download (P2), memory offload ladder (P6), OOM /
# install / config error classification (P11). Confirms pass-1 InvokeAI
# I3: Diffusers ships NO in-memory pipeline cache — every from_pretrained
# constructs a fresh pipeline — so the cache must be vault code. All
# Diffusers/hub calls below are public API; nothing is copied from
# upstream. huggingface_hub is already a transitive dependency of
# diffusers (setup.py pins huggingface-hub>=1.32.0,<3.0).
#
# REA pass 3, huggingface_hub §2.1 (D1–D10, D12) — the install wrapper
# below closes the ten gaps pass 3 found in #109's install path, all as
# thin public-API calls (get_cached_repo_tree, HfApi.resolve_revision,
# snapshot_download dry_run / allow+ignore_patterns / tqdm_class /
# local_files_only / etag_timeout, is_offline_mode). Hub behaviour cited
# here was verified against huggingface_hub v2.6.0 (2026-12-04); the
# vault pins NO hub version (requirements.txt / pyproject.toml pin only
# numpy + Pillow) — pinning is Glenn's call (D12).
# ---------------------------------------------------------------------------

# huggingface_hub release the install wrapper's behaviour was verified
# against (pass 3, D12). Recorded here, not enforced: the vault pins no
# hub version, so a future hub release may change the behaviours below.
HF_HUB_VERSION_VERIFIED = "2.6.0"

# Explicit metadata-HEAD timeout (seconds) passed to every
# snapshot_download call (D10). The hub default is 10 s; an explicit
# value keeps a slow-network HEAD failure distinguishable from a hang.
# The env knobs HF_HUB_ETAG_TIMEOUT / HF_HUB_DOWNLOAD_TIMEOUT still
# apply to hub calls the vault does not pass etag_timeout to.
HF_HUB_ETAG_TIMEOUT_S = 30.0

# Disk-space gate multiplier (D6): free space must be >= this multiple
# of the dry-run bytes to fetch before an install starts — the fleet's
# GGUF D6 gate is the precedent.
INSTALL_DISK_SPACE_MULTIPLIER = 2

# Offload rungs, cheapest first: whole pipeline on device, then
# model-level CPU offload, then leaf-level sequential offload (P6).
OFFLOAD_RUNGS = ("none", "model", "sequential")

# Default cache budget: 8 GiB of resident pipeline weights. Override
# with LOCAL_DIFFUSERS_CACHE_BYTES (bytes, int).
DEFAULT_PIPELINE_CACHE_BYTES = 8 * 1024**3

_PIPELINE_CACHE: OrderedDict = OrderedDict()
_PIPELINE_CACHE_SIZES: dict = {}
_PIPELINE_CACHE_BYTES = 0
_PIPELINE_CACHE_LOCK = threading.Lock()


def pipeline_cache_budget_bytes() -> int:
    """Cache byte budget from ``LOCAL_DIFFUSERS_CACHE_BYTES`` or default."""
    raw = os.environ.get("LOCAL_DIFFUSERS_CACHE_BYTES", "").strip()
    if raw:
        try:
            return max(0, int(raw))
        except ValueError:
            pass
    return DEFAULT_PIPELINE_CACHE_BYTES


def pipeline_cache_info() -> dict:
    """Snapshot of the pipeline cache (entries, bytes, keys)."""
    with _PIPELINE_CACHE_LOCK:
        return {
            "entries": len(_PIPELINE_CACHE),
            "bytes": _PIPELINE_CACHE_BYTES,
            "keys": [list(key) for key in _PIPELINE_CACHE.keys()],
        }


def clear_pipeline_cache() -> None:
    """Empty the pipeline cache (tests; shutdown)."""
    global _PIPELINE_CACHE_BYTES
    with _PIPELINE_CACHE_LOCK:
        _PIPELINE_CACHE.clear()
        _PIPELINE_CACHE_SIZES.clear()
        _PIPELINE_CACHE_BYTES = 0


def _snapshot_weight_bytes(model_id: str, revision: str) -> int:
    """Weight bytes in the cached snapshot, or 0 when not cached.

    Unknown size counts as 0 — the entry is still cached, it just does
    not consume budget until its snapshot exists on disk.
    """
    snap = diffusers_snapshot_dir(model_id, revision)
    if snap is None:
        return 0
    total = 0
    for path in snap.rglob("*"):
        if path.is_file() and path.suffix in WEIGHT_FILE_SUFFIXES:
            try:
                total += path.stat().st_size
            except OSError:
                pass
    return total


def _pipeline_cache_key(model_id: str, revision: str, dtype, device: str, offload_rung: str) -> tuple:
    # The offload rung is part of the key: offload hooks live on the
    # instance (P1), so a cached pipeline must never be handed to a
    # caller expecting a different offload configuration — and a cached
    # instance is never mutated after fill time.
    return (model_id, revision, str(dtype), device, offload_rung)


def _evict_pipeline(model_id: str, revision: str, dtype, device: str, offload_rung: str) -> None:
    """Drop one cache entry (failed load/generate must never be reused)."""
    global _PIPELINE_CACHE_BYTES
    key = _pipeline_cache_key(model_id, revision, dtype, device, offload_rung)
    with _PIPELINE_CACHE_LOCK:
        if key in _PIPELINE_CACHE:
            del _PIPELINE_CACHE[key]
            _PIPELINE_CACHE_BYTES -= _PIPELINE_CACHE_SIZES.pop(key, 0)


def _load_pipeline(model_id: str, revision: str, dtype, device: str, offload_rung: str):
    """Load one pipeline and fix its offload configuration at fill time.

    ``variant="fp16"`` + ``use_safetensors=True`` + ``dtype={...}``
    (P4/P5) replace the deprecated bare ``torch_dtype`` call: the load
    now fails loudly if the fp16 safetensors variant is missing instead
    of silently loading fp32 weights and casting. The fp16 variant is
    requested on CUDA only — the CPU path keeps fp32 weights.
    """
    from diffusers import AutoPipelineForText2Image

    kwargs: dict = {
        "revision": revision,
        "use_safetensors": True,
        "dtype": {"default": dtype},
    }
    if device == "cuda":
        kwargs["variant"] = "fp16"
    pipe = AutoPipelineForText2Image.from_pretrained(model_id, **kwargs)
    pipe = pipe.to(device)
    if offload_rung == "model":
        pipe.enable_model_cpu_offload()
    elif offload_rung == "sequential":
        pipe.enable_sequential_cpu_offload()
    return pipe


def get_cached_pipeline(model_id: str, revision: str, dtype, device: str, offload_rung: str):
    """Return ``(pipeline, cache_hit)`` for the key, loading on a miss.

    LRU eviction under the byte budget; the size of a newly loaded
    pipeline is its cached snapshot's weight bytes (0 when the snapshot
    is not on disk yet). An entry larger than the whole budget still
    loads — it evicts everything else and stands alone.
    """
    key = _pipeline_cache_key(model_id, revision, dtype, device, offload_rung)
    with _PIPELINE_CACHE_LOCK:
        pipe = _PIPELINE_CACHE.get(key)
        if pipe is not None:
            _PIPELINE_CACHE.move_to_end(key)
            return pipe, True
    pipe = _load_pipeline(model_id, revision, dtype, device, offload_rung)
    size = _snapshot_weight_bytes(model_id, revision)
    global _PIPELINE_CACHE_BYTES
    with _PIPELINE_CACHE_LOCK:
        existing = _PIPELINE_CACHE.get(key)
        if existing is not None:
            _PIPELINE_CACHE.move_to_end(key)
            return existing, True
        budget = pipeline_cache_budget_bytes()
        while _PIPELINE_CACHE and _PIPELINE_CACHE_BYTES + size > budget:
            old_key, _ = _PIPELINE_CACHE.popitem(last=False)
            _PIPELINE_CACHE_BYTES -= _PIPELINE_CACHE_SIZES.pop(old_key, 0)
        _PIPELINE_CACHE[key] = pipe
        _PIPELINE_CACHE_SIZES[key] = size
        _PIPELINE_CACHE_BYTES += size
        return pipe, False


def diffusers_download_patterns(device: str) -> tuple[list[str], list[str]]:
    """``(allow_patterns, ignore_patterns)`` for the install download (D3).

    Only the files ``from_pretrained`` will load: model index/config,
    tokenizer, scheduler (``*.json`` / ``*.txt`` / ``*.model``) plus the
    weight variant the load requests. On CUDA that is the fp16
    safetensors variant (``_load_pipeline`` passes ``variant="fp16"``);
    on CPU the fp32 weights may be safetensors or ``.bin``, so both
    stay allowed. ``*.onnx`` / ``*.pt`` / ``*.msgpack`` / docs are never
    loaded and are ignored on both paths. The D1 completeness check is
    the safety net if this list ever drifts from what the load needs.
    """
    base_allow = ["*.json", "*.txt", "*.model"]
    if device == "cuda":
        return (
            base_allow + ["*.fp16.safetensors"],
            ["*.onnx", "*.bin", "*.pt", "*.msgpack", "*.md"],
        )
    return (
        base_allow + ["*.safetensors", "*.bin"],
        ["*.onnx", "*.pt", "*.msgpack", "*.md"],
    )


def _is_hex_sha(value: str) -> bool:
    """True when ``value`` is a 40-char lowercase hex commit SHA."""
    return len(value) == 40 and all(c in "0123456789abcdef" for c in value.lower())


def _cached_repo_tree(model_id: str, revision: str):
    """Cached hub tree listing for ``(model_id, revision)``, or None (D1/D2).

    Public API ``get_cached_repo_tree`` — no network; the listing is the
    ``trees/<commit>.json`` file a previous download wrote. Returns None
    when nothing is cached (or the hub is not importable), in which case
    the install probe falls back to the digest-only check #109 had.
    """
    try:
        from huggingface_hub import get_cached_repo_tree

        return get_cached_repo_tree(model_id, revision=revision)
    except Exception:  # noqa: BLE001 — no cached tree is a fallback, not a failure
        return None


def _filter_tree_paths(paths, allow_patterns, ignore_patterns) -> list[str]:
    """Tree paths surviving the download's allow/ignore patterns (D1).

    Same fnmatch semantics the hub's ``filter_repo_objects`` applies:
    keep what matches an allow pattern (all, when allow is empty),
    then drop what matches an ignore pattern.
    """
    kept = list(paths)
    if allow_patterns:
        kept = [
            p for p in kept
            if any(fnmatch.fnmatch(p, pat) for pat in allow_patterns)
        ]
    if ignore_patterns:
        kept = [
            p for p in kept
            if not any(fnmatch.fnmatch(p, pat) for pat in ignore_patterns)
        ]
    return kept


def _snapshot_missing_files(
    snap: Path, tree, allow_patterns, ignore_patterns
) -> list[str]:
    """Expected files (per the cached tree) absent from ``snap`` (D1).

    A killed download that left 6 of 7 weight files must not read as
    "installed": every file the tree expects after pattern filtering
    must exist under the snapshot dir. Returns [] when there is no
    cached tree to check against.
    """
    if tree is None:
        return []
    expected = _filter_tree_paths(
        [entry.path for entry in tree], allow_patterns, ignore_patterns
    )
    return [rel for rel in expected if not (snap / rel).is_file()]


def _verify_snapshot_weights(snap: Path, tree) -> list[str]:
    """Weight files whose bytes disagree with the hub's expected hash (D2).

    Compares each weight file's actual SHA-256 (streamed from disk)
    against the cached tree listing's ``lfs.sha256``. Files with no LFS
    entry in the tree (git-tracked, non-LFS weights) cannot be checked
    this way and are skipped — the digest still covers them. Returns the
    relative paths that mismatch. [] when there is no cached tree.
    """
    if tree is None:
        return []
    expected = {}
    for entry in tree:
        lfs = getattr(entry, "lfs", None)
        sha = getattr(lfs, "sha256", None) if lfs is not None else None
        if sha:
            expected[entry.path] = str(sha).lower()
    mismatched: list[str] = []
    for path in sorted(snap.rglob("*")):
        if not path.is_file() or path.suffix not in WEIGHT_FILE_SUFFIXES:
            continue
        rel = path.relative_to(snap).as_posix()
        want = expected.get(rel)
        if want is None:
            continue
        digest = hashlib.sha256()
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != want:
            mismatched.append(rel)
    return mismatched


def _resolve_revision_sha(model_id: str, revision: str) -> str | None:
    """Resolve ``revision`` to a commit SHA once, at install time (D4).

    Public API ``HfApi.resolve_revision``. Best-effort: None when the
    hub is not importable, offline, or the revision cannot be resolved
    — callers fall back to the snapshot folder name, which the hub
    names by commit hash.
    """
    try:
        from huggingface_hub import HfApi

        resolved = HfApi().resolve_revision(model_id, revision=revision)
        sha = getattr(resolved, "resolved", None) or str(resolved)
        return sha if _is_hex_sha(str(sha)) else None
    except Exception:  # noqa: BLE001 — unresolved revision is a fallback, not a failure
        return None


def _snapshot_folder_revision(snap: Path, revision: str) -> str:
    """Commit SHA for an installed snapshot, from its folder name (D4).

    ``snapshot_download`` names the snapshot folder by commit hash, so
    the folder name IS the resolved revision when it is a 40-hex SHA;
    otherwise the requested revision is returned unchanged.
    """
    return snap.name if _is_hex_sha(snap.name) else revision


def _is_offline_mode() -> bool:
    """True when the hub is in offline mode (D8).

    Public API ``is_offline_mode()`` when the hub is importable;
    otherwise the ``HF_HUB_OFFLINE`` / ``TRANSFORMERS_OFFLINE`` env
    knobs the hub itself honours.
    """
    try:
        from huggingface_hub import is_offline_mode

        return bool(is_offline_mode())
    except Exception:  # noqa: BLE001 — hub not importable: read the env knobs directly
        return os.environ.get("HF_HUB_OFFLINE", "").strip() == "1" or (
            os.environ.get("TRANSFORMERS_OFFLINE", "").strip() == "1"
        )


def _is_hub_error_named(exc: BaseException, names: tuple[str, ...]) -> bool:
    """True when ``exc``'s class (or any base) has one of ``names`` (D8).

    Name-based so the check works without importing huggingface_hub
    (which is lazily imported and absent on this VM's test path).
    """
    return any(cls.__name__ in names for cls in type(exc).__mro__)


class _RecordingTqdm:
    """tqdm-compatible recorder for install progress (D7).

    Passed as ``tqdm_class`` to ``snapshot_download``; every instance
    records its ``total`` at construction and every ``update(n)`` into
    the module-level progress record, readable via ``install_progress()``
    (the shape ``forge_status`` can surface). Instances are created per
    file (plus the hub's aggregated bars), possibly from several
    download threads, so the shared counters are lock-guarded. Only the
    interface is modelled on the hub's ``_AggregatedTqdm`` — no hub code
    is copied.
    """

    _lock = threading.Lock()
    _bytes_done = 0
    _bytes_total = 0

    def __init__(self, *args, **kwargs):
        total = kwargs.get("total")
        if total:
            with type(self)._lock:
                type(self)._bytes_total += int(total)

    def update(self, n: int = 1) -> None:
        if n:
            with type(self)._lock:
                type(self)._bytes_done += int(n)

    def refresh(self) -> None:
        return None

    def close(self) -> None:
        return None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
        return False


def reset_install_progress() -> None:
    """Zero the install progress record (tests; new install)."""
    with _RecordingTqdm._lock:
        _RecordingTqdm._bytes_done = 0
        _RecordingTqdm._bytes_total = 0


def install_progress() -> dict:
    """Snapshot of the install progress record (D7).

    ``bytes_done`` / ``bytes_total`` aggregate the per-file bars the hub
    drives through ``_RecordingTqdm``; ``complete`` is True once done
    reaches total (and total is non-zero).
    """
    with _RecordingTqdm._lock:
        done = _RecordingTqdm._bytes_done
        total = _RecordingTqdm._bytes_total
    return {
        "bytes_done": done,
        "bytes_total": total,
        "complete": total > 0 and done >= total,
    }


def _install_dry_run(
    model_id: str, revision: str, allow_patterns, ignore_patterns
) -> dict:
    """Dry-run pre-flight for an install (D5).

    ``snapshot_download(dry_run=True)`` returns the file list + bytes
    to fetch without downloading. Never raises for a dry-run failure:
    returns a ``dry_run_failed`` status carrying the error, so callers
    can decide (the install path treats it as "gate unavailable" and
    proceeds; a direct dry-run caller reports it).
    """
    from huggingface_hub import snapshot_download

    try:
        files = snapshot_download(
            repo_id=model_id,
            revision=revision,
            allow_patterns=allow_patterns,
            ignore_patterns=ignore_patterns,
            etag_timeout=HF_HUB_ETAG_TIMEOUT_S,
            dry_run=True,
        )
    except Exception as exc:  # noqa: BLE001 — offline / unreachable hub is a status, not a raise
        return {
            "status": "dry_run_failed",
            "model_id": model_id,
            "revision": revision,
            "error": f"{type(exc).__name__}: {exc}",
        }
    entries = [
        {
            "filename": info.filename,
            "file_size": info.file_size,
            "is_cached": bool(info.is_cached),
            "will_download": bool(info.will_download),
        }
        for info in files
    ]
    bytes_to_fetch = sum(
        (info.file_size or 0) for info in files if info.will_download
    )
    resolved = None
    if files:
        commit = getattr(files[0], "commit_hash", None)
        if commit and _is_hex_sha(str(commit)):
            resolved = str(commit)
    return {
        "status": "dry_run",
        "model_id": model_id,
        "revision": revision,
        "resolved_revision": resolved or revision,
        "files": entries,
        "bytes_to_fetch": bytes_to_fetch,
        "file_count": len(entries),
        "will_download_count": sum(1 for e in entries if e["will_download"]),
    }


def _disk_space_gate(bytes_to_fetch: int) -> dict | None:
    """Disk-space gate for an install (D6).

    Requires free space on the hub cache volume >= 2x the dry-run bytes
    to fetch. Returns a failure dict when the gate trips, else None.
    ``bytes_to_fetch == 0`` (everything cached) always passes.
    """
    if bytes_to_fetch <= 0:
        return None
    cache_dir = _hf_hub_cache_dir()
    target = cache_dir
    while not target.exists():
        parent = target.parent
        if parent == target:
            break
        target = parent
    try:
        free = shutil.disk_usage(str(target)).free
    except OSError:
        return None
    required = INSTALL_DISK_SPACE_MULTIPLIER * bytes_to_fetch
    if free < required:
        return {
            "status": "insufficient_disk_space",
            "bytes_to_fetch": bytes_to_fetch,
            "required_free_bytes": required,
            "free_bytes": free,
            "cache_dir": str(cache_dir),
        }
    return None


def classify_diffusers_error(exc: BaseException) -> str:
    """Classify a Diffusers load/generate failure (P11 — absent upstream).

    Diffusers has zero OutOfMemoryError handling anywhere on the load
    or generate path, so the vault classifies itself: ``"oom"`` (retry
    at the next offload rung), ``"install_incomplete"`` (run the P2
    install step), ``"config"`` (bad variant name etc.), ``"remote"``
    (D8 — the Hub refused to serve: 401 / gated repo / repo not found;
    NOT a missing local install), ``"unknown"``.
    torch.OutOfMemoryError subclasses RuntimeError, so the check is by
    class name + message, not by importing torch.
    """
    name = type(exc).__name__
    msg = str(exc).lower()
    if name == "OutOfMemoryError" or "out of memory" in msg:
        return "oom"
    if isinstance(exc, ValueError):
        return "config"
    # D8: HfHubHTTPError subclasses OSError, so the EnvironmentError
    # branch below would swallow Hub refusals as "install_incomplete"
    # and tell the operator to reinstall a model the Hub refuses to
    # serve. Check the hub HTTP taxonomy FIRST: by class name (covers
    # HfHubHTTPError, RepositoryNotFoundError, GatedRepoError,
    # RevisionNotFoundError, RemoteEntryNotFoundError), by response
    # status when the exception carries one, and by message markers.
    if _is_hub_error_named(
        exc,
        (
            "HfHubHTTPError",
            "RepositoryNotFoundError",
            "GatedRepoError",
            "RevisionNotFoundError",
            "RemoteEntryNotFoundError",
        ),
    ):
        return "remote"
    response = getattr(exc, "response", None)
    status = getattr(response, "status_code", None)
    if status in (401, 403, 404):
        return "remote"
    if "gated" in msg or "401" in msg or "unauthorized" in msg:
        return "remote"
    if isinstance(exc, (FileNotFoundError, EnvironmentError)):
        return "install_incomplete"
    if "not found" in msg or "no such file" in msg or "missing" in msg:
        return "install_incomplete"
    return "unknown"


def install_diffusers_model(
    model_id: str,
    revision: str | None = None,
    *,
    dry_run: bool = False,
    offline: bool = False,
    device: str | None = None,
) -> dict:
    """Explicitly install ``(model_id, revision)`` via snapshot_download (P2).

    Verified against huggingface_hub v2.6.0 (pass 3, D12); the vault
    pins no hub version, so this behaviour floats with the installed
    hub — see the module header.

    What the hub provides, accurately (D9 — correcting pass 2): atomic
    publish, per-etag locking, and file-granularity restart (finished
    files are skipped on a re-run) plus byte resume *within* one
    download call (up to 5 mid-stream retries). Cross-run HTTP byte
    resume does NOT exist in v2.6.0: a killed download restarts the
    interrupted file from byte 0 (the process-unique ``.incomplete``
    temp file is deleted on failure, deliberately — upstream PR #4228).
    Only Xet-backed files resume across runs, via ``hf_xet``.

    The vault adds, on top of the download (pass 3, D1–D8, D10):

    - D1: the ``already_installed`` probe checks completeness against
      the cached tree listing — a partial snapshot reports
      ``incomplete`` with the missing files, never "installed".
    - D2: each weight file's actual SHA-256 is compared against the
      tree listing's ``lfs_sha256``; a corrupt-but-present file reports
      ``corrupt`` with the offending files.
    - D3: only the files ``from_pretrained`` will load are downloaded
      (allow/ignore patterns; CUDA takes the fp16 safetensors variant,
      CPU keeps fp32 safetensors + ``.bin``).
    - D4: the revision is resolved once to a commit SHA (``HfApi``,
      falling back to the snapshot folder name) and recorded as
      ``resolved_revision``.
    - D5: ``dry_run=True`` returns the file list + bytes to fetch
      without downloading.
    - D6: the download is gated on free disk space >= 2x the dry-run
      bytes to fetch; tripping the gate reports
      ``insufficient_disk_space`` instead of failing mid-download.
    - D7: a recording tqdm class feeds ``install_progress()``.
    - D8: an explicit offline branch (``offline=True`` or
      ``HF_HUB_OFFLINE``) uses ``local_files_only`` and reports
      ``offline_incomplete`` with the missing files; Hub refusals
      (401 / gated / not found) are NOT flattened into
      ``install_incomplete`` — see ``classify_diffusers_error``.
    - D10: an explicit ``etag_timeout`` (30 s) is passed, so a
      metadata-HEAD failure is distinguishable from a hang.

    A snapshot already on disk, complete and verified, is reported
    ``already_installed`` without any network. Returns a status dict;
    never raises for a missing snapshot — callers check ``status``.
    ``device`` (``"cuda"`` / ``"cpu"``) picks the D3 pattern set;
    when omitted it is probed via torch when importable, else "cpu"
    (the safe superset).
    """
    if revision is None:
        _, revision = resolve_diffusers_model()
    if device is None:
        try:
            import torch

            device = "cuda" if torch.cuda.is_available() else "cpu"
        except Exception:  # noqa: BLE001 — torch absent: CPU patterns are the safe superset
            device = "cpu"
    allow_patterns, ignore_patterns = diffusers_download_patterns(device)

    if dry_run:
        return _install_dry_run(model_id, revision, allow_patterns, ignore_patterns)

    snap = diffusers_snapshot_dir(model_id, revision)
    if snap is not None:
        digest = compute_weight_digest(snap)
        if digest is not None:
            tree = _cached_repo_tree(model_id, revision)
            missing = _snapshot_missing_files(snap, tree, allow_patterns, ignore_patterns)
            mismatched = _verify_snapshot_weights(snap, tree)
            base = {
                "model_id": model_id,
                "revision": revision,
                "resolved_revision": _snapshot_folder_revision(snap, revision),
                "snapshot_dir": str(snap),
                "weight_digest": digest,
                "completeness": "complete" if tree is not None else "unchecked",
                "integrity": "verified" if tree is not None else "unchecked",
            }
            if missing:
                return {**base, "status": "incomplete", "missing_files": missing}
            if mismatched:
                return {**base, "status": "corrupt", "mismatched_files": mismatched}
            return {**base, "status": "already_installed"}

    from huggingface_hub import snapshot_download

    download_kwargs: dict = {
        "repo_id": model_id,
        "revision": revision,
        "allow_patterns": allow_patterns,
        "ignore_patterns": ignore_patterns,
        "tqdm_class": _RecordingTqdm,
        "etag_timeout": HF_HUB_ETAG_TIMEOUT_S,
    }

    if offline or _is_offline_mode():
        # D8: explicit offline branch — no network; the hub raises
        # IncompleteSnapshotError / LocalEntryNotFoundError when the
        # cached snapshot cannot serve the request.
        try:
            path = snapshot_download(local_files_only=True, **download_kwargs)
        except Exception as exc:  # noqa: BLE001 — offline failure is a status, not a raise
            if _is_hub_error_named(
                exc,
                ("IncompleteSnapshotError", "LocalEntryNotFoundError", "OfflineModeIsEnabled"),
            ):
                tree = _cached_repo_tree(model_id, revision)
                missing = (
                    _snapshot_missing_files(snap, tree, allow_patterns, ignore_patterns)
                    if snap is not None and tree is not None
                    else []
                )
                return {
                    "status": "offline_incomplete",
                    "model_id": model_id,
                    "revision": revision,
                    "resolved_revision": _resolve_revision_sha(model_id, revision) or revision,
                    "snapshot_dir": str(snap) if snap is not None else None,
                    "missing_files": missing,
                    "error": f"{type(exc).__name__}: {exc}",
                }
            raise
        snap = Path(path)
        digest = compute_weight_digest(snap)
        if digest is None:
            return {
                "status": "incomplete",
                "model_id": model_id,
                "revision": revision,
                "resolved_revision": _snapshot_folder_revision(snap, revision),
                "snapshot_dir": str(snap),
                "weight_digest": WEIGHT_DIGEST_UNAVAILABLE,
            }
        return {
            "status": "already_installed",
            "model_id": model_id,
            "revision": revision,
            "resolved_revision": _snapshot_folder_revision(snap, revision),
            "snapshot_dir": str(snap),
            "weight_digest": digest,
        }

    # D5+D6: pre-flight dry run feeds the disk-space gate. Best-effort:
    # an old hub without dry_run support (or an unreachable Hub) must
    # not block a download that could still succeed — the gate is
    # recorded as unavailable and the download proceeds.
    gate: dict | None = None
    preflight = _install_dry_run(model_id, revision, allow_patterns, ignore_patterns)
    if preflight["status"] == "dry_run":
        gate = _disk_space_gate(preflight["bytes_to_fetch"])
        if gate is not None:
            return {
                **gate,
                "model_id": model_id,
                "revision": revision,
                "resolved_revision": preflight.get("resolved_revision", revision),
            }
        disk_gate: dict = {
            "checked": True,
            "bytes_to_fetch": preflight["bytes_to_fetch"],
            "required_free_bytes": INSTALL_DISK_SPACE_MULTIPLIER * preflight["bytes_to_fetch"],
        }
    else:
        disk_gate = {"checked": False, "reason": preflight.get("error", "dry run unavailable")}

    reset_install_progress()
    path = snapshot_download(**download_kwargs)
    snap = Path(path)
    digest = compute_weight_digest(snap)
    if digest is None:
        return {
            "status": "incomplete",
            "model_id": model_id,
            "revision": revision,
            "resolved_revision": _snapshot_folder_revision(snap, revision),
            "snapshot_dir": str(snap),
            "weight_digest": WEIGHT_DIGEST_UNAVAILABLE,
            "disk_space_gate": disk_gate,
            "install_progress": install_progress(),
        }
    return {
        "status": "installed",
        "model_id": model_id,
        "revision": revision,
        "resolved_revision": _resolve_revision_sha(model_id, revision)
        or _snapshot_folder_revision(snap, revision),
        "snapshot_dir": str(snap),
        "weight_digest": digest,
        "disk_space_gate": disk_gate,
        "install_progress": install_progress(),
    }


def build_comfyui_workflow(
    prompt: str,
    negative_prompt: str,
    width: int,
    height: int,
    steps: int,
    cfg: float,
    seed: int,
    checkpoint: str,
) -> dict:
    return {
        "3": {
            "class_type": "KSampler",
            "inputs": {
                "seed": seed,
                "steps": steps,
                "cfg": cfg,
                "sampler_name": "euler",
                "scheduler": "normal",
                "denoise": 1.0,
                "model": ["4", 0],
                "positive": ["6", 0],
                "negative": ["7", 0],
                "latent_image": ["5", 0],
            },
        },
        "4": {
            "class_type": "CheckpointLoaderSimple",
            "inputs": {"ckpt_name": checkpoint},
        },
        "5": {
            "class_type": "EmptyLatentImage",
            "inputs": {"width": width, "height": height, "batch_size": 1},
        },
        "6": {
            "class_type": "CLIPTextEncode",
            "inputs": {"text": prompt, "clip": ["4", 1]},
        },
        "7": {
            "class_type": "CLIPTextEncode",
            "inputs": {"text": negative_prompt, "clip": ["4", 1]},
        },
        "8": {
            "class_type": "VAEDecode",
            "inputs": {"samples": ["3", 0], "vae": ["4", 2]},
        },
        "9": {
            "class_type": "SaveImage",
            "inputs": {"filename_prefix": "vault_sheet", "images": ["8", 0]},
        },
    }


def generate_via_comfyui(
    prompt: str,
    negative_prompt: str,
    output_path: Path,
    width: int,
    height: int,
    steps: int,
    cfg: float,
    seed: int,
    comfy_url: str,
    checkpoint: str,
    poll_timeout_s: int = 300,
) -> dict:
    base = comfy_url.rstrip("/")
    workflow = build_comfyui_workflow(
        prompt=prompt,
        negative_prompt=negative_prompt,
        width=width,
        height=height,
        steps=steps,
        cfg=cfg,
        seed=seed,
        checkpoint=checkpoint,
    )
    queued = _http_json(f"{base}/prompt", {"prompt": workflow}, timeout=30)
    prompt_id = queued["prompt_id"]

    deadline = time.monotonic() + poll_timeout_s
    poll_started = time.monotonic()
    image_meta = None
    while time.monotonic() < deadline:
        history = _http_json(f"{base}/history/{prompt_id}", timeout=30)
        if prompt_id in history:
            outputs = history[prompt_id].get("outputs", {})
            for node_out in outputs.values():
                images = node_out.get("images", [])
                if images:
                    image_meta = images[0]
                    break
            if image_meta is not None:
                break
        time.sleep(poll_interval_s(time.monotonic() - poll_started))

    if image_meta is None:
        raise TimeoutError(f"ComfyUI job {prompt_id} did not produce an image within {poll_timeout_s}s")

    query = urllib.parse.urlencode(
        {
            "filename": image_meta["filename"],
            "subfolder": image_meta.get("subfolder", ""),
            "type": image_meta.get("type", "output"),
        }
    )
    with urllib.request.urlopen(f"{base}/view?{query}", timeout=60) as resp:
        raw_bytes = resp.read()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(raw_bytes)
    return {
        "status": "ok",
        "backend": "comfyui",
        "output_path": str(output_path),
        "seed": seed,
        "width": width,
        "height": height,
        "checkpoint": checkpoint,
    }


def generate_via_diffusers(
    prompt: str,
    negative_prompt: str,
    output_path: Path,
    width: int,
    height: int,
    steps: int,
    cfg: float,
    seed: int,
    model_id: str,
    revision: str | None = None,
    offload_rung: str | None = None,
    use_cache: bool = True,
) -> dict:
    """Generate one image via Diffusers, reusing a cached pipeline (P1).

    ``offload_rung`` (default ``"none"``, or ``LOCAL_DIFFUSERS_OFFLOAD``)
    picks the starting rung of the P6 ladder; on an OOM-classified
    failure (P11) the call retries at the next rung — ``none`` →
    ``model`` → ``sequential`` — with a fresh generator each attempt so
    a retry reproduces the same latents. A failed attempt's cache entry
    is evicted, never reused. Meta gains ``offload_rung`` and
    ``cache_hit``; every key the old call returned is unchanged.
    """
    import torch

    # L2: the revision is always pinned — a bare model_id never floats
    # on upstream `main`. Callers that resolved (model_id, revision)
    # together pass both; a lone model_id resolves the configured pin.
    if revision is None:
        _, revision = resolve_diffusers_model()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.float16 if device == "cuda" else torch.float32
    rung = (offload_rung or os.environ.get("LOCAL_DIFFUSERS_OFFLOAD", "none")).strip().lower()
    if rung not in OFFLOAD_RUNGS:
        raise ValueError(f"Unknown offload rung: {rung!r} (expected one of {OFFLOAD_RUNGS})")

    last_error: BaseException | None = None
    for attempt_rung in OFFLOAD_RUNGS[OFFLOAD_RUNGS.index(rung):]:
        try:
            if use_cache:
                pipe, cache_hit = get_cached_pipeline(model_id, revision, dtype, device, attempt_rung)
            else:
                pipe = _load_pipeline(model_id, revision, dtype, device, attempt_rung)
                cache_hit = False
            generator = torch.Generator(device=device).manual_seed(seed)
            result = pipe(
                prompt=prompt,
                negative_prompt=negative_prompt,
                width=width,
                height=height,
                num_inference_steps=steps,
                guidance_scale=cfg,
                generator=generator,
            )
            break
        except Exception as exc:  # noqa: BLE001 — classified below, then re-raised
            if classify_diffusers_error(exc) == "oom" and attempt_rung != OFFLOAD_RUNGS[-1]:
                _evict_pipeline(model_id, revision, dtype, device, attempt_rung)
                last_error = exc
                continue
            raise
    else:  # every rung OOMed
        raise last_error  # type: ignore[misc]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    result.images[0].save(output_path)
    # D4: record the resolved commit SHA when the snapshot folder name
    # carries it (the hub names snapshot folders by commit hash); the
    # requested revision stays in ``model_revision``.
    resolved_revision = _snapshot_folder_revision(
        diffusers_snapshot_dir(model_id, revision) or Path(revision), revision
    )
    return {
        "status": "ok",
        "backend": "diffusers",
        "device": device,
        "model_id": model_id,
        "model_revision": revision,
        "resolved_revision": resolved_revision,
        "weight_digest": diffusers_weight_digest(model_id, revision),
        "output_path": str(output_path),
        "seed": seed,
        "width": width,
        "height": height,
        "offload_rung": attempt_rung,
        "cache_hit": cache_hit,
    }


def generate_sheet_image(
    prompt: str,
    output_path: Path,
    backend: str = "auto",
    width: int = 1344,
    height: int = 768,
    steps: int = 24,
    cfg: float = 6.5,
    seed: int | None = None,
    chroma_key: bool = True,
    negative_prompt: str = DEFAULT_NEGATIVE,
) -> dict:
    final_seed = seed if seed is not None else random.randint(1, 2_147_483_647)
    final_prompt = f"{prompt.strip()} {CHROMA_SUFFIX}" if chroma_key else prompt.strip()

    comfy_url = os.environ.get("COMFYUI_URL", "http://127.0.0.1:8188")
    comfy_ckpt = os.environ.get("COMFYUI_CHECKPOINT", "sd_xl_base_1.0.safetensors")
    diffusers_model, diffusers_revision = resolve_diffusers_model()

    chosen = backend
    if chosen == "auto":
        try:
            _http_json(f"{comfy_url.rstrip('/')}/system_stats", timeout=2)
            chosen = "comfyui"
        except (urllib.error.URLError, TimeoutError, OSError):
            chosen = "diffusers"

    if chosen == "comfyui":
        return generate_via_comfyui(
            prompt=final_prompt,
            negative_prompt=negative_prompt,
            output_path=output_path,
            width=width,
            height=height,
            steps=steps,
            cfg=cfg,
            seed=final_seed,
            comfy_url=comfy_url,
            checkpoint=comfy_ckpt,
        )
    if chosen == "diffusers":
        return generate_via_diffusers(
            prompt=final_prompt,
            negative_prompt=negative_prompt,
            output_path=output_path,
            width=width,
            height=height,
            steps=steps,
            cfg=cfg,
            seed=final_seed,
            model_id=diffusers_model,
            revision=diffusers_revision,
        )
    raise ValueError(f"Unsupported backend: {chosen}")


def run_self_test() -> dict:
    wf = build_comfyui_workflow(
        prompt="test sprite sheet",
        negative_prompt=DEFAULT_NEGATIVE,
        width=1344,
        height=768,
        steps=20,
        cfg=6.5,
        seed=42,
        checkpoint="sd_xl_base_1.0.safetensors",
    )
    assert wf["3"]["inputs"]["seed"] == 42
    assert wf["5"]["inputs"]["width"] == 1344
    return {
        "status": "ok",
        "self_test": "passed",
        "backends": ["comfyui", "diffusers"],
        "env_vars": ["COMFYUI_URL", "COMFYUI_CHECKPOINT", "LOCAL_DIFFUSERS_MODEL", "LOCAL_DIFFUSERS_REVISION"],
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Offline ComfyUI/Diffusers image backend for godot4-asset-vault.")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--prompt", default="")
    parser.add_argument("--output", default="")
    parser.add_argument("--backend", choices=("auto", "comfyui", "diffusers"), default="auto")
    parser.add_argument("--width", type=int, default=1344)
    parser.add_argument("--height", type=int, default=768)
    parser.add_argument("--steps", type=int, default=24)
    parser.add_argument("--cfg", type=float, default=6.5)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--no-chroma-key", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.self_test:
        print(json.dumps(run_self_test(), indent=2))
        return 0
    if not args.prompt or not args.output:
        print("ERROR: --prompt and --output are required unless --self-test is set.", file=sys.stderr)
        return 2
    result = generate_sheet_image(
        prompt=args.prompt,
        output_path=Path(args.output),
        backend=args.backend,
        width=args.width,
        height=args.height,
        steps=args.steps,
        cfg=args.cfg,
        seed=args.seed,
        chroma_key=not args.no_chroma_key,
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
