# ============================================================
# As Above, So Below. As Within, So Without.
# The Future Dictates the Past and the Past is Always Present.
# ============================================================
class_name ThemeRegistry
extends Object

const DEFAULT_ID: StringName = &"tactical_compound"
const REGISTRY_PATH := "res://themes/registry.json"


static func for_id(id: StringName) -> TilesetTheme:
	var data := _registry()
	var entries: Array = data.get("themes", [])
	var target := String(id)
	var selected := _entry(entries, target)
	if selected.is_empty():
		target = String(DEFAULT_ID)
		selected = _entry(entries, target)
	return _build(target, selected, data.get("textures", {}))


static func ids() -> Array[StringName]:
	var out: Array[StringName] = []
	for entry in _registry().get("themes", []):
		if typeof(entry) == TYPE_DICTIONARY:
			out.append(StringName(String((entry as Dictionary).get("id", ""))))
	if out.is_empty():
		out.append(DEFAULT_ID)
	return out


static func _entry(entries: Array, id: String) -> Dictionary:
	for entry in entries:
		if typeof(entry) == TYPE_DICTIONARY and String((entry as Dictionary).get("id", "")) == id:
			return entry as Dictionary
	return {}


static func _registry() -> Dictionary:
	var f := FileAccess.open(REGISTRY_PATH, FileAccess.READ)
	if f == null:
		var msg := "ThemeRegistry: registry file missing at %s (FileAccess error %d)" % [REGISTRY_PATH, FileAccess.get_open_error()]
		push_error(msg)
		assert(false, msg)
		return {}
	var text := f.get_as_text()
	f.close()
	var parsed: Variant = JSON.parse_string(text)
	if typeof(parsed) != TYPE_DICTIONARY:
		var bad_msg := "ThemeRegistry: registry file at %s is not a JSON object" % REGISTRY_PATH
		push_error(bad_msg)
		assert(false, bad_msg)
		return {}
	return parsed as Dictionary


static func _build(id: String, entry: Dictionary, textures: Dictionary) -> TilesetTheme:
	var t := TilesetTheme.new()
	t.theme_id = StringName(id)
	var floors: Array[Texture2D] = []
	for path in textures.get("floor", []):
		var tex := _tex(String(path))
		if tex != null:
			floors.append(tex)
	t.floor_tiles = floors
	t.floor_normal = _tex(String(textures.get("floor_normal", "")))
	t.wall_top_cap = _tex(String(textures.get("wall_top_cap", "")))
	var faces: Array[Texture2D] = []
	for path in textures.get("wall_face", []):
		var tex := _tex(String(path))
		if tex != null:
			faces.append(tex)
	t.wall_face_variants = faces
	t.wall_normal = _tex(String(textures.get("wall_normal", "")))
	t.wall_ao = _tex(String(textures.get("wall_ao", "")))
	var door_map: Dictionary = textures.get("doors", {})
	var resolved_doors := {}
	for key in door_map.keys():
		resolved_doors[StringName(String(key))] = _tex(String(door_map[key]))
	t.doors = resolved_doors
	t.props_atlas = _tex(String(textures.get("props_atlas", "")))
	var palette: Dictionary = entry.get("palette", {})
	var ambient := {}
	for key in palette.keys():
		var raw: Array = palette[key]
		ambient[String(key)] = Color(float(raw[0]), float(raw[1]), float(raw[2]), float(raw[3]))
	t.ambient_palette = ambient
	return t


static func _tex(path: String) -> Texture2D:
	if path == "":
		var empty_msg := "ThemeRegistry: empty texture path in registry (missing key?)"
		push_error(empty_msg)
		assert(false, empty_msg)
		return null
	if not ResourceLoader.exists(path):
		var missing_msg := "ThemeRegistry: listed texture missing: %s" % path
		push_error(missing_msg)
		assert(false, missing_msg)
		return null
	var loaded := ResourceLoader.load(path) as Texture2D
	if loaded == null:
		var load_msg := "ThemeRegistry: listed texture failed to load as Texture2D: %s" % path
		push_error(load_msg)
		assert(false, load_msg)
	return loaded
