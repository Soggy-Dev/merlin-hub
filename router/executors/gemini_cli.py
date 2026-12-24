"""The Gemini CLI on your Google plan. It isn't installed yet, so this follows its documentation and is tested with made-up answers."""
import json

from .base import Cli, Result


class Gemini(Cli):
    name = "gemini_cli"

    def read(self, done, folder: str) -> Result:
        raw = done.stdout.decode("utf-8", errors="replace")
        try:
            said = json.loads(raw[raw.index("{"):])
        except ValueError:
            return Result(False, problem=raw[:300])
        models = ((said.get("stats") or {}).get("models") or {}).values()
        tokens = [m.get("tokens") or {} for m in models if isinstance(m, dict)]
        text, wrong = str(said.get("response") or ""), said.get("error")
        good = done.returncode == 0 and bool(text) and not wrong
        return Result(good, text if good else "", sum(int(t.get("prompt") or 0) for t in tokens), sum(int(t.get("candidates") or 0) + int(t.get("thoughts") or 0) for t in tokens), problem="" if good else json.dumps(wrong) if wrong else "")
