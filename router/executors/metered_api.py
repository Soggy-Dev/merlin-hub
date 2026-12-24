"""The paid Gemini key, behind the monthly cap. First the money is set aside, then the request goes out."""
import json
import socket
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, Optional

from .. import config, db, throttle
from ..spend import Ledger, Stopped
from .base import Result, short

Post = Callable[[str, Dict[str, str], bytes, float], Dict[str, Any]]


def post(url: str, headers: Dict[str, str], body: bytes, timeout: float) -> Dict[str, Any]:
    with urllib.request.urlopen(urllib.request.Request(url, body, headers), timeout=timeout) as r:
        return json.loads(r.read())


class Metered:
    name = "metered_api"

    def __init__(self, cfg: Dict[str, Any], ledger: Ledger, counts: throttle.DailyCounts, send: Post = post):
        self.cfg, self.own, self.ledger, self.counts, self.send = cfg, cfg["metered_api"], ledger, counts, send

    def closed(self) -> str:
        """Why nothing can go out on the paid key. Empty when something can."""
        why = config.paid_key(self.cfg)[1]
        return why or (f"the paid audits have reached this month's limit of ${self.ledger.stop / 1e6:.2f}" if self.ledger.stopped() else "")

    def run(self, prompt: str, schema: Optional[str] = None, turns: int = 1, seconds: float = 0, ref: str = "") -> Result:
        key, why = config.paid_key(self.cfg)
        if why:
            return Result(False, wait=why)
        model, longest = self.own["model"], self.own["max_output_tokens"]
        body: Dict[str, Any] = {"model": model, "messages": [{"role": "user", "content": prompt}], "max_tokens": longest}
        if schema:
            with open(schema, encoding="utf-8") as f:
                body["response_format"] = {"type": "json_schema", "json_schema": {"name": "answer", "schema": json.load(f)}}
        try:
            row = self.ledger.reserve(ref, model, self.ledger.most(model, json.dumps(body), longest))
        except Stopped as exc:
            return Result(False, wait=str(exc))
        if not self.counts.take(db.google_time(self.ledger.clock()).strftime("%Y-%m-%d"), f"paid:{model}", self.own["daily_requests"]):
            self.ledger.release(row)
            return Result(False, wait="the paid key has had all its requests for today")
        try:
            said = self.send(f"{self.own['base_url'].rstrip('/')}/chat/completions", {"Content-Type": "application/json", "Authorization": f"Bearer {key}"}, json.dumps(body).encode(), min(self.own["timeout_sec"], seconds or 1e9))
        except urllib.error.HTTPError as exc:  # refused, and refused requests aren't billed
            self.ledger.release(row)
            return Result(False, limited=exc.code == 429, problem=short(f"HTTP {exc.code}: {exc.read(2000).decode('utf-8', 'replace')}"))
        except (OSError, ValueError, socket.timeout) as exc:  # no answer: it may have been billed all the same
            return Result(False, cost_usd=self.ledger.keep(row) / 1e6, problem=f"no answer came back ({type(exc).__name__})")
        u = said.get("usage") or {}
        given, out, total = (int(u.get(k) or 0) for k in ("prompt_tokens", "completion_tokens", "total_tokens"))
        cost = self.ledger.settle(row, model, given, out, total) / 1e6
        text = str((((said.get("choices") or [{}])[0].get("message") or {}).get("content")) or "")
        return Result(bool(text), text, given, max(out, total - given), cost_usd=cost, model=str(said.get("model") or model), problem="" if text else "the answer was empty")
