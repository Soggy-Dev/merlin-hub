"""Models the blank figure every agent starts with, the ledger, the raven and some furniture, and exports each to frontend/public/models/<name>.glb.
Characters of your own go in local/characters.py, which Git ignores; they are written to frontend/public/models/mine/. guest() below is the example to start from.
blender -b -P tools/blender/characters.py -- <render dir> [names...]
Local space: metres, origin on the floor under the chair, facing -Y. Seat top .60, table top .80 with its edge at y = -.55.
Each file has separate parts (Body, Head, ArmL, ArmR, Eyes) with sensible pivots; the robed and armoured ones add Chest, Mark, ForeL/R, HandL/R and a Scythe, Staff or Flag; the ledger has Body, Glow and Cover. HallCharacters.tsx animates them.
"""
import json, math, os, random, re, sys
import bpy, bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
args = sys.argv[sys.argv.index("--") + 1:]
OUT, WANT = args[0], args[1:]
random.seed(7); FINE = 5  # steps in a rounded edge


def mat(name, color, rough=.6, metal=0., glow=None, power=1., sheen=0., coat=0.):
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"].inputs
    b["Base Color"].default_value = (*color, 1); b["Roughness"].default_value = rough; b["Metallic"].default_value = metal
    if glow: b["Emission Color"].default_value = (*glow, 1); b["Emission Strength"].default_value = power
    if sheen: b["Sheen Weight"].default_value = sheen; b["Sheen Roughness"].default_value = .45
    if coat: b["Coat Weight"].default_value = coat; b["Coat Roughness"].default_value = .2
    return m


def link(me, name, m, smooth=True, sub=0, bevel=0., solid=0.):
    ob = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(ob); ob.data.materials.append(m)
    if solid: k = ob.modifiers.new("t", "SOLIDIFY"); k.thickness = solid; k.offset = 0
    if bevel: k = ob.modifiers.new("b", "BEVEL"); k.width = bevel; k.segments = 4; k.limit_method = "ANGLE"; k.angle_limit = .6
    if sub: k = ob.modifiers.new("s", "SUBSURF"); k.levels = k.render_levels = sub
    for p in me.polygons: p.use_smooth = smooth
    return ob


def rbox(size, loc, m, bevel=.03, rot=(0, 0, 0), cuts=3):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1); bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=FINE, profile=.5, affect="EDGES")
    bmesh.ops.subdivide_edges(bm, edges=[e for e in bm.edges if e.calc_length() > .09], cuts=cuts, use_grid_fill=True)
    me = bpy.data.meshes.new("box"); bm.to_mesh(me); bm.free(); ob = link(me, "box", m); ob.location = loc; ob.rotation_euler = rot; return ob


def ball(loc, r, m, seg=40, rot=(0, 0, 0)):
    r = (r, r, r) if isinstance(r, (int, float)) else r
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg * 2 // 3, radius=1); bmesh.ops.scale(bm, vec=r, verts=bm.verts)
    me = bpy.data.meshes.new("ball"); bm.to_mesh(me); bm.free(); ob = link(me, "ball", m); ob.location = loc; ob.rotation_euler = rot; return ob


def robe(profile, m, folds=0, amp=0., depth=.8, n=96, y=0., cap=True):
    """A turned shape, flattened front to back, with pleats that deepen towards the hem. profile = (radius, z, fold weight)."""
    bm = bmesh.new(); rows = []
    for r, z, w in profile:
        row = []
        for i in range(n):
            a = 2 * math.pi * i / n; k = 1 + amp * w * (math.sin(a * folds) + .35 * math.sin(a * folds * 2 + 1.3))
            row.append(bm.verts.new((r * k * math.cos(a), y + r * k * depth * math.sin(a), z)))
        rows.append(row)
    for a, b in zip(rows, rows[1:]):
        for i in range(n): bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
    if cap: bm.faces.new(rows[-1]); bm.faces.new(rows[0][::-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); me = bpy.data.meshes.new("robe"); bm.to_mesh(me); bm.free(); return link(me, "robe", m)


def tube(pts, radii, m, res=10, flat=1.):
    cu = bpy.data.curves.new("tube", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = 1; cu.bevel_resolution = 6; cu.resolution_u = res; cu.use_fill_caps = True
    s = cu.splines.new("BEZIER"); s.bezier_points.add(len(pts) - 1)
    for b, p, r in zip(s.bezier_points, pts, radii): b.co = p; b.radius = r; b.handle_left_type = b.handle_right_type = "AUTO"
    ob = bpy.data.objects.new("tube", cu); bpy.context.collection.objects.link(ob); cu.materials.append(m); return ob


def plate(pts, depth, m, loc=(0, 0, 0), bevel=.006, rot=(0, 0, 0), holes=()):
    """Flat outline in X-Z, extruded along Y."""
    cu = bpy.data.curves.new("plate", "CURVE"); cu.dimensions = "2D"; cu.fill_mode = "BOTH"; cu.extrude = depth / 2; cu.bevel_depth = bevel; cu.bevel_resolution = 3
    for lp in (pts, *holes):
        s = cu.splines.new("POLY"); s.points.add(len(lp) - 1); s.use_cyclic_u = True
        for p, (x, z) in zip(s.points, lp): p.co = (x, z, 0, 1)
    cu.materials.append(m); ob = bpy.data.objects.new("plate", cu); bpy.context.collection.objects.link(ob); ob.rotation_euler = (math.pi / 2 + rot[0], rot[1], rot[2]); ob.location = loc; return ob


def part(name, obs, pivot):
    """Joins pieces into one named part whose origin is its pivot."""
    bpy.ops.object.select_all(action="DESELECT")
    for o in obs: o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]; bpy.ops.object.convert(target="MESH"); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    if len(obs) > 1: bpy.ops.object.join()
    ob = bpy.context.object; ob.name = ob.data.name = name
    bpy.context.scene.cursor.location = pivot; bpy.ops.object.origin_set(type="ORIGIN_CURSOR"); return ob


BRASS = lambda: mat("brass", (.62, .38, .12), .3, 1)


def hand(x, m, y=-.60, z=.845):
    s = 1 if x > 0 else -1
    return [ball((x, y, z), (.062, .075, .042), m, 24)] + [tube([(x + d, y - .04, z + .008), (x + d * 1.3, y - .10, z), (x + d * 1.4, y - .135, z - .022)], [.021, .02, .015], m, 6) for d in (-.036, 0, .036)] + [tube([(x - s * .05, y, z), (x - s * .10, y - .045, z - .01)], [.022, .017], m, 6)]


def sleeve(s, cloth, cuff, skin, top=(.24, .02, 1.16)):
    x, y, z = top
    a = tube([(s * x, y, z), (s * (x + .13), -.14, z - .16), (s * .27, -.46, .885)], [.095, .105, .125], cloth, 14)
    c = tube([(s * .275, -.445, .888), (s * .262, -.495, .880)], [.132, .134], cuff, 4)
    return part("ArmL" if s < 0 else "ArmR", [a, c] + hand(s * .25, skin), (s * x, y, z))


def body(cloth, trim, belt, wide=1.):
    b = robe([(.36 * wide, .60, 1), (.37 * wide, .68, 1), (.33 * wide, .84, .8), (.295 * wide, .98, .5), (.30 * wide, 1.08, .3), (.285 * wide, 1.17, .12), (.22, 1.245, 0), (.12, 1.285, 0)], cloth, 13, .045, .78)
    sash = robe([(.338 * wide, .855, .5), (.345 * wide, .87, .5), (.33 * wide, .915, .4), (.318 * wide, .925, .4)], belt, 13, .03, .8, cap=False)
    return [b, sash]


def capelet(cloth, trim, r=.36):
    """A short mantle over the shoulders with a metal hem."""
    c = robe([(r + .012, 1.035, 1), (r + .01, 1.05, 1), (r - .02, 1.13, .6), (.25, 1.235, .25), (.15, 1.30, 0), (.12, 1.32, 0)], cloth, 11, .035, .82)
    h = robe([(r + .004, 1.018, 1), (r + .024, 1.024, 1), (r + .026, 1.042, 1), (r + .008, 1.05, 1)], trim, 11, .035, .82, cap=False)
    return [c, h]


def spaced(path):
    """Logo files run numbers and arc flags together ("6.801.071", "0 01-4.45"), which Blender misreads. Writes them out one by one."""
    num = r"-?(?:\d*\.\d+|\d+)(?:e-?\d+)?"; sep = r"[\s,]*"; one = re.compile(sep.join([f"({num})"] * 3 + ["([01])"] * 2 + [f"({num})"] * 2))
    split = lambda m: m.group(1) + " " + " ".join([v for q in one.findall(m.group(2)) for v in q] if m.group(1) in "aA" else re.findall(num, m.group(2))) + " "
    return re.sub(r"([a-df-zA-Z])([^a-df-zA-Z]*)", split, path)


def emblem(path, size, m, loc, depth=.02):
    path = spaced(path)
    f = os.path.join(OUT, "mark.svg"); open(f, "w").write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24"><path d="{path}"/></svg>')
    had = set(bpy.data.objects); bpy.ops.import_curve.svg(filepath=f); obs = [o for o in bpy.data.objects if o not in had]
    bpy.ops.object.select_all(action="DESELECT")
    for o in obs: o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]
    if len(obs) > 1: bpy.ops.object.join()
    o = bpy.context.object; o.data.materials.clear(); o.data.materials.append(m); o.data.resolution_u = 8
    c = [Vector(v) for v in o.bound_box]; lo = Vector([min(v[i] for v in c) for i in range(3)]); hi = Vector([max(v[i] for v in c) for i in range(3)]); k = size / max(hi - lo)
    bpy.ops.object.convert(target="CURVE"); o.data.extrude = depth / 2 / k; o.data.bevel_depth = .004 / k; o.data.bevel_resolution = 2
    bpy.ops.object.convert(target="MESH"); o = bpy.context.object; mid = (lo + hi) / 2
    for v in o.data.vertices: q = (v.co - Vector((mid.x, mid.y, 0))) * k; v.co = (q.x, -q.z, q.y)
    o.scale = (1, 1, 1); o.location = loc; return o


