"""Puts your newest aircraft on the hall's table: finds the newest STEP file, splits its surfaces into components and writes a small model the hall can show.

    python -m venv local/cadenv
    local/cadenv/Scripts/python -m pip install -r tools/drone/requirements.txt      (local/cadenv/bin/python on Linux and macOS)
    local/cadenv/Scripts/python tools/drone/update.py

Where to look is set in .env:
    MERLIN_CAD         files or patterns, separated by ";". Default: handoffs/**/*.step
    MERLIN_CAD_PREFER  when several files were saved together, the one whose name contains this
Everything it writes goes to local/drone, which Git ignores: your design never leaves this computer. Without a new file it does nothing.

Names: local/drone/names.json may name components by where their middle lies, in metres in the file's own axes, first match wins:
    [{"name": "Left wing", "min": [-1, 0, -1], "max": [1, 9, 1]}]
"""
import glob, json, os, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "local" / "drone"


def setting(key, default=""):
    if key in os.environ: return os.environ[key]
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            k, eq, v = line.partition("=")
            if eq and k.strip() == key: return v.strip().strip("\"'")
    return default


def newest():
    found = {}
    for pattern in setting("MERLIN_CAD", "handoffs/**/*.step").split(";"):
        pattern = pattern.strip()
        if not pattern: continue
        for f in glob.glob(pattern if os.path.isabs(pattern) else str(ROOT / pattern), recursive=True):
            if f.lower().endswith((".step", ".stp")) and os.path.getsize(f) > 2000: found[f] = os.path.getmtime(f)
    if not found: return None
    last = max(found.values()); together = [f for f, t in found.items() if last - t < 3600]
    prefer = setting("MERLIN_CAD_PREFER").lower()
    return max(together, key=lambda f: (bool(prefer) and prefer in os.path.basename(f).lower(), found[f], f))


def components(scene):
    """The largest surfaces are the body, and whatever hangs together once they are taken away is a component."""
    import numpy as np, trimesh
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    parts = [g for g in scene.dump() if len(g.faces)]
    area = np.array([g.area for g in parts]); body = area > area.max() * .5
    # Two surfaces touch when they share at least two points of their edges.
    keys = {}
    for i, g in enumerate(parts):
        for k in {tuple(v) for v in np.round(g.vertices * 20000).astype(int)}: keys.setdefault(k, []).append(i)
    pairs = {}
    for who in keys.values():
        who = [w for w in who if not body[w]]
        for a in who:
            for b in who:
                if a < b: pairs[a, b] = pairs.get((a, b), 0) + 1
    link = [p for p, n in pairs.items() if n >= 2]; n = len(parts)
    graph = coo_matrix((np.ones(len(link)), ([p[0] for p in link], [p[1] for p in link])), shape=(n, n)) if link else coo_matrix((n, n))
    _, label = connected_components(graph, directed=False)
    groups = {"body": [g for i, g in enumerate(parts) if body[i]]}
    whole = np.ptp(np.array([b for g in parts for b in g.bounds]), 0).max()
    for l in set(label[~body]):
        gs = [parts[i] for i in range(n) if label[i] == l and not body[i]]
        small = np.ptp(np.array([b for g in gs for b in g.bounds]), 0).max() < .02 * whole  # a cap or a hole belongs to the body
        if small: groups["body"] += gs
        else: groups[int(l)] = gs
    out = []
    for k, gs in groups.items():
        m = trimesh.util.concatenate(gs); out.append(("Body" if k == "body" else "", m))
    return out


def main():
    src = newest()
    if not src: print("No STEP file found. Set MERLIN_CAD in .env."); return 0
    stamp = {"file": os.path.basename(src), "saved": int(os.path.getmtime(src)), "bytes": os.path.getsize(src), "tool": int(os.path.getmtime(__file__))}
    names_file, info = OUT / "names.json", OUT / "drone.json"
    if names_file.exists(): stamp["names"] = int(names_file.stat().st_mtime)
    if info.exists() and (OUT / "drone.glb").exists() and json.loads(info.read_text(encoding="utf-8")).get("stamp") == stamp: print("Up to date:", stamp["file"]); return 0
    import cascadio, numpy as np, trimesh
    OUT.mkdir(parents=True, exist_ok=True); t = time.time(); raw = OUT / "raw.glb"
    if cascadio.step_to_glb(src, str(raw), tol_linear=.6, tol_angular=.4, merge_primitives=False) != 0: print("This STEP file could not be read:", stamp["file"]); return 1
    scene = trimesh.load(str(raw), process=False); found = components(scene); raw.unlink()
    rules = json.loads(names_file.read_text(encoding="utf-8")) if names_file.exists() else []
    named = {}
    for name, m in found:
        c = m.bounds.mean(0)
        for r in rules if name != "Body" else []:
            if all(r["min"][i] <= c[i] <= r["max"][i] for i in range(3)): name = r["name"]; break
        named.setdefault(name or f"Part {len(named)}", []).append(m)
    lo, hi = np.min([m.bounds[0] for _, m in found], 0), np.max([m.bounds[1] for _, m in found], 0); size = float((hi - lo).max())
    turn = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]]) / size  # Z up in CAD, Y up in the hall; the longest side becomes 1
    out, listed = trimesh.Scene(), []
    for name, ms in named.items():
        m = trimesh.util.concatenate(ms); v = (m.vertices - (lo + hi) / 2) @ turn.T; normals = m.vertex_normals @ (turn.T * size)
        out.add_geometry(trimesh.Trimesh(v, m.faces, vertex_normals=normals, process=False), node_name=name, geom_name=name)
        listed.append({"name": name, "size_mm": [round(float(x) * 1000) for x in m.extents], "triangles": len(m.faces)})
    part = OUT / "new.glb"; part.write_bytes(out.export(file_type="glb", include_normals=True)); os.replace(part, OUT / "drone.glb")
    info.write_text(json.dumps({"stamp": stamp, "file": stamp["file"], "saved": stamp["saved"], "size_mm": [round(float(x) * 1000) for x in hi - lo], "parts": listed}, indent=1), encoding="utf-8")
    print(f"{stamp['file']}: {len(listed)} components, {sum(p['triangles'] for p in listed)} triangles, {time.time() - t:.0f} s")
    for p in listed: print(" ", p)
    return 0


if __name__ == "__main__": sys.exit(main())
