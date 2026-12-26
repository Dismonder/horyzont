"""Builds the functional block models of package W2-M1 and their shared texture set.

Items: chest_wood, chest_metal, bed, door_wood (four closed and four open parts), lamp (body and glass). Geometry, UVs and the
bake materials are made by these scripts (fixed, name-seeded randomness); the source textures are CC0, listed in
docs/art/zasoby-zewnetrzne.md. See docs/art/bloki.md for what the game assigns.

Blender 5.3:
  blender --background --factory-startup --python tools/art/block_models.py -- \\
      --out game/assets/blocks --sources FOLDER [--preview FOLDER] [--size 2048] [--stage all|audit|preview]
"""

import argparse
import json
import math
import os
import struct
import sys
import zlib

import bpy
import numpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import block_items  # noqa: E402
import block_kit  # noqa: E402
import block_materials  # noqa: E402
import block_sources  # noqa: E402

TEXTURES = ("blocks_albedo", "blocks_normal", "blocks_orm")
TRIANGLE_BUDGET = 6000
PASSES = 4  # surfaces of a shared chart that are baked, see bake_picks
UV_LAYERS = tuple(f"atlas{turn or ''}" for turn in range(PASSES))
LAMP_COLOUR = block_materials.lin("#FFD9A0")[:3]


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True)
    parser.add_argument("--sources", required=True)
    parser.add_argument("--preview")
    parser.add_argument("--size", type=int, default=2048)
    parser.add_argument("--samples", type=int, default=128)
    parser.add_argument("--stage", choices=("all", "audit", "preview"), default="all")
    return parser.parse_args(argv)


# ---------------------------------------------------------------- meshes

def make_object(name, parts, atlas, material_of, offset=(0, 0, 0), bake=False, location=(0, 0, 0)):
    """One object from parts. For the bake, faces that only reuse texels are moved off the image (they still cast occlusion)."""
    verts, normals, faces, uv_src, materials, slot_of = [], [], [], [], [], {}
    layers = UV_LAYERS if bake else UV_LAYERS[:1]
    uv_atlas = [[] for _ in layers]
    edge, variation, grime = [], [], []
    offset = Vector(offset)
    for part, standing in parts:
        base = len(verts)
        verts += [p + offset for p in part.v]
        normals += [tuple(n) for n in part.n]
        for face in part.f:
            a, b, c, uv, chart, material, is_edge = face[:7]
            faces.append((base + a, base + b, base + c))
            on_image = [not bake or atlas.is_primary(part, face, turn) for turn in range(len(layers))]
            shift = (block_kit.stable_random(chart, "u") * 0.8, block_kit.stable_random(chart, "v") * 0.8)
            for corner in uv:
                (u, v), (x, y) = atlas.uvs(part, chart, corner)
                for data, on in zip(uv_atlas, on_image):
                    data.extend((u if on else u + 2.0, v))
                uv_src.extend((x + shift[0], y + shift[1]))
            slot = material_of(material)
            if slot.name not in slot_of:
                slot_of[slot.name] = (len(slot_of), slot)
            materials.append(slot_of[slot.name][0])
            edge.append(is_edge)
            variation.append(block_kit.stable_random(chart, "var"))
            grime.append(1.0 if standing else 0.0)

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    for layer in layers + ("src",) if bake else layers:
        mesh.uv_layers.new(name=layer)
    for layer, data in zip(layers, uv_atlas):
        mesh.uv_layers[layer].data.foreach_set("uv", data)
    if bake:
        mesh.uv_layers["src"].data.foreach_set("uv", uv_src)
        for attribute, values in (("edge", edge), ("var", variation), ("grime", grime)):
            mesh.attributes.new(attribute, "FLOAT", "FACE").data.foreach_set("value", values)
    mesh.uv_layers.active = mesh.uv_layers["atlas"]
    mesh.uv_layers["atlas"].active_render = True
    for _, slot in sorted(slot_of.values(), key=lambda s: s[0]):
        mesh.materials.append(slot)
    mesh.polygons.foreach_set("material_index", materials)
    mesh.shade_smooth()
    if mesh.validate():
        raise RuntimeError(f"{name}: Blender had to repair the mesh")
    mesh.normals_split_custom_set_from_vertices(normals)
    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    bpy.context.collection.objects.link(obj)
    return obj


def standing(parts, on_floor=True):
    return [(p, on_floor) for p in parts]


