shader_type canvas_item;

uniform float vignette_strength : hint_range(0.0, 1.0) = 0.38;
uniform float vignette_softness : hint_range(0.1, 1.0) = 0.55;
uniform vec4 tint_color : source_color = vec4(0.04, 0.07, 0.11, 1.0);

void fragment() {
    float dist = distance(UV, vec2(0.5));
    float vig = smoothstep(0.75 - vignette_softness, 0.85, dist) * vignette_strength;
    // m5: the old version never sampled TEXTURE and output
    // COLOR = vec4(tint_color.rgb, vig) — vig is 0 at the center, so the
    // sprite was fully transparent where it matters and only a tint wash
    // showed at the corners: the sprite was erased, not tinted. (The
    // audit's "COLOR = vec4(0.0)" literal does not exist anywhere in the
    // repo — the erase was this unsampled-alpha behaviour, not that line.)
    // Now the sprite is sampled and kept, tinted toward tint_color at
    // the edges by at most vignette_strength, alpha preserved.
    vec4 base = texture(TEXTURE, UV);
    COLOR = vec4(mix(base.rgb, tint_color.rgb, vig), base.a);
}
