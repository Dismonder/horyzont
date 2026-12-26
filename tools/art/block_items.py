"""The five functional blocks of block_models.py.

Blender axes: X right, Y back, Z up, so the front of an item faces -Y (glTF and Godot +Z). The block cell is -0.5..0.5 on every
axis and an item stands on z = -0.5. Each function returns {object name: [parts]}.
"""

import math

from mathutils import Matrix

from block_kit import (HIDDEN, Part, arc_points, bolt, box, circle_section, cushion, lathe, mirrored_sheet, polygon_section,
                       rect_section, rivet, rod, rounded_box, sweep, turned)

X, Y, Z = 0, 1, 2
FRONT, BACK = (0, -1, 0), (0, 1, 0)


def span(sign, near, far):
    """A range on the positive or the negative side of an axis."""
    return (near, far) if sign > 0 else (-far, -near)


def four(parts):
    """The same parts on all four sides."""
    return [p for q in range(4) for p in turned(parts, q)]


def both(parts):
    """The parts and their copy on the opposite side."""
    return parts + turned(parts, 2)


# ---------------------------------------------------------------- wooden chest

LID_RADIUS, LID_CENTRE, LID_HALF_ANGLE = 0.6544, -0.1924, math.radians(45.0)


def lid_point(angle, radius):
    """(y, z) on the arched lid; angle from the vertical, negative towards the front."""
    return (math.sin(angle) * radius, LID_CENTRE + math.cos(angle) * radius)


