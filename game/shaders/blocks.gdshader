shader_type spatial;
render_mode cull_back;

// One layer per block material; UV2.x holds the layer, UV2.y is 1 on a lit light block. Front faces are clockwise (Godot default).
uniform sampler2DArray blocks : source_color, filter_nearest, repeat_enable;
// Light colour of each layer; the size is ProtocolConstants.MaxMaterials.
uniform vec4 glow_colors[255] : source_color;

void fragment() {
	vec4 texel = texture(blocks, vec3(UV, UV2.x));
	// A lit block shows the colour of its light, the same by day and by night; the darker pixel edge keeps single blocks countable.
	vec2 pixel = fract(UV) * 16.0;
	float edge = pixel.x < 1.0 || pixel.y < 1.0 ? 0.8 : 1.0;
	ALBEDO = texel.rgb * (1.0 - UV2.y);
	EMISSION = glow_colors[int(UV2.x + 0.5)].rgb * edge * UV2.y;
	ROUGHNESS = 0.9;
}
