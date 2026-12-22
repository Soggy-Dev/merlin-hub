#!/usr/bin/env python3
"""Agent tokens for the public MCP gateway. Tokens live in .env.agents (git-ignored) and are never printed.

  python tools/agents.py check              is agents.json valid, and does every remote agent have its own token?
  python tools/agents.py rotate --all       new tokens for every remote agent (or name them: rotate GROK CLAUDE)
  python tools/agents.py copy GROK          put that agent's connector URL on the clipboard, kept out of clipboard history
  python tools/agents.py clear              empty the clipboard afterwards

"copy" needs MERLIN_MCP_HOST in .env.agents: the tunnel's public host name, without https://.
After "rotate", restart the gateway:  docker compose --profile tunnel up -d --force-recreate mcp-gateway
"""
import os
import re
import secrets
import shutil
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "backend"))
import agents  # noqa: E402

ENV, TOKENS = os.path.join(ROOT, ".env"), os.path.join(ROOT, ".env.agents")
HEADER = "# One secret token per agent, read only by the gateway. Written by tools/agents.py. Never commit or share this file.\n"
_TOKEN_LINE = re.compile(r"^MERLIN_MCP_(?:[A-Z0-9_]+_)?TOKEN=")
REMOTE = [a for a, row in agents.AGENTS.items() if row["access"] != "local"]


def variable(agent: str) -> str:
    return f"MERLIN_MCP_{agent}_TOKEN"


def read(path: str) -> dict:
    if not os.path.isfile(path):
        return {}
    with open(path, encoding="utf-8-sig") as f:
        pairs = (line.rstrip("\r\n").split("=", 1) for line in f if "=" in line and not line.lstrip().startswith("#"))
        return {k.strip(): v.strip() for k, v in pairs}


def write_private(path: str, text: str) -> None:
    tmp = path + ".tmp"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, path)


def rotate(wanted: list) -> None:
    unknown = [a for a in wanted if a not in REMOTE]
    if unknown or not wanted:
        sys.exit(f"Name agents with remote access: {', '.join(REMOTE)}" + (f" (not: {', '.join(unknown)})" if unknown else ""))
    values = read(TOKENS)
    keep = {k: v for k, v in values.items() if not _TOKEN_LINE.match(k + "=")}
    tokens = {a: secrets.token_hex(32) if a in wanted else values.get(variable(a), "") for a in REMOTE}
    write_private(TOKENS, HEADER + "".join(f"{k}={v}\n" for k, v in [*keep.items(), *((variable(a), t) for a, t in tokens.items() if t)]))
    # Tokens used to be in .env, where the backend could read them too.
    with open(ENV, encoding="utf-8", newline="") as f:
        lines = f.readlines()
    rest = [line for line in lines if not _TOKEN_LINE.match(line)]
    if rest != lines:
        write_private(ENV, "".join(rest).replace("\r\n", "\n"))
        print(f"Removed {len(lines) - len(rest)} old agent tokens from .env.")
    print(f"New token for: {', '.join(wanted)}. The old ones stop working when the gateway restarts:")
    print("  docker compose --profile tunnel up -d --force-recreate mcp-gateway")


def check() -> None:
    values, bad = read(TOKENS), 0
    tokens = [values.get(variable(a), "") for a in REMOTE]
    for a, t in zip(REMOTE, tokens):
        state = "no token yet" if not t else "token too short" if len(t) < 32 else "SAME TOKEN AS ANOTHER AGENT" if tokens.count(t) > 1 else "ok"
        bad += state != "ok"
        print(f"{a:<14}{agents.AGENTS[a]['access']:<8}{state}")
    print("Local only: " + ", ".join(a for a in agents.AGENTS if a not in REMOTE))
    sys.exit(1 if bad else 0)


def to_clipboard(text: str) -> None:
    if sys.platform == "win32":
        # The two extra formats keep it out of clipboard history (Win+V) and cloud sync. The text arrives on stdin, never as an argument.
        script = (
            "Add-Type -AssemblyName System.Windows.Forms; $t=[Console]::In.ReadToEnd(); if (!$t) {[Windows.Forms.Clipboard]::Clear(); exit};"
            "$d=New-Object Windows.Forms.DataObject; $d.SetText($t);"
            "foreach ($f in 'CanIncludeInClipboardHistory','CanUploadToCloudClipboard') {$d.SetData($f, (New-Object IO.MemoryStream(,[byte[]](0,0,0,0))))};"
            "[Windows.Forms.Clipboard]::SetDataObject($d,$true)"
        )
        command = ["powershell.exe", "-NoProfile", "-STA", "-Command", script]
    else:
        command = next((c for c in (["pbcopy"], ["wl-copy"], ["xclip", "-selection", "clipboard"]) if shutil.which(c[0])), None)
        if not command:
            sys.exit("No clipboard tool found (pbcopy, wl-copy or xclip).")
    subprocess.run(command, input=text, text=True, check=True)


def copy(agent: str) -> None:
    values = read(TOKENS)
    token, host = values.get(variable(agent)), values.get("MERLIN_MCP_HOST")
    if not token:
        sys.exit(f"{agent} has no token. Agents with remote access: {', '.join(REMOTE)}")
    if not host:
        sys.exit("Set MERLIN_MCP_HOST in .env.agents to the tunnel's host name.")
    to_clipboard(f"https://{host}/mcp/{token}")
    print(f"{agent}'s connector URL is on the clipboard. Treat it like a password.")


if __name__ == "__main__":
    what, rest = (sys.argv[1] if len(sys.argv) > 1 else ""), [a.upper() for a in sys.argv[2:]]
    if what == "check":
        check()
    elif what == "rotate":
        rotate(REMOTE if rest == ["--ALL"] else rest)
    elif what == "copy" and len(rest) == 1:
        copy(rest[0])
    elif what == "clear":
        to_clipboard("")
        print("Clipboard emptied.")
    else:
        sys.exit(__doc__)
