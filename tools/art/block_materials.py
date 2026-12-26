"""High-detail bake materials of the block atlas: CC0 source textures plus procedural wear, dirt and grain.

Each material exposes four sockets: colour, roughness, metallic and normal. `use(pass)` wires them to the material output for the
albedo, the occlusion-roughness-metallic or the normal bake. Noise is sampled with a period of 1 m along Z and along the grain,
so stacked door parts meet without a seam. Whatever depends on what stands next to a face (occlusion, edge wear) is read from
one mask that is baked beforehand, see `probe`.
"""

import math
import os

import bpy

TAU = math.tau
OCCLUSION = {0.22: 48, 0.05: 24}  # distance: samples; R and G of the mask, B is how far a point is from an edge


def lin(hex_colour):
    def channel(v):
        v /= 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

    h = hex_colour.lstrip("#")
    return tuple(channel(int(h[i:i + 2], 16)) for i in (0, 2, 4)) + (1.0,)


class Graph:
    def __init__(self, material, sources=None, mask=None):
        material.use_nodes = True
        self.material, self.sources, self.mask = material, sources, mask
        self.tree = material.node_tree
        self.tree.nodes.clear()

    def node(self, kind, inputs=None, **props):
        node = self.tree.nodes.new(kind)
        for name, value in props.items():
            setattr(node, name, value)
        for key, value in (inputs or {}).items():
            self.put(node.inputs[key], value)
        return node

    def put(self, socket, value):
        if isinstance(value, bpy.types.NodeSocket):
            self.tree.links.new(value, socket)
        else:
            socket.default_value = value

    def math(self, op, a, b=0.0, clamp=False):
        return self.node("ShaderNodeMath", {0: a, 1: b}, operation=op, use_clamp=clamp).outputs[0]

    def mul(self, *values):
        out = values[0]
        for v in values[1:]:
            out = self.math("MULTIPLY", out, v)
        return out

    def add(self, *values):
        out = values[0]
        for v in values[1:]:
            out = self.math("ADD", out, v)
        return out

    def sub(self, a, b):
        return self.math("SUBTRACT", a, b)

    def clamp(self, a):
        return self.math("ADD", a, 0.0, clamp=True)

    def step(self, value, lo, hi, a=0.0, b=1.0):
        node = self.node("ShaderNodeMapRange", {0: value, 1: lo, 2: hi, 3: a, 4: b}, interpolation_type="SMOOTHSTEP")
        return node.outputs[0]

    def vec(self, op, a, b=None):
        node = self.node("ShaderNodeVectorMath", operation=op)
        self.put(node.inputs[0], a)
        if b is not None:
            self.put(node.inputs[1], b)
        return node.outputs["Value" if op in ("DOT_PRODUCT", "LENGTH") else "Vector"]

    def combine(self, x, y, z):
        return self.node("ShaderNodeCombineXYZ", {0: x, 1: y, 2: z}).outputs[0]

    def split(self, v):
        return self.node("ShaderNodeSeparateXYZ", {0: v}).outputs

    def mix(self, factor, a, b, blend="MIX"):
        node = self.node("ShaderNodeMix", data_type="RGBA", blend_type=blend)
        self.put(node.inputs[0], factor)
        self.put(node.inputs[6], a)
        self.put(node.inputs[7], b)
        return node.outputs[2]

    def fmix(self, factor, a, b):
        node = self.node("ShaderNodeMix", data_type="FLOAT")
        self.put(node.inputs[0], factor)
        self.put(node.inputs[2], a)
        self.put(node.inputs[3], b)
        return node.outputs[0]

    def scale_colour(self, colour, factor):
        return self.mix(1.0, colour, self.combine(factor, factor, factor), "MULTIPLY")

    def attr(self, name):
        return self.node("ShaderNodeAttribute", attribute_name=name).outputs[2]

    def grey(self, colour):
        return self.node("ShaderNodeRGBToBW", {0: colour}).outputs[0]

    def uv(self):
        return self.node("ShaderNodeUVMap", uv_map="src").outputs[0]

    def position(self):
        return self.node("ShaderNodeNewGeometry").outputs[0]

    def noise(self, scale, detail=3.0, stretch=(1.0, 1.0, 1.0), rough=0.55, seed=0.0):
        """3D noise with a 1 m period along Z (mapped onto a circle in the fourth dimension)."""
        x, y, z = self.split(self.position())[:3]
        angle = self.mul(z, TAU)
        circle = stretch[2] / TAU
        vector = self.combine(self.add(self.mul(x, stretch[0]), seed), self.mul(y, stretch[1]),
                              self.mul(self.math("COSINE", angle), circle))
        w = self.mul(self.math("SINE", angle), circle)
        node = self.node("ShaderNodeTexNoise", {"Vector": vector, "W": w, "Scale": scale, "Detail": detail, "Roughness": rough},
                         noise_dimensions="4D")
        return node.outputs[0]

    def noise_uv(self, scale_u, scale_v, detail=3.0):
        u, v = self.split(self.uv())[:2]
        angle, circle = self.mul(u, TAU), scale_u / TAU  # a circle along U: the grain runs on into the next door part
        vector = self.combine(self.mul(self.math("COSINE", angle), circle), self.mul(v, scale_v),
                              self.mul(self.math("SINE", angle), circle))
        return self.node("ShaderNodeTexNoise", {"Vector": vector, "Scale": 1.0, "Detail": detail}).outputs[0]

    def image(self, name, size, non_colour=False, offset=(0.0, 0.0)):
        """A source map tiled every `size` metres of the source UV."""
        image = bpy.data.images.load(os.path.join(self.sources, name + ".jpg"), check_existing=True)
        image.colorspace_settings.name = "Non-Color" if non_colour else "sRGB"
        vector = self.vec("ADD", self.vec("DIVIDE", self.uv(), (size[0], size[1], 1.0)), (offset[0], offset[1], 0.0))
        return self.node("ShaderNodeTexImage", {0: vector}, image=image).outputs[0]

    def normal_map(self, name, size, strength):
        colour = self.image(name, size, non_colour=True)
        return self.node("ShaderNodeNormalMap", {"Strength": strength, "Color": colour}, uv_map="src").outputs[0]

    def bump(self, height, distance, normal=None, strength=1.0):
        node = self.node("ShaderNodeBump", {"Strength": strength, "Distance": distance, "Height": height})
        if normal is not None:
            self.put(node.inputs["Normal"], normal)
        return node.outputs[0]

    def masked(self):
        uv = self.node("ShaderNodeUVMap", uv_map="atlas").outputs[0]
        return self.split(self.node("ShaderNodeTexImage", {0: uv}, image=self.mask, interpolation="Closest").outputs[0])

    def occlusion(self, distance):
        return self.masked()[list(OCCLUSION).index(distance)]

    def convexity(self):
        """0 on flat ground, towards 1 next to a convex edge."""
        return self.sub(1.0, self.masked()[2])


