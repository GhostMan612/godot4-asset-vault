#!/usr/bin/env python3
"""Regenerate the version-controlled golden files in ``tests/golden/`` (Q4).

One command (from the repo root)::

    python3 tools/regen_goldens.py

Check without writing (exits 1 if any checked-in golden is stale)::

    python3 tools/regen_goldens.py --check

Regenerate one set only::

    python3 tools/regen_goldens.py --golden shared_image_helpers
    python3 tools/regen_goldens.py --golden asset_budgets

What lives here:

* ``tests/golden/shared_image_helpers.json`` — the expected values for
  ``tests/test_shared_image_helpers.py`` (slug tables, chroma-key and
  normal-map pixels, Sobel PNG hashes, WAV hashes, SpriteFrames text).
  Re-captured from the current production code on every run. A deliberate
  behaviour change is therefore a one-command regenerate plus a diff a
  reviewer can read; an accidental change fails the suite instead.
* ``tests/golden/asset_budgets/`` — PF1's pass/fail fixtures (Q4
  amendment): an over-budget texture, a VRAM-mode violation, a
  within-budget pass control, and an over-threshold BGM WAV, described
  by ``manifest.json``. The linter itself is PF1 (gated on D23, not
  built here); these are data for it, not the linter.
* ``tests/golden/forge_plan_cases.jsonl`` — the R23 golden eval set.
  It is a hand-written eval, NOT re-capturable from code, so this
  script deliberately leaves it alone.

Inputs are mirrored from ``tests/test_shared_image_helpers.py`` (the
test file is the source of truth for the fixture inputs; the golden
file is the source of truth for the expected outputs). The two copies
cross-check each other through the checked-in goldens: if either copy
drifts, the helper tests or ``tests/test_golden_files.py`` (which runs
this script with ``--check``) fails. The script imports no test module
so it can run from a clean checkout with no worktree present.

Stdlib + numpy + Pillow only — the same dependencies as the suite.
No pytest, no new dependency.
"""

import argparse
import hashlib
import io
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import numpy as np
from PIL import Image, ImageDraw

from studio_service.image_utils import (
    chroma_key_and_despill,
    normal_map_from_albedo,
    slugify,
    sobel_normal_and_spec,
    sprite_frames_tres,
    write_wav_mono,
)

GOLDEN_DIR = ROOT / "tests" / "golden"
SHARED_GOLDEN_PATH = GOLDEN_DIR / "shared_image_helpers.json"
BUDGET_DIR = GOLDEN_DIR / "asset_budgets"
BUDGET_MANIFEST_PATH = BUDGET_DIR / "manifest.json"

# --- Fixture inputs, mirrored from tests/test_shared_image_helpers.py ---
# (see the module docstring: the test file owns these inputs).

SLUG_CASES = [
    "Hello World!",
    "  spaced  out  ",
    "",
    "!!!",
    "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "UPPER_snake-Case",
    "tap",
]

CHROMA_INPUT = [
    (255, 0, 255, 255), (200, 30, 200, 255), (10, 200, 30, 255), (255, 0, 255, 255),
    (100, 100, 100, 255), (255, 0, 255, 255), (30, 30, 30, 255), (200, 30, 200, 255),
    (0, 0, 0, 255), (255, 255, 255, 255), (255, 0, 255, 255), (10, 10, 10, 255),
    (180, 60, 180, 255), (255, 0, 255, 255), (90, 90, 200, 255), (255, 0, 255, 255),
]

BOOTSTRAP_ANIMS = [
    ("idle", [(0, 0), (1, 0)], 6.0, True),
    ("aim", [(2, 0)], 6.0, False),
]

THEME_NORMAL_NOTE = (
    "DRIFT (intentional, documented): the old build_theme_packs algorithm "
    "(RGB avg, strength 1.6) was replaced by the canonical L-channel "
    "strength-2 form (NORMAL_MAP_STRENGTH = 2.0). theme_normal_pixels is "
    "the NEW canonical output, not the old algorithm's output."
)

WAV_NOTE = (
    "T1 (Dec 2026): the WAV goldens are the SEEDED-TPDF-dithered outputs. "
    "The pre-dither goldens were raw 0146e7241004f01c / lufs "
    "69510b4615bdd9ff; dither changes every 16-bit frame by design, so the "
    "goldens were regenerated deliberately (same fixture, same writer) — "
    "not silently broken. Determinism still holds: identical input still "
    "yields identical bytes (see tests/test_wav_dither.py)."
)


