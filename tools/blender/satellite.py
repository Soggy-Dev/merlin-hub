"""Models the satellite Grok welds, on its work stand.  blender -b -P tools/blender/satellite.py
Writes frontend/public/models/satellite.glb. Metres, as it stands on the table: x along the wings, y (in the scene) up from the table, and the seam that is welded on the side of -z, where Grok sits.
Moving parts: Base (stands still), Turn (the rest, about the upright), WingL and WingR (hinged on the body), Seam (what the torch heats). Soft shadows are baked into the vertex colours.
"""
import math, os, random
import bpy, bmesh
from mathutils import Matrix, Vector
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")); random.seed(5); tau = 2 * math.pi
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene; col = sc.collection
MATS = {n: bpy.data.materials.new(n) for n in ("foil", "metal", "paint", "cells", "bead")}
SILVER, IRON, BRASS, COPPER = (.62, .65, .68), (.07, .075, .085), (.62, .42, .16), (.6, .27, .12)
W, Z0, Z1, DEEP = .096, .125, .325, .082  # the body: half as wide, its foot and its top, half as deep


def solid(bm, m, color=(1, 1, 1), bevel=0.0, seg=2, smooth=35):
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); me = bpy.data.meshes.new(m); bm.to_mesh(me); bm.free(); ob = bpy.data.objects.new(m, me); col.objects.link(ob); me.materials.append(MATS[m])
    if not me.uv_layers: me.uv_layers.new(name="UVMap")
    if bevel:
        b = ob.modifiers.new("b", "BEVEL"); b.width = bevel; b.segments = seg; b.limit_method = "ANGLE"; b.angle_limit = math.radians(35); bpy.context.view_layer.objects.active = ob; bpy.ops.object.modifier_apply(modifier="b"); me = ob.data
    for p in me.polygons: p.use_smooth = smooth > 0
    if smooth: me.set_sharp_from_angle(angle=math.radians(smooth))
    a = me.color_attributes.new("Color", "FLOAT_COLOR", "POINT"); a.data.foreach_set("color", [*color, 1.0] * len(me.vertices)); return ob


def box(lo, hi, m, color=(1, 1, 1), bevel=.0012, turn=None, at=None):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1); c = [(a + b) / 2 for a, b in zip(lo, hi)]; s = [b - a for a, b in zip(lo, hi)]
    for v in bm.verts: v.co = Vector((v.co[i] * s[i] + c[i] for i in range(3)))
    if turn: bmesh.ops.transform(bm, matrix=Matrix.Translation(at) @ turn @ Matrix.Translation(-Vector(at)), verts=bm.verts)
    return solid(bm, m, color, bevel)


def rod(a, b, r, color=SILVER, m="metal", n=16, r2=None, bevel=.0008):
    a, b = Vector(a), Vector(b); d = b - a; bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=n, radius1=r, radius2=r if r2 is None else r2, depth=d.length)
    bmesh.ops.transform(bm, matrix=Matrix.Translation((a + b) / 2) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4(), verts=bm.verts); return solid(bm, m, color, bevel, 1)


def turned(outline, color=SILVER, n=48, at=(0, 0, 0), look=(0, 0, 1), m="metal"):
    bm = bmesh.new(); rows = [[bm.verts.new((r * math.cos(tau * i / n), r * math.sin(tau * i / n), z)) for i in range(n)] if r > 1e-6 else [bm.verts.new((0, 0, z))] for r, z in outline]
    for p, q in zip(rows, rows[1:]):
        for i in range(n):
            j = (i + 1) % n; f = [p[i % len(p)], p[j % len(p)], q[j % len(q)], q[i % len(q)]]; f = [v for t, v in enumerate(f) if v not in f[:t]]
            if len(f) > 2: bm.faces.new(f)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(at) @ Vector(look).to_track_quat("Z", "Y").to_matrix().to_4x4(), verts=bm.verts); return solid(bm, m, color)