def hood(cloth, trim, z=1.50):
    """A deep pointed hood, open at the front."""
    bm = bmesh.new(); n, m_ = 72, 40; rows = []
    for j in range(m_ + 1):  # rings run from the face opening to the back of the head
        v = j / m_; t = v * math.pi * .5; r = (.80 + .20 * math.sin(min(1, v * 3.2) * math.pi / 2)) * math.cos(max(0, v - .32) / .68 * math.pi * .49) ** .62; yy = -.235 + .50 * v; row = []
        for i in range(n):
            a = 2 * math.pi * i / n; c, s = math.cos(a), math.sin(a); rr = .285 * r
            peak = max(0, s) ** 6 * (.05 + .05 * v) * r; wr = 1 + .012 * math.sin(a * 9 + v * 5) * v
            row.append(bm.verts.new((rr * c * .96 * wr, yy + max(0, s) * -.03 * (1 - v) + .05 * v * max(0, s), z + rr * s * 1.10 * wr + peak - .02 * v)))
        rows.append(row)
    for p, q in zip(rows, rows[1:]):
        for i in range(n): bm.faces.new((p[i], p[(i + 1) % n], q[(i + 1) % n], q[i]))
    bm.faces.new(rows[-1]); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); rim = [tuple(v.co) for v in rows[0]]
    me = bpy.data.meshes.new("hood"); bm.to_mesh(me); bm.free(); o = link(me, "hood", cloth, solid=.02)
    cu = bpy.data.curves.new("rim", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = .013; cu.bevel_resolution = 4; s = cu.splines.new("POLY"); s.points.add(n - 1); s.use_cyclic_u = True
    for p, c in zip(s.points, rim): p.co = (*c, 1)
    cu.materials.append(trim); e = bpy.data.objects.new("rim", cu); bpy.context.collection.objects.link(e); return [o, e]


def ring3(c, r, thick, m, rot=(0, 0, 0), a0=0., a1=2 * math.pi, taper=False, n=64):
    """A hoop (or an arc of one) in the X-Z plane, turned by rot."""
    from mathutils import Euler
    q = Euler(rot).to_matrix(); full = abs(a1 - a0 - 2 * math.pi) < 1e-4; cu = bpy.data.curves.new("hoop", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = thick; cu.bevel_resolution = 5; cu.use_fill_caps = True
    s = cu.splines.new("POLY"); k = n if full else n + 1; s.points.add(k - 1); s.use_cyclic_u = full
    for i, p in enumerate(s.points):
        a = a0 + (a1 - a0) * i / n; p.co = (*(Vector(c) + q @ Vector((r * math.cos(a), 0, r * math.sin(a)))), 1); p.radius = max(.06, math.sin(math.pi * i / n) ** .6) if taper else 1
    cu.materials.append(m); o = bpy.data.objects.new("hoop", cu); bpy.context.collection.objects.link(o); return o


def joints(o, W, chains):
    """Where the fingers bend, for the hall: each chain runs from the knuckle to the tip, in the hand's own space (Y up)."""
    o["fingers"] = json.dumps([[[round(p[0] - W[0], 4), round(p[2] - W[2], 4), round(W[1] - p[1], 4)] for p in c] for c in chains])


def pole(o, a, b):
    """The line a hand can hold on to."""
    o["pole"] = json.dumps([[round(q[0] - o.location.x, 4), round(q[2] - o.location.z, 4), round(o.location.y - q[1], 4)] for q in (a, b)])


def ledger():
    """GitHub's place: a heavy book bound in iron that lies on the table. Origin on the table under its middle; the cover hinges along the spine (-X)."""
    L = mat("hide", (.040, .030, .036), .62); K = mat("iron", (.085, .085, .095), .46, .85); P = mat("pages", (.62, .50, .32), .85); B = BRASS(); G = mat("glow", (1, .72, .36), .4, glow=(1, .55, .18), power=.0001); F = mat("branch", (.95, .75, .45), .3, .8)
    w, h, t = .66, .50, .135
    b = [rbox((w, h, .020), (0, 0, .012), L, .007), rbox((w - .045, h - .040, t - .040), (.008, 0, t / 2), P, .006), rbox((.060, h, t + .004), (-w / 2 + .012, 0, t / 2), L, .024)]
    for i in range(9): z = .030 + .0095 * i; b += [rbox((w - .043, .0016, .0016), (.009, s * (h / 2 - .0195), z), L, .0004, cuts=0) for s in (-1, 1)] + [rbox((.0016, h - .040, .0016), (w / 2 - .0142, 0, z), L, .0004, cuts=0)]
    for y in (-.155, .155): b += [rbox((.074, .052, t + .016), (-w / 2 + .012, y, t / 2), K, .026)]
    b += [rbox((.030, .085, .070), (w / 2 + .004, 0, .040), K, .007)]
    part("Body", b, (0, 0, 0))
    part("Glow", [rbox((w - .10, h - .09, .004), (.012, 0, t - .0185), G, .001, cuts=0)], (0, 0, t))
    z = t - .006; c = [rbox((w, h, .020), (0, 0, z), L, .007)]
    for y in (-.155, .155): c += [rbox((w - .01, .050, .010), (.0, y, z + .012), K, .004)] + [ball((x, y, z + .018), (.0105, .0105, .008), K, 12) for x in (-.24, -.12, 0, .12, .24)]
    for sx in (-1, 1):
        for sy in (-1, 1): c += [plate([(0, 0), (-.095 * sx, 0), (-.075 * sx, -.030 * sy), (-.030 * sx, -.075 * sy), (0, -.095 * sy)][::sx * sy], .012, K, (sx * w / 2, sy * h / 2, z + .009), .003, (-math.pi / 2, 0, 0)), ball((sx * (w / 2 - .030), sy * (h / 2 - .030), z + .020), (.013, .013, .011), B, 14)]
    c += [rbox((.030, .070, .085), (w / 2 + .010, 0, z - .030), K, .007), rbox((.100, .070, .012), (w / 2 - .040, 0, z + .014), K, .004), ball((w / 2 + .026, 0, z - .034), (.012, .018, .018), B, 18)]
    # a branch and merge, inlaid in the middle
    zt = z + .019; n = [(-.045, -.075), (-.045, .075), (.055, .020)]
    c += [ring3((x, y, zt), .021, .0065, F, (math.pi / 2, 0, 0)) for x, y in n] + [tube([(-.045, -.053, zt), (-.045, 0, zt), (-.045, .053, zt)], [.0065] * 3, F, 3), tube([(.055, -.002, zt), (.045, -.036, zt), (-.010, -.040, zt), (-.043, -.050, zt)], [.0065] * 4, F, 8)]
    part("Cover", c, (-w / 2 + .010, 0, t - .010))


def guest():
    """The stand-in for any agent without a character of its own: a hooded figure with its hands in its sleeves. Seated or standing.
    HallCharacters.tsx colours the tint materials with the agent's color from agents.json."""
    C = mat("tint", (.30, .30, .32), .9, sheen=.4); T = mat("tinttrim", (.7, .7, .7), .45, .3); S = mat("shade", (.0035, .0035, .004), .8); G = mat("tintglow", (.9, .9, .9), .4, glow=(1, 1, 1), power=1.6)
    b = [robe([(.405, .012, 1), (.40, .06, 1), (.375, .34, .9), (.345, .62, .8), (.315, .88, .6), (.305, 1.06, .35), (.285, 1.17, .12), (.22, 1.245, 0), (.12, 1.285, 0)], C, 13, .05, .78)]
    b += [robe([(.330, .848, .5), (.338, .858, .5), (.334, .892, .5), (.324, .900, .5)], T, 13, .03, .80, cap=False)] + capelet(C, T)
    part("Body", b, (0, 0, .6))
    for s in (-1, 1):
        dy = -.012 if s > 0 else .012
        a = tube([(s * .24, .02, 1.14), (s * .375, -.10, .985), (s * .20, -.300 + dy, .975), (s * .012, -.335 + dy, .985)], [.098, .108, .112, .118], C, 14)
        t = tube([(s * .035, -.334 + dy, .985), (s * .004, -.336 + dy, .985)], [.123, .124], T, 3)
        part("ArmL" if s < 0 else "ArmR", [a, t], (s * .24, .02, 1.14))
    part("Head", hood(C, T) + [ball((0, -.03, 1.49), (.235, .17, .255), S, 40)], (0, .02, 1.27))
    part("Eyes", [ball((s * .078, -.196, 1.50), (.030, .012, .021), G, 24, (0, s * .25, 0)) for s in (-1, 1)], (0, -.196, 1.50))


def feathers(s, tip, m, dark):
    """One half of a wing, spread flat: a rounded arm with a fan of overlapping feathers. s: side; tip: the outer half."""
    o = []; x0, x1 = (.20, .43) if tip else (.045, .22); n = 7 if tip else 6
    o.append(tube([(s * x0, -.045, .20), (s * (x0 + x1) / 2, -.062, .207), (s * x1, -.035, .20)], [.016, .017, .010] if tip else [.022, .021, .017], m, 8, 1))
    for i in range(n):
        f = i / (n - 1); x = x0 + (x1 - x0) * f; long = (.215 - .07 * f) if tip else (.165 + .045 * f); lean = (.30 + 1.05 * f) if tip else .10 + .16 * f; w = .024 if tip else .027
        out = [(w * math.sin(math.pi * k / 8) ** .7 * (1 if k < 7 else .8), -long * k / 8) for k in range(9)]; shape = out + [(-a, b) for a, b in out[::-1][1:-1]]
        a = plate(shape, .0018, dark if i % 2 else m, (0, 0, 0), .0008); a.rotation_euler = (0, 0, 0); bpy.ops.object.select_all(action="DESELECT"); a.select_set(True); bpy.context.view_layer.objects.active = a; bpy.ops.object.convert(target="MESH")
        for v in a.data.vertices:
            c = v.co.copy(); u, back = c.x, -c.y; v.co = Vector((s * (x + u * math.cos(lean) + back * math.sin(lean)), -.045 + back * math.cos(lean) - u * math.sin(lean), .198 - .004 * i * (1 if tip else .6) + c.z - .03 * (back / long) ** 2 * .4))
        o.append(a)
    return o


def raven():
    """The messenger: perched or flying. Folded is the pair of closed wings; WingL/R and TipL/R are the same wings spread. Origin between its feet."""
    B = mat("plume", (.014, .015, .021), .42, sheen=.3); D = mat("plumedark", (.008, .009, .013), .36); K = mat("beak", (.020, .019, .020), .30, coat=.5); E = mat("eye", (.75, .45, .10), .25, glow=(1, .55, .12), power=.9); L = mat("claw", (.045, .040, .038), .55)
    b = [ball((0, .012, .175), (.076, .128, .082), B, 40, (-.55, 0, 0)), ball((0, -.055, .232), (.060, .066, .066), B, 32)]
    for i in range(5):  # the tail, a narrow fan
        q = (i - 2) * .13; b.append(tube([(.012 * (i - 2), .105, .118), (.012 * (i - 2) + math.sin(q) * .10, .19, .068), (.012 * (i - 2) + math.sin(q) * .19, .275, .030 - .004 * abs(i - 2))], [.016, .019, .008], D if i % 2 else B, 8))
    for s in (-1, 1):
        b += [tube([(s * .034, .0, .112), (s * .036, -.004, .055), (s * .036, .004, .010)], [.022, .0085, .0060], L, 6)]
        for a in (-.5, 0, .5): b.append(tube([(s * .036, .004, .010), (s * .036 + math.sin(a) * .026, -.026, .011), (s * .036 + math.sin(a) * .042, -.046, .002)], [.0058, .0052, .0022], L, 4))
        b.append(tube([(s * .036, .004, .010), (s * .036, .030, .004)], [.0058, .0024], L, 4))
    for i in range(9):  # a shaggy throat
        a = -1.1 + 2.2 * i / 8; b.append(tube([(math.sin(a) * .040, -.075 - math.cos(a) * .018, .238), (math.sin(a) * .050, -.095 - math.cos(a) * .016, .196)], [.013, .0025], D if i % 2 else B, 4))
    part("Body", b, (0, 0, .15))
    f = []
    for s in (-1, 1):
        f.append(ball((s * .066, .030, .180), (.024, .120, .062), B, 32, (-.55, 0, s * .10)))
        for i in range(6): f.append(tube([(s * (.078 - .002 * i), .012 + .020 * i, .196 - .016 * i), (s * (.070 - .004 * i), .110 + .014 * i, .128 - .010 * i), (s * (.040 - .003 * i), .205 + .010 * i, .072 - .006 * i)], [.017, .015, .005], D if i % 2 else B, 6))
    part("Folded", f, (0, 0, .15))
    h = [ball((0, -.082, .302), (.047, .058, .046), B, 36), ball((0, -.058, .272), (.048, .050, .050), B, 28)]
    h += [tube([(0, -.122, .305), (0, -.168, .300), (0, -.196, .282)], [.0195, .0130, .0025], K, 8), tube([(0, -.120, .291), (0, -.160, .287), (0, -.182, .279)], [.0135, .0085, .0020], K, 8)]
    h += [ball((s * .0385, -.105, .311), .0078, E, 16) for s in (-1, 1)] + [tube([(x, -.120, .313), (x * 1.2, -.146, .311)], [.0050, .0014], D, 4) for x in (-.012, 0, .012)]
    part("Head", h, (0, -.058, .262))
    for s in (-1, 1):
        q = "L" if s < 0 else "R"; part("Wing" + q, feathers(s, False, B, D), (s * .045, -.030, .200)); part("Tip" + q, feathers(s, True, B, D), (s * .205, -.045, .200))


def turned(profile, m, loc=(0, 0, 0), rot=(0, 0, 0), n=14, smooth=True):
    """Turned on a lathe about its own Z axis: profile = (radius, height) from end to end."""
    bm = bmesh.new(); rows = [[bm.verts.new((r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), z)) for i in range(n)] for r, z in profile]
    for a, b in zip(rows, rows[1:]):
        for i in range(n): bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6); bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("turned"); bm.to_mesh(me); bm.free(); ob = link(me, "turned", m, smooth); ob.location = loc; ob.rotation_euler = rot; return ob


