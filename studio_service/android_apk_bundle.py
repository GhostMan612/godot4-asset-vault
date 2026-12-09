# As Above, So Below. As Within, So Without.
# The Future Dictates the Past and the Past is Always Present.

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import io
import json
import math
from pathlib import Path
import re
import sys
import tempfile
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
import numpy as np
from PIL import Image, ImageDraw

# W3: _CODE_ROOT is the checkout/bundle dir (sys.path + code lookups);
# ROOT additionally honours VAULT_ROOT, so default outputs can live
# outside the bundle dir under a frozen build.
_CODE_ROOT = Path(__file__).resolve().parent.parent
if str(_CODE_ROOT) not in sys.path:
    sys.path.insert(0, str(_CODE_ROOT))

from studio_service.foundry_config import FoundryConfig
from studio_service.llm_json_schemas import PALETTE_SCHEMA, SCHEMA_NAMES
from studio_service.image_utils import slugify, write_wav_mono
from studio_service.path_sandbox import (
    clamp_bgm_duration,
    clamp_dimension,
    resolve_default_output_dir,
    resolve_vault_root,
    sandboxed_path,
)
from studio_service.tcs_audio_bridge import request_tcs_audio

ROOT = resolve_vault_root(_CODE_ROOT)

BUNDLES_DIR = resolve_default_output_dir(ROOT)

MIPMAP_SIZES = {
    "mipmap-mdpi": 48,
    "mipmap-hdpi": 72,
    "mipmap-xhdpi": 96,
    "mipmap-xxhdpi": 144,
    "mipmap-xxxhdpi": 192,
}

# Play Store short-description maximum (m19/P45): the tagline — the
# default from the brief and any LLM-provided one — is clamped to
# this, never to the old 72.
TAGLINE_MAX_CHARS = 80

# R8 (audit M5): PNG saves use zlib level 3 instead of Pillow's
# default 6. Measured on the audit's 1080x1920 gradient+grain image:
# 6.5x faster encode (2.61 s -> 0.40 s) for +4.4% bytes. The level only
# changes the DEFLATE effort, never the decoded pixels, so output stays
# pixel-identical. One constant for both modules; image_forge imports it.
PNG_COMPRESS_LEVEL = 3

PLAY_STORE_SPECS = {
    "play_store/app_icon_512.png": (512, 512, "RGBA"),
    "play_store/feature_graphic_1024x500.png": (1024, 500, "RGB"),
    "play_store/screenshots/phone_01_title.png": (1080, 1920, "RGB"),
    "play_store/screenshots/phone_02_menu.png": (1080, 1920, "RGB"),
    "play_store/screenshots/tablet7_01_title.png": (1200, 1920, "RGB"),
    "play_store/screenshots/tablet10_01_title.png": (1600, 2560, "RGB"),
}

ADAPTIVE_ICON_XML = """<?xml version="1.0" encoding="utf-8"?>
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@mipmap/ic_launcher_background" />
    <foreground android:drawable="@mipmap/ic_launcher_foreground" />
    <monochrome android:drawable="@mipmap/ic_launcher_monochrome" />
</adaptive-icon>
"""


def is_valid_hex_color(value) -> bool:
    """Shared hex validation (M27): a 6-digit hex color, with or
    without a leading ``#``. Non-strings and bad digits are invalid."""
    if not isinstance(value, str):
        return False
    cleaned = value.strip().lstrip("#")
    if len(cleaned) != 6:
        return False
    try:
        int(cleaned, 16)
    except ValueError:
        return False
    return True


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    """Parse a hex color to 0-255 RGB (M27). Anything invalid — wrong
    length, bad digits, non-string (all possible from LLM output) —
    falls back to the default dark slate instead of raising."""
    if not is_valid_hex_color(hex_color):
        return (28, 34, 48)
    cleaned = str(hex_color).strip().lstrip("#")
    return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))


def _safe_int(value, default: int, lo: int, hi: int) -> int:
    """Parse an LLM-supplied dimension/frame count (M26).

    Accepts ints, int-like strings (``"1080"``), and float strings
    (``"1080.0"``); anything else (``"1080x1920"``, ``"1080px"``,
    ``None``, a list) falls back to ``default`` instead of raising.
    The result is clamped to ``[lo, hi]``.
    """
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        try:
            parsed = int(float(str(value).strip()))
        except (TypeError, ValueError):
            return default
    return min(hi, max(lo, parsed))