def wire(points, r, color, m="paint"):
    cu = bpy.data.curves.new("wire", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = r; cu.bevel_resolution = 2; cu.resolution_u = 6; s = cu.splines.new("BEZIER"); s.bezier_points.add(len(points) - 1)
    for p, c in zip(s.bezier_points, points): p.co = c; p.handle_left_type = p.handle_right_type = "AUTO"
    ob = bpy.data.objects.new("wire", cu); col.objects.link(ob); bm = bmesh.new(); bm.from_mesh(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()); bpy.data.objects.remove(ob); return solid(bm, m, color)


def foil(o, u, v, n, deep=.0032):
    """A sheet of foil laid over a face: `o` a corner, `u` and `v` its sides, `n` outward. Creased where it was folded, and drawn tight at its edge."""
    o, u, v, n = map(Vector, (o, u, v, n)); a, b = max(6, round(u.length / .0052)), max(6, round(v.length / .0052)); folds = [(random.random() * u.length, random.random() * v.length, random.uniform(0, math.pi), random.uniform(.35, 1), random.uniform(.010, .026)) for _ in range(16)]
    def high(x, y):
        h = 0
        for cx, cy, t, s, w in folds: d = (x - cx) * math.cos(t) + (y - cy) * math.sin(t); along = abs((y - cy) * math.cos(t) - (x - cx) * math.sin(t)); h += s * max(0, 1 - abs(d) / w) * max(0, 1 - along / .07)
        return h
    bm = bmesh.new(); g = [[None] * (b + 1) for _ in range(a + 1)]
    for i in range(a + 1):
        for j in range(b + 1):
            s, t = i / a, j / b; x, y = s * u.length, t * v.length; edge = min(1, min(x, u.length - x, y, v.length - y) / .010); g[i][j] = bm.verts.new(o + u * s + v * t + n * (deep * edge * (.35 * high(x, y) + .25 * random.random() + .25)))
    for i in range(a):
        for j in range(b):
            q = (g[i][j], g[i + 1][j], g[i + 1][j + 1], g[i][j + 1]); [bm.faces.new((q[k], q[l], q[r])) for k, l, r in (((0, 1, 2), (0, 2, 3)) if (i + j) % 2 else ((0, 1, 3), (1, 2, 3)))]
    s = solid(bm, "foil", (1, 1, 1), smooth=16); return s


def bolt(x, y, z, look, r=.0022, color=SILVER): return turned([(0, .0016), (.6 * r, .0014), (r, .0004), (r, -.001)], color, 8, (x, y, z), look)


# ---------- the stand ----------
base = [turned([(0, 0), (.108, 0), (.112, .003), (.112, .010), (.106, .016), (.092, .019), (.088, .0225), (0, .0225)], IRON, 72), turned([(.0885, .0215), (.0885, .0245), (.081, .0245), (.081, .0215)], BRASS, 72)]
for k in range(36): a = tau * k / 36; base.append(box((.093, -.0004, .0178), (.099 if k % 3 else .103, .0004, .0184), "metal", BRASS, 0, Matrix.Rotation(a, 4, "Z"), (0, 0, 0)))
for k in range(4): a = tau * (k + .5) / 4; base.append(bolt(.1 * math.cos(a), .1 * math.sin(a), .0165, (0, 0, 1), .0055, SILVER))
turn = [turned([(0, .0235), (.074, .0235), (.077, .026), (.077, .034), (.074, .0365), (.03, .038), (.024, .043), (.0175, .05), (.0175, .078), (.024, .084), (.03, .088), (0, .088)], IRON, 64)]
for k in range(48): a = tau * k / 48; turn.append(rod((.0772 * math.cos(a), .0772 * math.sin(a), .0268), (.0772 * math.cos(a), .0772 * math.sin(a), .0332), .0016, BRASS, n=6, bevel=0))
turn += [turned([(.0185, .058), (.0215, .058), (.0215, .066), (.0185, .066)], BRASS, 32), rod((0, .02, .062), (0, .046, .062), .004, BRASS), rod((-.013, .046, .062), (.013, .046, .062), .0032, BRASS)]
turn += [box((-.088, -.012, .088), (.088, .012, .097), "metal", IRON, .002), box((-.012, -.074, .088), (.012, .074, .097), "metal", IRON, .002)]
for sx, sy, dx, dy in ((1, 0, 0, 1), (-1, 0, 0, 1), (0, 1, 1, 0), (0, -1, 1, 0)):  # four padded jaws hold the body by its foot
    x, y = sx * (W + .010), sy * (DEEP + .010); w = .012; bx, by = (w * dx + .005 * abs(sx)), (w * dy + .005 * abs(sy))
    turn += [box((min(x * .75, x) - (w * dx), min(y * .75, y) - (w * dy), .088), (max(x * .75, x) + (w * dx), max(y * .75, y) + (w * dy), .097), "metal", IRON, .0015), box((x - bx, y - by, .088), (x + bx, y + by, .150), "metal", IRON, .002)]
    turn += [box((x - sx * .0075 - w * .8 * dx - .0025 * abs(sx), y - sy * .0075 - w * .8 * dy - .0025 * abs(sy), .130), (x - sx * .0075 + w * .8 * dx + .0025 * abs(sx), y - sy * .0075 + w * .8 * dy + .0025 * abs(sy), .148), "paint", (.35, .03, .02), .001)]
    turn += [rod((x, y, .139), (x + sx * .020, y + sy * .020, .139), .0032, BRASS), rod((x + sx * .020, y + sy * .020, .139), (x + sx * .027, y + sy * .027, .139), .0085, BRASS, n=12)]
# ---------- the body: a frame of silver bars with foil between them ----------
B = .0045; X, Y = W - B, DEEP - B
for x in (-X, X):
    for y in (-Y, Y): turn.append(box((x - B, y - B, Z0), (x + B, y + B, Z1), "metal", SILVER, .0012))
for z in (Z0 + B, .232, Z1 - B):
    for s in (-1, 1): turn += [box((-X, s * Y - B, z - B), (X, s * Y + B, z + B), "metal", SILVER, .0012), box((s * X - B, -Y, z - B), (s * X + B, Y, z + B), "metal", SILVER, .0012)]
turn += [box((-X, -Y, Z0 + .002), (X, Y, Z0 + .006), "metal", IRON, 0), box((-X + .002, -Y + .002, Z0 + .006), (X - .002, Y - .002, Z1 - .009), "paint", (.03, .025, .02), 0)]
for s in (-1, 1):
    for k in range(7):
        x = -X + 2 * X * (k + .5) / 7; turn += [bolt(x, s * DEEP, z, (0, s, 0)) for z in (Z0 + B, .232)]
    for k in range(6):
        y = -Y + 2 * Y * (k + .5) / 6; turn += [bolt(s * W, y, z, (s, 0, 0)) for z in (Z0 + B, .232, Z1 - B)]
    for a, b in ((Z0 + .009, .2275), (.2365, Z1 - .009)):
        if s < 0 or a > .2: pass
        turn.append(foil((s * X, -Y + .0045, a), (0, 2 * Y - .009, 0), (0, 0, b - a), (s, 0, 0)))
    turn.append(foil((-X + .0045, s * Y, Z0 + .009), (2 * X - .009, 0, 0), (0, 0, .2275 - Z0 - .009), (0, s, 0)))  # the lower half in foil,
    turn += [box((-.003, s * Y - .003, Z0), (.003, s * Y + .0035, .232), "metal", SILVER, .0008), foil((-X + .0045 if s > 0 else .034, s * Y, .2365), (.052, 0, 0), (0, 0, Z1 - .009 - .2365), (0, s, 0))]
    # and beside it, above, an open bay: a board, boxes and the wiring that is still to be closed in
    lo, hi = (-.030, .0868) if s > 0 else (-.0868, .030); y = s * (Y - .010); turn += [box((lo, y - .001, .238), (hi, y + .001, .314), "paint", (.03, .16, .08), 0), box((min(lo, hi) - .004 if s > 0 else hi, s * Y - .003, .236), (min(lo, hi) if s > 0 else hi + .004, s * Y + .004, .317), "metal", SILVER, .0008)]
    mid = (lo + hi) / 2
    for k, (dx, z, w, h, c) in enumerate(((-.036, .300, .012, .009, (.02, .02, .025)), (-.008, .302, .010, .007, (.5, .5, .52)), (.026, .297, .016, .011, (.02, .02, .025)), (.030, .252, .012, .009, (.45, .30, .08)), (-.034, .250, .013, .007, (.02, .02, .025)))): turn.append(box((mid + dx - w, y - .006 if s < 0 else y, z - h), (mid + dx + w, y if s < 0 else y + .006, z + h), "paint", c, .001))
    for k, c in enumerate(((.55, .03, .02), (.62, .42, .03), (.03, .12, .5), (.5, .5, .48), (.03, .35, .12), (.55, .2, .02), (.03, .03, .035))):
        x = mid - .036 + .0115 * k; dy = s * random.uniform(.008, .015); turn.append(wire([(x, y + s * .003, .295), (x + random.uniform(-.006, .006), y + dy, .283), (x + random.uniform(-.012, .012), y + dy * 1.1, .266), (x + random.uniform(-.008, .008), y + s * .003, .250)], .0015, c))
    turn += [wire([(mid - .044, y + s * .008, .276), (mid - .012, y + s * .013, .272), (mid + .02, y + s * .012, .277), (mid + .046, y + s * .006, .273)], .0026, (.03, .03, .035)), rod((mid + .004, y + s * .0125, .2685), (mid + .004, y + s * .0125, .2795), .0040, (.7, .7, .68), "paint", 10)]
# the top: foil round a plate, and the seam
top = Z1; turn += [foil((-X + .0045, -Y + .0045, top - .004), (2 * X - .009, 0, 0), (0, Y + .034, 0), (0, 0, 1)), box((-X, .0475, top - .009), (X, DEEP - .0005, top + .0012), "metal", SILVER, .0012), box((-.040, -.062, top - .002), (.040, .012, top + .006), "metal", IRON, .002)]
for x in (-.034, .034):
    for y in (-.056, .006): turn.append(bolt(x, y, top + .006, (0, 0, 1), .0028))
bm = bmesh.new()  # the bead: small scales, one over the next, as a weld is laid
for k in range(58):
    x = -.084 + .168 * k / 57; m_ = Matrix.Translation((x, .0475, top + .0008)) @ Matrix.Rotation(.45, 4, "Y") @ Matrix.Diagonal((.0026, .0040, .0017, 1)); bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=1, matrix=m_)
