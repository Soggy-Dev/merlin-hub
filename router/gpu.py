"""Who has the graphics card. One language model at a time, and none beside a game or a full-screen 3D program.

A game, a full-screen 3D program or a solver takes the card: the models are unloaded, work for them waits, and it goes on two minutes
after the program has closed. `merlin gpu pause` does the same by hand, until `merlin gpu auto`.
Beside a solver the hub's own Gemma may still answer when enough of the card is free, as before (briefing/brain.py); Qwen never loads then.
"""
import ctypes
import json
import os
import re
import socket
import subprocess
import sys
import urllib.error
import urllib.request
from ctypes import wintypes
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urlsplit

from briefing import machine

from . import config, db

QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _post(url: str, body: Dict[str, Any], timeout: float = 10) -> Any:
    with urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def _get(url: str, timeout: float = 3) -> Any:
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read())


def ask_for_gemma() -> str:
    """For the briefing, before it uses its own model: why it can't have the card now. Empty when it can, and when the service is away or the old routing is on."""
    if config.secret("MERLIN_ROUTING").lower() == "v1":
        return ""
    try:
        s = config.load()["service"]
        ask = urllib.request.Request(f"http://{s['host']}:{s['port']}/gpu/gemma", b"{}", {"Content-Type": "application/json", "X-Merlin-Secret": config.secret(s["secret_env"])})
        with urllib.request.urlopen(ask, timeout=12) as r:
            return str(json.loads(r.read()).get("why") or "")
    except (OSError, ValueError, KeyError, config.Wrong):
        return ""


def game() -> str:
    """For the briefing: the game that runs right now, so that nobody listens beside it. Empty when there is none, and when the service is away."""
    try:
        s = config.load()["service"]
        ask = urllib.request.Request(f"http://{s['host']}:{s['port']}/gpu", b"{}", {"Content-Type": "application/json", "X-Merlin-Secret": config.secret(s["secret_env"])})
        with urllib.request.urlopen(ask, timeout=3) as r:
            a = json.loads(r.read())
        return str(a.get("name") or "") if a.get("kind") == "game" and not a.get("resumes_at") else ""
    except (OSError, ValueError, KeyError, config.Wrong):
        return ""


def taken() -> str:
    """For the briefing, which keeps its model loaded: who has the card, or "". Asking changes nothing."""
    try:
        s = config.load()["service"]
        ask = urllib.request.Request(f"http://{s['host']}:{s['port']}/gpu", b"{}", {"Content-Type": "application/json", "X-Merlin-Secret": config.secret(s["secret_env"])})
        with urllib.request.urlopen(ask, timeout=3) as r:
            return str(json.loads(r.read()).get("why") or "")
    except (OSError, ValueError, KeyError, config.Wrong):
        return machine.simulation()


