"""Draws the orb icon: tools/launcher/merlin.ico, merlin-stop.ico and the hall's own browser icon.  python tools/launcher/icon.py"""
import math, os
from PIL import Image, ImageChops, ImageDraw, ImageFilter
HERE = os.path.dirname(os.path.abspath(__file__)); S = 1024

def orb(points, cold=False):
    hue = (lambda r, g, b: (int(g * .55), int(g * .68), int(r * .62))) if cold else (lambda r, g, b: (r, g, b))
    base = Image.new("RGBA", (S, S)); d = ImageDraw.Draw(base); R = S * .455; c = S / 2
    for i in range(120, 0, -1): k = i / 120; q = R * k; d.ellipse((c - q, c - q, c + q, c + q), fill=(*hue(int(26 + 130 * (1 - k) ** 1.6), int(9 + 52 * (1 - k) ** 1.8), int(4 + 8 * (1 - k))), 255))
    light = Image.new("RGB", (S, S)); l = ImageDraw.Draw(light); pts = []
    for i in range(points):
        y = 1 - 2 * (i + .5) / points; a = i * 2.39996 + .5; r = math.sqrt(1 - y * y); x, z = r * math.cos(a), r * math.sin(a); pts.append((c + x * R * .93, c + y * R * .93, z))
    for i, p in enumerate(pts):
        near = sorted(range(points), key=lambda j: (p[0] - pts[j][0]) ** 2 + (p[1] - pts[j][1]) ** 2 + ((p[2] - pts[j][2]) * R) ** 2)[1:4]
        for j in near: k = .35 + .3 * (p[2] + pts[j][2] + 2) / 2; l.line((*p[:2], *pts[j][:2]), fill=hue(int(255 * k), int(140 * k), int(45 * k)), width=max(5, int(S * 5 / 16 / math.sqrt(points) / 6)))
        l.line((c, c, *p[:2]), fill=hue(92, 40, 10), width=4)
    for x, y, z in pts: q = S * (.012 + .012 * (z + 1) / 2) * math.sqrt(40 / points); l.ellipse((x - q, y - q, x + q, y + q), fill=hue(255, 214, 140))
    q = S * .062; l.ellipse((c - q, c - q, c + q, c + q), fill=hue(255, 240, 205))
    glow = ImageChops.add(light, ImageChops.add(light.filter(ImageFilter.GaussianBlur(14)), light.filter(ImageFilter.GaussianBlur(46)), scale=.8)); rgb = ImageChops.add(base.convert("RGB"), glow)
    ring = ImageDraw.Draw(rgb); ring.ellipse((c - R, c - R, c + R, c + R), outline=hue(255, 150, 52), width=int(S * .02))
    mask = Image.new("L", (S, S)); ImageDraw.Draw(mask).ellipse((c - R, c - R, c + R, c + R), fill=255); rgb.putalpha(mask); return rgb

def save(name, cold):
    big, small = orb(44, cold), orb(13, cold)  # fewer, larger nodes where there is no room for detail
    sizes = [256, 128, 64, 48, 32, 24, 16]; ims = [(big if s >= 64 else small).resize((s, s), Image.LANCZOS) for s in sizes]
    ims[0].save(os.path.join(HERE, name), sizes=[(s, s) for s in sizes], append_images=ims[1:]); return big
save("merlin.ico", False).resize((256, 256), Image.LANCZOS).save(os.path.join(HERE, "../../frontend/app/icon.png")); save("merlin-stop.ico", True)
