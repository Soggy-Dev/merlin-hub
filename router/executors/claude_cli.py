"""Claude Code, `claude -p`, on your Claude plan."""
from typing import List, Optional

from .base import Cli, Result, events, until_epoch

WINDOWS = {"five_hour": "5HR", "seven_day": "WEEKLY"}


class Claude(Cli):
    name = "claude_cli"

    def argv(self, folder: str, schema: Optional[str], turns: int) -> List[str]:
        return super().argv(folder, schema, turns) + [self.own["turns_flag"], str(max(1, min(turns, self.own["max_turns"])))]

    def read(self, done, folder: str) -> Result:
        rows, told, limited, until = events(done.stdout), {}, False, None
        for info in (r.get("rate_limit_info") or {} for r in rows if r.get("type") == "rate_limit_event"):
            for theirs, ours in WINDOWS.items():
                w = (info.get("unifiedWindows") or {}).get(theirs) or {}
                if isinstance(w.get("utilization"), (int, float)) and (end := until_epoch(w.get("resetsAt"))):
                    told[ours] = (100.0 * w["utilization"], end)
            if info.get("status") == "rejected":
                limited, until = True, until_epoch(info.get("resetsAt"))
        end = next((r for r in reversed(rows) if r.get("type") == "result"), None)
        if end is None:
            return Result(False, told=told, limited=limited, until=until)
        u = end.get("usage") or {}
        n = sum(int(u.get(k) or 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
        good = not end.get("is_error") and done.returncode == 0
        said = str(end.get("result") or "")
        return Result(good, said if good else "", n, int(u.get("output_tokens") or 0), int(end.get("num_turns") or 1), told=told, limited=limited, until=until, model=str((rows[0] if rows else {}).get("model") or ""), problem="" if good else said or str(end.get("subtype") or ""))
