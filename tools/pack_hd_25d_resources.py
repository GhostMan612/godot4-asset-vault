# As Above, So Below. As Within, So Without.
# The Future Dictates the Past and the Past is Always Present.
"""Regenerate the HD 2.5D CanvasTexture / SpriteFrames / TileSet resources.

Provenance (M17): the `.tres` files listed below were committed on 25 Nov 2026
with no checked-in generator. This tool is that generator: every value it
emits is transcribed from the committed files and the committed art, so a
re-run reproduces the committed files byte-identically (verify with
``git status`` / ``git diff`` after running -- a clean tree is the pass).

What is data, not derivation:
- The TileSet collision sets (7 of 16 cells) are hand-authored design data.
  They are NOT derivable from the tileset PNGs: all 16 cells of both
  tilesets are fully opaque, so no alpha test can pick the 7 solid tiles.
- The SpriteFrames animation rosters (names, speeds, loop flags) are
  hand-authored design data transcribed from the committed `.tres` files.
- The sheet PNGs themselves (diffuse / normal / specular) are pre-existing
  art; this tool writes only the `.tres` resources that point at them.

Sovereign Nodes HD canvases use ``res://`` paths and shininess 0.5;
TacPlanShooter HD canvases use paths relative to ``materials/`` and
shininess 0.45. Both shapes are reproduced exactly as committed.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

CELL = 256
COLS = 4
ROWS = 4

# (canvas .tres relpath, diffuse texture path as written in the file, shininess)
CANVASES = [
    # Sovereign Nodes HD -- res:// paths, shininess 0.5.
    (
        "sovereign_nodes_hd/materials/archive_25d_tileset_canvas.tres",
        "res://sovereign_nodes_hd/tilesets/archive_25d_tileset.png",
        0.5,
    ),
    (
        "sovereign_nodes_hd/materials/archive_props_vfx_25d_sheet_canvas.tres",
        "res://sovereign_nodes_hd/sprites/archive_props_vfx_25d_sheet.png",
        0.5,
    ),
    (
        "sovereign_nodes_hd/materials/characters_defects_25d_sheet_canvas.tres",
        "res://sovereign_nodes_hd/sprites/characters_defects_25d_sheet.png",
        0.5,
    ),
    # TacPlanShooter HD -- paths relative to materials/, shininess 0.45.
    (
        "tacplanshooter_hd/materials/env_props_drones_25d_sheet_canvas.tres",
        "../sprites/env_props_drones_25d_sheet.png",
        0.45,
    ),
    (
        "tacplanshooter_hd/materials/spacegrunts_25d_expansion_tileset_canvas.tres",
        "../tilesets/spacegrunts_25d_expansion_tileset.png",
        0.45,
    ),
    (
        "tacplanshooter_hd/materials/spacegrunts_25d_tileset_canvas.tres",
        "../tilesets/spacegrunts_25d_tileset.png",
        0.45,
    ),
    (
        "tacplanshooter_hd/materials/hostiles_25d_sheet_canvas.tres",
        "../sprites/hostiles_25d_sheet.png",
        0.45,
    ),
    (
        "tacplanshooter_hd/materials/operators_25d_sheet_canvas.tres",
        "../sprites/operators_25d_sheet.png",
        0.45,
    ),
    (
        "tacplanshooter_hd/materials/props_vfx_25d_sheet_canvas.tres",
        "../sprites/props_vfx_25d_sheet.png",
        0.45,
    ),
    (
        "tacplanshooter_hd/materials/operators_pointman_breacher_anim_canvas.tres",
        "../sprites/operators_pointman_breacher_anim.png",
        0.45,
    ),
    (
        "tacplanshooter_hd/materials/operators_recon_shield_anim_canvas.tres",
        "../sprites/operators_recon_shield_anim.png",
        0.45,
    ),
]

# (tileset .tres relpath, canvas path as written in the file,
#  TileSetAtlasSource id, resource_name, [(col, row), ...] solid tiles)
# Solid tiles are row-major in the file and get the OccluderPolygon2D
# sub-resources in that order; every other cell is a plain tile.
TILESETS = [
    (
        "sovereign_nodes_hd/resources/archive_25d_tileset.tres",
        "res://sovereign_nodes_hd/materials/archive_25d_tileset_canvas.tres",
        "TileSetAtlasSource_archive",
        "SovereignArchive25D",
        [(0, 0), (1, 0), (2, 0), (0, 1), (1, 1), (2, 1), (3, 1)],
    ),
    (
        "tacplanshooter_hd/resources/spacegrunts_25d_tileset.tres",
        "../materials/spacegrunts_25d_tileset_canvas.tres",
        "TileSetAtlasSource_25d",
        "SpaceGrunts25D",
        [(0, 0), (1, 0), (2, 0), (0, 1), (1, 1), (2, 1), (3, 1)],
    ),
]

# (frames .tres relpath, canvas path as written in the file,
#  [(anim name, speed, loop, [(col, row), ...]), ...])
# Cells are row-major across the 4x4 sheet; single-frame animations use
# one cell, multi-frame animations list their cells in play order.
FRAMES = [
    (
        "sovereign_nodes_hd/resources/archive_props_vfx_frames.tres",
        "res://sovereign_nodes_hd/materials/archive_props_vfx_25d_sheet_canvas.tres",
        [
            ("sovereign_node", 1.0, False, [(0, 0)]),
            ("ancestor_sarcophagus", 1.0, False, [(1, 0)]),
            ("archive_desk", 1.0, False, [(2, 0)]),
            ("record_chest", 1.0, False, [(3, 0)]),
            ("floor_brazier", 1.0, False, [(0, 1)]),
            ("astrolabe_chronometer", 1.0, False, [(1, 1)]),
            ("ancestor_gravestone", 1.0, False, [(2, 1)]),
            ("warrant_seal", 1.0, False, [(3, 1)]),
            ("signet_key", 1.0, False, [(0, 2)]),
            ("parchment_scroll", 1.0, False, [(1, 2)]),
            ("oil_lantern", 1.0, False, [(2, 2)]),
            ("shattered_hourglass", 1.0, False, [(3, 2)]),
            ("vfx_sealing_energy", 1.0, True, [(0, 3)]),
            ("vfx_spectral_wail", 1.0, True, [(1, 3)]),
            ("vfx_temporal_fracture", 1.0, True, [(2, 3)]),
            ("vfx_mist_cloud", 1.0, True, [(3, 3)]),
        ],
    ),
    (
        "sovereign_nodes_hd/resources/characters_defects_frames.tres",
        "res://sovereign_nodes_hd/materials/characters_defects_25d_sheet_canvas.tres",
        [
            (f"{who}_{pose}", 6.0, pose != "sealed", [(col, row)])
            for row, who in enumerate(
                ["archivist", "graver", "obituary_wailer", "contract_breacher"]
            )
            for col, pose in enumerate(["idle", "move", "attack", "sealed"])
        ],
    ),
    (
        "tacplanshooter_hd/resources/pointman_breacher_anim_frames.tres",
        "../materials/operators_pointman_breacher_anim_canvas.tres",
        [
            ("pointman_walk", 8.0, True, [(c, 0) for c in range(4)]),
            ("pointman_shoot", 12.0, False, [(c, 1) for c in range(4)]),
            ("breacher_walk", 7.5, True, [(c, 2) for c in range(4)]),
            ("breacher_shoot", 10.0, False, [(c, 3) for c in range(4)]),
        ],
    ),
    (
        "tacplanshooter_hd/resources/recon_shield_anim_frames.tres",
        "../materials/operators_recon_shield_anim_canvas.tres",
        [
            ("recon_walk", 9.0, True, [(c, 0) for c in range(4)]),
            ("recon_shoot", 13.0, False, [(c, 1) for c in range(4)]),
            ("shield_walk", 6.5, True, [(c, 2) for c in range(4)]),
            ("shield_shoot", 10.0, False, [(c, 3) for c in range(4)]),
        ],
    ),
]

FULL_CELL = "PackedVector2Array(-128, -128, 128, -128, 128, 128, -128, 128)"


def _sheet_variants(diffuse: str) -> tuple[str, str, str]:
    base, _, _ = diffuse.rpartition(".png")
    return diffuse, f"{base}_n.png", f"{base}_s.png"


def write_canvas(relpath: str, diffuse: str, shininess: float) -> None:
    diff, norm, spec = _sheet_variants(diffuse)
    content = f"""[gd_resource type="CanvasTexture" load_steps=4 format=3]

