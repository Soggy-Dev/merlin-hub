"""Models the vault's round door as the hall sees it: the wall it is set in, its stone and steel frame, the leaf flush in it, two hinges, eight bolts at its edge with a socket opposite each, and one wheel over a ring of gears.
blender -b -P tools/blender/vault_door.py -- [light map size] [samples]
Writes frontend/public/models/door.glb, and light_door.npy and door_wear.npy to BAKE_DIR for pack_textures.py. Bakes in the hall of hall.py, so its torches and moon fall on it.
The door is modelled in its own metres: x to the right, y up from the middle of the opening, z out into the hall. The numbers are those of DOOR in frontend/components/hall/vault/safe.ts.
"""
import math, os, sys
os.environ["VAULT_BAY"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__)); src = open(os.path.join(HERE, "hall.py"), encoding="utf-8").read()
given = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []; __file__ = os.path.join(HERE, "hall.py")
exec(compile(src.split("# ---------- light maps ----------")[0], "hall.py", "exec"))
SIZE, SAMPLES = int(given[0]) if given else 1024, int(given[1]) if len(given) > 1 else 160
from mathutils import Matrix
random.seed(11); old = set(bpy.data.objects); tau = 2 * math.pi
MID, FACE, ACROSS = 1.3, 6.6, D * 0 + 9.8  # the middle of the opening, the wall's face, and how far down the hall
STEP = -1.245  # the top of the step, just under the lowest sockets; , in the door's own metres
STEEL, DARK, GOLD = mat("steel", (.32, .34, .37), .4, 1), mat("dark", (.05, .055, .06), .5, 1), mat("gold", (.5, .33, .12), .4, 1)
WORLD = Matrix(((0, 0, -1, FACE), (-1, 0, 0, ACROSS), (0, 1, 0, MID), (0, 0, 0, 1)))  # from the door's metres to the hall


def solid(name, bm, m, bevel=0.0, seg=2, sharp=35):
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6); bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); ob = bpy.data.objects.new(name, me); col.objects.link(ob); me.uv_layers.new(name="UVMap"); me.materials.append(m)
    a = me.color_attributes.new("tint", "FLOAT_COLOR", "POINT"); v = random.random(); a.data.foreach_set("color", [v, v, v, 1.0] * len(me.vertices))
    if bevel: b = ob.modifiers.new("b", "BEVEL"); b.width = bevel; b.segments = seg; b.limit_method = "ANGLE"; b.angle_limit = math.radians(sharp); b.harden_normals = True
    for p in me.polygons: p.use_smooth = True
    me.set_sharp_from_angle(angle=math.radians(38)); return ob


def turned(name, outline, m, n=112, at=(0, 0, 0), **k):
    """Closed outline (radius, z) turned about the door's own axis. Points on the axis close it."""
    bm = bmesh.new(); rows = [[bm.verts.new((at[0] + r * math.cos(tau * i / n), at[1] + r * math.sin(tau * i / n), at[2] + z)) for i in range(n)] if r > 1e-6 else [bm.verts.new((at[0], at[1], at[2] + z))] for r, z in outline]
    for p, q in zip(rows, rows[1:] + rows[:1]):
        for i in range(n):
            j = (i + 1) % n; f = [p[i % len(p)], p[j % len(p)], q[j % len(q)], q[i % len(q)]]; f = [v for t, v in enumerate(f) if v not in f[:t]]
            if len(f) > 2: bm.faces.new(f)
    return solid(name, bm, m, **k)


def slab(name, lo, hi, m, bevel=.008, turn=0.0, about=(0, 0), **k):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1); c = [(a + b) / 2 for a, b in zip(lo, hi)]; s = [b - a for a, b in zip(lo, hi)]
    for v in bm.verts: v.co = Vector((v.co[i] * s[i] + c[i] for i in range(3)))
    if turn: bmesh.ops.rotate(bm, verts=bm.verts, cent=(*about, 0), matrix=Matrix.Rotation(turn, 3, "Z"))
    return solid(name, bm, m, bevel, **k)


