// Material Maker shader-functions prelude — GLSL text lifted verbatim.
// Source: RodZill4/material-maker, addons/material_maker/shader_functions.tres
// Pinned commit: 8ab66fa760e241a125cfcacf54a204778d349f51 (HEAD 2026-12-05,
// ahead of release 1.8). License: MIT — Copyright (c) 2018-present
// Rodolphe Suescun and contributors. See THIRD_PARTY_LICENSES.md.
// This file is the verbatim GLSL `text` field of that .tres resource
// (the Godot resource wrapper is not needed here); the vault emits it
// into Godot shaders and ports its hash core to NumPy in
// studio_service/image_forge.py (mm_rand / mm_rand3 / mm_param_rnd).
// REA pass 2, Material Maker §2.6 P3.

float dot2(vec2 x) {
	return dot(x, x);
}

float rand(vec2 x) {
    return fract(cos(mod(dot(x, vec2(13.9898, 8.141)), 3.14)) * 43758.5);
}

vec2 rand2(vec2 x) {
    return fract(cos(mod(vec2(dot(x, vec2(13.9898, 8.141)),
						      dot(x, vec2(3.4562, 17.398))), vec2(3.14, 3.14))) * 43758.5);
}

vec3 rand3(vec2 x) {
    return fract(cos(mod(vec3(dot(x, vec2(13.9898, 8.141)),
							  dot(x, vec2(3.4562, 17.398)),
                              dot(x, vec2(13.254, 5.867))), vec3(3.14, 3.14, 3.14))) * 43758.5);
}

vec3 rand3_4d(vec4 x) {
    return fract(cos(mod(vec3(
        dot(x, vec4(13.9898, 8.141, 3.4562, 17.398)),
        dot(x + 0.1234, vec4(3.4562, 17.398, 13.254, 5.867)),
        dot(x + 0.5678, vec4(11.1357, 23.234, 95.346, 9.123))
    ), vec3(3.14))) * 43758.5);
}

vec3 rgb2hsv(vec3 c) {
	vec4 K = vec4(0.0, -1.0 / 3.0, 2.0 / 3.0, -1.0);
	vec4 p = c.g < c.b ? vec4(c.bg, K.wz) : vec4(c.gb, K.xy);
	vec4 q = c.r < p.x ? vec4(p.xyw, c.r) : vec4(c.r, p.yzx);

	float d = q.x - min(q.w, q.y);
	float e = 1.0e-10;
	return vec3(abs(q.z + (q.w - q.y) / (6.0 * d + e)), d / (q.x + e), q.x);
}

vec3 hsv2rgb(vec3 c) {
	vec4 K = vec4(1.0, 2.0 / 3.0, 1.0 / 3.0, 3.0);
	vec3 p = abs(fract(c.xxx + K.xyz) * 6.0 - K.www);
	return c.z * mix(K.xxx, clamp(p - K.xxx, 0.0, 1.0), c.y);
}

float param_rnd(float minimum, float maximum, float seed) {
	return minimum+(maximum-minimum)*rand(vec2(seed));
}

float param_rndi(float minimum, float maximum, float seed) {
	return floor(param_rnd(minimum, maximum + 1.0, seed));
}
