"""Models the round treasury behind the vault's door, bakes its cool and warm light, and exports it for the live scene.
blender -b -P tools/blender/vault.py -- [lightmap size] [bake samples]
Writes frontend/public/models/vault.glb and BAKE_DIR/light_vault.npy (then tools/blender/pack_textures.py style: see the end).
Axes: x and z as in the hall's scene, y is the scene's -z. The numbers are those of ROOM and DOOR in frontend/components/hall/vault/safe.ts.
"""
import math, os, random, sys, time
import bpy, bmesh
import numpy as np
from mathutils import Vector

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
SIZE, SAMPLES = int(args[0]) if args else 1024, int(args[1]) if len(args) > 1 else 96
OUT = os.environ.get("BAKE_DIR", ROOT)
CX, CY, R, WALL_H = 12.1, 9.8, 4.6, 5.75
DOOR_Z, HOLE = 1.3, 1.2
random.seed(7)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; col = sc.collection


def mat(name, color, rough=.8, metal=0, glow=None):
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1); b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
    if glow: b.inputs["Emission Color"].default_value = (*glow[0], 1); b.inputs["Emission Strength"].default_value = glow[1]
    return m


WALL, TRIM, FLOOR, DOME = mat("wall", (.2, .2, .21)), mat("trim", (.24, .235, .23)), mat("floor", (.15, .155, .17)), mat("vault", (.17, .175, .19))
IRON, GOLD, STEEL, OAK = mat("iron", (.05, .055, .06)), mat("gold", (.5, .33, .1)), mat("steel", (.12, .13, .15)), mat("oak", (.1, .055, .03))
COOL, WARM, SKY, FELT = mat("lamp_cool", (.3, .5, .9), glow=((.35, .62, 1), 14)), mat("lamp_warm", (.9, .6, .3), glow=((1, .62, .28), 9)), mat("sky", (.2, .4, .8), glow=((.32, .58, 1), 3)), mat("felt", (.03, .09, .06))


def done(ob, m, bevel=0.0, seg=2, smooth=True):
    ob.data.materials.clear(); ob.data.materials.append(m)
    a = ob.data.color_attributes.new("tint", "FLOAT_COLOR", "POINT"); v = random.random(); a.data.foreach_set("color", [v, v, v, 1.0] * len(ob.data.vertices))
    if bevel:
        b = ob.modifiers.new("b", "BEVEL"); b.width = bevel; b.segments = seg; b.limit_method = "ANGLE"; b.angle_limit = math.radians(35); b.harden_normals = True
    if smooth:
        for p in ob.data.polygons: p.use_smooth = True
        ob.data.set_sharp_from_angle(angle=math.radians(38))
    return ob


def mesh(name, bm, m, **k):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces) if k.pop("fix", True) else None
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); ob = bpy.data.objects.new(name, me); col.objects.link(ob)
    if not me.uv_layers: me.uv_layers.new(name="UVMap")
    return done(ob, m, **k)


def lathe(name, outline, m, at=(CX, CY, 0), n=128, a0=0.0, a1=2 * math.pi, **k):
    """Turned about the upright through `at`; `outline` is (radius, height), closed."""
    bm = bmesh.new(); full = abs(a1 - a0 - 2 * math.pi) < 1e-6; cols = n if full else n + 1
    rows = [[bm.verts.new((at[0] + r * math.cos(a0 + (a1 - a0) * i / n), at[1] + r * math.sin(a0 + (a1 - a0) * i / n), at[2] + z)) for i in range(cols)] for r, z in outline]
    L = len(rows)
    for j in range(L):
        p, q = rows[j], rows[(j + 1) % L]
        for i in range(n): bm.faces.new((p[i], p[(i + 1) % cols], q[(i + 1) % cols], q[i]))
    if not full: bm.faces.new([r[0] for r in rows]); bm.faces.new([r[-1] for r in rows][::-1])
    return mesh(name, bm, m, **k)


def box(name, size, at, m, turn=0.0, bevel=.008, tilt=(0, 0)):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1)
    for v in bm.verts: v.co = Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
    ob = mesh(name, bm, m, bevel=bevel, smooth=bevel > 0); ob.location = at; ob.rotation_euler = (tilt[0], tilt[1], turn); return ob