seam = [solid(bm, "bead", (.6, .61, .63))]
# ---------- the dish on its mount, with the feed held before it ----------
look = Vector((.30, -.46, .84)).normalized(); foot = Vector((0, -.034, top + .006)); hub = foot + Vector((0, 0, .030)); R, F = .066, .052
turn += [turned([(0, .012), (.017, .012), (.019, .009), (.019, 0), (0, 0)], SILVER, 32, foot), rod(foot + Vector((-.010, 0, .008)), hub + Vector((-.010, 0, .004)), .0035), rod(foot + Vector((.010, 0, .008)), hub + Vector((.010, 0, .004)), .0035), rod(hub + Vector((-.015, 0, 0)), hub + Vector((.015, 0, 0)), .0048, BRASS)]
bowl = [(R * k / 14, (R * k / 14) ** 2 / (4 * F)) for k in range(15)]; dish = hub + look * .012
turn += [turned(bowl + [(R + .0016, bowl[-1][1] + .0006), (R + .0012, bowl[-1][1] - .0012)] + [(r, z - .0022) for r, z in bowl[::-1]], (.80, .80, .78), 56, dish, look, "paint"), turned([(0, -.012), (.011, -.012), (.014, -.002), (.020, .0005)], SILVER, 24, dish, look)]
side = look.orthogonal().normalized(); up = look.cross(side); focus = dish + look * F
for k in range(3): a = tau * k / 3 + .4; d_ = side * math.cos(a) + up * math.sin(a); turn.append(rod(dish + d_ * R * .86 + look * (R * .86) ** 2 / (4 * F), focus + d_ * .004, .0013, SILVER, n=8, bevel=0))
turn += [turned([(0, -.010), (.0045, -.010), (.0075, 0), (.0075, .006), (.004, .010), (0, .010)], BRASS, 20, focus, look)]
for r in (.033, .052): turn.append(turned([(r - .0005, r * r / (4 * F) + .0002), (r, r * r / (4 * F) + .0009), (r + .0005, r * r / (4 * F) + .0002)], (.45, .45, .44), 48, dish, look, "paint"))
# ---------- antennas, a star camera and the small engines ----------
turn += [rod((.070, -.055, top), (.070, -.055, top + .012), .0045, BRASS), rod((.070, -.055, top + .012), (.080, -.070, top + .130), .0013, SILVER, n=8, r2=.0007, bevel=0), turned([(0, .0028), (.002, .002), (.0028, 0), (.002, -.002), (0, -.0028)], (.6, .05, .03), 10, (.080, -.070, top + .131), m="paint")]
turn += [rod((-.070, -.050, top), (-.070, -.050, top + .010), .006, IRON)]; h = []
for k in range(64): a = tau * k / 12; h.append((-.070 + .0085 * math.cos(a), -.050 + .0085 * math.sin(a), top + .012 + .0009 * k))
turn += [wire(h[::2], .0011, COPPER, "metal"), rod((-.070, -.050, top + .01), (-.070, -.050, top + .072), .0016, (.7, .7, .68), "paint", 8)]
turn += [box((.052, .010, top - .002), (.082, .034, top + .014), "metal", IRON, .002), rod((.067, .034, top + .006), (.067, .042, top + .006), .0068, SILVER), rod((.067, .042, top + .006), (.067, .0425, top + .006), .0050, (.02, .04, .10), "paint", bevel=0)]
for sx in (-1, 1):
    for sy in (-1, 1):
        x, y = sx * (W - .016), sy * (DEEP - .016); out = Vector((sx * .5, sy * .5, -.72)).normalized(); p = Vector((x, y, Z0 - .001)); turn += [turned([(0, .008), (.0075, .008), (.0085, .005), (.0085, -.001), (0, -.001)], IRON, 16, p + Vector((0, 0, -.006))), turned([(.0025, 0), (.0035, .003), (.0065, .010), (.0092, .018), (.0084, .018), (.0055, .010), (.002, .003)], COPPER, 24, p + out * .003 + Vector((0, 0, -.004)), out)]