class Windows:
    """Which programs have a window, where they are installed, and whether one fills its screen. Titles and contents are never read."""

    def __init__(self):
        self.u, self.k = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
        self.u.GetForegroundWindow.restype = self.u.MonitorFromWindow.restype = ctypes.c_void_p
        self.u.MonitorFromWindow.argtypes = [ctypes.c_void_p, wintypes.DWORD]
        self.u.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        for f in ("IsWindowVisible", "IsIconic"):
            getattr(self.u, f).argtypes = [ctypes.c_void_p]
        self.u.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.RECT)]
        self.u.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
        self.k.OpenProcess.restype, self.k.OpenProcess.argtypes = wintypes.HANDLE, [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        self.k.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        self.k.CloseHandle.argtypes = [wintypes.HANDLE]

    def path(self, pid: int) -> str:
        """Where the program of a process is. Empty when it has ended or Windows won't say."""
        h = self.k.OpenProcess(0x1000, False, pid)
        if not h:
            return ""
        try:
            size, buffer = wintypes.DWORD(1024), ctypes.create_unicode_buffer(1024)
            return buffer.value if self.k.QueryFullProcessImageNameW(h, 0, buffer, ctypes.byref(size)) else ""
        finally:
            self.k.CloseHandle(h)

    def _pid(self, window) -> int:
        pid = wintypes.DWORD()
        self.u.GetWindowThreadProcessId(window, ctypes.byref(pid))
        return pid.value

    def with_windows(self) -> Dict[int, str]:
        """{process: path} of everything with a real window, also a minimised one."""
        pids = set()

        def each(window, _):
            if self.u.IsWindowVisible(window):
                r = wintypes.RECT()
                self.u.GetWindowRect(window, ctypes.byref(r))
                if self.u.IsIconic(window) or (r.right - r.left >= 400 and r.bottom - r.top >= 300):
                    pids.add(self._pid(window))
            return True
        kind = ctypes.WINFUNCTYPE(wintypes.BOOL, ctypes.c_void_p, ctypes.c_void_p)
        self.u.EnumWindows(kind(each), None)
        return {p: self.path(p) for p in pids}

    def full_screen(self) -> Tuple[int, str]:
        """The program in front, if its window fills the whole screen, taskbar included."""
        window = self.u.GetForegroundWindow()
        if not window:
            return 0, ""

        class Info(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("all", wintypes.RECT), ("work", wintypes.RECT), ("flags", wintypes.DWORD)]
        r, i = wintypes.RECT(), Info(size=ctypes.sizeof(Info))
        self.u.GetWindowRect(window, ctypes.byref(r))
        if not self.u.GetMonitorInfoW(self.u.MonitorFromWindow(window, 2), ctypes.byref(i)):
            return 0, ""
        if r.left > i.all.left or r.top > i.all.top or r.right < i.all.right or r.bottom < i.all.bottom:
            return 0, ""
        pid = self._pid(window)
        return pid, self.path(pid)


def on_the_card() -> List[int]:
    """The processes that use the NVIDIA card. The desktop and ordinary programs run on the other chip."""
    try:
        said = subprocess.run(["nvidia-smi", "-q", "-x"], capture_output=True, text=True, timeout=8, creationflags=QUIET).stdout
        return [int(p) for p in re.findall(r"<pid>(\d+)</pid>", said)]
    except (OSError, subprocess.SubprocessError):
        return []


class Finder:
    """What has the card right now, besides M.E.R.L.I.N.: ("game" | "solver", name) or ("", "")."""

    def __init__(self, cfg: Dict[str, Any], windows=None, card: Callable[[], List[int]] = on_the_card, solver: Callable[[], str] = machine.simulation):
        g = cfg["gpu_lease"]
        self.folders, self.games, self.not_games = [f.lower() for f in g["game_folders"]], {x.lower() for x in g["games"]}, {x.lower() for x in g["not_games"]}
        self.windows = windows or (Windows() if sys.platform == "win32" else None)
        self.card, self.solver, self.followed = card, solver, {}  # followed: full-screen 3D programs seen earlier, until they close

    def __call__(self) -> Tuple[str, str]:
        if self.windows:
            name = lambda path: os.path.basename(path.replace("\\", "/"))  # noqa: E731
            for path in self.windows.with_windows().values():
                n = name(path).lower()
                if n and n not in self.not_games and (n in self.games or any(f in path.lower() for f in self.folders)):
                    return "game", name(path)
            for pid, path in list(self.followed.items()):
                if self.windows.path(pid) == path:
                    return "game", name(path)
                del self.followed[pid]
            pid, path = self.windows.full_screen()
            if path and name(path).lower() not in self.not_games and pid in self.card():
                self.followed[pid] = path
                return "game", name(path)
        found = self.solver()
        return ("solver", found) if found else ("", "")


class Lease:
    def __init__(self, cfg: Dict[str, Any], base: db.Database, find: Optional[Callable[[], Tuple[str, str]]] = None, clock=db.now):
        self.cfg, self.db, self.find, self.clock = cfg, base, find or Finder(cfg), clock
        self.root = cfg["local_gpu"]["endpoint"].removesuffix("/v1")
        self.ollama = cfg["trusted_gpu"]["ollama"].rstrip("/")

    # --- the two kinds of models
    def unload_qwen(self) -> None:
        at = urlsplit(self.root)
        try:  # Windows takes two seconds to say that nothing listens on a port, and this is asked before each of Gemma's answers
            socket.create_connection((at.hostname, at.port or 80), 0.1).close()
        except OSError:
            return
        try:
            for m in _get(f"{self.root}/models").get("data", []):
                if (m.get("status") or {}).get("value") not in ("unloaded", None):
                    _post(f"{self.root}/models/unload", {"model": m["id"]}, 30)
        except (OSError, ValueError, AttributeError, KeyError):
            pass  # it isn't running, so there is nothing to unload

    def unload_gemma(self) -> None:
        try:
            for m in _get(f"{self.ollama}/api/ps").get("models", []):
                _post(f"{self.ollama}/api/generate", {"model": m["name"], "keep_alive": 0})
        except (OSError, ValueError, KeyError):
            pass

    # --- what goes on
    def tick(self) -> Dict[str, Any]:
        """Looks once and acts on what changed. The service calls it every few seconds, and everybody else before loading a model."""
        kind, name = self.find()
        with self.db.change() as c:
            had = c.execute("SELECT * FROM gpu_state").fetchone()
            now = self.clock()
            fresh = bool(kind) and not (had["busy_with"] and not had["closed_at"] and had["busy_kind"] == kind)
            if kind:
                c.execute("UPDATE gpu_state SET busy_with = ?, busy_kind = ?, closed_at = NULL", (name, kind))
            elif had["busy_with"] and not had["closed_at"]:
                c.execute("UPDATE gpu_state SET closed_at = ?", (db.stamp(now),))
            elif had["busy_with"] and db.when(had["closed_at"]) + timedelta(seconds=self.cfg["gpu_lease"]["resume_after_sec"]) <= now:
                c.execute("UPDATE gpu_state SET busy_with = '', busy_kind = '', closed_at = NULL")
                db.write_event(c, "GPU_FREE", None, {"after": had["busy_kind"]})
            if fresh:
                db.write_event(c, "GPU_TAKEN", None, {"by": kind})  # the program's name isn't logged
        if fresh:
            self.unload_qwen()
            if kind == "game":
                self.unload_gemma()
        return self.state()

    def state(self) -> Dict[str, Any]:
        with self.db.open() as c:
            s = dict(c.execute("SELECT * FROM gpu_state").fetchone())
        again = db.stamp(db.when(s["closed_at"]) + timedelta(seconds=self.cfg["gpu_lease"]["resume_after_sec"])) if s["closed_at"] else None
        why = "You paused the local models" if s["manual"] == "paused" else "" if not s["busy_with"] else f"{s['busy_with']} has just closed" if again else f"{s['busy_with']} is using the graphics card"
        return {"free": not why, "why": why, "manual": s["manual"], "kind": "manual" if s["manual"] == "paused" else s["busy_kind"], "name": s["busy_with"], "resumes_at": again}

    def switch(self, to: str) -> Dict[str, Any]:
        """The owner's own switch: "paused" unloads everything and keeps it away, "auto" goes back to looking."""
        with self.db.change() as c:
            c.execute("UPDATE gpu_state SET manual = ?", (to,))
            db.write_event(c, "GPU_SWITCH", None, {"to": to})
        if to == "paused":
            self.unload_qwen()
            self.unload_gemma()
        return self.state()

    # --- the lease
    def take(self, who: str, seconds: int) -> str:
        """Gives Qwen the card and sends Gemma away. Returns why not, or an empty string."""
        state = self.tick()
        if not state["free"]:
            return state["why"]
        with self.db.change() as c:
            s, now = c.execute("SELECT * FROM gpu_state").fetchone(), self.clock()
            if s["holder"] and s["holder"] != who and s["holder_until"] and db.when(s["holder_until"]) > now:
                return "Another piece of work has the graphics card"
            c.execute("UPDATE gpu_state SET holder = ?, holder_until = ?", (who, db.stamp(now + timedelta(seconds=seconds))))
        self.unload_gemma()
        return ""

    def give_back(self, who: str) -> None:
        with self.db.change() as c:
            c.execute("UPDATE gpu_state SET holder = NULL, holder_until = NULL WHERE holder = ?", (who,))

    def for_gemma(self) -> str:
        """Gemma wants to load: Qwen leaves, unless it is answering right now. Returns why not, or an empty string."""
        s = self.state()
        if s["kind"] in ("game", "manual") and not s["free"]:
            return s["why"]
        with self.db.open() as c:
            row = c.execute("SELECT * FROM gpu_state").fetchone()
        if row["holder"] and row["holder_until"] and db.when(row["holder_until"]) > self.clock():
            return "Another piece of work has the graphics card"
        self.unload_qwen()
        return ""