def chest_wood():
    k = "cw/"
    out = [box((-0.415, 0.415), (-0.415, 0.415), (-0.43, 0.2), 0, "dark", k + "core", hidden="all")]

    front = []
    for i in range(4):
        z0 = -0.44 + i * 0.14
        front.append(box((-0.40, 0.40), (-0.463, -0.414), (z0 + 0.001, z0 + 0.139), 0.007, "wood", f"{k}front{i}", grain=X,
                         end_mat="wood_end", hidden=("+y", "-x", "+x")))
    out += both(front)
    side = []
    for i in range(4):
        z0 = -0.44 + i * 0.14
        plank = box((0.414, 0.463), (-0.40, 0.40), (z0 + 0.001, z0 + 0.139), 0.007, "wood", f"{k}side{i}", grain=Y,
                    end_mat="wood_end", hidden=("-x", "-y", "+y"))
        side.append(rechart(plank, {":+x": f"{k}front{(i + 2) % 4}:-y"}))
    out += both(side)

    post = box((0.392, 0.474), (-0.474, -0.392), (-0.443, 0.125), 0.012, "wood_dark", k + "post", grain=Z, end_mat="wood_end",
               hidden=("-x", "+y", "-z"))
    out += four([post])

    foot = box((0.37, 0.478), (-0.478, -0.37), (-0.5, -0.441), 0.012, "iron", k + "foot", prio=0.7)
    out += four([foot])

    # Mouldings: body rim, then the lid's lower rim; the dark core between them reads as the lid seam.
    for name, z, mat in (("rim", (0.118, 0.165), "wood_dark"), ("lidrim", (0.173, 0.218), "iron")):
        long_ = box((-0.473, 0.473), (-0.473, -0.428), z, 0.009, mat, k + name, grain=X,
                    end_mat="wood_end" if mat == "wood_dark" else None, hidden=("+y",))
        short = box((0.428, 0.473), (-0.428, 0.428), z, 0.009, mat, k + name + "s", grain=Y, hidden=("-x", "-y", "+y"))
        out += both([long_]) + both([short])

    # Lid: a lip board, six boards along the arch and two gable boards.
    lip = box((-0.430, 0.430), (-0.463, -0.42), (0.217, 0.272), 0.007, "wood", k + "lip", grain=X, hidden=("+y", "-x", "+x"))
    out += both([lip])
    for i in range(6):
        a0 = -LID_HALF_ANGLE + i * LID_HALF_ANGLE / 3 + 0.003
        a1 = a0 + LID_HALF_ANGLE / 3 - 0.006
        angles = [a1 + (a0 - a1) * j / 3 for j in range(4)]
        ring = [lid_point(a, LID_RADIUS) for a in angles] + [lid_point(a, LID_RADIUS - 0.045) for a in reversed(angles)]
        groups = ["top"] * 3 + ["end1"] + ["under"] * 3 + ["end0"]
        board = sweep([(-0.432, 0, 0), (0.432, 0, 0)], polygon_section(ring, 0.006, groups), "wood", f"{k}lid{i}",
                      hidden=("under", "end0", "end1", "cap"))
        out.append(rechart(board, {f"lid{i}:top": f"{k}lid{min(i, 5 - i)}:top"}))  # the back shares the texels of the front
    gable = [(-0.463, 0.217), (0.463, 0.217), (0.463, 0.27)]
    gable += [lid_point(LID_HALF_ANGLE - LID_HALF_ANGLE * 2 * j / 10, LID_RADIUS - 0.006) for j in range(1, 10)]
    gable += [(-0.463, 0.27)]
    gable_board = sweep([(0.428, 0, 0), (0.474, 0, 0)], polygon_section(gable, 0.008), "wood", k + "gable", cap_chamfer=0.006,
                        hidden=("cap0",))
    out += both([gable_board])

    # Iron arcs over the joint of the lid boards and the gables.
    for sx in (-1, 1):
        x = sx * 0.449
        path = [(x, -0.469, 0.218), (x, -0.469, 0.262)]
        path += [(x, *lid_point(-LID_HALF_ANGLE + LID_HALF_ANGLE * 2 * j / 12, LID_RADIUS + 0.003)) for j in range(13)]
        path += [(x, 0.469, 0.262), (x, 0.469, 0.218)]
        out.append(sweep(path, rect_section(0.014, 0.048, 0.004), "iron", k + "lidedge", up=(1, 0, 0), hidden=("-a",)))
        for a in (-0.66, 0.66):
            y, z = lid_point(a, LID_RADIUS + 0.0098)
            out.append(rivet((x, y, z), (0, math.sin(a), math.cos(a)), 0.012, "iron", k + "rivet"))

    # Iron bands.
    for x in (-0.27, 0.27):
        body = box((x - 0.035, x + 0.035), (-0.476, -0.461), (-0.44, 0.165), 0.004, "iron", k + "band", grain=Z, hidden=("+y",))
        out += both([body])
        radius = LID_RADIUS + 0.004
        path = [(x, -0.469, 0.176), (x, -0.469, 0.262)]
        path += [(x, *lid_point(-LID_HALF_ANGLE + LID_HALF_ANGLE * 2 * j / 12, radius)) for j in range(13)]
        path += [(x, 0.469, 0.262), (x, 0.469, 0.176)]
        out.append(sweep(path, rect_section(0.014, 0.07, 0.004), "iron", k + "lidband", up=(1, 0, 0), hidden=("-a",)))
        for z in (-0.40, -0.22, -0.04, 0.13):
            out += both([rivet((x, -0.476, z), FRONT, 0.014, "iron", k + "rivet")])
        for a in (-0.62, -0.31, 0.0, 0.31, 0.62):
            y, z = lid_point(a, LID_RADIUS + 0.0108)
            out.append(rivet((x, y, z), (0, math.sin(a), math.cos(a)), 0.014, "iron", k + "rivet"))
        out += both([rivet((x, -0.476, 0.235), FRONT, 0.014, "iron", k + "rivet")])

    # Corner irons with nail heads, low and on the lid.
    for name, z in (("corner", (-0.441, -0.318)), ("lidcorner", (0.176, 0.272))):
        plates = [box((0.335, 0.481), (-0.481, -0.473), z, 0.003, "iron", k + name, hidden=("+y",)),
                  box((0.473, 0.481), (-0.473, -0.335), z, 0.003, "iron", k + name + "s", hidden=("-x",))]
        plates += [rivet((0.365, -0.481, (z[0] + z[1]) / 2), FRONT, 0.011, "iron", k + "rivet"),
                   rivet((0.481, -0.365, (z[0] + z[1]) / 2), (1, 0, 0), 0.011, "iron", k + "rivet")]
        out += four(plates)

    # Hasp and lock on the front.
    out += [box((-0.048, 0.048), (-0.482, -0.468), (0.15, 0.262), 0.005, "iron", k + "hasp", hidden=("+y",)),
            box((-0.072, 0.072), (-0.491, -0.466), (0.025, 0.156), 0.012, "iron", k + "lock", hidden=("+y",)),
            lathe((0, -0.491, 0.09), [(0.032, -0.002), (0.030, 0.004), (0.022, 0.006), (0.0, 0.006)], 16, "brass", k + "escutcheon",
                  direction=FRONT),
            lathe((0, -0.4975, 0.098), [(0.008, -0.001), (0.0, 0.001)], 8, "dark", k + "keyhole", direction=FRONT),
            box((-0.004, 0.004), (-0.4985, -0.495), (0.075, 0.095), 0.001, "dark", k + "keyslot")]
    out += [rivet((sx * 0.03, -0.482, z), FRONT, 0.009, "iron", k + "rivet") for sx in (-1, 1) for z in (0.175, 0.238)]
    out += [rivet((sx * 0.052, -0.491, z), FRONT, 0.008, "iron", k + "rivet") for sx in (-1, 1) for z in (0.042, 0.139)]

    # Drop handles on the sides.
    handle = []
    for y in (-0.12, 0.12):
        handle.append(box((0.461, 0.472), (y - 0.032, y + 0.032), (-0.028, 0.048), 0.004, "iron", k + "hplate", hidden=("-x",)))
        handle += [rivet((0.472, y, z), (1, 0, 0), 0.008, "iron", k + "rivet") for z in (-0.014, 0.035)]
    path = [(0.468, -0.12, 0.012), (0.485, -0.12, 0.008), (0.488, -0.117, -0.045), (0.488, -0.09, -0.066), (0.488, 0.09, -0.066),
            (0.488, 0.117, -0.045), (0.485, 0.12, 0.008), (0.468, 0.12, 0.012)]
    handle.append(sweep(path, circle_section(0.011, 8), "iron", k + "handle", up=(1, 0, 0), cap_chamfer=0.003))
    out += both(handle)
    return {"body": out}


# ---------------------------------------------------------------- metal chest

