"""Models the great hall, bakes its torch and moon light, and exports it for the live 3D scene.
blender -b -P tools/blender/hall.py -- [lightmap size] [bake samples]
Writes frontend/public/models/hall.glb and frontend/public/hall/light_{hall,furniture}.png (sqrt-free sRGB, scaled by LIGHT_SCALE).
"""
import json, math, os, sys, time
import bpy, bmesh
import numpy as np
from mathutils import Vector

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
C = json.load(open(os.path.join(ROOT, "frontend/components/hall/hall-dims.json")))
args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
VAULT_BAY = "VAULT_BAY" in os.environ  # set by vault_door.py, which bakes only its own pieces in this hall
SIZE, SAMPLES = int(args[0]) if args else 2048, int(args[1]) if len(args) > 1 else 128
LIGHT_SCALE = 2.0  # brightest irradiance stored; the scene multiplies it back

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
col = sc.collection
TOP, R, D = C["tableTop"], C["tableRadius"], C["tableDistance"]


def mat(name, color, rough=.8, metal=0):
    """Plain colours: they only steer bounced light in the bake. The scene swaps in textured materials by name."""
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1); b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
    return m


OAK, OAK2 = mat("oak_top", (.2, .12, .07)), mat("oak_chair", (.12, .07, .04))
IRON, BRASS, LEATHER = mat("iron", (.05, .05, .05)), mat("brass", (.4, .26, .1)), mat("leather", (.12, .02, .015))
WALL, TRIM, FLOOR, VAULT = mat("wall", (.23, .19, .15)), mat("trim", (.27, .23, .185)), mat("floor", (.2, .18, .155)), mat("vault", (.2, .165, .13))


# ---------- geometry ----------
import random
random.seed(4)


def grain_uv(ob, along=None):
    """Cube-style UVs in metres with U along the grain (the longest side unless given), offset at random per part."""
    me = ob.data
    if not me.uv_layers: me.uv_layers.new(name="UVMap")
    d = [max(v.co[i] for v in me.vertices) - min(v.co[i] for v in me.vertices) for i in range(3)]
    g = along if along is not None else d.index(max(d)); o = [i for i in range(3) if i != g]
    du, dv = random.random() * 5, random.random() * 5; uv = me.uv_layers.active.data
    for p in me.polygons:
        n = [abs(c) for c in p.normal]; ax = n.index(max(n))
        if ax == g: a, b = o
        else: a, b = g, [i for i in o if i != ax][0]
        for li in p.loop_indices:
            c = me.vertices[me.loops[li].vertex_index].co; uv[li].uv = (c[a] + du, c[b] + dv)


def boards(radius, y0, z0, z1, width=.29, gap=.006):
    """The top as separate boards running away from the viewer, each clipped to the circle."""
    n = math.ceil(2 * radius / width)
    for i in range(n):
        x0 = -radius + i * width + gap / 2; x1 = min(x0 + width - gap, radius)
        xs = [x0 + (x1 - x0) * k / 10 for k in range(11)]
        half = lambda x: math.sqrt(max(radius ** 2 - x * x, 1e-5))
        pts = [(x, half(x)) for x in xs] + [(x, -half(x)) for x in reversed(xs)]
        bm = bmesh.new(); dz = random.uniform(-.003, .0025); tilt = random.uniform(-.004, .004)
        lo = [bm.verts.new((x, y, z0)) for x, y in pts]; hi = [bm.verts.new((x, y, z1 + dz + tilt * (x - x0) / width)) for x, y in pts]
        bm.faces.new(lo[::-1]); bm.faces.new(hi)
        for k in range(len(pts)): bm.faces.new((lo[k], lo[(k + 1) % len(pts)], hi[(k + 1) % len(pts)], hi[k]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new("board"); bm.to_mesh(me); bm.free()
        ob = bpy.data.objects.new("board", me); ob.location = (0, y0, 0); col.objects.link(ob)
        finish(ob, OAK, .007); grain_uv(ob, 1)
def finish(ob, mat, bevel=0.0, seg=3, smooth=True):
    ob.data.materials.append(mat)
    a = ob.data.color_attributes.new("tint", "FLOAT_COLOR", "POINT"); v = random.random()
    a.data.foreach_set("color", [v, v, v, 1.0] * len(ob.data.vertices))
    if bevel:
        m = ob.modifiers.new("b", "BEVEL"); m.width = bevel; m.segments = seg; m.limit_method = "ANGLE"; m.angle_limit = math.radians(35); m.harden_normals = True
    if smooth:
        for p in ob.data.polygons: p.use_smooth = True
        if hasattr(ob.data, "set_sharp_from_angle"): ob.data.set_sharp_from_angle(angle=math.radians(40))
    return ob


def lathe(name, profile, mat, loc=(0, 0, 0), n=96, bevel=.0, caps=True):
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    rings = [[bm.verts.new((r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), z)) for i in range(n)] for r, z in profile]
    for a, b in zip(rings, rings[1:]):
        for i in range(n): bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
    if caps: bm.faces.new(rings[0][::-1]); bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); ob.location = loc; col.objects.link(ob)
    finish(ob, mat, bevel); grain_uv(ob); return ob


