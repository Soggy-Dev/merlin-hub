"""Codex, `codex exec`, on your ChatGPT plan. It may read, not write, and works in an empty folder."""
import os
import re
from datetime import datetime
from typing import List, Optional

from .base import Cli, Result, events


class Codex(Cli):
    name = "codex_cli"

    def argv(self, folder: str, schema: Optional[str], turns: int) -> List[str]:
        return super().argv(folder, schema, turns) + (["--output-schema", schema] if schema else []) + ["-o", os.path.join(folder, "out.txt"), "-"]

    def read(self, done, folder: str) -> Result:
        rows, file = events(done.stdout), os.path.join(folder, "out.txt")
        usage = [r.get("usage") or {} for r in rows if r.get("type") == "turn.completed"]
        wrong = next((str((r.get("error") or {}).get("message") or r.get("message") or "") for r in rows if r.get("type") in ("turn.failed", "error")), "")
        text = ""
        if os.path.exists(file):
            with open(file, encoding="utf-8", errors="replace") as f:
                text = f.read().strip()
        good = done.returncode == 0 and bool(text) and bool(usage)
        return Result(good, text if good else "", sum(int(u.get("input_tokens") or 0) for u in usage), sum(int(u.get("output_tokens") or 0) for u in usage), max(1, len(usage)), problem="" if good else wrong, until=None if good else again(wrong))


def again(said: str) -> Optional[datetime]:
    """"...or try again at Dec 26th, 2026 5:46 PM." in this computer's own time."""
    m = re.search(r"try again at (\w{3})\w* (\d{1,2})(?:st|nd|rd|th)?, (\d{4}) (\d{1,2}:\d{2} [AP]M)", said)
    try:
        return datetime.strptime(" ".join(m.groups()), "%b %d %Y %I:%M %p").astimezone() if m else None
    except ValueError:
        return None
