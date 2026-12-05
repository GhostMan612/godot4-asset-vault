class_name Sprite3D8DirBillboard
extends Sprite3D

# 8-direction billboard sector math (M11).
#
# Forward convention: Godot forward is -Z. A unit with rotation.y = yaw
# faces (-sin yaw, -cos yaw) in the XZ plane. The atlas order, verified
# visually against the raw art and the packed atlas, is
# ["S", "SW", "W", "NW", "N", "NE", "E", "SE"] — the frame is the sector
# of the camera bearing relative to the unit's facing:
#   frame = posmod(round((bearing(cam) - bearing(unit)) / 45), 8)
# where bearing() is clockwise from north (-Z). Worked example: unit
# facing south, camera southeast -> frame 7 ("SE").
# The old code used (sin yaw, cos yaw) — the exact negative of Godot
# forward — and measured the angle from the camera's view direction,
# yielding frame 1 for that example.

@export var facing_yaw_rad: float = 0.0

func _ready() -> void:
	hframes = 4
	vframes = 2
	billboard = BaseMaterial3D.BILLBOARD_FIXED_Y
	texture_filter = BaseMaterial3D.TEXTURE_FILTER_NEAREST
	alpha_cut = SpriteBase3D.ALPHA_CUT_DISCARD
	alpha_scissor_threshold = 0.5

func update_facing_for_camera(cam: Camera3D, unit_yaw_rad: float) -> void:
	facing_yaw_rad = unit_yaw_rad
	if cam == null:
		return
	# Direction from the unit to the camera: the camera's +Z axis when
	# it looks at the unit.
	var cam_dir := Vector2(cam.global_basis.z.x, cam.global_basis.z.z).normalized()
	# Godot forward is -Z: (-sin yaw, -cos yaw).
	var unit_fwd := Vector2(-sin(facing_yaw_rad), -cos(facing_yaw_rad)).normalized()
	var rel_angle := wrapf(_bearing(cam_dir) - _bearing(unit_fwd), -PI, PI)
	frame = posmod(int(round(rad_to_deg(rel_angle) / 45.0)), 8)

static func _bearing(dir: Vector2) -> float:
	# Clockwise from north (-Z), in radians. dir is (x, z).
	return atan2(dir.x, -dir.y)