def extrude(name, pts, depth, mat, holes=(), bevel=.008):
    """Flat outline in X-Z, extruded along Y."""
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "2D"; cu.fill_mode = "BOTH"; cu.extrude = depth / 2; cu.bevel_depth = bevel; cu.bevel_resolution = 3
    for loop in (pts, *holes):
        s = cu.splines.new("POLY"); s.points.add(len(loop) - 1); s.use_cyclic_u = True
        for p, (x, z) in zip(s.points, loop): p.co = (x, z, 0, 1)
    ob = bpy.data.objects.new(name, cu); ob.rotation_euler = (math.pi / 2, 0, 0); col.objects.link(ob)
    bpy.ops.object.select_all(action="DESELECT"); ob.select_set(True); bpy.context.view_layer.objects.active = ob
    bpy.ops.object.convert(target="MESH"); ob = bpy.context.object; ob.data.materials.clear()
    bm = bmesh.new(); bm.from_mesh(ob.data); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)  # one solid, so the sides of the holes face into the holes
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(ob.data); bm.free()
    finish(ob, mat); grain_uv(ob, 1); return ob


def box(name, size, loc, mat, bevel=.01, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot); ob = bpy.context.object; ob.name = name
    ob.scale = size; bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    finish(ob, mat, bevel); grain_uv(ob); return ob


def gothic(w, base, spring, n=14):
    """Pointed-arch outline: two arcs, each centred on the opposite springing point."""
    h = w / 2; pts = [(-h, base), (h, base), (h, spring)]
    pts += [(-h + w * math.cos(a), spring + w * math.sin(a)) for a in [math.pi / 3 * i / n for i in range(1, n + 1)]]
    pts += [(h - w * math.cos(a), spring + w * math.sin(a)) for a in [math.pi / 3 * i / n for i in range(n - 1, -1, -1)]]
    return pts