def chest_metal():
    k = "cm/"
    out = [box((-0.428, 0.428), (-0.428, 0.428), (-0.455, 0.27), 0, "dark", k + "core", hidden="all")]
    out += four([box((0.386, 0.476), (-0.476, -0.386), (-0.466, 0.218), 0.022, "paint_dark", k + "post", grain=Z,
                     hidden=("-x", "+y"))])
    out += four([box((0.378, 0.47), (-0.47, -0.378), (-0.5, -0.466), 0.008, "rubber", k + "foot", prio=0.6)])
    out += four([box((-0.387, 0.387), (-0.466, -0.41), (-0.466, -0.392), 0.012, "paint_dark", k + "lowrail", grain=X,
                     hidden=("+y", "-x", "+x"))])
    out += four([box((-0.387, 0.387), (-0.466, -0.41), (0.148, 0.216), 0.012, "paint_dark", k + "toprail", grain=X,
                     hidden=("+y", "-x", "+x"))])

    # Pressed panels: all four walls share one chart set (the side plates are narrower).
    def panel(width):
        parts = [box((-0.39, 0.39), (-0.442, -0.41), (-0.394, 0.15), 0.004, "paint", k + "panel", grain=X,
                     hidden=("+y", "-x", "+x", "-z", "+z"), prio=0.5),
                 box((-width, width), (-0.458, -0.440), (-0.325, 0.07), 0.014, "paint", k + "plate", grain=X, hidden=("+y",))]
        for z in (-0.215, -0.045):
            parts.append(box((-width + 0.05, width - 0.05), (-0.468, -0.456), (z - 0.026, z + 0.026), 0.010, "paint",
                             k + "rib", grain=X, hidden=("+y",)))
        parts.append(box((-width, width), (-0.4445, -0.441), (0.094, 0.122), 0.001, "accent", k + "stripe", grain=X,
                         hidden=("+y",)))
        parts += [bolt((sx * 0.352, -0.442, z), FRONT, 0.016, "steel", k + "bolt") for sx in (-1, 1) for z in (-0.355, 0.035)]
        parts += [bolt((sx * (width - 0.035), -0.458, z), FRONT, 0.011, "steel", k + "bolt") for sx in (-1, 1)
                  for z in (-0.29, 0.035)]
        return parts

    out += both(panel(0.30))
    out += both(turned(panel(0.27), 1))

    # Grips on the sides.
    grip = [box((0.452, 0.47), (-0.165, 0.165), (-0.005, 0.062), 0.006, "rubber", k + "gripback", hidden=("-x",))]
    grip += [box((0.46, 0.488), (y - 0.022, y + 0.022), (0.004, 0.052), 0.008, "steel", k + "gripend", hidden=("-x",))
             for y in (-0.135, 0.135)]
    grip.append(rod((0.48, -0.13, 0.028), (0.48, 0.13, 0.028), 0.015, "steel", k + "grip"))
    out += both(grip)

    # Lid with three stiffening ribs and corner caps.
    half = box((0.0, 0.474), (-0.474, 0.474), (0.236, 0.428), 0.03, "paint", k + "lid", grain=Y, hidden=("-z", "-x"),
               flush=("-x",))
    out += both([rechart(half, {":+y": k + "lid:-y"})])
    for x in (-0.235, 0.0, 0.235):
        out.append(box((x - 0.055, x + 0.055), (-0.355, 0.355), (0.424, 0.448), 0.012, "paint", k + "rib_top", grain=Y,
                       hidden=("-z",)))
    cap = [box((0.368, 0.483), (-0.483, -0.368), (0.229, 0.455), 0.024, "paint_dark", k + "cap", hidden=("-z",)),
           bolt((0.425, -0.425, 0.455), (0, 0, 1), 0.017, "steel", k + "bolt"),
           bolt((0.425, -0.483, 0.30), FRONT, 0.011, "steel", k + "bolt")]
    out += four(cap)
    out += four([bolt((0.431, -0.476, z), FRONT, 0.012, "steel", k + "bolt") for z in (-0.41, -0.10, 0.18)])

    # Two over-centre latches on the front, two hinges on the back.
    for x in (-0.215, 0.215):
        out += [box((x - 0.047, x + 0.047), (-0.481, -0.462), (0.118, 0.208), 0.006, "steel", k + "latchbase", hidden=("+y",)),
                box((x - 0.04, x + 0.04), (-0.485, -0.468), (0.262, 0.316), 0.006, "steel", k + "catch", hidden=("+y",)),
                box((x - 0.028, x + 0.028), (-0.496, -0.481), (0.14, 0.285), 0.006, "accent", k + "lever", grain=Z),
                rod((x - 0.042, -0.486, 0.142), (x + 0.042, -0.486, 0.142), 0.012, "steel", k + "pivot"),
                box((x - 0.014, x + 0.014), (-0.499, -0.492), (0.268, 0.292), 0.002, "steel", k + "lip")]
        out += [rivet((x + sx * 0.033, -0.481, 0.19), FRONT, 0.008, "steel", k + "rivet") for sx in (-1, 1)]
        out += [rivet((x + sx * 0.027, -0.485, 0.29), FRONT, 0.008, "steel", k + "rivet") for sx in (-1, 1)]
        out += [rod((x - 0.07, 0.48, 0.226), (x + 0.07, 0.48, 0.226), 0.016, "steel", k + "hinge"),
                box((x - 0.065, x + 0.065), (0.462, 0.48), (0.16, 0.222), 0.005, "steel", k + "hingeplate", hidden=("-y",)),
                box((x - 0.065, x + 0.065), (0.47, 0.481), (0.232, 0.29), 0.004, "steel", k + "hingeplate2", hidden=("-y",))]
    return {"body": out}