# ---------------------------------------------------------------- bake

def use_gpu(scene):
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA", "HIP"):
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        prefs.get_devices()
        if any(d.type == kind for d in prefs.devices):
            for device in prefs.devices:
                device.use = device.type == kind
            scene.cycles.device = "GPU"
            return kind
    scene.cycles.device = "CPU"
    return "CPU"


def bake_layout(items):
    """(object name, parts, x position, neighbours as (parts, height), floor) for everything that is baked."""
    out = []
    x = 0.0
    for item in ("chest_wood", "chest_metal", "bed"):
        out.append((item, items[item]["body"], x, [], True))
        x += 3.0
    door = items["door_wood"]
    for state in ("closed", "open"):
        below, above = door[f"{state}_bottom"], door[f"{state}_top"]
        for name, neighbours, floor in (("middle", [(below, -1), (above, 1)], False), ("bottom", [(above, 1)], True),
                                        ("top", [(below, -1)], False), ("single", [], True)):
            out.append((f"{state}_{name}", door[f"{state}_{name}"], x, neighbours, floor))
            x += 3.0
    out.append(("lamp_body", items["lamp"]["body"], x, [], True))
    out.append(("lamp_glass", items["lamp"]["glass"], x, [], True))
    return out


def bake_picks(items, atlas):
    """The surfaces of every chart that are baked, one per pass, each as unlike those before it as possible.

    What stands next to one of them (lock, band, door leaf) does not stand next to the others. The mask keeps the most open
    value of all passes, so that no surface carries the shadow or wear of something that is only next to another one. The
    first pick is the one the maps are baked from: away from the floor and not facing up, so that no mud or dust travels."""
    charts, clean = {}, {}  # chart -> {instance: (object, door state, normal)}, {instance: (not facing up, height)}
    for name, parts, _x, _neighbours, floor in bake_layout(items):
        for part in parts:
            for face in part.f:
                if face[4] != block_kit.HIDDEN:
                    a, b, c = (part.v[i] for i in face[:3])
                    n = (b - a).cross(c - a)
                    axis = max(range(3), key=lambda i: abs(n[i]))
                    key = block_kit.instance(part, face)
                    charts.setdefault(face[4], {}).setdefault(key, (name, name.split("_")[0], (axis, n[axis] > 0)))
                    old = clean.setdefault(face[4], {}).get(key, (True, 9.0))
                    clean[face[4]][key] = (old[0] and not (axis == 2 and n[2] > 0),
                                           min(old[1], min(a[2], b[2], c[2]) if floor else 9.0))
    for chart, instances in charts.items():
        # A door part in the middle of a stack is surrounded as all parts are at their joints: then only those count.
        middle = {key: v for key, v in instances.items() if v[0].endswith("_middle")}
        if {v[1] for v in middle.values()} == {v[1] for v in instances.values()}:
            instances = charts[chart] = middle
        picks = atlas.picks[chart] = [max(instances, key=lambda key: (*clean[chart][key], key == atlas.primary[chart]))]
        while len(picks) < min(PASSES, len(instances)):
            used = [instances[key] for key in picks]
            picks.append(min((key for key in instances if key not in picks),
                             key=lambda key: [sum(u[i] == instances[key][i] for u in used) for i in (2, 1, 0)]))
    return charts


def check_charts(items, atlas, charts):
    """No two baked triangles or charts share texels, and a chart used by both door states is baked in both."""
    problems = []
    for turn in range(PASSES):
        baked = {}
        for _name, parts, *_ in bake_layout(items):
            for part in parts:
                for face in part.f:
                    if face[4] != block_kit.HIDDEN and atlas.is_primary(part, face, turn):
                        baked.setdefault(face[4], []).append([atlas.uvs(part, face[4], uv)[1] for uv in face[3]])
        for chart, triangles in baked.items():
            area = sum(overlap_area(a, b) for i, a in enumerate(triangles) for b in triangles[i + 1:]) * 1e4
            if area > 1.0:
                problems.append(f"baked twice {chart} {area:.0f} cm2 in pass {turn}")
    rects = list(atlas.rects.items())
    for i, (chart, (x, y, w, h, _)) in enumerate(rects):
        for other, (x2, y2, w2, h2, _t) in rects[i + 1:]:
            if x < x2 + w2 and x2 < x + w and y < y2 + h2 and y2 < y + h:
                problems.append(f"charts overlap {chart} {other}")
    for chart, instances in charts.items():
        states = {state for _, state, _ in instances.values() if state in ("closed", "open")}
        missed = states - {instances[key][1] for key in atlas.picks[chart]}
        if missed:
            problems.append(f"moving occluder {chart}: {'/'.join(missed)} not baked")
    return sorted(set(problems))


