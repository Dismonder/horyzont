"""Build the Horyzont desert wanderer, retaining the Explorer game asset contract.

Geometry and textures are procedural own work, generated with fixed seeds. The visual
design follows an owner-supplied concept image, which is not stored in the repository.
No downloaded meshes, textures, addons or runtime dependencies are used.

    blender --background --factory-startup --python tools/art/explorer_character.py -- \
        --out game/assets/characters/explorer.glb --preview DIR [--reference PNG]

Metres, Z up, facing +Y, soles on zero. Original skeleton names are retained.
Multitool is holstered on the right hip; Draw, UseTool and Holster move its own bone.
JetFlame is a separate skinned mesh under the backpack nozzles.
The ten self-contained animations are sampled at 30 Hz. Only Jump, Draw and Holster
are one-shots. Preview rendering and CPU Cycles baking work with factory startup.
"""

import argparse
import math
import os
import sys
import time

import bmesh
import bpy
import numpy as np
from mathutils import Quaternion, Vector

FPS = 30


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--preview")
    parser.add_argument("--reference", help="External concept; never embedded or copied into the asset")
    parser.add_argument("--blockout", action="store_true", help="Skip texture baking for silhouette review")
    parser.add_argument("--quick-preview", action="store_true", help="Skip the thirty animation renders")
    return parser.parse_args(argv)


def srgb(hex_color):
    def channel(v):
        c = v / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return tuple(channel(int(hex_color[i:i + 2], 16)) for i in (0, 2, 4))


MATS = {}


def material(key, name, hex_color, roughness=0.5, metallic=0.0, emission=None, strength=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*srgb(hex_color), 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emission:
        bsdf.inputs["Emission Color"].default_value = (*srgb(emission), 1.0)
        bsdf.inputs["Emission Strength"].default_value = strength
    MATS[key] = mat


def materials():
    material("fabric", "UnderSuit", "2A2B2E", .87)
    material("coat", "CreamCloth", "D8CFC0", .91)
    material("cape", "CapeGlyphs", "7A2C24", .93)
    material("cape_plain", "ScarfWeave", "7A2C24", .93)
    material("tabard", "TabardGlyphs", "7A2C24", .93)
    material("armor", "BoneCeramic", "D8CFC0", .48)
    material("accent", "RustOrange", "B8622A", .61)
    material("leather", "HarnessLeather", "4A3427", .72)
    material("dark", "DarkPlate", "343538", .52)
    material("metal", "WornMetal", "8B857B", .38, .75)
    material("visor", "GlossyVisor", "080F15", .10, .35)
    material("light", "CyanLight", "4FD8F0", emission="4FD8F0", strength=3)
    material("screen", "WristDisplay", "16434D", .3, emission="3C9DAF", strength=.6)
    material("rubber", "Rubber", "202226", .90)
    material("flame", "JetFlame", "FFE1A1", emission="FF992F", strength=5)


def mirror(p, side):
    return (p[0] * side, p[1], p[2])


HIP_Z = 0.99
SPINE_Z = 1.10
CHEST_Z = 1.24
NECK_Z = 1.48
HEAD_Z = 1.56
CLAVICLE = (0.035, 0.0, 1.43)
SHOULDER = (0.215, -0.005, 1.425)
ELBOW = (0.270, -0.025, 1.15)
WRIST = (0.300, 0.0, 0.905)
HAND_END = (0.305, 0.005, 0.83)
FINGER_END = (0.303, 0.01, 0.75)
HIP_JOINT = (0.1, 0.0, 0.94)
KNEE = (0.115, 0.025, 0.52)
ANKLE = (0.115, -0.02, 0.095)
TOE = (0.115, 0.115, 0.035)
TOE_END = (0.115, 0.19, 0.03)

BONES = [
    ("root", (0, 0, 0), (0, 0.25, 0), None),
    ("hips", (0, 0, HIP_Z), (0, 0, SPINE_Z), "root"),
    ("spine", (0, 0, SPINE_Z), (0, 0, CHEST_Z), "hips"),
    ("chest", (0, 0, CHEST_Z), (0, 0, NECK_Z - 0.03), "spine"),
    ("neck", (0, 0, NECK_Z - 0.03), (0, 0.01, HEAD_Z), "chest"),
    ("head", (0, 0.01, HEAD_Z), (0, 0.01, 1.82), "neck"),
]
for _side, _s in ((1, "L"), (-1, "R")):
    BONES += [
        (f"clavicle.{_s}", mirror(CLAVICLE, _side), mirror(SHOULDER, _side), "chest"),
        (f"upper_arm.{_s}", mirror(SHOULDER, _side), mirror(ELBOW, _side), f"clavicle.{_s}"),
        (f"forearm.{_s}", mirror(ELBOW, _side), mirror(WRIST, _side), f"upper_arm.{_s}"),
        (f"hand.{_s}", mirror(WRIST, _side), mirror(HAND_END, _side), f"forearm.{_s}"),
        (f"fingers.{_s}", mirror(HAND_END, _side), mirror(FINGER_END, _side), f"hand.{_s}"),
        (f"thumb.{_s}", mirror((0.290, 0.03, 0.88), _side), mirror((0.278, 0.075, 0.83), _side), f"hand.{_s}"),
        (f"thigh.{_s}", mirror(HIP_JOINT, _side), mirror(KNEE, _side), "hips"),
        (f"shin.{_s}", mirror(KNEE, _side), mirror(ANKLE, _side), f"thigh.{_s}"),
        (f"foot.{_s}", mirror(ANKLE, _side), mirror(TOE, _side), f"shin.{_s}"),
        (f"toe.{_s}", mirror(TOE, _side), mirror(TOE_END, _side), f"foot.{_s}"),
    ]


BONES += [
    ("tool", (-.200,.040,1.011), (-.200,.040,1.081), "hips"),
    ("cape.01", (-.08,-.07,1.48), (-.08,-.14,1.15), "chest"),
    ("cape.02", (-.08,-.14,1.15), (-.08,-.20,.82), "cape.01"),
    ("cape.03", (-.08,-.20,.82), (-.08,-.22,.40), "cape.02"),
    ("flap.L", (.08,.12,1.02), (.08,.15,.72), "hips"),
    ("flap.R", (-.08,.12,1.02), (-.08,.15,.72), "hips"),
    ("tabard.01", (0,.164,1.02), (0,.175,.79), "hips"),
    ("tabard.02", (0,.175,.79), (0,.175,.56), "tabard.01"),
]

for mantle, source in (("mantle.R", "upper_arm.R"), ("mantle.elbow.R", "forearm.R")):
    original=next(b for b in BONES if b[0]==source)
    BONES.append((mantle,original[1],original[2],"chest"))


def build_armature():
    data = bpy.data.armatures.new("ExplorerRig")
    rig = bpy.data.objects.new("Explorer", data)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    for name, head, tail, parent in BONES:
        bone = data.edit_bones.new(name)
        bone.head = head
        bone.tail = tail
        bone.roll = 0.0
        if parent:
            bone.parent = data.edit_bones[parent]
            bone.use_connect = False
        bone.use_deform = name != "root"
    bpy.ops.object.mode_set(mode="OBJECT")
    rig.select_set(False)
    return rig


BODY_POINTS = {
    "pelvis": ((0, 0, 0.97), (0.15, 0.11)),
    "waist": ((0, 0, 1.1), (0.135, 0.1)),
    "chest": ((0, 0.005, 1.27), (0.165, 0.115)),
    "upper_chest": ((0, 0, 1.4), (0.15, 0.1)),
    "neck": ((0, 0.005, 1.5), (0.055, 0.055)),
    "head": ((0, 0.01, 1.62), (0.085, 0.09)),
}
BODY_EDGES = [("pelvis", "waist"), ("waist", "chest"), ("chest", "upper_chest"), ("upper_chest", "neck"), ("neck", "head")]
for _side, _s in ((1, "L"), (-1, "R")):
    BODY_POINTS.update({
        f"shoulder.{_s}": (mirror(SHOULDER, _side), (0.062, 0.062)),
        f"elbow.{_s}": (mirror(ELBOW, _side), (0.048, 0.048)),
        f"wrist.{_s}": (mirror(WRIST, _side), (0.036, 0.04)),
        f"hip.{_s}": (mirror(HIP_JOINT, _side), (0.085, 0.085)),
        f"knee.{_s}": (mirror(KNEE, _side), (0.058, 0.06)),
        f"ankle.{_s}": (mirror(ANKLE, _side), (0.045, 0.05)),
    })
    BODY_EDGES += [("upper_chest", f"shoulder.{_s}"), (f"shoulder.{_s}", f"elbow.{_s}"), (f"elbow.{_s}", f"wrist.{_s}"),
                   ("pelvis", f"hip.{_s}"), (f"hip.{_s}", f"knee.{_s}"), (f"knee.{_s}", f"ankle.{_s}")]


def build_body(rig):
    names = list(BODY_POINTS)
    mesh = bpy.data.meshes.new("UnderSuit")
    mesh.from_pydata([BODY_POINTS[n][0] for n in names], [(names.index(a), names.index(b)) for a, b in BODY_EDGES], [])
    body = bpy.data.objects.new("UnderSuit", mesh)
    bpy.context.scene.collection.objects.link(body)
    skin = body.modifiers.new("Skin", "SKIN")
    skin.use_smooth_shade = True
    skin.branch_smoothing = 0.6
    for i, n in enumerate(names):
        mesh.skin_vertices[0].data[i].radius = BODY_POINTS[n][1]
    mesh.skin_vertices[0].data[names.index("pelvis")].use_root = True
    sub = body.modifiers.new("Subdivision", "SUBSURF")
    sub.levels = 2
    sub.render_levels = 2
    bpy.context.view_layer.objects.active = body
    body.select_set(True)
    bpy.ops.object.modifier_apply(modifier="Skin")
    bpy.ops.object.modifier_apply(modifier="Subdivision")
    body.data.materials.append(MATS["fabric"])
    for p in body.data.polygons:
        p.use_smooth = True
    body.select_set(False)

    # Automatic weights to the deforming bones, falling back to envelopes if bone heat fails.
    bpy.ops.object.select_all(action="DESELECT")
    body.select_set(True)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    for bone in rig.data.bones:
        if bone.name.startswith(("cape", "flap", "tabard", "tool", "mantle")): bone.use_deform = False
    try:
        bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    except RuntimeError:
        bpy.ops.object.parent_set(type="ARMATURE_ENVELOPE")
    if not body.vertex_groups or all(len(g.name) == 0 for g in body.vertex_groups):
        bpy.ops.object.parent_set(type="ARMATURE_ENVELOPE")
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = body
    body.select_set(True)
    bpy.ops.object.mode_set(mode="WEIGHT_PAINT")
    bpy.ops.object.vertex_group_limit_total(limit=4)
    bpy.ops.object.vertex_group_normalize_all(lock_active=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    body.select_set(False)
    for bone in rig.data.bones:
        bone.use_deform = bone.name != "root"
    return body


# ---------------------------------------------------------------- armour pieces (rigid, one bone each)

PIECES = []  # (object, bone)


def finish(obj, bone, mat, angle=0.6, bevel=0.0, segments=5):
    obj.data.materials.append(MATS[mat])
    if bevel > 0:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width = bevel
        mod.segments = segments
        mod.limit_method = "ANGLE"
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_apply(modifier=mod.name)
    for p in obj.data.polygons:
        p.use_smooth = True
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.shade_smooth_by_angle(angle=angle)
    obj.select_set(False)
    PIECES.append((obj, bone))
    return obj


def box(name, bone, mat, size, loc, bevel=0.012, rot=(0, 0, 0), taper=None):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if taper:
        # Narrow the top (+Z) face: taper = (x factor, y factor).
        for v in obj.data.vertices:
            if v.co.z > 0:
                v.co.x *= taper[0]
                v.co.y *= taper[1]
    return finish(obj, bone, mat, bevel=bevel)


def sphere(name, bone, mat, radius, loc, scale=(1, 1, 1), seg=24, rings=14):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=rings, radius=radius, location=loc)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(obj, bone, mat, angle=1.2)


def tube(name, bone, mat, start, end, r0, r1, verts=16, angle=1.0):
    start, end = Vector(start), Vector(end)
    axis = end - start
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r0, radius2=r1, depth=axis.length, location=(start + end) / 2)
    obj = bpy.context.active_object
    obj.name = name
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(axis.normalized())
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
    return finish(obj, bone, mat, angle=angle)


def ring(name, bone, mat, loc, major, minor, rot=(0, 0, 0), scale=(1, 1, 1)):
    bpy.ops.mesh.primitive_torus_add(major_radius=major, minor_radius=minor, major_segments=64, minor_segments=10, location=loc,
                                     rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(obj, bone, mat, angle=1.2)


def shell(name, bone, mat, center, radius, keep, scale=(1, 1, 1), thickness=0.01, seg=40, rings=24):
    """A cut-out piece of a sphere: keep(co) decides which vertices stay (co relative to the centre, before scale)."""
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=rings, radius=radius, location=center)
    obj = bpy.context.active_object
    obj.name = name
    mesh = bmesh.new()
    mesh.from_mesh(obj.data)
    bmesh.ops.delete(mesh, geom=[v for v in mesh.verts if not keep(v.co)], context="VERTS")
    mesh.to_mesh(obj.data)
    mesh.free()
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    solid = obj.modifiers.new("Solidify", "SOLIDIFY")
    solid.thickness = thickness
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=solid.name)
    return finish(obj, bone, mat, angle=1.2)


def poly_mesh(name, bone, mat, vertices, faces, uvs=None):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    if uvs:
        layer = mesh.uv_layers.new(name="UVMap")
        for polygon in mesh.polygons:
            coords=[uvs[mesh.loops[loop].vertex_index] for loop in polygon.loop_indices]
            area=abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(coords,coords[1:]+coords[:1])))
            if area<1e-9:
                # Loft end caps need their own planar UV island. Reusing a
                # constant-V perimeter collapses tangents and corrupts normals.
                axis=max(range(3),key=lambda a:abs(polygon.normal[a]));axes=[a for a in range(3) if a!=axis]
                points=[mesh.vertices[i].co for i in polygon.vertices]
                lo=[min(p[a] for p in points) for a in axes];hi=[max(p[a] for p in points) for a in axes]
                coords=[tuple((p[a]-lo[k])/max(.0001,hi[k]-lo[k]) for k,a in enumerate(axes)) for p in points]
            for loop,uv in zip(polygon.loop_indices,coords):
                layer.data[loop].uv = uv
    else:
        # Generated plates and tubes need real UV coordinates as well as primitives.
        # Per-face dominant-axis projection avoids the old all-zero UV fallback.
        layer=mesh.uv_layers.new(name="UVMap")
        lo=Vector(tuple(min(v.co[a] for v in mesh.vertices) for a in range(3)))
        hi=Vector(tuple(max(v.co[a] for v in mesh.vertices) for a in range(3)))
        for polygon in mesh.polygons:
            axis=max(range(3),key=lambda a:abs(polygon.normal[a]));axes=[a for a in range(3) if a!=axis]
            for loop in polygon.loop_indices:
                co=mesh.vertices[mesh.loops[loop].vertex_index].co
                layer.data[loop].uv=tuple((co[a]-lo[a])/max(.0001,hi[a]-lo[a]) for a in axes)
    return finish(obj, bone, mat, angle=1.3)


