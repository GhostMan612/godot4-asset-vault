# As Above, So Below. As Within, So Without.
# The Future Dictates the Past and the Past is Always Present.

"""Shared small helpers for the forge (m8/P43).

Before this module the same helpers were defined two or three times
across ``studio_service/`` and ``tools/`` — and they had already
drifted (the two theme-pack normal maps used different strengths AND
different height sources for the same logical asset). Each helper
here is defined once; every former copy now imports it.

Deliberate non-unifications, recorded so nobody "fixes" them later:

- Theme normal maps use ONE function and ONE strength,
  ``NORMAL_MAP_STRENGTH`` (the m8 drift: 1.6/RGB-average in
  ``build_theme_packs`` vs 2/L-channel in ``pack_cc0_themes`` for the
  same ``floor_atlas_n.png``). The canonical form is the L-channel
  one — it matches the Sobel pair's luminance definition and the
  committed floor maps already used it, so only the five
  ``wall_atlas_n.png`` files change.
- The Sobel normal maps (``sobel_normal_and_spec``) keep a per-pack
  ``strength`` parameter (2.4 Sovereign Nodes, 2.2 TacPlan 8-dir):
  those are two different games with different spec curves, i.e. an
  artistic parameter, not drift. What IS shared is the kernel,
  normalization, and alpha handling — previously copy-pasted.
- ``slugify`` keeps per-caller ``fallback``/``max_len`` parameters so
  each call site behaves exactly as its old copy did.

Heavy dependencies (NumPy, Pillow, ``studio_service.loudness``) are
imported lazily inside the functions that need them, never at module
top level: the module itself is stdlib-only, so a stdlib+Pillow
consumer such as ``tools/bootstrap_vault.py`` — run by CI with only
Pillow installed — can import it. ``write_wav_mono`` additionally
falls back to a pure-Python raw path when NumPy is absent; the
fallback is byte-identical to the NumPy path (same clip, same seeded
TPDF dither, same little-endian int16) and is covered by a test that
compares the two on random data.
"""

from __future__ import annotations

import json
import math
import os
import re
import struct
import urllib.request
import wave
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    # Annotation-only: Pillow is imported lazily inside the functions
    # that need it, so this module stays importable without it.
    from PIL import Image


# ---------------------------------------------------------------------------
# Slugs
# ---------------------------------------------------------------------------

def slugify(text: str, *, fallback: str = "asset", max_len: int | None = None) -> str:
    """One slugifier for the whole forge.

    Lowercase, non-alphanumerics/underscores become ``_``, edge
    underscores stripped; empty input yields ``fallback``. Callers
    that had their own copy pass its fallback (``"android_app"``,
    ``"audio"``) and truncation (audio prefixes cap at 32 chars).
    """
    slug = re.sub(r"[^a-z0-9_]+", "_", str(text).lower()).strip("_")
    if max_len is not None:
        slug = slug[:max_len]
    return slug or fallback


# ---------------------------------------------------------------------------
# Chroma key (moved verbatim from tools/pack_defect_anim_sheets.py)
# ---------------------------------------------------------------------------

def chroma_key_and_despill(img: Image.Image) -> Image.Image:
    """Magenta-background removal with fringe despill.

    Pixels strongly magenta (min(R, B) - G > 70, R/B > 130, G < 140)
    become transparent; a fringe band (score > 20) fades out and has
    its R/B channels clamped toward green to kill the magenta halo.
    """
    import numpy as np
    from PIL import Image

    rgba = np.array(img.convert("RGBA"), dtype=np.float32)
    r, g, b = rgba[:, :, 0], rgba[:, :, 1], rgba[:, :, 2]

    magenta_score = np.minimum(r, b) - g
    is_bg = (magenta_score > 70.0) & (r > 130.0) & (b > 130.0) & (g < 140.0)
    is_fringe = (~is_bg) & (magenta_score > 20.0) & (r > 100.0) & (b > 100.0)

    alpha = np.where(is_bg, 0.0, 255.0)
    alpha = np.where(is_fringe, np.clip(255.0 - (magenta_score - 20.0) * 4.5, 0.0, 255.0), alpha)

    despill_cap = np.maximum(g, np.minimum(r, b) * 0.55)
    r = np.where(is_fringe, np.minimum(r, despill_cap), r)
    b = np.where(is_fringe, np.minimum(b, despill_cap), b)

    out = np.stack([r, g, b, alpha], axis=-1)
    out[alpha == 0.0, :3] = 0.0
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), mode="RGBA")