def _ollama_chat(
    cfg: FoundryConfig,
    system_prompt: str,
    user_prompt: str,
    timeout: int = 60,
    json_mode: bool = False,
    json_schema: dict | None = None,
    schema_name: str | None = None,
) -> str | None:
    """One Ollama chat-completions call. ``json_mode`` requests a JSON
    object response (OpenAI-compatible ``response_format``) — callers
    that need structured output must set it and parse with
    :func:`_parse_llm_json_object`; never regex-scrape JSON out of
    free text (M28). When ``json_schema`` is supplied (L1), the schema
    is enforced at the sampler via ``response_format: {"type":
    "json_schema", "json_schema": {"name": ..., "strict": true,
    "schema": {...}, "additionalProperties": false}}`` instead of the
    bare ``{"type": "json_object"}`` — the model physically cannot
    emit a wrong key, a wrong type, or a missing required field. A
    ``json_schema`` without ``json_mode`` still enables the schema
    form (the schema implies JSON output). Sampling/runtime knobs come
    from the config's ``options`` block (M29) — seed/num_ctx/
    num_predict/temperature/top_p — so plans are
    reproducible and bounded; the top-level ``temperature`` is kept
    for OpenAI-compatible servers that ignore Ollama's ``options``
    block. ``keep_alive`` is a TOP-LEVEL field, not an ``options``
    member (REA pass 2 §2.5: Ollama only reads it top-level — inside
    ``options`` it is warned-and-skipped, a silent no-op); it rides
    top-level here as Ollama's extension to the OpenAI-compatible
    ``/v1/chat/completions`` endpoint.
    """
    payload: dict = {
        "model": cfg.ollama_model,
        "temperature": cfg.ollama_temperature,
        "keep_alive": cfg.ollama_keep_alive,
        "options": {
            "seed": cfg.ollama_seed,
            "num_ctx": cfg.ollama_num_ctx,
            "num_predict": cfg.ollama_num_predict,
            "temperature": cfg.ollama_temperature,
            "top_p": cfg.ollama_top_p,
        },
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    if json_schema is not None:
        payload["response_format"] = {
            "type": "json_schema",
            "json_schema": {
                "name": schema_name or "llm_json",
                "strict": True,
                "schema": json_schema,
                "additionalProperties": False,
            },
        }
    elif json_mode:
        payload["response_format"] = {"type": "json_object"}
    try:
        req = urllib.request.Request(
            f"{cfg.ollama_url.rstrip('/')}/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return str(data["choices"][0]["message"]["content"])
    except (urllib.error.URLError, TimeoutError, KeyError, IndexError, json.JSONDecodeError, OSError):
        return None


def _parse_llm_json_object(content: str) -> dict | None:
    """Strictly parse one JSON object from LLM output (M28).

    Accepts plain JSON, a fenced `````json`` block, or JSON with
    leading/trailing prose (first ``{`` to last ``}``). Returns None on
    anything else — two JSON objects, truncated output, YAML-ish text —
    so the caller falls back to the deterministic plan AND records the
    failure loudly instead of silently merging garbage. Never use a
    greedy ``\\{.*\\}`` regex: it merges two objects into one invalid
    blob and hides the failure.
    """
    if not content or not isinstance(content, str):
        return None
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text, count=1)
        text = re.sub(r"\s*```$", "", text, count=1).strip()
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        parsed = json.loads(text[start : end + 1])
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def _truncate_brief(brief: str, cfg: FoundryConfig) -> str:
    """Truncate a brief to the LLM prompt budget (M29).

    The 4K context budget (num_ctx 4096) leaves ~3.5K tokens for the
    prompt once output is reserved; 8000 chars is a conservative
    fit. Overlong briefs are cut, never sent whole — an overflowing
    prompt fails silently into fallback with no diagnostic.
    """
    limit = max(256, cfg.ollama_max_brief_chars)
    return brief if len(brief) <= limit else brief[:limit]


def expand_brief_via_local_llm(app_name: str, genre: str, brief: str, cfg: FoundryConfig | None = None) -> dict:
    c = cfg or FoundryConfig()
    default_palette = {
        "primary": "#141824",
        "secondary": "#26324A",
        "accent": "#E6A23C",
        "highlight": "#4FD1C5",
        "mood": genre or "dark tactical",
        # m19/P45: the Play Store short description allows 80 chars;
        # the old 72-char cut threw away 8 legal characters.
        "tagline": brief[:TAGLINE_MAX_CHARS] if brief else f"{app_name} — Android Edition",
        "source": "default",
    }
    content = _ollama_chat(
        c,
        "Return strict JSON with keys primary, secondary, accent, highlight (6-digit hex colors), mood, and tagline (max 60 chars).",
        f"App: {app_name}. Genre: {genre}. Brief: {_truncate_brief(brief, c)}",
        json_mode=True,
        # L1: the palette schema is enforced at the sampler; the M28
        # strict parse + M27 hex validation below stay as the second gate.
        json_schema=PALETTE_SCHEMA,
        schema_name=SCHEMA_NAMES["palette"],
    )
    if content:
        parsed = _parse_llm_json_object(content)
        if parsed is not None:
            for key in ("primary", "secondary", "accent", "highlight", "mood", "tagline"):
                if isinstance(parsed.get(key), str) and parsed[key].strip():
                    # Hex keys go through the shared validator (M27):
                    # an LLM-invented "#GGGGGG" keeps the default color
                    # instead of poisoning the palette.
                    if key in ("primary", "secondary", "accent", "highlight"):
                        if is_valid_hex_color(parsed[key]):
                            default_palette[key] = parsed[key].strip()
                    else:
                        default_palette[key] = parsed[key].strip()
            default_palette["source"] = f"ollama:{c.ollama_model}@{c.ollama_url}"
        else:
            # Loud failure: the palette stays deterministic, but the
            # manifest records that the LLM output was unusable (M28).
            default_palette["source"] = f"ollama:{c.ollama_model}@{c.ollama_url}:json_parse_failed"
    # m19/P45: the LLM is asked for max 60 chars but can return more;
    # clamp its tagline to the Play 80-char max like the default.
    default_palette["tagline"] = default_palette["tagline"][:TAGLINE_MAX_CHARS]
    return default_palette


def _sanitize_svg(svg_text: str) -> str | None:
    """Strip an LLM-supplied SVG down to safe static geometry (m26/P45).

    The emblem prompt asks for a plain geometric mark, but the model
    can emit anything — ``<script>``, ``<foreignObject>``,
    ``onload``/``onclick`` handlers, external ``<image href>`` loads,
    ``<iframe>``/``<object>`` embeds. The file is written to disk and
    may later be opened in a browser or editor, so it is parsed and
    rebuilt from an allowlist before anything is written: only static
    shape/gradient elements survive, only presentation attributes
    survive, event-handler attributes (``on*``) are dropped, and
    ``href``/``xlink:href`` survive only as same-document fragment
    references (``#id``). Returns the sanitized SVG text, or ``None``
    when the input is unparseable or its root is not ``<svg>`` — the
    caller then falls back to the procedural emblem without writing.
    """
    try:
        root = ET.fromstring(svg_text)
    except ET.ParseError:
        return None
    if root.tag.split("}")[-1].lower() != "svg":
        return None
    # All compared lowercased (SVG element names are case-sensitive in
    # XML but the allowlist is matched case-insensitively for safety).
    allowed_elements = {
        "svg", "g", "defs", "title", "desc", "path", "rect", "circle",
        "ellipse", "line", "polyline", "polygon", "lineargradient",
        "radialgradient", "stop", "use", "clippath", "mask", "pattern",
    }
    allowed_attrs = {
        "id", "class", "viewBox", "width", "height", "xmlns",
        "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry",
        "d", "points", "fill", "fill-opacity", "fill-rule", "stroke",
        "stroke-width", "stroke-opacity", "stroke-linecap",
        "stroke-linejoin", "stroke-dasharray", "opacity", "transform",
        "gradientUnits", "gradientTransform", "offset", "stop-color",
        "stop-opacity", "spreadMethod", "clip-path", "mask",
        "patternUnits", "patternTransform", "preserveAspectRatio",
    }
    for elem in root.iter():
        for attr in list(elem.attrib):
            name = attr.split("}")[-1]
            if name.lower().startswith("on"):
                del elem.attrib[attr]
            elif name == "href":
                if not elem.attrib[attr].startswith("#"):
                    del elem.attrib[attr]
            elif name not in allowed_attrs:
                del elem.attrib[attr]
    # Prune disallowed elements recursively (removing while iterating
    # is unsafe, so recurse over a snapshot of each element's children).
    def _prune(elem: ET.Element) -> None:
        for child in list(elem):
            if child.tag.split("}")[-1].lower() not in allowed_elements:
                elem.remove(child)
            else:
                _prune(child)

    _prune(root)
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    return ET.tostring(root, encoding="unicode")


def generate_svg_emblem_via_ollama(
    app_name: str,
    genre: str,
    palette: dict,
    size: int,
    svg_out_path: Path,
    cfg: FoundryConfig | None = None,
) -> tuple[Image.Image | None, str]:
    c = cfg or FoundryConfig()
    content = _ollama_chat(
        c,
        (
            "Output ONLY a single valid standalone SVG element (<svg xmlns=\"http://www.w3.org/2000/svg\" "
            "viewBox=\"0 0 512 512\">...</svg>) with transparent background, bold centered geometric app emblem "
            "inside the central 320x320 safe zone, no text elements, no external links."
        ),
        f"App: {app_name}. Genre: {genre}. Accent: {palette['accent']}. Highlight: {palette['highlight']}.",
        timeout=60,
    )
    if not content:
        return None, "procedural"
    match = re.search(r"<svg\b[^>]*>.*?</svg>", content, flags=re.DOTALL | re.IGNORECASE)
    if not match:
        return None, "procedural"
    # m26/P45: never write LLM-supplied markup verbatim — sanitize to
    # static geometry first; unparseable or non-<svg> input falls back
    # to the procedural emblem without writing anything.
    svg_text = _sanitize_svg(match.group(0))
    if svg_text is None:
        return None, "procedural"
    svg_out_path.parent.mkdir(parents=True, exist_ok=True)
    svg_out_path.write_text(svg_text, encoding="utf-8")

    try:
        import cairosvg

        png_bytes = cairosvg.svg2png(bytestring=svg_text.encode("utf-8"), output_width=size, output_height=size)
        img = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
        return img, f"ollama_svg:{c.ollama_model}"
    except Exception:
        return None, "procedural_svg_saved"


# R14 (audit M9): rows rendered per chunk in render_gradient_backdrop.
# 256 rows x 2560 px keeps the float32 chunk buffers at ~16 MB while
# staying large enough that per-chunk overhead is negligible.
_GRADIENT_CHUNK_ROWS = 256


def render_gradient_backdrop(
    width: int,
    height: int,
    c_top: tuple[int, int, int],
    c_bot: tuple[int, int, int],
    accent: tuple[int, int, int],
    seed: int = 1,
) -> Image.Image:
    # R14 (audit M9): row-chunked rendering with in-place NumPy ops.
    # The old body built several full-frame float32/float64 temporaries
    # (glow, accent*glow, the float64 grain) on top of the frame itself
    # — 300.6 MB peak RSS delta at 2560x2560. This version keeps exactly
    # one chunk of working buffers (256 rows) plus the uint8 output
    # frame, so the peak delta is the output (~19.7 MB) plus ~16 MB of
    # chunk buffers. Pixel identity is preserved by construction:
    #   * every per-pixel arithmetic op runs in the same order as the
    #     old full-frame expression (float32 throughout; addition is
    #     commutative in IEEE, so adding the gradient base after the
    #     accent glow is exact; dist*(-3.8) == (-dist)*3.8 bit-for-bit);
    #   * the grain RNG is consumed row-chunk by row-chunk from the same
    #     default_rng(seed), and Generator.normal draws its stream in
    #     order, so chunked draws equal one full-frame draw.
    # Verified bit-for-bit (np.array_equal) against the old body at
    # 2560x2560, 1080x1920, 1024x500, 512x512, odd sizes and 1x1.
    y = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, width, dtype=np.float32)[None, :]
    top = np.array(c_top, dtype=np.float32)[None, None, :]
    bot = np.array(c_bot, dtype=np.float32)[None, None, :]
    accent_arr = np.array(accent, dtype=np.float32)[None, None, :]
    aspect = height / max(width, 1)

    out = np.empty((height, width, 3), dtype=np.uint8)
    rng = np.random.default_rng(seed)

    for y0 in range(0, height, _GRADIENT_CHUNK_ROWS):
        y1 = min(y0 + _GRADIENT_CHUNK_ROWS, height)
        rows = y1 - y0
        y_c = y[y0:y1]  # (rows, 1) float32 view

        # Glow: dist = sqrt((x-cx)^2 + ((y-cy)*aspect)^2), all in place
        # in a single (rows, W) float32 buffer.
        dist = np.empty((rows, width), dtype=np.float32)
        np.subtract(x, np.float32(0.5), out=dist)
        np.multiply(dist, dist, out=dist)
        y_term = (y_c - np.float32(0.38)) * np.float32(aspect)
        np.multiply(y_term, y_term, out=y_term)
        dist += y_term
        np.sqrt(dist, out=dist)
        # glow = exp(-dist*3.8)*0.35, in place.
        dist *= np.float32(-3.8)
        np.exp(dist, out=dist)
        dist *= np.float32(0.35)

        # Chunk image (rows, W, 3) float32: accent*glow, then += the
        # vertical-gradient base top*(1-y) + bot*y (original op order
        # on the (rows, 1, 3) slice), then clip to [0, 255].
        img_c = np.multiply(
            dist[:, :, None], accent_arr,
            out=np.empty((rows, width, 3), dtype=np.float32),
        )
        base = top * (1.0 - y_c[:, :, None]) + bot * y_c[:, :, None]
        img_c += base
        np.clip(img_c, 0, 255, out=img_c)

        # Grain added in place; the RNG stream is consumed in row
        # order, identical to one full-frame draw.
        grain = rng.normal(0.0, 2.2, size=(rows, width, 1)).astype(np.float32)
        img_c += grain
        np.clip(img_c, 0, 255, out=img_c)
        # float32 -> uint8 truncating cast, as the old .astype(np.uint8).
        out[y0:y1] = img_c

    return Image.fromarray(out, mode="RGB")