def loft(name, bone, mat, sections, segments=16, folds=0.0):
    """Closed elliptical garment with irregular, deliberately non-cylindrical folds."""
    if folds:
        refined=[]
        for a,b in zip(sections,sections[1:]):
            for k in range(5):
                t=k/5;refined.append(tuple(x+(y-x)*t for x,y in zip(a,b)))
        sections=refined+[sections[-1]];segments=max(segments,40)
    verts, faces, uv = [], [], []
    for j, (x, y, z, rx, ry) in enumerate(sections):
        for i in range(segments + 1):
            t = i / segments * math.tau
            v=j/(len(sections)-1)
            wrinkle = 1 + folds * (.65*math.sin(5*t+v*5) + .3*math.sin(9*t-v*6))
            # Broad diagonal folds terminate at the garment seams; a narrower
            # neighbouring trough makes each ridge read as folded cloth.
            wave=math.sin(v*29+2.5*math.sin(t)+.7*math.sin(3*t))
            ridge=wave*.65+.35*math.copysign(abs(wave)**3,wave)
            tension=(1-v)**.8 if name=="Tunic" else .3+.7*v
            wrinkle += folds*1.6*ridge*math.sin(math.pi*v)**1.4*tension*(.3+.7*abs(math.sin(t)))
            verts.append((x + rx*math.cos(t)*wrinkle, y+ry*math.sin(t)*wrinkle, z))
            uv.append((i/segments, j/(len(sections)-1)))
            if j and i:
                a=j*(segments+1)+i
                faces.append((a, a-1, a-segments-2, a-segments-1))
    faces += [tuple(range(segments,-1,-1)), tuple((len(sections)-1)*(segments+1)+i for i in range(segments+1))]
    return poly_mesh(name,bone,mat,verts,faces,uv)


def curve_tube(name, bone, mat, points, radius, sides=6):
    organic=name.startswith(("Finger.","Thumb."))
    if organic:
        controls=[Vector(p) for p in points];points=[];sides=16
        for k in range(len(controls)-1):
            a=controls[max(k-1,0)];b=controls[k];c=controls[k+1];d=controls[min(k+2,len(controls)-1)]
            for step in range(8):
                t=step/8;points.append(.5*(2*b+(-a+c)*t+(2*a-5*b+4*c-d)*t*t+(-a+3*b-3*c+d)*t*t*t))
        points.append(controls[-1])
    verts, faces, uv = [], [], []
    for j,p in enumerate(points):
        tangent=Vector(points[min(j+1,len(points)-1)])-Vector(points[max(0,j-1)])
        tangent.normalize()
        u=tangent.cross(Vector((0,1,0)))
        if u.length < .01: u=tangent.cross(Vector((0,0,1)))
        u.normalize(); v=tangent.cross(u)
        for i in range(sides):
            t=i/sides*math.tau
            taper=(1-.18*j/(len(points)-1))*(1-.40*max(0,(j/(len(points)-1)-.85)/.15)**2) if organic else 1
            verts.append(Vector(p)+radius*taper*(math.cos(t)*u+math.sin(t)*v))
            uv.append((i/sides,j/(len(points)-1)))
            if j:
                a=j*sides+i; b=j*sides+(i+1)%sides
                faces.append((a,b,b-sides,a-sides))
    if organic:
        faces.extend([tuple(range(sides-1,-1,-1)),tuple((len(points)-1)*sides+i for i in range(sides))])
    return poly_mesh(name,bone,mat,verts,faces,uv)


def strap(name,bone,mat,a,b,width=.045,depth=.012):
    a,b=Vector(a),Vector(b)
    if "Harness" in name or "Diagonal" in name:
        across=Vector((b.z-a.z,0,a.x-b.x)).normalized()
        verts=[];faces=[];uv=[];edges=[[],[]]
        for j in range(17):
            t=j/16;centre=a.lerp(b,t);centre.y+=.025*math.sin(t*math.pi)
            for layer in range(2):
                for side in (-1,1):
                    p=centre+across*width*.5*side;p.y+=(1 if layer==0 else -1)*depth*.5
                    verts.append(p);uv.append(((side+1)/2,t))
            edges[0].append(verts[-4]);edges[1].append(verts[-3])
            if j:
                k=j*4;faces.extend([(k-4,k-3,k+1,k),(k-2,k+2,k+3,k-1),
                                   (k-4,k,k+2,k-2),(k-3,k-1,k+3,k+1)])
        obj=poly_mesh(name,bone,mat,verts,faces,uv)
        for edge in edges:curve_tube(name+"Edge",bone,"leather",edge,.0018,5)
        for j in range(2,30):
            t=j/32;centre=a.lerp(b,t);centre.y+=.025*math.sin(t*math.pi)+depth*.5+.001
            for side in (-1,1):
                p=centre+across*(width*.5-.004)*side
                tube(name+"Stitch",bone,"armor",p,p+(b-a).normalized()*.003,.00065,.00065,4)
        return obj
    obj=box(name,bone,mat,(width,depth,(b-a).length),(a+b)/2,bevel=.004)
    obj.rotation_mode="QUATERNION"
    obj.rotation_quaternion=Vector((0,0,1)).rotation_difference((b-a).normalized())
    return obj


def shield(name,bone,mat,outline,y,bulge=.01):
    """Pressed curved plate with rounded corners and a continuous rolled bevel."""
    boundary=[]
    for i,p in enumerate(outline):
        p=Vector(p);before=Vector(outline[i-1]);after=Vector(outline[(i+1)%len(outline)])
        a=p+(before-p)*min(.16,.007/max(.00001,(before-p).length))
        b=p+(after-p)*min(.16,.007/max(.00001,(after-p).length))
        for k in range(6):
            t=k/5;boundary.append((1-t)**2*a+2*(1-t)*t*p+t*t*b)
    cx=sum(p[0] for p in boundary)/len(boundary);cz=sum(p[1] for p in boundary)/len(boundary)
    n=len(boundary);vertices=[];faces=[];uv=[]
    xmin=min(p[0] for p in boundary);xmax=max(p[0] for p in boundary)
    zmin=min(p[1] for p in boundary);zmax=max(p[1] for p in boundary)
    for j,r in enumerate((1,.985,.95,.87,.70,.47,.22)):
        for i,p in enumerate(boundary):
            x=cx+(p[0]-cx)*r;z=cz+(p[1]-cz)*r
            vertices.append((x,y+bulge*1.3*(1-r**6),z))
            uv.append(((x-xmin)/max(.001,xmax-xmin),(z-zmin)/max(.001,zmax-zmin)))
            if j:
                a=j*n+i;b=j*n+(i+1)%n;faces.append((a-n,b-n,b,a))
    vertices.append((cx,y+bulge*1.3,cz));uv.append((.5,.5))
    for i in range(n):faces.append((6*n+i,6*n+(i+1)%n,7*n))
    return poly_mesh(name,bone,mat,vertices,faces,uv)


def device(name,bone,center,radius):
    x,y,z=center
    tube(name+"Gasket",bone,"dark",(x,y-.012,z),(x,y+.006,z),radius*1.13,radius*1.13,24)
    tube(name+"Ceramic",bone,"armor",(x,y,z),(x,y+.022,z),radius,radius*.94,24)
    tube(name+"Lens",bone,"visor",(x,y+.021,z),(x,y+.028,z),radius*.71,radius*.71,24)
    ring(name+"Light",bone,"light",(x,y+.03,z),radius*.43,.0018,rot=(math.pi/2,0,0))
    for t in range(6):
        a=t/6*math.tau
        tube(name+"Screw"+str(t),bone,"metal",(x+radius*.84*math.cos(a),y+.02,z+radius*.84*math.sin(a)),
             (x+radius*.84*math.cos(a),y+.025,z+radius*.84*math.sin(a)),.0024,.0024,6)


def boot_upper(side,s):
    sections=[(-.082,.039,.088),(-.060,.059,.118),(-.015,.064,.120),
              (.035,.065,.105),(.080,.065,.075),(.125,.063,.054),(.175,.054,.043),(.195,.033,.030)]
    verts=[];faces=[];uv=[];n=24
    for j,(y,width,height) in enumerate(sections):
        for i in range(n+1):
            t=i/n*math.pi
            x=side*.115+width*math.cos(t)
            z=.034+height*math.sin(t)**.75
            verts.append((x,y,z));uv.append((i/n,j/(len(sections)-1)))
            if i and j:
                a=j*(n+1)+i;faces.append((a,a-1,a-n-2,a-n-1))
    # Close toe and heel; the curved upper must not have open, sandal-like ends.
    faces.append(tuple(range(n,-1,-1)))
    faces.append(tuple((len(sections)-1)*(n+1)+i for i in range(n+1)))
    poly_mesh("BootUpper."+s,"foot."+s,"armor",verts,faces,uv)
    for j in range(3):
        y=.025+j*.048;height=.110-j*.025
        pts=[]
        for i in range(13):
            a=.2+(math.pi-.4)*i/12
            pts.append((side*.115+.065*math.cos(a),y+.005*math.cos(a),.039+height*math.sin(a)**.75))
        curve_tube("BootFlexSeam."+s,"foot."+s,"rubber",pts,.006,8)


def shin_wrap(side,s):
    verts=[];faces=[];uv=[];rim=[];hem=[];cols=64;rows=28
    for j in range(rows+1):
        v=j/rows
        for i in range(cols+1):
            t=i/cols*math.tau;front=max(0,math.sin(t))
            top=.434-.066*front**3
            bottom=.197+.010*math.cos(2*t)-.008*front
            z=top*(1-v)+bottom*v
            rx=.066*(1-v)+.046*v+.004*math.sin(v*math.pi)
            ry=.064*(1-v)+.049*v
            # Compressed folds at the ankle fade toward the stretched calf.
            fold=.0025*math.sin(5*t+v*4)+.0035*math.sin(v*15+t*2)*v*v
            x=side*.115+(rx+fold)*math.cos(t)
            y=-.006-.012*v+(ry+fold)*math.sin(t)
            p=(x,y,z);verts.append(p);uv.append((i/cols,1-v))
            if j==0:rim.append(p)
            if j==rows:hem.append(p)
            if i and j:
                a=j*(cols+1)+i;faces.append((a,a-1,a-cols-2,a-cols-1))
    poly_mesh("ShinSleeve."+s,"shin."+s,"coat",verts,faces,uv)
    curve_tube("ShinRolledRim."+s,"shin."+s,"coat",rim,.0028,8)
    curve_tube("ShinHem."+s,"shin."+s,"coat",hem,.0022,8)
    if s=="L":
        # The opposite leg has the broad dark inset visible in the concept.
        verts=[];faces=[];uv=[];seam=[]
        for j in range(25):
            v=j/24
            for i in range(17):
                u=i/16;t=math.pi-(.40+u*.97)
                z=.354-v*.146
                q=(.434-z)/(.434-.197)
                rx=.066*(1-q)+.046*q+.004*math.sin(q*math.pi)
                ry=.064*(1-q)+.049*q
                fold=.0025*math.sin(5*t+q*4)+.0035*math.sin(q*15+t*2)*q*q
                p=(side*.115+(rx+fold+.002)*math.cos(t),-.006-.012*q+(ry+fold+.002)*math.sin(t),z)
                verts.append(p);uv.append((u,v))
                if i==16:seam.append(p)
                if i and j:
                    a=j*17+i;faces.append((a,a-1,a-18,a-17))
        poly_mesh("ShinFabricInset."+s,"shin."+s,"fabric",verts,faces,uv)
        curve_tube("ShinInsetSeam."+s,"shin."+s,"leather",seam,.0010,6)