def nook():
    """The scroll shelf by the wall and what lies on it. Front towards -Y, origin on the floor under its middle. Posts and Planks are bare wood; Things carries its own colours."""
    O = mat("oak", (.30, .19, .10), .8); W, T, D = 2.1, 1.24, .42; R = random.Random(11); cell = W / 4; rows = (.10, .49, .88)
    paper = [mat(f"paper{i}", c, .85) for i, c in enumerate(((.62, .47, .26), (.70, .55, .33), (.52, .38, .20), (.66, .52, .34)))]; ribbon = [mat(f"ribbon{i}", c, .6) for i, c in enumerate(((.34, .02, .02), (.03, .07, .24), (.04, .15, .07)))]
    hide = [mat(f"hide{i}", c, .6) for i, c in enumerate(((.16, .035, .022), (.040, .065, .13), (.045, .10, .055), (.19, .10, .035), (.085, .035, .085), (.10, .055, .03)))]
    rod, wax, gold, leaf = mat("rod", (.13, .06, .025), .5), mat("wax", (.42, .012, .012), .35), mat("gold", (.60, .38, .12), .35), mat("leaf", (.60, .49, .30), .85); tallow = mat("tallow", (.80, .68, .46), .5)
    # posts: a shaft with a foot and a capital on the front of each, like the piers of the hall
    a = [rbox((.05, D, T), (x, 0, T / 2), O, .006) for x in (-W / 2, W / 2)] + [rbox((.028, D - .05, T - .1), (-W / 2 + cell * i, .02, T / 2), O, .004) for i in (1, 2, 3)]
    for i in range(5):
        x = -W / 2 + cell * i; r = .034 if i in (0, 4) else .025
        a.append(turned([(0, .10), (r * 1.7, .10), (r * 1.7, .135), (r * 1.25, .155), (r, .175), (r, .84), (r * 1.3, .85), (r * 1.3, .865), (r, .875), (r, 1.07), (r * 1.15, 1.09), (r * 1.8, 1.15), (r * 1.8, 1.17), (0, 1.17)], O, (x, -D / 2 - .004, 0), n=16))
    for x in (-W / 2, W / 2): a.append(turned([(0, T + .045), (.034, T + .045), (.034, T + .06), (.016, T + .075), (.030, T + .10), (.036, T + .125), (.022, T + .165), (.006, T + .205), (0, T + .21)], O, (x, -D / 2 + .035, 0), n=16))
    part("Posts", a, (0, 0, 0))
    b = [rbox((W + .10, D + .05, .05), (0, 0, .025), O, .012), rbox((W + .04, D + .02, .05), (0, 0, .075), O, .010), rbox((W, .022, T - .06), (0, D / 2 - .012, T / 2), O, .004), rbox((W + .06, D + .04, .025), (0, 0, T - .012), O, .008), rbox((W + .16, D + .10, .035), (0, 0, T + .025), O, .012)]
    b += [rbox((W - .02, D - .03, .028), (0, .005, z - .014), O, .005) for z in rows[1:]]
    for i in range(4):  # a pointed arch over every opening of the top row, with a cusp on each side
        x0 = -W / 2 + cell * i; w = cell - .06; q = [(0, 0), (cell, 0), (cell, .19), (0, .19)]; k = 12
        def side(s): return [(s * (w / 2 - (w * .80) * (1 - math.cos(1.0 * j / k)) * .98 - .012 * math.sin(math.pi * j / k * 2) ** 2), .165 * math.sin(math.pi / 2 * j / k) ** .9) for j in range(k + 1)]
        L, Rr = side(-1), side(1); hole = [(cell / 2 + u, v) for u, v in [(-w / 2, -.001)] + L + Rr[::-1] + [(w / 2, -.001)]]
        b.append(plate([(0, 0), (cell / 2 - w / 2, 0)] + [(cell / 2 + u, v) for u, v in L[1:]] + [(cell / 2 + u, v) for u, v in Rr[::-1][1:-1]] + [(cell / 2 + w / 2, 0), (cell, 0), (cell, .20), (0, .20)], .018, O, (x0, -D / 2 + .012, 1.025), .003))
        b.append(ring3((x0 + cell * .5, -D / 2 - .001, 1.205), .012, .004, O))
    for z in rows[:2]:  # a low rail with little studs, so nothing rolls out
        b.append(rbox((W - .04, .014, .040), (0, -D / 2 + .008, z + .02), O, .004)); b += [ball((-W / 2 + .13 + .262 * j, -D / 2 - .001, z + .02), (.010, .006, .010), O, 10) for j in range(8)]
    part("Planks", b, (0, 0, 0))
    c = []

    def scroll(x, y, z, along, r=.036, long=.34, tilt=0.):
        """along: 'y' shows its end, 'x' its whole length with ribbon and seal."""
        P, h = R.choice(paper), long / 2; rot = (math.pi / 2, 0, tilt) if along == "y" else (math.pi / 2, 0, math.pi / 2 + tilt)
        end = [(0, h - .014), (r * .22, h - .014), (r * .26, h), (r * .42, h), (r * .46, h - .010), (r * .62, h - .010), (r * .66, h + .002), (r * .80, h + .002), (r * .83, h - .006), (r * .90, h - .006), (r * .93, h), (r, h - .001)]
        c.append(turned([(0, -h), (r, -h + .002), (r * 1.01, 0)] + end[::-1], P, (x, y, z), rot, 12))
        if R.random() < .6 or along == "x":
            k = h + .030; c.append(turned([(0, -k), (.007, -k), (.0135, -k + .008), (.0135, -k + .018), (.007, -k + .026), (.007, k - .026), (.0135, k - .018), (.0135, k - .008), (.007, k), (0, k)], rod, (x, y, z), rot, 6))
        s = -.02 if along == "x" else h * .55; B = R.choice(ribbon); q = r * 1.035
        d = (math.cos(tilt), math.sin(tilt)) if along == "x" else (-math.sin(tilt) * -1, -math.cos(tilt)); c.append(turned([(r * .98, -.014), (q, -.013), (q, .013), (r * .98, .014)], B, (x + d[0] * s, y + d[1] * s, z), rot, 12))
        if along == "x":
            c.append(ball((x + d[0] * s, y - q, z + .004), (.017, .006, .017), wax, 10))
            for e in (-1, 1): c.append(rbox((.011, .002, .045), (x + d[0] * s + e * .008, y - q - .001, z - .026), B, .0008, (0, e * .22, 0), 0))

    def ends(i, j, n):
        x0 = -W / 2 + cell * i + cell / 2; z0 = rows[j]; r = .037; spots = [(-2 + k, 0) for k in range(5)] + [(-1.5 + k, 1) for k in range(4)] + [(-1 + k, 2) for k in range(3)]
        for u, v in spots[:n]: s = R.uniform(.88, 1.0); scroll(x0 + u * .086 + R.uniform(-.003, .003), -.015 + R.uniform(-.03, .02), z0 + r + v * .068, "y", r * s, .33, R.uniform(-.05, .05))

    def across(i, j):
        x0 = -W / 2 + cell * i + cell / 2; z0 = rows[j]
        for y, z in ((-.125, 0), (-.035, 0), (.055, 0), (-.08, 1), (.01, 1)) + (((-.035, 2),) if j < 2 else ()): scroll(x0 + R.uniform(-.018, .018), y, z0 + .041 + z * .070, "x", .040, .33, R.uniform(-.05, .05))

    def book(x, y, z, w, d, h, H, rot=(0, 0, 0)):
        """Standing, its spine towards the viewer."""
        g = [rbox((w, d, h), (0, 0, h / 2), H, .005, cuts=0), rbox((w - .010, d - .012, h + .001), (0, .010, h / 2), leaf, .002, cuts=0), turned([(0, 0), (w * .50, 0), (w * .50, h), (0, h)], H, (0, -d / 2 + .004, 0), n=10)]
        g += [turned([(w * .50, -.004), (w * .56, 0), (w * .50, .004)], G, (0, -d / 2 + .004, h * f), n=10) for f, G in ((.12, H), (.30, gold), (.70, gold), (.88, H))]
        bpy.ops.object.select_all(action="DESELECT")
        for o in g: o.select_set(True)
        bpy.context.view_layer.objects.active = g[0]; bpy.ops.object.convert(target="MESH"); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True); bpy.ops.object.join(); o = bpy.context.object; bpy.context.scene.cursor.location = (0, 0, 0); bpy.ops.object.origin_set(type="ORIGIN_CURSOR")
        o.location = (x, y, z); o.rotation_euler = rot; c.append(o)

    def standing(i, j, lean):
        x = -W / 2 + cell * i + .035; end = x + cell - .075; z = rows[j]
        while True:
            w = R.uniform(.030, .058); h = R.uniform(.20, .285)
            if x + w > end - (.075 if lean else 0): break
            book(x + w / 2, -.02 + R.uniform(-.012, .018), z, w, .20, h, R.choice(hide)); x += w + .003
        if lean: book(x + .068, -.02, z + .004, .040, .20, .25, R.choice(hide), (0, -.24, 0))

    def lying(x, y, z, stack):
        for k, (w, d, h) in enumerate(stack): book(x + R.uniform(-.012, .012) - w / 2 * 0, y, z + h / 2, h, d, w, R.choice(hide), (0, math.pi / 2, R.uniform(-.10, .10) + math.pi / 2)); c[-1].location.y = y - w / 2; z += h + .002

    lying(-W / 2 + cell / 2, 0, rows[0], ((.36, .26, .070), (.33, .25, .055), (.34, .24, .060), (.27, .22, .045))); ends(1, 0, 12); across(2, 0); standing(3, 0, True)
    ends(0, 1, 9); standing(1, 1, False); ends(2, 1, 11); across(3, 1); across(0, 2); ends(1, 2, 3); standing(2, 2, True); ends(3, 2, 8)
    # on top: a candle that has burned a while, a pile of books, an open book, an ink pot
    z = T + .043; x = -.78
    c += [turned([(0, 0), (.080, 0), (.084, .010), (.070, .016), (.030, .020), (.022, .045), (.034, .060), (.034, .070), (0, .070)], gold, (x, -.02, z), n=24), turned([(0, .06), (.027, .06), (.027, .076), (.0265, .12), (.026, .175), (.029, .195), (.024, .200), (.014, .192), (0, .190)], tallow, (x, -.02, z), n=20)]
    for q in range(9): f = q * .70; long = R.uniform(.03, .10); c.append(tube([(x + .022 * math.cos(f), -.02 + .022 * math.sin(f), z + .194), (x + .0235 * math.cos(f), -.02 + .0235 * math.sin(f), z + .197 - long * .6), (x + .0225 * math.cos(f), -.02 + .0225 * math.sin(f), z + .197 - long)], [.0085, .0088, .0100], tallow, 3))
    c.append(turned([(0, .185), (.0022, .185), (.0018, .212), (0, .212)], rod, (x, -.02, z), n=6))
    lying(.72, .01, z, ((.34, .25, .065), (.30, .23, .050), (.25, .19, .042)))
    c += [turned([(0, 0), (.038, 0), (.042, .012), (.040, .040), (.018, .052), (.018, .062), (.023, .066), (.015, .066), (0, .055)], hide[1], (.33, -.10, z), n=20), tube([(.335, -.10, z + .05), (.375, -.085, z + .16), (.44, -.07, z + .26)], [.0022, .0022, .001], leaf, 6)]
    v = [(.440, -.071, z + .262), (.392, -.080, z + .185), (.372, -.086, z + .140)]; c.append(tube(v, [.002, .016, .003], leaf, 8, .2))
    H = hide[0]; c += [rbox((.40, .27, .010), (-.12, -.03, z + .008), H, .004, cuts=0)] + [rbox((.180, .25, .022), (-.12 + s * .094, -.03, z + .022), leaf, .008, (0, s * .05, 0), 2) for s in (-1, 1)]
    part("Things", c, (0, 0, 0))


