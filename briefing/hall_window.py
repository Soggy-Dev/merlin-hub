"""Watches the hall's own window. When its page crashes, the memory of the last minutes and the error are written down, and the hall is opened again: once, until the owner opens it anew.

A page that has crashed can't say so itself, so this looks at its process: Windows keeps the reason in the exit code. Errors that the page still can report (hall/error.tsx, a lost
picture) come through POST /crash and count together with these. Nothing of what was on the screen is written down, and nothing leaves this computer.
"""
import ctypes
import json
import os
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .sources.inside import memory

LOOK, IDLE = 5, 15  # seconds between two looks: with the hall open, and without
KEEP = 60  # looks that are remembered: five minutes
ENDED = 0xFFFFFFFF  # ended by the launcher's Stop or the task manager
RUNS = 259  # Windows' code for "still running"
REASONS = {0xE0000008: "out of memory", 0xC0000005: "it touched memory that wasn’t its own", 0x80000003: "it stopped itself on an error", 0xC000001D: "it stopped itself on an error", 0xC0000409: "it stopped itself on an error",
           0xC0000017: "Windows had no memory left for it", 0xC000012D: "Windows had no memory left for it", 0xC00000FD: "it ran out of stack"}
QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def data() -> Path:
    return Path(os.getenv("LOCALAPPDATA") or ".") / "MERLIN"  # the launcher's folder


def crashed(code: Optional[int]) -> bool:
    """Whether an exit code means a crash. Closing the window gives 0, and being ended from outside 1 or -1."""
    return code is not None and code >= 0x80000000 and code != ENDED


def reason(code: int) -> str:
    return f"{REASONS.get(code, 'unknown')} (0x{code:08X})"


class Watched:
    """A process whose exit code can still be read after its end, because its handle is held."""

    def __init__(self, pid: int):
        self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        self.k.OpenProcess.restype, self.k.OpenProcess.argtypes = ctypes.c_void_p, [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        self.k.GetExitCodeProcess.argtypes, self.k.CloseHandle.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)], [ctypes.c_void_p]
        self.handle = self.k.OpenProcess(0x1000, 0, pid)  # only to be asked about

    def code(self) -> Optional[int]:
        """None while it runs, or when Windows doesn't say."""
        c = ctypes.c_ulong()
        return c.value if self.handle and self.k.GetExitCodeProcess(self.handle, ctypes.byref(c)) and c.value != RUNS else None

    def close(self) -> None:
        if self.handle:
            self.k.CloseHandle(self.handle)
            self.handle = None


def windows(folder: str) -> Dict[str, Any]:
    """{browser, parts: [(pid, kind, MB)]} of the Edge that shows the hall, or {}. Edge is one program with many processes; the page is one of its "renderer"s."""
    import psutil
    own = None
    for p in psutil.process_iter(["name"]):
        if (p.info["name"] or "").lower() == "msedge.exe":
            try:
                line = " ".join(p.cmdline())
            except psutil.Error:
                continue
            if folder.lower() in line.lower() and "--type=" not in line:
                own = p
                break
    return parts(own.pid) if own else {}


def parts(pid: int) -> Dict[str, Any]:
    import psutil
    try:
        p, out = psutil.Process(pid), []
        if p.name().lower() != "msedge.exe":
            return {}
        for c in [p, *p.children(recursive=True)]:
            try:
                kind = next((a[7:] for a in c.cmdline() if a.startswith("--type=")), "browser")
                out.append((c.pid, kind, round(c.memory_info().rss / 2**20)))
            except psutil.Error:
                continue
        return {"browser": pid, "parts": out}
    except psutil.Error:
        return {}


def card() -> str:
    """The graphics card's memory, asked only after a crash."""
    try:
        return subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader"], capture_output=True, text=True, timeout=5, creationflags=QUIET).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def open_again() -> None:
    """The desktop icon's own launcher: it shuts what is left of the window and opens the hall as always. Everything else already runs."""
    script = Path(__file__).resolve().parent.parent / "tools" / "launcher" / "merlin.ps1"
    subprocess.Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Again"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=QUIET)