def build_armor():
    # Face shield is a broad curved teardrop; its single eye is centred on the face.
    center=(0,.006,1.682)
    liner=sphere("HelmetShell","head","dark",.153,center,scale=(.98,1.05,1.08),seg=48,rings=32)
    for v in liner.data.vertices:
        v.co.z=max(v.co.z,-.122)
        if v.co.z<.018 and v.co.y>-.015:
            v.co.x*=.89;v.co.y*=.88
    shell("HelmetCrown","head","armor",center,.155,lambda c:c.z>.055,
          scale=(.98,1.05,1.08),thickness=.003,seg=64,rings=40)
    shell("HelmetRearPanel","head","armor",center,.156,lambda c:c.y<-.055 and -.060<c.z<.058,
          scale=(.98,1.05,1.08),thickness=.003,seg=64,rings=40)
    # A constant-width crown inlay avoids the staircase left by cutting a
    # longitude band out of UV-sphere rings at a fixed X threshold.
    for name,width,offset,mat in [("CrestGasket",.052,.004,"dark"),("HelmetCrest",.038,.005,"accent")]:
        verts=[];faces=[];uv=[]
        for j in range(49):
            t=-.98+j/48*1.53
            for i in range(9):
                x=(i/8-.5)*width;radius=math.sqrt(1-(x/.155)**2)
                verts.append((x,.006+(.16275+offset)*math.sin(t)*radius,1.682+(.1674+offset)*math.cos(t)*radius))
                uv.append((i/8,j/48))
                if i and j:
                    k=j*9+i;faces.append((k,k-1,k-10,k-9))
        poly_mesh(name,"head",mat,verts,faces,uv)
    shell("HelmetTempleCeramic","head","armor",center,.156,lambda c:abs(c.x)>.095 and -.028<c.z<.068 and c.y<.035,
          scale=(.98,1.05,1.08),thickness=.003,seg=96,rings=56)
    outline=[(-.112,1.766),(-.076,1.796),(0,1.807),(.076,1.796),(.112,1.766),
             (.125,1.708),(.108,1.641),(.063,1.578),(0,1.567),(-.063,1.578),(-.108,1.641),(-.125,1.708)]
    # Periodic Catmull-Rom interpolation rounds the shield silhouette without
    # flattening its broad face or losing the narrower jaw.
    original=outline;outline=[]
    for i,p in enumerate(original):
        a=Vector(original[(i-1)%len(original)]);b=Vector(p)
        c=Vector(original[(i+1)%len(original)]);d=Vector(original[(i+2)%len(original)])
        for k in range(4):
            t=k/4
            q=.5*((2*b)+(-a+c)*t+(2*a-5*b+4*c-d)*t*t+(-a+3*b-3*c+d)*t*t*t)
            outline.append(tuple(q))
    count=len(outline)
    # Ring strips follow an ellipsoid, preserving a convex reflection across the visor.
    vertices=[]; faces=[]; uv=[]
    for j in range(9):
        r=j/8
        for i,(x,z) in enumerate(outline):
            xx=x*r; zz=1.693+(z-1.693)*r
            yy=.020+.165*math.sqrt(max(.06,1-(xx/.158)**2-((zz-1.682)/.187)**2))
            vertices.append((xx,yy,zz)); uv.append((.5+xx/.27,.5+(zz-1.693)/.27))
            if j:
                a=j*count+i; b=j*count+(i+1)%count
                faces.append((a,b,b-count,a-count))
    poly_mesh("FaceShield","head","visor",vertices,faces,uv)
    rim=[vertices[8*count+i] for i in range(count)]
    curve_tube("VisorCopperSeal","head","accent",rim+[rim[0]],.0032,6)
    brow=[(x,y-.002,z+.012) for x,y,z in rim[:17]]
    curve_tube("BrowCeramic","head","armor",brow,.010,8)
    jaw=[(x*1.065,y+.001,z-.007) for x,y,z in rim[20:]+rim[:1]]
    curve_tube("JawCeramic","head","armor",jaw,.010,8)
    eye=[]
    for i in range(65):
        t=i/64*math.tau;x=-.018+.0252*math.cos(t);z=1.741+.0252*math.sin(t)
        y=.0215+.165*math.sqrt(max(.06,1-(x/.158)**2-((z-1.682)/.187)**2))
        eye.append((x,y,z))
    curve_tube("VisorEye","head","light",eye,.0016,8)
    box("ChinGuard","head","leather",(.059,.039,.034),(0,.151,1.575),.009)
    box("ChinVent","head","dark",(.034,.007,.015),(0,.175,1.572),.004)
    for i in range(3):
        box("ChinSlit"+str(i),"head","rubber",(.021,.004,.002),(0,.180,1.567+i*.005),0)
    box("ForeheadSlot","head","dark",(.072,.032,.012),(0,.096,1.824),.004,rot=(.3,0,0))
    box("ForeheadLight","head","light",(.052,.005,.003),(0,.114,1.828),.001)
    for side in (-1,1):
        tube("EarGasket","head","dark",(side*.135,0,1.69),(side*.169,0,1.69),.057,.056,24)
        tube("EarCeramic","head","armor",(side*.166,0,1.69),(side*.180,0,1.69),.054,.048,24)
        tube("EarLens","head","dark",(side*.180,0,1.69),(side*.184,0,1.69),.035,.033,24)
        ring("EarCyanRing","head","light",(side*.186,0,1.69),.025,.0018,rot=(0,math.pi/2,0))
        tube("AntennaBase","head","dark",(side*.129,-.059,1.710),(side*.129,-.059,1.750),.009,.006,10)
        tube("HelmetAntenna","head","rubber",(side*.129,-.059,1.750),(side*.132,-.062,1.865),.0035,.0025,8)
        curve_tube("HelmetPanelSeam","head","leather",[(side*.075,.108,1.797),(side*.077,.04,1.825),
                   (side*.074,-.03,1.823),(side*.065,-.10,1.79)],.0022,5)
        box("TemplePatch","head","accent",(.008,.036,.022),(side*.124,.027,1.788),.003,rot=(0,side*.6,0))
        cheek=[(side*x,y,z) for x,y,z in [(.150,.040,1.667),(.133,.094,1.647),(.087,.132,1.601),
               (.035,.150,1.565),(.063,.104,1.551),(.124,.021,1.586),(.151,-.005,1.625)]]
        plate=poly_mesh("CheekCeramic","head","armor",cheek,[tuple(range(len(cheek)))])
        solid=plate.modifiers.new("CeramicThickness","SOLIDIFY");solid.thickness=.006
        bpy.context.view_layer.objects.active=plate;bpy.ops.object.modifier_apply(modifier=solid.name)
        curve_tube("CheekSeam","head","leather",[cheek[i] for i in (0,1,2,3)],.0022,6)
        for x,y,z in [(side*.134,.057,1.634),(side*.092,.116,1.582)]:
            sphere("CheekRivet","head","metal",.0026,(x,y+.006,z),seg=8,rings=6)
        # Narrow service recesses sit flush in the cheek plate, with small bronze
        # locator marks on the black shield rather than a second face light.
        for i in range(3):
            box("CheekServiceVent","head","dark",(.012,.006,.004),
                (side*(.115-i*.014),.101+i*.010,1.616-i*.010),.001,rot=(0,side*.60,0))
        line=[]
        for x,z in [(side*.103,1.675),(side*.088,1.653),(side*.067,1.642),(side*.050,1.606)]:
            y=.022+.165*math.sqrt(max(.06,1-(x/.158)**2-((z-1.682)/.187)**2))
            line.append((x,y,z))
        curve_tube("VisorEtchedBorder","head","accent",line,.0008,5)

    # Fabric torso has a pinched waist, irregular folds, split hem and layered seam.
    loft("Tunic","spine","coat",[(0,0,1.015,.153,.108),(0,0,1.055,.156,.114),
         (0,0,1.10,.143,.109),(0,0,1.16,.155,.112),(0,0,1.23,.178,.125),
         (0,0,1.30,.183,.121),(0,0,1.37,.186,.106),(0,0,1.445,.159,.082)],24,.065)
    strap("MainHarness","chest","leather",(.155,.105,1.445),(-.145,.141,1.11),.042)
    strap("CrossHarness","spine","leather",(-.15,.125,1.39),(.15,.143,1.20),.034)
    for i in range(5):
        t=i/5
        x=.14-.28*t; z=1.415-.30*t
        box("HarnessPatch","chest","accent",(.036,.008,.033),(x,.157,z),.003,rot=(0,.7,0))
        box("HarnessPatchInset","chest","dark",(.023,.004,.020),(x,.163,z),.002,rot=(0,.7,0))
    box("HarnessBuckle","spine","metal",(.047,.020,.046),(-.035,.162,1.18),.006,rot=(0,-.8,0))
    box("HarnessBuckleInset","spine","leather",(.027,.023,.027),(-.035,.166,1.18),.002,rot=(0,-.8,0))
    device("ChestDevice","chest",(.076,.162,1.272),.048)
    for side,s in ((1,"L"),(-1,"R")):
        strap("BackHarness."+s,"chest","leather",(side*.14,-.10,1.435),(side*.125,-.13,1.08),.043)
    # Belt wraps the body; metal buckle is an open rectangle over leather.
    loft("Belt","hips","leather",[(0,0,1.008,.169,.126),(0,0,1.066,.169,.126)],24)
    box("BeltBuckle","hips","metal",(.078,.022,.067),(.025,.136,1.034),.008)
    box("BuckleInset","hips","dark",(.050,.026,.044),(.025,.140,1.034),.005)
    box("BucklePin","hips","metal",(.032,.008,.006),(.036,.157,1.035),.002)
    for i in range(7):
        a=(i/6-.5)*2.2
        x=.171*math.sin(a); y=.129*math.cos(a)
        box("BeltLoop","hips","dark",(.012,.017,.063),(x,y,1.038),.002,rot=(0,0,-a))
    for x,mat in [(-.111,"accent"),(-.185,"dark"),(.177,"leather")]:
        y=.111 if abs(x)<.15 else .064
        width=.104 if mat=="accent" else .087
        height=.116 if mat=="accent" else .103
        box("PouchBacking","hips","rubber",(width+.015,.065,height+.015),(x,y,1.012),.012)
        box("PouchFlap","hips",mat,(width,.019,height),(x,y+.038,1.023),.008)
        box("PouchClasp","hips","dark",(.031,.008,.013),(x,y+.052,1.021),.002)
        for side in (-1,1):
            for j in range(9):
                z=1.023-height*.38+j*height*.09
                tube("PouchStitch","hips","armor",(x+side*(width/2-.006),y+.049,z),
                     (x+side*(width/2-.006),y+.049,z+.003),.00055,.00055,4)
    cable=[]
    for i in range(65):
        t=i/64*math.tau
        cable.append((-.188-.020*math.sin(t),.074+.026*math.cos(t)+.003*math.cos(t*24),.905+.066*math.cos(t)))
    curve_tube("HipCoiledCable","hips","accent",cable,.007,6)
    box("ToolHolster","hips","leather",(.065,.088,.143),(-.192,-.005,.905),.012,rot=(0,-.12,0))

    # Tall pack remains visible above the shoulder cloak, with side marker lights.
    box("PackFrame","chest","dark",(.34,.18,.385),(0,-.163,1.315),.028)
    box("Backpack","chest","armor",(.317,.179,.36),(0,-.180,1.335),.029)
    box("PackRearPanel","chest","accent",(.242,.020,.283),(0,-.281,1.337),.016)
    box("PackSpine","chest","dark",(.057,.028,.287),(0,-.298,1.34),.008)
    for side in (-1,1):
        box("PackSideOrange","chest","accent",(.023,.127,.286),(side*.162,-.182,1.35),.010)
        box("PackSideSlot","chest","dark",(.027,.048,.18),(side*.178,-.175,1.38),.012)
        box("PackSideLight","chest","light",(.005,.006,.107),(side*.194,-.153,1.398),.002)
        tube("Nozzle","chest","dark",(side*.104,-.224,1.16),(side*.104,-.224,1.105),.034,.039,16)
        ring("NozzleLip","chest","metal",(side*.104,-.224,1.105),.034,.005)
        for i in range(5):
            box("PackVent","chest","dark",(.066,.009,.007),(side*.088,-.299,1.24+i*.022),.001)
    tube("PackAntenna","chest","rubber",(-.139,-.18,1.50),(-.139,-.18,1.68),.006,.003,10)
    tube("PackAntennaOrange","chest","accent",(-.139,-.18,1.60),(-.139,-.18,1.625),.006,.006,10)
    # Rear features resolved by the owner's turntable recording: twin transverse
    # circular lower housings, central service recess and the upper carry handles.
    for side in (-1,1):
        tube("PackLowerDrum","chest","leather",(side*.075,-.219,1.115),(side*.159,-.219,1.115),.073,.073,32)
        for x in (.084,.148):
            ring("PackDrumRim","chest","armor",(side*x,-.219,1.115),.073,.008,rot=(0,math.pi/2,0))
        tube("PackDrumCentre","chest","dark",(side*.160,-.219,1.115),(side*.165,-.219,1.115),.046,.045,24)
        ring("PackDrumInset","chest","metal",(side*.166,-.219,1.115),.035,.003,rot=(0,math.pi/2,0))
        curve_tube("PackHandle","chest","rubber",[(side*.055,-.18,1.51),(side*.06,-.18,1.548),
                   (side*.126,-.18,1.548),(side*.135,-.18,1.51)],.009,8)
    box("PackRearCeramic","chest","armor",(.285,.017,.275),(0,-.311,1.345),.026)
    # Rounded vertical service well: the reference has an oval opening, with a
    # bridge across its upper half and two visible fittings inside.
    tube("PackServiceInset","chest","leather",(0,-.326,1.297),(0,-.336,1.297),.062,.062,48)
    obj=PIECES[-1][0]
    for vertex in obj.data.vertices:vertex.co.z*=1.40
    tube("PackServiceHole","chest","rubber",(0,-.337,1.297),(0,-.344,1.297),.049,.049,48)
    obj=PIECES[-1][0]
    for vertex in obj.data.vertices:vertex.co.z*=1.50
    for side in (-1,1):
        tube("PackServiceFitting","chest","leather",(side*.035,-.346,1.29),(side*.035,-.353,1.29),.016,.013,16)
        box("PackLowerWing","chest","armor",(.051,.13,.142),(side*.164,-.233,1.252),.018)
        box("PackWingSlot","chest","dark",(.022,.011,.080),(side*.166,-.304,1.255),.007)
        for j in range(3):
            box("PackRearWearPanel","chest","leather",(.040,.003,.007),(side*.102,-.322,1.245+j*.038),.001)
    box("PackServiceCrossbar","chest","metal",(.111,.015,.009),(0,-.353,1.33),.003)
    box("PackUpperSlot","chest","dark",(.126,.012,.012),(0,-.327,1.465),.005)
    box("PackDrumBridge","chest","armor",(.322,.144,.034),(0,-.227,1.184),.009)
    box("PackLowerSpine","chest","armor",(.105,.100,.076),(0,-.242,1.132),.019)
    box("PackLowerInset","chest","dark",(.070,.012,.024),(0,-.299,1.131),.004)
    for i in range(4):
        box("PackLowerGrille","chest","accent",(.008,.005,.017),(-.025+i*.017,-.308,1.131),.001)

    for side,s in ((1,"L"),(-1,"R")):
        arm=f"upper_arm.{s}"; fore=f"forearm.{s}"; hand=f"hand.{s}"; shin=f"shin.{s}"
        if side==1:
            sphere("ShoulderCeramic",arm,"armor",.079,mirror((.218,.0,1.425),side),scale=(.78,1.05,1.0),seg=40,rings=28)
            strap("ShoulderOrange",arm,"accent",(.261,.035,1.46),(.271,.039,1.393),.019)
        loft("Sleeve."+s,arm,"coat",[(side*.22,0,1.414,.070,.075),(side*.237,-.005,1.36,.069,.069),
             (side*.251,-.012,1.29,.063,.062),(side*.260,-.016,1.235,.061,.060),
             (side*.265,-.018,1.20,.054,.054)],16,.085)
        tube("SleeveBand."+s,arm,"accent",mirror((.262,-.016,1.213),side),mirror((.264,-.016,1.197),side),.055,.054,16)
        loft("Bracer."+s,fore,"armor",[(side*.278,-.015,1.105,.060,.059),
             (side*.283,-.007,1.065,.062,.060),(side*.291,0,1.0,.053,.052),(side*.297,.004,.947,.045,.046)],16)
        cx=side*.291
        contour=[(cx-.041,1.114),(cx+.043,1.108),(cx+.052,1.069),(cx+.039,.956),
                 (cx+.022,.937),(cx-.030,.944),(cx-.048,1.026)]
        shield("BracerFaceGasket."+s,fore,"leather",contour,.057,.009)
        contour=[(cx+(x-cx)*.91,1.026+(z-1.026)*.94) for x,z in contour]
        shield("BracerFacePlate."+s,fore,"armor",contour,.068,.009)
        for dx,z in [(-.030,1.093),(.030,1.087),(-.027,.958),(.027,.964)]:
            tube("BracerRivet."+s,fore,"metal",(cx+dx,.080,z),(cx+dx,.083,z),.0026,.0026,8)
        for z,x in [(1.082,.28),(.969,.296)]:
            box("BracerStrap."+s,fore,"leather",(.092,.027,.016),mirror((x,.043,z),side),.004)
        box("BracerRidge."+s,fore,"accent",(.018,.025,.123),mirror((.319,.024,1.024),side),.005,rot=(0,side*.10,0))
        if side==-1:
            box("WristComputer",fore,"dark",(.066,.023,.091),(-.293,.083,1.03),.006)
            box("WristScreen",fore,"screen",(.044,.004,.064),(-.293,.097,1.032),.002)
            for i in range(5):
                box("ScreenReadout",fore,"light",(.029 if i%2 else .018,.002,.0017),(-.294,.100,1.01+i*.009),0)
        loft("Palm."+s,hand,"rubber",[(side*.298,.005,.919,.017,.028),
             (side*.302,.010,.899,.023,.040),(side*.302,.010,.867,.024,.042),
             (side*.304,.010,.841,.019,.035)],32)
        verts=[];faces=[];uv=[]
        for j in range(13):
            v=j/12
            for i in range(17):
                u=i/16;t=(u-.5)*1.9
                z=.909-.052*v-.004*math.cos(t*2)*v
                width=.029+.007*math.sin(v*math.pi)
                verts.append((side*(.303+(.022+.004*math.sin(v*math.pi))*math.cos(t)),.009+width*math.sin(t),z))
                uv.append((u,v))
                if i and j:
                    a=j*17+i;faces.append((a,a-1,a-18,a-17))
        poly_mesh("HandPlate."+s,hand,"armor",verts,faces,uv)
        for i,y in enumerate((-.020,0,.020,.039)):
            z=.843; length=.064-abs(i-1)*.009
            a=mirror((.307,y,z),side); b=mirror((.303,y+.009,z-length*.6),side); c=mirror((.285,y+.020,z-length),side)
            curve_tube("Finger."+s,f"fingers.{s}","rubber",[a,b,c],.009,7)
            box("FingerPlate."+s,f"fingers.{s}","accent",(.012,.015,.023),mirror((.313,y+.003,z-.016),side),.003)
        curve_tube("Thumb."+s,f"thumb.{s}","rubber",[mirror((.288,.042,.889),side),
                   mirror((.273,.066,.857),side),mirror((.277,.061,.839),side)],.013,8)
        # Trouser folds grow toward the knees; rear knee and instep stay dark.
        loft("Trousers."+s,f"thigh.{s}","coat",[(side*.103,0,.976,.093,.098),
             (side*.108,.002,.89,.098,.102),(side*.112,.005,.79,.092,.092),
             (side*.115,.012,.69,.084,.081),(side*.117,.018,.61,.077,.077),
             (side*.116,.020,.567,.071,.066)],20,.065)
        shield("ThighInset."+s,f"thigh.{s}","fabric",[(side*.115-.062,.865),(side*.115+.067,.865),
               (side*.115+.072,.755),(side*.115-.048,.678),(side*.115-.074,.705)],.098,.006)
        strap("ThighOrangeTrim."+s,f"thigh.{s}","accent",mirror((.177,.094,.893),side),
              mirror((.184,.096,.755),side),.018,.008)
        outline=[(side*.115-.045,.599),(side*.115+.045,.599),(side*.115+.069,.574),
                 (side*.115+.071,.547),(side*.115+.046,.452),(side*.115-.039,.452),(side*.115-.067,.535),(side*.115-.063,.575)]
        gasket=[(side*.115+(x-side*.115)*1.07,.520+(z-.520)*1.07) for x,z in outline]
        shield("KneeGasket."+s,shin,"rubber",gasket,.074,.024)
        shield("KneeOrange."+s,shin,"accent",outline,.082,.021)
        outline2=[(side*.115-.050,.555),(side*.115+.020,.561),(side*.115+.064,.531),
                  (side*.115+.039,.458),(side*.115-.030,.448),(side*.115-.062,.496)]
        shield("KneeCeramic."+s,shin,"armor",outline2,.108,.011)
        for x,z in outline2:
            sphere("KneeFastener."+s,shin,"metal",.0023,(x,.116,z),seg=8,rings=6)
        tube("KneeSideDisc."+s,shin,"dark",mirror((.174,.077,.539),side),mirror((.184,.077,.539),side),.014,.014,16)
        ring("KneeSideLight."+s,shin,"light",mirror((.186,.077,.539),side),.008,.001,rot=(0,math.pi/2,0))
        box("KneeSlot."+s,shin,"dark",(.029,.006,.011),mirror((.115,.125,.514),side),.002)
        box("KneeLight."+s,shin,"light",(.020,.003,.003),mirror((.115,.130,.514),side),0)
        shin_wrap(side,s)
        strap("ShinOrangeEdge."+s,shin,"accent",mirror((.156,.039,.353),side),mirror((.146,.035,.245),side),.012,.004)
        box("AnkleSeal."+s,shin,"rubber",(.116,.130,.070),mirror((.115,-.008,.157),side),.020)
        box("AnkleStrap."+s,shin,"leather",(.121,.139,.037),mirror((.115,-.008,.170),side),.012)
        box("AnkleBuckle."+s,shin,"metal",(.042,.013,.031),mirror((.115,.069,.17),side),.005)
        box("AnkleInset."+s,shin,"dark",(.029,.014,.020),mirror((.115,.074,.17),side),.003)
        box("BootLight."+s,shin,"light",(.020,.003,.003),mirror((.115,.084,.175),side),0)
        boot_upper(side,s)
        box("ToeOrange."+s,f"toe.{s}","accent",(.123,.099,.033),mirror((.115,.139,.042),side),.016)
        box("Sole."+s,f"foot.{s}","rubber",(.137,.287,.035),mirror((.115,.055,.020),side),.018)
        box("BootInstep."+s,f"foot.{s}","rubber",(.103,.042,.025),mirror((.115,.071,.133),side),.008,rot=(.45,0,0))
        box("HeelOrange."+s,f"foot.{s}","accent",(.121,.031,.045),mirror((.115,-.066,.055),side),.010)
        # Articulated diagonal boot overlays, side hinges and lugged rubber tread.
        for j,y in enumerate((.015,.073,.128)):
            # Ceramic instep strips wrap down the boot sides. A straight bar
            # across this arch leaves unsupported, floating ends in side view.
            verts=[];faces=[];uv=[]
            for row in range(5):
                yy=y+(row/4-.5)*.028
                h=float(np.interp(yy,[-.015,.035,.080,.125,.175],[.120,.105,.075,.054,.043]))
                width=float(np.interp(yy,[-.015,.035,.080,.125,.175],[.064,.065,.065,.063,.054]))
                for i in range(25):
                    t=.10+(math.pi-.20)*i/24
                    verts.append((side*.115+(width+.002)*math.cos(t),yy,.038+h*math.sin(t)**.75))
                    uv.append((i/24,row/4))
                    if row and i:
                        a=row*25+i;faces.append((a,a-1,a-26,a-25))
            poly_mesh("BootOverlay."+s,f"foot.{s}","armor",verts,faces,uv)
            curve_tube("BootOverlayRim."+s,f"foot.{s}","leather",verts[:25],.0014,6)
        for z,y,r in ((.104,-.024,.019),(.066,-.027,.015)):
            tube("BootHinge."+s,f"foot.{s}","leather",mirror((.171,y,z),side),mirror((.181,y,z),side),r,r,16)
            tube("BootHingePin."+s,f"foot.{s}","metal",mirror((.181,y,z),side),mirror((.184,y,z),side),r*.45,r*.45,12)
        for i in range(7):
            for edge in (-1,1):
                box("SoleTread."+s,f"foot.{s}","rubber",(.024,.025,.022),
                    mirror((.115+edge*.060,-.066+i*.039,.015),side),.004)
        # A continuous flexible seal avoids separate hose-like bars across the knee.
        loft("KneeGaiter."+s,shin,"fabric",[(side*.115,.004,.475,.061,.064),
             (side*.115,.004,.444,.064,.068),(side*.115,.002,.410,.063,.066),
             (side*.115,0,.374,.060,.062)],32,.10)