def _png_sha(im):
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return hashlib.sha256(buf.getvalue()).hexdigest()[:16]


def _sine_samples():
    sr = 44100
    t = np.linspace(0, 0.1, int(sr * 0.1), endpoint=False)
    return (0.5 * np.sin(2 * np.pi * 440 * t)).astype(np.float64), sr


def _gradient_image():
    grad = Image.new("RGB", (6, 6))
    grad.putdata([(x * 40, y * 40, (x + y) * 20) for y in range(6) for x in range(6)])
    return grad


def _sobel_input_image():
    rgba = Image.new("RGBA", (5, 5))
    rgba.putdata(
        [(x * 50, y * 50, 128, 255 if (x + y) % 2 == 0 else 128) for y in range(5) for x in range(5)]
    )
    return rgba


def capture_shared_image_helpers():
    """Re-capture every golden in tests/golden/shared_image_helpers.json."""
    import tools.pack_defect_anim_sheets as pd

    img = Image.new("RGBA", (4, 4))
    img.putdata(CHROMA_INPUT)
    chroma_pixels = [list(p) for p in chroma_key_and_despill(img).getdata()]

    theme_pixels = [list(p) for p in normal_map_from_albedo(_gradient_image()).getdata()]

    rgba = _sobel_input_image()
    n1, s1 = sobel_normal_and_spec(rgba, strength=2.4, spec_power=1.35, spec_gain=1.4)
    n2, s2 = sobel_normal_and_spec(rgba, strength=2.2, spec_power=1.3, spec_gain=1.45, roughness=True)

    sine, sr = _sine_samples()
    with tempfile.TemporaryDirectory() as tmp:
        raw_path = Path(tmp) / "raw.wav"
        write_wav_mono(raw_path, sine, sr)
        wav_raw_sha = hashlib.sha256(raw_path.read_bytes()).hexdigest()[:16]
        lufs_path = Path(tmp) / "lufs.wav"
        write_wav_mono(lufs_path, sine, sr, target_lufs=-16.0)
        wav_lufs_sha = hashlib.sha256(lufs_path.read_bytes()).hexdigest()[:16]

    bootstrap_tres = sprite_frames_tres(
        "res://tacplanshooter/sprites/test_sheet.png", BOOTSTRAP_ANIMS
    )

    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        pd.write_sprite_frames(d, "characters", "archivist", 8.0, 10.0)
        defect_text = (d / "archivist_sprite_frames.tres").read_text(encoding="utf-8")
        defect_tres_sha = hashlib.sha256(defect_text.encode()).hexdigest()

    return {
        "provenance": (
            "Captured from the pre-refactor shared image helpers; "
            "regenerated from current code by tools/regen_goldens.py. "
            "Formerly inline literals in tests/test_shared_image_helpers.py "
            "plus a worktree file — the worktree reference is gone; this "
            "file is the source of truth for the expected values."
        ),
        "notes": {
            "theme_normal_map": THEME_NORMAL_NOTE,
            "wav": WAV_NOTE,
        },
        "slug": {
            "cases": SLUG_CASES,
            "forge": [slugify(c) for c in SLUG_CASES],
            "apk": [slugify(c, fallback="android_app") for c in SLUG_CASES],
            "audio": [slugify(c, fallback="audio", max_len=32) for c in SLUG_CASES],
        },
        "chroma_pixels": chroma_pixels,
        "theme_normal_pixels": theme_pixels,
        "sobel": {
            "defect_png": [_png_sha(n1), _png_sha(s1)],
            "8dir_png": [_png_sha(n2), _png_sha(s2)],
        },
        "wav": {
            "raw_sha": wav_raw_sha,
            "lufs_sha": wav_lufs_sha,
        },
        "bootstrap_tres": bootstrap_tres,
        "defect_tres_sha": defect_tres_sha,
    }