def finish(g, colour, rough, metal, normal, *, wear_colour=None, wear_rough=0.45, wear_metal=None, wear=0.8, dirt=0.8, dust=0.5,
           variation=0.16):
    """Common weathering: edge wear, grime in the recesses, mud near the floor, dust on top."""
    random = g.attr("var")
    colour = g.scale_colour(colour, g.add(1.0 - variation, g.mul(random, variation * 2)))
    colour = g.scale_colour(colour, g.step(g.noise(3.0, 4.0, seed=7.0), 0.3, 0.7, 0.86, 1.14))
    rough = g.add(rough, g.mul(g.sub(g.noise(7.0, 3.0, seed=3.0), 0.5), 0.22))

    if wear_colour is not None:
        edge = g.math("MAXIMUM", g.mul(g.attr("edge"), 0.55), g.convexity())
        broken = g.add(edge, g.mul(g.sub(g.noise(28.0, 5.0, seed=11.0), 0.5), 2.2))
        amount = g.mul(g.step(broken, 0.35, 0.75), wear, g.step(g.noise(5.0, 2.0, seed=13.0), 0.3, 0.62, 0.15, 1.0))
        colour = g.mix(amount, colour, wear_colour)
        rough = g.fmix(amount, rough, wear_rough)
        if wear_metal is not None:
            metal = g.fmix(amount, metal, wear_metal)

    cavity = g.sub(1.0, g.occlusion(0.05))
    grime = g.mul(g.step(cavity, 0.12, 0.75), g.step(g.noise(14.0, 5.0, seed=17.0), 0.2, 0.75, 0.35, 1.0), dirt)
    floor = g.mul(g.attr("grime"), g.step(g.split(g.position())[2], -0.34, -0.5),
                  g.step(g.noise(16.0, 6.0, rough=0.7, seed=19.0), 0.35, 0.7), 0.8 * dirt)
    colour = g.mix(grime, colour, (0.022, 0.016, 0.010, 1.0))
    colour = g.mix(floor, colour, (0.075, 0.052, 0.032, 1.0))
    mud = g.clamp(g.add(grime, floor))
    rough = g.fmix(mud, rough, 0.88)
    metal = g.fmix(mud, metal, 0.0)

    up = g.split(g.node("ShaderNodeNewGeometry").outputs["True Normal"])[2]
    settled = g.mul(g.step(up, 0.75, 0.98), g.step(g.noise(9.0, 6.0, rough=0.65, seed=23.0), 0.42, 0.75), dust)
    colour = g.mix(g.mul(settled, 0.45), colour, (0.20, 0.165, 0.12, 1.0))
    rough = g.fmix(g.mul(settled, 0.6), rough, 0.92)
    return colour, g.clamp(rough), g.clamp(metal), normal