def plaque():
    """The iron behind each torch: a leaf-shaped plate with a raised rim and rivets. Front towards -Y, origin in its middle."""
    K = mat("iron", (.115, .105, .100), .5, .8); D = mat("dull", (.060, .055, .055), .6, .8); B = mat("stud", (.30, .20, .09), .4, 1)
    half = [(0, .385), (.018, .345), (.034, .315), (.062, .300), (.078, .272), (.070, .245), (.088, .222), (.108, .185), (.112, .120), (.100, .060), (.094, 0)]
    right = half + [(x, -z) for x, z in half[::-1][1:]]; out = right + [(-x, z) for x, z in right[::-1][1:-1]]; inn = [(x * .74, z * .86) for x, z in out]
    o = [plate(out, .030, D, (0, .010, 0), .006), plate(out, .016, K, (0, -.014, 0), .005, (0, 0, 0), (inn[::-1],))]
    o += [ball((x, -.024, z), (.013, .010, .013), B, 14) for x, z in ((0, .335), (0, -.335), (.090, .150), (-.090, .150), (.090, -.150), (-.090, -.150))]
    o += [ring3((0, -.012, .150), .036, .010, K), ball((0, -.012, .150), (.020, .014, .020), B, 18)] + [tube([(0, -.008, .150), (s * .030, -.012, .060), (s * .012, -.010, -.010)], [.007, .009, .004], K, 6) for s in (-1, 1)]
    part("Plaque", o, (0, 0, 0))