CAPE_SECTIONS=np.array([
        [(.10,.155,1.474),(-.18,.120,1.515),(-.285,-.025,1.475),(-.15,-.19,1.47),(.16,-.19,1.455)],
        [(-.32,.135,1.25),(-.35,.025,1.265),(-.32,-.14,1.26),(-.13,-.148,1.26),(.23,-.15,1.25)],
        [(-.36,.045,.90),(-.37,-.07,.91),(-.30,-.21,.90),(-.10,-.22,.89),(.26,-.19,.90)],
        [(-.20,-.08,.42),(-.25,-.18,.40),(-.25,-.31,.35),(-.05,-.30,.38),(.24,-.25,.49)],
    ],dtype=float)


def cape_surface(u,v):
    """Shared cloth parameterisation for the mesh and undistorted painted sigils."""
    u,v=np.broadcast_arrays(np.asarray(u),np.asarray(v))
    f=np.minimum(u*4,3.999999);i=f.astype(int);t=(f-i)[...,None]
    a=CAPE_SECTIONS[:,np.maximum(i-1,0)];b=CAPE_SECTIONS[:,i]
    c=CAPE_SECTIONS[:,i+1];d=CAPE_SECTIONS[:,np.minimum(i+2,4)]
    cross=.5*(2*b+(-a+c)*t+(2*a-5*b+4*c-d)*t*t+(-a+3*b-3*c+d)*t*t*t)
    f=np.minimum(v*3,2.999999);i=f.astype(int);t=(f-i)[...,None]
    def take(index):
        return np.take_along_axis(cross,index[None,...,None],axis=0)[0]
    a=take(np.maximum(i-1,0));b=take(i);c=take(i+1);d=take(np.minimum(i+2,3))
    return .5*(2*b+(-a+c)*t+(2*a-5*b+4*c-d)*t*t+(-a+3*b-3*c+d)*t*t*t)


def build_cloth(rig):
    # Continuous woven cowl, with diagonal compression folds rather than stacked tubes.
    verts=[];uv=[];faces=[];cols=80;rows=24
    for j in range(rows+1):
        v=j/rows
        for i in range(cols+1):
            t=i/cols*math.tau
            fold=.010*math.sin(v*16+2.3*math.sin(t))+.003*math.sin(t*13+v*9)
            rx=.108+.043*v+.015*math.sin(v*math.pi)+fold
            ry=.097+.055*v+fold
            verts.append((rx*math.cos(t),ry*math.sin(t),1.621-.147*v-.026*math.sin(t)+.009*math.sin(2*t)))
            uv.append((i/cols,1-v))
            if i and j:
                a=j*(cols+1)+i;faces.append((a,a-1,a-cols-2,a-cols-1))
    poly_mesh("WovenCowl","chest","cape_plain",verts,faces,uv)
    # A single continuous shawl/cape surface: the leading edge travels from the
    # collar diagonally over the right arm and continues into the calf-length hem.
    # Cross sections were reconstructed from the front concept and owner turntable.
    verts=[];uv=[];faces=[];cols=72;rows=60
    for j in range(rows+1):
        v=j/rows
        for i in range(cols+1):
            u=i/cols
            point=Vector(cape_surface(u,v))
            # Clearance over the covered sleeve. The seam is attached near the
            # collar, while the front shoulder folds stand away from the arm.
            clearance=max(0,1-u/.48)*math.sin(math.pi*min(1,v/.60))
            point.y+=.045*clearance;point.x-=.018*clearance
            fold=(.031*math.sin(u*math.tau*4.4+.55*v)+.009*math.sin(u*math.tau*9-v*2))*math.sin(math.pi*min(1,v*1.2))
            point.y+=fold;point.x+=fold*.3
            point.x+=.034*math.sin(v*17+1)*(1-u)**5*math.sin(math.pi*v)
            point.y+=.048*math.sin(v*13)*(1-u)**4*math.sin(math.pi*v)
            point.z+=.004*math.sin(u*41+v*9)+v**8*.012*math.sin(u*67)
            verts.append(tuple(point));uv.append((u,1-v))
            if i and j:
                k=j*(cols+1)+i;faces.append((k,k-1,k-cols-2,k-cols-1))
    obj=poly_mesh("ShoulderCape","cape.01","cape",verts,faces,uv)
    PIECES.remove((obj,"cape.01"))
    bind_cloth(obj,rig,[("cape.01",1.46),("cape.02",1.08),("cape.03",.65)],axis=2)
    # The right upper corner follows the covered arm softly when it is raised.
    arm_group=obj.vertex_groups.new(name="mantle.R")
    fore_group=obj.vertex_groups.new(name="mantle.elbow.R")
    chest_group=obj.vertex_groups.new(name="chest")
    for vertex in obj.data.vertices:
        u=uv[vertex.index][0];v=1-uv[vertex.index][1]
        shoulder=max(0,min(1,(vertex.co.z-.93)/.10))*max(0,min(1,(1.56-vertex.co.z)/.07))
        front=max(0,min(1,(vertex.co.y+.25)/.10))
        outer=max(0,min(1,(-vertex.co.x-.09)/.08))
        influence=shoulder*front*outer
        if influence:
            for group in vertex.groups:
                obj.vertex_groups[group.group].add([vertex.index],group.weight*(1-influence),"REPLACE")
            upper=max(0,1-abs(vertex.co.z-1.37)/.23)**2
            lower=max(0,1-abs(vertex.co.z-1.12)/.23)**2
            share=lower/(upper+lower) if upper+lower>.000001 else 1
            arm_group.add([vertex.index],influence*(1-share),"REPLACE")
            fore_group.add([vertex.index],influence*share,"REPLACE")
        # The upper back is trapped between the pack and the tunic. Keep this
        # attachment still; only fabric below the pack may stream backwards.
        pinned=max(0,min(1,(u-.38)/.14))*max(0,min(1,(vertex.co.z-1.00)/.12))
        pinned*=max(0,min(1,(.14-abs(vertex.co.x))/.04))
        if pinned:
            for group in list(vertex.groups):
                obj.vertex_groups[group.group].add([vertex.index],group.weight*(1-pinned),"REPLACE")
            chest_group.add([vertex.index],pinned,"REPLACE")
    for side,s in ((-1,"R"),(1,"L")):
        verts=[]; faces=[]; uv=[];cols=32;rows=32
        for j in range(rows+1):
            v=j/rows
            for i in range(cols+1):
                u=i/cols
                x=side*(.015+u*(.135+.025*v))
                y=.134*math.sqrt(max(.15,1-(x/.20)**2))+.030*v
                y+=.018*math.sin(u*8+v*3)*v+.009*math.sin(u*18-v*5)*v*v
                z=1.015-v*(.25+.075*(1-u))+.015*math.sin(u*math.pi)*v
                verts.append((x,y,z)); uv.append((u,1-v))
                if i and j:
                    a=j*(cols+1)+i; faces.append((a,a-1,a-cols-2,a-cols-1))
        obj=poly_mesh("CoatFlap."+s,"flap."+s,"coat",verts,faces,uv)
        PIECES.remove((obj,"flap."+s)); rigid_skin(obj,"flap."+s,rig)
    verts=[];faces=[];uv=[]
    for j in range(13):
        v=j/12
        for i in range(9):
            u=i/8
            verts.append((-.056+.105*u+.013*v,.164+.012*math.sin(u*math.pi)+.016*math.sin(v*5),
                          1.016-.435*v-.025*u*v))
            uv.append((u,1-v))
            if j and i:
                a=j*9+i;faces.append((a,a-1,a-10,a-9))
    obj=poly_mesh("FrontTabard","tabard.01","tabard",verts,faces,uv)
    PIECES.remove((obj,"tabard.01"))
    bind_cloth(obj,rig,[("tabard.01",.98),("tabard.02",.73)],2)


def bind_cloth(obj,rig,anchors,axis):
    obj.parent=rig
    groups=[obj.vertex_groups.new(name=name) for name,_ in anchors]
    for v in obj.data.vertices:
        z=v.co[axis]
        weights=[max(0,1-abs(z-pos)/(.4 if len(anchors)==3 else .28)) for _,pos in anchors]
        if sum(weights)<.001: weights[0 if z>anchors[0][1] else -1]=1
        total=sum(weights)
        for g,w in zip(groups,weights):
            if w:g.add([v.index],w/total,"REPLACE")
    mod=obj.modifiers.new("Armature","ARMATURE");mod.object=rig