def table():
    y = D
    boards(R - .06, y, TOP - .12, TOP)
    # iron tyre round the edge, slightly proud of the wood
    lathe("tyre", [(R - .065, TOP - .15), (R + .015, TOP - .15), (R + .03, TOP - .13), (R + .03, TOP - .01), (R + .015, TOP + .012), (R - .065, TOP + .012), (R - .075, TOP + .004), (R - .075, TOP - .02)], IRON, (0, y, 0), caps=False)
    n = 48
    for i in range(n):
        a = 2 * math.pi * i / n
        for rr, z, s in ((R - .025, TOP + .012, .018), (R + .03, TOP - .07, .02)):
            bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=5, radius=s, location=(rr * math.cos(a), y + rr * math.sin(a), z)); finish(bpy.context.object, IRON); grain_uv(bpy.context.object)
    for r0, r1, m in ((1.02, 1.09, BRASS), (R - .42, R - .395, BRASS)):  # inlaid rings
        bm = bmesh.new(); me = bpy.data.meshes.new("inlay"); k = 200; rows = [(r0, .001), (r0 + .008, .006), (r1 - .008, .006), (r1, .001)]
        rs = [[bm.verts.new((r * math.cos(2 * math.pi * i / k), r * math.sin(2 * math.pi * i / k), TOP + z)) for i in range(k)] for r, z in rows]
        for a, b in zip(rs, rs[1:]):
            for i in range(k): bm.faces.new((a[i], b[i], b[(i + 1) % k], a[(i + 1) % k]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(me); bm.free()
        ob = bpy.data.objects.new("inlay", me); ob.location = (0, y, 0); col.objects.link(ob); finish(ob, m); grain_uv(ob)
    lathe("apron", [(R - .5, TOP - .34), (R - .42, TOP - .30), (R - .40, TOP - .14)], OAK2, (0, y, 0), bevel=.01)
    lathe("column", [(1.2, 0), (1.2, .08), (1.05, .13), (.62, .2), (.55, .3), (.62, .4), (.9, .5), (1.0, TOP - .14)], OAK2, (0, y, 0), 96)


def chair(angle):
    before = set(bpy.data.objects)
    W, SH = .74, .5  # width, seat height; the chair faces -Y
    for sx in (-1, 1):
        box("post", (.075, .085, 1.62), (sx * W / 2, .33, .81), OAK2, .012)
        lathe("finial", [(.03, 1.62), (.052, 1.65), (.03, 1.68), (.05, 1.72), (.055, 1.76), (.035, 1.81), (.008, 1.86)], BRASS, (sx * W / 2, .33, 0), 24)
        box("leg", (.08, .08, .74), (sx * W / 2, -.28, .37), OAK2, .012)
        box("arm", (.095, .74, .05), (sx * W / 2, .0, .765), OAK2, .016)
        box("side", (.03, .56, .2), (sx * W / 2, .02, SH - .12), OAK2, .006)
        box("rail", (.05, .56, .06), (sx * W / 2, .02, .12), OAK2, .01)
    box("seat", (W, .68, .06), (0, .02, SH), OAK2, .012)
    box("cushion", (W - .12, .56, .07), (0, .0, SH + .06), LEATHER, .03)
    box("front", (W, .04, .14), (0, -.3, SH - .1), OAK2, .01)
    frame = extrude("frame", gothic(W - .02, .62, 1.36), .05, OAK2, [gothic(W - .2, .74, 1.36)]); frame.location.y = .33
    panel = extrude("panel", gothic(W - .16, .7, 1.36), .018, LEATHER, bevel=.004); panel.location.y = .345
    for z in (.72, 1.36):
        for x in [(-.24 + .08 * i) for i in range(7)]:
            if z == 1.36: continue
            bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=6, radius=.011, location=(x, .3, .79)); finish(bpy.context.object, BRASS); grain_uv(bpy.context.object)
    parts = [o for o in bpy.data.objects if o not in before]
    e = bpy.data.objects.new("chair", None); col.objects.link(e)
    for o in parts: o.parent = e
    a = math.radians(angle); s = C["seatRadius"]
    e.location = (s * math.sin(a), D + s * math.cos(a), 0); e.rotation_euler.z = -a



# ---------- the hall ----------
HW, BAY, Y0, N, SPR = C["halfWidth"], C["bay"], C["firstPier"], C["bays"], C["spring"]
Y1 = Y0 + BAY * N


def pointed(w, base, spring, k=1.0, n=12):
    """Pointed-arch outline; k is the arc radius over the width (1 = equilateral, .5 = round)."""
    h, r = w / 2, w * k; c = r - h; top = math.acos(c / r)
    right = [(-c + r * math.cos(top * i / n), spring + r * math.sin(top * i / n)) for i in range(n + 1)]
    return [(-h, base), (h, base)] + right + [(-x, z) for x, z in reversed(right[:-1])]


def sweep(path, section, mat, loc=(0, 0, 0), rot=0, closed=False):
    """Sweeps a moulding (offsets: outward, along-Y) along an X-Z path. Used for arches, ribs and window frames."""
    bm = bmesh.new(); rows = []; n = len(path)
    for i, (x, z) in enumerate(path):
        a, b = path[max(i - 1, 0)], path[min(i + 1, n - 1)]
        t = Vector((b[0] - a[0], b[1] - a[1])).normalized(); o = Vector((t.y, -t.x))
        rows.append([bm.verts.new((x + o.x * u, v, z + o.y * u)) for u, v in section])
    m = len(section)
    for p, q in zip(rows, rows[1:]):
        for j in range(m): bm.faces.new((p[j], p[(j + 1) % m], q[(j + 1) % m], q[j]))
    bm.faces.new(rows[0]); bm.faces.new(rows[-1][::-1]); bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("sweep"); bm.to_mesh(me); bm.free(); ob = bpy.data.objects.new("sweep", me)
    ob.location = loc; ob.rotation_euler.z = rot; col.objects.link(ob); finish(ob, mat); grain_uv(ob); return ob


ROLL = [(.0, -.17), (.05, -.17), (.09, -.12), (.10, -.07), (.17, -.06), (.2, 0), (.17, .06), (.10, .07), (.09, .12), (.05, .17), (.0, .17)]


def window(cx, cy, rot, w, base, spring, k=1.0):
    """Moulded frame, two lights and a small foil on top. Stone only: the glass is drawn live."""
    out = pointed(w, base, spring, k)
    sweep(out[1:] + [out[0]], [(-u * .7, v) for u, v in ROLL], TRIM, (cx, cy, 0), rot)
    half = w / 2 - .05
    for sx in (-1, 1):
        lan = [(x + sx * half / 2, z) for x, z in pointed(half - .05, base, spring - .15, 1.0, 8)]
        sweep(lan[1:] + [lan[0]], [(0, -.05), (-.05, -.03), (-.05, .03), (0, .05)], TRIM, (cx, cy, 0), rot)
    z = spring + w * .36; ring = [(.24 * w / 1.6 * math.cos(a), z + .24 * w / 1.6 * math.sin(a)) for a in [2 * math.pi * i / 20 for i in range(21)]]
    sweep(ring, [(0, -.05), (-.05, -.03), (-.05, .03), (0, .05)], TRIM, (cx, cy, 0), rot)
    s = box("sill", (w + .5, .6, .14), (cx, cy, base - .07), TRIM, .03, (0, 0, rot)); s.location -= Vector((math.sin(rot) * -.0, 0, 0))


def pier(x, y):
    s = 1 if x > 0 else -1
    for dx, dy, r, top in ((0, 0, .42, SPR), (-s * .4, 0, .17, SPR), (0, -.42, .13, SPR), (0, .42, .13, SPR)):
        lathe("shaft", [(r + .12, 0), (r + .12, .34), (r + .1, .4), (r + .13, .5), (r + .06, .58), (r + .07, .66), (r, .74), (r, top - .72), (r + .05, top - .68), (r + .05, top - .62), (r + .01, top - .58), (r + .03, top - .4), (r + .16, top - .16), (r + .2, top - .14), (r + .2, top)], TRIM, (x + dx, y + dy, 0), 32)
    box("plinth", (1.35, 1.5, .3), (x, y, .15), TRIM, .04)
    box("abacus", (1.4, 1.5, .16), (x, y, SPR + .08), TRIM, .04)


def vault():
    k = .56; out = pointed(2 * HW, SPR, SPR + .16, k, 22)[2:]
    ys = np.linspace(Y0 - .1, Y1 + .1, N * 6 + 1); bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap"); L = [0]
    for a, b in zip(out, out[1:]): L.append(L[-1] + math.dist(a, b))
    g = [[bm.verts.new((x, y, z)) for x, z in out] for y in ys]
    for j in range(len(ys) - 1):
        for i in range(len(out) - 1):
            f = bm.faces.new((g[j][i], g[j + 1][i], g[j + 1][i + 1], g[j][i + 1]))
            for lp, (a, b) in zip(f.loops, ((j, i), (j + 1, i), (j + 1, i + 1), (j, i + 1))): lp[uvl].uv = (ys[a], L[b])
    me = bpy.data.meshes.new("vault"); bm.to_mesh(me); bm.free(); ob = bpy.data.objects.new("vault", me); col.objects.link(ob); finish(ob, VAULT)
    me.flip_normals() if me.polygons[0].normal.x > 0 else None  # faces look down into the hall
    big = [(-u * 1.9, v * 1.7) for u, v in ROLL]
    path = list(reversed(out))
    for i in range(N + 1): sweep(path, [(-a, b) for a, b in big], TRIM, (0, Y0 + BAY * i, 0))
    apex = max(z for _, z in out); box("ridge", (.3, Y1 - Y0, .26), (0, (Y0 + Y1) / 2, apex - .06), TRIM, .05)
    for i in range(N):  # diagonal ribs
        for s in (-1, 1):
            pts = [Vector((x, Y0 + BAY * (i + (t if s > 0 else 1 - t)), z - .05)) for t, (x, z) in ((k_ / (len(out) - 1), p) for k_, p in enumerate(out))]
            cu = bpy.data.curves.new("rib", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = .11; cu.bevel_resolution = 2; sp = cu.splines.new("POLY"); sp.points.add(len(pts) - 1)
            for q, p in zip(sp.points, pts): q.co = (*p, 1)
            ob = bpy.data.objects.new("rib", cu); col.objects.link(ob); bpy.ops.object.select_all(action="DESELECT"); ob.select_set(True); bpy.context.view_layer.objects.active = ob
            bpy.ops.object.convert(target="MESH"); ob = bpy.context.object; ob.data.materials.clear(); finish(ob, TRIM); grain_uv(ob)
    return apex


def side_walls():
    for s in (-1, 1):
        for i in range(N):
            cy = Y0 + BAY * (i + .5); rot = s * math.pi / 2; X = s * (HW + .35)
            if VAULT_BAY and s > 0 and i == C["doorBay"]:  # vault_door.py builds what stands below this window
                w = extrude("bay", [(-BAY / 2, 3.12), (BAY / 2, 3.12), (BAY / 2, SPR + 2.4), (-BAY / 2, SPR + 2.4)], .7, WALL, [pointed(1.7, 3.3, 5.6, 1.0)], .0); w.location = (X, cy, 0); w.rotation_euler.z += rot
                window(X - s * .05, cy, rot, 1.7, 3.3, 5.6); continue
            win = pointed(1.7, 3.3, 5.6, 1.0); door_bay = s < 0 and i == C["doorBay"]; niche = pointed(1.9, .0 if door_bay else .55, 1.75, .8)
            w = extrude("bay", [(-BAY / 2, 0), (BAY / 2, 0), (BAY / 2, SPR + 2.4), (-BAY / 2, SPR + 2.4)], .7, WALL, [win, niche], .0)
            w.location = (X, cy, 0); w.rotation_euler.z += rot
            box("back", (BAY, .1, 3.25), (X + s * .3, cy, 1.625), WALL, 0, (0, 0, rot))  # closes the arch up to its point, behind the door too
            window(X - s * .05, cy, rot, 1.7, 3.3, 5.6)
            sweep(niche[1:] + [niche[0]], [(u * .5, v * .6) for u, v in ROLL], TRIM, (X - s * .35, cy, 0), rot)
            if door_bay:
                box("step", (.82, 2.3, .07), (X + .16, cy, .035), TRIM, .02)
                sweep(niche[1:] + [niche[0]], [(.03, -.03), (-.075, -.03), (-.075, .03), (.03, .03)], TRIM, (X - .09, cy, 0), rot)  # the stop the leaf closes against
            else:
              box("bench", (BAY - 1.2, .55, .12), (X - s * .5, cy, .5), TRIM, .03, (0, 0, rot))
              box("benchfoot", (BAY - 1.3, .4, .44), (X - s * .5, cy, .22), WALL, .02, (0, 0, rot))
            if door_bay:  # the ledge stops either side of the door, which needs the room to swing
                for e in (-1, 1): box("course", (BAY / 2 - 1.18, .3, .18), (X - s * .4, cy + e * (BAY / 4 + .59), 2.85), TRIM, .05, (0, 0, rot))
            else: box("course", (BAY, .3, .18), (X - s * .4, cy, 2.85), TRIM, .05, (0, 0, rot))
        for i in range(N + 1): pier(s * HW, Y0 + BAY * i)


def end_walls(apex):
    holes = [pointed(1.5, 3.4, 6.6, 1.0), [(x - 2.5, z) for x, z in pointed(1.3, 3.4, 5.6)], [(x + 2.5, z) for x, z in pointed(1.3, 3.4, 5.6)]]
    w = extrude("end", [(-HW - .8, 0), (HW + .8, 0), (HW + .8, apex + .6), (-HW - .8, apex + .6)], .8, WALL, holes, 0); w.location = (0, Y1 + .4, 0)
    window(0, Y1 + .1, 0, 1.5, 3.4, 6.6); window(-2.5, Y1 + .1, 0, 1.3, 3.4, 5.6); window(2.5, Y1 + .1, 0, 1.3, 3.4, 5.6)
    box("endcourse", (2 * HW, .3, .2), (0, Y1 - .1, 2.9), TRIM, .05)
    for i in range(-2, 3):  # blind arcade
        a = pointed(1.9, .0, 1.5, .8); sweep(a[1:] + [a[0]], [(u * .6, v * .7) for u, v in ROLL], TRIM, (i * 2.15, Y1 - .05, 0))
    b = extrude("rear", [(-HW - .8, 0), (HW + .8, 0), (HW + .8, apex + .6), (-HW - .8, apex + .6)], .4, WALL, (), 0); b.location = (0, Y0 - .3, 0)


def dais():
    lathe("dais", [(4.75, 0), (4.75, .0), (4.75, .1), (4.72, .12)], TRIM, (0, D, 0), 96, .015)


def sconce(x, y):
    s = 1 if x > 0 else -1; z = C["sconceHeight"]; fx = x - s * .95
    box("plate", (.05, .16, .5), (x - s * .59, y, z - .45), IRON, .015)
    cu = bpy.data.curves.new("arm", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = .022; cu.bevel_resolution = 3; sp = cu.splines.new("BEZIER"); sp.bezier_points.add(2)
    for p, c in zip(sp.bezier_points, ((x - s * .6, y, z - .6), (x - s * .85, y, z - .62), (fx, y, z - .3))): p.co = c; p.handle_left_type = p.handle_right_type = "AUTO"
    ob = bpy.data.objects.new("arm", cu); col.objects.link(ob); bpy.ops.object.select_all(action="DESELECT"); ob.select_set(True); bpy.context.view_layer.objects.active = ob
    bpy.ops.object.convert(target="MESH"); ob = bpy.context.object; finish(ob, IRON); grain_uv(ob)
    lathe("cup", [(.03, z - .36), (.06, z - .32), (.05, z - .28), (.1, z - .16), (.13, z - .04), (.14, z), (.115, z), (.09, z - .1)], IRON, (fx, y, 0), 24)
    for a in range(5):
        t = 2 * math.pi * a / 5; box("tine", (.014, .014, .22), (fx + .135 * math.cos(t), y + .135 * math.sin(t), z + .04), IRON, .003)
    return (fx, y, z + .12)


def chandelier(x, z, y):
    """Exported on its own, origin at the hook, so it can swing."""
    before = set(bpy.data.objects)
    for r in (.86, .8):
        path = [(r * math.cos(t), r * math.sin(t)) for t in [2 * math.pi * i / 48 for i in range(49)]]
    lathe("ring", [(.82, -.06), (.88, -.06), (.89, 0), (.88, .06), (.82, .06), (.81, 0), (.82, -.06)], IRON, (0, 0, 0), 64, caps=False)
    for i in range(4): box("spoke", (.84, .035, .04), (.42 * math.cos(math.pi / 2 * i), .42 * math.sin(math.pi / 2 * i), 0), IRON, .008, (0, 0, math.pi / 2 * i))
    for i in range(8):
        t = 2 * math.pi * i / 8; cx, cy = .85 * math.cos(t), .85 * math.sin(t)
        lathe("pan", [(.03, .06), (.09, .08), (.1, .11), (.085, .1)], IRON, (cx, cy, 0), 16)
        lathe("candle", [(.032, .09), (.032, .27 + .05 * random.random()), (.02, .3)], WAX, (cx, cy, 0), 12)
    for i in range(4):
        t = math.pi / 2 * i; a = Vector((.85 * math.cos(t), .85 * math.sin(t), .05)); b = Vector((0, 0, 1.5)); d = b - a
        o = box("chain", (.02, .02, d.length), (a + b) / 2, IRON, .004); o.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    box("rod", (.025, .025, 7), (0, 0, 5), IRON, .004)
    parts = [o for o in bpy.data.objects if o not in before]
    ob = merge(parts, "Chandelier"); return ob


def door():
    """The oak door, exported on its own so it can swing. Hinge at the origin; the leaf runs towards -X and faces the hall (-Y)."""
    before = set(bpy.data.objects); w, n = 1.86, 7; out = [(x - w / 2, z) for x, z in pointed(w, .085, 1.75, .8, 16)]
    k = w * .8; top = lambda x: 1.75 + math.sqrt(k * k - (min(abs(x + w / 2) + w / n / 2, w / 2) + k - w / 2) ** 2) + .06  # the arch over the lower corner of a board, so none reaches past it
    extrude("leaf", out, .05, OAK2, (), .004)
    for i in range(n):  # boards on the face
        x = -w + w * (i + .5) / n; h = top(x) - .16; box("board", (w / n - .014, .03, h - .04), (x, -.035, .10 + (h - .04) / 2), OAK2, .006)
        box("back", (w / n - .010, .012, h - .02), (x, .029, .10 + (h - .04) / 2), OAK2, .004)
    for z in (.55, 1.75): box("batten", (w - .22, .016, .15), (-w / 2, .040, z), OAK2, .005)
    brace = box("brace", (1.86, .014, .13), (-w / 2, .039, 1.15), OAK2, .005); brace.rotation_euler.y = .60
    for z in (.55, 1.75):
        for k in range(n): bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=6, radius=.016, location=(-w + w * (k + .5) / n, .048, z)); finish(bpy.context.object, IRON); grain_uv(bpy.context.object)
    for z in (.5, 1.35, 2.05):  # straps with studs
        ln = 1.62 if z < 2 else 1.25; box("strap", (ln, .016, .085), (-.06 - ln / 2, -.058, z), IRON, .005)
        lathe("tip", [(.001, -.008), (.075, -.008), (.075, .008), (.001, .008)], IRON, (-.06 - ln, -.058, z), 20).rotation_euler.x = math.pi / 2
        for k in range(6): bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=6, radius=.02, location=(-.16 - k * (ln - .15) / 5, -.066, z)); finish(bpy.context.object, IRON); grain_uv(bpy.context.object)
    bpy.ops.mesh.primitive_torus_add(major_radius=.10, minor_radius=.014, major_segments=28, minor_segments=8, location=(-w + .24, -.085, 1.02), rotation=(math.pi / 2, 0, 0)); finish(bpy.context.object, IRON); grain_uv(bpy.context.object)
    return merge([o for o in bpy.data.objects if o not in before], "Door")


def merge(obs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in obs: o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]; bpy.ops.object.convert(target="MESH"); bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True); bpy.ops.object.join()
    ob = bpy.context.object; ob.name = ob.data.name = name; return ob


