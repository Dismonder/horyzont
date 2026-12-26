"""Geometry kit of block_models.py: triangle primitives with explicit vertex normals and chart UVs, and the atlas packer.

A Part is one primitive. Every face names a chart (a rectangle of the shared atlas, in metres); parts that name the same chart
share its texels. The first part that uses a chart is the one that is baked, the others are stretched onto it. Edges are
single-segment chamfers whose vertices keep the normal of the flat side they touch (face-weighted normals), so no modifiers
are needed and the faces marked ``edge`` are exactly the convex edges that wear.
"""

import math
import zlib

from mathutils import Matrix, Vector

HIDDEN = "_hidden"


class Part:
    """Triangles of one primitive. A face is (i0, i1, i2, (uv0, uv1, uv2), chart, material, edge, priority[, tag])."""

    def __init__(self):
        self.v, self.n, self.f = [], [], []

    def vert(self, position, normal):
        self.v.append(Vector(position))
        self.n.append(Vector(normal).normalized())
        return len(self.v) - 1

    def tri(self, a, b, c, uv, chart, mat, edge=0.0, prio=1.0):
        cross = (self.v[b] - self.v[a]).cross(self.v[c] - self.v[a])
        if cross.length < 1e-10:
            return
        if cross.dot(self.n[a] + self.n[b] + self.n[c]) < 0:
            b, c = c, b
            uv = (uv[0], uv[2], uv[1])
        self.f.append((a, b, c, tuple((float(u), float(v)) for u, v in uv), chart, mat, edge, prio))

    def poly(self, ids, uvs, chart, mat, edge=0.0, prio=1.0):
        for k in range(1, len(ids) - 1):
            self.tri(ids[0], ids[k], ids[k + 1], (uvs[0], uvs[k], uvs[k + 1]), chart, mat, edge, prio)

    def transformed(self, matrix):
        out = Part()
        rotation = matrix.to_3x3()
        out.v = [matrix @ p for p in self.v]
        out.n = [(rotation @ n).normalized() for n in self.n]
        flip = rotation.determinant() < 0
        for a, b, c, uv, *rest in self.f:
            if flip:
                b, c, uv = c, b, (uv[0], uv[2], uv[1])
            out.f.append((a, b, c, uv, *rest))
        return out


def instance(part, face):
    """Faces of one part that fill their chart once. A tag tells apart faces of the same part that share texels."""
    return id(part), face[8] if len(face) > 8 else face[4]


def turned(parts, quarter_turns):
    """Copies turned about the up axis; they share the charts of the originals."""
    m = Matrix.Rotation(math.radians(90 * quarter_turns), 4, "Z")
    return [p.transformed(m) for p in parts]


def moved(parts, offset):
    m = Matrix.Translation(Vector(offset))
    return [p.transformed(m) for p in parts]


def smooth_normals(part):
    """Area-weighted normals shared by all vertices at the same position (cloth, cushions)."""
    keys = [(round(p.x, 5), round(p.y, 5), round(p.z, 5)) for p in part.v]
    total = {}
    for a, b, c, *_ in part.f:
        cross = (part.v[b] - part.v[a]).cross(part.v[c] - part.v[a])
        for i in (a, b, c):
            total[keys[i]] = total.get(keys[i], Vector((0, 0, 0))) + cross
    part.n = [total.get(k, n).normalized() for k, n in zip(keys, part.n)]
    return part


# ---------------------------------------------------------------- box

