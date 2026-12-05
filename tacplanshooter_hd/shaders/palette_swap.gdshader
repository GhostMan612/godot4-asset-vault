shader_type canvas_item;

uniform vec4 squad_color : source_color = vec4(1.0);
uniform vec4 trim_color : source_color = vec4(1.0);
uniform vec4 armor_color : source_color = vec4(1.0);
uniform vec4 optic_color : source_color = vec4(1.0);

const vec3 KEY_PRIMARY = vec3(1.0, 0.0, 1.0);
const vec3 KEY_SECONDARY = vec3(0.0, 1.0, 1.0);
const vec3 KEY_ARMOR = vec3(1.0, 1.0, 0.0);
const vec3 KEY_OPTIC = vec3(0.0, 1.0, 0.0);

void fragment() {
	vec4 base = texture(TEXTURE, UV);
	// Swap only the RGB channels: the input alpha must survive the
	// palette swap (M10/m3 — assigning the whole vec4 made every
	// semi-transparent pixel fully opaque).
	if (length(base.rgb - KEY_PRIMARY) < 0.15) {
		base.rgb = squad_color.rgb;
	} else if (length(base.rgb - KEY_SECONDARY) < 0.15) {
		base.rgb = trim_color.rgb;
	} else if (length(base.rgb - KEY_ARMOR) < 0.15) {
		base.rgb = armor_color.rgb;
	} else if (length(base.rgb - KEY_OPTIC) < 0.15) {
		base.rgb = optic_color.rgb;
	}
	COLOR = base;
}