def hearth():
    """A ring of stones with a fire in it, and the rug the cat has taken. Origin on the floor in the middle of the ring."""
    R = random.Random(5); S = [mat(f"stone{i}", c, .9) for i, c in enumerate(((.17, .145, .115), (.21, .18, .145), (.135, .115, .095)))]; K = mat("char", (.018, .014, .012), .95); B = mat("bark", (.085, .045, .022), .9); G = mat("ember", (.9, .25, .04), .6, glow=(1, .25, .04), power=1.); A = mat("ash", (.10, .09, .085), 1.)
    s, n = [], 13
    for lay, r, z, hh in ((0, .42, .065, .13), (1, .405, .175, .10)):
        for i in range(n):
            a = 2 * math.pi * (i + .5 * lay) / n + R.uniform(-.03, .03); o = rbox((R.uniform(.180, .205), R.uniform(.12, .15), hh * R.uniform(.88, 1.02)), (r * math.cos(a), r * math.sin(a), z), R.choice(S), .026, (R.uniform(-.05, .05), R.uniform(-.05, .05), a + math.pi / 2 + R.uniform(-.06, .06)))
            for v in o.data.vertices: v.co += Vector((R.uniform(-1, 1), R.uniform(-1, 1), R.uniform(-1, 1))) * .0035
            s.append(o)
    s.append(turned([(.36, .02), (.36, .05), (.20, .075), (0, .085)], A, n=30))
    for i in range(5):
        a = i * 1.256 + .3; p0, p1 = Vector((.29 * math.cos(a), .29 * math.sin(a), .09)), Vector((-.05 * math.cos(a), -.05 * math.sin(a), .24)); s.append(tube([p0, p0.lerp(p1, .5) + Vector((.006, .008, 0)), p1], [.036, .034, .029], B, 4)); s.append(tube([p0.lerp(p1, .62), p1 + (p1 - p0) * .02], [.0365, .030], K, 3))
    part("Stones", s, (0, 0, 0))
    part("Embers", [ball((R.uniform(-.17, .17), R.uniform(-.17, .17), .086 + R.uniform(0, .02)), (R.uniform(.020, .038), R.uniform(.020, .034), .018), G, 10, (0, 0, R.uniform(0, 3))) for _ in range(26)], (0, 0, 0))


