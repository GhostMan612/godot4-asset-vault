# As Above, So Below. As Within, So Without.
# The Future Dictates the Past and the Past is Always Present.

from __future__ import annotations

import argparse
import hashlib
import json
import os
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
# ---------------------------------------------------------------------------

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


def classify_diffusers_error(exc: BaseException) -> str:
    """Classify a Diffusers load/generate failure (P11 — absent upstream).

    Diffusers has zero OutOfMemoryError handling anywhere on the load
    or generate path, so the vault classifies itself: ``"oom"`` (retry
    at the next offload rung), ``"install_incomplete"`` (run the P2
    install step), ``"config"`` (bad variant name etc.), ``"unknown"``.
    torch.OutOfMemoryError subclasses RuntimeError, so the check is by
    class name + message, not by importing torch.
    """
    name = type(exc).__name__
    msg = str(exc).lower()
    if name == "OutOfMemoryError" or "out of memory" in msg:
        return "oom"
    if isinstance(exc, ValueError):
        return "config"
    if isinstance(exc, (FileNotFoundError, EnvironmentError)):
        return "install_incomplete"
    if "not found" in msg or "no such file" in msg or "missing" in msg:
        return "install_incomplete"
    return "unknown"


def install_diffusers_model(model_id: str, revision: str | None = None) -> dict:
    """Explicitly install ``(model_id, revision)`` via snapshot_download (P2).

    Resume, integrity (etag/sha256, LFS sha256), and atomic publish
    come free from huggingface_hub; the vault adds only the install
    status + its own weight-digest verification over the exact weight
    set the load will use. A snapshot already on disk with a digest is
    reported ``already_installed`` without any network. Returns a
    status dict; never raises for a missing snapshot — callers check
    ``status``.
    """
    if revision is None:
        _, revision = resolve_diffusers_model()
    snap = diffusers_snapshot_dir(model_id, revision)
    if snap is not None:
        digest = compute_weight_digest(snap)
        if digest is not None:
            return {
                "status": "already_installed",
                "model_id": model_id,
                "revision": revision,
                "snapshot_dir": str(snap),
                "weight_digest": digest,
            }
    from huggingface_hub import snapshot_download

    path = snapshot_download(repo_id=model_id, revision=revision)
    snap = Path(path)
    digest = compute_weight_digest(snap)
    if digest is None:
        return {
            "status": "incomplete",
            "model_id": model_id,
            "revision": revision,
            "snapshot_dir": str(snap),
            "weight_digest": WEIGHT_DIGEST_UNAVAILABLE,
        }
    return {
        "status": "installed",
        "model_id": model_id,
        "revision": revision,
        "snapshot_dir": str(snap),
        "weight_digest": digest,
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
    return {
        "status": "ok",
        "backend": "diffusers",
        "device": device,
        "model_id": model_id,
        "model_revision": revision,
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