def read_pixels(image):
    width, height = image.size
    pixels = numpy.empty(width * height * 4, dtype=numpy.float32)
    image.pixels.foreach_get(pixels)
    return pixels.reshape(height, width, 4)


def bake(items, atlas, args):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    print("DEVICE", use_gpu(scene), flush=True)
    images = {}
    for name in TEXTURES:
        image = bpy.data.images.new(name, args.size, args.size, alpha=False, float_buffer=False)
        if name != "blocks_albedo":
            image.colorspace_settings.name = "Non-Color"
        image.generated_color = {"blocks_albedo": (0.1, 0.08, 0.06, 1), "blocks_normal": (0.5, 0.5, 1, 1),
                                 "blocks_orm": (1, 0.8, 0, 1)}[name]
        images[name] = image

    raw, mask = (bpy.data.images.new(name, args.size, args.size, alpha=False, float_buffer=True, is_data=True)
                 for name in ("mask_pass", "mask"))
    raw.generated_color = (1, 1, 1, 1)
    bakes = {}

    def material_of(name):
        if name not in bakes:
            bakes[name] = block_materials.Bake(name, args.sources, mask, images["blocks_albedo"])
        return bakes[name].material

    # All primary faces go into one object so that the margin never runs over a neighbouring chart.
    bake_objects = []
    occluder = bpy.data.materials.new("occluder")
    for name, parts, x, neighbours, floor in bake_layout(items):
        bake_objects.append(make_object(name, standing(parts, floor), atlas, material_of, offset=(x, 0, 0), bake=True))
        for neighbour, height in neighbours:
            make_object(name + "_n", standing(neighbour), atlas, lambda _: occluder, offset=(x, 0, height))
        if floor:
            mesh = bpy.data.meshes.new("floor")
            mesh.from_pydata([(x - 0.9, -0.9, -0.5002), (x + 0.9, -0.9, -0.5002), (x + 0.9, 0.9, -0.5002),
                              (x - 0.9, 0.9, -0.5002)], [], [(0, 1, 2, 3)])
            bpy.context.collection.objects.link(bpy.data.objects.new("floor", mesh))
    bpy.ops.object.select_all(action="DESELECT")
    for obj in bake_objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = bake_objects[0]
    bpy.ops.object.join()

    scene.render.bake.use_clear = False
    scene.render.bake.margin = 16
    scene.render.bake.margin_type = "EXTEND"
    os.makedirs(args.out, exist_ok=True)
    mesh = bake_objects[0].data

    def use_layer(turn, samples):
        layer = mesh.uv_layers[UV_LAYERS[turn]]
        mesh.uv_layers.active = layer
        layer.active_render = True
        scene.cycles.samples = max(samples, 4)

    # Surfaces that share a chart have different neighbours: the mask is baked from several of them, the maps from one.
    materials, probe = list(mesh.materials), block_materials.probe(raw)
    for slot in range(len(materials)):
        mesh.materials[slot] = probe
    opened = None
    for turn in range(PASSES):
        use_layer(turn, args.samples // 4)
        bpy.ops.object.bake(type="EMIT", margin=16, use_clear=False)
        pixels = read_pixels(raw)
        if opened is None:
            opened = pixels
        print("BAKED mask pass", turn, f"{float((pixels[..., 0] > opened[..., 0] + 0.1).mean()):.1%} more open", flush=True)
        opened = numpy.maximum(opened, pixels)
    mask.pixels.foreach_set(opened.ravel())
    mask.update()
    for slot, material in enumerate(materials):
        mesh.materials[slot] = material

    for name, pass_name, kind, samples, step in (("blocks_albedo", "albedo", "EMIT", args.samples // 2, 3),
                                                 ("blocks_orm", "orm", "EMIT", args.samples // 2, 4),
                                                 ("blocks_normal", "normal", "NORMAL", 24, 2)):
        use_layer(0, samples)
        for material in bakes.values():
            material.use(pass_name, images[name])
        bpy.ops.object.bake(type=kind, margin=16, use_clear=False)
        print("BAKED", name, flush=True)
        write_png(images[name], os.path.join(args.out, name + ".png"), step)


def write_png(image, path, step):
    """8 bit RGB PNG with the best of three row filters. `step` drops the noisiest low bits."""
    width, height = image.size
    pixels = numpy.empty(width * height * 4, dtype=numpy.float32)
    image.pixels.foreach_get(pixels)
    rgb = pixels.reshape(height, width, 4)[::-1, :, :3]
    data = numpy.clip(numpy.rint(rgb * 255.0 / step) * step, 0, 255).astype(numpy.int16)

    left = numpy.zeros_like(data)
    left[:, 1:] = data[:, :-1]
    above = numpy.zeros_like(data)
    above[1:] = data[:-1]
    corner = numpy.zeros_like(data)
    corner[1:, 1:] = data[:-1, :-1]
    p = left + above - corner
    pa, pb, pc = numpy.abs(p - left), numpy.abs(p - above), numpy.abs(p - corner)
    paeth = numpy.where((pa <= pb) & (pa <= pc), left, numpy.where(pb <= pc, above, corner))
    best = None
    for kind, predicted in ((1, left), (2, above), (4, paeth)):
        rows = ((data - predicted) & 255).astype(numpy.uint8).reshape(height, width * 3)
        raw = numpy.concatenate([numpy.full((height, 1), kind, numpy.uint8), rows], axis=1).tobytes()
        packed = zlib.compress(raw, 9)
        if best is None or len(packed) < len(best):
            best = packed

    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", best) + chunk(b"IEND", b""))


# ---------------------------------------------------------------- export

def patch_glb(path):
    """Points the materials at the shared texture files, so that the textures are stored once next to the models."""
    with open(path, "rb") as f:
        data = f.read()
    length = struct.unpack_from("<I", data, 12)[0]
    gltf = json.loads(data[20:20 + length])
    rest = data[20 + length:]
    gltf["images"] = [{"uri": name + ".png"} for name in TEXTURES]
    gltf["samplers"] = [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}]
    gltf["textures"] = [{"source": i, "sampler": 0} for i in range(3)]
    for material in gltf["materials"]:
        material["pbrMetallicRoughness"] = {"baseColorTexture": {"index": 0}, "metallicRoughnessTexture": {"index": 2},
                                            "metallicFactor": 1.0, "roughnessFactor": 1.0}
        material["normalTexture"] = {"index": 1}
        material["occlusionTexture"] = {"index": 2}
        material.pop("doubleSided", None)
    text = json.dumps(gltf, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    body = struct.pack("<I4s", len(text), b"JSON") + text + rest
    with open(path, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + body)


def export(items, atlas, out):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    os.makedirs(out, exist_ok=True)
    for item, objects in items.items():
        slots = {name: bpy.data.materials.new(name) for name in ("blocks", "glass")}
        made = [make_object(name, standing(parts), atlas, lambda _, n=name: slots["glass" if n == "glass" else "blocks"])
                for name, parts in objects.items()]
        bpy.ops.object.select_all(action="DESELECT")
        for obj in made:
            obj.select_set(True)
        path = os.path.join(out, item + ".glb")
        bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_yup=True,
                                  export_animations=False, export_tangents=True, export_normals=True,
                                  export_image_format="NONE")
        patch_glb(path)
        for obj in made:
            mesh = obj.data
            bpy.data.objects.remove(obj)
            bpy.data.meshes.remove(mesh)
        for material in slots.values():
            bpy.data.materials.remove(material)


# ---------------------------------------------------------------- audit

def overlap_area(a, b):
    """Area shared by two triangles in a plane (Sutherland-Hodgman clipping)."""
    def cross(o, p, q):
        return (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])

    if cross(*a) < 0:
        a = a[::-1]
    if cross(*b) < 0:
        b = b[::-1]
    polygon = list(a)
    for i in range(3):
        p, q = b[i], b[(i + 1) % 3]
        kept = []
        for j, current in enumerate(polygon):
            previous = polygon[j - 1]
            now, before = cross(p, q, current), cross(p, q, previous)
            if (now >= 0) != (before >= 0):
                t = before / (before - now)
                kept.append((previous[0] + (current[0] - previous[0]) * t, previous[1] + (current[1] - previous[1]) * t))
            if now >= 0:
                kept.append(current)
        polygon = kept
        if len(polygon) < 3:
            return 0.0
    return 0.5 * abs(sum(polygon[i - 1][0] * p[1] - p[0] * polygon[i - 1][1] for i, p in enumerate(polygon)))


def coplanar_overlaps(mesh):
    """Area of triangles that lie in one plane, face the same way and cover each other (they would flicker)."""
    planes = {}
    for triangle in mesh.loop_triangles:
        points = [mesh.vertices[i].co for i in triangle.vertices]
        normal = (points[1] - points[0]).cross(points[2] - points[0])
        if normal.length < 1e-9:
            continue
        normal.normalize()
        key = tuple(round(v, 3) for v in normal) + (round(normal.dot(points[0]) / 0.0003),)
        planes.setdefault(key, []).append((points, normal))
    total = 0.0
    for members in planes.values():
        if len(members) < 2:
            continue
        axis = max(range(3), key=lambda i: abs(members[0][1][i]))
        keep = [i for i in range(3) if i != axis]
        flat = [[(p[keep[0]], p[keep[1]]) for p in points] for points, _ in members]
        boxes = [(min(p[0] for p in t), min(p[1] for p in t), max(p[0] for p in t), max(p[1] for p in t)) for t in flat]
        for i in range(len(flat)):
            for j in range(i + 1, len(flat)):
                a, b = boxes[i], boxes[j]
                if a[0] >= b[2] or b[0] >= a[2] or a[1] >= b[3] or b[1] >= a[3]:
                    continue
                area = overlap_area(flat[i], flat[j])
                if area > 2e-6:
                    total += area
    return total


def audit_exports(out):
    """Loads every exported file again and measures it."""
    report = {}
    for item in block_items.ITEMS:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=os.path.join(out, item + ".glb"))
        for obj in sorted((o for o in bpy.data.objects if o.type == "MESH"), key=lambda o: o.name):
            mesh = obj.data
            mesh.calc_loop_triangles()
            points = [obj.matrix_world @ v.co for v in mesh.vertices]
            low = [min(p[i] for p in points) for i in range(3)]
            high = [max(p[i] for p in points) for i in range(3)]
            flipped = 0
            for polygon in mesh.polygons:
                flipped += sum(1 for i in polygon.loop_indices if mesh.corner_normals[i].vector.dot(polygon.normal) < 0.05)
            uvs = mesh.uv_layers.active.uv
            outside = sum(1 for d in uvs if not (-0.001 <= d.vector.x <= 1.001 and -0.001 <= d.vector.y <= 1.001))
            report[f"{item}:{obj.name}"] = {
                "triangles": len(mesh.loop_triangles),
                # Godot axes: x, up, front
                "min": [round(low[0], 4), round(low[2], 4), round(-high[1], 4)],
                "max": [round(high[0], 4), round(high[2], 4), round(-low[1], 4)],
                "flipped_normals": flipped,
                "uv_outside": outside,
                "coplanar_overlap_cm2": round(coplanar_overlaps(mesh) * 1e4, 2),
                "materials": [m.name for m in mesh.materials],
                "uv_layers": len(mesh.uv_layers),
                "top_level": obj.parent is None,
            }
    problems = []
    for name, r in report.items():
        top = 0.3 if name.startswith("bed") else 0.5
        if r["triangles"] > TRIANGLE_BUDGET:
            problems.append(f"{name}: {r['triangles']} triangles")
        if min(r["min"]) < -0.5001 or max(r["max"][0], r["max"][2]) > 0.5001 or r["max"][1] > top + 0.0001:
            problems.append(f"{name}: outside the cell {r['min']} {r['max']}")
        if r["flipped_normals"] or r["uv_outside"] or not r["top_level"]:
            problems.append(f"{name}: normals/uv/hierarchy {r['flipped_normals']} {r['uv_outside']}")
        if r["coplanar_overlap_cm2"] > 4.0:
            problems.append(f"{name}: coplanar overlap {r['coplanar_overlap_cm2']} cm2")
        if name.startswith("door_wood:open"):
            pass
    return report, problems