# ---------------------------------------------------------------- wood

def wood(g, texture, tint, size_u=0.8, rough=(0.45, 0.72), strength=1.0, knots=True, worn=1.45, silver=0.35, **weather):
    size = (size_u, 0.8)
    base = g.image(texture + "_color", size)
    tone = g.step(g.grey(base), 0.02, 0.34)
    colour = g.mix(1.0, base, tint, "MULTIPLY")
    u, v = g.split(g.uv())[:2]
    angle = g.mul(u, TAU)
    # Fine pores and darker late-wood streaks along the grain.
    streak = g.noise_uv(2.2, 55.0, 4.0)
    colour = g.scale_colour(colour, g.step(streak, 0.35, 0.68, 0.72, 1.18))
    normal = g.normal_map(texture + "_normal", size, strength)
    height = g.add(g.mul(streak, 0.5), g.mul(tone, 0.5))
    if knots:
        circle = 2.6 / TAU
        cell = g.combine(g.mul(g.math("COSINE", angle), circle), g.mul(g.math("SINE", angle), circle), g.mul(v, 7.0))
        voronoi = g.node("ShaderNodeTexVoronoi", {"Vector": cell, "Scale": 1.0, "Randomness": 0.9})
        distance = g.add(voronoi.outputs[0], g.mul(g.sub(g.noise_uv(40.0, 40.0), 0.5), 0.12))
        rare = g.math("LESS_THAN", g.split(voronoi.outputs[1])[0], 0.24)
        heart = g.mul(g.step(distance, 0.28, 0.14), rare)
        ring = g.mul(g.step(distance, 0.46, 0.30), rare)
        colour = g.mix(g.mul(ring, 0.55), colour, (0.075, 0.035, 0.014, 1.0))
        colour = g.mix(g.mul(heart, 0.9), colour, (0.028, 0.013, 0.006, 1.0))
        height = g.sub(height, g.mul(heart, 0.6))
    normal = g.bump(height, 0.0022, normal)
    roughness = g.step(g.image(texture + "_rough", size, non_colour=True), 0.2, 0.9, rough[0], rough[1])
    # Weathered grey in broad patches, so that the wood does not read as new varnished plastic.
    luma = g.grey(colour)
    bleached = g.mul(g.step(g.noise(4.0, 5.0, rough=0.68, seed=127.0), 0.32, 0.72, 0.3, 1.0), silver)
    colour = g.mix(bleached, colour, g.combine(g.mul(luma, 1.14), g.mul(luma, 1.03), g.mul(luma, 0.86)))
    roughness = g.add(roughness, g.mul(bleached, 0.16))
    wear_colour = g.scale_colour(colour, worn)
    return finish(g, colour, roughness, 0.0, normal, wear_colour=wear_colour, wear_rough=0.62, **weather)