def rod(name, a, b, r, m, n=20, r2=None, bevel=.004):
    a, b = Vector(a), Vector(b); d = b - a; bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=n, radius1=r, radius2=r if r2 is None else r2, depth=d.length)
    bmesh.ops.transform(bm, matrix=Matrix.Translation((a + b) / 2) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4(), verts=bm.verts); return solid(name, bm, m, bevel)


def stud(x, y, z, r, m, high=.6):
    """A rivet: a low dome on a small collar, facing the hall."""
    return turned("stud", [(0, high * r), (.45 * r, .9 * high * r), (.8 * r, .55 * high * r), (r, .12 * high * r), (1.22 * r, .06 * r), (1.22 * r, -.01), (0, -.01)], m, 14, (x, y, z))


def hexbolt(x, y, z, r, m): return [turned("washer", [(0, .012), (1.35 * r, .012), (1.45 * r, .004), (1.45 * r, -.01), (0, -.01)], m, 20, (x, y, z)), rod("hex", (x, y, z), (x, y, z + .034), r, m, 6, bevel=.005)]


def cut(ob, others):
    for o in others:
        for p in o.data.polygons: p.material_index = 0
        o.data.materials.clear(); o.data.materials.append(ob.data.materials[0])  # the cut is of what it goes through
        m = ob.modifiers.new("cut", "BOOLEAN"); m.operation = "DIFFERENCE"; m.object = o; m.solver = "EXACT"
        bpy.context.view_layer.objects.active = ob; bpy.ops.object.select_all(action="DESELECT"); ob.select_set(True); bpy.ops.object.modifier_apply(modifier="cut")
    ob.data.set_sharp_from_angle(angle=math.radians(38)); return ob


def below(ob, y):
    """Takes away what would be under the step."""
    bm = bmesh.new(); bm.from_mesh(ob.data); g = bm.verts[:] + bm.edges[:] + bm.faces[:]; r = bmesh.ops.bisect_plane(bm, geom=g, plane_co=(0, y, 0), plane_no=(0, -1, 0), clear_outer=True); e = [x for x in r["geom_cut"] if isinstance(x, bmesh.types.BMEdge)]
    if e: bmesh.ops.holes_fill(bm, edges=e)
    bm.to_mesh(ob.data); bm.free(); return ob


def gear(name, teeth, pitch, z0, z1, bore, m, spokes=0, turn=0.0, inside=False):
    """Teeth of trapezoid shape, their pitch circle at `pitch`; the first tooth points along x. `inside`: a ring whose teeth point inward, `bore` is then its outer edge."""
    mod = 2 * pitch / teeth; out, inn = (pitch - .85 * mod, pitch + 1.05 * mod) if inside else (pitch + .85 * mod, pitch - 1.05 * mod); pts = []
    for i in range(teeth):
        for r, f in ((inn, -.36), (inn, -.30), (out, -.13), (out, .13), (inn, .30)): a = turn + tau * (i + f) / teeth; pts.append((r * math.cos(a), r * math.sin(a)))
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "2D"; cu.fill_mode = "BOTH"; cu.extrude = (z1 - z0) / 2; N = 128 if inside else 40; loops = [pts, [(bore * math.cos(tau * i / N), bore * math.sin(tau * i / N)) for i in range(N)]]
    for s in range(spokes):  # windows between the arms
        a0, a1 = tau * (s + .16) / spokes, tau * (s + .84) / spokes; r0, r1 = bore + .045, inn - .035; loops.append([(r1 * math.cos(a0 + (a1 - a0) * i / 9), r1 * math.sin(a0 + (a1 - a0) * i / 9)) for i in range(10)] + [(r0 * math.cos(a1 - (a1 - a0) * i / 5), r0 * math.sin(a1 - (a1 - a0) * i / 5)) for i in range(6)])
    for l in loops:
        s = cu.splines.new("POLY"); s.points.add(len(l) - 1); s.use_cyclic_u = True
        for p, (x, y) in zip(s.points, l): p.co = (x, y, 0, 1)
    ob = bpy.data.objects.new(name, cu); ob.location.z = (z0 + z1) / 2; col.objects.link(ob); bpy.ops.object.select_all(action="DESELECT"); ob.select_set(True); bpy.context.view_layer.objects.active = ob; bpy.ops.object.convert(target="MESH"); bpy.ops.object.transform_apply(location=True)
    bm = bmesh.new(); bm.from_mesh(bpy.context.object.data); bpy.data.objects.remove(bpy.context.object); return solid(name, bm, m, .0025, 1, 50)


