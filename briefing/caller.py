"""Which program is on the other end of a connection. Docker, WSL and tunnels pass traffic from elsewhere on to this computer's own address, so an address alone
proves nothing: a container can reach 127.0.0.1 and write any header it likes. Windows knows who really opened the connection."""
import sys

CARRIERS = ("com.docker", "docker", "vpnkit", "wslrelay", "wslhost", "wsl", "vmmem", "cloudflared", "ngrok", "tailscale", "sshd", "ssh")


def program(port: int, mine: int) -> str:
    """The name of the program that connected from this port of 127.0.0.1 to `mine`. Empty: not found."""
    import ctypes
    import socket
    from ctypes import wintypes

    class Row(ctypes.Structure):
        _fields_ = [(n, wintypes.DWORD) for n in ("state", "here", "here_port", "there", "there_port", "pid")]
    size = wintypes.DWORD(0)
    ask = ctypes.windll.iphlpapi.GetExtendedTcpTable
    ask(None, ctypes.byref(size), False, socket.AF_INET, 5, 0)
    for _ in range(4):
        size.value += 4096  # connections come and go between the two questions
        table = ctypes.create_string_buffer(size.value)
        if ask(table, ctypes.byref(size), False, socket.AF_INET, 5, 0) == 0:
            break
    else:
        return ""
    count = ctypes.cast(table, ctypes.POINTER(wintypes.DWORD)).contents.value
    rows = ctypes.cast(ctypes.byref(table, 4), ctypes.POINTER(Row * count)).contents
    pid = next((r.pid for r in rows if socket.ntohs(r.here_port & 0xFFFF) == port and socket.ntohs(r.there_port & 0xFFFF) == mine), 0)
    if not pid:
        return ""
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = wintypes.HANDLE
    h = k.OpenProcess(0x1000, False, pid)
    if not h:
        return ""
    try:
        name, n = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        return name.value.rsplit("\\", 1)[-1].lower() if k.QueryFullProcessImageNameW(wintypes.HANDLE(h), 0, name, ctypes.byref(n)) else ""
    finally:
        k.CloseHandle(wintypes.HANDLE(h))


def from_here(port: int, mine: int) -> bool:
    """False for anything that only carries someone else's traffic, and for what can't be named."""
    if sys.platform != "win32":
        return True  # Docker on Linux has no way to the loopback address
    name = program(port, mine)
    return bool(name) and not name.startswith(CARRIERS)