def _texture_import_sidecar(fixture):
    """A realistic Godot 4 texture .import sidecar for one fixture."""
    vram = "true" if fixture["vram_texture"] else "false"
    name = fixture["file"]
    uid = {
        "over-budget-texture": "uid://cq4budget4096a",
        "vram-mode-violation": "uid://cq4vrammode00",
        "within-budget-texture": "uid://cq4within1024",
    }[fixture["id"]]
    return (
        "[remap]\n"
        "\n"
        'importer="texture"\n'
        'type="CompressedTexture2D"\n'
        f'uid="{uid}"\n'
        f'path="res://.godot/imported/{name}.ctex"\n'
        "metadata={\n"
        f'"vram_texture": {vram}\n'
        "}\n"
        "\n"
        "[deps]\n"
        "\n"
        f'source_file="res://tests/golden/asset_budgets/{name}"\n'
        "\n"
        "[params]\n"
        "\n"
        f"compress/mode={fixture['compress_mode']}\n"
        "compress/high_quality=false\n"
        "compress/lossy_quality=0.7\n"
        "compress/hdr_compression=1\n"
        "compress/normal_map=0\n"
        "compress/channel_pack=0\n"
        "mipmaps/generate=false\n"
        "process/fix_alpha_border=true\n"
        "process/premult_alpha=false\n"
        "process/normal_map_invert_y=false\n"
        "process/hdr_as_srgb=false\n"
        "process/size_limit=0\n"
        "detect_3d/compress_to=0\n"
        "svg/scale=1.0\n"
    )


def _checkerboard_png(width, height):
    """Deterministic two-tone checkerboard (512 px squares)."""
    img = Image.new("RGB", (width, height), (32, 64, 32))
    draw = ImageDraw.Draw(img)
    step = 512
    for row in range(0, height, step):
        for col in range(0, width, step):
            if (row // step + col // step) % 2 == 0:
                draw.rectangle([col, row, col + step - 1, row + step - 1], fill=(96, 64, 96))
    return img


def _bgm_wav_bytes(fixture):
    """Deterministic BGM fixture: a pure sine at the manifest's settings."""
    sr = fixture["sample_rate_hz"]
    n = int(sr * fixture["duration_s"])
    t = np.linspace(0, fixture["duration_s"], n, endpoint=False)
    samples = (fixture["amplitude"] * np.sin(2 * np.pi * fixture["frequency_hz"] * t)).astype(
        np.float64
    )
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / fixture["file"]
        write_wav_mono(out, samples, sr)
        return out.read_bytes()


def capture_asset_budgets():
    """Generate the PF1 budget fixtures from asset_budgets/manifest.json.

    Returns {relative path (str) -> bytes} for every fixture file.
    The manifest is the source of truth for the parameters; the binary
    fixtures are derived, never hand-edited.
    """
    manifest = json.loads(BUDGET_MANIFEST_PATH.read_text(encoding="utf-8"))
    generated = {}
    for fixture in manifest["fixtures"]:
        if fixture["kind"] == "texture":
            img = _checkerboard_png(fixture["width_px"], fixture["height_px"])
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            generated[fixture["file"]] = buf.getvalue()
            generated[fixture["sidecar"]] = _texture_import_sidecar(fixture).encode("utf-8")
        elif fixture["kind"] == "audio":
            generated[fixture["file"]] = _bgm_wav_bytes(fixture)
        else:  # pragma: no cover - manifest typo guard
            raise ValueError(f"unknown fixture kind: {fixture['kind']!r}")
    return generated


def _json_bytes(data):
    return (json.dumps(data, indent=2) + "\n").encode("utf-8")


def _capture_all(selected):
    """Return {path -> bytes} for the selected golden set(s)."""
    out = {}
    if selected in ("all", "shared_image_helpers"):
        out[SHARED_GOLDEN_PATH] = _json_bytes(capture_shared_image_helpers())
    if selected in ("all", "asset_budgets"):
        for name, blob in capture_asset_budgets().items():
            out[BUDGET_DIR / name] = blob
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="compare regenerated goldens with the checked-in files; exit 1 if any differ",
    )
    parser.add_argument(
        "--golden",
        choices=["all", "shared_image_helpers", "asset_budgets"],
        default="all",
        help="which golden set to regenerate (default: all)",
    )
    args = parser.parse_args(argv)

    generated = _capture_all(args.golden)
    stale = []
    for path, blob in generated.items():
        rel = path.relative_to(ROOT)
        if args.check:
            if not path.is_file() or path.read_bytes() != blob:
                stale.append(str(rel))
                print(f"STALE {rel}")
            else:
                print(f"OK    {rel}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(blob)
            print(f"wrote {rel} ({len(blob)} bytes)")
    if args.check and stale:
        print(
            "goldens are stale: run `python3 tools/regen_goldens.py"
            + (f" --golden {args.golden}" if args.golden != "all" else "")
            + "` to regenerate, then review the diff"
        )
        return 1
    if args.check:
        print("goldens are up to date")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