def join(obs, name):
    for o in obs:
        if len(o.data.vertices) and not o.data.color_attributes: o.data.color_attributes.new("tint", "FLOAT_COLOR", "POINT")
    return merge(obs, name)


ANGLES = [tau * (k + .5) / 8 for k in range(8)]  # the bolts
polar = lambda r, a: (r * math.cos(a), r * math.sin(a))

# ---------- the frame: steel in stone ----------
room = lambda: turned("room", [(0, .5), (1.143, .5), (1.143, -.0835), (1.183, -.0835), (1.183, -.1635), (1.218, -.1635), (1.325, -.275), (1.325, -.5), (0, -.5)], DARK, 160)  # where the leaf is: the arms of the hinges end at it, as the ring does
FRONT = .15  # the leaf's face and the frame's are one plane
RING = [(1.14, -.083), (1.14, .142), (1.148, FRONT), (1.325, FRONT), (1.34, .172), (1.348, .178), (1.392, .178), (1.40, .17), (1.40, -.27), (1.32, -.27), (1.215, -.163), (1.18, -.163), (1.18, -.083)]  # the seat widens inward: the leaf turns out of it
HY, HX, HZ = .74, -1.36, -.12  # the hinges: their height above and below the middle, and their axis
AXIS = FRONT + .052  # how far out the bolts lie
ring = turned("ring", RING, STEEL, 160)
slots = [slab("slot", (-1.53, s * HY - .115, -.5), (-.60, s * HY + .115, .5), DARK, 0) for s in (-1, 1)]
below(cut(ring, slots), STEP - .01); frame = [ring]
for a in ANGLES:  # what each bolt slides into: a socket on the frame, as high and as wide as the bolt's own housing on the leaf
    x = [slab("socket", (1.152, -.078, FRONT - .02), (1.306, .078, FRONT + .108), STEEL, 0, a), rod("bore", (*polar(1.10, a), AXIS), (*polar(1.262, a), AXIS), .0535, DARK, 32, bevel=0)]; o = cut(x[0], x[1:]); b = o.modifiers.new("b", "BEVEL"); b.width = .014; b.segments = 3; b.limit_method = "ANGLE"; b.angle_limit = math.radians(50); b.harden_normals = True; frame.append(o)
    b = turned("bush", [(.0535, 0), (.066, 0), (.070, .004), (.070, .012), (.0535, .012)], GOLD, 32); b.data.transform(Matrix.Translation((*polar(1.146, a), AXIS)) @ Matrix.Rotation(a, 4, "Z") @ Matrix.Rotation(math.pi / 2, 4, "Y")); frame.append(b)
for i in range(36):  # one even row of rivets on the frame's bead
    a = tau * (i + .5) / 36; x, y = polar(1.37, a)
    if y > STEP + .05 and not (x < -.7 and abs(abs(y) - HY) < .24): frame.append(stud(x, y, .178, .0135, STEEL))
stone = []; N_ = 19; A0, A1 = math.asin(STEP / 1.5), math.pi - math.asin(STEP / 1.5)
for i in range(N_):  # the stones of the arch, standing on the step
    a0, a1 = A0 - .12 + (A1 - A0 + .24) * i / N_, A0 - .12 + (A1 - A0 + .24) * (i + 1) / N_; g = .0045; key = i == N_ // 2; r0, r1, z = 1.395, 1.70 if key else 1.66, .225 if key else .17 + random.uniform(-.008, .008); bm = bmesh.new(); n = 6
    lo = [[bm.verts.new((*polar(r, a0 + g / r + (a1 - a0 - 2 * g / r) * k / n), zz)) for k in range(n + 1)] for r, zz in ((r0, -.27), (r1, -.27), (r1, z), (r0, z))]
    for p, q in zip(lo, lo[1:] + lo[:1]):
        for k in range(n): bm.faces.new((p[k], p[k + 1], q[k + 1], q[k]))
    bm.faces.new([l[0] for l in lo]); bm.faces.new([l[-1] for l in lo][::-1]); o = below(solid("voussoir", bm, TRIM), STEP - .02)
    if any(v.co.x < -.7 and abs(abs(v.co.y) - HY) < .25 for v in o.data.vertices): cut(o, slots)
    if len(o.data.polygons): b = o.modifiers.new("b", "BEVEL"); b.width = .013; b.segments = 3; b.limit_method = "ANGLE"; b.angle_limit = math.radians(40); b.harden_normals = True; stone.append(o)