def wood_end(g):
    u, v = g.split(g.uv())[:2]
    du = g.sub(g.math("PINGPONG", g.add(u, 0.031), 0.12), 0.07)
    dv = g.sub(g.math("PINGPONG", g.add(v, 0.053), 0.15), -0.02)
    radius = g.add(g.math("SQRT", g.add(g.mul(du, du), g.mul(dv, dv))), g.mul(g.sub(g.noise_uv(28.0, 28.0), 0.5), 0.012))
    rings = g.math("SINE", g.mul(radius, TAU / 0.0085))
    colour = g.mix(g.step(rings, 0.1, 0.9), lin("#7c634a"), lin("#46362a"))
    cracks = g.step(g.noise_uv(160.0, 14.0, 2.0), 0.66, 0.74)
    colour = g.mix(cracks, colour, (0.012, 0.007, 0.004, 1.0))
    normal = g.bump(g.sub(g.mul(rings, -0.3), cracks), 0.0012)
    return finish(g, colour, 0.78, 0.0, normal, wear_colour=lin("#9a744e"), wear_rough=0.7, variation=0.2)


# ---------------------------------------------------------------- metal

def rust_mix(g, colour, rough, metal, mask):
    rust = g.scale_colour(g.image("Rust003_color", (0.5, 0.5)), 0.85)
    return g.mix(mask, colour, rust), g.fmix(mask, rough, 0.86), g.fmix(mask, metal, 0.15)


def iron(g):
    mottled = g.noise(9.0, 6.0, rough=0.7, seed=31.0)
    colour = g.mix(g.step(mottled, 0.3, 0.7), (0.030, 0.029, 0.028, 1.0), (0.085, 0.080, 0.074, 1.0))
    rough = g.step(g.image("Metal046A_rough", (0.6, 0.6), non_colour=True), 0.15, 0.7, 0.42, 0.66)
    metal = 0.92
    hollow = g.sub(1.0, g.occlusion(0.05))
    patches = g.step(g.add(g.noise(11.0, 7.0, rough=0.72, seed=37.0), g.mul(hollow, 0.28)), 0.58, 0.72)
    colour, rough, metal = rust_mix(g, colour, rough, metal, patches)
    normal = g.normal_map("Metal046A_normal", (0.6, 0.6), 0.6)
    normal = g.bump(g.add(g.mul(g.noise(32.0, 2.0, seed=41.0), 0.8), g.mul(patches, 0.25)), 0.0028, normal)
    return finish(g, colour, rough, metal, normal, wear_colour=(0.30, 0.28, 0.255, 1.0), wear_rough=0.33, wear_metal=1.0,
                  wear=0.95, dust=0.35, variation=0.1)


def bare_metal(g, base, rough, wear_colour, tarnish=(0.05, 0.035, 0.015, 1.0)):
    brushed = g.noise_uv(4.0, 380.0, 2.0)
    colour = g.scale_colour(base, g.step(brushed, 0.3, 0.7, 0.86, 1.12))
    stain = g.step(g.noise(13.0, 6.0, rough=0.68, seed=43.0), 0.45, 0.72)
    colour = g.mix(g.mul(stain, 0.55), colour, tarnish)
    roughness = g.add(rough, g.mul(stain, 0.2))
    normal = g.bump(g.add(g.mul(brushed, 0.3), g.mul(g.noise(45.0, 2.0, seed=47.0), 0.4)), 0.0009)
    return finish(g, colour, roughness, 1.0, normal, wear_colour=wear_colour, wear_rough=0.26, wear_metal=1.0, wear=0.7,
                  variation=0.1)