def tailor_proportions():
    """Fit the high natural waist and layered garment lengths to the concept."""
    for obj,bone in PIECES:
        name=obj.name
        if bone=="head":
            matrix=obj.matrix_world.copy();inverse=matrix.inverted()
            for vertex in obj.data.vertices:
                point=matrix@vertex.co
                point.x*=.86
                lower=max(0,min(1,(1.67-point.z)/.12))
                point.z=1.72+(point.z-1.72)*.83+.05-.018*lower
                vertex.co=inverse@point
        if name.startswith(("Belt","Buckle","Pouch")):
            obj.location.z+=.105
        elif name.startswith("ChestDevice"):
            matrix=obj.matrix_world.copy();inverse=matrix.inverted()
            pivot=Vector((.076,.162,1.272));turn=Quaternion((0,0,1),math.radians(-14))
            for vertex in obj.data.vertices:
                point=turn@(matrix@vertex.co-pivot)+pivot;point.z+=.115
                vertex.co=inverse@point
        elif name=="Tunic":
            for v in obj.data.vertices:
                v.co.z+=.105*max(0,min(1,(1.445-v.co.z)/.43))
        elif name.startswith("WaistDiagonal"):
            obj.location.z+=.045
        elif name.startswith("HipCoiled"):
            obj.location.z+=.07
    for obj in bpy.context.scene.objects:
        if obj.name.startswith(("CoatFlap","FrontTabard")):
            for v in obj.data.vertices:v.co.z+=.075


def reprofile_legs(rig,body):
    """Match the reference's shorter upper leg and taller knee-to-ankle section."""
    def raised(z):
        if not .095<z<1.02:return z
        return z+.055*((z-.095)/.425 if z<.52 else (1.02-z)/.50)
    leg_prefix=("thigh.","shin.","foot.","toe.")
    for obj,bone in PIECES:
        if not bone.startswith(leg_prefix) or obj.name.startswith("CoatSide."):continue
        matrix=obj.matrix_world;inverse=matrix.inverted()
        for vertex in obj.data.vertices:
            point=matrix@vertex.co;point.z=raised(point.z);vertex.co=inverse@point
    groups={g.index for g in body.vertex_groups if g.name.startswith(leg_prefix)}
    for vertex in body.data.vertices:
        if sum(g.weight for g in vertex.groups if g.group in groups)>.5:
            vertex.co.z=raised(vertex.co.z)
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True);bpy.context.view_layer.objects.active=rig
    bpy.ops.object.mode_set(mode="EDIT")
    for bone in rig.data.edit_bones:
        if bone.name.startswith(leg_prefix):
            bone.head.z=raised(bone.head.z);bone.tail.z=raised(bone.tail.z)
    bpy.ops.object.mode_set(mode="OBJECT")


def raise_shoulder_line(rig,body):
    """Lengthen the torso/arms into the high padded shoulder line of the concept."""
    arm_prefix=("clavicle.","upper_arm.","forearm.","hand.","fingers.","thumb.","mantle.")
    def delta(z,arm=0):
        torso=.08*max(0,min((z-1.18)/.27,(1.68-z)/.23,1))
        sleeve=.08*max(0,min((z-.92)/.53,1)) if z<1.45 else torso
        return torso*(1-arm)+sleeve*arm
    def warp(obj,arm=0):
        matrix=obj.matrix_world.copy();inverse=matrix.inverted()
        for vertex in obj.data.vertices:
            point=matrix@vertex.co;point.z+=delta(point.z,arm);vertex.co=inverse@point
    for obj,bone in PIECES:
        if bone=="head" or obj.name.startswith("ChestDevice"):continue
        warp(obj,1 if bone.startswith(arm_prefix) else 0)
    groups={g.index for g in body.vertex_groups if g.name.startswith(arm_prefix)}
    for vertex in body.data.vertices:
        arm=sum(g.weight for g in vertex.groups if g.group in groups)
        vertex.co.z+=delta(vertex.co.z,min(1,arm))
    for obj in rig.children:
        if obj.type!="MESH" or obj==body:continue
        if obj.name=="ShoulderCape":
            ids={g.index for g in obj.vertex_groups if g.name.startswith("mantle.")}
            for vertex in obj.data.vertices:
                arm=sum(g.weight for g in vertex.groups if g.group in ids)
                vertex.co.z+=delta(vertex.co.z,min(1,arm))
        else:warp(obj)
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True);bpy.context.view_layer.objects.active=rig
    bpy.ops.object.mode_set(mode="EDIT")
    for bone in rig.data.edit_bones:
        arm=1 if bone.name.startswith(arm_prefix) else 0
        bone.head.z+=delta(bone.head.z,arm);bone.tail.z+=delta(bone.tail.z,arm)
    bpy.ops.object.mode_set(mode="OBJECT")


def inset_under_suit(body):
    """Keep the continuous skin under the thicker woven garments through flexion."""
    for v in body.data.vertices:
        x,y,z=v.co
        if 1.19<z<1.44:
            if abs(x)>.18:
                centre=.215+(.270-.215)*(1.425-z)/.275
                centre=math.copysign(centre,x)
                v.co.x=centre+(x-centre)*.73;v.co.y*=.73
            else:
                v.co.x*=.90;v.co.y*=.80
        if .20<z<.405 and abs(x)>.04:
            centre=math.copysign(.115,x);v.co.x=centre+(x-centre)*.75;v.co.y*=.75


def blend_garment_weights():
    for obj,bone in PIECES:
        if not obj.name.startswith(("Tunic","Sleeve.","Trousers.","CoatSide.")):continue
        if obj.name.startswith("Tunic"):
            anchors=[("hips",1.08),("spine",1.21),("chest",1.40)]
        elif obj.name.startswith("Sleeve."):
            suffix=bone[-1:];anchors=[("upper_arm."+suffix,1.37),("forearm."+suffix,1.12)]
        elif obj.name.startswith("CoatSide."):
            suffix=bone[-1:];anchors=[("hips",1.08),("thigh."+suffix,.84)]
        else:
            suffix=bone[-1:];anchors=[("hips",1.02),("thigh."+suffix,.80),("shin."+suffix,.51)]
        groups=[obj.vertex_groups.new(name=n) for n,_ in anchors]
        for v in obj.data.vertices:
            z=(obj.matrix_world@v.co).z
            weights=[max(0,1-abs(z-pos)/.23)**2 for _,pos in anchors]
            if sum(weights)<.0001:weights[0 if z>anchors[0][1] else -1]=1
            total=sum(weights)
            for group,w in zip(groups,weights):
                if w:group.add([v.index],w/total,"REPLACE")


def build_extras(rig):
    parts=[]
    for side in (-1,1):
        parts.append(tube("Exhaust","chest","flame",(side*.104,-.224,1.105),(side*.104,-.224,.91),.029,0,12))
    join_extra(parts,"JetFlame","chest",rig)
    parts=[box("ScannerBody","tool","armor",(.049,.068,.118),(-.200,.006,.946),.011),
           box("ScannerGrip","tool","dark",(.041,.060,.061),(-.200,.040,1.011),.008),
           box("ScannerOrange","tool","accent",(.054,.016,.049),(-.200,.046,.959),.005),
           box("ScannerCyan","tool","light",(.005,.034,.009),(-.228,.010,.973),.002)]
    join_extra(parts,"Multitool","tool",rig)


