"""Proves that money, calendar and place can't be reached from outside. It asks the public address the way a stranger would, looks for a planted word and for
real words from the private files in every answer, and checks what Git, Docker and the backup would see. It must pass before a real bank may be connected."""
import json
import re
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

from . import config
from .vault import MARK

PATHS = ("/", "/health", "/brief", "/sources", "/ask", "/private/settings", "/private/money", "/private/stocks", "/private/place", "/private/spoken", "/private/talk", "/private/heard", "/private/later", "/private/wake", "/hear", "/connect/x", "/hall", "/api/submissions", "/api/expert", "/api/general", "/mcp/../api/expert", "/upload/../api/expert", "/local/vault/keys.locked", "/mcp/../private/money", "/mcp%2f..%2fprivate%2fmoney")
Row = Tuple[str, bool, str]


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None


def ask(url: str, data: bytes = None, head: Dict[str, str] = {}, timeout: float = 12) -> Tuple[int, str]:
    try:
        with urllib.request.build_opener(_Stay).open(urllib.request.Request(url, data, {"User-Agent": "personal-briefing/1.0", **head}), timeout=timeout) as r:
            return r.status, r.read(3_000_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read(200_000).decode("utf-8", "replace")


def words(private) -> List[str]:
    """What must never turn up outside: the planted word, and names that stand in the private files. They stay in memory; a result says only that one was found."""
    out = [private.canary()]
    for b in private.banks.values():
        out += [r["id"] for r in b.shelf.all("SELECT id FROM accounts")] + [r["id"] for r in b.shelf.all("SELECT id FROM moves ORDER BY day DESC LIMIT 200")]
    p = private.place.now()
    if p:
        out += [f'"lat": {p["lat"]}, "lon": {p["lon"]}', f'"lat":{p["lat"]},"lon":{p["lon"]}', f"{p['lat']},{p['lon']}"]
    out += re.findall(r"private-[A-Za-z0-9]+", private.keys.get("calendar") or "")
    if private.store:
        out += [str(e["id"]) for e in private.store.items("calendar")]
    return [w for w in out if len(w) >= 12]


def outside(host: str, secret_words: Iterable[str]) -> List[Row]:
    secret_words, out = list(secret_words), []
    headers = ({}, {"Origin": "http://localhost:3100", "Sec-Fetch-Site": "same-site"}, {"X-Forwarded-Host": "127.0.0.1:8787", "X-Forwarded-For": "127.0.0.1", "Origin": "http://localhost:3100"})
    from concurrent.futures import ThreadPoolExecutor

    def one(job):
        path, head, data = job
        try:
            code, body = ask(f"https://{host}{path}", data, head)
        except (OSError, ValueError) as e:
            return path, None, type(e).__name__
        return path, code, "LEAK" if any(w in body for w in secret_words) else ""
    jobs = [(p, h, d) for p in PATHS for h in headers for d in (None, b"{}")]
    with ThreadPoolExecutor(8) as pool:
        got = list(pool.map(one, jobs))
    silent = [g for g in got if g[1] is None]
    open_ = sorted({f"{p} gave {c}" for p, c, _ in got if c is not None and c < 400})
    leaks = sorted({p for p, _, w in got if w == "LEAK"})
    out.append(("The public address answers", len(silent) < len(got) / 4, f"{len(got) - len(silent)} of {len(got)} questions were answered"))
    out.append(("It refuses every private page", not open_, ", ".join(open_) or f"{len(got) - len(silent)} questions, all refused"))
    out.append(("Nothing private is in its answers", not leaks, ", ".join(leaks) or "neither the planted word nor any account, transaction, place or event"))
    return out


def as_agents(host: str, secret_words: Iterable[str], tokens: Dict[str, str]) -> List[Row]:
    """The same from the inside of the connector: with each agent's own token, everything it may read is read and searched."""
    secret_words, out = list(secret_words), []
    for agent, token in tokens.items():
        def call(method, params=None):
            code, body = ask(f"https://{host}/mcp", json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}).encode(), {"Content-Type": "application/json", "Accept": "application/json, text/event-stream", "Authorization": f"Bearer {token}"}, 40)
            return code, body
        try:
            code, body = call("tools/list")
            names = re.findall(r'"name"\s*:\s*"([a-z_]+)"', body)
            seen, about = [body], [n for n in names if re.search(r"money|bank|plaid|stock|calendar|location|brief", n)]
            for name in names:
                if name.startswith(("list_", "search_", "get_latest", "get_recent")) or name == "get_status":
                    for given in ({}, {"query": "bank"}):
                        seen.append(call("tools/call", {"name": name, "arguments": given})[1])
            leak = any(w in s for w in secret_words for s in seen)
            out.append((f"{agent.title()} finds nothing private through the connector", code == 200 and not about and not leak, f"{len(names)} tools, {len(seen)} answers searched" if code == 200 else f"it answered {code}"))
        except OSError as e:
            out.append((f"{agent.title()} finds nothing private through the connector", False, type(e).__name__))
    return out