WAX = mat("wax", (.7, .6, .42))
chand = chandelier(0, 0, 0); chand.hide_render = True
leaf = door(); leaf.hide_render = True
table()
for a in C["seatAngles"]: chair(a)
furniture = merge([o for o in bpy.data.objects if o.type in ("MESH", "CURVE") and o not in (chand, leaf)], "Furniture")
fl = bpy.data.meshes.new("floor"); bm = bmesh.new(); bm.loops.layers.uv.new("UVMap")
bmesh.ops.create_grid(bm, x_segments=8, y_segments=16, size=.5); bm.to_mesh(fl); bm.free(); fo = bpy.data.objects.new("floor", fl); fo.scale = (2 * HW + 2, Y1 - Y0 + 2, 1); fo.location = (0, (Y0 + Y1) / 2, 0); col.objects.link(fo)
bpy.context.view_layer.objects.active = fo; bpy.ops.object.select_all(action="DESELECT"); fo.select_set(True); bpy.ops.object.transform_apply(); finish(fo, FLOOR); grain_uv(fo, 0)
apex = vault(); side_walls(); end_walls(apex)
flames = [sconce(s * HW, Y0 + BAY * i) for i in range(1, N + 1) for s in (-1, 1)]
hall = merge([o for o in bpy.data.objects if o.type in ("MESH", "CURVE") and o not in (chand, leaf, furniture)], "Hall")
# Masonry is mapped in world space so every course runs level and lines up from bay to bay.
me = hall.data; uv = me.uv_layers.active.data; wall_slots = {i for i, m in enumerate(me.materials) if m is WALL}
for p in me.polygons:
    if p.material_index in wall_slots:
        n = [abs(c) for c in p.normal]; a, b = ((1, 2), (0, 2), (0, 1))[n.index(max(n))]
        for li in p.loop_indices:
            c = me.vertices[me.loops[li].vertex_index].co; uv[li].uv = (c[a], c[b])