for s in (-1, 1): turn += [wire([(s * .030, .008, top + .004), (s * .052, -.012, top + .008), (s * .076, -.016, top + .006), (s * (W - .002), -.018, top - .004), (s * (W + .006), -.016, .288)], .0019, c) for c in ((.55, .03, .02) if s > 0 else (.03, .12, .5),)] + [wire([(s * .030, .002, top + .004), (s * .054, -.022, top + .007), (s * .078, -.023, top + .005), (s * (W - .002), -.024, top - .004), (s * (W + .006), -.022, .288)], .0019, (.62, .42, .03))]
# ---------- a wing: two panels in a frame, on a hinge at the body ----------
def wing(s):
    o = []; hx = s * (W + .010); z = .276; o += [rod((hx, y - .009, z), (hx, y + .009, z), .0055, BRASS, n=20) for y in (-.034, .034)] + [rod((hx, y, z), (hx + s * .026, y * .55, z), .0032, SILVER) for y in (-.034, .034)]
    for y in (-.034, .034): turn.append(box((min(s * W, hx) - .001, y - .015, z - .006), (max(s * W, hx) + .001, y - .0095, z + .006), "metal", SILVER, .001)); turn.append(box((min(s * W, hx) - .001, y + .0095, z - .006), (max(s * W, hx) + .001, y + .015, z + .006), "metal", SILVER, .001)); turn.append(rod((hx, y - .0165, z), (hx, y + .0165, z), .0022, SILVER, n=10))
    for k in range(2):
        a, b = W + .034 + .137 * k, W + .034 + .137 * k + .130; lo, hi = sorted((s * a, s * b)); w = .064
        o += [box((lo, -w, z - .003), (hi, -w + .004, z + .003), "metal", SILVER, .0008), box((lo, w - .004, z - .003), (hi, w, z + .003), "metal", SILVER, .0008), box((lo, -w, z - .003), (lo + .004, w, z + .003), "metal", SILVER, .0008), box((hi - .004, -w, z - .003), (hi, w, z + .003), "metal", SILVER, .0008)]
        bm = bmesh.new(); uv = bm.loops.layers.uv.new("UVMap")
        for zz in (.0016, -.0016):
            q = [bm.verts.new((x, y, z + zz)) for x, y in ((lo + .003, -w + .003), (hi - .003, -w + .003), (hi - .003, w - .003), (lo + .003, w - .003))]; f = bm.faces.new(q if zz > 0 else q[::-1])
            for l in f.loops: l[uv].uv = ((l.vert.co.x - lo) / (hi - lo), (l.vert.co.y + w) / (2 * w))
        o.append(solid(bm, "cells", (1, 1, 1)))
        if k: o += [rod((s * (a - .0035), y - .010, z), (s * (a - .0035), y + .010, z), .0036, BRASS, n=14) for y in (-.040, .040)]
        else: o += [rod((s * (a - .008), -.024, z), (s * (a + .002), -.024, z), .003, SILVER), rod((s * (a - .008), .024, z), (s * (a + .002), .024, z), .003, SILVER), box((min(s * (a - .012), s * (a - .004)), -.03, z - .003), (max(s * (a - .012), s * (a - .004)), .03, z + .003), "metal", SILVER, .001)]
        o.append(wire([(s * (a + .004), -.052, z - .004), (s * (a + .05), -.055, z - .0055), (s * (a + .09), -.052, z - .005), (s * (b - .004), -.055, z - .004)], .0012, (.55, .03, .02)))
    return o