# ---------------------------------------------------------------------------
# Normal maps
# ---------------------------------------------------------------------------

# The one theme normal-map strength (m8): the two theme packers used
# 1.6 (RGB average) and 2 (L channel) for the same logical asset.
NORMAL_MAP_STRENGTH = 2.0


def normal_map_from_albedo(img: Image.Image) -> Image.Image:
    """Central-difference normal map from an albedo image.

    Height is the L-channel luminance; the gradient is the central
    difference of the neighbouring pixels, scaled by
    ``NORMAL_MAP_STRENGTH`` and offset to 128 (flat = 128, 128, 255).
    Byte-identical to the old ``pack_cc0_themes.normal_from_albedo``.
    """
    from PIL import Image

    gray = img.convert("L")
    w, h = gray.size
    src = gray.load()
    out = Image.new("RGBA", (w, h), (128, 128, 255, 255))
    dst = out.load()
    for y in range(h):
        for x in range(w):
            left = src[max(0, x - 1), y]
            r = src[min(w - 1, x + 1), y]
            u = src[x, max(0, y - 1)]
            d = src[x, min(h - 1, y + 1)]
            nx = max(0, min(255, int(128 + (left - r) * NORMAL_MAP_STRENGTH)))
            ny = max(0, min(255, int(128 + (u - d) * NORMAL_MAP_STRENGTH)))
            dst[x, y] = (nx, ny, 255, 255)
    return out


def sobel_normal_and_spec(
    rgba_img: Image.Image,
    *,
    strength: float,
    spec_power: float,
    spec_gain: float,
    roughness: bool = False,
) -> tuple[Image.Image, Image.Image]:
    """Sobel normal map + specular (or roughness) map from an RGBA sheet.

    Luminance is the 601 luma (0.299/0.587/0.114) times alpha; the
    gradient is the 3x3 Sobel operator, normalized per-pixel (flat =
    128, 128, 255 after the 0.5+0.5 mapping); near-transparent pixels
    get a flat normal. The second map is ``clip(lum**spec_power *
    spec_gain)`` — or its inverse when ``roughness`` is set (Godot
    roughness white = rough, so bright specular means dark roughness).
    Byte-identical to the old per-pack copies at their own parameters:
    Sovereign Nodes (strength 2.4, 1.35, 1.4) and TacPlan 8-dir
    (strength 2.2, 1.3, 1.45, roughness).
    """
    import numpy as np
    from PIL import Image

    arr = np.array(rgba_img, dtype=np.float32) / 255.0
    alpha = arr[:, :, 3]
    lum = (0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]) * alpha

    pad = np.pad(lum, 1, mode="edge")
    gx = (
        (pad[:-2, 2:] + 2.0 * pad[1:-1, 2:] + pad[2:, 2:])
        - (pad[:-2, :-2] + 2.0 * pad[1:-1, :-2] + pad[2:, :-2])
    )
    gy = (
        (pad[2:, :-2] + 2.0 * pad[2:, 1:-1] + pad[2:, 2:])
        - (pad[:-2, :-2] + 2.0 * pad[:-2, 1:-1] + pad[:-2, 2:])
    )

    nx = -gx * strength
    ny = -gy * strength
    nz = np.ones_like(lum)
    norm = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
    nx = (nx / norm) * 0.5 + 0.5
    ny = (ny / norm) * 0.5 + 0.5
    nz = (nz / norm) * 0.5 + 0.5

    normal_rgb = np.stack([nx, ny, nz], axis=-1)
    normal_rgb[alpha < 0.05] = np.array([0.5, 0.5, 1.0], dtype=np.float32)
    normal_img = Image.fromarray(np.clip(normal_rgb * 255.0, 0, 255).astype(np.uint8), mode="RGB")

    spec = np.clip((lum ** spec_power) * spec_gain, 0.0, 1.0)
    spec[alpha < 0.05] = 0.0
    if roughness:
        second = 1.0 - spec
        second[alpha < 0.05] = 1.0
    else:
        second = spec
    second_rgb = np.stack([second, second, second], axis=-1)
    second_img = Image.fromarray(np.clip(second_rgb * 255.0, 0, 255).astype(np.uint8), mode="RGB")

    return normal_img, second_img


# ---------------------------------------------------------------------------
# HTTP JSON (one stdlib POST/GET helper)
# ---------------------------------------------------------------------------