print("TRIS", {o.name: sum(len(p.vertices) - 2 for p in o.data.polygons) for o in (hall, furniture, chand)}, "apex", round(apex, 2))

# ---------- light ----------
def light(kind, loc, watts, color, **k):
    l = bpy.data.lights.new("l", kind); l.energy = watts; l.color = color
    for a, b in k.items(): setattr(l, a, b)
    o = bpy.data.objects.new("l", l); o.location = loc; col.objects.link(o); return o


FIRE = (1, .5, .2)
for x, y, z in flames: light("POINT", (x, y, z + .15), 95, FIRE, shadow_soft_size=.12)
for x, z, y in C["chandeliers"]: light("POINT", (x, y, z + .45), 60, (1, .6, .3), shadow_soft_size=.5)
for s in (-1, 1):
    for i in range(N):
        o = light("AREA", (s * (HW + 1.6), Y0 + BAY * (i + .5), 5.6), 95, (.42, .6, 1), shape="RECTANGLE", size=1.8, size_y=2.6)
        o.rotation_euler = Vector((-s, 0, -.55)).to_track_quat("-Z", "Y").to_euler()
o = light("AREA", (0, Y1 + 2, 6.5), 160, (.42, .6, 1), shape="RECTANGLE", size=6, size_y=3.5); o.rotation_euler = Vector((0, -1, -.3)).to_track_quat("-Z", "Y").to_euler()
o = light("AREA", (0, D - 1.5, 7.5), 420, (1, .66, .38), shape="DISK", size=2.2); o.data.spread = math.radians(75)  # chandelier above the viewer
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = (.004, .004, .006, 1)