wings = {s: wing(s) for s in (-1, 1)}
def merge(obs, name, at=(0, 0, 0)):
    bpy.ops.object.select_all(action="DESELECT"); [o.select_set(True) for o in obs]; bpy.context.view_layer.objects.active = obs[0]; bpy.ops.object.join(); o = bpy.context.object; o.name = name; o.data.transform(Matrix.Translation(-Vector(at))); o.location = at; return o


parts = [merge(base, "Base"), merge(turn, "Turn"), merge(seam, "Seam"), merge(wings[-1], "WingL", (-(W + .010), 0, .276)), merge(wings[1], "WingR", (W + .010, 0, .276))]
# ---------- soft shadows, into the colours ----------
sc.render.engine = "CYCLES"; sc.cycles.samples = 48; sc.world = bpy.data.worlds.new("w"); sc.world.light_settings.distance = .06
bpy.ops.mesh.primitive_plane_add(size=2, location=(0, 0, 0)); floor = bpy.context.object
for o in parts:
    me = o.data; ao = me.color_attributes.new("AO", "FLOAT_COLOR", "POINT"); me.color_attributes.active_color = ao; bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o; bpy.ops.object.bake(type="AO", target="VERTEX_COLORS")
    a, c = me.color_attributes["AO"], me.color_attributes["Color"]
    for x, y in zip(a.data, c.data): k = .22 + .78 * min(1, x.color[0] * 1.08); y.color = (*[v * k for v in y.color[:3]], 1)
    me.color_attributes.remove(a); me.color_attributes.active_color = me.color_attributes["Color"]
bpy.data.objects.remove(floor); print("TRIS", {o.name: sum(len(p.vertices) - 2 for p in o.data.polygons) for o in parts}); print("BOX", {o.name: [round(v, 3) for v in o.dimensions] for o in parts})
bpy.ops.object.select_all(action="DESELECT"); [o.select_set(True) for o in parts]
bpy.ops.export_scene.gltf(filepath=os.path.join(ROOT, "frontend/public/models/satellite.glb"), use_selection=True, export_format="GLB", export_yup=True, export_vertex_color="ACTIVE", export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6, export_draco_position_quantization=14)
print("EXPORTED")