def build_refinements():
    """Layered tailoring, stitched panel rims and hardware visible in the concept."""
    for side,s in ((-1,"R"),(1,"L")):
        # The front facings are soft padded rolls along the armhole. A curved
        # ribbon gives the sewn border thickness and a turned-under inner edge.
        controls=[(.110,.105,1.424,.041),(.157,.119,1.377,.044),
                  (.166,.130,1.326,.037),(.163,.144,1.274,.031),
                  (.144,.153,1.238,.025),(.103,.153,1.227,.014)]
        path=[]
        for k in range(len(controls)-1):
            a=np.array(controls[max(k-1,0)]);b=np.array(controls[k])
            c=np.array(controls[k+1]);d=np.array(controls[min(k+2,len(controls)-1)])
            for step in range(8):
                t=step/8
                path.append(.5*(2*b+(-a+c)*t+(2*a-5*b+4*c-d)*t*t+(-a+3*b-3*c+d)*t*t*t))
        path.append(np.array(controls[-1]))
        verts=[];faces=[];uv=[];edges=[[],[]]
        for j,p in enumerate(path):
            tangent=Vector((path[min(j+1,len(path)-1)][0]-path[max(j-1,0)][0],0,
                            path[min(j+1,len(path)-1)][2]-path[max(j-1,0)][2])).normalized()
            across=Vector((-tangent.z,0,tangent.x))
            for i in range(9):
                u=i/8;offset=across*((u-.5)*p[3])
                x=p[0]+offset.x;z=p[2]+offset.z
                rx=float(np.interp(z,[1.16,1.23,1.30,1.37,1.445],[.155,.178,.183,.186,.159]))
                ry=float(np.interp(z,[1.16,1.23,1.30,1.37,1.445],[.112,.125,.121,.106,.082]))
                y=ry*math.sqrt(max(.02,1-(x/rx)**2))+.006+.006*math.sin(math.pi*u)+.0015*math.sin(j*.91+u*4)
                verts.append((side*x,y,z));uv.append((u,j/(len(path)-1)))
                if i in (1,7):edges[(i-1)//6].append((side*x,y+.0005,z))
                if i and j:
                    n=j*9+i;faces.append((n,n-1,n-10,n-9))
        poly_mesh("TunicLapel."+s,"chest","coat",verts,faces,uv)
        for edge in edges:
            curve_tube("TunicLapelSeam."+s,"chest","armor",edge,.0010,6)
        # Open side tails leave the dark inner thigh and split centre visible.
        verts=[];faces=[];uv=[]
        for j in range(13):
            v=j/12
            for i in range(13):
                u=i/12;t=-.20+u*2.8
                x=side*(.112+(.083+.014*v)*math.cos(t))
                y=.112*math.sin(t)
                z=1.09-v*(.31+.07*math.sin(u*math.pi))
                x+=side*.006*math.sin(v*9+u*11)*v
                verts.append((x,y,z));uv.append((u,1-v))
                if i and j:
                    a=j*13+i;faces.append((a,a-1,a-14,a-13))
        poly_mesh("CoatSide."+s,"thigh."+s,"coat",verts,faces,uv)
        # Continuous gathered fabric between the sleeve and the wrist shell.
        loft("ElbowFold."+s,"forearm."+s,"fabric",[(side*.265,-.016,1.202,.054,.054),
             (side*.270,-.016,1.174,.054,.052),(side*.274,-.015,1.141,.050,.051),
             (side*.278,-.014,1.105,.049,.050)],32,.12)
        # The upper wrist rim is ceramic with a dark inset; fingers carry orange armour.
        for i,y in enumerate((-.020,0,.020,.039)):
            box("FingerDistalPlate."+s,"fingers."+s,"accent",(.010,.013,.015),
                mirror((.300,y+.015,.803-abs(i-1)*.005),side),.003,rot=(0,side*.28,0))
    shield("TunicOrangePatch","spine","accent",[(.025,1.265),(.084,1.239),(.092,1.193),
           (.063,1.177),(.014,1.195)],.132,.004)
    shield("TunicOrangePatchInset","spine","cape_plain",[(.032,1.250),(.072,1.231),(.078,1.201),
           (.061,1.189),(.027,1.203)],.137,.002)
    # The scanner hangs from a short belt tab, rather than floating below the high waist.
    strap("HolsterSuspender","hips","leather",(-.177,.020,1.105),(-.194,.025,.967),.028,.015)


def edge_weathering():
    """Irregular millimetre chips along real plate boundaries; finer wear stays baked."""
    import zlib
    for obj,bone in list(PIECES):
        if not any(token in obj.name for token in ("Ceramic","BracerFacePlate","ShinGuard","HandPlate","Brow")):continue
        mesh=obj.data
        if len(mesh.polygons)>1000:continue
        rng=np.random.default_rng(zlib.crc32(obj.name.encode("utf-8")))
        edge_faces={}
        for face in mesh.polygons:
            for edge in face.edge_keys:edge_faces.setdefault(tuple(sorted(edge)),[]).append(face)
        verts=[];faces=[]
        for edge,adjacent in edge_faces.items():
            if len(adjacent)==2 and adjacent[0].normal.dot(adjacent[1].normal)>.8:continue
            a=mesh.vertices[edge[0]].co;b=mesh.vertices[edge[1]].co
            if (b-a).length<.008:continue
            for _ in range(max(1,int((b-a).length/.018))):
                f=adjacent[0];centre=(a+b)*.5
                toward=(f.center-centre).normalized()
                start=a.lerp(b,float(rng.uniform(.08,.92)))
                tangent=(b-a).normalized();length=float(rng.uniform(.001,.004));width=float(rng.uniform(.0006,.0017))
                normal=f.normal*.00025
                points=[start-tangent*length+normal,start+tangent*length*.7+normal,
                        start+toward*width+tangent*length*.2+normal]
                k=len(verts);verts.extend(obj.matrix_world@p for p in points);faces.append((k,k+1,k+2))
        if faces:poly_mesh("EdgeChips",bone,"leather",verts,faces)


def join_extra(parts,name,bone,rig):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in parts:
        PIECES.remove((obj,bone));obj.select_set(True)
    bpy.context.view_layer.objects.active=parts[0]
    bpy.ops.object.join(); obj=bpy.context.object;obj.name=name
    rigid_skin(obj,bone,rig)
    obj.select_set(False)


def rigid_skin(obj, bone, rig):
    group = obj.vertex_groups.new(name=bone)
    group.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")
    obj.parent = rig
    mod = obj.modifiers.new("Armature", "ARMATURE")
    mod.object = rig


def join_armor(body, rig):
    bpy.ops.object.select_all(action="DESELECT")
    for obj, bone in PIECES:
        if not len(obj.vertex_groups):
            group = obj.vertex_groups.new(name=bone)
            group.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")
        obj.select_set(True)
    body.select_set(True)
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.join()
    merged = bpy.context.active_object
    merged.name = "ExplorerMesh"
    merged.data.name = "ExplorerMesh"
    return merged


def axis_in_bone(rig, bone_name, world_axis):
    rest = rig.data.bones[bone_name].matrix_local.to_3x3()
    return (rest.inverted() @ Vector(world_axis)).normalized()


def rot(rig, bone_name, pitch=0.0, roll=0.0, yaw=0.0):
    """Rotation of a bone around the world axes at rest: pitch about X (positive swings a hanging limb forward),
    roll about Y (positive tilts towards +X), yaw about Z. Degrees."""
    q = Quaternion()
    for axis, angle in (((0, 0, 1), yaw), ((0, 1, 0), -roll), ((1, 0, 0), pitch)):
        if angle:
            q = q @ Quaternion(axis_in_bone(rig, bone_name, axis), math.radians(angle))
    return q


def new_action(rig, name):
    action = bpy.data.actions.new(name)
    action.use_fake_user = True
    rig.animation_data.action = action
    for pb in rig.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = Quaternion()
        pb.location = Vector()
    return action


# Relaxed hands: fingers and thumbs slightly curled towards the palm (palms face the body).
HANDS = {"fingers.L": (8, -25, 0), "fingers.R": (8, 25, 0), "thumb.L": (0, -15, 0), "thumb.R": (0, 15, 0),
         "hand.L": (4, -3, 0), "hand.R": (4, 3, 0)}


def key(rig, frame, poses, hips_offset=None):
    """poses: bone -> (pitch, roll, yaw). Every bone is keyed on every key frame so actions are self-contained."""
    full = dict(HANDS)
    full.update(poses)
    for pb in rig.pose.bones:
        p = full.get(pb.name, (0.0, 0.0, 0.0))
        pb.rotation_quaternion = rot(rig, pb.name, *p)
        pb.keyframe_insert("rotation_quaternion", frame=frame)
        if pb.name == "hips":
            offset = Vector(hips_offset or (0, 0, 0))
            pb.location = rig.data.bones["hips"].matrix_local.to_3x3().inverted() @ offset
        else:
            pb.location = Vector()
        pb.keyframe_insert("location", frame=frame)


def cycle(rig, name, length, frames):
    """frames: list of (t in 0..1, poses, hips_offset); the first pose is repeated at the end for a seamless loop."""
    new_action(rig, name)
    for t, poses, hips in frames:
        key(rig, 1 + round(t * length), poses, hips)
    key(rig, 1 + length, frames[0][1], frames[0][2])


def gait(stride, knee, arm, elbow, lean, bob, drop, sway):
    """A full gait cycle in eight keys, left heel contact first."""
    def pose(lt, ls, rt, rs, la, ra, twist, hip_roll):
        return {
            "hips": (0, hip_roll, -twist * 0.6),
            "spine": (lean * 0.4, -hip_roll * 0.5, twist * 0.4),
            "chest": (lean * 0.4, -hip_roll * 0.3, twist),
            "neck": (-lean * 0.3, 0, -twist * 0.6),
            "head": (-lean * 0.5, 0, -twist * 0.6),
            "clavicle.L": (la * 0.12, 0, 0), "clavicle.R": (ra * 0.12, 0, 0),
            "thigh.L": (lt, -hip_roll, 0), "shin.L": (ls, 0, 0), "foot.L": (-lt * 0.3 - ls * 0.4, 0, 0),
            "toe.L": (min(0, ls * 0.3), 0, 0),
            "thigh.R": (rt, -hip_roll, 0), "shin.R": (rs, 0, 0), "foot.R": (-rt * 0.3 - rs * 0.4, 0, 0),
            "toe.R": (min(0, rs * 0.3), 0, 0),
            "upper_arm.L": (la, 7, 0), "forearm.L": (elbow + max(la, 0) * 0.7, 0, 0),
            "upper_arm.R": (ra, -7, 0), "forearm.R": (elbow + max(ra, 0) * 0.7, 0, 0),
        }

    return [
        (0.0, pose(stride, -5, -stride, -knee * 0.35, -arm, arm, 7, 0), (0, 0, -drop)),
        (0.125, pose(stride * 0.5, -knee * 0.25, -stride * 0.6, -knee, -arm * 0.5, arm * 0.5, 3, sway), (sway * 0.004, 0, 0)),
        (0.25, pose(0, -8, stride * 0.2, -knee * 0.9, 0, 0, 0, sway), (sway * 0.006, 0, bob)),
        (0.375, pose(-stride * 0.5, -5, stride * 0.8, -knee * 0.5, arm * 0.5, -arm * 0.5, -3, sway * 0.5), (0, 0, 0)),
        (0.5, pose(-stride, -knee * 0.35, stride, -5, arm, -arm, -7, 0), (0, 0, -drop)),
        (0.625, pose(-stride * 0.6, -knee, stride * 0.5, -knee * 0.25, arm * 0.5, -arm * 0.5, -3, -sway), (-sway * 0.004, 0, 0)),
        (0.75, pose(stride * 0.2, -knee * 0.9, 0, -8, 0, 0, 0, -sway), (-sway * 0.006, 0, bob)),
        (0.875, pose(stride * 0.8, -knee * 0.5, -stride * 0.5, -5, -arm * 0.5, arm * 0.5, 3, -sway * 0.5), (0, 0, 0)),
    ]


def build_animations(rig):
    rig.animation_data_create()

    def idle(breath, look, shift):
        return {
            "hips": (0, shift, 0), "spine": (breath * 0.4, -shift * 0.6, 0), "chest": (-breath, -shift * 0.3, look * 0.15),
            "neck": (breath * 0.3, 0, look * 0.4), "head": (breath * 0.4, look * 0.2, look * 0.6),
            "clavicle.L": (0, breath * 0.6, 0), "clavicle.R": (0, -breath * 0.6, 0),
            "upper_arm.L": (3 + breath, 8 + breath * 0.5, 0), "upper_arm.R": (3 + breath, -8 - breath * 0.5, 0),
            "forearm.L": (5, 0, 0), "forearm.R": (5, 0, 0),
            "thigh.L": (3, -shift, 0), "thigh.R": (-2, -shift, 0), "shin.L": (-5, 0, 0), "foot.L": (2, 0, 0),
        }

    cycle(rig, "Idle", 120, [(0.0, idle(0, 0, 0), (0, 0, 0)), (0.25, idle(2.5, 10, 1.5), (0.008, 0, 0.005)),
                             (0.5, idle(0, 4, 2), (0.012, 0, 0)), (0.75, idle(2.5, -8, 0.8), (0.005, 0, 0.005))])
    cycle(rig, "Walk", 34, gait(stride=27, knee=55, arm=20, elbow=16, lean=4, bob=0.02, drop=0.025, sway=2))
    cycle(rig, "Run", 22, gait(stride=42, knee=100, arm=40, elbow=70, lean=13, bob=0.05, drop=0.06, sway=2))
    cycle(rig, "Sprint", 18, gait(stride=55, knee=115, arm=55, elbow=85, lean=22, bob=0.06, drop=0.07, sway=1.5))

    # Jump: anticipation crouch, push off, tuck (held at the end).
    new_action(rig, "Jump")
    crouch = {"thigh.L": (45, 0, 0), "thigh.R": (45, 0, 0), "shin.L": (-80, 0, 0), "shin.R": (-80, 0, 0),
              "foot.L": (35, 0, 0), "foot.R": (35, 0, 0), "spine": (14, 0, 0), "chest": (10, 0, 0), "head": (-12, 0, 0),
              "upper_arm.L": (-30, 12, 0), "upper_arm.R": (-30, -12, 0), "forearm.L": (35, 0, 0), "forearm.R": (35, 0, 0)}
    push = {"thigh.L": (12, 0, 0), "thigh.R": (-4, 0, 0), "shin.L": (-28, 0, 0), "shin.R": (-12, 0, 0),
            "foot.L": (-22, 0, 0), "foot.R": (-35, 0, 0), "toe.R": (-10, 0, 0), "spine": (-4, 0, 0),
            "upper_arm.L": (70, 22, 0), "upper_arm.R": (70, -22, 0), "forearm.L": (40, 0, 0), "forearm.R": (40, 0, 0)}
    tuck = {"thigh.L": (40, 0, 0), "thigh.R": (25, 0, 0), "shin.L": (-60, 0, 0), "shin.R": (-50, 0, 0),
            "foot.L": (10, 0, 0), "foot.R": (10, 0, 0), "spine": (5, 0, 0),
            "upper_arm.L": (35, 28, 0), "upper_arm.R": (35, -28, 0), "forearm.L": (45, 0, 0), "forearm.R": (45, 0, 0)}
    key(rig, 1, crouch, (0, 0, -0.2))
    key(rig, 6, push, (0, 0, 0.03))
    key(rig, 16, tuck, (0, 0, 0.05))

    def fall(f):
        return {"thigh.L": (25 + f, 4, 0), "thigh.R": (10 - f, -4, 0), "shin.L": (-45, 0, 0), "shin.R": (-30 - f, 0, 0),
                "foot.L": (12, 0, 0), "foot.R": (12, 0, 0), "spine": (-5, 0, 0), "head": (8, 0, 0),
                "clavicle.L": (0, 6, 0), "clavicle.R": (0, -6, 0),
                "upper_arm.L": (20 + f, 55 + f, 0), "upper_arm.R": (20 - f, -55 + f, 0),
                "forearm.L": (30, 0, 0), "forearm.R": (30, 0, 0)}
    cycle(rig, "Fall", 40, [(0.0, fall(0), (0, 0, 0)), (0.5, fall(7), (0, 0, 0.01))])

    # Jetpack flight: leaning into the thrust, legs trailing, arms back.
    def fly(f):
        return {"hips": (8, 0, 0), "spine": (10, 0, 0), "chest": (6, 0, 0), "neck": (-8, 0, 0), "head": (-14, 0, 0),
                "thigh.L": (-6 + f, 3, 0), "thigh.R": (-12 - f, -3, 0), "shin.L": (-25, 0, 0), "shin.R": (-15, 0, 0),
                "foot.L": (-35, 0, 0), "foot.R": (-35, 0, 0), "toe.L": (-10, 0, 0), "toe.R": (-10, 0, 0),
                "upper_arm.L": (-18 + f, 20, 0), "upper_arm.R": (-18 - f, -20, 0), "forearm.L": (20, 0, 0), "forearm.R": (20, 0, 0)}
    cycle(rig, "Fly", 60, [(0.0, fly(0), (0, 0, 0)), (0.5, fly(5), (0, 0, 0.02))])

    rig.animation_data.action = bpy.data.actions["Idle"]


ATLAS_LAYOUT = {
    "hard": ["armor", "accent", "leather", "dark", "metal", "rubber", "fabric"],
    "cloth": ["coat", "cape", "cape_plain", "tabard"],
}
HARD_RECTS={"armor":(0,0,512),"accent":(512,0,256),"leather":(768,0,256),
            "dark":(512,256,256),"metal":(768,256,256),"rubber":(0,512,512),"fabric":(512,512,512)}


def atlas_rect(kind,key,index):
    return HARD_RECTS[key] if kind=="hard" else ((index%2)*512,(index//2)*512,512)


def noise_field(rng,size,cells):
    grid=rng.random((cells+1,cells+1))
    x=np.linspace(0,cells,size,endpoint=False);ix=x.astype(int);t=x-ix;t=t*t*(3-2*t)
    a=grid[:,ix]*(1-t)+grid[:,ix+1]*t
    return a[ix,:]*(1-t[:,None])+a[ix+1,:]*t[:,None]


def atlas_source(kind):
    """Paint deterministic wear/glyph masks; Cycles bakes the final BSDF and bump."""
    size=1024
    color=np.ones((size,size,4),np.float32)
    orm=np.ones_like(color);height=np.ones_like(color)*.5;alpha=np.ones((size,size),np.float32)
    rng=np.random.default_rng(72491 if kind=="hard" else 3371)
    for index,key in enumerate(ATLAS_LAYOUT[kind]):
        px,py,cell=atlas_rect(kind,key,index);sl=np.s_[py:py+cell,px:px+cell]
        y,x=np.mgrid[0:cell,0:cell].astype(np.float32)/(cell-1)
        bsdf=MATS[key].node_tree.nodes.get("Principled BSDF")
        base=np.array(bsdf.inputs["Base Color"].default_value[:3])
        broad=noise_field(rng,cell,7);fine=noise_field(rng,cell,48);grain=rng.random((cell,cell))
        dirt=np.clip((broad-.40)*1.3,0,.40)
        if kind=="hard":dirt*=.40
        value=1-dirt+.15*(fine-.5)+.22*(grain-.5)
        tile=base[None,None,:]*value[:,:,None]
        bump=.48+.03*(fine-.5)+.060*(grain-.5)
        rough=np.full((cell,cell),bsdf.inputs["Roughness"].default_value)+dirt*.2+.05*(fine-.5)
        metal=np.full((cell,cell),bsdf.inputs["Metallic"].default_value)
        if kind=="cloth" or key=="fabric":
            # Interleaved warp/weft yarns, sampled above the pixel Nyquist limit.
            # The previous near-one-pixel sine aliased into broad stripes.
            warp=(np.cos(x*cell*math.tau/4.3)+1)*.5
            weft=(np.cos(y*cell*math.tau/4.1)+1)*.5
            basket=(np.floor(x*cell/4.3)+np.floor(y*cell/4.1))%2
            weave=warp*basket+weft*(1-basket)
            bump+=.075*weave
            tile*= (.91+.07*weave[:,:,None])
            patina=noise_field(rng,cell,18)*.55+fine*.45
            if key in ("cape","cape_plain","tabard"):
                faded=.04+.09*patina
                dust=np.array(srgb("9C5140"))
                tile=tile*.90*(1-faded[:,:,None])+dust*faded[:,:,None]
                broken=(grain>.88)&(patina>.48)
                tile[broken]=tile[broken]*.85+np.array(srgb("9C7A64"))*.15
            elif key=="coat":
                stained=np.clip((.60-patina)*.55,0,.16)
                grime=np.array(srgb("665844"))
                tile=tile*(1-stained[:,:,None])+grime*stained[:,:,None]
            speckles=(grain>.94)&(fine>.47)
            tile[speckles]*=.52
            # Fine seam stitches and two sewn border lines.
            edge=np.minimum.reduce([x,1-x,y,1-y])
            seam=(abs(edge-.025)<.003)|(abs(edge-.038)<.002)
            stitches=seam & (np.sin((x+y)*cell*.9)>.1)
            tile[stitches]*=.65;bump[stitches]+=.025
            if key in ("cape","tabard"):
                if key=="cape":
                    surface=cape_surface(x,1-y);sx=surface[:,:,0];sz=surface[:,:,2]
                    dist=np.sqrt(((sx+.235)/.069)**2+((sz-1.407)/.064)**2)
                    glyph=((abs(dist-1)<.13)|((abs(sx+.136)<.009)&(sz>1.30)&(sz<1.49)))&(x<.40)
                    glyph|=((abs(y-.94)<.004)&(x<.42))|(abs(y-.066)<.0025)|(abs(y-.079)<.0025)
                else:
                    dist=np.sqrt(((x-.70)*.72)**2+((y-.32)*1.25)**2)
                    glyph=(abs(dist-.26)<.023)|(abs(x-.16)<.025)|(abs(y-.84+.28*x)<.016)
                pigment=np.array(srgb("D2B6A0"))
                wear=np.where((fine<.33)|(grain>.87),.12,1.0)
                fade=np.clip(.50+.5*fine-.25*grain,0,1)*glyph*wear
                tile=tile*(1-fade[:,:,None])+pigment*fade[:,:,None]
                # Fraying is alpha-tested; no geometry strands consume the triangle budget.
                threshold=.009+.011*noise_field(rng,cell,96)+.004*(np.sin(x*387)>0)
                mask=(y>threshold)&(x>threshold*.5)&(x<1-threshold*.5)
                mask &= ~((y<.025)&(grain>.70)&(np.sin(x*897)>.20))
                alpha[sl]=mask.astype(np.float32)
                tile[y<.028]*=1.25
                fringe=((x<.021)|(x>.980)|(y<.030))&mask
                exposed=np.clip(.35+.45*grain,0,1)*fringe
                thread=np.array(srgb("C5AD91"))
                tile=tile*(1-exposed[:,:,None])+thread*exposed[:,:,None]
        else:
            # Recessed panel seams, dust caught at joints, edge chips and fine abrasions.
            edge=np.minimum.reduce([x,1-x,y,1-y])
            seam=abs(edge-.038)<.003
            tile[seam]*=.36;bump[seam]-=.12
            chips=(edge<.026)&(fine>.53)&(grain>.40)
            tile[chips]=np.array(srgb("877C6A"))*.7;bump[chips]-=.06
            for _ in range(32):
                sx,sy=rng.uniform(.03,.97,2);length=rng.uniform(.008,.09);angle=rng.uniform(-1,1)
                scratch=(abs(y-sy-angle*(x-sx))<.003)&(x>sx)&(x<sx+length)
                tile[scratch]=tile[scratch]*.5+np.array(srgb("C0B4A2"))*.35
                bump[scratch]-=.035
            if key in ("armor","accent"):
                stains=(broad>.68)&(fine>.38)
                tile[stains]=tile[stains]*.80+np.array(srgb("9E5F31"))*.20
            if key=="rubber":
                tread=(np.sin(x*85+np.abs(y-.5)*16)>.60)
                bump[tread]-=.13;tile[tread]*=.65
        color[sl][:,:,:3]=np.clip(tile,0,1)
        orm[sl][:,:,0]=1;orm[sl][:,:,1]=np.clip(rough,0,1);orm[sl][:,:,2]=metal
        height[sl][:,:,:3]=bump[:,:,None]
    return color,orm,height,alpha


def image_from_array(name,pixels,noncolor=False):
    h,w,_=pixels.shape
    image=bpy.data.images.new(name,width=w,height=h,alpha=True,float_buffer=True)
    if noncolor:image.colorspace_settings.name="Non-Color"
    image.pixels.foreach_set(np.ascontiguousarray(pixels,dtype=np.float32).ravel())
    return image


def bake_atlas(kind):
    color,orm,height,alpha=atlas_source(kind)
    sources=[image_from_array(kind+"SourceColor",color),image_from_array(kind+"SourceORM",orm,True),
             image_from_array(kind+"SourceHeight",height,True)]
    # Flat low-poly receiver with UVs. Microstructure is evaluated by a high-detail shader,
    # then baked to a tangent-space normal map on CPU; the shader itself is not exported.
    bpy.ops.mesh.primitive_plane_add(size=2,location=(0,0,-10))
    plane=bpy.context.object;plane.name="AtlasBakeReceiver"
    mat=bpy.data.materials.new("AtlasBakeShader");mat.use_nodes=True;plane.data.materials.append(mat)
    nodes=mat.node_tree.nodes;links=mat.node_tree.links;nodes.clear()
    output=nodes.new("ShaderNodeOutputMaterial");emission=nodes.new("ShaderNodeEmission")
    bsdf=nodes.new("ShaderNodeBsdfPrincipled");bump=nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value=.7;bump.inputs["Distance"].default_value=.009 if kind=="cloth" else .004
    texture=nodes.new("ShaderNodeTexImage");target=nodes.new("ShaderNodeTexImage")
    links.new(texture.outputs["Color"],emission.inputs["Color"])
    scene=bpy.context.scene;scene.render.engine="CYCLES";scene.cycles.device="CPU"
    scene.cycles.samples=8;scene.cycles.seed=417;scene.render.bake.margin=0
    results=[]
    for index,label in enumerate(("BaseColor","ORM","Normal")):
        image=bpy.data.images.new("Wanderer_"+kind+"_"+label,width=1024,height=1024,alpha=True)
        if index:image.colorspace_settings.name="Non-Color"
        texture.image=sources[index];target.image=image;nodes.active=target;target.select=True
        if index==2:
            links.new(texture.outputs["Color"],bump.inputs["Height"])
            links.new(bump.outputs["Normal"],bsdf.inputs["Normal"])
            links.new(bsdf.outputs["BSDF"],output.inputs["Surface"])
            bpy.ops.object.bake(type="NORMAL")
        else:
            links.new(emission.outputs["Emission"],output.inputs["Surface"])
            bpy.ops.object.bake(type="EMIT")
        if index==0:
            pixels=np.empty(1024*1024*4,np.float32);image.pixels.foreach_get(pixels)
            pixels=pixels.reshape(1024,1024,4);pixels[:,:,3]=alpha;image.pixels.foreach_set(pixels.ravel())
        image.pack();results.append(image)
    bpy.data.objects.remove(plane,do_unlink=True);bpy.data.materials.remove(mat)
    for image in sources:bpy.data.images.remove(image)
    return results


def surface_wear_tints(rig):
    """Dirt collects in actual cloth creases, not in repeated atlas spots alone."""
    cloth={MATS[k].name for k in ("coat","cape","cape_plain","tabard")}
    for obj in rig.children:
        if obj.type!="MESH":continue
        mesh=obj.data;n=len(mesh.vertices)
        points=np.empty(n*3,np.float32);normals=np.empty_like(points)
        mesh.vertices.foreach_get("co",points);mesh.vertices.foreach_get("normal",normals)
        points=points.reshape(-1,3);normals=normals.reshape(-1,3)
        edge=np.empty(len(mesh.edges)*2,np.int32);mesh.edges.foreach_get("vertices",edge);edge=edge.reshape(-1,2)
        total=np.zeros_like(points);count=np.zeros(n,np.float32)
        for a,b in ((0,1),(1,0)):
            np.add.at(total,edge[:,a],points[edge[:,b]]);np.add.at(count,edge[:,a],1)
        bend=np.sum((total/np.maximum(1,count[:,None])-points)*normals,axis=1)
        trapped=np.clip((bend-.00025)/.0035,0,1)
        colors=np.ones((len(mesh.loops),4),np.float32)
        for face in mesh.polygons:
            if mesh.materials[face.material_index].name not in cloth:continue
            for loop_index in face.loop_indices:
                vertex=mesh.loops[loop_index].vertex_index
                d=float(trapped[vertex])
                colors[loop_index,:3]=(1-.22*d,1-.29*d,1-.36*d)
        attr=mesh.color_attributes.new(name="WearTint",type="FLOAT_COLOR",domain="CORNER")
        attr.data.foreach_set("color",colors.ravel())
        mesh.color_attributes.active_color=attr


def prepare_textures(rig,bake):
    if not bake:return
    # Preserve explicit cloth parameterisations; primitives carry their native UVs.
    # The generated under-suit has no UV map, so use a deterministic cylindrical projection.
    lookup={MATS[key].name:(kind,key,i) for kind,keys in ATLAS_LAYOUT.items() for i,key in enumerate(keys)}
    for obj in rig.children:
        if obj.type!="MESH":continue
        mesh=obj.data
        layer=mesh.uv_layers[0] if len(mesh.uv_layers) else mesh.uv_layers.new(name="UVMap")
        layer.name="UVMap"
        mesh.uv_layers.active_index=0
        layer.active_render=True
        for polygon in mesh.polygons:
            mat=mesh.materials[polygon.material_index]
            if mat.name not in lookup:continue
            kind,key,index=lookup[mat.name];px,py,cell=atlas_rect(kind,key,index)
            for loop_index in polygon.loop_indices:
                loop=mesh.loops[loop_index];uv=layer.data[loop_index].uv.copy()
                if mat==MATS["fabric"]:
                    co=mesh.vertices[loop.vertex_index].co
                    uv=Vector((.5+math.atan2(co.y,co.x)/math.tau,co.z/1.85))
                # Inset four pixels avoids filtering into adjacent material tiles.
                layer.data[loop_index].uv=((px+4+uv.x*(cell-8))/1024,
                                           (py+4+uv.y*(cell-8))/1024)
    for kind,keys in ATLAS_LAYOUT.items():
        base,orm,normal=bake_atlas(kind)
        for key in keys:
            mat=MATS[key];nodes=mat.node_tree.nodes;links=mat.node_tree.links
            bsdf=nodes.get("Principled BSDF")
            color=nodes.new("ShaderNodeTexImage");color.image=base
            packed=nodes.new("ShaderNodeTexImage");packed.image=orm
            separate=nodes.new("ShaderNodeSeparateColor");separate.mode="RGB"
            norm=nodes.new("ShaderNodeTexImage");norm.image=normal
            normal_map=nodes.new("ShaderNodeNormalMap");normal_map.inputs["Strength"].default_value=.65
            uv_node=nodes.new("ShaderNodeUVMap");uv_node.uv_map="UVMap"
            for tex in (color,packed,norm):links.new(uv_node.outputs["UV"],tex.inputs["Vector"])
            if kind=="cloth":
                # Repeat only the woven micro-normal. Large printed symbols and
                # frayed alpha keep their original layout in the colour atlas.
                mapping=nodes.new("ShaderNodeMapping");mapping.vector_type="POINT"
                mapping.inputs["Scale"].default_value=(3,3,1)
                links.new(uv_node.outputs["UV"],mapping.inputs["Vector"])
                links.new(mapping.outputs["Vector"],norm.inputs["Vector"])
                normal_map.inputs["Strength"].default_value=.40
            vertex=nodes.new("ShaderNodeVertexColor");vertex.layer_name="WearTint"
            multiply=nodes.new("ShaderNodeMix");multiply.data_type="RGBA";multiply.blend_type="MULTIPLY"
            multiply.inputs[0].default_value=1
            links.new(color.outputs["Color"],multiply.inputs[6])
            links.new(vertex.outputs["Color"],multiply.inputs[7])
            links.new(multiply.outputs[2],bsdf.inputs["Base Color"])
            links.new(packed.outputs["Color"],separate.inputs["Color"])
            links.new(separate.outputs["Green"],bsdf.inputs["Roughness"])
            links.new(separate.outputs["Blue"],bsdf.inputs["Metallic"])
            links.new(norm.outputs["Color"],normal_map.inputs["Color"])
            links.new(normal_map.outputs["Normal"],bsdf.inputs["Normal"])
            if key in ("cape","tabard"):
                links.new(color.outputs["Alpha"],bsdf.inputs["Alpha"])
                mat.surface_render_method="DITHERED"
                mat.use_backface_culling=False


def export(rig,path):
    import json
    import struct
    os.makedirs(os.path.dirname(os.path.abspath(path)),exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True)
    for child in rig.children:child.select_set(True)
    bpy.ops.export_scene.gltf(filepath=path,export_format="GLB",use_selection=True,export_apply=True,
                              export_animations=True,export_animation_mode="ACTIONS",export_force_sampling=True,
                              export_frame_step=1,export_def_bones=False,export_yup=True)
    # Blender 5's dithered material exports as BLEND. These are deliberately binary
    # frayed hems, so encode the correct glTF MASK contract without changing images.
    with open(path,"rb") as f:data=f.read()
    size=struct.unpack_from("<I",data,12)[0]
    document=json.loads(data[20:20+size])
    for mat in document.get("materials",[]):
        if mat.get("name","").startswith(("CapeGlyphs","TabardGlyphs")):
            mat["alphaMode"]="MASK";mat["alphaCutoff"]=.5;mat["doubleSided"]=True
    encoded=json.dumps(document,separators=(",",":"),ensure_ascii=True).encode("utf-8")
    encoded+=b" "*((-len(encoded))%4)
    tail=data[20+size:]
    with open(path,"wb") as f:
        f.write(struct.pack("<4sII",b"glTF",2,20+len(encoded)+len(tail)))
        f.write(struct.pack("<I4s",len(encoded),b"JSON"));f.write(encoded);f.write(tail)


def aim_bone(rig,name,start,end):
    """Set an absolute bone orientation, retaining its rest roll."""
    pb=rig.pose.bones[name]
    rest=rig.data.bones[name].matrix_local
    direction=(Vector(end)-Vector(start)).normalized()
    q=Vector(rest.to_3x3().col[1]).rotation_difference(direction)
    matrix=q.to_matrix().to_4x4() @ rest
    matrix.translation=Vector(start)
    pb.matrix=matrix
    bpy.context.view_layer.update()


def solve_limb(rig,upper,lower,end_name,target,hint,end_direction=None):
    a=rig.pose.bones[upper].head.copy(); target=Vector(target)
    length1=rig.data.bones[upper].length; length2=rig.data.bones[lower].length
    delta=target-a; distance=min(delta.length,length1+length2-.0001)
    direction=delta.normalized()
    bend=Vector(hint)-a; bend-=direction*bend.dot(direction);bend.normalize()
    along=(length1*length1-length2*length2+distance*distance)/(2*distance)
    elbow=a+along*direction+math.sqrt(max(0,length1*length1-along*along))*bend
    aim_bone(rig,upper,a,elbow)
    aim_bone(rig,lower,elbow,a+direction*distance)
    if end_direction:
        start=rig.pose.bones[end_name].head.copy()
        aim_bone(rig,end_name,start,start+Vector(end_direction))


def smooth(t):
    t=max(0,min(1,t));return t*t*(3-2*t)


def add_tool_animations(rig):
    """Bake exact hand/tool transforms; no constraints or parenting changes are exported."""
    idle=bpy.data.actions["Idle"]
    rig.animation_data.action=idle;bpy.context.scene.frame_set(1)
    initial={p.name:p.matrix_basis.copy() for p in rig.pose.bones}
    idle_wrist=rig.pose.bones["hand.R"].head.copy()
    idle_left=rig.pose.bones["hand.L"].head.copy()
    grip=rig.pose.bones["tool"].head.copy()+Vector((0,0,.039));ready=Vector((-.10,.34,1.27))
    # Capture the hand-relative grip once, while the scanner is still seated in its holster.
    solve_limb(rig,"upper_arm.R","forearm.R","hand.R",grip,(-.5,-.12,1.16),(0,0,-1))
    offset=rig.pose.bones["hand.R"].matrix.inverted() @ rig.pose.bones["tool"].matrix
    for name,length in (("Draw",28),("UseTool",54),("Holster",28)):
        action=new_action(rig,name)
        for f in range(length+1):
            t=f/length
            progress=(1-t) if name=="Holster" else t
            if name=="UseTool": progress=1
            for pb in rig.pose.bones: pb.matrix_basis=initial[pb.name].copy()
            if progress==0:
                for pb in rig.pose.bones:
                    pb.keyframe_insert("location",frame=f+1)
                    pb.keyframe_insert("rotation_quaternion",frame=f+1)
                continue
            phase=math.tau*t
            lift=smooth((progress-.32)/.68)
            reach=smooth(progress/.32)
            breath=.0025*math.sin(phase) if name=="UseTool" else .0015*math.sin(progress*math.pi)
            rig.pose.bones["chest"].rotation_quaternion=rot(rig,"chest",-2*lift+breath*60,0,-3*lift)
            rig.pose.bones["spine"].rotation_quaternion=rot(rig,"spine",2*lift,1.5*math.sin(progress*math.pi),0)
            bpy.context.view_layer.update()
            wrist=idle_wrist.lerp(grip,reach).lerp(ready,lift)
            wrist.z+=breath; wrist.y-=.004*math.sin(phase)*lift if name=="UseTool" else 0
            direction=Vector((0,lift,-(1-lift))).normalized()
            solve_limb(rig,"upper_arm.R","forearm.R","hand.R",wrist,(-.43,.08,1.18),direction)
            if lift>0:
                left=idle_left.lerp(Vector((-.035,.36,1.225+breath)),lift)
                solve_limb(rig,"upper_arm.L","forearm.L","hand.L",left,(.34,.15,1.14),(0,1,.15))
            if progress>=.32:
                rig.pose.bones["tool"].matrix=rig.pose.bones["hand.R"].matrix @ offset
            for s in ("L","R"):
                rig.pose.bones["fingers."+s].rotation_quaternion=rot(rig,"fingers."+s,8,(-1 if s=="L" else 1)*(25+28*reach),0)
            for pb in rig.pose.bones:
                pb.keyframe_insert("location",frame=f+1)
                pb.keyframe_insert("rotation_quaternion",frame=f+1)
        action.use_fake_user=True


def refine_motion(rig,names=None):
    """Dense analytic foot contacts and deterministic heavy-cloth secondary motion."""
    scene=bpy.context.scene
    for action in list(bpy.data.actions):
        if names is not None and action.name not in names:continue
        rig.animation_data.action=action
        first,last=map(int,action.frame_range)
        # Cache the authored samples before changing the action curves.
        samples=[]
        for f in range(first,last+1):
            scene.frame_set(f)
            samples.append({p.name:p.matrix_basis.copy() for p in rig.pose.bones})
        for index,f in enumerate(range(first,last+1)):
            for pb in rig.pose.bones:pb.matrix_basis=samples[index][pb.name]
            bpy.context.view_layer.update()
            t=index/(last-first);phase=t*math.tau
            speed={"Walk":1.7,"Run":4.5,"Sprint":7.5}.get(action.name,0)
            if action.name=="Idle":
                rig.pose.bones["hips"].location+=rig.data.bones["hips"].matrix_local.to_3x3().inverted()@Vector((.018,0,-.045))
                rig.pose.bones["spine"].rotation_quaternion @= rot(rig,"spine",0,-5,0)
                rig.pose.bones["chest"].rotation_quaternion @= rot(rig,"chest",0,-2,0)
                rig.pose.bones["head"].rotation_quaternion @= rot(rig,"head",0,0,8)
                rig.pose.bones["head"].location+=rig.data.bones["head"].matrix_local.to_3x3().inverted()@Vector((.010,0,0))
                bpy.context.view_layer.update()
                for s,y in (("L",-.11),("R",.11)):
                    solve_limb(rig,"thigh."+s,"shin."+s,"foot."+s,
                               (.23 if s=="L" else -.30,y,.095),((1 if s=="L" else -1)*.15,1,.6),
                               (.045 if s=="L" else -.070,.135,-.060))
                    rig.pose.bones["toe."+s].rotation_quaternion=Quaternion()
            if speed:
                # Lower the support pelvis enough for the authored stride to fit the
                # real leg length. Without this, IK clamps and the stance foot slides.
                hip=rig.pose.bones["hips"]
                hip.location+=rig.data.bones["hips"].matrix_local.to_3x3().inverted()@Vector((0,0,-.135))
                bpy.context.view_layer.update()
                period=(last-first)/FPS
                stance={"Walk":.48,"Run":.23,"Sprint":.17}[action.name]
                for s,shift in (("L",0),("R",.5)):
                    p=(t+shift)%1
                    travel=speed*period*stance
                    if p<stance:
                        y=travel/2-speed*period*p
                        z=.095
                    else:
                        flight=(p-stance)/(1-stance)
                        y=-travel/2+travel*smooth(flight)
                        z=.095+({"Walk":.11,"Run":.23,"Sprint":.29}[action.name])*math.sin(math.pi*flight)
                    solve_limb(rig,"thigh."+s,"shin."+s,"foot."+s,
                               ((1 if s=="L" else -1)*.115,y,z),((1 if s=="L" else -1)*.115,1,.6),
                               (0,.135,-.060))
                    rig.pose.bones["toe."+s].rotation_quaternion=Quaternion()
            stream={"Idle":3,"Walk":14,"Run":36,"Sprint":49,"Jump":28,"Fall":36,"Fly":55}.get(action.name,3)
            for i in range(1,4):
                pb=rig.pose.bones[f"cape.{i:02d}"]
                pb.rotation_quaternion=rot(rig,pb.name,-stream*(.55 if i==1 else .25)-3*math.sin(phase-(i-1)*.65),
                                           2*math.sin(phase-(i-1)*.8),0)
            # Split front skirts follow the leading thigh, with extra clearance over it.
            for s,shift in (("L",0),("R",math.pi)):
                thigh=rig.pose.bones["thigh."+s]
                d=thigh.tail-thigh.head
                forward=max(0,math.degrees(math.atan2(d.y,-d.z)))
                pb=rig.pose.bones["flap."+s]
                pb.rotation_quaternion=rot(rig,pb.name,forward+7+2*math.sin(phase+shift),0,0)
            for i in (1,2):
                name=f"tabard.{i:02d}"
                pb=rig.pose.bones[name]
                lead=max(0,math.degrees(math.atan2((rig.pose.bones["thigh.L"].tail-rig.pose.bones["thigh.L"].head).y,
                                                  -(rig.pose.bones["thigh.L"].tail-rig.pose.bones["thigh.L"].head).z)),
                           math.degrees(math.atan2((rig.pose.bones["thigh.R"].tail-rig.pose.bones["thigh.R"].head).y,
                                                  -(rig.pose.bones["thigh.R"].tail-rig.pose.bones["thigh.R"].head).z)))
                pb.rotation_quaternion=rot(rig,name,(lead+10)*(.8 if i==1 else .25)+2*math.sin(phase-i*.4),0,0)
            bpy.context.view_layer.update()
            # Independent cloth bones follow the sleeve, with space for the
            # compressed elbow during extreme running/falling poses.
            clearance={"Run":.045,"Sprint":.065,"Fall":.055}.get(action.name,0)
            transform=rig.pose.bones["upper_arm.R"].matrix @ rig.data.bones["upper_arm.R"].matrix_local.inverted()
            for mantle,factor in (("mantle.R",1),("mantle.elbow.R",1.5)):
                matrix=transform @ rig.data.bones[mantle].matrix_local
                matrix.translation+=transform.to_3x3() @ Vector((-clearance*factor,0,0))
                if action.name=="Sprint":
                    matrix.translation.y-=.060*math.sin(phase*.5)**8
                rig.pose.bones[mantle].matrix=matrix
            for pb in rig.pose.bones:
                pb.keyframe_insert("location",frame=f)
                pb.keyframe_insert("rotation_quaternion",frame=f)
        # Linear dense samples avoid Bezier overshoot at planted feet and clip boundaries.
        for layer in action.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for fc in bag.fcurves:
                        for kp in fc.keyframe_points:kp.interpolation="LINEAR"
    rig.animation_data.action=bpy.data.actions["Idle"];scene.frame_set(1)


def save_pixels(path,pixels):
    h,w,_=pixels.shape
    img=bpy.data.images.new("PreviewComposite",width=w,height=h,alpha=True)
    img.pixels.foreach_set(np.ascontiguousarray(pixels,dtype=np.float32).ravel())
    img.filepath_raw=path;img.file_format="PNG";img.save()
    bpy.data.images.remove(img)


def mirror_character(rig):
    """Convert legacy anatomical handedness without negative-scale glTF skins.

    Conjugating rest and pose transforms by the same reflection preserves every
    grip/contact. Blender's exporter cannot reliably bake a reflected armature scale.
    """
    from mathutils import Matrix
    reflection=Matrix.Diagonal((-1,1,1,1))
    for obj in rig.children:
        if obj.type!="MESH":continue
        obj.matrix_basis=reflection@obj.matrix_basis@reflection
        for v in obj.data.vertices:v.co.x=-v.co.x
        bm=bmesh.new();bm.from_mesh(obj.data)
        bmesh.ops.reverse_faces(bm,faces=list(bm.faces))
        bm.to_mesh(obj.data);bm.free();obj.data.update()
    rest={b.name:(b.matrix_local.copy(),b.length) for b in rig.data.bones}
    bpy.ops.object.select_all(action="DESELECT");rig.select_set(True);bpy.context.view_layer.objects.active=rig
    bpy.ops.object.mode_set(mode="EDIT")
    for b in rig.data.edit_bones:
        matrix,length=rest[b.name];b.matrix=reflection@matrix@reflection;b.length=length
    bpy.ops.object.mode_set(mode="OBJECT")
    for action in bpy.data.actions:
        for layer in action.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for fc in bag.fcurves:
                        negate=(fc.data_path.endswith("location") and fc.array_index==0) or (
                            fc.data_path.endswith("rotation_quaternion") and fc.array_index in (2,3))
                        if negate:
                            for point in fc.keyframe_points:
                                point.co.y=-point.co.y;point.handle_left.y=-point.handle_left.y;point.handle_right.y=-point.handle_right.y
    rig.animation_data.action=bpy.data.actions["Idle"];bpy.context.scene.frame_set(1)


def load_pixels(path):
    img=bpy.data.images.load(path,check_existing=False)
    w,h=img.size; data=np.empty(w*h*4,dtype=np.float32);img.pixels.foreach_get(data)
    bpy.data.images.remove(img)
    return data.reshape(h,w,4)


def preview(rig,directory,reference=None,poses=True):
    os.makedirs(directory,exist_ok=True)
    scene=bpy.context.scene
    scene.render.engine="CYCLES";scene.cycles.samples=24;scene.cycles.use_denoising=True
    scene.cycles.device="CPU";scene.cycles.seed=17
    scene.render.film_transparent=True
    scene.view_settings.view_transform="AgX"
    world=bpy.data.worlds.new("Studio");world.use_nodes=True
    world.node_tree.nodes["Background"].inputs[0].default_value=(.18,.18,.18,1)
    world.node_tree.nodes["Background"].inputs[1].default_value=.35;scene.world=world
    for name,pos,power,size in [("Key",(-3,4,5),450,.65),("Fill",(3,2,2.5),150,3),("Rim",(0,-3,3.8),300,2)]:
        lamp=bpy.data.objects.new(name,bpy.data.lights.new(name,"AREA"));scene.collection.objects.link(lamp)
        lamp.location=pos;lamp.data.energy=power;lamp.data.shape="DISK";lamp.data.size=size
        if name!="Key":
            lamp.data.specular_factor=0
            lamp.visible_glossy=False
        lamp.rotation_euler=(Vector((0,0,1))-lamp.location).to_track_quat("-Z","Y").to_euler()
    cam=bpy.data.objects.new("PreviewCamera",bpy.data.cameras.new("PreviewCamera"));scene.collection.objects.link(cam)
    scene.camera=cam;cam.data.type="ORTHO"
    def render(name,position,target,scale,width=1024,height=1536):
        cam.location=position;cam.rotation_euler=(Vector(target)-cam.location).to_track_quat("-Z","Y").to_euler()
        cam.data.ortho_scale=scale
        scene.render.resolution_x=width;scene.render.resolution_y=height;scene.render.resolution_percentage=100
        scene.render.filepath=os.path.join(directory,name+".png")
        bpy.ops.render.render(write_still=True)
        return scene.render.filepath
    rig.animation_data.action=bpy.data.actions["Idle"];scene.frame_set(1)
    bpy.data.objects["JetFlame"].hide_render=True
    compare=render("comparison_render",(3.1,6,2.8),(0,0,.86),1.94)
    if reference:
        left=load_pixels(reference);right=load_pixels(compare)
        if left.shape==right.shape:save_pixels(os.path.join(directory,"compare.png"),np.concatenate([left,right],axis=1))
    for name,pos in [("front",(0,6,1.1)),("back",(0,-6,1.1)),("side_left",(6,0,1.1)),("side_right",(-6,0,1.1))]:
        render(name,pos,(0,0,.94),2.0,768,1152)
    for name,pos,target,scale in [("closeup_helmet",(.7,1.8,1.88),(0,0,1.69),.48),
                                   ("closeup_torso",(1,2,1.5),(0,0,1.25),.80),
                                   ("closeup_boots",(1,2,.65),(0,.03,.27),.67)]:
        if name=="closeup_helmet":
            transform=rig.pose.bones["head"].matrix @ rig.data.bones["head"].matrix_local.inverted()
            target=transform @ Vector((0,0,1.69))
            pos=target+Vector((.7,1.8,.19))
        render(name,pos,target,scale,896,896)
    if poses:
        label_data=bpy.data.curves.new("PoseLabel","FONT");label_data.size=.070
        label=bpy.data.objects.new("PoseLabel",label_data);scene.collection.objects.link(label)
        label.parent=cam;label.location=(-.69,-1.04,-1)
        label_mat=bpy.data.materials.new("PreviewLabel");label_mat.use_nodes=True
        bsdf=label_mat.node_tree.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value=(1,1,1,1)
        bsdf.inputs["Emission Color"].default_value=(1,1,1,1);bsdf.inputs["Emission Strength"].default_value=1
        label_data.materials.append(label_mat)
        rows=[]
        for action in bpy.data.actions:
            rig.animation_data.action=action
            first,last=action.frame_range
            tiles=[]
            times=(0,.5,1) if action.name in ("Draw","Holster","Jump") else (0,.33,.66)
            for i,t in enumerate(times):
                label_data.body=f"{action.name}  {round(t*100)}%"
                scene.frame_set(round(first+(last-first)*t))
                bpy.data.objects["JetFlame"].hide_render=action.name not in ("Fly","Jump")
                path=render(action.name+"_"+str(i),(3.1,6,2.4),(0,0,.94),2.22,320,480)
                tiles.append(load_pixels(path))
            rows.append(np.concatenate(tiles,axis=1))
        save_pixels(os.path.join(directory,"poses.png"),np.concatenate(rows[::-1],axis=0))
        with open(os.path.join(directory,"poses-order.txt"),"w",encoding="utf-8") as f:
            f.write("Rows top to bottom; columns: 0%, 33%, 66% of loops; 0%, 50%, 100% of one-shots.\n"+"\n".join(a.name for a in bpy.data.actions))


def main():
    started=time.perf_counter();args=parse_args()
    args.out=os.path.abspath(args.out)
    if args.preview:args.preview=os.path.abspath(args.preview)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps=FPS
    materials();rig=build_armature();body=build_body(rig);inset_under_suit(body)
    build_armor();build_refinements();build_extras(rig);build_cloth(rig)
    tailor_proportions();blend_garment_weights()
    reprofile_legs(rig,body)
    raise_shoulder_line(rig,body)
    edge_weathering()
    body=join_armor(body,rig)
    surface_wear_tints(rig)
    prepare_textures(rig,not args.blockout)
    build_animations(rig);refine_motion(rig)
    add_tool_animations(rig);refine_motion(rig,{"Draw","UseTool","Holster"})
    mirror_character(rig)
    export(rig,args.out)
    if args.preview:preview(rig,args.preview,args.reference,not args.quick_preview)
    print("WANDERER OK",args.out,"bones",len(rig.data.bones),"seconds",round(time.perf_counter()-started,2))


if __name__=="__main__":main()

