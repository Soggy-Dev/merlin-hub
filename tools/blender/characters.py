"""Models the blank figure every agent starts with, the ledger and the letter, and exports each to frontend/public/models/<name>.glb.
Characters of your own go in local/characters.py, which Git ignores; they are written to frontend/public/models/mine/. guest() below is the example to start from.
blender -b -P tools/blender/characters.py -- <render dir> [names...]
Local space: metres, origin on the floor under the chair, facing -Y. Seat top .60, table top .80 with its edge at y = -.55.
Each file has separate parts (Body, Head, ArmL, ArmR, Eyes) with sensible pivots; the robed and armoured ones add Chest, Mark, ForeL/R, HandL/R and a Scythe, Staff or Flag that stays put; the ledger has Body, Glow and Cover. HallCharacters.tsx animates them.
"""
import math, os, random, re, sys
import bpy, bmesh
from mathutils import Vector

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
args = sys.argv[sys.argv.index("--") + 1:]
OUT, WANT = args[0], args[1:]
random.seed(7)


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
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=5, profile=.5, affect="EDGES")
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


def letter():
    """The post: a small sealed letter, lying face up around the origin."""
    V = mat("vellum", (.78, .64, .43), .7); X = mat("wax", (.45, .012, .015), .28, coat=.7); w, h = .56, .38
    b = [rbox((w, .022, h), (0, 0, 0), V, .008)]
    for pts, y in (([(-w / 2 + .01, -h / 2 + .01), (0, .03), (w / 2 - .01, -h / 2 + .01)], -.013), ([(-w / 2 + .01, h / 2 - .01), (0, -.045), (w / 2 - .01, h / 2 - .01)], -.019)): b.append(plate(pts, .004, V, (0, y, 0), .003))
    b.append(plate([((.052 + .006 * math.sin(i * math.pi / 3)) * math.cos(math.pi * i / 15), (.052 + .006 * math.sin(i * math.pi / 3)) * math.sin(math.pi * i / 15)) for i in range(30)], .014, X, (0, -.028, -.04), .006))
    part("Letter", b, (0, 0, 0))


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


OWN, private = [], os.path.join(ROOT, "local", "characters.py")
if os.path.isfile(private):  # characters of your own: one function each, named after its agent, and a list OWN of their names
    with open(private, encoding="utf-8") as f: exec(compile(f.read(), private, "exec"), globals())
for name in WANT or ["guest", "ledger", "letter", *OWN]:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if "svg" not in str(dir(bpy.ops.import_curve)):
        import addon_utils; addon_utils.enable("io_curve_svg")
    globals()[name](); parts = [o for o in bpy.data.objects if o.type == "MESH"]; cam = studio()
    # soft contact shading, stored per vertex
    bpy.ops.object.select_all(action="DESELECT")
    for o in parts:
        for a in list(o.data.color_attributes): o.data.color_attributes.remove(a)
        a = o.data.color_attributes.new("ao", "FLOAT_COLOR", "POINT"); o.data.color_attributes.active_color = a; o.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]; sc = bpy.context.scene; sc.world.light_settings.distance = .35
    eyes = [o for o in parts if o.name == "Eyes"]  # eyes would leave smudges on the coarse mesh around them
    for o in eyes: o.hide_render = True; o.select_set(False); o.data.color_attributes.active_color.data.foreach_set("color", [1.0] * 4 * len(o.data.vertices))
    bpy.context.view_layer.objects.active = [o for o in parts if o not in eyes][0]
    sc.render.bake.target = "VERTEX_COLORS"; bpy.ops.object.bake(type="AO")
    for o in eyes: o.hide_render = False; o.select_set(True)
    print(name, "tris", sum(len(p.vertices) - 2 for o in parts for p in o.data.polygons), [o.name for o in parts])
    bpy.ops.export_scene.gltf(filepath=os.path.join(ROOT, f"frontend/public/models/{'mine/' if name in OWN else ''}{name}.glb"), use_selection=True, export_format="GLB", export_yup=True, export_vertex_color="ACTIVE", export_texcoords=False,
        export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6)
    if name == "ledger":
        for o in [o for o in bpy.data.objects if o.name.startswith("prop")]: o.hide_render = True
        cam.location = (.25, -1.9, 1.5); cam.rotation_euler = (Vector((0, 0, .06)) - cam.location).to_track_quat("-Z", "Y").to_euler(); cam.data.lens = 90; sc.render.filepath = os.path.join(OUT, "ledger.png"); bpy.ops.render.render(write_still=True); continue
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