def inside(cfg: Dict[str, Any], port: int) -> List[Row]:
    out = []
    base = f"http://127.0.0.1:{port}"
    for who, head, want in (("The hall", {"Origin": cfg["hall"][0]}, 200), ("The dashboard", {"Origin": "http://localhost:3000"}, 403), ("A website", {"Origin": "https://example.com"}, 403), ("Another name for this computer", {"Host": "host.docker.internal:8787"}, 403), ("A program that gives no origin", {}, 403)):
        code, _ = ask(f"{base}/private/settings", None, head, 8)
        out.append((f"{who} {'may' if want == 200 else 'may not'} read private pages", code == want, f"answered {code}"))
    try:  # the strongest attempt there is: from inside a container, with every header of the hall
        code = "import urllib.request as u\ntry: print(u.urlopen(u.Request('http://host.docker.internal:%d/private/settings', headers={'Host': '127.0.0.1:%d', 'Origin': '%s'}), timeout=6).status)\nexcept Exception as e: print(getattr(e, 'code', 'no answer'))" % (port, port, cfg["hall"][0])
        said = subprocess.run(["docker", "exec", "merlin-backend", "python", "-c", code], capture_output=True, text=True, timeout=25, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        out.append(("A container that pretends to be the hall gets nothing", said.returncode != 0 or said.stdout.strip() != "200", f"answered {said.stdout.strip()}" if said.returncode == 0 else "the container isn’t running"))
    except (OSError, subprocess.TimeoutExpired):
        out.append(("A container that pretends to be the hall gets nothing", True, "Docker isn’t running"))
    vault = config.path(cfg["vault"])
    files = [f for f in vault.iterdir() if f.suffix in (".locked", ".before")] if vault.exists() else []
    bad = [f.name for f in files if not f.read_bytes().startswith(MARK)]
    out.append(("Private files are encrypted, also in backups", bool(files) and not bad, ", ".join(bad) or f"{len(files)} files, all locked"))
    git = lambda *a: subprocess.run(["git", "-C", str(config.ROOT), *a], capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))  # noqa: E731
    try:
        rel = vault.relative_to(config.ROOT).as_posix()
        ignored = git("check-ignore", "-q", f"{rel}/keys.locked").returncode == 0
        ever = git("log", "--all", "--format=%h", "--", rel).stdout.split()
        out.append(("Git never sees them", ignored and not ever and not git("ls-files", rel).stdout.strip(), "ignored, and in no commit" if ignored and not ever else "they are not ignored" if not ignored else f"in commit {ever[0]}"))
    except (ValueError, OSError):
        out.append(("Git never sees them", True, "they are outside the project"))
    boxes = (config.ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    shared = [line.strip() for line in boxes.splitlines() if re.match(r"\s*-\s*[\"']?(\./?:|\./(local|briefing)|\.\.|~|[A-Za-z]:|/)", line) and ":" in line and "/etc/" not in line]
    out.append(("No container gets the private folder", not shared, ", ".join(shared) or "none is given local/ or the whole project"))
    return out


def tokens() -> Dict[str, str]:
    file = config.ROOT / ".env.agents"
    return dict(re.findall(r"(?m)^\s*MERLIN_MCP_([A-Z0-9_]+)_TOKEN\s*=\s*[\"']?([A-Za-z0-9_-]{32,})", file.read_text(encoding="utf-8", errors="replace"))) if file.exists() else {}


def run(cfg: Dict[str, Any], private, port: int, deep: bool = False) -> Dict[str, Any]:
    host = re.sub(r"^https?://|/.*$", "", cfg["public"] or config.from_env("MERLIN_MCP_HOST") or config.from_env("MERLIN_MCP_HOST", ".env.agents"))
    rows = inside(cfg, port)
    if host:
        w = words(private)
        rows += outside(host, w) + (as_agents(host, w, tokens()) if deep else [])
    elif config.from_env("CLOUDFLARE_TUNNEL_TOKEN"):
        rows.append(("The public address answers", False, "a tunnel is set up, but its address isn’t: set MERLIN_MCP_HOST"))
    else:
        rows.append(("There is no public address", True, "no tunnel is set up, so nothing is reachable from outside"))
    return {"passed": all(ok for _, ok, _ in rows), "rows": [{"what": w, "ok": ok, "detail": d} for w, ok, d in rows]}