def paint(g, hex_colour, chips=1.0):
    size = (0.9, 0.9)
    source = g.image("PaintedMetal012_color", size, offset=(0.37, 0.11))
    base = lin(hex_colour)
    fade = g.step(g.noise(6.0, 5.0, seed=51.0), 0.3, 0.7, 0.88, 1.14)
    colour = g.scale_colour(base, fade)
    rough = g.step(g.image("PaintedMetal012_rough", size, non_colour=True), 0.2, 0.8, 0.38, 0.56)
    metal = 0.0

    # Chips down to steel: along the edges and where the source texture is chipped, gated by broad noise.
    edge = g.math("MAXIMUM", g.mul(g.attr("edge"), 0.6), g.convexity())
    edge = g.add(edge, g.mul(g.sub(g.noise(34.0, 6.0, rough=0.7, seed=53.0), 0.5), 2.6))
    at_edge = g.mul(g.step(edge, 0.5, 0.68), g.step(g.noise(5.5, 2.0, seed=57.0), 0.36, 0.6, 0.0, 1.0))
    spots = g.mul(g.step(g.grey(source), 0.34, 0.2), g.step(g.noise(3.5, 2.0, seed=59.0), 0.52, 0.66))
    specks = g.step(g.noise(55.0, 4.0, rough=0.7, seed=61.0), 0.70, 0.76)
    specks = g.mul(specks, g.step(g.noise(4.0, 2.0, seed=67.0), 0.45, 0.65))
    chip = g.clamp(g.mul(g.add(at_edge, spots, specks), chips))

    # Scratches: thin streaks in a few patches.
    u, v = g.split(g.uv())[:2]
    scratch = 0.0
    for angle, seed in ((0.35, 71.0), (-0.9, 73.0)):
        along = g.add(g.mul(u, math.cos(angle)), g.mul(v, math.sin(angle)))
        across = g.sub(g.mul(v, math.cos(angle)), g.mul(u, math.sin(angle)))
        line = g.node("ShaderNodeTexNoise", {"Vector": g.combine(g.mul(along, 7.0), g.mul(across, 420.0), seed), "Scale": 1.0,
                                              "Detail": 1.0}).outputs[0]
        patch = g.step(g.noise(6.0, 1.0, seed=seed), 0.55, 0.68)
        scratch = g.add(scratch, g.mul(g.step(line, 0.68, 0.74), patch))
    scratch = g.mul(g.clamp(scratch), chips)

    primer = g.mul(g.step(g.add(edge, spots), 0.3, 0.55), g.step(g.noise(5.5, 2.0, seed=57.0), 0.34, 0.58), chips)
    colour = g.mix(g.mul(primer, 0.7), colour, (0.085, 0.062, 0.048, 1.0))
    steel = g.mix(g.step(g.noise(24.0, 4.0, seed=79.0), 0.5, 0.74), (0.33, 0.32, 0.30, 1.0), (0.11, 0.085, 0.065, 1.0))
    colour = g.mix(chip, colour, steel)
    rough = g.fmix(chip, rough, 0.42)
    metal = g.fmix(chip, metal, 0.9)
    colour = g.mix(g.mul(scratch, 0.75), colour, (0.42, 0.40, 0.37, 1.0))
    rough = g.fmix(scratch, rough, 0.3)
    metal = g.fmix(scratch, metal, 0.8)

    # Rust bleeding down from chips and seams.
    run = g.node("ShaderNodeTexNoise", {"Vector": g.combine(g.mul(g.split(g.position())[0], 46.0),
                                                            g.mul(g.split(g.position())[1], 46.0),
                                                            g.mul(g.split(g.position())[2], 5.0)), "Scale": 1.0,
                                        "Detail": 4.0}).outputs[0]
    bleed = g.mul(g.step(run, 0.56, 0.72), g.step(g.noise(4.5, 3.0, seed=83.0), 0.48, 0.66), 0.45 * chips)
    colour = g.mix(bleed, colour, (0.095, 0.048, 0.022, 1.0))
    rough = g.fmix(bleed, rough, 0.75)

    normal = g.normal_map("PaintedMetal012_normal", size, 0.25)
    height = g.sub(g.mul(g.noise(70.0, 2.0, seed=89.0), 0.12), g.add(g.mul(chip, 0.8), g.mul(scratch, 0.5)))
    normal = g.bump(height, 0.0012, normal)
    return finish(g, colour, rough, metal, normal, dirt=0.95, dust=0.55, variation=0.06)


def rubber(g):
    colour = g.scale_colour((0.018, 0.018, 0.019, 1.0), g.step(g.noise(30.0, 4.0, seed=91.0), 0.3, 0.7, 0.7, 1.4))
    normal = g.bump(g.noise(90.0, 2.0, seed=93.0), 0.001)
    return finish(g, colour, 0.82, 0.0, normal, wear_colour=(0.06, 0.06, 0.062, 1.0), wear_rough=0.6, dust=0.8)


# ---------------------------------------------------------------- cloth