# the wall, with a hole for all this
bm = bmesh.new(); n = 72; H = 3.12 - MID; W = 1.9; r = 1.62; AW = math.asin(1.27 / r); arc = [polar(r, t) for t in (-AW + (math.pi + 2 * AW) * k / n for k in range(n + 1))]
def rim(x, y):  # from the hole straight out to the panel's edge
    k = min(W / max(abs(x), 1e-6), (H if y > 0 else MID) / max(abs(y), 1e-6)); return x * k, y * k
inner = [bm.verts.new((x, y, 0)) for x, y in arc]; outer = [bm.verts.new((*rim(x, y), 0)) for x, y in arc]; deep = [bm.verts.new((x, y, -.3)) for x, y in arc]
for k in range(n): bm.faces.new((inner[k], outer[k], outer[k + 1], inner[k + 1])); bm.faces.new((inner[k], inner[k + 1], deep[k + 1], deep[k]))
for (sx, k) in ((1, 0), (-1, n)):  # the lower corners
    x, y = outer[k].co.x, outer[k].co.y; low = [bm.verts.new((sx * W, -MID, 0)), bm.verts.new((sx * 1.0, -MID, 0)), bm.verts.new((sx * 1.0, inner[k].co.y, 0))]
    if abs(x) < W - 1e-4: bm.faces.new((inner[k], outer[k], low[0], low[1], low[2]))
    else: bm.faces.new((inner[k], outer[k], low[0], low[1], low[2]))
for sx in (-1, 1):  # the upper corners
    c = [i for i in range(n) if (outer[i].co.x * sx >= W - 1e-4) != (outer[i + 1].co.x * sx >= W - 1e-4) and outer[i].co.y > .5]
    for i in c: bm.faces.new((outer[i], outer[i + 1], bm.verts.new((sx * W, H, 0))))
wall_ = cut(solid("panel", bm, WALL), slots)
stone.append(wall_)
stone += [cut(slab("step", (-1.78, -MID - .02, -.27), (1.78, STEP, .44), TRIM, .018, seg=3), [room()]), slab("tread", (-1.84, -MID - .02, .1), (1.84, -MID + .028, .74), TRIM, .016, seg=3)]
# the beam runs into the piers as before, and over the door as a hood
path = [(-1.92, 1.55)] + [polar(1.72, t) for t in (math.pi - math.asin(1.55 / 1.72) - (math.pi - 2 * math.asin(1.55 / 1.72)) * k / 22 for k in range(23))] + [(1.92, 1.55)]; bm = bmesh.new(); rows = []
prof = [(-.09, -.1), (-.09, .15), (-.075, .185), (-.04, .20), (.04, .20), (.075, .185), (.09, .15), (.09, -.1)]
for i, p in enumerate(path):
    a, b = Vector(path[max(0, i - 1)]), Vector(path[min(len(path) - 1, i + 1)]); p = Vector(p); d1 = (p - a).normalized() if i else (b - p).normalized(); d2 = (b - p).normalized() if i < len(path) - 1 else d1; t = (d1 + d2).normalized(); nn = Vector((-t.y, t.x)); k = 1 / max(.5, nn.dot(Vector((-d1.y, d1.x))))
    rows.append([bm.verts.new((p.x + nn.x * u * k, p.y + nn.y * u * k, z)) for u, z in prof])
for p, q in zip(rows, rows[1:]):
    for k in range(len(prof)): bm.faces.new((p[k], p[(k + 1) % len(prof)], q[(k + 1) % len(prof)], q[k]))
stone.append(solid("hood", bm, TRIM))