def pole(name, outline, m, at, n=24, **k): return lathe(name, outline, m, at, n, **k)
def on(deg, r, z=0.0):  # degrees from the middle of the wall of charts, to the left as the viewer sees it
    a = math.radians(deg); return (CX + r * math.cos(a), CY + r * math.sin(a), z)


# ---------- the shell ----------
lathe("floor", [(0.001, -.2), (R + .4, -.2), (R + .4, 0), (0.001, 0)], FLOOR)
for r, w in ((2.35, .035), (2.5, .015), (4.02, .05)): lathe("inlay", [(r, -.01), (r + w, -.01), (r + w, .004), (r, .004)], GOLD)
for i in range(24):  # a compass of thin gold rays between the rings
    a = 2 * math.pi * i / 24; long = 1.35 if i % 2 else 1.5; box("ray", (long, .018 if i % 2 else .032, .012), (CX + (2.54 + long / 2) * math.cos(a), CY + (2.54 + long / 2) * math.sin(a), -.002), GOLD, a, 0)
drum = lathe("wall", [(R, -.1), (R + .45, -.1), (R + .45, WALL_H + .3), (R, WALL_H + .3)], WALL)
cut = bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=HOLE + .06, depth=2.4, location=(CX - R - .3, CY, DOOR_Z), rotation=(0, math.pi / 2, 0)); cut = bpy.context.object; cut.data.materials.append(WALL)
b = drum.modifiers.new("hole", "BOOLEAN"); b.object = cut; b.operation = "DIFFERENCE"; bpy.context.view_layer.objects.active = drum; bpy.ops.object.modifier_apply(modifier="hole"); bpy.data.objects.remove(cut)
lathe("base", [(R + .02, 0), (R - .16, 0), (R - .16, .2), (R - .12, .24), (R - .12, .4), (R - .06, .46), (R + .02, .46)], TRIM, a0=-math.radians(158), a1=math.radians(158))
lathe("cornice", [(R + .02, WALL_H - .02), (R - .1, WALL_H), (R - .13, WALL_H + .1), (R - .26, WALL_H + .16), (R - .3, WALL_H + .3), (R + .02, WALL_H + .36)], TRIM)
lathe("band", [(R + .01, WALL_H - .1), (R - .035, WALL_H - .1), (R - .035, WALL_H - .05), (R + .01, WALL_H - .05)], GOLD)
lathe("band", [(R - .3, WALL_H + .22), (R - .325, WALL_H + .22), (R - .325, WALL_H + .28), (R - .3, WALL_H + .28)], GOLD)

# the dome: stone between iron ribs and gold rings, open to the night at the top
EYE = 1.05; Z0 = WALL_H + .32; rise = 3.1; full = R + .02
def curve(t): a = t * math.acos(EYE / full); return full * math.cos(a), Z0 + rise * math.sin(a) / math.sin(math.acos(EYE / full))
steps = [curve(i / 22) for i in range(23)]
lathe("dome", steps + [(r + .3, z + .25) for r, z in reversed(steps)], DOME, n=144)
RIBS = [35.2, -35.2, 68.6, -68.6, 101, -101, 133, -133, 0, 180, 17.6, -17.6]
for d in RIBS:
    a = math.radians(d); path = [curve(i / 22) for i in range(23)]; bm = bmesh.new(); rows = []; w, h = .085, .13
    for i, (r, z) in enumerate(path):
        p, q = path[max(i - 1, 0)], path[min(i + 1, 22)]; t = Vector((q[0] - p[0], q[1] - p[1])).normalized(); n = Vector((-t.y, t.x)); n = -n if n.dot(Vector((r, z - Z0))) > 0 else n
        rows.append([bm.verts.new((CX + (r + n.x * k) * math.cos(a) - s * math.sin(a), CY + (r + n.x * k) * math.sin(a) + s * math.cos(a), z + n.y * k)) for s, k in ((-w, -.02), (-w, h * .6), (-w * .5, h), (w * .5, h), (w, h * .6), (w, -.02))])
    for p, q in zip(rows, rows[1:]):
        for j in range(6): bm.faces.new((p[j], p[(j + 1) % 6], q[(j + 1) % 6], q[j]))
    mesh("rib", bm, IRON)
    for t in (.28, .56, .82):
        r, z = curve(t); pole("boss", [(.001, 0), (.075, 0), (.07, .03), (.035, .055), (.001, .06)], GOLD, (0, 0, 0), 14).matrix_world = (__import__("mathutils").Matrix.Translation((CX + (r - .1) * math.cos(a), CY + (r - .1) * math.sin(a), z - .09)) @ (Vector((-math.cos(a) * r, -math.sin(a) * r, -(z - Z0) * 1.6)).to_track_quat("Z", "Y").to_matrix().to_4x4()))