def cloth(g, texture, size, hex_colour, mean, contrast, rough, strength=1.0, stripes=None, stitch=True, creases=1.0,
          fade=0.08, **weather):
    """Weave from the source luminance, dyed. `stripes` = (axis, period, width, colour)."""
    base = g.image(texture + "_color", size)
    weave = g.add(1.0, g.mul(g.sub(g.math("DIVIDE", g.grey(base), mean), 1.0), contrast))
    colour = g.scale_colour(lin(hex_colour), weave)
    u, v = g.split(g.uv())[:2]
    normal = g.normal_map(texture + "_normal", size, strength)
    height = g.mul(g.noise(24.0, 3.0, seed=97.0), 0.6)
    fold = g.step(g.noise(7.0, 2.0, stretch=(1.0, 2.6, 1.0), seed=131.0), 0.4, 0.62)
    height = g.add(height, g.mul(fold, creases))
    colour = g.scale_colour(colour, g.step(g.noise(4.5, 4.0, rough=0.65, seed=137.0), 0.3, 0.7, 1.0 - fade, 1.0 + fade))
    if stripes:
        axis, period, width, stripe_colour = stripes
        phase = g.math("FRACT", g.math("DIVIDE", u if axis == 0 else v, period))
        band = g.math("LESS_THAN", phase, width)
        band = g.add(band, g.math("LESS_THAN", g.math("ABSOLUTE", g.sub(phase, width + 0.09)), 0.02))
        colour = g.mix(g.mul(g.clamp(band), 0.85), colour, g.scale_colour(stripe_colour, weave))
    if stitch:
        for line in (0.022,):
            seam = g.math("LESS_THAN", g.math("ABSOLUTE", g.sub(v, line)), 0.0022)
            dash = g.math("LESS_THAN", g.math("FRACT", g.math("DIVIDE", u, 0.014)), 0.65)
            thread = g.mul(seam, dash)
            colour = g.mix(g.mul(thread, 0.8), colour, g.scale_colour(colour, 1.9))
            height = g.add(height, g.mul(thread, 0.5), g.mul(seam, -0.6))
    normal = g.bump(height, 0.004, normal)
    fuzz = g.step(g.noise(110.0, 2.0, seed=101.0), 0.35, 0.65, 0.9, 1.1)
    colour = g.scale_colour(colour, fuzz)
    return finish(g, colour, rough, 0.0, normal, **weather)


# ---------------------------------------------------------------- other

def glass(g):
    cloud = g.noise(5.0, 6.0, rough=0.65, seed=103.0)
    colour = g.mix(g.step(cloud, 0.3, 0.72), lin("#dfcc9f"), lin("#f3e7c4"))
    smear = g.step(g.noise(26.0, 5.0, stretch=(1.0, 1.0, 0.25), seed=107.0), 0.52, 0.72)
    colour = g.mix(g.mul(smear, 0.25), colour, lin("#b4a176"))
    z = g.split(g.position())[2]
    soot = g.mul(g.add(g.step(z, -0.14, -0.37), g.step(z, 0.12, 0.31)), g.step(g.noise(18.0, 5.0, seed=109.0), 0.3, 0.7, 0.4, 1.0))
    colour = g.mix(g.clamp(g.mul(soot, 0.85)), colour, lin("#6d5f45"))
    rough = g.add(0.12, g.mul(smear, 0.3), g.mul(soot, 0.35))
    normal = g.bump(g.noise(9.0, 1.0, seed=113.0), 0.0012)
    return colour, g.clamp(rough), 0.0, normal


def dark(g):
    return (0.008, 0.006, 0.005, 1.0), 0.92, 0.0, g.node("ShaderNodeNewGeometry").outputs["Normal"]