# ---------- the hinges: one block of steel on the frame, one on the leaf, and a pin through both ----------
moving = []
for s in (-1, 1):
    y = s * HY
    for e in (-1, 1): frame.append(cut(slab("ear", (-1.53, y + e * .158 - .040, -.255), (-.60, y + e * .158 + .040, .198), STEEL, 0), [rod("bore", (0, 0, -.6), (0, 0, .6), 1.235, STEEL, 160, bevel=0)]))
    frame.append(slab("back", (-1.655, y - .198, -.262), (-1.515, y + .198, .205), STEEL, .016, seg=3))
    for by in (-.13, .13): frame += hexbolt(-1.585, y + by, .205, .02, DARK)
    frame.append(rod("pin", (HX, y - .245, HZ), (HX, y + .245, HZ), .045, STEEL, 28))
    for e in (-1, 1): frame.append(rod("cap", (HX, y + e * .196, HZ), (HX, y + e * .236, HZ), .085, GOLD, 32, bevel=.014))
    moving += [rod("barrel", (HX, y - .108, HZ), (HX, y + .108, HZ), .135, STEEL, 48, bevel=.010), slab("arm", (HX + .02, y - .100, HZ - .07), (-.86, y + .100, FRONT + .012), STEEL, .014, seg=3), slab("strap", (-1.20, y - .100, FRONT - .02), (-.675, y + .100, FRONT + .042), STEEL, .014, seg=3)]
    for bx, by in ((-.735, 0), (-.86, -.055), (-.86, .055)): moving += hexbolt(bx, y + by, FRONT + .042, .019, DARK)

# ---------- the leaf ----------
NAME, WELL = (.70, .90), .64  # the band with his name, and the edge of the recess that the gears run in
LEAF = [(0, -.28), (1.185, -.28), (1.20, -.265), (1.20, -.172), (1.193, -.165), (1.167, -.165), (1.16, -.158), (1.16, -.092), (1.153, -.085), (1.127, -.085), (1.12, -.078), (1.12, .142), (1.112, FRONT), (.935, FRONT), (.928, .143), (.916, .143), (.908, FRONT), (NAME[1], .158), (NAME[0], .158), (.692, FRONT), (.655, FRONT), (WELL, .137), (WELL, .02), (0, .02)]
leaf = [turned("leaf", LEAF, STEEL, 160)] + moving + [turned("trim", [(r - .008, z), (r - .005, z + .011), (r + .005, z + .011), (r + .008, z)], GOLD, 144) for r, z in ((.922, .142), (.668, FRONT - .001))]
for a in ANGLES: leaf += [slab("housing", (.955, -.078, FRONT - .02), (1.108, .078, FRONT + .108), STEEL, .014, a, seg=3)]
SUN, PLANET, CROWN = 24, 15, 54; MOD = .0205; FAR = MOD * (SUN + PLANET) / 2  # teeth; (24 + 54) / 3 is whole, so three planets fit evenly
leaf += [turned("boss", [(0, .034), (.10, .034), (.11, .026), (.11, .015), (0, .015)], STEEL, 48)]
for k in range(3): x, y = polar(FAR, tau * k / 3 + math.pi / 2); leaf += [turned("seat", [(0, .034), (.05, .034), (.056, .028), (.056, .015), (0, .015)], STEEL, 32, (x, y, 0)), rod("axle", (x, y, .03), (x, y, .112), .024, STEEL, 24), turned("nut", [(0, .118), (.024, .116), (.034, .108), (.034, .098), (0, .098)], GOLD, 28, (x, y, 0))]

