"""What each part of M.E.R.L.I.N. asks of this computer: processor, memory, graphics chip and graphics memory. Only counts are read, never what a program does.

  python tools/load.py idle                        what runs now, without a window of its own
  python tools/load.py hall|light                  opens a window like the desktop icon does, with its own empty profile, and measures it while it is seen and then minimised
  python tools/load.py talking                     the same as idle, while ten questions are answered and spoken (saved answers, nothing is sent)
  options: --seconds 12  --label before  --page http://localhost:3100/hall  --keep (leaves the window open)
Every run is added to local/measurements/load.jsonl.
"""
import argparse
import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "local" / "measurements" / "load.jsonl"
QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SEEN = r"""$c = Get-Counter -Counter '\GPU Engine(*)\Utilization Percentage','\GPU Process Memory(*)\Dedicated Usage','\GPU Process Memory(*)\Shared Usage' -SampleInterval 1 -MaxSamples %d -ErrorAction SilentlyContinue
$c | ForEach-Object { $_.CounterSamples | Where-Object { $_.CookedValue -gt 0 } | ForEach-Object { "$($_.Path)|$($_.CookedValue)" } }"""


def parts(folder: str = "") -> dict:
    """{part: its processes}. A window is known by the folder of its profile."""
    own = str(ROOT).lower()
    out = {"hall window": [], "hall server": [], "God's Eye server": [], "briefing (ears, voice)": [], "router": [], "local model": [], "Docker": []}
    for p in psutil.process_iter(["name", "cmdline"]):
        name, line = (p.info["name"] or "").lower(), " ".join(p.info["cmdline"] or []).lower()
        if folder and name == "msedge.exe" and folder.lower() in line:
            out["hall window"].append(p)
        elif name.startswith("node") and own in line and "next" in line:
            out["hall server"].append(p)
        elif name.startswith("node") and "vite.merlin" in line:
            out["God's Eye server"].append(p)
        elif name.startswith("python") and own in line and "briefing" in line:
            out["briefing (ears, voice)"].append(p)
        elif name.startswith("python") and own in line and "router" in line:
            out["router"].append(p)
        elif re.match(r"ollama|llama-server", name):
            out["local model"].append(p)
        elif name.startswith(("com.docker", "docker", "vmmem")):
            out["Docker"].append(p)
    if folder:  # the pages and the graphics process of the window don't all name the folder
        for p in list(out["hall window"]):
            try:
                out["hall window"] += [c for c in p.children(recursive=True) if c not in out["hall window"]]
            except psutil.Error:
                pass
    return out


def measure(folder: str, seconds: int) -> dict:
    """Averages over `seconds`. Processor in percent of the whole computer; graphics in percent of the busiest engine."""
    had = parts(folder)
    cpu = lambda p: sum(p.cpu_times()[:2])  # noqa: E731
    before, t = {}, time.monotonic()
    for rows in had.values():
        for p in rows:
            try:
                before[p.pid] = cpu(p)
            except psutil.Error:
                pass
    said = subprocess.run(["powershell", "-NoProfile", "-Command", SEEN % max(2, seconds)], capture_output=True, text=True, creationflags=QUIET).stdout
    took = time.monotonic() - t
    graphics: dict = {}
    for line in said.splitlines():
        path, _, value = line.rpartition("|")
        if not (m := re.search(r"pid_(\d+)_", path)):
            continue
        row = graphics.setdefault(int(m[1]), {"engines": {}, "own": [], "shared": []})
        if "utilization" in path.lower():
            kind = re.search(r"engtype_([\w ]+)", path)
            key = (re.search(r"luid_\w+?_phys_\d+", path) or [""])[0] + (kind[1] if kind else "")
            row["engines"][key] = row["engines"].get(key, 0) + float(value.replace(",", ".")) / max(2, seconds)
        else:
            row["own" if "dedicated" in path.lower() else "shared"].append(float(value.replace(",", ".")))
    out = {}
    for part, rows in had.items():
        use, ram, engines, vram, shared = 0.0, 0, {}, 0.0, 0.0
        for p in rows:
            try:
                use += cpu(p) - before.get(p.pid, cpu(p))
                ram += p.memory_info().private if hasattr(p.memory_info(), "private") else p.memory_info().rss
            except psutil.Error:
                continue
            g = graphics.get(p.pid)
            if g:
                for k, v in g["engines"].items():
                    engines[k] = engines.get(k, 0) + v
                vram += max(g["own"], default=0)
                shared += max(g["shared"], default=0)
        out[part] = {"processes": len(rows), "cpu": round(100 * use / took / psutil.cpu_count(), 2), "ram_mb": round(ram / 2**20), "gpu": round(max(engines.values(), default=0), 1), "vram_mb": round(vram / 2**20), "shared_mb": round(shared / 2**20)}
    return out


