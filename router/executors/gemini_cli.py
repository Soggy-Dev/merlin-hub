"""Google's Antigravity CLI, `agy`, on your personal Google plan. It replaced the Gemini CLI. Its deny list in config/merlin.toml covers files, commands,
pages and connectors. Its own web search has no setting: a question about something recent needs it, and everything else is told not to use it."""
import functools
import json
from typing import Any, Dict

from .base import Cli, Result, Spawn, events, spawn


def ends(line: bytes) -> bool:
    """Its last line: the result, good or bad."""
    return any(r.get("event") == "result" or isinstance(r.get("result"), dict) for r in events(line))


class Gemini(Cli):
    name = "gemini_cli"

    def __init__(self, cfg: Dict[str, Any], start: Spawn = spawn):
        super().__init__(cfg, functools.partial(spawn, last=ends) if start is spawn else start)

    def feed(self, prompt: str) -> bytes:
        return (json.dumps({"event": "user", "message": {"content": prompt}}) + "\n").encode("utf-8")

    def read(self, done, folder: str) -> Result:
        rows = events(done.stdout)
        ends = [r.get("result") if isinstance(r.get("result"), dict) else r for r in rows]
        end = next((r for r in reversed(ends) if "response" in r or r.get("status") in ("ERROR", "SUCCESS")), None)
        if end is None:
            return Result(False, problem=" ".join(str(r.get("error") or r.get("message") or "") for r in rows if r.get("error") or r.get("event") == "error") or ("" if rows else done.stdout.decode("utf-8", errors="replace")))
        u, text, wrong = end.get("usage") or {}, str(end.get("response") or ""), end.get("error")
        n = lambda *names: next((int(u[k]) for k in names if isinstance(u.get(k), (int, float))), 0)  # noqa: E731
        good = done.returncode == 0 and bool(text.strip()) and not wrong and end.get("status", "SUCCESS") == "SUCCESS"
        model = str(end.get("model") or next((r["model"] for r in rows if isinstance(r.get("model"), str)), "") or self.own["model"])
        return Result(good, text if good else "", n("input_tokens", "prompt_tokens"), n("output_tokens", "completion_tokens") + n("thinking_tokens", "reasoning_tokens"), int(end.get("num_turns") or 1), model=model,
                      searched=any((s := r.get("step_update")) and isinstance(s, dict) and s.get("tool_name") == "search_web" and s.get("state") == "DONE" for r in rows), problem="" if good else str(wrong if isinstance(wrong, str) else json.dumps(wrong)) if wrong else "")