def box(x, y, z, chamfer, mat, key, grain=None, end_mat=None, hidden=(), prio=1.0, low=(), flush=()):
    """Chamfered box from ranges. Faces are named '+x', '-x', ... ; `hidden` faces go to the dark chart, `low` to half density.
    Edges against a `flush` face are not chamfered and that face is left open, so that a mirrored half can continue the surface."""
    lo, hi = Vector((x[0], y[0], z[0])), Vector((x[1], y[1], z[1]))
    centre, h = (lo + hi) / 2, (hi - lo) / 2
    c = min(chamfer, min(h) * 0.9)
    part = Part()
    dirs = [(axis, sign) for axis in range(3) for sign in (1, -1)]
    area = {d: h[(d[0] + 1) % 3] * h[(d[0] + 2) % 3] for d in dirs}
    rank = sorted(dirs, key=lambda d: (-area[d], d[0], -d[1]))
    label = {d: ("+" if d[1] > 0 else "-") + "xyz"[d[0]] for d in dirs}
    if hidden == "all":
        hidden = tuple(label.values())

    verts = {}
    for d in dirs:
        axis, sign = d
        a1, a2 = [a for a in range(3) if a != axis]
        for s1 in (-1, 1):
            for s2 in (-1, 1):
                p, n = Vector((0, 0, 0)), Vector((0, 0, 0))
                p[axis], n[axis] = sign * h[axis], sign
                p[a1] = s1 * (h[a1] - (0 if label[a1, s1] in flush else c))
                p[a2] = s2 * (h[a2] - (0 if label[a2, s2] in flush else c))
                verts[d, s1, s2] = part.vert(centre + p, n)

    def chart(d, ids):
        axis, sign = d
        a1, a2 = [a for a in range(3) if a != axis]
        if grain is not None and grain != axis:
            ua = grain
        else:
            ua = a1 if h[a1] >= h[a2] else a2
        va = a2 if ua == a1 else a1
        normal = Vector((0, 0, 0))
        normal[axis] = sign
        mirrored = Vector([1 if i == ua else 0 for i in range(3)]).cross(Vector([1 if i == va else 0 for i in range(3)])).dot(normal) < 0
        uvs = []
        for i in ids:
            p = part.v[i] - centre
            u = p[ua] + h[ua]
            uvs.append(((2 * h[ua] - u) if mirrored else u, p[va] + h[va]))
        name = label[d]
        if name in hidden:
            return uvs, HIDDEN, "dark", 1.0
        material = end_mat if end_mat and grain == axis else mat
        return uvs, f"{key}:{name}", material, prio * (0.55 if name in low else 1.0)

    open_planes = [(axis, centre[axis] + sign * h[axis]) for axis, sign in dirs if label[axis, sign] in flush]

    def face(ids, owner, edge):
        if any(all(abs(part.v[i][axis] - at) < 1e-6 for i in ids) for axis, at in open_planes):
            return
        uvs, name, material, p = chart(owner, ids)
        part.poly(ids, uvs, name, material, edge, p)

    for d in dirs:
        face([verts[d, -1, -1], verts[d, 1, -1], verts[d, 1, 1], verts[d, -1, 1]], d, 0.0)

    def corner(d, signs):
        a1, a2 = [a for a in range(3) if a != d[0]]
        return verts[d, signs[a1], signs[a2]]

    for i, d1 in enumerate(dirs):
        for d2 in dirs[i + 1:]:
            if d1[0] == d2[0]:
                continue
            k = 3 - d1[0] - d2[0]
            ids = []
            for d, sk in ((d1, -1), (d1, 1), (d2, 1), (d2, -1)):
                signs = {d1[0]: d1[1], d2[0]: d2[1], k: sk}
                ids.append(corner(d, signs))
            face(ids, min((d1, d2), key=rank.index), 1.0)
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                ds = [(0, sx), (1, sy), (2, sz)]
                face([corner(d, {0: sx, 1: sy, 2: sz}) for d in ds], min(ds, key=rank.index), 1.0)
    return part


# ---------------------------------------------------------------- sweeps