# ---------------------------------------------------------------- preview

def aim(obj, position, target):
    obj.location = position
    obj.rotation_euler = (Vector(target) - Vector(position)).to_track_quat("-Z", "Y").to_euler()


def flat_material(name, colour, rough=0.85, noise=True):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    tree = material.node_tree
    bsdf = tree.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = rough
    if noise:
        texture = tree.nodes.new("ShaderNodeTexNoise")
        texture.inputs["Scale"].default_value = 2.5
        texture.inputs["Detail"].default_value = 8.0
        ramp = tree.nodes.new("ShaderNodeMapRange")
        ramp.inputs[1].default_value, ramp.inputs[2].default_value = 0.3, 0.7
        ramp.inputs[3].default_value, ramp.inputs[4].default_value = 0.7, 1.25
        mix = tree.nodes.new("ShaderNodeVectorMath")
        mix.operation = "SCALE"
        mix.inputs[0].default_value = colour
        geometry = tree.nodes.new("ShaderNodeNewGeometry")
        tree.links.new(geometry.outputs[0], texture.inputs["Vector"])
        tree.links.new(texture.outputs[0], ramp.inputs[0])
        tree.links.new(ramp.outputs[0], mix.inputs["Scale"])
        tree.links.new(mix.outputs[0], bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = (*colour, 1)
    return material


def wire_material():
    material = bpy.data.materials.new("wire")
    material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()
    output = tree.nodes.new("ShaderNodeOutputMaterial")
    wire = tree.nodes.new("ShaderNodeWireframe")
    wire.use_pixel_size = True
    wire.inputs[0].default_value = 1.1
    facing = tree.nodes.new("ShaderNodeLayerWeight")
    shade = tree.nodes.new("ShaderNodeMapRange")
    shade.inputs[3].default_value, shade.inputs[4].default_value = 0.6, 0.15
    mix = tree.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs[7].default_value = (0.01, 0.02, 0.05, 1)
    emission = tree.nodes.new("ShaderNodeEmission")
    tree.links.new(facing.outputs["Facing"], shade.inputs[0])
    tree.links.new(shade.outputs[0], mix.inputs[6])
    tree.links.new(wire.outputs[0], mix.inputs[0])
    tree.links.new(mix.outputs[2], emission.inputs[0])
    tree.links.new(emission.outputs[0], output.inputs[0])
    return material


def checker_material():
    material = bpy.data.materials.new("checker")
    material.use_nodes = True
    tree = material.node_tree
    bsdf = tree.nodes["Principled BSDF"]
    uv = tree.nodes.new("ShaderNodeUVMap")
    checker = tree.nodes.new("ShaderNodeTexChecker")
    checker.inputs["Scale"].default_value = 128.0  # one square = 16 texels
    checker.inputs["Color1"].default_value = (0.75, 0.75, 0.75, 1)
    checker.inputs["Color2"].default_value = (0.08, 0.2, 0.35, 1)
    tree.links.new(uv.outputs[0], checker.inputs["Vector"])
    tree.links.new(checker.outputs["Color"], bsdf.inputs["Base Color"])
    return material


class Studio:
    """One scene for review renders of the exported files."""

    def __init__(self, out, sources, folder):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.out, self.folder = out, folder
        os.makedirs(folder, exist_ok=True)
        scene = self.scene = bpy.context.scene
        scene.render.engine = "CYCLES"
        use_gpu(scene)
        scene.cycles.samples = 96
        scene.cycles.use_denoising = True
        scene.view_settings.view_transform = "Khronos PBR Neutral"
        world = scene.world = bpy.data.worlds.new("sky")
        world.use_nodes = True
        tree = world.node_tree
        self.background = tree.nodes["Background"]
        sky = tree.nodes.new("ShaderNodeTexEnvironment")
        sky.image = bpy.data.images.load(os.path.join(sources, block_sources.HDRI + "_1k.hdr"))
        coordinates = tree.nodes.new("ShaderNodeTexCoord")
        mapping = tree.nodes.new("ShaderNodeMapping")
        mapping.inputs["Rotation"].default_value = (0, 0, math.radians(115))
        tree.links.new(coordinates.outputs["Generated"], mapping.inputs[0])
        tree.links.new(mapping.outputs[0], sky.inputs[0])
        self.sky = sky
        self.camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
        scene.collection.objects.link(self.camera)
        scene.camera = self.camera
        bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, -0.5005))
        floor = bpy.context.object
        floor.data.materials.append(flat_material("ground", (0.16, 0.135, 0.11)))
        self.floor = floor
        self.lights = []
        self.objects = []
        self.wire, self.checker = wire_material(), checker_material()

    def load(self, item, names=None, at=(0, 0, 0)):
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=os.path.join(self.out, item + ".glb"))
        fresh = [o for o in bpy.data.objects if o not in before]
        keep = []
        for obj in fresh:
            base = obj.name.split(".")[0]
            if names is not None and base not in names:
                bpy.data.objects.remove(obj)
                continue
            obj.location = Vector(obj.location) + Vector(at)
            keep.append(obj)
        self.objects += keep
        return keep

    def clear(self):
        for obj in self.objects + self.lights:
            bpy.data.objects.remove(obj)
        self.objects, self.lights = [], []

    def light(self, kind, position, energy, colour, target=(0, 0, 0), size=None):
        data = bpy.data.lights.new("light", kind)
        data.energy, data.color = energy, colour
        if size is not None and kind == "POINT":
            data.shadow_soft_size = size
        if kind == "SUN":
            data.angle = math.radians(1.5)
        obj = bpy.data.objects.new("light", data)
        self.scene.collection.objects.link(obj)
        aim(obj, position, target)
        self.lights.append(obj)
        return obj

    def shot(self, name, position, target, lens, size=(900, 900), mode="day", glow=False):
        for obj in self.lights:
            bpy.data.objects.remove(obj)
        self.lights = []
        tree = self.scene.world.node_tree
        for link in list(self.background.inputs["Color"].links):
            tree.links.remove(link)
        override = None
        lamp_at = None
        for obj in self.objects:
            if obj.name.split(".")[0] == "glass":
                obj.visible_shadow = False
                lamp_at = obj.location
                for material in obj.data.materials:
                    bsdf = material.node_tree.nodes.get("Principled BSDF")
                    if bsdf:
                        base = bsdf.inputs["Base Color"]
                        if base.links:
                            material.node_tree.links.new(base.links[0].from_socket, bsdf.inputs["Emission Color"])
                        strength = 0.0
                        if glow or mode == "night":
                            strength = 5.0 if mode == "night" else 2.0
                            tint = material.node_tree.nodes.get("tint") or material.node_tree.nodes.new("ShaderNodeVectorMath")
                            tint.name, tint.operation = "tint", "MULTIPLY"
                            tint.inputs[1].default_value = LAMP_COLOUR
                            if base.links:
                                material.node_tree.links.new(base.links[0].from_socket, tint.inputs[0])
                                material.node_tree.links.new(tint.outputs[0], bsdf.inputs["Emission Color"])
                        bsdf.inputs["Emission Strength"].default_value = strength
        if mode == "night":
            self.background.inputs["Color"].default_value = (0.03, 0.05, 0.095, 1)
            self.background.inputs["Strength"].default_value = 1.0
            self.light("SUN", (-3, -2, 4), 0.3, (0.55, 0.68, 1.0))
            if lamp_at is not None:
                self.light("POINT", lamp_at, 110.0, LAMP_COLOUR, size=0.15)
            else:
                self.light("POINT", (1.25, -0.95, 0.75), 85.0, LAMP_COLOUR, size=0.12)
        elif mode == "day":
            tree.links.new(self.sky.outputs[0], self.background.inputs["Color"])
            self.background.inputs["Strength"].default_value = 0.85
            # The sun keeps its angle to the camera, so that the side and back views are not in shade.
            turn = Matrix.Rotation(math.atan2(position[0] - target[0], target[1] - position[1]), 3, "Z")
            self.light("SUN", turn @ Vector((-2.2, -3.0, 3.5)), 2.2, (1.0, 0.93, 0.82))
        else:
            self.background.inputs["Color"].default_value = (0.6, 0.6, 0.6, 1)
            self.background.inputs["Strength"].default_value = 1.0
            override = self.wire if mode == "wire" else self.checker
        self.floor.hide_render = mode == "wire"
        bpy.context.view_layer.material_override = override
        camera = self.camera.data
        camera.lens = lens
        aim(self.camera, position, target)
        self.scene.render.resolution_x, self.scene.render.resolution_y = size
        self.scene.render.filepath = os.path.join(self.folder, name + ".png")
        bpy.ops.render.render(write_still=True)