for t in (.28, .56, .82):
    r, z = curve(t); lathe("ring", [(r + .02, z - .03), (r - .06, z - .05), (r - .06, z + .01), (r + .02, z + .05)], GOLD)
r, z = curve(1); lathe("eye", [(r + .1, z - .16), (r - .1, z - .16), (r - .14, z - .02), (r - .1, z + .2), (r + .1, z + .2)], GOLD)
lathe("sky", [(.001, z + .12), (r, z + .12), (r, z + .16), (.001, z + .16)], SKY, n=64)
for i in range(4): a = math.pi * i / 4; box("bar", (2 * r, .045, .05), (CX, CY, z + .06), IRON, a, .004)

# iron pilasters between the charts, each with a cool lamp in a cage
for d in RIBS[:8]:
    a = math.radians(d); x, y, _ = on(d, R - .06); s = lambda size, z, m, r=R - .06, bv=.012: box("pil", size, (*on(d, r)[:2], z), m, a, bv)
    s((.2, .2, WALL_H - .46), (WALL_H + .46) / 2, IRON); s((.3, .34, .5), .25, IRON); s((.27, .3, .07), .53, GOLD); s((.27, .3, .07), WALL_H - .14, GOLD)
    for z in (1.6, 2.9, 4.2): s((.225, .225, .05), z, GOLD)
    if abs(d) < 90 or abs(d) > 120:
        c = on(d, R - .3, 5.12); pole("lamp", [(.001, -.13), (.05, -.12), (.075, 0), (.05, .12), (.001, .13)], COOL, c, 12)
        pole("cap", [(.001, .13), (.09, .13), (.075, .17), (.02, .23), (.001, .24)], GOLD, c, 16); pole("cup", [(.001, -.2), (.03, -.19), (.085, -.13), (.085, -.11), (.001, -.11)], GOLD, c, 16)
        for i in range(4): q = math.pi / 4 + i * math.pi / 2; box("cage", (.012, .012, .26), (c[0] + .08 * math.cos(q), c[1] + .08 * math.sin(q), c[2]), IRON, q, 0)

# the way in: a steel throat with gold rings
def ring_x(name, outline, m, n=96):
    bm = bmesh.new(); rows = [[bm.verts.new((x, CY + r * math.cos(2 * math.pi * i / n), DOOR_Z + r * math.sin(2 * math.pi * i / n))) for i in range(n)] for r, x in outline]; L = len(rows)
    for j in range(L):
        for i in range(n): bm.faces.new((rows[j][i], rows[j][(i + 1) % n], rows[(j + 1) % L][(i + 1) % n], rows[(j + 1) % L][i]))
    return mesh(name, bm, m)
ring_x("throat", [(HOLE, 6.32), (HOLE + .05, 6.32), (HOLE + .05, 7.72), (HOLE, 7.72)], STEEL)
for x in (6.62, 6.98, 7.34): ring_x("hoop", [(HOLE - .022, x), (HOLE + .01, x), (HOLE + .01, x + .05), (HOLE - .022, x + .05)], GOLD)
ring_x("mouth", [(HOLE, 7.66), (HOLE + .28, 7.52), (HOLE + .28, 7.7), (HOLE + .2, 7.82), (HOLE + .04, 7.86), (HOLE - .02, 7.8)], IRON)

# deposit boxes on the walls beside the way in, seen while coming and going
for side in (-1, 1):
    for i in range(5):
        d = side * (108 + i * 5.1)
        for j in range(7): x, y, z = on(d, R - .035, .78 + j * .44); box("safe", (.07, .37, .4), (x, y, z), STEEL, math.radians(d), .012); x, y, z = on(d, R - .085, .78 + j * .44); box("knob", (.03, .05, .05), (x, y, z), GOLD, math.radians(d), .01)

