// Paper over the whole board: soft mottling plus long fibres, drawn as translucent ink-brown, so
// it works both as an overlay above the game and on a flat washi-coloured background.
shader_type canvas_item;

uniform float amount : hint_range(0.0, 1.0) = 0.16;
uniform float scale = 1.0;          // fibre size; 1.0 suits a 1920x1080 board
uniform vec4 fibre_color : source_color = vec4(0.42, 0.33, 0.22, 1.0);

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
	vec2 p = FRAGCOORD.xy / (180.0 * scale);
	float mottle = noise(p * 1.5) * 0.6 + noise(p * 4.0) * 0.4;
	// fibres: noise stretched along two crossing directions, kept only where it peaks
	vec2 a = mat2(vec2(0.94, 0.34), vec2(-0.34, 0.94)) * p;
	vec2 b = mat2(vec2(0.5, -0.87), vec2(0.87, 0.5)) * p;
	float f1 = smoothstep(0.88, 0.99, noise(vec2(a.x * 6.0, a.y * 70.0)));
	float f2 = smoothstep(0.9, 0.99, noise(vec2(b.x * 5.0, b.y * 64.0)));
	float grain = hash(floor(FRAGCOORD.xy * 0.5)) * 0.25;
	float ink = (mottle * 0.6 + grain) * 0.55 + (f1 + f2) * 0.25;
	COLOR = vec4(fibre_color.rgb, clamp(ink * amount, 0.0, 1.0));
}