# ---------- what moves on it ----------
sun = [gear("sun", SUN, MOD * SUN / 2, .042, .092, .06, GOLD, 6)]
planet = [gear("planet", PLANET, MOD * PLANET / 2, .042, .092, .0255, STEEL, 5)]
crown = [gear("crown", CROWN, MOD * CROWN / 2, .040, .094, .622, DARK, inside=True), turned("lip", [(.590, .093), (.592, .101), (.616, .101), (.618, .093)], GOLD, 128)]
bolt = [rod("bolt", (1.090, 0, AXIS), (1.232, 0, AXIS), .050, STEEL, 36, bevel=.010)]
wheel = []; bpy.ops.mesh.primitive_torus_add(major_radius=.43, minor_radius=.027, major_segments=112, minor_segments=20); o = bpy.context.object; bm = bmesh.new(); bm.from_mesh(o.data); bpy.data.objects.remove(o); wheel.append(solid("rim", bm, GOLD))
wheel += [turned("hub", [(0, .066), (.032, .064), (.046, .05), (.052, .036), (.088, .031), (.098, .02), (.098, -.022), (.088, -.032), (.056, -.04), (.05, -.05), (.05, -.27), (0, -.27)], GOLD, 56)]
for i in range(5):
    a = tau * i / 5 + math.pi / 2; wheel += [stud(*polar(.072, a + tau / 10), .029, .0085, STEEL), rod("spoke", (*polar(.07, a), 0), (*polar(.425, a), 0), .0215, GOLD, 20, .0165), rod("foot", (*polar(.385, a), 0), (*polar(.412, a), 0), .0225, GOLD, 20, .029, bevel=.003)]
# ---------- the short passage behind it, wide enough for the leaf to stand in ----------
drum = turned("drum", [(1.67, -.265), (1.74, -.265), (1.80, -.40), (2.02, -1.34), (2.02, -1.40), (2.10, -1.40), (2.10, -1.34), (1.90, -.4), (1.86, -.25), (1.67, -.25)], DARK, 96); below(drum, -MID + .02)
hoops = [turned("hoop", [(r - .03, z), (r + .02, z), (r + .03, z - .06), (r - .025, z - .06)], GOLD, 96) for r, z in ((1.835, -.55), (1.905, -.85), (1.975, -1.15))]
for h in hoops: below(h, -MID + .02)
drum = [drum, *hoops, slab("ground", (-1.7, -MID - .02, -1.4), (1.7, -MID + .02, -.26), DARK, .004)]
for o in [o for o in bpy.data.objects if o.name.split(".")[0] in ("room", "bore", "slot")]: bpy.data.objects.remove(o)
print("BUILT")

pieces = {"Surround": join(stone, "Surround"), "Frame": join(frame + drum, "Frame"), "Leaf": join(leaf, "Leaf"), "Bolt": join(bolt, "Bolt"), "Sun": join(sun, "Sun"), "Planet": join(planet, "Planet"), "Crown": join(crown, "Crown"), "Wheel": join(wheel, "Wheel")}
print("TRIS", {k: sum(len(p.vertices) - 2 for p in o.data.polygons) for k, o in pieces.items()})
def clear(turns=(0, .01, .03, .06, .1, .15, .22, .32, .45, .6, .8, 1.0, 1.2, 1.36, 1.52)):
    """Turns the leaf through its whole way, bolts drawn, and reports every place where it would go through the frame or the stone. Only the hinge's own pin may."""
    from mathutils.bvhtree import BVHTree
    def tree(o, m=Matrix()): v = [m @ p.co for p in o.data.vertices]; return BVHTree.FromPolygons(v, [list(p.vertices) for p in o.data.polygons]), [sum((v[i] for i in p.vertices), Vector()) / len(p.vertices) for p in o.data.polygons]
    still = [tree(pieces[k]) for k in ("Frame", "Surround")]; axis = Matrix.Translation((HX, 0, HZ))
    for t in turns:
        m = axis @ Matrix.Rotation(t, 4, "Y") @ axis.inverted(); parts = [("leaf", tree(pieces["Leaf"], m))] + [(f"bolt {i}", tree(pieces["Bolt"], m @ Matrix.Rotation(a, 4, "Z") @ Matrix.Translation((-.13, 0, 0)))) for i, a in enumerate(ANGLES)]
        for name, (b, at) in parts:
            hit = [(*at[i], *w[j]) for q, w in still for i, j in b.overlap(q) if min(math.hypot(c.x - HX, c.z - HZ) for c in (at[i], w[j])) > .1]
            if hit: print("CLIPS", name, "at", t, len(hit), sorted({tuple(round(c, 1) for c in h) for h in hit})[:9])
    print("SWUNG")