# ---------------------------------------------------------------- bed

def bed():
    k = "bed/"
    out = []
    for sx in (-1, 1):
        x = span(sx, 0.392, 0.47)
        for name, y, top in (("footpost", (-0.482, -0.404), -0.085), ("headpost", (0.404, 0.482), 0.262)):
            post = box(x, y, (-0.5, top), 0.014, "wood_bed", k + name, grain=Z, end_mat="wood_end")
            out.append(rechart(post, {":-x": f"{k}{name}:+x", ":-y": f"{k}{name}:+y"}))
        out.append(lathe((sx * 0.431, 0.443, 0.262),
                         [(0.022, -0.002), (0.022, 0.006), (0.034, 0.016), (0.030, 0.030), (0.016, 0.037), (0.0, 0.038)], 14,
                         "wood_bed", k + "knob"))
        out.append(lathe((sx * 0.431, -0.443, -0.085), [(0.026, -0.002), (0.024, 0.008), (0.012, 0.016), (0.0, 0.017)], 12,
                         "wood_bed", k + "footknob"))
        rail = box(span(sx, 0.408, 0.462), (-0.41, 0.41), (-0.345, -0.205), 0.010, "wood_bed", k + "siderail", grain=Y,
                   hidden=("-x" if sx > 0 else "+x",))
        out.append(rechart(rail, {":-x": k + "siderail:+x"}))
        for y in (-0.443, 0.443):
            out.append(rivet((sx * 0.47, y, -0.275), (sx, 0, 0), 0.015, "iron", k + "rivet"))
    board = box((-0.395, 0.395), (-0.466, -0.424), (-0.35, -0.155), 0.010, "wood_bed", k + "footboard", grain=X,
                hidden=("-x", "+x"))
    out.append(rechart(board, {":+y": k + "footboard:-y"}))
    for name, z in (("head_low", (-0.215, -0.07)), ("head_mid", (-0.045, 0.10)), ("head_top", (0.135, 0.228))):
        board = box((-0.395, 0.395), (0.424, 0.466), z, 0.010, "wood_bed", k + name, grain=X, hidden=("-x", "+x"))
        out.append(rechart(board, {":+y": f"{k}{name}:-y"}))
    out.append(box((-0.41, 0.41), (-0.42, 0.42), (-0.285, -0.255), 0.004, "dark", k + "slats", hidden="all"))

    # Mattress with piped seams.
    out.append(rounded_box((-0.405, 0.405), (-0.412, 0.402), (-0.256, -0.088), 0.045, 3, "ticking", k + "mattress",
                           prio=0.5, hidden=("-z",), low=("+z",)))
    for z in (-0.103, -0.241):
        r = 0.04
        loop = []
        for cx, cy, a in ((0.405 - r, 0.402 - r, 0), (-0.405 + r, 0.402 - r, 1), (-0.405 + r, -0.412 + r, 2), (0.405 - r, -0.412 + r, 3)):
            loop += arc_points((cx, cy, z), r, a * math.pi / 2, (a + 1) * math.pi / 2, 3, plane="xy")
        out.append(sweep(loop, circle_section(0.0075, 6), "ticking", k + "piping", up=(0, 0, 1), closed=True, prio=0.6))

    # Blanket: lies on the mattress, rolls over both sides and the foot, with soft folds.
    top = -0.072

    def drape(value, edge, radius):
        """Distance past the flat edge -> (horizontal reach, drop)."""
        if value <= edge:
            return value, 0.0
        arc = radius * math.pi / 2
        d = value - edge
        if d < arc:
            a = d / radius
            return edge + math.sin(a) * radius, radius * (1 - math.cos(a))
        return edge + radius, radius + (d - arc)

    def folds(x, y):
        wave = (0.008 * math.sin(9.0 * x + 4.0 * y) * math.sin(5.0 * y - 2.0 * x + 1.3)
                + 0.005 * math.sin(17.0 * y + 3.0 * x))
        return (max(wave, -0.004) + 0.016 * math.exp(-((y - 0.35 * x + 0.12) / 0.05) ** 2)
                + 0.012 * math.exp(-((y + 0.5 * x + 0.27) / 0.045) ** 2))

    def blanket(s, t):
        across = (s - 0.5) * 2 * 0.53
        along = 0.14 - (1 - t) * 0.66  # t = 0 at the foot end of the cloth
        reach_x, drop_x = drape(abs(across), 0.385, 0.045)
        reach_y, drop_y = drape(max(-along, 0.0), 0.388, 0.045)
        x = math.copysign(reach_x, across)
        y = along if along > 0 else -reach_y
        over_x, over_y = abs(across) - 0.385, -along - 0.388
        if over_x > 0 and over_y > 0:  # the corner hangs as one round flap instead of folding through itself
            d = math.hypot(over_x, over_y)
            reach, drop_x = drape(d, 0.0, 0.045)
            drop_y = drop_x
            x = math.copysign(0.385 + reach * over_x / d, across)
            y = -(0.388 + reach * over_y / d)
        drop = max(drop_x, drop_y)
        wave = 0.012 * math.sin(14 * y + 2 * x) * min(drop_x * 12, 1.0) + 0.012 * math.sin(15 * x) * min(drop_y * 12, 1.0)
        x += math.copysign(max(wave, -0.004) if drop_x > 0.03 else 0.0, across)
        return (x, y - (wave if drop_y > 0.03 else 0.0), top - drop + folds(x, y) * (1.0 if drop < 0.02 else 0.3))

    out += mirrored_sheet(24, 20, blanket, 0.011, "blanket", k + "blanket")

    def turndown(s, t):
        x, y, z = blanket(s, 1.0)
        y = 0.04 + t * 0.125
        base = blanket(s, max(0.0, min(1.0, (y - 0.14) / 0.66 + 1.0)))
        lift = 0.014 + 0.012 * math.sin(math.pi * min(t * 1.15, 1.0)) ** 0.5
        return (base[0] * 1.004, y, (base[2] if y <= 0.14 else z) + lift)

    out += mirrored_sheet(24, 4, turndown, 0.014, "linen", k + "turndown", under="linen")
    out.append(cushion((0.0, 0.282, -0.038), (0.29, 0.125, 0.062), "linen", k + "pillow", rings=12, around=24))
    return {"body": out}


