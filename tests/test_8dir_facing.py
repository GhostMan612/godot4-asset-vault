"""Direction-table test for the 8-dir billboard sector math (M11).

Mirrors ``tacplanshooter_hd/scripts/sprite3d_8dir_billboard.gd``
``update_facing_for_camera`` exactly: Godot forward is -Z, so a unit with
rotation.y = yaw faces (-sin yaw, -cos yaw) in the XZ plane; the atlas
order (verified visually against the raw art and the packed atlas) is
["S", "SW", "W", "NW", "N", "NE", "E", "SE"]; the frame is the sector of
the camera bearing relative to the unit's facing, bearings measured
clockwise from north (-Z):

    frame = posmod(round((bearing(cam) - bearing(unit)) / 45), 8)

Worked example from the audit: unit facing south, camera southeast ->
frame 7 ("SE"). The old code used (sin yaw, cos yaw) — the exact
negative of Godot forward — and measured from the camera's view
direction, yielding frame 1 for that example.

The test also pins the GDScript to the corrected forward expression, so
a revert of the sign fix fails here rather than silently.
"""

import math
import unittest
from pathlib import Path

ATLAS_ORDER = ["S", "SW", "W", "NW", "N", "NE", "E", "SE"]
ROOT = Path(__file__).resolve().parent.parent


def bearing(direction):
    """Clockwise from north (-Z), in radians. direction is (x, z)."""
    x, z = direction
    return math.atan2(x, -z)


def frame_for_camera(unit_yaw_rad, cam_dir):
    """Mirror of Sprite3D8DirBillboard.update_facing_for_camera."""
    unit_fwd = (-math.sin(unit_yaw_rad), -math.cos(unit_yaw_rad))
    rel = bearing(cam_dir) - bearing(unit_fwd)
    # wrap to [-pi, pi], as wrapf(..., -PI, PI) does in GDScript.
    rel = (rel + math.pi) % (2 * math.pi) - math.pi
    return int(round(math.degrees(rel) / 45.0)) % 8


def compass(bearing_deg):
    """Unit vector (x, z) for a bearing in degrees, clockwise from north."""
    r = math.radians(bearing_deg)
    return (math.sin(r), -math.cos(r))


class Test8DirFacing(unittest.TestCase):
    def test_worked_example(self):
        # Unit facing south (yaw PI), camera southeast -> frame 7 ("SE").
        self.assertEqual(frame_for_camera(math.pi, compass(135)), 7)
        self.assertEqual(ATLAS_ORDER[7], "SE")

    def test_all_eight_camera_positions_facing_south(self):
        # Unit facing south (bearing 180). Camera bearings 0..315 step 45.
        expected = [4, 5, 6, 7, 0, 1, 2, 3]  # N,NE,E,SE,S,SW,W,NW
        for i, cam_bearing in enumerate(range(0, 360, 45)):
            with self.subTest(camera_bearing=cam_bearing):
                self.assertEqual(
                    frame_for_camera(math.pi, compass(cam_bearing)),
                    expected[i],
                )

    def test_all_eight_camera_positions_facing_north(self):
        # Unit facing north (yaw 0): camera bearing maps straight to the
        # atlas order.
        for i, cam_bearing in enumerate(range(0, 360, 45)):
            with self.subTest(camera_bearing=cam_bearing):
                self.assertEqual(
                    frame_for_camera(0.0, compass(cam_bearing)), i
                )

    def test_all_eight_camera_positions_facing_east(self):
        # Unit facing east (yaw -PI/2: forward = (-sin, -cos) = (1, 0)).
        expected = [6, 7, 0, 1, 2, 3, 4, 5]
        for i, cam_bearing in enumerate(range(0, 360, 45)):
            with self.subTest(camera_bearing=cam_bearing):
                self.assertEqual(
                    frame_for_camera(-math.pi / 2, compass(cam_bearing)),
                    expected[i],
                )

    def test_front_and_back(self):
        # Camera directly in front -> frame 0 (front view); directly
        # behind -> frame 4 (back view), for any facing.
        for yaw, facing_bearing in ((0.0, 0), (math.pi, 180),
                                     (-math.pi / 2, 90)):
            with self.subTest(facing=facing_bearing):
                self.assertEqual(
                    frame_for_camera(yaw, compass(facing_bearing)), 0)
                self.assertEqual(
                    frame_for_camera(yaw, compass((facing_bearing + 180) % 360)), 4)

    def test_gdscript_uses_godot_forward(self):
        # Static tie-in: the .gd file must use the corrected forward
        # (-sin, -cos), not the inverted (sin, cos) the audit caught.
        text = (ROOT / "tacplanshooter_hd" / "scripts"
                / "sprite3d_8dir_billboard.gd").read_text()
        self.assertIn("-sin(facing_yaw_rad), -cos(facing_yaw_rad)", text)
        self.assertNotIn(
            "Vector2(sin(facing_yaw_rad), cos(facing_yaw_rad))", text)


if __name__ == "__main__":
    unittest.main()