def polygon_section(points, chamfer, groups=None, smooth_angle=35.0):
    """Edges (p0, p1, n0, n1, group, edge) of a closed counter-clockwise polygon. Sharp corners get a chamfer, soft ones a shared normal."""
    pts = [Vector(p) for p in points]
    count = len(pts)
    groups = groups or [f"s{i}" for i in range(count)]
    normals = []
    for i in range(count):
        d = (pts[(i + 1) % count] - pts[i]).normalized()
        normals.append(Vector((d.y, -d.x)))
    sharp = [normals[i - 1].angle(normals[i]) > math.radians(smooth_angle) for i in range(count)]
    ends = []
    for i in range(count):
        a, b = pts[i], pts[(i + 1) % count]
        d = (b - a).normalized()
        cut = min(chamfer, (b - a).length * 0.45)
        p0 = a + d * cut if sharp[i] else a
        p1 = b - d * cut if sharp[(i + 1) % count] else b
        n0 = normals[i] if sharp[i] else (normals[i] + normals[i - 1]).normalized()
        n1 = normals[i] if sharp[(i + 1) % count] else (normals[i] + normals[(i + 1) % count]).normalized()
        ends.append((p0, p1, n0, n1))
    edges = []
    for i, (p0, p1, n0, n1) in enumerate(ends):
        edges.append((p0, p1, n0, n1, groups[i], 0.0))
        j = (i + 1) % count
        if sharp[j] and chamfer > 0:
            longer = i if (ends[i][1] - ends[i][0]).length >= (ends[j][1] - ends[j][0]).length else j
            edges.append((p1, ends[j][0], n1, ends[j][2], groups[longer], 1.0))
    return edges


def rect_section(width, height, chamfer):
    w, h = width / 2, height / 2
    return polygon_section([(w, -h), (w, h), (-w, h), (-w, -h)], chamfer, ["+a", "+b", "-a", "-b"])


def circle_section(radius, segments, group="round"):
    edges = []
    for i in range(segments):
        a0, a1 = math.tau * i / segments, math.tau * (i + 1) / segments
        n0, n1 = Vector((math.cos(a0), math.sin(a0))), Vector((math.cos(a1), math.sin(a1)))
        edges.append((n0 * radius, n1 * radius, n0, n1, group, 0.0))
    return edges