# ---------- the counter ----------
BX, BY = 14.45, CY  # where the banker stands; its top is as high as the table in the hall, .80
span = math.radians(66); a0, a1 = math.pi - span, math.pi + span
def desk(name, outline, m, n=48, **k): return lathe(name, outline, m, (BX, BY, 0), n, a0, a1, **k)
desk("front", [(1.24, .1), (1.28, .1), (1.28, .73), (1.24, .73)], OAK, bevel=.006); desk("foot", [(1.2, 0), (1.34, 0), (1.34, .1), (1.3, .13), (1.2, .13)], IRON); desk("back", [(.8, .08), (.84, .08), (.84, .73), (.8, .73)], OAK)
desk("top", [(.72, .73), (1.36, .73), (1.39, .75), (1.39, .78), (1.36, .80), (.72, .80), (.7, .78), (.7, .75)], OAK); desk("felt", [(.8, .797), (1.22, .797), (1.22, .803), (.8, .803)], FELT)
desk("rail", [(1.385, .75), (1.405, .755), (1.405, .775), (1.385, .78)], GOLD); desk("line", [(1.225, .80), (1.24, .80), (1.24, .806), (1.225, .806)], GOLD); desk("line", [(1.28, .62), (1.292, .62), (1.292, .645), (1.28, .645)], GOLD); desk("line", [(1.28, .2), (1.292, .2), (1.292, .23), (1.28, .23)], GOLD)
for e in (a0, a1):
    for r in (1.02,): box("end", (.62, .06, .71), (BX + r * math.cos(e), BY + r * math.sin(e), .375), OAK, e, .008)
for i in range(9):  # iron straps and a gold stud on every panel
    a = a0 + (a1 - a0) * i / 8; box("strap", (.03, .05, .52), (BX + 1.29 * math.cos(a), BY + 1.29 * math.sin(a), .42), IRON, a, .006)
    if i < 8:
        a += (a1 - a0) / 16; o = pole("stud", [(.001, 0), (.055, 0), (.05, .02), (.02, .035), (.001, .036)], GOLD, (0, 0, 0), 20); o.matrix_world = __import__("mathutils").Matrix.Translation((BX + 1.28 * math.cos(a), BY + 1.28 * math.sin(a), .425)) @ Vector((math.cos(a), math.sin(a), 0)).to_track_quat("Z", "Y").to_matrix().to_4x4()
for s in (-1, 1):  # two brass lamps at its ends
    a = math.pi + s * math.radians(57); x, y = BX + 1.08 * math.cos(a), BY + 1.08 * math.sin(a)
    pole("lampfoot", [(.001, 0.800), (.09, 0.800), (.085, 0.825), (.03, 0.840), (.014, 0.860), (.014, 1.110), (.02, 1.130), (.001, 1.135)], GOLD, (x, y, 0), 24)
    pole("bulb", [(.001, 1.125), (.03, 1.135), (.045, 1.170), (.03, 1.205), (.001, 1.215)], WARM, (x, y, 0), 16)
    pole("shade", [(.14, 1.135), (.05, 1.250), (.02, 1.270), (.001, 1.275), (.001, 1.265), (.045, 1.240), (.134, 1.135)], STEEL, (x, y, 0), 32)

# ---------- treasure at the feet of the side walls ----------
def bar(x, y, z, turn):
    bm = bmesh.new(); L, W, H = .25, .085, .055; vs = [bm.verts.new((sx * L / 2 * k, sy * W / 2 * k2, zz)) for zz, k, k2 in ((0, 1, 1), (H, .93, .78)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    for f in ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)): bm.faces.new([vs[i] for i in f])
    o = mesh("ingot", bm, GOLD, bevel=.006); o.location = (x, y, z); o.rotation_euler.z = turn
def stack(deg, r, layers, across):
    x, y, _ = on(deg, r); t = math.radians(deg)
    for k in range(layers):
        cross = k % 2; n = across - k // 2
        for i in range(n):
            o = (i - (n - 1) / 2) * .098; q = t + (math.pi / 2 if cross else 0); lx = -math.sin(q) * o; ly = math.cos(q) * o
            for e in ((-.13, .13) if n > 2 and not cross else (0,)): bar(x + lx + math.cos(q) * e, y + ly + math.sin(q) * e, k * .057, q + random.uniform(-.03, .03))
