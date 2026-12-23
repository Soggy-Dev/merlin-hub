"""What else this computer is doing: a simulation, a locked screen, how much of the graphics card is free. Only names of programs are looked at, never what they do."""
import ctypes
import re
import subprocess
import sys
import time
from ctypes import wintypes
from typing import Optional, Set

SOLVERS = (("Fluent", r"fl_mpi|fluent|fl\d{4}|cx\d{3,4}(?:\.exe)?$|cortex"), ("CFX", r"^cfx|solver-(?:pcmpi|intelmpi|msmpi|hpmpi)"), ("Ansys", r"^ansys\d*(?:\.exe)?$|mapdl|^ansyscl|ansysedt|ansyswbu"), ("OpenFOAM", r"(?:simple|piso|pimple|inter|ico|rho\w*|buoyant\w*|snappyHex|blockMesh|potential)\w*Foam|snappyHexMesh"), ("SU2", r"^su2_"), ("STAR-CCM+", r"^star-ccm|starccm"), ("Abaqus", r"^(?:standard|explicit)(?:_dp)?\.exe$|abaqus"), ("COMSOL", r"^comsol"))
IDLE = r"ansyscl|ansysli|cxlicense"  # license services run all the time
QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_kept: dict = {}


def _once(name: str, seconds: float, get):
    at, value = _kept.get(name, (0.0, None))
    if time.monotonic() - at > seconds or name not in _kept:
        value = get()
        _kept[name] = (time.monotonic(), value)
    return value


class _Entry(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("use", wintypes.DWORD), ("id", wintypes.DWORD), ("heap", ctypes.c_size_t), ("module", wintypes.DWORD), ("threads", wintypes.DWORD), ("parent", wintypes.DWORD), ("base", wintypes.LONG), ("flags", wintypes.DWORD), ("file", wintypes.WCHAR * 260)]


def programs() -> Set[str]:
    """The names of the programs that run, in small letters."""
    if sys.platform != "win32":
        return set()
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateToolhelp32Snapshot.restype, k.CreateToolhelp32Snapshot.argtypes = wintypes.HANDLE, [wintypes.DWORD, wintypes.DWORD]
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_Entry)]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    snap, out = k.CreateToolhelp32Snapshot(2, 0), set()
    if snap in (None, wintypes.HANDLE(-1).value):
        return out
    try:
        e = _Entry(size=ctypes.sizeof(_Entry))
        more = k.Process32FirstW(snap, ctypes.byref(e))
        while more:
            out.add(e.file.lower())
            more = k.Process32NextW(snap, ctypes.byref(e))
    finally:
        k.CloseHandle(snap)
    return out


def _run(*args: str) -> str:
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=6, creationflags=QUIET).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def solver_in(names) -> str:
    return next((title for title, words in SOLVERS for n in names if re.search(words, n, re.I) and not re.search(IDLE, n, re.I)), "")


def _simulation() -> str:
    found = solver_in(programs())
    if found:
        return found
    inside = _run("docker", "ps", "--format", "{{.Image}} {{.Names}}") if "com.docker.backend.exe" in programs() else ""  # a solver in a container isn't in Windows' own list
    return "OpenFOAM" if re.search(r"foam", inside, re.I) else "SU2" if re.search(r"\bsu2", inside, re.I) else ""


def simulation() -> str:
    """The solver that is running, or an empty string."""
    return _once("simulation", 15, _simulation)


def graphics_free() -> Optional[float]:
    """GB free on the graphics card, if there is one that says so."""
    def look():
        said = re.search(r"\d+", _run("nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"))
        return int(said[0]) / 1024 if said else None
    return _once("graphics", 10, look)


def locked() -> bool:
    """Whether Windows shows its lock screen."""
    return "logonui.exe" in programs()