def sweep(path, section, mat, key, up=(0, 0, 1), closed=False, caps=(True, True), cap_chamfer=0.0, hidden=(), prio=1.0,
          cap_mat=None, low=()):
    """Extrudes a section along a path. Section axis a = up x tangent, b = tangent x a."""
    pts = [Vector(p) for p in path]
    up = Vector(up)
    count = len(pts)
    part = Part()
    if not closed and cap_chamfer > 0:
        first, last = pts[0].copy(), pts[-1].copy()
        if caps[0]:
            pts[0] = first + (pts[1] - first).normalized() * cap_chamfer
        if caps[1]:
            pts[-1] = last + (pts[-2] - last).normalized() * cap_chamfer

    frames, lengths = [], [0.0]
    for i in range(count):
        t_in = (pts[i] - pts[i - 1]).normalized() if (closed or i > 0) else None
        t_out = (pts[(i + 1) % count] - pts[i]).normalized() if (closed or i < count - 1) else None
        t_in = t_in or t_out
        t_out = t_out or t_in
        t = (t_in + t_out).normalized()
        a = up.cross(t).normalized()
        b = t.cross(a).normalized()
        bend = t_out - t_in
        stretch = 1.0 / max(t.dot(t_in), 0.35) - 1.0
        bend = bend.normalized() if bend.length > 1e-6 else Vector((0, 0, 0))
        frames.append((pts[i], a, b, t, bend, stretch))
    steps = count if closed else count - 1
    for i in range(steps):
        lengths.append(lengths[-1] + (pts[(i + 1) % count] - pts[i]).length)

    def place(frame, p2, n2):
        origin, a, b, _, bend, stretch = frame
        offset = a * p2[0] + b * p2[1]
        offset += bend * offset.dot(bend) * stretch
        return origin + offset, a * n2[0] + b * n2[1]

    def chart(group):
        return (HIDDEN, "dark") if group in hidden else (f"{key}:{group}", mat)

    v_at = {}
    for p0, p1, n0, n1, group, edge in section:
        v0 = v_at.get(group, 0.0)
        v1 = v0 + max((p1 - p0).length, 1e-5)
        v_at[group] = v1
        name, material = chart(group)
        density = prio * (0.55 if group in low else 1.0)
        for i in range(steps):
            j = (i + 1) % count
            ids = [part.vert(*place(frames[i], p0, n0)), part.vert(*place(frames[j], p0, n0)),
                   part.vert(*place(frames[j], p1, n1)), part.vert(*place(frames[i], p1, n1))]
            part.poly(ids, [(lengths[i], v0), (lengths[i + 1], v0), (lengths[i + 1], v1), (lengths[i], v1)], name, material, edge,
                      density)

    if closed:
        return part
    amin = min(min(e[0].x, e[1].x) for e in section)
    bmin = min(min(e[0].y, e[1].y) for e in section)
    for end, sign in ((0, -1), (count - 1, 1)):
        if not caps[0 if end == 0 else 1]:
            continue
        frame = frames[end]
        tangent = frame[3] * sign
        outline, flat = [], []
        for p0, p1, n0, n1, group, edge in section:
            q0 = p0 - n0 * cap_chamfer
            q1 = p1 - n1 * cap_chamfer
            for q in (q0, q1):
                pos, _ = place(frame, q, n0)
                flat.append((q.x - amin, q.y - bmin))
                outline.append(part.vert(pos + tangent * cap_chamfer, tangent))
            if cap_chamfer > 0:
                name, material = chart(group)
                ids = [part.vert(*place(frame, p0, n0)), part.vert(*place(frame, p1, n1)), outline[-1], outline[-2]]
                v = 0.0
                part.poly(ids, [(lengths[end], v), (lengths[end], v + 0.01), (lengths[end], v + 0.01), (lengths[end], v)], name,
                          material, 1.0, prio)
        cap = "cap0" if end == 0 else "cap1"
        covered = "cap" in hidden or cap in hidden
        cap_name = HIDDEN if covered else f"{key}:{cap}"
        cap_material = "dark" if covered else (cap_mat or mat)
        part.poly(outline, flat, cap_name, cap_material, 0.0, prio)
    return part


def rod(a, b, radius, mat, key, segments=8, prio=1.0):
    """Round bar between two points."""
    a, b = Vector(a), Vector(b)
    up = (0, 0, 1) if abs((b - a).normalized().z) < 0.95 else (1, 0, 0)
    return sweep([a, b], circle_section(radius, segments), mat, key, up=up, cap_chamfer=radius * 0.3, prio=prio)


def arc_points(centre, radius, a0, a1, steps, plane="xz"):
    out = []
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        p = [centre[0], centre[1], centre[2]]
        p["xyz".index(plane[0])] += math.cos(a) * radius
        p["xyz".index(plane[1])] += math.sin(a) * radius
        out.append(tuple(p))
    return out


# ---------------------------------------------------------------- lathe

