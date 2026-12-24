"""Keeps the rules for Claude Code, Codex and the Gemini CLI the same. AGENTS.md is the one to edit; CLAUDE.md and GEMINI.md are copies.

  python tools/sync_agents.py           writes the copies
  python tools/sync_agents.py --check   only says whether they are the same (exit code 1 if not)

Codex reads AGENTS.md in this folder itself, so nothing outside the project is touched. A copy that somebody edited by hand is
never overwritten: it says so, and you move the change to AGENTS.md first.
"""
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COPIES = ("CLAUDE.md", "GEMINI.md")
MARK = re.compile(r"\n*<!-- Copy of AGENTS\.md, made by tools/sync_agents\.py\. Edit AGENTS\.md instead\. ([0-9a-f]{16}) -->\s*\Z")


def sign(text: str) -> str:
    return hashlib.sha256(text.strip().encode()).hexdigest()[:16]


def sync(root: Path = ROOT, only_check: bool = False) -> int:
    main = root / "AGENTS.md"
    if not main.exists():
        print("AGENTS.md is missing", file=sys.stderr)
        return 2
    rules, bad = main.read_text(encoding="utf-8").strip(), 0
    for name in COPIES:
        file = root / name
        had = file.read_text(encoding="utf-8") if file.exists() else ""
        mark = MARK.search(had)
        body = MARK.sub("", had).strip()
        if body == rules and mark:
            continue
        if had and body != rules and (not mark or mark[1] != sign(body)):
            print(f"{name} was edited by hand; move that change to AGENTS.md, then delete {name} and run this again", file=sys.stderr)
            bad = 1
        elif only_check:
            print(f"{name} is out of date", file=sys.stderr)
            bad = 1
        else:
            file.write_text(f"{rules}\n\n<!-- Copy of AGENTS.md, made by tools/sync_agents.py. Edit AGENTS.md instead. {sign(rules)} -->\n", encoding="utf-8", newline="\n")
            print(f"{name} written")
    return bad


if __name__ == "__main__":
    sys.exit(sync(only_check="--check" in sys.argv))
