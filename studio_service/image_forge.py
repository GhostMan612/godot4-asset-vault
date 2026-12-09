# As Above, So Below. As Within, So Without.
# The Future Dictates the Past and the Past is Always Present.

"""Asset-planning + image generation agent for the Godot 4 asset vault forge.

The LLM (Ollama) decides *what* to make: palette, sprite roster, prompts,
backgrounds, splash screens and UI pieces. Deterministic code then produces
the pixels through a pluggable backend chain:

    comfyui  ->  api (OpenAI-compatible)  ->  diffusers  ->  procedural

Every backend failure degrades to the procedural renderer, so a forge call
always returns a valid, reproducible Godot-ready asset. Outputs default to
``generated_bundles/`` inside the vault — never inside a consuming repo.
"""

from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import urllib.error
import urllib.parse
import urllib.request

import numpy as np
from PIL import Image, ImageDraw

# W3: _CODE_ROOT is the checkout/bundle dir (sys.path + code lookups);
# ROOT additionally honours VAULT_ROOT, so default outputs can live
# outside the bundle dir under a frozen build.
_CODE_ROOT = Path(__file__).resolve().parent.parent
if str(_CODE_ROOT) not in sys.path:
    sys.path.insert(0, str(_CODE_ROOT))
if str(_CODE_ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(_CODE_ROOT / "tools"))

from studio_service.path_sandbox import resolve_vault_root

ROOT = resolve_vault_root(_CODE_ROOT)

from studio_service.android_apk_bundle import (
    PNG_COMPRESS_LEVEL,
    _ollama_chat,
    _parse_llm_json_object,
    _safe_int,
    _truncate_brief,
    expand_brief_via_local_llm,
    hex_to_rgb,
    render_button_sheet,
    render_gradient_backdrop,
)
from studio_service.foundry_config import FoundryConfig
from studio_service.llm_json_schemas import FORGE_PLAN_SCHEMA, SCHEMA_NAMES
from studio_service.image_utils import (
    MAX_IMAGE_RESPONSE_BYTES,
    chroma_key_and_despill,
    http_json as _http_json,
    read_bounded,
    slugify,
    sobel_normal_and_spec,
)
from studio_service.path_sandbox import (
    atomic_write_text,
    clamp_cfg_guidance,
    clamp_diffusion_steps,
    clamp_dimension,
    clamp_sprite_grid,
    resolve_default_output_dir,
    sandboxed_output,
    validate_http_url,
)
from bootstrap_vault import build_theme_tres

FORGE_DIR = resolve_default_output_dir(ROOT)

SPRITE_CELL = 256
SPRITE_COLS = 4
SPRITE_ROWS = 2

DEFAULT_SPRITES = ("player", "enemy", "prop")
DEFAULT_BACKGROUNDS = ("title", "menu")
DEFAULT_SPLASH = ("splash_phone", "android12_splash_mask")
DEFAULT_UI = ("buttons_4state", "panel", "icon_set")


def resolve_output(value: str | Path | None, default_rel: str) -> Path:
    """Resolve a caller-supplied output path. Relative paths stay inside the vault.

    Absolute paths are honoured only when they live under the vault root;
    ``..`` escapes and symlinks pointing outside it raise ValueError (M45).
    """
    return sandboxed_output(value, default_rel, ROOT)


# Chunk size for sha256_of (R9/m8): hash large files incrementally so
# a ~30 MB bundle costs ~64 KiB of memory, not the whole file.
HASH_CHUNK_SIZE = 64 * 1024