[ext_resource type="Texture2D" path="{diff}" id="1_diff"]
[ext_resource type="Texture2D" path="{norm}" id="2_norm"]
[ext_resource type="Texture2D" path="{spec}" id="3_spec"]

[resource]
diffuse_texture = ExtResource("1_diff")
normal_texture = ExtResource("2_norm")
specular_texture = ExtResource("3_spec")
specular_shininess = {shininess}
"""
    (ROOT / relpath).write_text(content, encoding="utf-8")


def write_tileset(relpath: str, canvas: str, source_id: str, resource_name: str,
                  solid: list[tuple[int, int]]) -> None:
    occluders = "\n\n".join(
        f"""[sub_resource type="OccluderPolygon2D" id="OccluderPolygon2D_{i}"]
polygon = {FULL_CELL}"""
        for i in range(len(solid))
    )
    solid_index = {cell: i for i, cell in enumerate(solid)}
    tiles: list[str] = []
    for row in range(ROWS):
        for col in range(COLS):
            lines = [f"{col}:{row}/0 = 0"]
            if (col, row) in solid_index:
                lines.append(f"{col}:{row}/0/physics_layer_0/linear_velocity = Vector2(0, 0)")
                lines.append(f"{col}:{row}/0/physics_layer_0/angular_velocity = 0.0")
                lines.append(
                    f"{col}:{row}/0/physics_layer_0/polygon_0/points = {FULL_CELL}"
                )
                lines.append(
                    f"{col}:{row}/0/occlusion_layer_0/polygon = "
                    f'SubResource("OccluderPolygon2D_{solid_index[(col, row)]}")'
                )
            tiles.append("\n".join(lines))
    load_steps = 1 + len(solid) + 1 + 1
    content = f"""[gd_resource type="TileSet" load_steps={load_steps} format=3]