def eye_position(distance=1.5, azimuth=33.0):
    a = math.radians(azimuth)
    return (math.sin(a) * distance, -math.cos(a) * distance, -0.5 + 1.7)


def turntable(studio, name, lamp=False):
    target = (0, 0, -0.01)
    studio.shot(name + "_front", (0, -3.2, 0.05), target, 85, glow=False)
    studio.shot(name + "_side", (3.2, 0, 0.05), target, 85)
    studio.shot(name + "_back", (0, 3.2, 0.05), target, 85)
    studio.shot(name + "_eye", eye_position(), (0, 0, -0.1), 48, size=(1400, 1400))
    studio.shot(name + "_night", eye_position(), (0, 0, -0.1), 48, mode="night")
    studio.shot(name + "_wire", eye_position(), (0, 0, -0.1), 48, mode="wire")
    studio.shot(name + "_uv", eye_position(), (0, 0, -0.1), 48, mode="uv")


def preview(args):
    studio = Studio(args.out, args.sources, args.preview)
    for item in ("chest_wood", "chest_metal", "bed", "lamp"):
        studio.load(item)
        turntable(studio, item)
        studio.clear()
    studio.load("door_wood", ["closed_single"])
    turntable(studio, "door_wood")
    studio.clear()
    studio.load("door_wood", ["open_single"])
    studio.shot("door_wood_open", eye_position(azimuth=25), (0, 0, -0.1), 48, size=(1400, 1400))
    studio.clear()
    for state in ("closed", "open"):
        for height, part in enumerate(("bottom", "middle", "top")):
            studio.load("door_wood", [f"{state}_{part}"], at=(0, 0, height))
        studio.shot(f"door_wood_stack_{state}", (1.6, -4.3, 1.2), (0, 0, 0.95), 50, size=(900, 1400))
        studio.clear()

    studio.load("chest_wood", at=(-2.5, 0, 0))
    studio.load("chest_metal", at=(-1.25, 0, 0))
    studio.load("bed", at=(0.05, 0, 0))
    studio.load("door_wood", ["closed_bottom"], at=(1.35, 0.1, 0))
    studio.load("door_wood", ["closed_top"], at=(1.35, 0.1, 1))
    studio.load("lamp", at=(2.6, 0, 0))
    studio.shot("group_day", (0.9, -6.9, 1.5), (0.05, 0, 0.16), 37, size=(1600, 900), glow=True)


