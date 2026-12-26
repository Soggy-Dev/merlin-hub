"""This computer and M.E.R.L.I.N's own entries. Nothing is started, changed or stopped: programs are only asked whether they answer."""
import ctypes
import shutil
import sys
import time
from typing import Any, Dict, List

from .. import config
from . import Item, Source, host, plain, when


def memory() -> Dict[str, float]:
    """Total and free memory in GB."""
    if sys.platform == "win32":
        class Status(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in ("total", "free", "a", "b", "c", "d", "e")]
        s = Status(length=ctypes.sizeof(Status))
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))
        return {"total": s.total / 2**30, "free": s.free / 2**30}
    with open("/proc/meminfo", encoding="ascii") as f:
        v = {line.split(":")[0]: int(line.split()[1]) / 2**20 for line in f}
    return {"total": v["MemTotal"], "free": v["MemAvailable"]}


def pc(cfg: Dict[str, Any], read) -> List[Item]:
    out = []
    add = lambda name, text, bad: out.append({"id": name, "title": name, "text": text, "extra": {"bad": bad}})  # noqa: E731
    m = memory()
    add("Memory", f"{m['free']:.1f} of {m['total']:.0f} GB free", m["free"] < 2)
    for d in cfg["disks"]:
        u = shutil.disk_usage(config.path(d))
        add(f"Disk {config.path(d).anchor}", f"{u.free / 2**30:.0f} of {u.total / 2**30:.0f} GB free", u.free < 0.08 * u.total)
    for name, url in cfg["watch"].items():
        try:
            read.bytes(url, timeout=4)
            add(name, "answers", False)
        except Exception:
            add(name, "does not answer", True)
    for folder in cfg["backups"]:
        p = config.path(folder)
        newest = max((f.stat().st_mtime for f in p.iterdir() if f.is_file()), default=0) if p.is_dir() else 0
        hours = (time.time() - newest) / 3600
        add(f"Backup in {p.name}", f"the newest is {hours:.0f} hours old" if newest else "no backup found", hours > 48)
    return out


def merlin(cfg: Dict[str, Any], read) -> List[Item]:
    out = []
    for e in read.json(f"{cfg['hub']}/api/submissions", {"limit": 500, "include_test": "false"}):
        steps = [*e.get("next_steps", []), *(e.get("details") or {}).get("next_steps", [])] if e["audit_status"] in ("VERIFIED", "UNVERIFIED", "DISCREPANCY_FOUND", "MISMATCH_DETECTED") else (e.get("details") or {}).get("next_steps", [])
        text = " ".join([e.get("preview", ""), e["summary"], *(f"{m['label']}: {m['value']} {m.get('unit') or ''}." for m in e["metrics"]), *(f"Problem: {d}" for d in e["discrepancies"]), *(f"Next: {s}" for s in steps), *(f"It assumes: {a}" for a in (e.get("details") or {}).get("assumptions") or [] if isinstance(a, str))])
        if e.get("rating") != "noise":
            out.append({"id": e["id"], "title": plain(e.get("short_title") or e["title"], 200), "text": plain(text, 4000), "at": when(e["created_at"]), "extra": {"rating": e.get("rating"), "asks": plain(e.get("asks"), 300), "agent": e["source_agent"], "status": e["audit_status"], "entry": e["id"]}})
    return out


def deadlines(cfg: Dict[str, Any], read) -> List[Item]:
    return [{"id": f"{d['date']} {d['what']}", "title": plain(d["what"], 200), "text": f"Due {d['date']}.", "url": d.get("url", ""), "at": when(d["date"])} for d in cfg["deadlines"]]


SOURCES = [
    Source("pc", "This computer", 10, lambda c: [host(u) for u in c["watch"].values()], pc, replace=True, private=True),
    Source("merlin", "Entries", 10, lambda c: [host(c["hub"])], merlin, lambda c: bool(c["hub"]), replace=True, private=True),
    Source("deadlines", "Deadlines", 60, lambda c: [], deadlines, replace=True, private=True),
]