# R22 (m17): caps for bounded outbound HTTP reads. Image payloads (CC0
# downloads, image-API responses, which carry base64 image data) get 64 MiB;
# plain JSON API responses get 10 MiB. Anything over the cap is refused
# with an error — never silently truncated.
MAX_JSON_RESPONSE_BYTES = 10 * 1024 * 1024
MAX_IMAGE_RESPONSE_BYTES = 64 * 1024 * 1024


class ResponseTooLargeError(ValueError):
    """An HTTP response exceeded the bounded-read cap (R22)."""


def read_bounded(resp, max_bytes: int) -> bytes:
    """Read an HTTP response with a hard size cap.

    A ``Content-Length`` over ``max_bytes`` is refused before any body byte
    is read. Otherwise a single ``resp.read(max_bytes + 1)`` bounds the
    allocation to ``max_bytes + 1`` bytes even when the server streams
    without (or lying about) ``Content-Length``; a body over the cap
    raises :class:`ResponseTooLargeError` instead of being truncated.
    """
    headers = getattr(resp, "headers", None)
    length = None
    if headers is not None:
        raw = headers.get("Content-Length")
        if raw is not None:
            try:
                length = int(str(raw).strip())
            except ValueError:
                length = None  # malformed header: fall through to bounded read
    if length is not None and length > max_bytes:
        raise ResponseTooLargeError(
            f"HTTP response Content-Length {length} exceeds cap of {max_bytes} bytes"
        )
    data = resp.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ResponseTooLargeError(
            f"HTTP response exceeds cap of {max_bytes} bytes"
        )
    return data