# ---------------------------------------------------------------- main

def main():
    args = parse_args()
    args.out = os.path.abspath(args.out)
    args.sources = os.path.abspath(args.sources)
    if args.stage == "all":
        block_sources.fetch(args.sources)
        bpy.ops.wm.read_factory_settings(use_empty=True)
        items = {name: build() for name, build in block_items.ITEMS.items()}
        atlas = block_kit.Atlas([parts for objects in items.values() for parts in objects.values()], args.size)
        dense = sorted(atlas.density * atlas.prio[c] for c in atlas.rects)
        print(f"ATLAS density {atlas.density:.0f} px/m, used {atlas.used:.0%}, charts {len(atlas.rects)}, "
              f"lowest {dense[0]:.0f}", flush=True)
        for name, objects in items.items():
            print("TRIANGLES", name, {k: sum(len(p.f) for p in v) for k, v in objects.items()}, flush=True)
        export(items, atlas, args.out)
        items = {name: build() for name, build in block_items.ITEMS.items()}
        atlas = block_kit.Atlas([parts for objects in items.values() for parts in objects.values()], args.size)
        charts = bake_picks(items, atlas)
        chart_problems = check_charts(items, atlas, charts)
        print("ATLAS chart check:", "; ".join(chart_problems) or "OK", flush=True)
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bake(items, atlas, args)
    if args.stage in ("all", "audit"):
        report, problems = audit_exports(args.out)
        if args.stage == "all":
            problems += chart_problems
        atlas_info = {"density_px_per_m": round(atlas.density), "used": round(atlas.used, 3)} if args.stage == "all" else {}
        total = sum(os.path.getsize(os.path.join(args.out, f)) for f in os.listdir(args.out))
        report = {"atlas": atlas_info, "total_bytes": total, "objects": report, "problems": problems}
        target = os.path.join(args.preview or args.out, "audit.json")
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=1)
        print("AUDIT", "OK" if not problems else "PROBLEMS " + "; ".join(problems), flush=True)
    if args.preview:
        preview(args)
    print("BLOCKS OK")


if __name__ == "__main__":
    main()