def coins(deg, r, n):
    x, y, _ = on(deg, r)
    for i in range(n):
        px, py, h = x + random.uniform(-.2, .2), y + random.uniform(-.2, .2), random.randint(3, 11)
        pole("coins", [(.001, 0), (.026, 0), (.026, h * .0062), (.001, h * .0062)], GOLD, (px, py, 0), 14)
def chest(deg, r):
    x, y, _ = on(deg, r); t = math.radians(deg); c, s = math.cos(t), math.sin(t); put = lambda name, size, dx, dy, z, m, tilt=(0, 0): box(name, size, (x + dx * c - dy * s, y + dx * s + dy * c, z), m, t, .008, tilt)
    put("chest", (.42, .7, .32), 0, 0, .18, OAK); put("heap", (.36, .62, .06), 0, 0, .35, GOLD)
    for dy in (-.24, 0, .24): put("hoop", (.44, .05, .34), 0, dy, .18, IRON)
    put("lid", (.06, .7, .36), .26, 0, .5, OAK, (0, .25)); [put("hoop", (.07, .05, .37), .26, dy, .5, IRON, (0, .25)) for dy in (-.24, .24)]; put("lock", (.03, .1, .12), -.22, 0, .27, GOLD)
    for _ in range(46):
        a, b = random.uniform(-.16, .16), random.uniform(-.29, .29); o = pole("coin", [(.001, 0), (.026, 0), (.026, .006), (.001, .006)], GOLD, (0, 0, 0), 12); o.location = (x + a * c - b * s, y + a * s + b * c, .38 + random.uniform(0, .035) * (1 - abs(b) / .3)); o.rotation_euler = (random.uniform(-.7, .7), random.uniform(-.7, .7), 0)
stack(43, 3.95, 5, 5); stack(58, 3.85, 3, 4); coins(50, 3.75, 9); chest(-45, 3.92); stack(-59, 3.85, 4, 4); coins(-53, 3.6, 10)


# ---------- join, map, light ----------
room = [o for o in bpy.data.objects if o.type == "MESH"]; bpy.ops.object.select_all(action="DESELECT")
for o in room: o.select_set(True)
bpy.context.view_layer.objects.active = room[0]; print("PARTS", len(room), bpy.ops.object.convert(target="MESH")); left = [o for o in bpy.data.objects if o.type == "MESH"]; bpy.context.view_layer.objects.active = left[0]
for o in left: o.select_set(True)
print(bpy.ops.object.transform_apply(location=True, rotation=True, scale=True), bpy.ops.object.join()); room = [o for o in bpy.data.objects if o.type == "MESH"]; print("LEFT", len(room)); room = room[0]; room.name = room.data.name = "Treasury"
me = room.data; uv = me.uv_layers["UVMap"].data; names = [m.name for m in me.materials]
for p in me.polygons:  # stone courses run level round the wall and rings run round the floor
    n = names[p.material_index]; c0 = me.vertices[me.loops[p.loop_start].vertex_index].co; a0_ = math.atan2(c0.y - CY, c0.x - CX)
    for li in p.loop_indices:
        c = me.vertices[me.loops[li].vertex_index].co; x, y = c.x - CX, c.y - CY; a = math.atan2(y, x); a += 2 * math.pi if a - a0_ < -math.pi else -2 * math.pi if a - a0_ > math.pi else 0
        if n in ("wall", "vault", "trim") : uv[li].uv = (a * R, c.z if n != "vault" else c.z + (R - math.hypot(x, y)) * .7)
        elif n == "oak": uv[li].uv = (c.z * 1.02, math.atan2(c.y - BY, c.x - BX) * 1.3) if c.x > 12.8 else (c.x + c.y, c.z)
        else: uv[li].uv = (c.x, c.y)
print("TRIS", sum(len(p.vertices) - 2 for p in me.polygons))