class Window(threading.Thread):
    def __init__(self, folder: Optional[Path] = None, log: Optional[Path] = None, again: Callable[[], None] = open_again, find=windows, see=parts, hold=Watched, free=lambda: memory()["free"], card=card):
        super().__init__(daemon=True)
        self.folder, self.log = str(folder or data() / "edge"), log or data() / "hall-crashes.jsonl"
        self.again, self.find, self.see, self.hold, self.free, self.card = again, find, see, hold, free, card
        self.browser, self.held, self.kinds, self.most = 0, {}, {}, {}
        self.looks: "deque[Dict[str, Any]]" = deque(maxlen=KEEP)
        self.spent, self.ours, self.lock = False, False, threading.Lock()  # `ours`: the next window is the one opened here

    def run(self) -> None:
        if sys.platform != "win32":
            return
        while True:
            try:
                self.look()
            except ImportError:
                return print("[briefing] the hall isn’t watched: psutil is missing", flush=True)
            except Exception as e:
                print(f"[briefing] hall window: {type(e).__name__}", flush=True)
            time.sleep(LOOK if self.browser else IDLE)

    def look(self) -> None:
        ended = [(pid, code) for pid, w in self.held.items() if (code := w.code()) is not None]
        page = max((pid for pid in self.held if self.kinds[pid] == "renderer"), key=lambda pid: self.most[pid], default=0)  # the hall is by far the biggest page
        bad = next(((self.kinds[pid], code) for pid, code in ended if crashed(code) and (pid == page or self.kinds[pid] == "browser")), None)
        for pid, _ in ended:
            self.held.pop(pid).close()
        if bad:
            self.crash("page" if bad[0] == "renderer" else "window", reason(bad[1]))
            return self.leave()
        now = self.see(self.browser) if self.browser else {}
        if not now:
            self.leave()
            now = self.find(self.folder)
            if not now:
                return
            self.browser = now["browser"]
            if self.ours:
                self.ours = False
            else:
                self.spent = False  # the owner opened it: it may be opened again once more
        for pid, kind, mb in now["parts"]:
            if pid not in self.held and kind in ("browser", "renderer", "gpu-process"):
                self.held[pid], self.kinds[pid], self.most[pid] = self.hold(pid), kind, 0
            if pid in self.most:
                self.most[pid] = max(self.most[pid], mb)
        big = lambda kind: max((mb for _, k, mb in now["parts"] if k == kind), default=0)
        self.looks.append({"at": time.strftime("%H:%M:%S"), "free_gb": round(self.free(), 2), "page_mb": big("renderer"), "graphics_mb": big("gpu-process"), "all_mb": sum(mb for _, _, mb in now["parts"])})

    def leave(self) -> None:
        for w in self.held.values():
            w.close()
        self.browser, self.held, self.kinds, self.most = 0, {}, {}, {}

    def crash(self, what: str, error: str, itself: bool = False) -> bool:
        """Writes it down and says whether the hall is opened again. `itself`: the page still runs and loads itself anew."""
        with self.lock:
            once, self.spent = not self.spent, True
            before: List[Dict[str, Any]] = list(self.looks)
            self.looks.clear()
            row = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "what": what, "error": " ".join(error.split())[:1500], "free_gb_now": round(self.free(), 2), "lowest_free_gb": min((x["free_gb"] for x in before), default=None),
                   "most_page_mb": max((x["page_mb"] for x in before), default=None), "card": self.card(), "opened_again": once, "last_minutes": before[::6] + before[-3:]}
            self.log.parent.mkdir(parents=True, exist_ok=True)
            with open(self.log, "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(f"[briefing] the hall crashed ({what}); {'opened again' if once else 'left closed, because it was opened again once already'}. See {self.log.name}", flush=True)
            if once and not itself:
                self.ours = True
                self.again()
            return once
