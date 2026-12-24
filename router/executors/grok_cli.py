"""The Grok CLI on your X plan. Not installed, and GRAY: until you have read xAI's terms the router sends its tasks to the paid API instead."""
import json

from .base import Cli, Result


class Grok(Cli):
    name = "grok_cli"

    def read(self, done, folder: str) -> Result:
        raw = done.stdout.decode("utf-8", errors="replace")
        try:
            said = json.loads(raw[raw.index("{"):])
        except ValueError:
            return Result(False, problem=raw[:300])
        u, text = said.get("usage") or {}, str(said.get("result") or said.get("response") or said.get("text") or "")
        good = done.returncode == 0 and bool(text) and not said.get("error")
        return Result(good, text if good else "", int(u.get("input_tokens") or 0), int(u.get("output_tokens") or 0), int(said.get("num_turns") or 1), problem="" if good else json.dumps(said.get("error") or ""))