clear()
if os.environ.get("CHECK"): sys.exit()
for o in pieces.values(): o.data.transform(WORLD); o.data.update()
me = pieces["Surround"].data; uv = me.uv_layers["UVMap"].data; me.uv_layers.active = me.uv_layers["UVMap"]
for p in me.polygons:  # mapped in the hall's metres, so the courses run on from the wall beside it
    n_ = [abs(c) for c in p.normal]; a, b = ((1, 2), (0, 2), (0, 1))[n_.index(max(n_))]; shift = 0 if me.materials[p.material_index] is WALL else 3.1 * me.color_attributes["tint"].data[p.vertices[0]].color[0]
    for li in p.loop_indices: c = me.vertices[me.loops[li].vertex_index].co; uv[li].uv = (c[a] + shift, c[b] + shift * .7)
def mesh_at(turn=0.0):
    """How far each gear is turned when the wheel is turned by `turn`, so that every tooth stands in a gap."""
    u = [(tau * k / 3 + math.pi / 2, (tau * k / 3 + math.pi / 2 - turn) * SUN / tau) for k in range(3)]; p = [f + math.pi - (.5 - x) * tau / PLANET for f, x in u]
    return p, u[0][0] - ((u[0][0] - p[0]) * PLANET / tau - .5) * tau / CROWN
extra = []  # everything stands in its place while the shadows are baked
def stand(o, m): c = o.copy(); col.objects.link(c); c.matrix_world = WORLD @ m @ WORLD.inverted(); extra.append(c)
for k in ("Bolt", "Planet", "Crown", "Wheel"): pieces[k].hide_render = True
for a in ANGLES: stand(pieces["Bolt"], Matrix.Rotation(a, 4, "Z"))
at, crowned = mesh_at(); stand(pieces["Crown"], Matrix.Rotation(crowned, 4, "Z")); stand(pieces["Wheel"], Matrix.Translation((0, 0, .30)))
for k in range(3): stand(pieces["Planet"], Matrix.Translation((*polar(FAR, tau * k / 3 + math.pi / 2), 0)) @ Matrix.Rotation(at[k], 4, "Z"))
for c in extra: c.hide_render = False
print("PLACED")

if os.environ.get("LOOK"):  # pictures of the bare metal from three sides, in plain light, for checking the shape
    sc.render.engine = "CYCLES"; sc.cycles.samples = 40; sc.render.resolution_x, sc.render.resolution_y = 1000, 900; sc.view_settings.view_transform = "AgX"; hide = [o for o in bpy.data.objects if o not in pieces.values() and o not in extra]
    for o in hide: o.hide_render = True
    c = bpy.data.objects.new("eye", bpy.data.cameras.new("eye")); col.objects.link(c); sc.camera = c; c.data.lens = 50
    for p, e in (((-3, 3, 4), 500), ((3.5, 2, 3), 260), ((0, .5, -3), 120)): l = bpy.data.objects.new("l", bpy.data.lights.new("l", "AREA")); l.data.energy, l.data.size = e, 2.5; col.objects.link(l); l.location = WORLD @ Vector(p); l.rotation_euler = (WORLD @ Vector((0, 0, 0)) - l.location).to_track_quat("-Z", "Y").to_euler()
    for m in (STEEL, DARK, GOLD): b = m.node_tree.nodes.get("Principled BSDF"); b.inputs["Metallic"].default_value = .9; b.inputs["Roughness"].default_value = .35
    turn = [pieces[k] for k in ("Leaf", "Sun")] + extra; rest = {o: o.matrix_world.copy() for o in turn}; hinge = Matrix.Translation((HX, 0, HZ))
    for name, eye, to, swing in (("front", (0, 0, 5.2), (0, 0, 0), 0), ("left", (-3.2, .6, 3.4), (-.2, 0, 0), 0), ("right", (3.2, .4, 3.2), (0, 0, 0), 0), ("hinge", (-2.0, 1.1, 1.7), (-1.15, .7, 0), 0), ("gears", (.35, -.25, 1.25), (0, 0, .05), 0), ("half", (.8, .5, 4.4), (0, 0, -.3), .76), ("open", (.8, .5, 4.4), (0, 0, -.3), 1.52)):
        m = WORLD @ hinge @ Matrix.Rotation(swing, 4, "Y") @ hinge.inverted() @ WORLD.inverted()
        for o in turn: o.matrix_world = m @ rest[o]
        c.location = WORLD @ Vector(eye); c.rotation_euler = (WORLD @ Vector(to) - c.location).to_track_quat("-Z", "Y").to_euler(); sc.render.filepath = os.path.join(os.environ["LOOK"], name + ".png"); bpy.ops.render.render(write_still=True)
    sys.exit()
