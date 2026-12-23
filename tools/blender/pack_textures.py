"""Web copies of the CC0 Poly Haven textures and the baked light maps.  python tools/blender/pack_textures.py <bake dir>   or   --probe <probe.png>"""
import os, sys
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "frontend/public/hall"); SRC = os.path.join(ROOT, "design-refs/textures")
SCALE = 2.0  # LIGHT_SCALE in hall.py and HallModel.tsx
if "--probe" in sys.argv:  # the file that /hall?probe saves: what polished metal mirrors. It has to stay lossless, because its lower half holds exponents.
    Image.open(sys.argv[sys.argv.index("--probe") + 1]).convert("RGB").save(os.path.join(OUT, "probe.webp"), lossless=True, method=6); sys.exit()
for name in [n for n in ("light_hall", "light_furniture", "light_vault", "light_door") if os.path.exists(os.path.join(sys.argv[1], n + ".npy"))]:  # vault.py and vault_door.py bake the last two
    a = np.load(os.path.join(sys.argv[1], name + ".npy")).astype(np.float32)
    a = np.stack([gaussian_filter(a[..., c], .7) for c in range(3)], -1); v = np.clip(a / SCALE, 0, 1)
    s = np.where(v <= .0031308, v * 12.92, 1.055 * v ** (1 / 2.4) - .055) * 255
    s += np.random.default_rng(1).uniform(-.5, .5, s.shape[:2])[..., None]  # dither: most of the hall is near black
    Image.fromarray(np.uint8(np.clip(s + .5, 0, 255))).save(os.path.join(OUT, name + ".webp"), quality=94, method=4)
    print(name, a.shape, "clipped %.3f%%" % (100 * (a.max(-1) > SCALE).mean()))
if os.path.exists(os.path.join(sys.argv[1], "door_wear.npy")):  # vault_door.py: open to the light, sharp, open close by
    a = np.load(os.path.join(sys.argv[1], "door_wear.npy")).astype(np.float32); a[..., 1] = np.clip((a[..., 1] - .5) * 5 + .5, 0, 1); h = a.shape[0] // 2; a = a.reshape(h, 2, h, 2, 3).mean((1, 3))
    Image.fromarray(np.uint8(np.clip(a * 255 + .5, 0, 255))).save(os.path.join(OUT, "door_wear.webp"), quality=90, method=6); print("door_wear", a.shape)
if "--maps" in sys.argv:  # then textures_ktx2.mjs turns each into what the hall loads
    for t, size in (("medieval_blocks_03", 2048), ("monastery_stone_floor", 2048), ("concrete_floor_worn_001", 1024), ("wood_table_worn", 2048)):
        for k in ("Diffuse", "nor_gl", "Rough"):
            Image.open(os.path.join(SRC, f"{t}_{k}.jpg")).convert("RGB").resize((size, size), Image.LANCZOS).save(os.path.join(OUT, "tex", f"{t}_{k}.webp"), quality=88 if k == "nor_gl" else 80, method=4)
