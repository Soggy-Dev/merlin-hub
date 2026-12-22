"""Merlin's workshop at the far end of the hall: every piece in one file, workshop.glb. Read by characters.py, whose helpers it uses.
Each piece is a part of its own, standing at its own origin with its back towards +Y; Workshop.tsx puts them in their places, some of them several times.
How a surface behaves goes into the second texture coordinate: 0 matt, 1 metal, 2/3/4 wood with its grain along x/z/y, 5 stone, 6 staves. The first one says how much it shines.
"""
KIND = {"mt": 1, "wx": 2, "wz": 3, "wy": 4, "st": 5, "sv": 6}
SPOT = {}  # where each part stands while its shading is baked, far enough from the others


def workshop():
    R = random.Random(11); m = lambda n, c, r=.7, k=0.: mat(n, c, r, k)
    wx, wz, wy = (m(n, (.150, .074, .032), .62) for n in ("wx_oak", "wz_oak", "wy_oak")); dx, dz = m("wx_dark", (.088, .042, .020), .6), m("wz_dark", (.088, .042, .020), .6)
    iron, steel, brass, copper = m("mt_iron", (.060, .054, .050), .5, 1), m("mt_steel", (.42, .43, .46), .28, 1), m("mt_brass", (.62, .38, .11), .25, 1), m("mt_copper", (.55, .21, .09), .28, 1)
    stones = [m(f"st_{i}", c, .92) for i, c in enumerate(((.255, .205, .155), (.225, .180, .135), (.290, .235, .180), (.205, .160, .120)))]; soot = m("st_soot", (.020, .015, .012), .98)
    hide = [m(f"hide{i}", c, .55) for i, c in enumerate(((.20, .035, .022), (.035, .060, .13), (.040, .095, .050), (.21, .105, .035), (.090, .032, .085), (.115, .058, .030), (.17, .14, .10)))]
    leaf, wax, gold, red, clay, cork = m("leaf", (.56, .45, .27), .9), m("wax", (.80, .66, .44), .5), m("mt_gold", (.72, .47, .13), .3, 1), m("wool", (.24, .022, .020), .95), m("clay", (.30, .125, .060), .6), m("cork", (.30, .17, .08), .9)
    box = lambda s, l, mm, b=.008, rot=(0, 0, 0), cuts=0: rbox(s, l, mm, min(b, min(s) * .45), rot, cuts)
    n = [0]

    def put(name, obs, pivot=(0, 0, 0), same=None):
        ob = part(name, obs, pivot); i = SPOT[same][2] if same else n[0]; n[0] += 0 if same else 1; SPOT[name] = (i % 4 * 6., i // 4 * 6., i); ob.location.x += SPOT[name][0]; ob.location.y += SPOT[name][1]; return ob

    def candle(x, y, z, h=.16, stick=True):
        o = [turned([(0, 0), (.055, 0), (.058, .008), (.020, .018), (.014, .05), (.022, .062), (.022, .072), (0, .072)], brass, (x, y, z), n=14)] if stick else []; z += .066 if stick else 0
        return o + [turned([(0, 0), (.019, 0), (.018, h * .6), (.020, h * .9), (.014, h), (0, h - .006)], wax, (x, y, z), n=12)] + [tube([(x + .016, y - .004, z + h * .95), (x + .020, y - .005, z + h * .7), (x + .019, y - .005, z + h * .45)], [.004, .006, .004], wax, 2)]

    def lying(x, y, z, k, turn=0.):
        o = []
        for i in range(k):
            h = R.uniform(.035, .06); a = turn + R.uniform(-.25, .25); H = R.choice(hide); w, d = R.uniform(.22, .28), R.uniform(.16, .20)
            o += [box((w, d, h), (x, y, z + h / 2), H, .006, (0, 0, a)), box((w - .012, d + .002, h - .014), (x, y, z + h / 2), leaf, .002, (0, 0, a))]; z += h + .001
        return o

    # ---- a tall bookcase; its deep foot swallows the stone bench along the wall
    W, D, B, F, T = 1.72, .60, .92, .64, 3.02
    c = [box((W, B, .10), (0, -B / 2, .05), dx, .02), box((W - .04, B - .04, F - .10), (0, -B / 2, .37), wx, .008, cuts=2), box((W + .04, B + .03, .05), (0, -B / 2, F + .025), dx, .015, cuts=2)]
    for i in (-1, 1):
        c += [box((W / 2 - .12, .02, .40), (i * W / 4, -B + .012, .37), dx, .008), box((W / 2 - .22, .03, .30), (i * W / 4, -B + .010, .37), wz, .012), ball((i * .075, -B - .015, .38), .017, brass, 10)]
        c += [box((.07, D, T - F), (i * (W / 2 - .035), -D / 2, (T + F) / 2), wz, .008, cuts=2), turned([(0, F + .05), (.045, F + .05), (.045, F + .11), (.028, F + .14), (.024, 1.6), (.034, 1.64), (.024, 1.68), (.026, T - .14), (.042, T - .08), (.042, T), (0, T)], dz, (i * (W / 2 - .035), -D - .005, 0), n=12)]
    c += [box((W - .1, .02, T - F), (0, -.015, (T + F) / 2), dz, .002, cuts=4), box((W + .06, D + .05, .06), (0, -D / 2 - .01, T + .02), dx, .012), box((W + .16, D + .10, .06), (0, -D / 2 - .02, T + .08), wx, .02)]
    c += [turned([(0, 0), (.045, 0), (.030, .03), (.050, .08), (.030, .13), (.008, .17), (0, .17)], dz, (i * (W / 2 - .02), -D + .02, T + .11), n=12) for i in (-1, 1)] + [plate([(-.42, 0), (-.30, .07), (-.12, .09), (0, .17), (.12, .09), (.30, .07), (.42, 0)], .04, wx, (0, -D + .02, T + .11), .008)]
    rows = [F + .05, 1.16, 1.62, 2.08, 2.54]
    for j, z in enumerate(rows):
        if j: c.append(box((W - .13, D - .03, .035), (0, -D / 2, z - .018), wx, .006, cuts=1))
        x, end = -W / 2 + .085, W / 2 - .085; top = (rows + [T])[j + 1] - z - .04
        while x < end - .05:
            q = R.random()
            if q < .10 and end - x > .34: c += lying(x + .15, -.36, z, R.choice((2, 3, 4))); x += .31; continue
            if q < .15 and end - x > .22:  # a jar with a cloth lid
                r = R.uniform(.055, .075); h = r * 2.5; c += [turned([(0, 0), (r * .8, 0), (r, h * .25), (r, h * .7), (r * .7, h * .85), (r * .75, h)], clay, (x + r + .02, -.38, z), n=14), turned([(r * .8, h - .02), (r * .78, h + .012), (0, h + .02)], leaf, (x + r + .02, -.38, z), n=14)]; x += 2 * r + .04; continue
            if q < .19 and end - x > .30:  # scrolls, their ends to the front
                for u, v in ((0, 0), (1, 0), (2, 0), (.5, 1), (1.5, 1), (1, 2)): c.append(turned([(0, 0), (.026, 0), (.037, .006), (.037, .38), (0, .38)], leaf, (x + .045 + u * .078, -.52, z + .038 + v * .068), (-math.pi / 2, 0, 0), 9))
                x += .27; continue
            w, h, d = R.uniform(.032, .068), R.uniform(.62, .97) * top, R.uniform(.20, .26); H = R.choice(hide); y = -.52 + d / 2 + R.uniform(0, .035)
            if x + w > end: break
            c.append(box((w - .003, d, h), (x + w / 2, y, z + h / 2), H, .007)); c.append(box((w - .012, d - .02, .006), (x + w / 2, y + .008, z + h + .001), leaf, .001))
            if R.random() < .45: c += [box((w, .004, .012), (x + w / 2, y - d / 2 - .001, z + h * f), gold, .001) for f in (.16, .82)]
            x += w
    put("Case", c)

    # ---- its ladder, upright; it is leaned against the shelves in the hall
    l = [box((.055, .035, 3.35), (s * .20, 0, 1.675), wz, .008, cuts=2) for s in (-1, 1)] + [turned([(0, -.21), (.016, -.21), (.019, 0), (.016, .21), (0, .21)], wx, (0, 0, .30 + .30 * i), (0, math.pi / 2, 0), 10) for i in range(10)]
    l += [tube([(s * .20, 0, 3.32), (s * .20, .06, 3.40), (s * .20, .14, 3.36), (s * .20, .15, 3.28)], [.011] * 4, iron, 4) for s in (-1, 1)]; put("Ladder", l)

    # ---- the great hearth
    c = [box((2.42, 1.50, .09), (0, -.75, .045), stones[1], .02, cuts=3)]; o0, o1, H = .62, 1.02, 1.62  # half the opening, half the whole, top of the arch
    for s in (-1, 1):
        for i in range(5): c.append(box((.40 - .02 * (i % 2), .92 - .02 * (i % 2), .232), (s * (o0 + .20), -.46, .09 + .118 + i * .236), R.choice(stones), .022, (0, 0, R.uniform(-.01, .01)), 2))
        c.append(turned([(0, .09), (.115, .09), (.115, .17), (.080, .22), (.068, .26), (.064, 1.02), (.082, 1.06), (.072, 1.10), (.120, 1.22), (.120, 1.27), (0, 1.27)], stones[2], (s * (o0 + .22), -.97, 0), n=18))
    k = 9
    for i in range(k):  # wedge-shaped stones over a flat pointed arch
        a0, a1 = math.pi * (1 - i / k), math.pi * (1 - (i + 1) / k); p = lambda a, r, q: (r * math.cos(a), .98 + q * math.sin(a) ** .85)
        c.append(plate([p(a0, o0, .30), p(a1, o0, .30), p(a1, .86, .56), p(a0, .86, .56)], .90 if i != k // 2 else .98, stones[i % 4], (0, -.46, .02), .012))
    c += [box((2.02, .86, .22), (0, -.45, 1.60), stones[0], .02, cuts=3)]
    for s in (-1, 1): c.append(box((.22, .84, .40), (s * .92, -.45, 1.40), stones[3], .02))
    c += [box((2.34, 1.10, .12), (0, -.55, 1.77), stones[2], .035, cuts=3), box((2.18, 1.00, .06), (0, -.50, 1.685), stones[1], .025, cuts=2)]
    for i in range(8):  # the hood, narrowing towards the vault
        z = 1.83 + i * .29; w, d = 1.80 - .115 * i, .84 - .045 * i; q = 3 if i % 2 else 2
        for j in range(q): c.append(box((w / q - .008, d, .284), (-w / 2 + w / q * (j + .5), -d / 2, z + .145), R.choice(stones), .018, cuts=1))
    c += [box((1.10, .62, .10), (0, -.30, 4.20), stones[2], .03)]
    c += [box((1.30, .06, 1.50), (0, -.05, .80), soot, .004, cuts=3), box((.02, .86, 1.2), (-o0 - .005, -.45, .69), soot, .002, cuts=2), box((.02, .86, 1.2), (o0 + .005, -.45, .69), soot, .002, cuts=2), box((1.24, .84, .02), (0, -.46, .10), soot, .002, cuts=3)]
    c += [plate([(-.25, .34), (.25, .34), (.26, 0), (.18, -.22), (0, -.37), (-.18, -.22), (-.26, 0)], .05, iron, (0, -.80, 2.62), .014, (-.10, 0, 0)), plate([(-.20, .29), (.20, .29), (.21, 0), (.14, -.18), (0, -.30), (-.14, -.18), (-.21, 0)], .05, red, (0, -.825, 2.62), .010, (-.10, 0, 0))]
    c += [plate([(.13 * (1 if i % 2 else .40) * math.sin(i * math.pi / 4 + math.pi / 4), .13 * (1 if i % 2 else .40) * math.cos(i * math.pi / 4 + math.pi / 4)) for i in range(8)], .03, gold, (0, -.850, 2.64), .006, (-.10, 0, 0))]
    for s in (-1, 1):  # fire dogs, and iron swords crossed over the shield's back
        c += [turned([(0, .10), (.05, .10), (.05, .12), (.018, .15), (.015, .42), (.026, .45), (.034, .49), (.020, .53), (0, .54)], iron, (s * .36, -.80, 0), n=12), box((.03, .52, .03), (s * .36, -.52, .22), iron, .006)]
    bark = m("wx_bark", (.090, .048, .024), .95); char = m("char", (.020, .015, .012), .95)
    for i, (x, y, z, a, r) in enumerate(((0, -.62, .30, .05, .070), (.03, -.40, .29, -.07, .078), (-.04, -.50, .42, .12, .062), (.10, -.52, .16, -.2, .055))): c += [turned([(0, -.42), (r * .9, -.42), (r, -.38), (r * 1.04, 0), (r * .96, .38), (r * .85, .42), (0, .42)], bark if i % 2 else char, (x, y, z), (0, math.pi / 2, a), 12)]
    c += [tube([(-.50, -.12, .95), (-.50, -.70, 1.12), (0, -.72, 1.12)], [.013, .013, .011], iron, 5), tube([(0, -.72, 1.12), (.012, -.72, 1.0), (0, -.72, .97)], [.006] * 3, iron, 4)]  # a crane with a pot
    c += [turned([(0, .62), (.09, .625), (.150, .67), (.172, .75), (.160, .83), (.135, .87), (.150, .885), (.150, .90), (.125, .895), (.115, .85), (0, .80)], iron, (0, -.72, 0), n=22), tube([(-.14, -.72, .88), (-.08, -.72, .97), (.08, -.72, .97), (.14, -.72, .88)], [.006] * 4, iron, 4)]
    c += candle(-.88, -.80, 1.83, .20) + candle(-.72, -.92, 1.83, .13) + candle(.86, -.84, 1.83, .22) + lying(.50, -.88, 1.83, 2, .2) + [turned([(0, 0), (.055, 0), (.085, .06), (.075, .14), (.030, .19), (.028, .23), (.045, .25)], clay, (-.42, -.90, 1.83), n=18)]
    for i, (x, h) in enumerate(((1.12, 1.02), (1.19, 1.08), (1.16, .96))): c += [tube([(x, -1.10 - .05 * i, .10), (x, -1.02 - .02 * i, h)], [.008, .008], iron, 1), ball((x, -1.018 - .02 * i, h + .015), .018, brass, 10)]
    glow = mat("ember", (.9, .25, .04), .6); put("Chimney", c); put("Embers", [ball((R.uniform(-.44, .44), R.uniform(-.70, -.24), .125 + R.uniform(0, .03)), (R.uniform(.02, .045), R.uniform(.02, .04), .02), glow, 8, (0, 0, R.uniform(0, 3))) for _ in range(46)], same="Chimney")

    # ---- the alchemist's bench, under a beam for herbs
    L, P, Z = 2.10, .82, .90
    c = [box((L, P, .07), (0, 0, Z - .035), wx, .014, cuts=3), box((L - .16, P - .14, .11), (0, 0, Z - .125), dx, .006, cuts=1), box((L - .20, P - .16, .035), (0, 0, .22), wx, .006, cuts=2)]
    for x in (-1, 1):
        for y in (-1, 1): c.append(turned([(0, 0), (.052, 0), (.052, .06), (.034, .09), (.050, .16), (.050, .28), (.030, .33), (.044, .48), (.054, .56), (.034, .68), (.052, .72), (.052, .84), (0, .84)], dz, (x * (L / 2 - .10), y * (P / 2 - .10), 0), n=14))
        c += [box((.08, .08, 2.45), (x * (L / 2 + .02), P / 2 + .03, 1.225), wz, .010, cuts=2), tube([(x * (L / 2 + .02), P / 2 + .03, 2.10), (x * (L / 2 - .16), P / 2 + .03, 2.27), (x * (L / 2 - .30), P / 2 + .03, 2.41)], [.030] * 3, dx, 3)]
    c += [box((L + .34, .11, .11), (0, P / 2 + .03, 2.46), wx, .014, cuts=3)] + [box((L, .20, .03), (0, P / 2 - .06, z), wx, .005, cuts=2) for z in (1.30, 1.66)] + [box((L, .02, .80), (0, P / 2 + .03, 1.32), dx, .003, cuts=3)]
    glass, liquid = [], []; hues = [(.10, .95, .35), (.55, .18, 1.), (.10, .62, 1.), (1., .42, .06), (1., .10, .22), (.75, .95, .12)]; G = m("glass", (.75, .9, .85), .1); lq = [m(f"liquid{i}", h, .3) for i, h in enumerate(hues)]

    def flask(x, y, z, r, hue, neck=.10, fill=.55, tall=False):
        b = [(0, .004), (r * .75, .004), (r, r * .25), (r * .86, r * 1.0), (r * .30, r * 1.9)] if tall else [(0, .004), (r * .5, .006), (r * .9, r * .42), (r, r * .95), (r * .84, r * 1.5), (r * .36, r * 1.95)]
        t = b[-1][1]; glass.append(turned(b + [(r * .28, t + neck * .3), (r * .27, t + neck), (r * .36, t + neck + .006)], G, (x, y, z), n=20)); top = t * fill; q = []
        for (r0, z0), (r1, z1) in zip(b, b[1:]):
            q.append((r0 * .92, z0 + .004))
            if z1 > top: f = (top - z0) / (z1 - z0); q += [((r0 + (r1 - r0) * f) * .92, top), (0, top)]; break
        liquid.append(turned(q, lq[hue], (x, y, z), n=18))

    def stand(x, y, z, r, h):  # an iron ring on three legs, a small burner under it
        return [ring3((x, y, z + h), r, .007, iron, n=20)] + [tube([(x + r * math.cos(a), y + r * math.sin(a), z + h), (x + r * 1.25 * math.cos(a), y + r * 1.25 * math.sin(a), z)], [.006, .006], iron, 1) for a in (.5, 2.6, 4.7)] + [turned([(0, 0), (.040, 0), (.045, .02), (.030, .045), (.012, .050), (.012, .065), (0, .065)], brass, (x, y, z), n=14)]
    c += stand(-.42, -.06, Z, .062, .16); flask(-.42, -.06, Z + .155, .105, 0, .12); c += stand(.10, -.02, Z, .055, .14); flask(.10, -.02, Z + .135, .088, 1, .11)
    flask(-.14, -.22, Z, .072, 2, .09, .6, True); flask(.34, -.20, Z, .060, 3, .08, .5, True); flask(.52, .05, Z, .080, 5, .10, .5)
    # a copper still: pot, helmet and a long beak that drips into the yellow flask
    c += [turned([(0, 0), (.11, 0), (.125, .02), (.150, .10), (.140, .19), (.080, .25), (.070, .27), (.095, .30), (.110, .36), (.080, .43), (.030, .47), (.024, .50), (.012, .52), (0, .52)], copper, (.82, .06, Z), n=24), ring3((.82, .06, Z + .265), .076, .008, brass, n=24), tube([(.76, .05, Z + .40), (.66, .03, Z + .42), (.56, .04, Z + .34), (.525, .05, Z + .26)], [.026, .018, .012, .009], copper, 6)]
    c += [turned([(0, 0), (.055, 0), (.050, .015), (.070, .06), (.085, .10), (.076, .10), (.055, .05), (0, .035)], stones[2], (-.72, -.20, Z), n=18), tube([(-.72, -.20, Z + .05), (-.67, -.18, Z + .13), (-.63, -.165, Z + .19)], [.018, .010, .014], stones[2], 3)]  # mortar
    b0 = hide[4]; c += [box((.42, .29, .012), (-.86 + .0, .07, Z + .008), b0, .004, (0, 0, .22))] + [box((.19, .265, .024), (-.86 + s * .098 * math.cos(.22), .07 + s * .098 * math.sin(.22), Z + .026), leaf, .008, (0, s * .07, .22), 1) for s in (-1, 1)]
    c += candle(-.60, .18, Z, .19) + candle(.95, -.25, Z, .12)
    sx = .62; c += [turned([(0, 0), (.06, 0), (.05, .015), (.012, .03), (.009, .30), (0, .31)], brass, (sx, -.24, Z), n=14), tube([(sx - .13, -.24, Z + .285), (sx, -.24, Z + .30), (sx + .13, -.24, Z + .265)], [.004, .006, .004], brass, 3)]  # scales
    for s, z in ((-1, .285), (1, .265)): c += [turned([(0, 0), (.035, .004), (.048, .016), (.045, .016), (0, .006)], brass, (sx + s * .13, -.24, Z + z - .17), n=16)] + [tube([(sx + s * .13, -.24, Z + z), (sx + s * .13 + .045 * math.cos(a), -.24 + .045 * math.sin(a), Z + z - .155)], [.0015, .0015], brass, 1) for a in (.4, 2.5, 4.6)]
    for z in (1.315, 1.675):  # bottles and jars on the rack
        x = -L / 2 + .10
        while x < L / 2 - .08:
            r = R.uniform(.030, .052); h = R.uniform(.13, .24); H = R.choice(hide + [clay, clay]); y = P / 2 - .07
            if R.random() < .42 and h < .21: flask(x + r, y, z, r, R.randrange(6), .05, R.uniform(.5, .8), True); c.append(turned([(0, 0), (r * .24, 0), (r * .30, .025), (0, .025)], cork, (x + r, y, z + r * 1.9 + .045), n=8))
            else: c += [turned([(0, 0), (r, 0), (r, h * .60), (r * .45, h * .74), (r * .40, h * .94), (0, h * .94)], H, (x + r, y, z), n=12), turned([(0, 0), (r * .36, 0), (r * .40, .025), (0, .025)], cork, (x + r, y, z + h * .93), n=8), box((r * 1.1, .003, h * .22), (x + r, y - r, z + h * .32), leaf, .001)]
            x += 2 * r + R.uniform(.02, .06)
    c += lying(-.62, .05, .24, 4) + lying(-.25, -.05, .24, 2) + [turned([(0, 0), (.10, 0), (.14, .08), (.14, .20), (.09, .28), (.10, .31), (0, .31)], clay, (.25, .02, .24), n=18), turned([(0, 0), (.09, 0), (.12, .07), (.11, .16), (.07, .20), (.075, .23), (0, .23)], stones[0], (.62, -.02, .24), n=18)]
    put("Bench", c); put("Glass", glass, same="Bench"); put("Liquid", liquid, same="Bench")

    put("Candle", candle(0, 0, 0, .10))
    # ---- one bundle of herbs, hanging from its string
    green = [m(f"herb{i}", c_, .95) for i, c_ in enumerate(((.30, .34, .17), (.22, .27, .12), (.38, .37, .20)))]; h = [tube([(0, 0, 0), (0, 0, -.09)], [.003, .003], leaf, 1), turned([(.0, -.115), (.022, -.112), (.026, -.095), (.020, -.080), (0, -.078)], leaf, n=10)]
    for i in range(15):
        a = i * 2.4; w = .02 + .085 * math.sqrt((i + 1) / 15); L1 = R.uniform(.30, .42); tip = Vector((w * math.cos(a), w * math.sin(a), -.10 - L1)); mid = Vector((w * .35 * math.cos(a), w * .35 * math.sin(a), -.10 - L1 * .5)); h.append(tube([(0, 0, -.09), mid, tip], [.0025, .0022, .001], green[1], 2))
        for j in range(5):
            f = .42 + .145 * j; q = mid.lerp(tip, (f - .4) / .6); u = a + j * 1.9; h.append(ball(q + Vector((.017 * math.cos(u), .017 * math.sin(u), 0)), (.026, .010, .016), green[j % 3], 6, (.5, .8, u)))
    put("Herbs", h)

    # ---- the orrery: a stand and seven parts that turn about its column
    c = [turned([(0, .10), (.09, .10), (.10, .13), (.05, .17), (.036, .24), (.050, .34), (.034, .42), (.028, .82), (.046, .86), (.060, .92), (.036, .97), (.018, 1.0), (.016, 1.34), (0, 1.34)], brass, n=22), turned([(.30, 1.02), (.33, 1.02), (.335, 1.045), (.33, 1.07), (.30, 1.07), (.295, 1.045), (.30, 1.02)], brass, n=40), ball((0, 0, 1.46), .115, gold, 28)]
    c += [tube([(0, 0, .16), (.18 * math.cos(a), .18 * math.sin(a), .20), (.30 * math.cos(a), .30 * math.sin(a), .10), (.38 * math.cos(a), .38 * math.sin(a), .03)], [.026, .024, .020, .024], dx, 6) for a in (.5, 2.6, 4.7)] + [ball((.38 * math.cos(a), .38 * math.sin(a), .025), (.034, .034, .025), brass, 12) for a in (.5, 2.6, 4.7)]
    c += [tube([(.03 * math.cos(a), .03 * math.sin(a), 1.0), (.31 * math.cos(a), .31 * math.sin(a), 1.045)], [.008, .008], brass, 1) for a in (0, 2.09, 4.19)] + [plate([(.028 * (1 if j % 2 else .3) * math.sin(j * math.pi / 8), .19 * math.cos(j * math.pi / 8) * (1 if j % 2 else .72)) for j in range(16)], .004, gold, (0, 0, 1.46), .002, (0, 0, k_)) for k_ in (0, 1.57)]
    put("Orrery", c); planets = [m(f"pl{i}", c_, .35) for i, c_ in enumerate(((.45, .36, .28), (.75, .50, .24), (.10, .28, .52), (.55, .13, .05), (.66, .47, .30), (.64, .54, .34)))]
    for i, (r, s, z) in enumerate(((.26, .026, 1.10), (.38, .040, 1.14), (.52, .046, 1.18), (.66, .036, 1.22), (.86, .085, 1.26), (1.08, .070, 1.30))):
        o = [turned([(0, z - .015), (.026, z - .015), (.026, z + .015), (0, z + .015)], brass, n=14), tube([(-.10 - r * .12, 0, z), (0, 0, z), (r, 0, z)], [.011, .008, .007], brass, 1), ball((-.10 - r * .12, 0, z), .022, brass, 10), tube([(r, 0, z), (r, 0, 1.46 - s)], [.006, .005], brass, 1), ball((r, 0, 1.46), s, planets[i], 20)]
        if i == 5: o.append(turned([(.095, -.002), (.135, -.002), (.135, .002), (.095, .002), (.095, -.002)], gold, (r, 0, 1.46), (.42, .1, 0), 32))
        if i == 2: o += [ball((r + .085, 0, 1.485), .013, steel, 10), tube([(r, 0, 1.40), (r + .085, 0, 1.42), (r + .085, 0, 1.475)], [.003] * 3, brass, 3)]
        put(f"Planet{i}", o, same="Orrery")

    # ---- the map table; the map itself is laid on it in the hall
    L, P, Z = 2.40, 1.36, .80
    c = [box((L, P, .08), (0, 0, Z - .04), wx, .02, cuts=4), box((L - .3, P - .3, .10), (0, 0, Z - .13), dx, .008, cuts=1), box((L - .9, .10, .08), (0, 0, .22), dx, .012)]
    for x in (-1, 1): c += [box((.14, P - .30, .10), (x * (L / 2 - .38), 0, .05), dx, .02), box((.12, .50, .62), (x * (L / 2 - .38), 0, .40), wz, .02, cuts=1), box((.14, P - .36, .09), (x * (L / 2 - .38), 0, Z - .20), dx, .02)]
    c += candle(-1.02, .50, Z, .10) + candle(1.02, .46, Z, .07) + candle(.92, .54, Z, .11) + lying(-1.0, -.42, Z, 3, .4)
    for x, y, a, l_ in ((.98, -.50, .25, .50), (.90, -.40, .12, .46), (-.80, .56, .05, .44)): c += [turned([(0, -l_ / 2), (.022, -l_ / 2), (.030, -l_ / 2 + .004), (.030, l_ / 2 - .004), (.022, l_ / 2), (0, l_ / 2)], leaf, (x, y, Z + .030), (0, math.pi / 2, a), 12), turned([(.0305, -.012), (.032, 0), (.0305, .012)], red, (x, y, Z + .030), (0, math.pi / 2, a), 12)]
    c += [turned([(0, 0), (.075, 0), (.078, .012), (.070, .022), (.062, .014), (0, .012)], brass, (.52, .30, Z + .004), n=24), plate([(0, .052), (.007, 0), (0, -.052), (-.007, 0)], .003, red, (.52, .30, Z + .020), .001, (-math.pi / 2, 0, .6))]  # a compass
    for s in (-1, 1): c.append(tube([(-.22, .02, Z + .13), (-.22 + s * .05, .01, Z + .06), (-.22 + s * .075, 0, Z + .006)], [.007, .005, .0015], brass, 2))  # dividers, standing on the map
    c += [ball((-.22, .02, Z + .135), .012, brass, 10)] + [turned([(0, 0), (.020, 0), (.018, .006), (.006, .014), (.005, .036), (.012, .044), (.008, .056), (0, .058)], q, (x, y, Z + .004), n=12) for x, y, q in ((.18, -.20, red), (.30, -.05, steel), (-.48, .22, red), (-.05, .30, steel), (.02, -.32, gold))]  # little figures
    put("MapTable", c)

    # ---- armour on its stand
    c = [box((.62, .52, .07), (0, 0, .035), dx, .02, cuts=1), box((.52, .42, .05), (0, 0, .09), wx, .015), box((.07, .07, 1.35), (0, .05, .75), wz, .01)]; at = lambda o, sc, loc: (setattr(o, "scale", sc), setattr(o, "location", loc), o)[2]
    for s in (-1, 1):
        x = s * .115; c += [at(turned([(0, 0), (.058, 0), (.062, .05), (.052, .12), (.070, .28), (.060, .40), (.056, .44)], steel, n=18), (1, 1.12, 1), (x, 0, .13)), ball((x, -.045, .59), (.062, .055, .068), steel, 18), ring3((x, 0, .58), .064, .008, brass, n=20), at(turned([(.058, 0), (.080, .10), (.092, .26), (.088, .32)], steel, n=18), (1, 1.05, 1), (x, 0, .62)), ball((x, -.075, .145), (.054, .135, .045), steel, 18)]
        c += [ball((s * .265, 0, 1.40), (.115, .110, .100), steel, 22, (0, s * .35, 0)), ring3((s * .275, 0, 1.355), .108, .008, brass, (0, s * .35, 0), n=24), tube([(s * .285, 0, 1.36), (s * .315, -.01, 1.20), (s * .320, -.02, 1.08)], [.060, .054, .048], steel, 5), ball((s * .322, -.02, 1.07), (.056, .060, .055), steel, 16), tube([(s * .320, -.02, 1.06), (s * .318, -.05, .92), (s * .300, -.08, .82)], [.050, .046, .038], steel, 5), ball((s * .296, -.09, .77), (.042, .046, .062), steel, 14), ring3((s * .303, -.075, .835), .046, .007, brass, (.3, 0, 0), n=18)]
    c += [at(turned([(.150, 0), (.158, .04), (.188, .16), (.205, .28), (.190, .38), (.120, .44), (.085, .455)], steel, n=30), (1, .74, 1), (0, 0, 1.03)), ball((0, -.115, 1.24), (.135, .055, .155), steel, 22)] + [at(turned([(.156 + .016 * i, .05), (.168 + .016 * i, 0), (.160 + .016 * i, 0)], steel, n=28), (1, .76, 1), (0, 0, 1.015 - .045 * i)) for i in range(4)] + [at(ring3((0, 0, 0), .158, .012, brass, n=30), (1, .75, 1), (0, 0, 1.045))]
    c += [at(turned([(.090, 0), (.086, .05), (.076, .075)], steel, n=22), (1, .95, 1), (0, 0, 1.475)), at(turned([(.088, 0), (.105, .03), (.112, .12), (.108, .19), (.080, .25), (.036, .285), (0, .292)], steel, n=26), (1, 1.14, 1), (0, -.005, 1.545)), plate([(-.085, .012), (.085, .012), (.085, -.006), (.012, -.010), (.010, -.10), (-.010, -.10), (-.012, -.010), (-.085, -.006)], .05, soot, (0, -.108, 1.690), .002), at(ring3((0, 0, 0), .110, .007, brass, n=26), (1, 1.14, 1), (0, -.005, 1.735))]
    c += [tube([(0, .02, 1.83), (0, .06, 1.95), (0, .17, 1.96), (0, .25, 1.80)], [.012, .035, .045, .012], red, 7)]
    c += [box((.040, .010, .92), (0, -.235, .60), steel, .004), box((.21, .028, .026), (0, -.235, 1.06), brass, .008), box((.026, .024, .15), (0, -.235, 1.15), hide[5], .008), ball((0, -.235, 1.24), .024, brass, 12)]  # a sword, point down
    put("Armour", c)

    # ---- barrel
    sv = m("sv_oak", (.165, .086, .038), .65); c = [turned([(0, .02), (.235, .02), (.245, 0), (.262, 0), (.300, .18), (.318, .40), (.300, .62), (.262, .80), (.245, .80), (.235, .775), (0, .775)], sv, n=28)]
    for z, r in ((.045, .274), (.19, .3035), (.61, .3035), (.755, .274)): c.append(turned([(r - .004, z - .022), (r + .007, z - .020), (r + .007 + (.004 if z < .4 else -.004), z + .020), (r - .004, z + .022)], iron, n=28))
    put("Barrel", c)
    # ---- a stack of firewood, a pail
    c = [turned([(0, -.27), (r, -.27), (r, .27), (0, .27)], m("wy_bark", (.105, .058, .030), .95), (x, 0, z), (math.pi / 2, 0, R.uniform(-.05, .05)), 9) for x, z, r in ((-.24, .075, .075), (-.08, .070, .070), (.08, .078, .078), (.25, .072, .072), (-.16, .200, .068), (.0, .205, .074), (.17, .205, .070), (-.08, .325, .066), (.09, .330, .070), (.0, .445, .062))]
    put("Logs", c)