def window(url: str) -> tuple:
    """A window as the launcher opens it, silent, without a microphone and with a profile of its own."""
    edge = next(p for p in (Path(os.environ[k]) / "Microsoft/Edge/Application/msedge.exe" for k in ("ProgramFiles(x86)", "ProgramFiles")) if p.exists())
    folder = tempfile.mkdtemp(prefix="merlin-load-")
    subprocess.Popen([str(edge), f"--app={url}", f"--user-data-dir={folder}", "--force_high_performance_gpu", "--start-maximized", "--no-first-run", "--no-default-browser-check", "--disable-sync", "--mute-audio", "--deny-permission-prompts",
                      "--disable-backgrounding-occluded-windows", "--disable-features=msEdgeSidebarV2,Translate,CalculateNativeWinOcclusion",  # it draws as if it were seen, also behind the owner's own windows
                      "--autoplay-policy=no-user-gesture-required"], creationflags=QUIET)
    return folder, edge


def show(folder: str, how: int) -> int:
    """Shows, minimises (6) or restores (3) the windows of a profile."""
    u, pids, n = ctypes.windll.user32, {p.pid for p in parts(folder)["hall window"]}, 0
    kind = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def each(w, _):
        nonlocal n
        pid = ctypes.c_ulong()
        u.GetWindowThreadProcessId(ctypes.c_void_p(w), ctypes.byref(pid))
        if pid.value in pids and u.IsWindowVisible(ctypes.c_void_p(w)) and u.GetWindowTextLengthW(ctypes.c_void_p(w)):
            u.ShowWindow(ctypes.c_void_p(w), how)
            if how == 3:
                u.SetForegroundWindow(ctypes.c_void_p(w))
            n += 1
        return True
    u.EnumWindows(kind(each), None)
    return n


def close(folder: str) -> None:
    rows = parts(folder)["hall window"]
    for p in rows:
        try:
            p.terminate()
        except psutil.Error:
            pass
    psutil.wait_procs(rows, 5)
    shutil.rmtree(folder, ignore_errors=True)


def talk(stop: threading.Event, done: list) -> None:
    """Questions with saved answers, and their sound, one after the other, as in a lively conversation."""
    sys.path.insert(0, str(ROOT / "tools"))
    import contextlib
    import io

    import twenty_questions as t
    todo = ["Why is the sky blue?", "How does a jet engine work?", "When did the Berlin Wall fall?", "What is the capital of Australia?", "Tell me a joke.", "How do bills become laws?", "What's a good name for a cat?"]
    while not stop.is_set():
        with contextlib.redirect_stdout(io.StringIO()):
            done.append(t.one(todo[len(done) % len(todo)], True))


def note(state: str, o, got: dict, **more) -> None:
    row = {"at": time.strftime("%Y-%m-%d %H:%M"), "label": o.label, "state": state, "page": o.page, "parts": got, "free_gb": round(psutil.virtual_memory().available / 2**30, 1), **more}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")
    print(f"\n{o.label} {state}, {o.seconds} s, {row['free_gb']} GB of memory free {more or ''}")
    print(f"{'':24}{'CPU %':>8}{'RAM MB':>9}{'GPU %':>8}{'VRAM MB':>9}{'shared':>8}")
    for part, x in got.items():
        if x["processes"]:
            print(f"{part:24}{x['cpu']:8.1f}{x['ram_mb']:9}{x['gpu']:8.1f}{x['vram_mb']:9}{x['shared_mb']:8}")


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("state", choices=["idle", "hall", "light", "talking"])
    a.add_argument("--seconds", type=int, default=12)
    a.add_argument("--settle", type=int, default=0)
    a.add_argument("--label", default="")
    a.add_argument("--page", default="http://localhost:3100/hall")
    a.add_argument("--keep", action="store_true")
    o = a.parse_args()
    if o.state in ("hall", "light"):
        folder = window(o.page.rstrip("/") + ("/light" if o.state == "light" else ""))[0]
        try:
            time.sleep(o.settle or (28 if o.state == "hall" else 10))
            note(f"{o.state}, seen", o, measure(folder, o.seconds))
            if not show(folder, 6):
                print("no window was found to minimise")
            time.sleep(4)
            note(f"{o.state}, hidden", o, measure(folder, max(6, o.seconds // 2)))
        finally:
            if not o.keep:
                close(folder)
        return
    stop, done = threading.Event(), []
    if o.state == "talking":
        threading.Thread(target=talk, args=(stop, done), daemon=True).start()
        time.sleep(2)
    try:
        note(o.state, o, measure("", o.seconds), **({"answers": len(done)} if done else {}))
    finally:
        stop.set()


if __name__ == "__main__":
    main()
