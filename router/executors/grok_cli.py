"""Grok Build, `grok -p`, on your own Grok plan. Without a prompt behind -p it reads stdin. In config/merlin.toml it keeps its search and loses every other tool:
its own sandbox does nothing on Windows, so that list is what counts."""
import json

from .base import Cli, Result, events, links


class Grok(Cli):
    name = "grok_cli"

    def argv(self, folder, schema, turns):
        return super().argv(folder, schema, turns) + ["--max-turns", str(max(turns, 6))]

    def read(self, done, folder: str) -> Result:
        rows = events(done.stdout)
        end = next((r for r in reversed(rows) if r.get("type") in ("result", "error")), None)
        if end is None:
            return Result(False)
        u, text = end.get("usage") or {}, str(end.get("result") or end.get("text") or "")
        good = done.returncode == 0 and end["type"] == "result" and not end.get("is_error") and (end.get("stop_reason") or end.get("stopReason") or "end_turn") == "end_turn" and bool(text.strip())
        seen = links(" ".join(json.dumps(b, ensure_ascii=False).replace("\\", " ") for r in rows if r.get("type") in ("user", "assistant") for b in (r.get("message") or {}).get("content") or [] if isinstance(b, dict) and b.get("type") not in ("text", "thinking")))
        return Result(good, text if good else "", int(u.get("input_tokens") or 0) + int(u.get("cache_read_input_tokens") or 0), int(u.get("output_tokens") or 0), int(end.get("num_turns") or 1),
                      model=", ".join(end.get("modelUsage") or {}) or next((str(r["model"]) for r in rows if r.get("type") == "system" and r.get("model")), ""),
                      seen=seen, searched=bool(seen), problem="" if good else str(end.get("message") or end.get("error") or end.get("stopReason") or ""))
