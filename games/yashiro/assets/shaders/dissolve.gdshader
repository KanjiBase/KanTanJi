// Ink death: tween progress 0 -> 1. The sprite breaks up from its rim inward along blotchy noise,
// with an ink edge on the part still standing.
shader_type canvas_item;

uniform float progress : hint_range(0.0, 1.0) = 0.0;
uniform float edge_width : hint_range(0.0, 0.3) = 0.08;
uniform vec4 edge_color : source_color = vec4(0.133, 0.125, 0.114, 1.0);
uniform float blot_scale = 7.0;

float hash(vec2 p) {
	return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

float noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), u.x),
			mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x), u.y);
}

void fragment() {
	vec4 c = texture(TEXTURE, UV) * COLOR;
	float n = noise(UV * blot_scale) * 0.65 + noise(UV * blot_scale * 2.7) * 0.35;
	float centre = 1.0 - clamp(length(UV - vec2(0.5)) * 1.6, 0.0, 1.0);
	float v = n * 0.7 + centre * 0.3;
	float cut = progress * (1.0 + edge_width);
	float alive = step(cut, v);
	float edge = alive * (1.0 - step(cut + edge_width, v)) * step(0.001, progress);
	COLOR = vec4(mix(c.rgb, edge_color.rgb, edge), c.a * alive);
}
