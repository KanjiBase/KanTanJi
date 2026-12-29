// Recolours any sprite (e.g. a CC0 pack) into Yashiro's ink-and-paper palette: each pixel moves
// toward its nearest palette colour. keep_light puts back some of the original brightness, so the
// source's shading survives the snap.
shader_type canvas_item;

uniform float strength : hint_range(0.0, 1.0) = 1.0;
uniform float keep_light : hint_range(0.0, 1.0) = 0.35;

const vec3 PALETTE[8] = vec3[8](
	vec3(0.122, 0.165, 0.267),  // indigo night #1f2a44
	vec3(0.953, 0.918, 0.847),  // washi        #f3ead8
	vec3(0.847, 0.263, 0.180),  // vermilion    #d8432e
	vec3(0.373, 0.561, 0.243),  // bamboo       #5f8f3e
	vec3(0.878, 0.702, 0.255),  // gold         #e0b341
	vec3(0.133, 0.125, 0.114),  // ink          #22201d
	vec3(0.949, 0.722, 0.776),  // sakura       #f2b8c6
	vec3(0.624, 0.827, 0.902)   // frost        #9fd3e6
);
const vec3 LUMA = vec3(0.299, 0.587, 0.114);

void fragment() {
	vec4 c = texture(TEXTURE, UV) * COLOR;
	vec3 best = PALETTE[0];
	float best_d = 1e9;
	for (int i = 0; i < 8; i++) {
		vec3 diff = (c.rgb - PALETTE[i]) * vec3(0.55, 0.77, 0.34);
		float d = dot(diff, diff);
		if (d < best_d) {
			best_d = d;
			best = PALETTE[i];
		}
	}
	vec3 snapped = best + (dot(c.rgb, LUMA) - dot(best, LUMA)) * keep_light;
	COLOR = vec4(mix(c.rgb, clamp(snapped, 0.0, 1.0), strength), c.a);
}
