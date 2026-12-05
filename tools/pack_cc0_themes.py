#!/usr/bin/env python3
# ============================================================
# As Above, So Below. As Within, So Without.
# The Future Dictates the Past and the Past is Always Present.
# ============================================================
import json
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "vendor" / "cc0_topdown"
THEMES = ROOT / "themes"
THEME_IDS = ["tactical_compound", "moonbase_lab", "industrial_warehouse", "bank_vault", "ancestral_crypt"]
FLOOR_TILES = 4

# Credit per source pool. Only the floor atlases come from these packs;
# wall/props atlases are procedural (tools/build_theme_packs.py) and must
# never carry a CC0 label (M3).
CREDITS = {
    "superpowers": (
        "sparklinlabs/superpowers-asset-packs (CC0 1.0)",
        "https://github.com/sparklinlabs/superpowers-asset-packs",
    ),
    "dungeon": (
        "seloc0des/godot-dungeon-starter — 0x72 DungeonTileset II (CC0)",
        "https://github.com/seloc0des/godot-dungeon-starter",
    ),
}

# Disjoint source windows per theme, so no two themes share a floor atlas
# (M3: the old pool handed every theme the same first 4 sources).
#   tactical_compound / industrial_warehouse: distinct windows of the
#     superpowers pool (images >= 64x64, >1KB, sorted by path).
#   moonbase_lab: four quadrants of the top-down-shooter tileset sheet.
#   bank_vault / ancestral_crypt: disjoint halves of the dungeon pack's
#     own floor_1..floor_8.png tiles (16x16, CC0 0x72 DungeonTileset II
#     per vendor/cc0_topdown/dungeon/CREDITS.md; the old >1KB filter
#     excluded them and left only 2 sources for both themes).
SUPERPOWERS_WINDOWS = {"tactical_compound": 0, "industrial_warehouse": 4}
DUNGEON_WINDOWS = {"bank_vault": 0, "ancestral_crypt": 4}
TILESET_QUADRANTS = [(0, 0), (144, 0), (0, 144), (144, 144)]
TILESET_QUADRANT_SIZE = 144


def normal_from_albedo(img: Image.Image) -> Image.Image:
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
            nx = max(0, min(255, 128 + (left - r) * 2))
            ny = max(0, min(255, 128 + (u - d) * 2))
            dst[x, y] = (nx, ny, 255, 255)
    return out


def _superpowers_pool() -> list:
    """Vendored superpowers images usable as floor tiles: >1KB and at
    least 64x64, so every tile is a downscale of real art (no tiny
    sprites upscaled into blobs). Sorted by path for determinism."""
    base = SOURCES / "superpowers"
    if not base.exists():
        return []
    pool = []
    for p in sorted(base.rglob("*.png"), key=lambda q: q.as_posix()):
        if p.stat().st_size <= 1024:
            continue
        try:
            w, h = Image.open(p).size
        except Exception:
            continue
        if w >= 64 and h >= 64:
            pool.append(p)
    return pool


def _dungeon_floor_tiles() -> list:
    """The dungeon pack's own floor tiles, floor_1..floor_8.png."""
    base = SOURCES / "dungeon" / "game" / "art"
    if not base.exists():
        return []
    return sorted(base.glob("floor_*.png"), key=lambda p: p.as_posix())


def available_sources(theme_id: str) -> list:
    """Return exactly FLOOR_TILES (path, crop_box|None) pairs for the
    theme, disjoint from every other theme's set. Empty (or short) means
    no verified CC0 floor for this theme — the caller keeps the
    procedural floor instead of stamping a false CC0 label."""
    if theme_id in SUPERPOWERS_WINDOWS:
        pool = _superpowers_pool()
        off = SUPERPOWERS_WINDOWS[theme_id]
        return [(p, None) for p in pool[off:off + FLOOR_TILES]]
    if theme_id == "moonbase_lab":
        sheet = (
            SOURCES / "superpowers" / "top-down-shooter" / "background"
            / "tileset.png"
        )
        if not sheet.is_file():
            return []
        q = TILESET_QUADRANT_SIZE
        return [
            (sheet, (x, y, x + q, y + q)) for x, y in TILESET_QUADRANTS
        ]
    if theme_id in DUNGEON_WINDOWS:
        tiles = _dungeon_floor_tiles()
        off = DUNGEON_WINDOWS[theme_id]
        return [(p, None) for p in tiles[off:off + FLOOR_TILES]]
    return []


def _source_label(path: Path, box) -> str:
    rel = path.relative_to(ROOT).as_posix()
    if box is None:
        return rel
    x0, y0, x1, y1 = box
    return f"{rel}#crop={x0},{y0},{x1},{y1}"


def pack(theme_id: str, sources: list) -> bool:
    if len(sources) < FLOOR_TILES:
        return False
    d = THEMES / theme_id
    sheet = Image.new("RGBA", (256, 64), (0, 0, 0, 255))
    draw = ImageDraw.Draw(sheet)
    for i in range(FLOOR_TILES):
        src_path, box = sources[i]
        src = Image.open(src_path).convert("RGBA")
        if box is not None:
            src = src.crop(box)
        src = src.resize((64, 64), Image.Resampling.NEAREST)
        sheet.paste(src, (i * 64, 0), src)
        draw.rectangle((i * 64, 0, i * 64 + 63, 63), outline=(60, 70, 80, 255), width=1)
    sheet.save(d / "floor_atlas.png")
    normal_from_albedo(sheet).save(d / "floor_atlas_n.png")
    pool = "superpowers" if "superpowers" in sources[0][0].as_posix() else "dungeon"
    credit, url = CREDITS[pool]
    meta_path = d / "theme_meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    # Whole-theme provenance is gone (M3): provenance is per file. Only
    # the floor atlases are CC0; wall/props stay ORIGINAL_PROCEDURAL as
    # recorded by tools/build_theme_packs.py.
    meta.pop("provenance", None)
    meta.pop("credit", None)
    meta.pop("upstream_urls", None)
    files = meta.setdefault("files", {})
    labels = [_source_label(p, b) for p, b in sources]
    files["floor_atlas.png"] = {
        "provenance": "CC0_CURATED",
        "credit": credit,
        "upstream_url": url,
        "sources": labels,
    }
    files["floor_atlas_n.png"] = {
        "provenance": "CC0_CURATED",
        "credit": credit,
        "upstream_url": url,
        "derived_from": "floor_atlas.png",
        "generator": "tools/pack_cc0_themes.py (normal_from_albedo)",
    }
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return True


if __name__ == "__main__":
    for theme_id in THEME_IDS:
        sources = available_sources(theme_id)
        if len(sources) < FLOOR_TILES:
            print(theme_id, "NO VERIFIED CC0 SOURCES — keeping ORIGINAL_PROCEDURAL")
        else:
            print(theme_id, "CC0_SWAPPED" if pack(theme_id, sources) else "SKIPPED")