def cat():
    """Asleep, curled up on a rug. Origin on the floor under it; its head lies towards -Y."""
    F = mat("fur", (.21, .175, .145), .85, sheen=.5); N = mat("nose", (.30, .10, .085), .5); E = mat("lid", (.018, .013, .011), .6); W = mat("whisker", (.6, .55, .48), .6)
    U = [mat(f"wool{i}", c, 1.) for i, c in enumerate(((.28, .035, .03), (.38, .25, .10), (.045, .065, .15)))]
    rings = [(.0, .012), (.10, .013), (.19, .012), (.27, .013), (.335, .012), (.36, .004)]
    rug = [turned([(a[0], a[1]), ((a[0] + b[0]) / 2, a[1] + .003), (b[0], b[1])], U[(0, 1, 0, 2, 0)[i]], n=56) for i, (a, b) in enumerate(zip(rings, rings[1:]))]; q = 60
    rug += [tube([(.352 * math.cos(2 * math.pi * i / q), .352 * math.sin(2 * math.pi * i / q), .008), (.39 * math.cos(2 * math.pi * i / q + .02), .39 * math.sin(2 * math.pi * i / q + .02), .004)], [.004, .0028], U[1], 1) for i in range(q)]
    part("Rug", rug, (0, 0, 0))

    def melt(obs, size=.0075, soft=9):
        """Runs overlapping lumps together into one skin."""
        bpy.ops.object.select_all(action="DESELECT")
        for o in obs: o.select_set(True)
        bpy.context.view_layer.objects.active = obs[0]; bpy.ops.object.convert(target="MESH"); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True); bpy.ops.object.join(); o = bpy.context.object
        k = o.modifiers.new("r", "REMESH"); k.mode = "VOXEL"; k.voxel_size = size; k = o.modifiers.new("s", "SMOOTH"); k.factor = .6; k.iterations = soft; bpy.ops.object.convert(target="MESH")
        for p in o.data.polygons: p.use_smooth = True
        return o
    z = .014; arc = lambda a, r, h: (r * math.cos(a), r * math.sin(a), z + h)
    body = [tube([arc(a, r, h) for a, r, h in ((-.35, .115, .085), (.45, .118, .100), (1.3, .112, .108), (2.2, .110, .110), (3.1, .115, .098), (3.9, .125, .078))], [.074, .092, .100, .104, .088, .062], F, 10)]
    body += [ball(arc(.05, .135, .075), (.080, .095, .078), F, 28), ball(arc(3.4, .118, .085), (.072, .080, .075), F, 28), ball((0, .02, z + .055), (.10, .10, .055), F, 28)]
    body += [tube([arc(-.45, .155, .032), arc(-.85, .170, .024), arc(-1.25, .165, .020)], [.034, .025, .019], F, 6), tube([arc(3.9, .150, .030), arc(4.25, .165, .022), arc(4.65, .160, .019)], [.027, .021, .018], F, 6)]
    part("Body", [melt(body)], (0, 0, z))
    hx, hy, hz = -.045, -.150, z + .072
    head = [ball((hx, hy, hz), (.062, .058, .052), F, 30), ball((hx + .012, hy - .044, hz - .014), (.030, .026, .022), F, 24), ball((hx - .012, hy - .040, hz - .010), (.030, .026, .022), F, 24), ball((hx, hy + .045, hz + .004), (.055, .055, .046), F, 24)]
    h = [melt(head, .0055, 6), ball((hx, hy - .066, hz - .004), (.0065, .004, .0045), N, 12)]
    h += [tube([(hx + s * .016, hy - .055, hz + .013), (hx + s * .026, hy - .052, hz + .008), (hx + s * .037, hy - .043, hz + .012)], [.0014, .0020, .0012], E, 5) for s in (-1, 1)]
    h += [tube([(hx + s * .022, hy - .062, hz - .012 + e * .004), (hx + s * .070, hy - .070, hz - .012 + e * .014)], [.0007, .0003], W, 2) for s in (-1, 1) for e in (-1, 0, 1)]
    part("Head", h, (hx, hy + .05, hz - .03))
    for s in (-1, 1):
        ear = turned([(.026, 0), (.021, .018), (.010, .040), (.001, .050), (0, .050)], F, n=16); ear.scale = (1, .45, 1); ear.location = (hx + s * .036, hy + .006, hz + .036); ear.rotation_euler = (.12, s * .36, s * .35)
        part("EarL" if s < 0 else "EarR", [ear], (hx + s * .036, hy + .006, hz + .038))
    tail = [arc(-.10, .195, .040), arc(-.70, .222, .026), arc(-1.30, .225, .022), arc(-1.85, .215, .022), arc(-2.25, .195, .026)]
    part("Tail", [tube(tail, [.024, .023, .021, .019, .012], F, 12)], tail[1])