def light(kind, at, watts, color, **k):
    l = bpy.data.lights.new("l", kind); l.energy = watts; l.color = color
    for a, b in k.items(): setattr(l, a, b)
    o = bpy.data.objects.new("l", l); o.location = at; col.objects.link(o); return o
light("AREA", (CX, CY, Z0 + rise - .3), 560, (.34, .58, 1), shape="DISK", size=1.7).data.spread = math.radians(120)
for d in (35.2, -35.2, 68.6, -68.6, 133, -133): light("POINT", on(d, R - .5, 5.1), 26, (.36, .62, 1), shadow_soft_size=.1)
for i in range(16): light("POINT", on(i * 22.5, R - .16, WALL_H + .48), 9, (1, .66, .28), shadow_soft_size=.08)  # a hidden warm rim behind the cornice
for s in (-1, 1): a = math.pi + s * math.radians(57); light("POINT", (BX + 1.08 * math.cos(a), BY + 1.08 * math.sin(a), 1.15), 13, (1, .58, .24), shadow_soft_size=.05)
light("POINT", (BX - .5, BY, 3.4), 34, (1, .66, .36), shadow_soft_size=.5)
light("AREA", (CX - R + .4, CY, 4.6), 46, (.5, .66, 1), shape="DISK", size=2.4).rotation_euler = (0, math.radians(-68), 0)
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = (.004, .006, .01, 1)
sc.render.engine = "CYCLES"; sc.cycles.samples = SAMPLES; sc.cycles.max_bounces = 5; sc.cycles.diffuse_bounces = 4
try:
    p = bpy.context.preferences.addons["cycles"].preferences; p.compute_device_type = "OPTIX"; p.get_devices()
    for d in p.devices: d.use = d.type == "OPTIX"
    sc.cycles.device = "GPU"
except Exception as e: print("CPU bake:", e)
t = time.time(); lm = me.uv_layers.new(name="Light"); me.uv_layers.active = lm
bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT"); bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=2.5 / SIZE, margin_method="FRACTION", area_weight=0); bpy.ops.object.mode_set(mode="OBJECT")
img = bpy.data.images.new("light", SIZE, SIZE, float_buffer=True, alpha=False)
for m in me.materials: n = m.node_tree.nodes.new("ShaderNodeTexImage"); n.image = img; m.node_tree.nodes.active = n
sc.render.bake.use_pass_color = False; sc.render.bake.margin = 5
bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT"}, use_clear=True)
a = np.empty(SIZE * SIZE * 4, np.float32); img.pixels.foreach_get(a); a = a.reshape(SIZE, SIZE, 4)[::-1, :, :3]; np.save(os.path.join(OUT, "light_vault.npy"), a.astype(np.float16)); print("BAKED", round(time.time() - t), "s mean", a.mean(), "p99", np.percentile(a, 99))
me.uv_layers.active = me.uv_layers["UVMap"]; me.uv_layers["UVMap"].active_render = True
for m in bpy.data.materials:
    for n in [n for n in m.node_tree.nodes if n.type == "TEX_IMAGE"]: m.node_tree.nodes.remove(n)
me.color_attributes.active_color = me.color_attributes["tint"]
bpy.ops.object.select_all(action="DESELECT"); room.select_set(True)
bpy.ops.export_scene.gltf(filepath=os.path.join(ROOT, "frontend/public/models/vault.glb"), use_selection=True, export_format="GLB", export_yup=True, export_vertex_color="ACTIVE", export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6, export_draco_position_quantization=15, export_draco_texcoord_quantization=14)
if "--look" in args:  # a picture of it, for a quick look without the browser
    cam = bpy.data.cameras.new("c"); co = bpy.data.objects.new("c", cam); col.objects.link(co); co.location = (8.7, CY, 2.75); co.rotation_euler = (math.pi / 2, 0, -math.pi / 2); cam.sensor_fit = "VERTICAL"; cam.angle = math.radians(50); sc.camera = co
    sc.render.resolution_x, sc.render.resolution_y = 1280, 720; sc.cycles.samples = 48; sc.cycles.use_denoising = True; sc.view_settings.view_transform = "AgX"; sc.view_settings.exposure = .6; sc.render.filepath = os.path.join(OUT, "vault.png"); bpy.ops.render.render(write_still=True)
print("EXPORTED")