def http_json(url: str, payload: dict | None = None, timeout: int = 60,
              max_bytes: int = MAX_JSON_RESPONSE_BYTES) -> dict:
    """POST ``payload`` as JSON (GET when ``payload`` is None) and parse
    the JSON response. Always sends ``Content-Type: application/json``
    and ``Accept: application/json`` with a payload. The response body is
    bounded by ``max_bytes`` (R22); over-cap responses raise
    :class:`ResponseTooLargeError`."""
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"}
    if data is not None:
        headers["Accept"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(read_bounded(resp, max_bytes).decode("utf-8"))


# ---------------------------------------------------------------------------
# dB / linear helpers
# ---------------------------------------------------------------------------

def db_to_linear(db: float) -> float:
    return 10.0 ** (db / 20.0)


def linear_to_db(value: float) -> float:
    return 20.0 * math.log10(max(value, 1e-9))


# ---------------------------------------------------------------------------
# TPDF dither (T1)
# ---------------------------------------------------------------------------
# Pack 7 §7.3 prescribes TPDF dither when quantizing to 16-bit WAV.
# The noise must be deterministic (the forge promises identical bytes
# for identical inputs) and identical between the NumPy path and the
# pure-Python fallback, so both generators are the same function: the
# splitmix64 finalizer applied to (seed + index). The NumPy form uses
# uint64 arithmetic — which wraps mod 2**64, exactly like the masked
# pure-Python form — and the uint64->float64 conversion is correctly
# rounded in both, so the two streams agree bit-for-bit. Two
# consecutive outputs per sample (``2i``, ``2i+1``) give the two
# independent uniforms whose sum minus 1 is triangular on (-1, 1)
# with variance 1/6 LSB**2.

_TPDF_SEED = 0x243F6A8885A308D3  # fixed; identical input -> identical bytes
_TPDF_GAMMA = 0x9E3779B97F4A7C15
_TPDF_MIX1 = 0xBF58476D1CE4E5B9
_TPDF_MIX2 = 0x94D049BB133111EB
_MASK64 = (1 << 64) - 1
_INV_2_64 = 1.0 / 18446744073709551616.0  # 2**-64, exact
_TPDF_CHUNK = 1 << 20  # bound transient uint64 temporaries on long files


def _splitmix64(x: int) -> int:
    """Splitmix64 finalizer (pure Python, masked to 64 bits)."""
    x = (x + _TPDF_GAMMA) & _MASK64
    x = ((x ^ (x >> 30)) * _TPDF_MIX1) & _MASK64
    x = ((x ^ (x >> 27)) * _TPDF_MIX2) & _MASK64
    return (x ^ (x >> 31)) & _MASK64


def _tpdf_noise(n: int, start: int = 0) -> list[float]:
    """TPDF dither noise in LSB units, deterministic per sample index.

    ``u1 = mix(seed + 2*(start+i))``, ``u2 = mix(seed + 2*(start+i) + 1)``;
    the returned value is ``u1 + u2 - 1``. Identical values to
    :func:`_tpdf_noise_np`.
    """
    out = []
    for i in range(n):
        base = (_TPDF_SEED + 2 * (start + i)) & _MASK64
        u1 = _splitmix64(base) * _INV_2_64
        u2 = _splitmix64((base + 1) & _MASK64) * _INV_2_64
        out.append(u1 + u2 - 1.0)
    return out


def _tpdf_noise_np(n: int, start: int = 0):
    """NumPy form of :func:`_tpdf_noise` — same values, vectorized."""
    import numpy as np

    idx = np.arange(2 * n, dtype=np.uint64)
    x = np.uint64(_TPDF_SEED) + np.uint64(2 * start) + idx
    x = x + np.uint64(_TPDF_GAMMA)
    x = (x ^ (x >> np.uint64(30))) * np.uint64(_TPDF_MIX1)
    x = (x ^ (x >> np.uint64(27))) * np.uint64(_TPDF_MIX2)
    x = x ^ (x >> np.uint64(31))
    u = x.astype(np.float64) * _INV_2_64
    return u[0::2] + u[1::2] - 1.0


def _quantize_16bit_np(values):
    """Dithered 16-bit quantization of float samples in [-1, 1] (T1).

    ``values`` may be any shape; the noise stream is indexed over the
    flattened (C-order) samples, so a stereo source is dithered per
    interleaved sample. Returns a little-endian int16 array of the
    same shape. Chunked so long files do not hold several ``2*n``
    uint64 temporaries at once.
    """
    import numpy as np

    arr = np.asarray(values, dtype=np.float64)
    flat = np.clip(arr, -1.0, 1.0).reshape(-1) * 32767.0
    out = np.empty(flat.shape, dtype="<i2")
    for lo in range(0, flat.size, _TPDF_CHUNK):
        hi = min(lo + _TPDF_CHUNK, flat.size)
        noise = _tpdf_noise_np(hi - lo, start=lo)
        q = np.floor(flat[lo:hi] + noise + 0.5)
        out[lo:hi] = np.clip(q, -32768, 32767).astype("<i2")
    return out.reshape(arr.shape)


# ---------------------------------------------------------------------------
# WAV writing (mono)
# ---------------------------------------------------------------------------

def _wav_frames_pure_python(samples) -> tuple[bytes, int]:
    """Raw 16-bit PCM frames without NumPy (stdlib-only fallback).

    Byte-identical to the NumPy path: clip to [-1, 1], add the same
    seeded TPDF dither (T1), quantize with floor(v + 0.5),
    little-endian int16. Accepts a flat sequence (mono) or a sequence
    of per-frame channel tuples (interleaved). Only used when NumPy
    is absent — e.g. the bootstrap CI job, which installs Pillow but
    not NumPy.
    """
    if samples and isinstance(samples[0], (list, tuple)):
        channels = len(samples[0])
        flat = [v for frame in samples for v in frame]
    else:
        channels = 1
        flat = list(samples)
    noise = _tpdf_noise(len(flat))
    frames = bytearray()
    for i, v in enumerate(flat):
        clamped = max(-1.0, min(1.0, float(v)))
        q = math.floor(clamped * 32767.0 + noise[i] + 0.5)
        q = max(-32768, min(32767, q))
        frames.extend(struct.pack("<h", q))
    return bytes(frames), channels


def write_wav_mono(
    path: Path,
    samples,
    sample_rate: int = 44100,
    target_lufs: float | None = None,
) -> None:
    """Write 16-bit PCM WAV (mono-first).

    With ``target_lufs=None`` the samples are clipped to [-1, 1] and
    quantized with seeded TPDF dither (T1; the old
    ``pack_audio_assets``/``audio_studio_tools`` behaviour was
    undithered rounding); channel count is preserved, so a stereo
    source stays stereo (``master_audio`` passes sources through
    unchanged). With a target, the samples are first normalized to
    it with the shared BS.1770 normalizer (the old
    ``android_apk_bundle.write_wav_mono`` behaviour, peak under
    -1 dBFS) — the LUFS path is mono-only and rejects other shapes.
    The LUFS path previously truncated toward zero; it now dithers
    like the raw path. ``samples`` may be a list or a NumPy array.
    The raw path uses NumPy when available and the pure-Python
    fallback above when it is not; the bytes are identical either way.
    The dither is seeded (fixed seed per call), so identical inputs
    still produce identical bytes.

    R20: the write is atomic — frames go to ``<stem>.tmp<suffix>`` in
    the same directory and are moved into place with ``os.replace``
    only after the WAV is fully written, so a kill/timeout mid-write
    leaves no partial file at the target path and a previous file at
    that path stays intact. A failed write unlinks the temp file.
    """
    if target_lufs is not None:
        import numpy as np
        from studio_service.loudness import apply_k_weighted_lufs_norm

        arr = np.asarray(samples, dtype=np.float64)
        if arr.ndim != 1:
            raise ValueError(f"LUFS normalization is mono-only; got shape {arr.shape}")
        mastered = apply_k_weighted_lufs_norm(arr, sample_rate, target_lufs=target_lufs)
        frames = _quantize_16bit_np(mastered).tobytes()
        channels = 1
    else:
        try:
            import numpy as np

            arr = np.asarray(samples, dtype=np.float64)
            pcm = _quantize_16bit_np(arr)
            channels = 1 if pcm.ndim == 1 else pcm.shape[1]
            frames = pcm.tobytes()
        except ImportError:
            # stdlib-only environment (the bootstrap CI job installs
            # Pillow but not NumPy): same bytes, pure Python.
            frames, channels = _wav_frames_pure_python(samples)
    path = Path(path)
    tmp_path = path.with_suffix(".tmp" + path.suffix)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with wave.open(str(tmp_path), "wb") as wf:
            wf.setnchannels(channels)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(frames)
        os.replace(tmp_path, path)
    except BaseException:
        # Best-effort temp cleanup; the target path is never touched
        # on failure, so a previous file there stays intact.
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


# ---------------------------------------------------------------------------
# SpriteFrames .tres fragments (Godot 4)
# ---------------------------------------------------------------------------

def atlas_texture_subresource(sub_id: str, region: tuple[int, int, int, int], atlas_id: str = "1_sheet") -> str:
    """One ``[sub_resource type="AtlasTexture"]`` block (no trailing
    newline — callers join blocks their own way)."""
    x, y, w, h = region
    return (
        f'[sub_resource type="AtlasTexture" id="{sub_id}"]\n'
        f'atlas = ExtResource("{atlas_id}")\n'
        f"region = Rect2({x}, {y}, {w}, {h})"
    )


def sprite_frame_item(sub_id: str) -> str:
    """One SpriteFrames animation frame item."""
    return '{\n"duration": 1.0,\n"texture": SubResource("' + sub_id + '")\n}'


def sprite_frames_tres(
    texture_res_path: str,
    anims: list[tuple[str, list[tuple[int, int]], float, bool]],
    *,
    atlas_id: str = "1_sheet",
    cell: int = 64,
) -> str:
    """Render a Godot 4 SpriteFrames .tres for a grid atlas.

    ``anims`` is ``(name, [(col, row), ...], speed, loop)`` per
    animation; cells are ``cell``x``cell`` px. Sub-resources are
    keyed by grid coordinate (``AtlasTexture_{col}_{row}``) and
    de-duplicated across animations. This is the old
    ``bootstrap_vault.write_sprite_frames`` text builder, minus the
    file write (callers write the returned text where they need it).
    """
    sub_blocks: list[str] = []
    coord_to_id: dict[tuple[int, int], str] = {}
    for _, frames, _, _ in anims:
        for cx, cy in frames:
            if (cx, cy) not in coord_to_id:
                sid = f"AtlasTexture_{cx}_{cy}"
                coord_to_id[(cx, cy)] = sid
                sub_blocks.append(
                    atlas_texture_subresource(sid, (cx * cell, cy * cell, cell, cell), atlas_id) + "\n"
                )

    anim_blocks: list[str] = []
    for anim_name, frames, speed, loop in anims:
        frame_items = ", ".join(sprite_frame_item(coord_to_id[c]) for c in frames)
        loop_str = "true" if loop else "false"
        anim_blocks.append(
            "{\n"
            f'"frames": [{frame_items}],\n'
            f'"loop": {loop_str},\n'
            f'"name": &"{anim_name}",\n'
            f'"speed": {speed:.1f}\n'
            "}"
        )

    load_steps = 1 + len(sub_blocks) + 1
    return (
        f'[gd_resource type="SpriteFrames" load_steps={load_steps} format=3]\n\n'
        f'[ext_resource type="Texture2D" path="{texture_res_path}" id="{atlas_id}"]\n\n'
        + "\n".join(sub_blocks)
        + "\n[resource]\nanimations = ["
        + ", ".join(anim_blocks)
        + "]\n"
    )