def tabby(co, c):
    """Stripes, a pale chin and pale paws for the cat."""
    a = math.atan2(co.y, co.x); r = math.hypot(co.x, co.y); k = .5 + .5 * math.sin(a * 13 + 9 * r + 1.4 * math.sin(co.z * 40 + a * 3)); low = max(0., min(1., (.050 - co.z) / .035)); d = .42 + .58 * min(1., k * 1.7)
    d = d * (1 - low) + low * 1.25; return [min(1., v * d * w) for v, w in zip(c, (1.08, 1., .92))]


def studio():
    sc = bpy.context.scene; # a stand-in table and chair arms, only for the renders
    for size, loc in (((3, 2, .05), (0, -1.55, .775)), ((.095, .74, .05), (-.37, 0, .765)), ((.095, .74, .05), (.37, 0, .765)), ((.075, .085, 1.62), (-.37, .33, .81)), ((.075, .085, 1.62), (.37, .33, .81))): rbox(size, loc, mat('prop', (.16, .10, .06), .7), .01).name = 'prop'
    sc.render.engine = "CYCLES"; sc.cycles.samples = 40; sc.cycles.use_denoising = True; sc.render.resolution_x = sc.render.resolution_y = 640
    try:
        p = bpy.context.preferences.addons["cycles"].preferences; p.compute_device_type = "OPTIX"; p.get_devices()
        for d in p.devices: d.use = d.type == "OPTIX"
        sc.cycles.device = "GPU"
    except Exception as e: print("CPU", e)
    w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = (.10, .085, .075, 1)
    sc.view_settings.view_transform = "AgX"
    for loc, e, c, s in (((-2, -3, 3.4), 150, (1, .78, .55), 1.2), ((2.6, -1.6, 1.8), 55, (1, .6, .34), 1.5), ((1.2, 2.4, 2.8), 120, (.55, .7, 1), 1)):
        l = bpy.data.lights.new("l", "AREA"); l.energy = e; l.color = c; l.size = s; o = bpy.data.objects.new("l", l); o.location = loc; o.rotation_euler = (Vector((0, 0, 1.2)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler(); sc.collection.objects.link(o)
    for x in (-.37, .37): ball((x, .33, 1.74), (.055, .055, .10), mat('prop', (.4, .26, .1), .4, 1)).name = 'prop'
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); cam.data.lens = 56; sc.collection.objects.link(cam); sc.camera = cam; return cam


with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "workshop.py"), encoding="utf-8") as f: exec(compile(f.read(), "workshop.py", "exec"), globals())
OWN, private = [], os.path.join(ROOT, "local", "characters.py")
if os.path.isfile(private):  # characters of your own: one function each, named after its agent, and a list OWN of their names
    with open(private, encoding="utf-8") as f: exec(compile(f.read(), private, "exec"), globals())