# ---------- light maps ----------
sc.render.engine = "CYCLES"; sc.cycles.samples = SAMPLES; sc.cycles.max_bounces = 5; sc.cycles.diffuse_bounces = 4
try:
    p = bpy.context.preferences.addons["cycles"].preferences; p.compute_device_type = "OPTIX"; p.get_devices()
    for d in p.devices: d.use = d.type == "OPTIX"
    sc.cycles.device = "GPU"
except Exception as e: print("CPU bake:", e)


def bake(ob, name, size, smooth):
    t = time.time(); me = ob.data
    uv = me.uv_layers.new(name="Light"); me.uv_layers.active = uv
    bpy.ops.object.select_all(action="DESELECT"); ob.select_set(True); bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=3 / size, margin_method="FRACTION", area_weight=0)
    bpy.ops.object.mode_set(mode="OBJECT")
    img = bpy.data.images.new(name, size, size, float_buffer=True, alpha=False)
    for m in me.materials:
        n = m.node_tree.nodes.new("ShaderNodeTexImage"); n.image = img; m.node_tree.nodes.active = n
    sc.render.bake.use_pass_color = False; sc.render.bake.margin = 6
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT"}, use_clear=True)
    a = np.empty(size * size * 4, np.float32); img.pixels.foreach_get(a); a = a.reshape(size, size, 4)[::-1, :, :3]
    np.save(os.path.join(os.environ.get("BAKE_DIR", ROOT), name + ".npy"), a.astype(np.float16)); print("BAKED", name, round(time.time() - t), "s mean", a.mean(), "p99", np.percentile(a, 99))
    me.uv_layers.active = me.uv_layers["UVMap"]; me.uv_layers["UVMap"].active_render = True


bake(furniture, "light_furniture", SIZE // 2, 1)
bake(hall, "light_hall", SIZE, 1)

# ---------- export ----------
os.makedirs(os.path.join(ROOT, "frontend/public/models"), exist_ok=True)
for m in bpy.data.materials:
    for n in [n for n in m.node_tree.nodes if n.type == "TEX_IMAGE"]: m.node_tree.nodes.remove(n)
for o in (hall, furniture, chand, leaf): o.data.color_attributes.active_color = o.data.color_attributes["tint"]
bpy.ops.object.select_all(action="DESELECT")
for o in (hall, furniture, chand, leaf): o.hide_render = False; o.select_set(True)
bpy.ops.export_scene.gltf(filepath=os.path.join(ROOT, "frontend/public/models/hall.glb"), use_selection=True, export_format="GLB", export_yup=True, export_vertex_color="ACTIVE",
    export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6, export_draco_position_quantization=15, export_draco_texcoord_quantization=14)
json.dump([[round(v, 3) for v in (x, z, -y)] for x, y, z in flames], open(os.path.join(ROOT, "frontend/components/hall/flames.json"), "w"))
print("EXPORTED")