# ---------------------------------------------------------------- wooden door

JAMB, LEAF_HALF, FACE = 0.43, 0.40, 0.40


def upright(x, y, z0, z1, chamfer, mat, key, ends, hidden=(), prio=1.0, low=()):
    """A board standing along Z. `ends` = (close the bottom, close the top): open ends meet the next door part."""
    section = rect_section(x[1] - x[0], y[1] - y[0], chamfer)
    cx, cy = (x[0] + x[1]) / 2, (y[0] + y[1]) / 2
    return sweep([(cx, cy, z0), (cx, cy, z1)], section, mat, key, up=(0, 1, 0), caps=ends, hidden=hidden, prio=prio, low=low)


def lying(x0, x1, y, z, chamfer, mat, key, hidden=(), prio=1.0, low=()):
    """A beam along X; section a = Y, b = Z."""
    section = rect_section(y[1] - y[0], z[1] - z[0], chamfer)
    cy, cz = (y[0] + y[1]) / 2, (z[0] + z[1]) / 2
    return sweep([(x0, cy, cz), (x1, cy, cz)], section, mat, key, hidden=hidden, prio=prio, low=low)


def rechart(part, mapping):
    """Sends faces to other charts: {chart suffix: chart name}."""
    for i, f in enumerate(part.f):
        for suffix, name in mapping.items():
            if f[4].endswith(suffix):
                part.f[i] = (*f[:4], name, *f[5:8], f[4])
                break
    return part


def mirrored(parts):
    """The parts and their mirror images across the doorway (front to back)."""
    return parts + [p.transformed(Matrix.Scale(-1, 4, (0, 1, 0))) for p in parts]


def lintel(x0, x1, z):
    """Five planks between the front and the back beam, textured with the leaf boards."""
    out = []
    for i in range(5):
        y0 = -0.398 + i * 0.1592
        plank = lying(x0, x1, (y0, y0 + 0.1592), z, 0.004, "wood_frame", "door/lintel", hidden=("+a", "-a"))
        out.append(rechart(plank, {":+b": "door/side", ":-b": "door/side"}))
    return out