def lathe(centre, profile, segments, mat, key, direction=(0, 0, 1), prio=1.0, turns=1.0, start=0.0):
    """Surface of revolution. `profile` is (radius, height) from the bottom of the axis, along the outside, to the top."""
    centre = Vector(centre)
    pts = [Vector(p) for p in profile]
    normals = []
    for i in range(len(pts) - 1):
        d = pts[i + 1] - pts[i]
        normals.append(Vector((d.y, -d.x)).normalized())

    def corner(i, end):
        n = normals[i]
        j = i - 1 if end == 0 else i + 1
        if 0 <= j < len(normals) and normals[j].angle(n) < math.radians(40):
            return (n + normals[j]).normalized()
        return n

    part = Part()
    rmax = max(p.x for p in pts)
    v = 0.0
    for i in range(len(pts) - 1):
        p0, p1 = pts[i], pts[i + 1]
        n0, n1 = corner(i, 0), corner(i, 1)
        length = (p1 - p0).length
        flat = abs(normals[i].y) > 0.93
        group = ("top" if normals[i].y > 0 else "bottom") if flat else "side"
        for s in range(segments):
            a0 = start + math.tau * turns * s / segments
            a1 = start + math.tau * turns * (s + 1) / segments
            ids, uvs = [], []
            for p, n, a, vv in ((p0, n0, a0, v), (p0, n0, a1, v), (p1, n1, a1, v + length), (p1, n1, a0, v + length)):
                ids.append(part.vert((p.x * math.cos(a), p.x * math.sin(a), p.y), (n.x * math.cos(a), n.x * math.sin(a), n.y)))
                turn = a - start  # charts are shared between turned pieces, so UVs count from the start of the piece
                uvs.append((p.x * math.cos(turn) + rmax, p.x * math.sin(turn) + rmax) if flat else (turn * rmax, vv))
            part.poly(ids, uvs, f"{key}:{group}", mat, 0.0, prio)
        v += length
    matrix = Matrix.Translation(centre) @ Vector((0, 0, 1)).rotation_difference(Vector(direction).normalized()).to_matrix().to_4x4()
    return part.transformed(matrix)


def rivet(position, direction, radius, mat, key, sides=6):
    h = radius * 0.6
    return lathe(position, [(radius, -0.001), (radius * 0.75, h * 0.75), (0.0, h)], sides, mat, key, direction=direction)


def bolt(position, direction, radius, mat, key):
    h = radius * 0.55
    return lathe(position, [(radius * 1.25, -0.001), (radius * 1.25, h * 0.25), (radius, h * 0.3), (radius * 0.85, h), (0.0, h)], 6,
                 mat, key, direction=direction)


# ---------------------------------------------------------------- cloth

