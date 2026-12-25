"""Grok Build, `grok -p`, on your own Grok plan. Without a prompt behind -p it reads stdin. In config/merlin.toml it keeps its search and loses every other tool:
its own sandbox does nothing on Windows, so that list is what counts."""
import json

from .base import Cli, Result, events, links


class Grok(Cli):
    name = "grok_cli"

    def argv(self, folder, schema, turns):
        return super().argv(folder, schema, turns) + ["--max-turns", str(min(max(turns, 6), self.own["max_steps"]))]

    def read(self, done, folder: str) -> Result:
        rows = events(done.stdout)
        end = next((r for r in reversed(rows) if r.get("type") in ("result", "error")), None)
        if end is None:  # it was stopped, for example after its last step, and then only its single steps say what they used
            steps = [x for r in rows if r.get("type") == "assistant" and (x := (r.get("message") or {}).get("usage"))]
            add = lambda key: sum(int(x.get(key) or 0) for x in steps)  # noqa: E731
            return Result(False, "", add("input_tokens") + add("cache_read_input_tokens"), add("output_tokens"), len(steps), tokens_cached=add("cache_read_input_tokens"),
                          problem=f"it used up its {self.own['max_steps']} steps without an answer" if b"max_turns" in done.stdout else "")
        u, text = end.get("usage") or {}, str(end.get("result") or end.get("text") or "")
        good = done.returncode == 0 and end["type"] == "result" and not end.get("is_error") and (end.get("stop_reason") or end.get("stopReason") or "end_turn") == "end_turn" and bool(text.strip())
        seen = links(" ".join(json.dumps(b, ensure_ascii=False).replace("\\", " ") for r in rows if r.get("type") in ("user", "assistant") for b in (r.get("message") or {}).get("content") or [] if isinstance(b, dict) and b.get("type") not in ("text", "thinking")))
        return Result(good, text if good else "", int(u.get("input_tokens") or 0) + int(u.get("cache_read_input_tokens") or 0), int(u.get("output_tokens") or 0), int(end.get("num_turns") or 1),
                      model=", ".join(end.get("modelUsage") or {}) or next((str(r["model"]) for r in rows if r.get("type") == "system" and r.get("model")), ""),
                      tokens_cached=int(u.get("cache_read_input_tokens") or 0), seen=seen, searched=bool(seen), problem="" if good else str(end.get("message") or end.get("error") or end.get("stopReason") or ""))