def door_closed(bottom_end, top_end):
    """bottom_end / top_end: no door part below / above, so the frame closes there."""
    k = "door/"
    z0, z1 = -0.5, 0.5
    ends = (bottom_end, top_end)
    out, reveals = [], []
    # Five boards across the leaf; the back of a board uses the chart of its front.
    width = 2 * (JAMB + 0.002) / 5
    for i in range(5):
        x0 = -(JAMB + 0.002) + i * width
        board = upright((x0 - 0.0006, x0 + width + 0.0006), (-LEAF_HALF, LEAF_HALF), z0, z1, 0.008, "wood_door", f"{k}board{i}",
                        (False, False), hidden=("+a", "-a"))
        out.append(rechart(board, {":+b": f"{k}board{i}:-b"}))

    for sx in (-1, 1):
        inner, outer = ("+a", "-a") if sx < 0 else ("-a", "+a")
        jamb = upright(span(sx, JAMB, 0.5), (-0.5, -0.398), z0, z1, 0.008, "wood_frame", k + "jamb", ends, low=(outer,))
        stop = upright(span(sx, JAMB - 0.016, JAMB + 0.004), (-FACE - 0.034, -FACE + 0.004), z0 + 0.001 * bottom_end,
                       z1 - 0.001 * top_end, 0.006, "wood_dark", k + "stop", ends, hidden=(outer,))
        if sx > 0:  # the right jamb is the left one mirrored: same texels
            jamb = rechart(jamb, {"jamb:-a": k + "jamb:+a", "jamb:+a": k + "jamb:-a"})
            stop = rechart(stop, {"stop:-a": k + "stop:+a"})
        reveals += [jamb, stop]
        for i in range(5):
            y0 = -0.398 + i * 0.1592
            core = upright(span(sx, JAMB + 0.007, 0.4997), (y0, y0 + 0.1592), z0, z1, 0.0, "wood_frame", k + "core", ends,
                           hidden=(inner, "-b", "+b"))
            out.append(rechart(core, {":" + outer: k + "side"}))
    out += both(reveals)

    for sy, side in ((-1, "F"), (1, "B")):
        strap = box((-JAMB + 0.004, 0.31), span(sy, FACE - 0.003, FACE + 0.011), (-0.036, 0.036), 0.004, "iron", k + "strap",
                    hidden=("+y" if sy < 0 else "-y",))
        out.append(rechart(strap, {":+y": k + "strap:-y"}))
        out.append(lathe((0.31, sy * (FACE - 0.004), 0.0), [(0.052, 0.0), (0.050, 0.015), (0.040, 0.017), (0.0, 0.017)], 16,
                         "iron", k + "strapend", direction=(0, sy, 0)))
        for x in (-0.34, -0.19, -0.04, 0.11, 0.31):
            out.append(rivet((x, sy * (FACE + (0.013 if x > 0.3 else 0.011)), 0.0), (0, sy, 0), 0.015, "iron", k + "rivet", 6))
        out.append(rod((-JAMB + 0.016, sy * (FACE + 0.012), -0.062), (-JAMB + 0.016, sy * (FACE + 0.012), 0.062), 0.017, "iron",
                       k + "knuckle"))
        for z in (-0.42, 0.42):
            for i in range(5):
                x = -(JAMB + 0.002) + (i + 0.5) * width
                out.append(rivet((x, sy * FACE, z), (0, sy, 0), 0.008, "iron", k + "nail", 6))

    if top_end:
        out += both([lying(-JAMB, JAMB, (-0.5, -0.398), (0.428, 0.498), 0.008, "wood_frame", k + "header", low=("+b",))])
        out += lintel(-JAMB, JAMB, (0.436, 0.4978))
    if bottom_end:
        out += both([lying(-JAMB, JAMB, (-0.497, -0.398), (-0.498, -0.462), 0.010, "iron", k + "sill",
                           low=("-b",))])
        out.append(box((-JAMB, JAMB), (-0.398, 0.398), (-0.4997, -0.49), 0.0, "dark", k + "sillcore", hidden="all"))
        for sy, side in ((-1, "F"), (1, "B")):
            kick = box((-0.405, 0.405), span(sy, FACE - 0.003, FACE + 0.006), (-0.462, -0.352), 0.003, "steel", k + "kick",
                       hidden=("+y" if sy < 0 else "-y",))
            out.append(rechart(kick, {":+y": k + "kick:-y"}))
            out += [rivet((x, sy * (FACE + 0.006), z), (0, sy, 0), 0.010, "iron", k + "nail", 6)
                    for x in (-0.37, -0.185, 0.0, 0.185, 0.37) for z in (-0.437, -0.377)]
        # Handle at hand height: in the upper half of the bottom part, in the middle of a single door.
        z = 0.19 if top_end else 0.30  # above the strap
        for sy, side in ((-1, "F"), (1, "B")):
            grip_plate = box((0.27, 0.35), span(sy, FACE - 0.003, FACE + 0.010), (z - 0.125, z + 0.125), 0.005, "iron",
                             k + "plate", hidden=("+y" if sy < 0 else "-y",))
            out.append(rechart(grip_plate, {":+y": k + "plate:-y"}))
            path = [(0.31, sy * (FACE + 0.008), z - 0.082), (0.31, sy * (FACE + 0.048), z - 0.064),
                    (0.31, sy * (FACE + 0.048), z + 0.064), (0.31, sy * (FACE + 0.008), z + 0.082)]
            out.append(sweep(path, circle_section(0.0125, 8), "iron", k + "grip", up=(1, 0, 0), cap_chamfer=0.003))
            out += [rivet((0.31, sy * (FACE + 0.010), z + dz), (0, sy, 0), 0.011, "iron", k + "nail", 6) for dz in (-0.108, 0.108)]
    return out