def sheet(nu, nv, surface, thickness, mat, key, prio=1.0, under="dark", flip=False, seam=False):
    """A thick cloth over surface(s, t), s and t in 0..1. Both sides and the rim are closed; `seam` leaves the edge s=1 to
    the other half, which is built with `flip` (its s runs the other way)."""
    top = [[Vector(surface(i / nu, j / nv)) for i in range(nu + 1)] for j in range(nv + 1)]
    us = [0.0]
    for i in range(nu):
        us.append(us[-1] + (top[nv // 2][i + 1] - top[nv // 2][i]).length)
    vs = [0.0]
    for j in range(nv):
        vs.append(vs[-1] + (top[j + 1][nu // 2] - top[j][nu // 2]).length)

    def normal(i, j):
        s, t = i / nu, j / nv
        du = Vector(surface(s + 0.01 if seam else min(s + 0.01, 1.0), t)) - Vector(surface(max(s - 0.01, 0.0), t))
        dv = Vector(surface(s, min(t + 0.01, 1.0))) - Vector(surface(s, max(t - 0.01, 0.0)))
        n = du.cross(dv) * (-1 if flip else 1)
        return n.normalized() if n.length > 1e-9 else Vector((0, 0, 1))

    norms = [[normal(i, j) for i in range(nu + 1)] for j in range(nv + 1)]
    bottom = [[top[j][i] - norms[j][i] * thickness for i in range(nu + 1)] for j in range(nv + 1)]
    part = Part()
    for layer, sign, name, material in ((top, 1, f"{key}:top", mat), (bottom, -1, HIDDEN, under)):
        ids = [[part.vert(layer[j][i], norms[j][i] * sign) for i in range(nu + 1)] for j in range(nv + 1)]
        for j in range(nv):
            for i in range(nu):
                part.poly([ids[j][i], ids[j][i + 1], ids[j + 1][i + 1], ids[j + 1][i]],
                          [(us[i], vs[j]), (us[i + 1], vs[j]), (us[i + 1], vs[j + 1]), (us[i], vs[j + 1])], name, material, 0.0,
                          prio)
    ring = ([(i, 0) for i in range(nu)] + [(nu, j) for j in range(nv)] + [(i, nv) for i in range(nu, 0, -1)]
            + [(0, j) for j in range(nv, 0, -1)])
    run = 0.0
    for k, (i, j) in enumerate(ring):
        i2, j2 = ring[(k + 1) % len(ring)]
        step = (top[j2][i2] - top[j][i]).length
        if seam and i == nu and i2 == nu:
            continue
        inward = top[min(max(j, 1), nv - 1)][min(max(i, 1), nu - 1)]
        out = (top[j][i] - inward).normalized()
        out2 = (top[j2][i2] - top[min(max(j2, 1), nv - 1)][min(max(i2, 1), nu - 1)]).normalized()
        ids = [part.vert(top[j][i], out), part.vert(top[j2][i2], out2), part.vert(bottom[j2][i2], out2), part.vert(bottom[j][i], out)]
        part.poly(ids, [(run, 0), (run + step, 0), (run + step, thickness), (run, thickness)], f"{key}:rim", mat, 0.0, prio * 0.8)
        run += step
    return part


def mirrored_sheet(nu, nv, surface, thickness, mat, key, prio=1.0, under="dark"):
    """A cloth in two halves that share their texels: twice the density for the same atlas area."""
    return [sheet(nu // 2, nv, lambda s, t: surface(s / 2, t), thickness, mat, key, prio, under, seam=True),
            sheet(nu // 2, nv, lambda s, t: surface(1 - s / 2, t), thickness, mat, key, prio, under, flip=True, seam=True)]


def rounded_box(x, y, z, radius, steps, mat, key, prio=1.0, hidden=(), low=()):
    """Soft box (mattress): a cube surface pushed onto rounded corners, smooth shaded. Opposite sides share a chart."""
    lo, hi = Vector((x[0], y[0], z[0])), Vector((x[1], y[1], z[1]))
    centre, h = (lo + hi) / 2, (hi - lo) / 2
    r = min(radius, min(h) * 0.95)
    part = Part()
    for axis in range(3):
        for sign in (1, -1):
            a1, a2 = [a for a in range(3) if a != axis]
            if h[a1] < h[a2]:
                a1, a2 = a2, a1
            name = ("+" if sign > 0 else "-") + "xyz"[axis]

            def samples(a):
                edge = [h[a] - r + r * i / steps for i in range(steps + 1)]
                mid = [-(h[a] - r) + (h[a] - r) * i for i in range(3)]
                return sorted({round(v, 6) for v in [-e for e in edge] + mid + edge})

            s1, s2 = samples(a1), samples(a2)
            grid = []
            for v2 in s2:
                row = []
                for v1 in s1:
                    p = Vector((0, 0, 0))
                    p[axis], p[a1], p[a2] = sign * h[axis], v1, v2
                    inner = Vector([max(-h[i] + r, min(h[i] - r, p[i])) for i in range(3)])
                    n = (p - inner).normalized()
                    row.append((part.vert(centre + inner + n * r, n), (v1 + h[a1], v2 + h[a2])))
                grid.append(row)
            chart, material = (HIDDEN, "dark") if name in hidden else (f"{key}:{'xyz'[axis]}", mat)
            density = prio * (0.7 if name in low else 1.0)
            first = len(part.f)
            for j in range(len(s2) - 1):
                for i in range(len(s1) - 1):
                    quad = [grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]]
                    part.poly([q[0] for q in quad], [q[1] for q in quad], chart, material, 0.0, density)
            part.f[first:] = [(*f, name) for f in part.f[first:]]  # the two sides are baked in turns, never together
    return part


def cushion(centre, half, mat, key, rings=14, around=28, prio=1.0):
    """Pillow: a flattened superellipsoid with pinched corners."""
    centre = Vector(centre)

    def power(v, e):
        return math.copysign(abs(v) ** e, v)

    part = Part()

    def point(j, i):
        lat = -math.pi / 2 + math.pi * j / rings
        lon = math.tau * i / around
        c = power(math.cos(lat), 0.75)
        x = c * power(math.cos(lon), 0.45)
        y = c * power(math.sin(lon), 0.45)
        z = power(math.sin(lat), 0.9) * (1.0 - 0.55 * abs(x * y) ** 1.5)
        z += 0.10 * math.sin(3.1 * x + 1.0) * math.cos(2.3 * y) * c - 0.16 * math.exp(-8 * (x * x + (y * 1.3) ** 2)) * (z > 0)
        return centre + Vector((x * half[0], y * half[1], z * half[2]))

    for side, js in (("top", range(rings // 2, rings)), ("under", range(0, rings // 2))):
        for j in js:
            for i in range(around):
                ids, uvs = [], []
                for jj, ii in ((j, i), (j, i + 1), (j + 1, i + 1), (j + 1, i)):
                    p = point(jj, ii % around)
                    ids.append(part.vert(p, (p - centre).normalized()))
                    uvs.append((p.x - centre.x + half[0], p.y - centre.y + half[1]))
                part.poly(ids, uvs, f"{key}:{side}", mat, 0.0, prio if side == "top" else prio * 0.6)
    return smooth_normals(part)


# ---------------------------------------------------------------- atlas

FIXED_SIZES = {HIDDEN: (0.05, 0.05)}


def pack(rects, size):
    """MaxRects (best short side fit) with 90 degree turns. rects: (key, width, height) in pixels."""
    free = [(0, 0, size, size)]
    placed = {}
    for key, w, h in sorted(rects, key=lambda r: (-max(r[1], r[2]), -min(r[1], r[2]), r[0])):
        best = None
        for fx, fy, fw, fh in free:
            for rw, rh, turned_ in ((w, h, False), (h, w, True)):
                if rw <= fw and rh <= fh:
                    score = (min(fw - rw, fh - rh), max(fw - rw, fh - rh), fy, fx)
                    if best is None or score < best[0]:
                        best = (score, fx, fy, rw, rh, turned_)
        if best is None:
            return None
        _, x, y, rw, rh, turned_ = best
        placed[key] = (x, y, rw, rh, turned_)
        keep, fresh = [], []
        for fx, fy, fw, fh in free:
            if x >= fx + fw or x + rw <= fx or y >= fy + fh or y + rh <= fy:
                keep.append((fx, fy, fw, fh))
                continue
            if x > fx:
                fresh.append((fx, fy, x - fx, fh))
            if x + rw < fx + fw:
                fresh.append((x + rw, fy, fx + fw - x - rw, fh))
            if y > fy:
                fresh.append((fx, fy, fw, y - fy))
            if y + rh < fy + fh:
                fresh.append((fx, y + rh, fw, fy + fh - y - rh))

        def inside(a, b):
            return a[0] >= b[0] and a[1] >= b[1] and a[0] + a[2] <= b[0] + b[2] and a[1] + a[3] <= b[1] + b[3]

        fresh = sorted(set(fresh), key=lambda r: -r[2] * r[3])
        kept_fresh = []
        for r in fresh:
            if not any(inside(r, o) for o in keep) and not any(inside(r, o) for o in kept_fresh):
                kept_fresh.append(r)
        free = keep + kept_fresh
    return placed


class Atlas:
    """Chart sizes come from the first part that uses a chart; the density is the largest that still fits."""

    def __init__(self, groups, size=2048, pad=4):
        self.size, self.pad = size, pad
        self.extent, self.primary, prio = {}, {}, {}
        for parts in groups:
            for part in parts:
                for face in part.f:
                    uv, chart, priority = face[3], face[4], face[7]
                    e = self.extent.setdefault((id(part), chart), [1e9, 1e9, -1e9, -1e9])
                    for u, v in uv:
                        e[0], e[1], e[2], e[3] = min(e[0], u), min(e[1], v), max(e[2], u), max(e[3], v)
                    self.primary.setdefault(chart, instance(part, face))
                    prio[chart] = max(prio.get(chart, 0.0), priority)
        self._align(groups)
        self.metres = {}
        for chart, owner in self.primary.items():
            e = self.extent[owner[0], chart]
            self.metres[chart] = FIXED_SIZES.get(chart) or (max(e[2] - e[0], 0.004), max(e[3] - e[1], 0.004))
        lo, hi = 100.0, 2000.0
        best = None
        for _ in range(14):
            mid = (lo + hi) / 2
            rects = [(c, max(int(math.ceil(w * mid * prio[c])), 3) + 2 * pad, max(int(math.ceil(h * mid * prio[c])), 3) + 2 * pad)
                     for c, (w, h) in self.metres.items()]
            fits = None if sum(r[1] * r[2] for r in rects) > size * size else pack(rects, size)
            if fits is None:
                hi = mid
            else:
                lo, best = mid, fits
        if best is None:
            raise RuntimeError("the charts do not fit into the atlas")
        self.density, self.prio, self.rects = lo, prio, best
        self.used = sum(r[2] * r[3] for r in best.values()) / (size * size)
        self.picks = {chart: [key] for chart, key in self.primary.items()}  # chart -> the instance baked in each pass

    def _align(self, groups):
        """Mirrors the chart UVs of a surface where that lays its corners on the primary's: the chamfer at one end of a shared
        face must not take the texels of the flush end of another."""
        surfaces = {}  # (chart, instance) -> (part, indexes of its faces)
        for parts in groups:
            for part in parts:
                for i, face in enumerate(part.f):
                    if face[4] != HIDDEN:
                        surfaces.setdefault((face[4], instance(part, face)), (part, set()))[1].add(i)

        def corners(chart, key, flip):
            part, indexes = surfaces[chart, key]
            e = self.extent[id(part), chart]
            return {tuple(round(abs(flip[axis] - (uv[axis] - e[axis]) / max(e[axis + 2] - e[axis], 1e-9)), 3) for axis in (0, 1))
                    for i in indexes for uv in part.f[i][3]}

        def apart(a, b):
            return sum(min(math.dist(p, q) for q in b) for p in a) + sum(min(math.dist(p, q) for q in a) for p in b)

        for (chart, key), (part, indexes) in surfaces.items():
            if key == self.primary[chart]:
                continue
            shape = corners(chart, self.primary[chart], (0, 0))
            flip = min(((0, 0), (1, 0), (0, 1), (1, 1)), key=lambda f: round(apart(shape, corners(chart, key, f)), 3))
            if any(flip):
                e = self.extent[id(part), chart]
                for i in indexes:
                    a, b, c, uv, *rest = part.f[i]
                    uv = tuple(tuple(e[x] + e[x + 2] - value[x] if flip[x] else value[x] for x in (0, 1)) for value in uv)
                    part.f[i] = (a, b, c, uv, *rest)

    def is_primary(self, part, face, turn=0):
        picks = self.picks[face[4]]
        return picks[turn % len(picks)] == instance(part, face)

    def uvs(self, part, chart, uv):
        """(atlas uv 0..1, chart metres) for one corner."""
        e = self.extent[id(part), chart]
        s = (uv[0] - e[0]) / max(e[2] - e[0], 1e-9)
        t = (uv[1] - e[1]) / max(e[3] - e[1], 1e-9)
        x, y, w, h, turned_ = self.rects[chart]
        x, y, w, h = x + self.pad, y + self.pad, w - 2 * self.pad, h - 2 * self.pad
        a = ((x + t * w) / self.size, (y + (1 - s) * h) / self.size) if turned_ else ((x + s * w) / self.size, (y + t * h) / self.size)
        width, height = self.metres[chart]
        return a, (s * width, t * height)


def stable_random(key, salt):
    """0..1 from a chart name: rebuilding gives the same asset."""
    return (zlib.crc32(f"{salt}/{key}".encode()) & 0xFFFF) / 65535.0