head, tail = src.split("# ---------- light maps ----------")[1].split("bake(furniture,"); exec(compile(head, "bake", "exec"))
if os.environ.get("QUICK"): SAMPLES = 8; sc.cycles.samples = 8
bake(pieces["Surround"], "light_door", SIZE, 1)


def wear(obs, name, size):
    """Three greys in one picture: how open a place is (soft shadow where parts meet), how sharp an edge (where hands and years polish it), and how open it is nearby."""
    for o in obs: o.data.uv_layers.active = o.data.uv_layers.new(name="Light")
    bpy.ops.object.select_all(action="DESELECT"); [o.select_set(True) for o in obs]; bpy.context.view_layer.objects.active = obs[0]
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT"); bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=2 / size, margin_method="FRACTION", area_weight=0); bpy.ops.object.mode_set(mode="OBJECT")
    img = bpy.data.images.new(name, size, size, float_buffer=True, alpha=False)
    for m in {m for o in obs for m in o.data.materials}:
        t = m.node_tree; nd = t.nodes; out = next(n for n in nd if n.type == "OUTPUT_MATERIAL"); em, mix, geo = nd.new("ShaderNodeEmission"), nd.new("ShaderNodeCombineColor"), nd.new("ShaderNodeNewGeometry"); wide, near = nd.new("ShaderNodeAmbientOcclusion"), nd.new("ShaderNodeAmbientOcclusion")
        wide.samples = near.samples = 24; wide.inputs["Distance"].default_value = .45; near.inputs["Distance"].default_value = .06; t.links.new(wide.outputs["AO"], mix.inputs[0]); t.links.new(geo.outputs["Pointiness"], mix.inputs[1]); t.links.new(near.outputs["AO"], mix.inputs[2]); t.links.new(mix.outputs[0], em.inputs[0]); t.links.new(em.outputs[0], out.inputs["Surface"])
        n = nd.new("ShaderNodeTexImage"); n.image = img; nd.active = n
    sc.render.bake.margin = 4; sc.cycles.samples = 24; bpy.ops.object.bake(type="EMIT", use_clear=True); a = np.empty(size * size * 4, np.float32); img.pixels.foreach_get(a); a = a.reshape(size, size, 4)[::-1, :, :3]; np.save(os.path.join(os.environ.get("BAKE_DIR", ROOT), name + ".npy"), a.astype(np.float16)); print("BAKED", name, a.mean((0, 1)))
    for o in obs: o.data.uv_layers.active = o.data.uv_layers["UVMap"]; o.data.uv_layers["UVMap"].active_render = True


wear([pieces["Frame"], pieces["Leaf"]], "door_wear", 2048)
# ---------- export ----------
for m in bpy.data.materials:
    for n in [n for n in m.node_tree.nodes if n.type == "TEX_IMAGE"]: m.node_tree.nodes.remove(n)
for c in extra: bpy.data.objects.remove(c)
bpy.ops.object.select_all(action="DESELECT")
for k, o in pieces.items():
    if k != "Surround": o.data.transform(Matrix.Rotation(math.pi / 2, 4, "X") @ WORLD.inverted())  # back to the door's own metres, as glTF turns them
    o.data.color_attributes.active_color = o.data.color_attributes["tint"]; o.hide_render = False; o.select_set(True)
bpy.ops.export_scene.gltf(filepath=os.path.join(os.environ.get("BAKE_DIR", ROOT), "door.glb"), use_selection=True, export_format="GLB", export_yup=True, export_vertex_color="ACTIVE", export_apply=True,
    export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6, export_draco_position_quantization=15, export_draco_texcoord_quantization=13)
print("EXPORTED")