def door_open(bottom_end, top_end):
    """The leaf folded back against the -X wall, hinged at the back, plus thin linings on the other three faces."""
    k = "door/"
    z0, z1 = -0.5, 0.5
    out = []
    width = 0.95 / 5
    face_x, back_x = -0.428, -0.482
    for i in range(5):
        y0 = -0.475 + i * width
        board = upright((back_x, face_x), (y0 - 0.0006, y0 + width + 0.0006), z0, z1, 0.008, "wood_door", f"{k}board{i}",
                        (False, False), hidden=("+b" if i < 4 else "", "-b" if i > 0 else ""))
        # Broad faces share the chart of the closed leaf; the two door edges get their own.
        out.append(rechart(board, {":+a": f"{k}board{i}:-b", ":-a": f"{k}board{i}:-b", ":+b": k + "edge", ":-b": k + "edge"}))

    # Lining on the +X face, made of the same boards.
    for i in range(5):
        y0 = -0.5 + i * 0.2
        board = upright((0.462, 0.4998), (y0, y0 + 0.2), z0, z1, 0.006, "wood_door", f"{k}board{i}", (bottom_end, top_end),
                        hidden=("+b" if i < 4 else "", "-b" if i > 0 else ""))
        out.append(rechart(board, {":+a": k + "side", ":-a": k + "side", ":+b": k + "edge", ":-b": k + "edge"}))

    for sx, x in ((1, face_x), (-1, back_x)):
        rng = (x - 0.003, x + 0.011) if sx > 0 else (x - 0.011, x + 0.003)
        strap = box(rng, (-0.26, 0.47), (-0.036, 0.036), 0.004, "iron", k + "ostrap", hidden=("-x" if sx > 0 else "+x",))
        out.append(rechart(strap, {":+x": k + "strap:-y", ":-x": k + "strap:-y"}))
        for y in (-0.19, -0.04, 0.11, 0.26, 0.40):
            out.append(rivet((x + sx * 0.011, y, 0.0), (sx, 0, 0), 0.015 if sx > 0 else 0.010, "iron", k + "rivet", 6))
    out.append(rod((face_x + 0.004, 0.478, -0.062), (face_x + 0.004, 0.478, 0.062), 0.017, "iron", k + "knuckle"))

    if bottom_end:
        kick = box((face_x - 0.003, face_x + 0.006), (-0.445, 0.445), (-0.462, -0.352), 0.003, "steel", k + "okick",
                   hidden=("-x",))
        out.append(rechart(kick, {":+x": k + "kick:-y"}))
        out += mirrored([lying(-0.4998, 0.463, (-0.4997, -0.398), (-0.498, -0.466), 0.006, "iron", k + "sill", low=("-b",))])
        z = 0.19 if top_end else 0.30
        grip_plate = box((face_x - 0.003, face_x + 0.008), (-0.35, -0.27), (z - 0.125, z + 0.125), 0.004, "iron", k + "oplate",
                         hidden=("-x",))
        out.append(rechart(grip_plate, {":+x": k + "plate:-y"}))
        path = [(face_x + 0.006, -0.31, z - 0.082), (-0.406, -0.31, z - 0.064), (-0.406, -0.31, z + 0.064),
                (face_x + 0.006, -0.31, z + 0.082)]
        out.append(sweep(path, circle_section(0.0058, 8), "iron", k + "ogrip", up=(0, 1, 0), cap_chamfer=0.002))
    if top_end:
        out += mirrored([lying(-0.4998, 0.463, (-0.4998, -0.398), (0.466, 0.498), 0.006, "wood_frame", k + "header", low=("+b",))])
        out += lintel(-0.4998, 0.463, (0.47, 0.4978))
    return out


def door_wood():
    """Order matters: the first part that uses a chart is baked, and the middle part has neighbours above and below."""
    variants = {"middle": (False, False), "bottom": (True, False), "top": (False, True), "single": (True, True)}
    out = {f"closed_{name}": door_closed(*ends) for name, ends in variants.items()}
    out.update({f"open_{name}": door_open(*ends) for name, ends in variants.items()})
    return out


# ---------------------------------------------------------------- lamp

def octagon(flat, turn=math.pi / 8):
    radius = flat / 2 / math.cos(math.pi / 8)
    return [(radius * math.cos(turn + i * math.pi / 4), radius * math.sin(turn + i * math.pi / 4)) for i in range(8)]


def ring(flat, inner, z, up, mat, key):
    """The visible border of a plate top or bottom: eight trapezoids sharing one chart (the middle is covered)."""
    outer, inside = octagon(flat), octagon(inner)
    normal = (0, 0, 1 if up else -1)
    part = Part()
    for i in range(8):
        corners = [outer[i], outer[(i + 1) % 8], inside[(i + 1) % 8], inside[i]]
        a = math.atan2(corners[0][1] + corners[1][1], corners[0][0] + corners[1][0])
        uvs = [(x * -math.sin(a) + y * math.cos(a), x * math.cos(a) + y * math.sin(a)) for x, y in corners]
        first = len(part.f)
        part.poly([part.vert((x, y, z), normal) for x, y in corners], uvs, key, mat)
        part.f[first:] = [(*f, f"ring{i}") for f in part.f[first:]]
    return part


def plate(flat, z0, z1, chamfer, mat, key, bottom=None, top=None):
    """Octagonal slab; all eight sides share one chart. bottom / top: inner width of the visible ring, None for no cap."""
    part = sweep([(0, 0, z0), (0, 0, z1)], polygon_section(octagon(flat), chamfer, ["side"] * 8), mat, key, up=(0, 1, 0),
                 cap_chamfer=chamfer)
    # one side plus the chamfer after it: shifting by the flat width alone clamped (smeared) the texels of the later sides
    period = max(v for f in part.f if f[4].endswith(":side") for _, v in f[3]) / 8
    for i, (a, b, c, uv, chart, material, edge, priority) in enumerate(part.f):
        if chart.endswith(":side"):
            shift = math.floor((sum(v for _, v in uv) / 3) / period) * period
            uv = tuple((u, v - shift) for u, v in uv)
            part.f[i] = (a, b, c, uv, chart, material, edge, priority, f"side{shift:.3f}")
    part.f = [f for f in part.f if not f[4].endswith((":cap0", ":cap1"))]
    out = [part]
    for inner, z, up in ((bottom, z0, False), (top, z1, True)):
        if inner:
            out.append(ring(flat - 2 * chamfer, inner, z, up, mat, f"{key}:ring{int(up)}"))
    return out