def sha256_of(path: Path) -> str:
    # R9 (m8): chunked hashlib — byte-identical digest to the old
    # one-shot hashlib.sha256(path.read_bytes()).
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(HASH_CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


# ---------------------------------------------------------------------------
# Asset planning (LLM structure, deterministic fallback)
# ---------------------------------------------------------------------------

def plan_assets(
    brief: str,
    app_name: str = "SovereignApp",
    genre: str = "tactical",
    cfg: FoundryConfig | None = None,
) -> dict:
    """Ask Ollama for an asset plan; always return a valid, bounded plan."""
    c = cfg or FoundryConfig()
    palette = expand_brief_via_local_llm(app_name, genre, brief, cfg=c)
    plan = {
        "app_name": app_name,
        "genre": genre,
        "brief": brief,
        "palette": {k: palette[k] for k in ("primary", "secondary", "accent", "highlight", "mood", "tagline")},
        "sprites": [
            {"name": n, "prompt": f"{n} character, full body, centered", "frames": SPRITE_COLS * SPRITE_ROWS}
            for n in DEFAULT_SPRITES
        ],
        "backgrounds": [
            {"name": n, "prompt": f"{n} screen, {brief}", "width": 1080, "height": 1920}
            for n in DEFAULT_BACKGROUNDS
        ],
        "splash": [{"name": n, "prompt": f"{n}, centered emblem, {brief}"} for n in DEFAULT_SPLASH],
        "ui": [{"name": n, "prompt": f"{n} game UI, {brief}"} for n in DEFAULT_UI],
        "source": "deterministic_fallback",
    }

    content = _ollama_chat(
        c,
        (
            "Return compact STRICT JSON only: sprites (2-3 of {name,prompt,frames}), "
            "backgrounds (2-3 names), splash (2 names), ui (2 names). "
            "Slug-style names, short prompts, no markdown."
        ),
        f"App: {app_name}. Genre: {genre}. Brief: {_truncate_brief(brief, c)}",
        timeout=180,
        json_mode=True,
        # L1: the forge-plan schema is enforced at the sampler; the
        # M28 strict parse + per-field cleaning below stay as the
        # second gate, so a wrong-shape reply still falls back.
        json_schema=FORGE_PLAN_SCHEMA,
        schema_name=SCHEMA_NAMES["plan"],
    )
    if not content:
        return plan
    # Strict parse only (M28): no greedy regex, no YAML-ish per-key
    # fallback — unparseable output keeps the deterministic plan and
    # the failure is recorded in the plan instead of silently merging
    # garbage or mislabelling a deterministic plan as LLM-made.
    parsed = _parse_llm_json_object(content) or {}
    if content and not parsed:
        plan["llm_error"] = "json_parse_failed"

    applied = False
    for key, default_key in (
        ("sprites", "sprites"),
        ("backgrounds", "backgrounds"),
        ("splash", "splash"),
        ("ui", "ui"),
    ):
        items = parsed.get(key)
        if not isinstance(items, list):
            continue
        cleaned = []
        for item in items[:4]:
            if isinstance(item, str):
                item = {"name": item}
            if not isinstance(item, dict):
                continue
            name = slugify(item.get("name", default_key))
            prompt = str(item.get("prompt", f"{name} asset"))[:240]
            entry = {"name": name, "prompt": prompt}
            if key == "sprites":
                entry["frames"] = _safe_int(
                    item.get("frames", SPRITE_COLS * SPRITE_ROWS),
                    SPRITE_COLS * SPRITE_ROWS,
                    2,
                    16,
                )
            if key == "backgrounds":
                entry["width"] = _safe_int(item.get("width", 1080), 1080, 256, 2560)
                entry["height"] = _safe_int(item.get("height", 1920), 1920, 256, 2560)
            cleaned.append(entry)
        if cleaned:
            plan[key] = cleaned
            applied = True
    # Only claim the LLM when it actually supplied something: a plan
    # that fell back to every default stays deterministic_fallback.
    if applied:
        plan["source"] = f"ollama:{c.ollama_model}@{c.ollama_url}"
    return plan


# ---------------------------------------------------------------------------
# Image backends
# ---------------------------------------------------------------------------

def _backend_available(name: str, cfg: FoundryConfig) -> bool:
    if name == "comfyui":
        try:
            _http_json(f"{cfg.comfyui_url.rstrip('/')}/system_stats", timeout=2)
            return True
        except Exception:
            return False
    if name == "api":
        return bool(os.environ.get("IMAGE_API_KEY") or os.environ.get("OPENAI_API_KEY"))
    if name == "diffusers":
        return bool(
            importlib.util.find_spec("diffusers") and importlib.util.find_spec("torch")
        )
    return True


def choose_backend(requested: str, cfg: FoundryConfig, available: dict[str, bool] | None = None) -> str:
    """Pick the image backend (M33).

    Precedence: an explicit ``requested`` backend wins; otherwise the
    ``IMAGE_BACKEND`` env knob (``cfg.image_backend``) wins — including
    ``procedural``, which must return procedural even when ComfyUI is
    up; otherwise auto-detect comfyui → api → diffusers → procedural.
    ``"auto"`` is never returned: callers branch on a concrete name,
    so the old dead ``chosen == "auto"`` check is gone.

    R12 (M7): ``available`` supplies pre-probed backend availability
    (e.g. from forge_status's parallel probes) so the ComfyUI probe
    is not repeated; a name missing from it is probed as before.
    When omitted every candidate is probed as before.
    """
    requested = (requested or "").strip().lower()
    if requested in ("comfyui", "api", "diffusers", "procedural"):
        return requested
    env = (cfg.image_backend or "").strip().lower()
    if env in ("comfyui", "api", "diffusers", "procedural"):
        return env
    for candidate in ("comfyui", "api", "diffusers"):
        if available is not None and candidate in available:
            ok = available[candidate]
        else:
            ok = _backend_available(candidate, cfg)
        if ok:
            return candidate
    return "procedural"


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Refuse HTTP redirects instead of following them (A1).

    ``urlopen`` follows 3xx redirects by default, so a validated URL
    could 302 to loopback after the check — the book's redirect trap.
    Raising here (rather than returning ``None``) makes the refusal a
    clear error naming the redirect target. Used only for the image-API
    item-URL fetch, where the response URL is API-supplied.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError(
            f"Blocked redirect ({code}) to {newurl!r}: refusing to follow "
            "redirects when fetching an image-API item URL (A1)"
        )


def _generate_via_api(
    prompt: str,
    output_path: Path,
    width: int,
    height: int,
    cfg: FoundryConfig,
) -> dict:
    base = os.environ.get("IMAGE_API_URL", "").strip().rstrip("/")
    key = (os.environ.get("IMAGE_API_KEY") or os.environ.get("OPENAI_API_KEY") or "").strip()
    if not base:
        raise RuntimeError("IMAGE_API_URL is not configured")
    if not key:
        raise RuntimeError("IMAGE_API_KEY / OPENAI_API_KEY is not configured")
    endpoint = base if base.endswith("/images/generations") else f"{base}/images/generations"
    endpoint = validate_http_url(endpoint)
    model = os.environ.get("IMAGE_API_MODEL", "gpt-image-1")
    payload = {
        "model": model,
        "prompt": prompt,
        "n": 1,
        "size": f"{width}x{height}",
        "response_format": "b64_json",
    }
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        # R22: the generations response carries the base64 image, so it is
        # bounded by the 64 MiB image-payload cap, not the 10 MiB JSON cap.
        data = json.loads(read_bounded(resp, MAX_IMAGE_RESPONSE_BYTES).decode("utf-8"))
    item = data["data"][0]
    if item.get("b64_json"):
        raw = base64.b64decode(item["b64_json"])
    elif item.get("url"):
        # A1: the item URL is supplied by the image API's response, so it
        # is validated (public IP only) AND fetched with an opener that
        # refuses redirects outright — urlopen follows 3xx by default, so
        # a clean first-hop URL could otherwise 302 to loopback after
        # validation. This is the plan's first option (refuse 3xx with a
        # clear error) rather than re-validating every hop: a legitimate
        # image API returns the image bytes directly, not a redirect.
        # The generations POST above keeps the default opener: it talks
        # to the operator-configured endpoint, already validated, and
        # POST redirects are not part of this fetch's threat shape.
        item_url = validate_http_url(item["url"])
        opener = urllib.request.build_opener(_NoRedirectHandler())
        with opener.open(item_url, timeout=120) as resp:
            raw = read_bounded(resp, MAX_IMAGE_RESPONSE_BYTES)
    else:
        raise RuntimeError("image API response contained neither b64_json nor url")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(raw)
    return {"backend": "api", "model": model, "endpoint": endpoint}


def _generate_via_comfyui(
    prompt: str,
    negative_prompt: str,
    output_path: Path,
    width: int,
    height: int,
    steps: int,
    cfg_guidance: float,
    seed: int,
    c: FoundryConfig,
) -> dict:
    import local_image_backend

    res = local_image_backend.generate_via_comfyui(
        prompt=prompt,
        negative_prompt=negative_prompt,
        output_path=output_path,
        width=width,
        height=height,
        steps=steps,
        cfg=cfg_guidance,
        seed=seed,
        comfy_url=c.comfyui_url,
        checkpoint=os.environ.get("COMFYUI_CHECKPOINT", "sd_xl_base_1.0.safetensors"),
    )
    return {"backend": "comfyui", "checkpoint": res.get("checkpoint", ""), "seed": seed}


def _generate_via_diffusers(
    prompt: str,
    negative_prompt: str,
    output_path: Path,
    width: int,
    height: int,
    steps: int,
    cfg_guidance: float,
    seed: int,
) -> dict:
    import local_image_backend

    # L2: resolve (model_id, revision) once so the pin and the load
    # agree; the backend records the resolved revision + weight digest
    # in the meta, which generate_image passes through to the caller.
    model_id, revision = local_image_backend.resolve_diffusers_model()
    res = local_image_backend.generate_via_diffusers(
        prompt=prompt,
        negative_prompt=negative_prompt,
        output_path=output_path,
        width=width,
        height=height,
        steps=steps,
        cfg=cfg_guidance,
        seed=seed,
        model_id=model_id,
        revision=revision,
    )
    return {
        "backend": "diffusers",
        "model_id": res.get("model_id", ""),
        "model_revision": res.get("model_revision", revision),
        "weight_digest": res.get(
            "weight_digest", local_image_backend.WEIGHT_DIGEST_UNAVAILABLE
        ),
        "seed": seed,
    }


def _procedural_image(
    prompt: str,
    output_path: Path,
    width: int,
    height: int,
    seed: int,
    palette: dict | None,
    chroma_key: bool,
) -> dict:
    pal = palette or {}
    top = hex_to_rgb(pal.get("primary", "#141824"))
    bot = hex_to_rgb(pal.get("secondary", "#26324A"))
    accent = hex_to_rgb(pal.get("accent", "#E6A23C"))
    highlight = hex_to_rgb(pal.get("highlight", "#4FD1C5"))

    if chroma_key:
        img = Image.new("RGBA", (width, height), (255, 0, 255, 255))
    else:
        img = render_gradient_backdrop(width, height, top, bot, accent, seed=seed).convert("RGBA")

    draw = ImageDraw.Draw(img)
    rng = np.random.default_rng(seed)
    cx, cy = width / 2.0, height / 2.0
    base = min(width, height)
    for idx in range(4):
        r = base * (0.11 + idx * 0.075)
        color = accent if idx % 2 == 0 else highlight
        alpha = 210 - idx * 30
        draw.ellipse(
            (cx - r, cy - r, cx + r, cy + r),
            outline=(*color, alpha),
            width=max(2, int(base * 0.006)),
        )
    for _ in range(9):
        x = float(rng.integers(0, max(1, width)))
        y = float(rng.integers(0, max(1, height)))
        s = float(rng.integers(max(2, base // 30), max(3, base // 9)))
        draw.polygon(
            [(x, y - s), (x + s, y), (x, y + s), (x - s, y)],
            outline=(*highlight, 150),
        )
    draw.line((cx - base * 0.22, cy, cx + base * 0.22, cy), fill=(*accent, 170), width=max(2, base // 90))
    draw.line((cx, cy - base * 0.22, cx, cy + base * 0.22), fill=(*accent, 170), width=max(2, base // 90))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(output_path, format="PNG", compress_level=PNG_COMPRESS_LEVEL) if not chroma_key else img.save(output_path, format="PNG", compress_level=PNG_COMPRESS_LEVEL)
    return {"backend": "procedural", "seed": seed}


def generate_image(
    prompt: str,
    output_path: Path,
    width: int = 1024,
    height: int = 1024,
    backend: str = "auto",
    seed: int | None = None,
    chroma_key: bool = False,
    palette: dict | None = None,
    negative_prompt: str | None = None,
    steps: int = 24,
    cfg_guidance: float = 6.5,
    cfg: FoundryConfig | None = None,
) -> dict:
    """Generate one image through the best available backend, with fallback."""
    c = cfg or FoundryConfig()
    # Caller-controlled dimensions are clamped before any backend (or the
    # procedural NumPy renderer) sees them: width=100000 would otherwise
    # allocate a ~30 GB array (M36).
    width = clamp_dimension(width, 1024)
    height = clamp_dimension(height, 1024)
    # Caller-controlled sampling args are clamped the same way (m3 / R18):
    # steps=100000 would run the sampler 100000 times. The clamped values
    # are the ones handed to the backend and reported in the result.
    steps = clamp_diffusion_steps(steps, 24)
    cfg_guidance = clamp_cfg_guidance(cfg_guidance, 6.5)
    final_seed = int(seed) if seed is not None else int.from_bytes(
        hashlib.sha256(f"{prompt}:{width}x{height}".encode("utf-8")).digest()[:4], "big"
    )
    chosen = choose_backend(backend, c)
    negative = negative_prompt or (
        "grid lines, text, watermark, labels, drop shadow, blurry, low detail"
    )
    full_prompt = prompt
    if chroma_key:
        full_prompt += (
            " Completely flat uniform solid magenta (#FF00FF) background, zero grid lines, "
            "zero text, zero labels, zero floor shadows."
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    meta: dict = {}
    error: str | None = None
    try:
        if chosen == "comfyui":
            meta = _generate_via_comfyui(
                full_prompt, negative, output_path, width, height, steps, cfg_guidance, final_seed, c
            )
        elif chosen == "api":
            meta = _generate_via_api(full_prompt, output_path, width, height, c)
        elif chosen == "diffusers":
            meta = _generate_via_diffusers(
                full_prompt, negative, output_path, width, height, steps, cfg_guidance, final_seed
            )
        else:
            meta = _procedural_image(prompt, output_path, width, height, final_seed, palette, chroma_key)
    except Exception as exc:
        error = f"{chosen}: {exc}"
        meta = _procedural_image(prompt, output_path, width, height, final_seed, palette, chroma_key)

    source = meta.get("backend", chosen)
    if error:
        source = f"procedural_fallback({error})"
    return {
        "status": "ok",
        "source": source,
        "requested_backend": backend,
        "path": str(output_path),
        "width": width,
        "height": height,
        "steps": steps,
        "cfg_guidance": cfg_guidance,
        "seed": final_seed,
        "sha256": sha256_of(output_path),
        **{k: v for k, v in meta.items() if k != "backend"},
    }


# ---------------------------------------------------------------------------
# Sprite sheet processing (chroma key + normal maps live in image_utils)
# ---------------------------------------------------------------------------

def _normalize_grid(sheet: Image.Image, cols: int, rows: int, cell: int) -> Image.Image:
    w, h = sheet.size
    src_cw, src_ch = w / cols, h / rows
    canvas = Image.new("RGBA", (cell * cols, cell * rows), (0, 0, 0, 0))
    margin = 10
    target = cell - margin * 2
    for row in range(rows):
        for col in range(cols):
            box = (
                int(round(col * src_cw)) + 6,
                int(round(row * src_ch)) + 6,
                int(round((col + 1) * src_cw)) - 6,
                int(round((row + 1) * src_ch)) - 6,
            )
            tile = chroma_key_and_despill(sheet.crop(box))
            bbox = tile.getbbox()
            if bbox is None:
                continue
            cropped = tile.crop(bbox)
            scale = min(target / cropped.width, target / cropped.height)
            nw = max(1, int(round(cropped.width * scale)))
            nh = max(1, int(round(cropped.height * scale)))
            resized = cropped.resize((nw, nh), Image.Resampling.NEAREST)
            canvas.alpha_composite(resized, (col * cell + (cell - nw) // 2, row * cell + (cell - margin - nh)))
    return canvas


# REA pass 2 §2.8 P1/P2/P4 + §2.10 L2/L3 + §2.9 P3 — sprite manifest
# animation model. Pixelorama (MIT, GDScript) and LibreSprite (GPL-2.0)
# converge on the same shape — named tags {name, from, to (1-based
# inclusive), direction} plus per-frame duration multipliers — and
# TexturePacker P3 confirms the Godot side (one animation per detected
# sequence). All three are IDEAS-ONLY for the MIT vault (GDScript /
# GPL / proprietary), so this is a fresh vault-native implementation of
# the design, no source copied. Backwards-compatible: no tags means one
# default tag covering every frame at 1.0, which reproduces the old
# single `{slug}_move` output byte-identically.

ANIMATION_DIRECTIONS = ("forward", "backward", "ping-pong")


def build_sprite_animations(tags, total_frames: int, default_name: str) -> list[dict]:
    """Normalize animation tags into animation records.

    ``tags`` is None (one default tag covering all frames) or a list of
    ``{name, from, to, direction?, durations?}`` with ``from``/``to``
    1-based inclusive, ``direction`` one of ``forward`` (default) /
    ``backward`` / ``ping-pong``, and ``durations`` an optional list of
    per-frame multipliers (default 1.0) aligned to the tag's frames.
    Returns ``[{name, from, to, direction, frames, durations}]`` where
    ``frames`` are 0-based row-major frame indices after the direction
    expansion and ``durations`` follow the frame each entry points at.
    Ping-pong appends the reversed list minus first/last (no duplicated
    endpoints), so a walk cycle needs half the generated frames.
    Raises ValueError on any malformed tag.
    """
    if total_frames < 1:
        raise ValueError(f"total_frames must be >= 1, got {total_frames}")
    if not tags:
        tags = [{"name": default_name, "from": 1, "to": total_frames}]
    animations: list[dict] = []
    for tag in tags:
        if not isinstance(tag, dict):
            raise ValueError(f"animation tag must be a dict, got {tag!r}")
        name = str(tag.get("name", "")).strip()
        if not name or '"' in name or "\n" in name:
            raise ValueError(f"animation tag needs a non-empty name without quotes, got {tag.get('name')!r}")
        try:
            start = int(tag["from"])
            end = int(tag["to"])
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"animation tag {name!r} needs integer 'from'/'to', got {tag!r}")
        if not 1 <= start <= end <= total_frames:
            raise ValueError(
                f"animation tag {name!r}: range [{start}, {end}] outside 1..{total_frames}"
            )
        direction = str(tag.get("direction", "forward")).strip().lower()
        if direction not in ANIMATION_DIRECTIONS:
            raise ValueError(
                f"animation tag {name!r}: unknown direction {direction!r} (expected one of {ANIMATION_DIRECTIONS})"
            )
        raw_durations = tag.get("durations")
        if raw_durations is None:
            durations = [1.0] * (end - start + 1)
        else:
            durations = [float(d) for d in raw_durations]
            if len(durations) != end - start + 1:
                raise ValueError(
                    f"animation tag {name!r}: {len(durations)} durations for {end - start + 1} frames"
                )
            if any(d <= 0 for d in durations):
                raise ValueError(f"animation tag {name!r}: durations must be > 0, got {durations}")
        forward = list(range(start - 1, end))
        if direction == "forward":
            frames = forward
        elif direction == "backward":
            frames = forward[::-1]
        else:  # ping-pong: reversed list minus first/last
            frames = forward + forward[::-1][1:-1]
        dur_by_frame = dict(zip(forward, durations))
        animations.append(
            {
                "name": name,
                "from": start,
                "to": end,
                "direction": direction,
                "frames": frames,
                "durations": [dur_by_frame[f] for f in frames],
            }
        )
    return animations


def _sprite_frames_resource(res_rel: str, name: str, cols: int, rows: int, cell: int, speed: float, animations: list[dict] | None = None) -> str:
    if animations is None:
        animations = build_sprite_animations(None, cols * rows, f"{slugify(name)}_move")
    lines = [
        "[gd_resource type=\"SpriteFrames\" load_steps=2 format=3]",
        "",
        f'[ext_resource type="Texture2D" path="{res_rel}" id="1_sheet"]',
        "",
    ]
    for row in range(rows):
        for col in range(cols):
            sid = f"AtlasTexture_{col}_{row}"
            lines.extend(
                [
                    f'[sub_resource type="AtlasTexture" id="{sid}"]',
                    "atlas = ExtResource(\"1_sheet\")",
                    f"region = Rect2({col * cell}, {row * cell}, {cell}, {cell})",
                    "",
                ]
            )
    load_steps = 2 + cols * rows
    lines[0] = f'[gd_resource type="SpriteFrames" load_steps={load_steps} format=3]'
    lines.append("[resource]")
    for i, anim in enumerate(animations):
        # First animation opens on the `animations = [` line, exactly as
        # the old single-animation output did (`animations = [{`).
        lines.append("animations = [{" if i == 0 else "{")
        lines.append('"frames": [')
        for frame_idx, duration in zip(anim["frames"], anim["durations"]):
            col, row = frame_idx % cols, frame_idx // cols
            lines.append("{")
            lines.append(f'"duration": {float(duration)!r},')
            lines.append(f'"texture": SubResource("AtlasTexture_{col}_{row}")')
            lines.append("},")
        # Strip the trailing comma from the last frame dict: the previous
        # guard compared lines[-1] to "," but the line is "}," (M20), so it
        # never fired and every emitted resource ended with "}," before "],".
        if lines[-1] == "},":
            lines[-1] = "}"
        lines.extend(
            [
                "],",
                '"loop": true,',
                f'"name": &"{anim["name"]}",',
                f'"speed": {speed}',
                # The single-animation default must close exactly like the
                # old output: "}]" on one line, then a trailing blank line.
                "}," if i < len(animations) - 1 else "}]",
            ]
        )
    lines.append("")
    return "\n".join(lines)


def forge_sprite_package(
    brief: str,
    name: str = "character",
    output_root: str | Path | None = None,
    cols: int = SPRITE_COLS,
    rows: int = SPRITE_ROWS,
    cell: int = SPRITE_CELL,
    frame_speed: float = 6.0,
    backend: str = "auto",
    seed: int | None = None,
    palette: dict | None = None,
    cfg: FoundryConfig | None = None,
    animations: list[dict] | None = None,
) -> dict:
    """Brief -> chroma-key sheet -> normalized atlas + normal/spec + SpriteFrames.

    ``animations`` is an optional list of animation tags (see
    :func:`build_sprite_animations`); None means one default tag
    covering every frame at 1.0 — the old single ``{slug}_move``
    output, byte-identical. The manifest always carries an
    ``animations`` array with the resolved records.
    """
    c = cfg or FoundryConfig()
    # Clamp the caller-controlled grid before any pixel allocation: the
    # normalisation canvas is cell*cols by cell*rows (M36).
    cols, rows, cell = clamp_sprite_grid(cols, rows, cell)
    final_seed = int(seed) if seed is not None else int.from_bytes(
        hashlib.sha256(f"{name}:{brief}".encode("utf-8")).digest()[:4], "big"
    ) % 100_000
    slug = slugify(name)
    out_dir = resolve_output(output_root, f"{slug}_sprites")
    raw_dir = out_dir / "raw"
    sprite_dir = out_dir / "sprites"
    res_dir = out_dir / "resources"
    for d in (raw_dir, sprite_dir, res_dir):
        d.mkdir(parents=True, exist_ok=True)

    palette = palette or expand_brief_via_local_llm(slug.replace("_", " ").title(), brief, brief, cfg=c)
    prompt = f"2.5D game sprite sheet, {slug.replace('_', ' ')}, {brief}, {cols}x{rows} grid of animation frames"
    raw_path = raw_dir / f"{slug}_sheet_raw.png"
    gen = generate_image(
        prompt=prompt,
        output_path=raw_path,
        width=cols * cell,
        height=rows * cell,
        backend=backend,
        seed=final_seed,
        chroma_key=True,
        palette=palette,
        cfg=c,
    )

    with Image.open(raw_path) as im:
        normalized = _normalize_grid(im.convert("RGBA"), cols, rows, cell)
    sheet_path = sprite_dir / f"{slug}_sheet.png"
    normalized.save(sheet_path, format="PNG", compress_level=PNG_COMPRESS_LEVEL)
    normal_img, spec_img = sobel_normal_and_spec(normalized, strength=2.4, spec_power=1.35, spec_gain=1.4)
    normal_path = sprite_dir / f"{slug}_sheet_n.png"
    spec_path = sprite_dir / f"{slug}_sheet_s.png"
    normal_img.save(normal_path, format="PNG", compress_level=PNG_COMPRESS_LEVEL)
    spec_img.save(spec_path, format="PNG", compress_level=PNG_COMPRESS_LEVEL)

    frames_dir = sprite_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    frame_files: list[str] = []
    for row in range(rows):
        for col in range(cols):
            fp = frames_dir / f"{slug}_f{len(frame_files):02d}.png"
            normalized.crop((col * cell, row * cell, (col + 1) * cell, (row + 1) * cell)).save(fp, format="PNG", compress_level=PNG_COMPRESS_LEVEL)
            frame_files.append(fp.relative_to(out_dir).as_posix())

    # M9: the sheet path is relative to the .tres file (the PR #1 pattern).
    # The old code emitted res://generated_bundles/... which dangles in
    # any consuming project — generated_bundles/ is gitignored and does
    # not exist there (TacPlanShooter vendored the pack byte-identical and
    # dropped the submodule, so a forged pack arrived with a dangling
    # sheet reference). A path relative to the .tres file works whether
    # the output lives inside the vault or in a caller-supplied staging
    # dir, because the sheet and the .tres always ship in the same pack.
    res_rel = Path(os.path.relpath(sheet_path, res_dir)).as_posix()
    tres = res_dir / f"{slug}_sprite_frames.tres"
    anim_records = build_sprite_animations(animations, cols * rows, f"{slug}_move")
    # R21 (m15 slice 2): the .tres is a text deliverable — write it
    # atomically so an interrupted forge leaves the previous file intact.
    atomic_write_text(
        tres, _sprite_frames_resource(res_rel, slug, cols, rows, cell, frame_speed, anim_records)
    )

    manifest = {
        "status": "ok",
        "name": slug,
        "brief": brief,
        "sprite_sheet": sheet_path.relative_to(out_dir).as_posix(),
        "normal_map": normal_path.relative_to(out_dir).as_posix(),
        "specular_map": spec_path.relative_to(out_dir).as_posix(),
        "sprite_frames": tres.relative_to(out_dir).as_posix(),
        "frames": frame_files,
        "grid": {"cols": cols, "rows": rows, "cell": cell},
        "frame_speed": frame_speed,
        "animations": anim_records,
        "seed": final_seed,
        "image_source": gen["source"],
        "palette": palette,
        "output_dir": str(out_dir),
        "files": [
            {"path": fp.relative_to(out_dir).as_posix(), "sha256": sha256_of(fp)}
            for fp in sorted(out_dir.rglob("*"))
            if fp.is_file() and fp.name != "pack_manifest.json"
        ],
    }
    # L2: when the sheet came from the Diffusers backend, the pack
    # manifest records the exact weights it was forged against
    # (model + pinned revision + weight digest), so the run is
    # reproducible against those weights. Other backends carry no
    # model provenance keys, so their manifests are unchanged.
    if any(k in gen for k in ("model_id", "model_revision", "weight_digest")):
        manifest["image_model"] = {
            k: gen[k]
            for k in ("model_id", "model_revision", "weight_digest")
            if k in gen
        }
    # Manifest self-hash rule (M19): a manifest cannot record a hash of
    # itself — writing the entry changes the file being hashed, so the
    # recorded sha256 could never match the file on disk. The manifest's
    # own entry is therefore listed with "self": true and no sha256;
    # verifiers must skip hash-checking that entry. Every other entry
    # carries a sha256 that verifies against the file on disk. The same
    # rule applies to forge_manifest.json in forge_pipeline. The file is
    # excluded from the scan above (rather than filtered after the fact)
    # because a stale pack_manifest.json may already exist in the output
    # directory when several sprite packages share it.
    manifest["files"].append({"path": "pack_manifest.json", "self": True})
    # file_count is set BEFORE writing: the original code assigned it after
    # write_text, so the file on disk never contained the key at all.
    manifest["file_count"] = len(manifest["files"])
    # R21 (m15 slice 2): pack_manifest.json is a JSON deliverable — write
    # it atomically so an interrupted forge leaves the previous one intact.
    atomic_write_text(out_dir / "pack_manifest.json", json.dumps(manifest, indent=2) + "\n")
    return manifest


# ---------------------------------------------------------------------------
# Backgrounds, splash screens, UI kit
# ---------------------------------------------------------------------------

def forge_backgrounds(
    brief: str,
    output_root: str | Path | None = None,
    backend: str = "auto",
    seed: int | None = None,
    palette: dict | None = None,
    cfg: FoundryConfig | None = None,
    specs: list[dict] | None = None,
) -> dict:
    c = cfg or FoundryConfig()
    out_dir = resolve_output(output_root, "forge_backgrounds")
    out_dir.mkdir(parents=True, exist_ok=True)
    specs = specs or [
        {"name": "phone_title", "width": 1080, "height": 1920},
        {"name": "phone_menu", "width": 1080, "height": 1920},
        {"name": "feature_graphic", "width": 1024, "height": 500},
        {"name": "tablet_title", "width": 1600, "height": 2560},
    ]
    records = []
    for idx, spec in enumerate(specs):
        name = slugify(spec.get("name", f"background_{idx}"))
        w = min(2560, max(256, int(spec.get("width", 1080))))
        h = min(2560, max(256, int(spec.get("height", 1920))))
        # m13/P45: the per-background seed is the base seed plus the
        # index, added ONCE. The old form added idx twice on the
        # default path — (1000 + idx) + idx — so the default seeds
        # were 1000, 1002, 1004, 1006 instead of 1000..1003. An
        # explicit seed was already base + idx and is unchanged.
        final_seed = (seed if seed is not None else 1000) + idx
        gen = generate_image(
            prompt=f"{spec.get('prompt', name.replace('_', ' '))} background, {brief}",
            output_path=out_dir / f"{name}.png",
            width=w,
            height=h,
            backend=backend,
            seed=final_seed,
            chroma_key=False,
            palette=palette,
            cfg=c,
        )
        records.append({"name": name, **gen})
    # R21 (m15 slice 2): pack_manifest.json is a JSON deliverable.
    atomic_write_text(
        out_dir / "pack_manifest.json",
        json.dumps({"status": "ok", "backgrounds": records}, indent=2) + "\n",
    )
    return {"status": "ok", "output_dir": str(out_dir), "backgrounds": records}


def _splash_scene_text() -> str:
    """Loadable splash scene for a forged splash pack.

    A full-rect TextureRect showing splash_phone.png with
    STRETCH_KEEP_ASPECT_COVERED (stretch_mode 5): the art covers any
    phone/tablet aspect without letterboxing or distortion. The path is
    relative to the scene file, which ships in the same directory as the
    PNGs. No uid: Godot assigns one on import, so two packs never clash.
    No script is attached — the consuming project wires the advance (see
    the SceneTransition template below).
    """
    return """[gd_resource type="PackedScene" load_steps=2 format=3]

[ext_resource type="Texture2D" path="splash_phone.png" id="1_splash"]

[node name="Splash" type="Control"]
layout_mode = 3
anchors_preset = 15
anchor_right = 1.0
anchor_bottom = 1.0

[node name="Art" type="TextureRect" parent="."]
layout_mode = 1
anchors_preset = 15
anchor_right = 1.0
anchor_bottom = 1.0
texture = ExtResource("1_splash")
expand_mode = 1
stretch_mode = 5
"""


def _scene_transition_script() -> str:
    """SceneTransition autoload template.

    Register it as an autoload named "SceneTransition" in Project
    Settings, then call SceneTransition.change_scene("res://...") from
    the splash (or anywhere). The next scene loads on a background
    thread via ResourceLoader.load_threaded_request, so the splash stays
    responsive while the heavy scene streams in, and the swap happens
    only once the load reports THREAD_LOAD_LOADED.
    """
    return """# SceneTransition - autoload template emitted by forge_splash_screens.
# Register this file as an autoload named "SceneTransition", then call
# SceneTransition.change_scene("res://path/to/next.tscn"). The next
# scene loads on a background thread; the swap happens on load.
extends Node

signal scene_loaded(path: String)

var _loading_path := ""
var _progress: Array = []


func change_scene(path: String) -> void:
\tif _loading_path != "":
\t\tpush_warning("SceneTransition: already loading %s" % _loading_path)
\t\treturn
\t_loading_path = path
\t_progress = []
\tvar err := ResourceLoader.load_threaded_request(path)
\tif err != OK:
\t\tpush_error("SceneTransition: load_threaded_request failed for %s (%s)" % [path, err])
\t\t_loading_path = ""
\t\treturn
\tset_process(true)


func _ready() -> void:
\tset_process(false)


func _process(_delta: float) -> void:
\tif _loading_path == "":
\t\treturn
\tvar status := ResourceLoader.load_threaded_get_status(_loading_path, _progress)
\tmatch status:
\t\tResourceLoader.THREAD_LOAD_LOADED:
\t\t\tvar path := _loading_path
\t\t\tvar packed := ResourceLoader.load_threaded_get(path)
\t\t\t_loading_path = ""
\t\t\tset_process(false)
\t\t\tif packed is PackedScene:
\t\t\t\tget_tree().change_scene_to_packed(packed)
\t\t\t\tscene_loaded.emit(path)
\t\t\telse:
\t\t\t\tpush_error("SceneTransition: %s is not a PackedScene" % path)
\t\tResourceLoader.THREAD_LOAD_FAILED:
\t\t\tpush_error("SceneTransition: threaded load failed for %s" % _loading_path)
\t\t\t_loading_path = ""
\t\t\tset_process(false)
\t\tResourceLoader.THREAD_LOAD_INVALID_RESOURCE:
\t\t\tpush_error("SceneTransition: invalid resource %s" % _loading_path)
\t\t\t_loading_path = ""
\t\t\tset_process(false)
\t\t_:
\t\t\tpass
"""


def forge_splash_screens(
    brief: str,
    output_root: str | Path | None = None,
    backend: str = "auto",
    seed: int | None = None,
    palette: dict | None = None,
    cfg: FoundryConfig | None = None,
) -> dict:
    c = cfg or FoundryConfig()
    out_dir = resolve_output(output_root, "forge_splash")
    out_dir.mkdir(parents=True, exist_ok=True)
    specs = [
        {"name": "splash_phone", "width": 1080, "height": 1920, "chroma": False},
        {"name": "android12_splash_mask", "width": 1152, "height": 1152, "chroma": False},
        {"name": "splash_icon_512", "width": 512, "height": 512, "chroma": True},
        {"name": "social_preview", "width": 1200, "height": 630, "chroma": False},
    ]
    records = []
    for idx, spec in enumerate(specs):
        final_seed = (seed if seed is not None else 2000 + idx) + idx
        gen = generate_image(
            prompt=f"{spec['name'].replace('_', ' ')} centered emblem, {brief}",
            output_path=out_dir / f"{spec['name']}.png",
            width=spec["width"],
            height=spec["height"],
            backend=backend,
            seed=final_seed,
            chroma_key=spec["chroma"],
            palette=palette,
            cfg=c,
        )
        records.append({"name": spec["name"], **gen})
    # M15: the pack is not loadable as a splash without a scene — emit a
    # splash scene (TextureRect, KEEP_ASPECT_COVERED) plus the
    # SceneTransition autoload template that advances past it with a
    # threaded load. Records carry "source": "forge" because
    # forge_pipeline's manifest comprehension reads s["source"].
    scene_path = out_dir / "splash_scene.tscn"
    # R21 (m15 slice 2): the scene + transition + manifest are text/JSON
    # deliverables — write them atomically so an interrupted forge leaves
    # the previous files intact.
    atomic_write_text(scene_path, _splash_scene_text())
    records.append({"name": "splash_scene", "source": "forge", "path": str(scene_path), "sha256": sha256_of(scene_path)})
    trans_path = out_dir / "scene_transition.gd"
    atomic_write_text(trans_path, _scene_transition_script())
    records.append({"name": "scene_transition", "source": "forge", "path": str(trans_path), "sha256": sha256_of(trans_path)})
    atomic_write_text(
        out_dir / "pack_manifest.json",
        json.dumps({"status": "ok", "splash": records}, indent=2) + "\n",
    )
    return {"status": "ok", "output_dir": str(out_dir), "splash": records}


def _theme_color(rgb: tuple[int, int, int], alpha: float, scale: float = 1.0) -> str:
    """Format a 0-255 RGB tuple + alpha as a Godot Color string.

    ``scale`` darkens/lightens the color before formatting (the kit theme
    derives its dark slate from the palette's secondary color).
    """
    def fmt(v: float) -> str:
        v = round(v, 6)
        return str(int(v)) if v == int(v) else repr(v)

    r, g, b = (min(255, max(0, round(c * scale))) for c in rgb)
    return f"{fmt(r / 255)}, {fmt(g / 255)}, {fmt(b / 255)}, {fmt(alpha)}"


def _ui_kit_demo_scene() -> str:
    """Demo scene for a forged UI kit: a NinePatchRect frame using the
    kit's panel art, under the kit's Theme. Paths are relative to the
    scene file, which ships in the same directory as the theme and the
    PNGs. No uid: Godot assigns one on import, so two kits never clash.
    """
    return """[gd_resource type="PackedScene" load_steps=3 format=3]

[ext_resource type="Theme" path="forge_ui_theme.tres" id="1_theme"]
[ext_resource type="Texture2D" path="panel_640x360.png" id="2_panel"]

[node name="UiKitDemo" type="Control"]
layout_mode = 3
anchors_preset = 15
anchor_right = 1.0
anchor_bottom = 1.0
theme = ExtResource("1_theme")

[node name="Panel" type="NinePatchRect" parent="."]
layout_mode = 1
anchors_preset = 15
anchor_right = 1.0
anchor_bottom = 1.0
texture = ExtResource("2_panel")
patch_margin_left = 28
patch_margin_top = 28
patch_margin_right = 28
patch_margin_bottom = 28

[node name="Button" type="Button" parent="."]
layout_mode = 1
anchors_preset = 8
anchor_left = 0.5
anchor_top = 0.5
anchor_right = 0.5
anchor_bottom = 0.5
offset_left = -90.0
offset_top = -22.0
offset_right = 90.0
offset_bottom = 22.0
text = "Forge UI Kit"
"""


def forge_ui_kit(
    brief: str,
    output_root: str | Path | None = None,
    backend: str = "auto",
    seed: int | None = None,
    palette: dict | None = None,
    cfg: FoundryConfig | None = None,
) -> dict:
    c = cfg or FoundryConfig()
    out_dir = resolve_output(output_root, "forge_ui_kit")
    out_dir.mkdir(parents=True, exist_ok=True)
    pal = palette or expand_brief_via_local_llm("UI Kit", brief, brief, cfg=c)
    accent = hex_to_rgb(pal["accent"])
    secondary = hex_to_rgb(pal["secondary"])
    highlight = hex_to_rgb(pal["highlight"])

    sheets = {
        "buttons_4state": render_button_sheet(accent, secondary, highlight),
    }
    panel = Image.new("RGBA", (640, 360), (0, 0, 0, 0))
    d = ImageDraw.Draw(panel)
    d.rounded_rectangle((12, 12, 628, 348), radius=28, fill=(*secondary, 230), outline=(*accent, 255), width=6)
    d.rounded_rectangle((36, 36, 604, 96), radius=12, fill=(*accent, 210))
    sheets["panel_640x360"] = panel

    records = []
    for name, img in sheets.items():
        fp = out_dir / f"{name}.png"
        img.save(fp, format="PNG", compress_level=PNG_COMPRESS_LEVEL)
        records.append({"name": name, "path": str(fp), "sha256": sha256_of(fp)})

    gen = generate_image(
        prompt=f"mobile game UI icon set, {brief}",
        output_path=out_dir / "icons_ai_sheet.png",
        width=1024,
        height=1024,
        backend=backend,
        seed=seed if seed is not None else 3000,
        chroma_key=True,
        palette=pal,
        cfg=c,
    )
    records.append({"name": "icons_ai_sheet", **gen})
    # M13: emit a loadable Theme .tres reusing bootstrap_vault's theme
    # builder (StyleBoxFlat buttons + a nine-patch StyleBoxTexture panel
    # using the kit's real panel art), plus a demo scene showing the
    # NinePatchRect frame. A Theme resource cannot contain a NinePatchRect
    # node, so the scene is how the nine-patch part ships loadable.
    # M41: the magenta icon_set_placeholder is gone — no dummy art ships
    # in the kit anymore. If a kit needs an icon sheet and none exists,
    # the manifest simply has no icon entry instead of a magenta diamond.
    theme_colors = {
        "panel_bg": _theme_color(secondary, 0.94, scale=0.35),
        "panel_border": _theme_color(accent, 1.0),
        "btn_normal_bg": _theme_color(secondary, 1.0, scale=0.5),
        "btn_normal_border": _theme_color(accent, 1.0),
        "btn_hover_bg": _theme_color(secondary, 1.0, scale=0.75),
        "btn_hover_border": _theme_color(highlight, 1.0),
        "btn_pressed_bg": _theme_color(highlight, 0.2),
        "btn_pressed_border": _theme_color(highlight, 1.0),
        "font_hover_color": _theme_color(highlight, 1.0),
        "font_pressed_color": _theme_color(highlight, 1.0),
    }
    theme_path = out_dir / "forge_ui_theme.tres"
    # R21 (m15 slice 2): the theme, demo scene and manifest are text/JSON
    # deliverables — write them atomically so an interrupted forge leaves
    # the previous files intact.
    atomic_write_text(
        theme_path,
        build_theme_tres(colors=theme_colors, panel_texture="panel_640x360.png"),
    )
    records.append({"name": "forge_ui_theme", "path": str(theme_path), "sha256": sha256_of(theme_path)})
    demo_path = out_dir / "ui_kit_demo.tscn"
    atomic_write_text(demo_path, _ui_kit_demo_scene())
    records.append({"name": "ui_kit_demo", "path": str(demo_path), "sha256": sha256_of(demo_path)})
    atomic_write_text(
        out_dir / "pack_manifest.json",
        json.dumps({"status": "ok", "ui": records, "palette": pal}, indent=2) + "\n",
    )
    return {"status": "ok", "output_dir": str(out_dir), "ui": records}


def run_self_test() -> dict:
    import tempfile

    with tempfile.TemporaryDirectory(prefix="image_forge_selftest_", dir=ROOT) as tmp:
        plan = plan_assets("self test brief", "SelfTest", "tactical")
        assert plan["sprites"] and plan["backgrounds"]
        sprite = forge_sprite_package(
            "self test sprite", "test_unit", output_root=tmp, backend="procedural", seed=7
        )
        assert sprite["file_count"] >= 8
        assert Path(sprite["output_dir"], "pack_manifest.json").is_file()
        bg = forge_backgrounds("self test", output_root=tmp, backend="procedural", seed=7)
        assert len(bg["backgrounds"]) == 4
        sp = forge_splash_screens("self test", output_root=tmp, backend="procedural", seed=7)
        assert len(sp["splash"]) >= 4
        assert {r["name"] for r in sp["splash"]} >= {"splash_scene", "scene_transition"}
        ui = forge_ui_kit("self test", output_root=tmp, backend="procedural", seed=7)
        assert len(ui["ui"]) >= 4
    return {
        "status": "ok",
        "self_test": "passed",
        "backends": ["comfyui", "api", "diffusers", "procedural"],
        "env_vars": ["COMFYUI_URL", "COMFYUI_CHECKPOINT", "IMAGE_API_URL", "IMAGE_API_KEY", "IMAGE_API_MODEL", "LOCAL_DIFFUSERS_MODEL", "LOCAL_DIFFUSERS_REVISION"],
    }


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Godot asset forge image/asset planning agent.")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--plan", action="store_true")
    parser.add_argument("--brief", default="")
    parser.add_argument("--app", default="SovereignApp")
    parser.add_argument("--genre", default="tactical")
    parser.add_argument("--backend", default="auto")
    args = parser.parse_args()
    if args.self_test:
        print(json.dumps(run_self_test(), indent=2))
        return 0
    if args.plan:
        print(json.dumps(plan_assets(args.brief, args.app, args.genre), indent=2))
        return 0
    parser.error("Provide --self-test or --plan")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