[ext_resource type="CanvasTexture" path="{canvas}" id="1_canvas"]

{occluders}

[sub_resource type="TileSetAtlasSource" id="{source_id}"]
resource_name = "{resource_name}"
texture = ExtResource("1_canvas")
texture_region_size = Vector2i({CELL}, {CELL})
{chr(10).join(tiles)}

[resource]
tile_size = Vector2i({CELL}, {CELL})
occlusion_layer_0/light_mask = 1
physics_layer_0/collision_layer = 1
physics_layer_0/collision_mask = 0
sources/0 = SubResource("{source_id}")
"""
    (ROOT / relpath).write_text(content, encoding="utf-8")


def write_frames(relpath: str, canvas: str,
                 animations: list[tuple[str, float, bool, list[tuple[int, int]]]]) -> None:
    # Sub-resources are emitted row-major (row 0 left-to-right, then row 1, ...),
    # matching the committed files; a plain tuple sort would be column-major.
    cells = sorted({cell for _, _, _, frames in animations for cell in frames},
                   key=lambda cell: (cell[1], cell[0]))
    sub_blocks = "\n\n".join(
        f"""[sub_resource type="AtlasTexture" id="AtlasTexture_{col}_{row}"]
atlas = ExtResource("1_canvas")
region = Rect2({col * CELL}, {row * CELL}, {CELL}, {CELL})"""
        for col, row in cells
    )
    anim_texts = []
    for name, speed, loop, frames in animations:
        frame_texts = ", ".join(
            f'{{\n"duration": 1.0,\n"texture": SubResource("AtlasTexture_{col}_{row}")\n}}'
            for col, row in frames
        )
        anim_texts.append(
            f"""{{
"frames": [{frame_texts}],
"loop": {str(loop).lower()},
"name": &"{name}",
"speed": {speed}
}}"""
        )
    load_steps = 1 + len(cells) + 1
    content = f"""[gd_resource type="SpriteFrames" load_steps={load_steps} format=3]

[ext_resource type="CanvasTexture" path="{canvas}" id="1_canvas"]

{sub_blocks}

[resource]
animations = [{", ".join(anim_texts)}]
"""
    (ROOT / relpath).write_text(content, encoding="utf-8")


def main() -> int:
    for relpath, diffuse, shininess in CANVASES:
        write_canvas(relpath, diffuse, shininess)
        print(f"PACKED: {relpath}")
    for relpath, canvas, source_id, resource_name, solid in TILESETS:
        write_tileset(relpath, canvas, source_id, resource_name, solid)
        print(f"PACKED: {relpath}")
    for relpath, canvas, animations in FRAMES:
        write_frames(relpath, canvas, animations)
        print(f"PACKED: {relpath}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