def render_emblem_rgba(size: int, accent: tuple[int, int, int], highlight: tuple[int, int, int]) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    pad = int(size * 0.16)
    ring_w = max(4, size // 28)

    draw.ellipse((pad, pad, size - pad, size - pad), outline=(*accent, 255), width=ring_w)
    inner_pad = int(size * 0.25)
    draw.ellipse((inner_pad, inner_pad, size - inner_pad, size - inner_pad), outline=(*highlight, 220), width=max(2, ring_w // 2))

    cx, cy = size // 2, size // 2
    r = int(size * 0.24)
    diamond = [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)]
    draw.polygon(diamond, fill=(*accent, 235), outline=(*highlight, 255))
    inner_r = int(size * 0.11)
    core = [(cx, cy - inner_r), (cx + inner_r, cy), (cx, cy + inner_r), (cx - inner_r, cy)]
    draw.polygon(core, fill=(245, 248, 255, 255))
    return img


def render_button_sheet(accent: tuple[int, int, int], secondary: tuple[int, int, int], highlight: tuple[int, int, int]) -> Image.Image:
    btn_w, btn_h = 320, 96
    sheet = Image.new("RGBA", (btn_w * 2, btn_h * 2), (0, 0, 0, 0))
    states = [
        (0, 0, secondary, accent, 255),
        (1, 0, accent, highlight, 255),
        (0, 1, secondary, highlight, 255),
        (1, 1, (65, 68, 76), (110, 114, 124), 190),
    ]
    for col, row, fill_rgb, border_rgb, alpha in states:
        tile = Image.new("RGBA", (btn_w, btn_h), (0, 0, 0, 0))
        d = ImageDraw.Draw(tile)
        d.rounded_rectangle(
            (8, 8, btn_w - 8, btn_h - 8),
            radius=18,
            fill=(*fill_rgb, alpha),
            outline=(*border_rgb, 255),
            width=4,
        )
        sheet.alpha_composite(tile, (col * btn_w, row * btn_h))
    return sheet


def synthesize_ui_sfx(kind: str, output_path: Path, sample_rate: int = 44100, cfg: FoundryConfig | None = None) -> dict:
    durations = {
        "tap": 0.08,
        "swipe": 0.18,
        "confirm": 0.22,
        "back": 0.16,
        "error": 0.28,
        "unlock": 0.42,
    }
    dur = durations.get(kind, 0.15)
    tcs_hit = request_tcs_audio(f"crisp mobile UI {kind} sound effect", "sfx", dur, output_path, cfg=cfg, kind=kind)
    if tcs_hit is not None:
        tcs_hit["kind"] = kind
        tcs_hit["status"] = "ok"
        tcs_hit["degraded"] = False
        return tcs_hit

    t = np.linspace(0.0, dur, int(sample_rate * dur), endpoint=False, dtype=np.float64)
    if kind == "tap":
        sig = np.sin(2.0 * math.pi * (880.0 - 420.0 * (t / dur)) * t) * np.exp(-t * 48.0)
    elif kind == "swipe":
        rng = np.random.default_rng(7)
        noise = rng.normal(0.0, 1.0, size=len(t))
        sweep = np.sin(2.0 * math.pi * (240.0 + 960.0 * (t / dur)) * t)
        env = np.sin(math.pi * t / dur) ** 1.5
        sig = (0.45 * noise + 0.55 * sweep) * env
    elif kind == "confirm":
        sig = (
            np.sin(2.0 * math.pi * 523.25 * t) * np.exp(-t * 14.0)
            + np.sin(2.0 * math.pi * 783.99 * t) * np.clip((t - 0.05) * 20.0, 0.0, 1.0) * np.exp(-t * 10.0)
        )
    elif kind == "back":
        sig = np.sin(2.0 * math.pi * (520.0 - 220.0 * (t / dur)) * t) * np.exp(-t * 20.0)
    elif kind == "error":
        sig = (np.sign(np.sin(2.0 * math.pi * 155.0 * t)) * 0.45 + np.sin(2.0 * math.pi * 116.5 * t) * 0.55) * np.exp(-t * 9.0)
    else:
        sig = (
            np.sin(2.0 * math.pi * 440.0 * t)
            + 0.7 * np.sin(2.0 * math.pi * 659.25 * t)
            + 0.6 * np.sin(2.0 * math.pi * 880.0 * t)
        ) * np.exp(-t * 6.0)

    write_wav_mono(output_path, sig, sample_rate=sample_rate, target_lufs=-16.0)
    return {
        # One envelope (M31): every success carries status "ok"; the
        # NumPy synth is a fallback for a down TCS, so it is marked
        # degraded with the reason instead of looking identical to a
        # TCS render.
        "status": "ok",
        "degraded": True,
        "fallback_reason": "tcs_unavailable",
        "engine": "numpy_lufs_synth",
        "kind": kind,
        "path": str(output_path),
        "duration_s": dur,
        "sample_rate": sample_rate,
        "target_lufs": -16.0,
    }


def synthesize_bgm_loop(
    track_type: str,
    output_path: Path,
    duration_s: float = 8.0,
    sample_rate: int = 44100,
    cfg: FoundryConfig | None = None,
) -> dict:
    # Clamp before TCS or the NumPy renderer sees it: duration_s=1e9 would
    # allocate a ~350 GB linspace (M36).
    duration_s = clamp_bgm_duration(duration_s, 8.0)
    tcs_hit = request_tcs_audio(
        f"seamless looping {track_type.replace('_', ' ')} game soundtrack",
        "bgm",
        duration_s,
        output_path,
        cfg=cfg,
    )
    if tcs_hit is not None:
        tcs_hit["track_type"] = track_type
        tcs_hit["status"] = "ok"
        tcs_hit["degraded"] = False
        return tcs_hit

    t = np.linspace(0.0, duration_s, int(sample_rate * duration_s), endpoint=False, dtype=np.float64)
    roots = {"title_theme": 110.0, "menu_ambient": 82.41, "gameplay_bgm": 130.81}
    base_hz = roots.get(track_type, 110.0)

    pad = (
        0.45 * np.sin(2.0 * math.pi * base_hz * t)
        + 0.30 * np.sin(2.0 * math.pi * (base_hz * 1.5) * t)
        + 0.20 * np.sin(2.0 * math.pi * (base_hz * 1.1892) * t)
    )
    lfo = 0.65 + 0.35 * np.sin(2.0 * math.pi * (2.0 / duration_s) * t)
    pulse_rate = 4.0 if track_type == "gameplay_bgm" else 2.0
    pulse = np.maximum(0.0, np.sin(2.0 * math.pi * pulse_rate * t)) ** 4
    arp = np.sin(2.0 * math.pi * (base_hz * 2.0) * t) * pulse * 0.25

    sig = pad * lfo + arp
    fade_n = int(sample_rate * 0.04)
    sig[:fade_n] *= np.linspace(0.0, 1.0, fade_n)
    sig[-fade_n:] *= np.linspace(1.0, 0.0, fade_n)

    write_wav_mono(output_path, sig, sample_rate=sample_rate, target_lufs=-16.0)
    return {
        # One envelope (M31): see synthesize_ui_sfx — the NumPy synth
        # is a degraded fallback for a down TCS, recorded as such.
        "status": "ok",
        "degraded": True,
        "fallback_reason": "tcs_unavailable",
        "engine": "numpy_lufs_synth",
        "track_type": track_type,
        "path": str(output_path),
        "duration_s": duration_s,
        "sample_rate": sample_rate,
        "target_lufs": -16.0,
    }


def generate_background_asset(
    app_name: str,
    theme_prompt: str,
    width: int,
    height: int,
    output_path: Path,
    palette: dict | None = None,
    cfg: FoundryConfig | None = None,
) -> dict:
    c = cfg or FoundryConfig()
    # Clamp before either backend: the ComfyUI/Diffusers branch already
    # capped its own call at 1344, but the procedural render_gradient_backdrop
    # and the post-backend resize both got the raw values (M36).
    width = clamp_dimension(width, 1080)
    height = clamp_dimension(height, 1920)
    pal = palette or expand_brief_via_local_llm(app_name, theme_prompt, theme_prompt, cfg=c)
    backend = c.image_backend.strip().lower()
    backend_error: str | None = None
    if backend in ("comfyui", "diffusers", "api"):
        try:
            if backend == "api":
                # Lazy import: image_forge imports this module, so a
                # top-level import would be circular (M33). Raises when
                # the API is unconfigured, and the caller below falls
                # through to the procedural renderer.
                from studio_service.image_forge import _generate_via_api

                res = _generate_via_api(
                    f"{app_name} {theme_prompt} background screen art",
                    output_path,
                    min(width, 1344),
                    min(height, 1344),
                    c,
                )
            else:
                sys.path.insert(0, str(_CODE_ROOT / "tools"))
                import local_image_backend

                res = local_image_backend.generate_sheet_image(
                    prompt=f"{app_name} {theme_prompt} background screen art",
                    output_path=output_path,
                    backend=backend,
                    width=min(width, 1344),
                    height=min(height, 1344),
                    chroma_key=False,
                )
            with Image.open(output_path) as im:
                im.convert("RGB").resize((width, height), Image.Resampling.LANCZOS).save(output_path, format="PNG", compress_level=PNG_COMPRESS_LEVEL)
            # One envelope (M31): success carries status "ok" and is
            # explicitly not degraded.
            return {"status": "ok", "degraded": False, "source": backend, "path": str(output_path), "width": width, "height": height, "meta": res}
        except Exception as exc:
            # M23: the fallback used to swallow the reason entirely.
            # Record it so operators can tell "chose procedural" from
            # "the backend is broken".
            backend_error = str(exc)

    img = render_gradient_backdrop(
        width,
        height,
        hex_to_rgb(pal["primary"]),
        hex_to_rgb(pal["secondary"]),
        hex_to_rgb(pal["accent"]),
        seed=int.from_bytes(
            hashlib.sha256(f"{app_name}:{theme_prompt}".encode("utf-8")).digest()[:4], "big"
        ) % 10000,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path, format="PNG", compress_level=PNG_COMPRESS_LEVEL)
    result: dict = {
        "status": "ok",
        "source": "procedural_fallback",
        "path": str(output_path),
        "width": width,
        "height": height,
    }
    if backend_error is not None:
        # A backend was requested and failed: degraded, with the reason.
        result["degraded"] = True
        result["fallback_reason"] = backend_error
    else:
        # No backend was requested (IMAGE_BACKEND=procedural/auto with
        # nothing up): procedural is the plan, not a degradation.
        result["degraded"] = False
    return result


def validate_play_store_specs(stage_dir: Path) -> list[dict]:
    checks: list[dict] = []
    for rel_path, (exp_w, exp_h, exp_mode) in PLAY_STORE_SPECS.items():
        fp = stage_dir / rel_path
        if not fp.exists():
            raise FileNotFoundError(f"Missing Play Store asset: {rel_path}")
        with Image.open(fp) as im:
            ok = im.size == (exp_w, exp_h) and im.mode == exp_mode
            if not ok:
                raise ValueError(
                    f"Spec mismatch for {rel_path}: got {im.size} {im.mode}, expected {(exp_w, exp_h)} {exp_mode}"
                )
            checks.append(
                {
                    "file": rel_path,
                    "size": list(im.size),
                    "mode": im.mode,
                    "bytes": fp.stat().st_size,
                    "compliant": True,
                }
            )
    return checks


def check_play_store_compliance(stage_dir: Path, listing_checks: list[dict]) -> dict:
    """Compute Play Store submittability from a real checklist.

    The bundle maker only produces store-listing assets (icon, feature
    graphic, screenshots) zipped together. It does NOT produce an Android
    App Bundle, does NOT run zipalign, does NOT emit an AndroidManifest,
    and does NOT configure release signing — so until P44 adds a real
    Android export, ``play_store_compliant`` is False. Every item below is
    checked against the staged bundle contents (or the enforced spec
    table), not assumed.

    Tablet screenshots: current Play guidance is 16:9/9:16 at 1080–7680 px.
    The enforced sizes (1200x1920, 1600x2560 = 5:8) predate that guidance
    and are kept as-is here — P44 owns changing the enforcement — but the
    mismatch is listed as a reason the bundle is not compliant.
    """
    checks: list[dict] = []

    aab_files = sorted(p.relative_to(stage_dir).as_posix() for p in stage_dir.rglob("*.aab"))
    checks.append({
        "item": "aab_present",
        "passed": bool(aab_files),
        "detail": f"AAB files in bundle: {aab_files}" if aab_files else "No AAB (.aab) file in this bundle (listing assets only).",
    })

    zipalign_markers = sorted(
        p.relative_to(stage_dir).as_posix()
        for p in stage_dir.rglob("*")
        if p.is_file() and "zipalign" in p.name.lower()
    )
    checks.append({
        "item": "zipalign_16kb_verified",
        "passed": bool(zipalign_markers),
        "detail": f"zipalign verification report(s): {zipalign_markers}" if zipalign_markers else "No zipalign step ran and no zipalign -P 16 verification exists for this bundle.",
    })

    manifests = sorted(p.relative_to(stage_dir).as_posix() for p in stage_dir.rglob("AndroidManifest.xml"))
    checks.append({
        "item": "android_manifest_present",
        "passed": bool(manifests),
        "detail": f"AndroidManifest.xml: {manifests}" if manifests else "No AndroidManifest.xml in this bundle.",
    })

    signing_markers = sorted(
        p.relative_to(stage_dir).as_posix()
        for p in stage_dir.rglob("*")
        if p.is_file() and (
            p.name.lower() in ("signing.properties", "release-signing-config.json")
            or p.suffix.lower() in (".keystore", ".jks")
        )
    )
    checks.append({
        "item": "signing_configured",
        "passed": bool(signing_markers),
        "detail": f"Signing config: {signing_markers}" if signing_markers else "No release signing configured (no keystore / signing config in this bundle).",
    })

    listing_ok = bool(listing_checks) and all(c.get("compliant") for c in listing_checks)
    checks.append({
        "item": "store_listing_assets_valid",
        "passed": listing_ok,
        "detail": f"{len(listing_checks)} listing asset(s) present at the enforced size/mode." if listing_ok else "Listing-asset file/size/mode checks did not all pass.",
    })

    # Tablet screenshots vs current Play guidance: 16:9/9:16, 1080–7680 px.
    # Computed from the enforced spec table, not hardcoded.
    tablet_specs = {
        rel: (w, h)
        for rel, (w, h, _mode) in PLAY_STORE_SPECS.items()
        if "tablet" in rel
    }
    tablet_bad = []
    for rel, (w, h) in sorted(tablet_specs.items()):
        aspect = w / h
        is_16_9 = abs(aspect - 16 / 9) < 0.01
        is_9_16 = abs(aspect - 9 / 16) < 0.01
        in_range = 1080 <= min(w, h) <= 7680 and 1080 <= max(w, h) <= 7680
        if not ((is_16_9 or is_9_16) and in_range):
            tablet_bad.append(f"{rel} is {w}x{h} (aspect {aspect:.3f}, not 16:9 or 9:16)")
    checks.append({
        "item": "tablet_screenshots_current_guidance",
        "passed": not tablet_bad,
        "detail": (
            "Tablet screenshots meet current Play guidance (16:9/9:16, 1080–7680 px)."
            if not tablet_bad
            else "Tablet screenshots do not meet current Play guidance (16:9/9:16, 1080–7680 px): "
            + "; ".join(tablet_bad)
            + ". Enforced sizes are unchanged here; P44 owns changing them."
        ),
    })

    reasons = [c["detail"] for c in checks if not c["passed"]]
    return {
        "play_store_compliant": not reasons,
        "checks": checks,
        "reasons": reasons,
    }


def generate_android_apk_package(
    app_name: str,
    package_id: str,
    genre: str = "tactical",
    brief: str = "",
    output_dir: Path | None = None,
    cfg: FoundryConfig | None = None,
    palette: dict | None = None,
) -> dict:
    c = cfg or FoundryConfig()
    slug = slugify(app_name, fallback="android_app")
    # A caller-supplied output_dir must stay inside the vault (M45).
    out_root = sandboxed_path(output_dir, ROOT) if output_dir is not None else BUNDLES_DIR
    out_root.mkdir(parents=True, exist_ok=True)

    palette = palette or expand_brief_via_local_llm(app_name, genre, brief, cfg=c)
    c_primary = hex_to_rgb(palette["primary"])
    c_secondary = hex_to_rgb(palette["secondary"])
    c_accent = hex_to_rgb(palette["accent"])
    c_highlight = hex_to_rgb(palette["highlight"])

    with tempfile.TemporaryDirectory(prefix=f"apk_bundle_{slug}_") as tmp:
        stage = Path(tmp) / slug
        stage.mkdir(parents=True, exist_ok=True)

        icon_bg_512 = render_gradient_backdrop(512, 512, c_primary, c_secondary, c_accent, seed=11).convert("RGBA")
        svg_emblem, emblem_source = generate_svg_emblem_via_ollama(
            app_name,
            genre,
            palette,
            512,
            stage / "icons" / "app_emblem.svg",
            cfg=c,
        )
        emblem_512 = svg_emblem if svg_emblem is not None else render_emblem_rgba(512, c_accent, c_highlight)
        icon_full_512 = Image.alpha_composite(icon_bg_512, emblem_512)

        for folder, px in MIPMAP_SIZES.items():
            mdir = stage / "android" / "res" / folder
            mdir.mkdir(parents=True, exist_ok=True)
            icon_full_512.resize((px, px), Image.Resampling.LANCZOS).save(mdir / "ic_launcher.png", compress_level=PNG_COMPRESS_LEVEL)
            icon_full_512.resize((px, px), Image.Resampling.LANCZOS).save(mdir / "ic_launcher_round.png", compress_level=PNG_COMPRESS_LEVEL)
            icon_bg_512.resize((px, px), Image.Resampling.LANCZOS).save(mdir / "ic_launcher_background.png", compress_level=PNG_COMPRESS_LEVEL)
            emblem_512.resize((px, px), Image.Resampling.LANCZOS).save(mdir / "ic_launcher_foreground.png", compress_level=PNG_COMPRESS_LEVEL)
            mono = emblem_512.convert("L").resize((px, px), Image.Resampling.LANCZOS)
            mono_alpha = emblem_512.split()[3].resize((px, px), Image.Resampling.LANCZOS)
            Image.merge("RGBA", (mono, mono, mono, mono_alpha)).save(mdir / "ic_launcher_monochrome.png", compress_level=PNG_COMPRESS_LEVEL)

        anydpi = stage / "android" / "res" / "mipmap-anydpi-v26"
        anydpi.mkdir(parents=True, exist_ok=True)
        (anydpi / "ic_launcher.xml").write_text(ADAPTIVE_ICON_XML, encoding="utf-8")
        (anydpi / "ic_launcher_round.xml").write_text(ADAPTIVE_ICON_XML, encoding="utf-8")

        screens_dir = stage / "screens"
        screens_dir.mkdir(parents=True, exist_ok=True)
        title_portrait = render_gradient_backdrop(1080, 1920, c_primary, c_secondary, c_accent, seed=21)
        title_rgba = title_portrait.convert("RGBA")
        title_rgba.alpha_composite(emblem_512.resize((420, 420), Image.Resampling.LANCZOS), (330, 420))
        title_rgba.convert("RGB").save(screens_dir / "title_screen_1080x1920.png", compress_level=PNG_COMPRESS_LEVEL)

        menu_bg = render_gradient_backdrop(1080, 1920, c_secondary, c_primary, c_highlight, seed=22)
        menu_bg.save(screens_dir / "menu_screen_1080x1920.png", compress_level=PNG_COMPRESS_LEVEL)

        splash_mask = Image.new("RGBA", (1152, 1152), (0, 0, 0, 0))
        splash_mask.alpha_composite(emblem_512.resize((640, 640), Image.Resampling.LANCZOS), (256, 256))
        splash_mask.save(screens_dir / "android12_splash_mask_1152.png", compress_level=PNG_COMPRESS_LEVEL)

        ui_dir = stage / "ui"
        ui_dir.mkdir(parents=True, exist_ok=True)
        render_button_sheet(c_accent, c_secondary, c_highlight).save(ui_dir / "buttons_4state_sheet.png", compress_level=PNG_COMPRESS_LEVEL)

        ps_dir = stage / "play_store"
        ps_shots = ps_dir / "screenshots"
        ps_shots.mkdir(parents=True, exist_ok=True)
        icon_full_512.save(ps_dir / "app_icon_512.png", compress_level=PNG_COMPRESS_LEVEL)

        feat = render_gradient_backdrop(1024, 500, c_primary, c_secondary, c_accent, seed=31).convert("RGBA")
        feat.alpha_composite(emblem_512.resize((320, 320), Image.Resampling.LANCZOS), (352, 90))
        feat.convert("RGB").save(ps_dir / "feature_graphic_1024x500.png", compress_level=PNG_COMPRESS_LEVEL)

        title_rgba.convert("RGB").save(ps_shots / "phone_01_title.png", compress_level=PNG_COMPRESS_LEVEL)
        menu_bg.convert("RGB").save(ps_shots / "phone_02_menu.png", compress_level=PNG_COMPRESS_LEVEL)
        title_rgba.convert("RGB").resize((1200, 1920), Image.Resampling.LANCZOS).save(ps_shots / "tablet7_01_title.png", compress_level=PNG_COMPRESS_LEVEL)
        title_rgba.convert("RGB").resize((1600, 2560), Image.Resampling.LANCZOS).save(ps_shots / "tablet10_01_title.png", compress_level=PNG_COMPRESS_LEVEL)

        audio_dir = stage / "audio"
        sfx_records = [
            synthesize_ui_sfx(kind, audio_dir / "sfx" / f"ui_{kind}.wav", cfg=c)
            for kind in ("tap", "swipe", "confirm", "back", "error", "unlock")
        ]
        bgm_records = [
            synthesize_bgm_loop(track, audio_dir / "bgm" / f"{track}.wav", duration_s=8.0, cfg=c)
            for track in ("title_theme", "menu_ambient", "gameplay_bgm")
        ]

        play_store_checks = validate_play_store_specs(stage)
        play_store_compliance = check_play_store_compliance(stage, play_store_checks)
        manifest = {
            "app_name": app_name,
            "package_id": package_id,
            "genre": genre,
            "palette": palette,
            "emblem_source": emblem_source,
            "audio_engines": sorted({r["engine"] for r in sfx_records + bgm_records}),
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "play_store_validation": play_store_checks,
            "play_store_compliance": play_store_compliance,
            "audio_sfx_count": len(sfx_records),
            "audio_bgm_count": len(bgm_records),
        }
        (stage / "bundle_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

        zip_name = f"{slug}_android_playstore_bundle.zip"
        zip_path = out_root / zip_name
        file_count = 0
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for fp in sorted(stage.rglob("*")):
                if fp.is_file():
                    zf.write(fp, fp.relative_to(stage).as_posix())
                    file_count += 1

    sha256 = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    return {
        "status": "ok",
        "zip_name": zip_name,
        "zip_path": str(zip_path),
        "file_count": file_count,
        "size_mb": round(zip_path.stat().st_size / (1024 * 1024), 2),
        "sha256": sha256,
        "play_store_compliant": play_store_compliance["play_store_compliant"],
        "play_store_compliance": play_store_compliance,
        "emblem_source": emblem_source,
        "audio_engines": manifest["audio_engines"],
        "palette": palette,
    }
