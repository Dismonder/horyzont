shader_type spatial;
render_mode cull_back;

// Per instance (MultiMesh custom data): rgb = colour of the light in linear space, a = 1 when the lamp is lit, 0 when it is off.
varying vec4 lamp;

void vertex() {
	lamp = INSTANCE_CUSTOM;
}

void fragment() {
	// Unlit: milky glass. Lit: the glass shines in the colour of the light.
	ALBEDO = mix(vec3(0.86, 0.84, 0.80), vec3(0.0), lamp.a);
	ROUGHNESS = 0.35;
	// The same rule as the lamp branch of blocks.gdshader: the colour squared times 3 keeps its hue and lies above the bloom threshold.
	EMISSION = lamp.rgb * lamp.rgb * 3.0 * lamp.a;
}