MATERIALS = {
    "dark": dark,
    "wood": lambda g: wood(g, "Wood049", lin("#dcc4a4"), rough=(0.56, 0.8), silver=0.55),
    "wood_end": wood_end,
    "wood_dark": lambda g: wood(g, "Wood062", lin("#c2a68c"), size_u=1.0, rough=(0.55, 0.76), knots=False, worn=1.8, silver=0.4),
    "wood_bed": lambda g: wood(g, "Wood049", lin("#c29874"), rough=(0.4, 0.64), worn=1.5, dirt=0.6, silver=0.2),
    "wood_door": lambda g: wood(g, "Wood049", lin("#d2b291"), size_u=1.0, rough=(0.54, 0.8), dirt=0.85, silver=0.55),
    "wood_frame": lambda g: wood(g, "Wood062", lin("#dcc2a4"), size_u=1.0, rough=(0.6, 0.84), knots=False, silver=0.45),
    "iron": iron,
    "brass": lambda g: bare_metal(g, (0.45, 0.29, 0.10, 1.0), 0.34, (0.72, 0.53, 0.24, 1.0)),
    "steel": lambda g: bare_metal(g, (0.34, 0.33, 0.31, 1.0), 0.36, (0.55, 0.54, 0.51, 1.0), (0.07, 0.04, 0.025, 1.0)),
    "paint": lambda g: paint(g, "#55737a"),
    "paint_dark": lambda g: paint(g, "#3a474f", chips=0.75),
    "paint_lamp": lambda g: paint(g, "#3f4a43", chips=0.85),
    "accent": lambda g: paint(g, "#c4862f", chips=1.2),
    "rubber": rubber,
    "ticking": lambda g: cloth(g, "rough_linen", (0.3, 0.3), "#c1b69f", 0.34, 0.9, 0.9, stripes=(0, 0.052, 0.16, lin("#46506a")),
                               stitch=False, dirt=0.6),
    "blanket": lambda g: cloth(g, "poly_wool_herringbone", (0.14, 0.143), "#7b3428", 0.19, 1.2, 0.94, strength=2.0,
                               stripes=(1, 0.62, 0.055, lin("#b89a6e")), creases=1.4, fade=0.16, dirt=0.65, dust=0.3,
                               variation=0.04),
    "linen": lambda g: cloth(g, "rough_linen", (0.26, 0.26), "#c3bba8", 0.34, 1.1, 0.9, strength=1.5, creases=2.0, dirt=0.65,
                             dust=0.3, variation=0.05),
    "glass": glass,
}


def probe(target):
    """The material of the mask passes: what surrounds a point, baked into R, G and B of `target`; 1 is nothing."""
    material = bpy.data.materials.new("bake_mask")
    g = Graph(material)
    values = [g.node("ShaderNodeAmbientOcclusion", {"Distance": d}, samples=s).outputs["AO"] for d, s in OCCLUSION.items()]
    bevel = g.node("ShaderNodeBevel", {"Radius": 0.014}, samples=8)
    true_normal = g.node("ShaderNodeNewGeometry").outputs["True Normal"]
    edge = g.clamp(g.mul(g.sub(1.0, g.vec("DOT_PRODUCT", bevel.outputs[0], true_normal)), 7.0))
    packed = g.node("ShaderNodeCombineColor", dict(enumerate(values + [g.sub(1.0, edge)]))).outputs[0]
    emission = g.node("ShaderNodeEmission", {0: packed})
    g.put(g.node("ShaderNodeOutputMaterial").inputs[0], emission.outputs[0])
    g.tree.nodes.active = g.node("ShaderNodeTexImage", image=target)
    return material


class Bake:
    """One bake material and the switch between the three passes."""

    def __init__(self, name, sources, mask, target):
        self.material = bpy.data.materials.new("bake_" + name)
        g = self.graph = Graph(self.material, sources, mask)
        colour, rough, metal, normal = MATERIALS[name](g)
        output = g.node("ShaderNodeOutputMaterial")
        albedo = g.node("ShaderNodeEmission", {0: colour})
        occlusion = g.step(g.occlusion(0.22), 0.0, 1.0, 0.12, 1.0)
        packed = g.node("ShaderNodeCombineColor", {0: occlusion, 1: rough, 2: metal}).outputs[0]
        orm = g.node("ShaderNodeEmission", {0: packed})
        surface = g.node("ShaderNodeBsdfPrincipled", {"Normal": normal})
        self.outputs = {"albedo": albedo.outputs[0], "orm": orm.outputs[0], "normal": surface.outputs[0]}
        self.surface = output.inputs[0]
        image_node = g.node("ShaderNodeTexImage")
        self.image_node = image_node
        self.target = target

    def use(self, name, image):
        self.graph.tree.links.new(self.outputs[name], self.surface)
        self.image_node.image = image
        for node in self.graph.tree.nodes:
            node.select = False
        self.image_node.select = True
        self.graph.tree.nodes.active = self.image_node