ROOM = {"nook": ((1.9, -4.6, 1.9), (0, 0, .62), 70), "plaque": ((.5, -2.0, .3), (0, 0, 0), 85), "hearth": ((.9, -2.6, 1.7), (0, 0, .1), 80), "cat": ((-.5, -1.7, 1.15), (0, 0, .07), 90), "workshop": ((9, -13, 8), (9, 6, .6), 42)}  # furniture: where the preview is taken from, what it looks at, and the lens
for name in WANT or ["guest", "ledger", "raven", *ROOM, *OWN]:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if "svg" not in str(dir(bpy.ops.import_curve)):
        import addon_utils; addon_utils.enable("io_curve_svg")
    FINE = {"nook": 2, "workshop": 1}.get(name, 5); globals()[name](); parts = [o for o in bpy.data.objects if o.type == "MESH"]; cam = studio()
    # soft contact shading, stored per vertex
    bpy.ops.object.select_all(action="DESELECT")
    for o in parts:
        for a in list(o.data.color_attributes): o.data.color_attributes.remove(a)
        a = o.data.color_attributes.new("ao", "FLOAT_COLOR", "POINT"); o.data.color_attributes.active_color = a; o.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]; sc = bpy.context.scene; sc.world.light_settings.distance = .5 if name == "workshop" else .35
    eyes = [o for o in parts if o.name == "Eyes"]  # eyes would leave smudges on the coarse mesh around them
    for o in eyes: o.hide_render = True; o.select_set(False); o.data.color_attributes.active_color.data.foreach_set("color", [1.0] * 4 * len(o.data.vertices))
    bpy.context.view_layer.objects.active = [o for o in parts if o not in eyes][0]
    if name in ROOM:
        for o in bpy.data.objects:
            if o.name.startswith("prop"): o.hide_render = True
        bpy.ops.mesh.primitive_plane_add(size=80 if name == "workshop" else 8, location=(0, 0, 0 if name != "plaque" else -2)); floor = bpy.context.object; floor.data.materials.append(mat("floor", (.12, .10, .08), .9)); floor.select_set(False)  # it shades what stands on it
        for o in parts: o.select_set(True)
        bpy.context.view_layer.objects.active = parts[0]
    sc.render.bake.target = "VERTEX_COLORS"; bpy.ops.object.bake(type="AO")
    for o in eyes: o.hide_render = False; o.select_set(True)
    for o in parts:  # one that moves on a skeleton: nowhere darker than this, since what is covered now may not be later
        if "least" not in o: continue
        import numpy as np; n = len(o.data.vertices); e = np.empty(len(o.data.edges) * 2, np.int32); o.data.edges.foreach_get("vertices", e); e = e.reshape(-1, 2); a, b = np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]]; many = np.maximum(1, np.bincount(a, minlength=n)); c = np.empty(n * 4, np.float32); o.data.color_attributes.active_color.data.foreach_get("color", c); c = c.reshape(-1, 4); v = c[:, 0].astype(float)
        for _ in range(6): v = .4 * v + .6 * np.bincount(a, v[b], minlength=n) / many  # evens out the grain
        c[:, :3] = np.maximum(v, o["least"])[:, None]; o.data.color_attributes.active_color.data.foreach_set("color", c.ravel())
        del o["least"]
        for rig in [r for r in bpy.data.objects if r.type == "ARMATURE"]: rig.select_set(True)
    for o in parts:  # a joint that is covered at rest but shows when it bends: never darker than this near that point (x, y, z, how near, how light)
        if "clear" not in o: continue
        *at, near, least = o["clear"]; del o["clear"]
        for v, c in zip(o.data.vertices, o.data.color_attributes.active_color.data):
            if (o.matrix_world @ v.co - Vector(at)).length < near and c.color[0] < least: c.color = (least, least, least, 1)
    if name in ROOM:  # one material for everything: the colours move into the vertices, under the shading
        own = mat("paint", (1, 1, 1), .8)
        for o in parts:
            names = [s.material.name.split(".")[0] for s in o.material_slots]
            if names[0] in ("oak", "ember"): continue
            of = {}
            for p in o.data.polygons:
                for v in p.vertices: of[v] = p.material_index
            if name == "workshop":  # how it shines and what it is made of, for its own shader
                nodes = [s.material.node_tree.nodes["Principled BSDF"].inputs for s in o.material_slots]
                for l in list(o.data.uv_layers): o.data.uv_layers.remove(l)
                o.data.uv_layers.new(name="kind").data.foreach_set("uv", [v for p in o.data.polygons for v in (1 - nodes[p.material_index]["Roughness"].default_value, KIND.get(names[p.material_index].split("_")[0], 0)) * len(p.vertices)])
            hues = [tuple(s.material.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value)[:3] for s in o.material_slots]; at = o.data.color_attributes.active_color.data
            for v, k in of.items():
                c = tabby(o.matrix_world @ o.data.vertices[v].co, hues[k]) if names[k] == "fur" else hues[k]; s = at[v].color[0]; s = min(1, .30 + 2.4 * max(0, o.data.vertices[v].co.xy.length - .06)) if names[k].startswith("wool") else 1 if names[k].startswith("liquid") else s; at[v].color = (c[0] * s, c[1] * s, c[2] * s, 1)
            o.data.materials.clear(); o.data.materials.append(own)
        n = own.node_tree.nodes.new("ShaderNodeVertexColor"); n.layer_name = "ao"; own.node_tree.links.new(n.outputs[0], own.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    print(name, "tris", sum(len(p.vertices) - 2 for o in parts for p in o.data.polygons), [o.name for o in parts])
    bpy.ops.export_scene.gltf(filepath=os.path.join(ROOT, f"frontend/public/models/{'mine/' if name in OWN else ''}{name}.glb"), use_selection=True, export_format="GLB", export_yup=True, export_vertex_color="ACTIVE", export_texcoords=name == "workshop", export_extras=True,
        export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6)
    if name in ROOM:
        loc, to, lens = ROOM[name]; cam.location = loc; cam.data.lens = lens; cam.rotation_euler = (Vector(to) - Vector(loc)).to_track_quat("-Z", "Y").to_euler(); sc.render.filepath = os.path.join(OUT, name + ".png"); bpy.ops.render.render(write_still=True); continue
    if name == "ledger":
        for o in [o for o in bpy.data.objects if o.name.startswith("prop")]: o.hide_render = True
        cam.location = (.25, -1.9, 1.5); cam.rotation_euler = (Vector((0, 0, .06)) - cam.location).to_track_quat("-Z", "Y").to_euler(); cam.data.lens = 90; sc.render.filepath = os.path.join(OUT, "ledger.png"); bpy.ops.render.render(write_still=True); continue
    if name == "raven":
        for o in [o for o in bpy.data.objects if o.name.startswith("prop")]: o.hide_render = True
        for v, a, hide in (("perched", 50, ("Wing", "Tip")), ("spread", 20, ("Folded",))):
            for o in parts: o.hide_render = o.name.startswith(hide)
            a = math.radians(a); cam.data.lens = 90; cam.location = (1.9 * math.sin(a), -1.9 * math.cos(a), .75); cam.rotation_euler = (Vector((0, 0, .16)) - cam.location).to_track_quat("-Z", "Y").to_euler(); sc.render.filepath = os.path.join(OUT, f"raven_{v}.png"); bpy.ops.render.render(write_still=True)
        continue
    if name == "gemma":
        for o in [o for o in bpy.data.objects if o.name.startswith("prop")]: o.hide_render = True
        for v, a in (("front", 0), ("34", 35)): a = math.radians(a); cam.data.lens = 90; cam.location = (3.6 * math.sin(a), -3.6 * math.cos(a), .75); cam.rotation_euler = (Vector((0, 0, .60)) - cam.location).to_track_quat("-Z", "Y").to_euler(); sc.render.filepath = os.path.join(OUT, f"gemma_{v}.png"); bpy.ops.render.render(write_still=True)
        continue
    for v, a in (("front", 0), ("34", 38), ("side", 88)):
        a = math.radians(a); cam.location = (4.3 * math.sin(a), -4.3 * math.cos(a), 1.75); cam.rotation_euler = (Vector((0, -.08, 1.42)) - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(OUT, f"{name}_{v}.png"); bpy.ops.render.render(write_still=True)
    if "HandR" in bpy.data.objects:
        for v, loc, to, lens in (("hands", (.0, -2.1, 1.62), (0, -.60, .87), 80), ("hand", (.60, -1.30, 1.26), (.255, -.665, .845), 98)):
            cam.data.lens = lens; cam.location = loc; cam.rotation_euler = (Vector(to) - Vector(loc)).to_track_quat("-Z", "Y").to_euler(); sc.render.filepath = os.path.join(OUT, f"{name}_{v}.png"); bpy.ops.render.render(write_still=True)