def quarters(z, profile, segments, mat, key, prio=1.0):
    """A turned part in four pieces that share their texels."""
    return [lathe((0, 0, z), profile, segments, mat, key, turns=0.25, start=q * math.pi / 2, prio=prio) for q in range(4)]


def lamp():
    k = "lamp/"
    out = plate(0.92, -0.4998, -0.425, 0.016, "paint_lamp", k + "base", top=0.72)
    out += plate(0.78, -0.427, -0.385, 0.012, "paint_lamp", k + "step", top=0.56)
    out += plate(0.82, 0.305, 0.362, 0.014, "paint_lamp", k + "brim", bottom=0.60, top=0.70)
    out += quarters(-0.387, [(0.335, 0.0), (0.335, 0.026), (0.318, 0.040), (0.298, 0.040), (0.292, 0.020), (0.235, 0.020)],
                    10, "brass", k + "seat")
    out += quarters(0.36, [(0.385, 0.0), (0.345, 0.030), (0.245, 0.066), (0.160, 0.078)], 10, "paint_lamp", k + "hood")
    out += quarters(0.434, [(0.165, 0.0), (0.165, 0.024), (0.195, 0.028), (0.19, 0.040), (0.075, 0.052), (0.0, 0.054)], 8,
                    "paint_lamp", k + "cap")
    out += quarters(0.30, [(0.232, 0.0), (0.245, 0.006), (0.335, 0.008)], 10, "brass", k + "collar", prio=0.4)
    out += [bolt((0.417 * math.cos(q * math.pi / 2), 0.417 * math.sin(q * math.pi / 2), -0.4252), (0, 0, 1), 0.014, "brass",
                 k + "bolt") for q in range(4)]
    for i in range(12):
        a = math.tau * i / 12
        slot = box((0.163, 0.168), (-0.018, 0.018), (0.438, 0.452), 0.002, "dark", k + "vent")
        out.append(slot.transformed(Matrix.Rotation(a, 4, "Z")))
    out.append(sweep(arc_points((0, 0, 0.4755), 0.019, 0, math.tau, 14, plane="xz")[:-1], circle_section(0.005, 6), "brass",
                     k + "loop", up=(0, 1, 0), closed=True))

    # Cage: four corner posts, four thin bars between them and two hoops.
    post = [upright((0.34 - 0.0, 0.392), (-0.026, 0.026), -0.43, 0.32, 0.01, "paint_lamp", k + "post", (True, True)),
            bolt((0.366, 0, -0.385), (0, 0, 1), 0.017, "brass", k + "bolt"),
            bolt((0.392, 0, -0.30), (1, 0, 0), 0.012, "brass", k + "bolt"),
            bolt((0.392, 0, 0.22), (1, 0, 0), 0.012, "brass", k + "bolt")]
    post[0] = rechart(post[0], {":-a": k + "post:+a", ":-b": k + "post:+b"})
    for q in range(4):
        m = Matrix.Rotation(math.pi / 4 + q * math.pi / 2, 4, "Z")
        out += [p.transformed(m) for p in post]
        out.append(rod((0.368, 0, -0.40), (0.368, 0, 0.31), 0.0095, "paint_lamp", k + "bar", segments=8)
                   .transformed(Matrix.Rotation(q * math.pi / 2, 4, "Z")))
    for z in (-0.15, 0.11):
        out.append(sweep(arc_points((0, 0, z), 0.366, 0, math.tau, 48, plane="xy")[:-1], rect_section(0.016, 0.03, 0.004),
                         "paint_lamp", k + "hoop", up=(0, 0, 1), closed=True))
    for part in out:
        for i, f in enumerate(part.f):
            if f[4].startswith(k + "hoop"):
                tile = sum(u for u, _ in f[3]) / 3 // 0.575
                # Clamped, not wrapped: a corner a hair before the tile boundary would stretch its triangle over the whole chart.
                uv = tuple((max(0.0, min(0.575, u - tile * 0.575)), v) for u, v in f[3])
                part.f[i] = (*f[:3], uv, *f[4:], f"tile{tile:.0f}")

    profile = [(0.0, -0.372), (0.22, -0.372), (0.262, -0.362), (0.284, -0.338), (0.292, -0.30), (0.300, -0.14), (0.302, 0.0),
               (0.300, 0.12), (0.292, 0.22), (0.282, 0.258), (0.262, 0.285), (0.225, 0.302), (0.12, 0.314), (0.0, 0.318)]
    return {"body": out, "glass": quarters(0.0, profile, 10, "glass", k + "glass", prio=0.5)}


ITEMS = {"chest_wood": chest_wood, "chest_metal": chest_metal, "bed": bed, "door_wood": door_wood, "lamp": lamp}