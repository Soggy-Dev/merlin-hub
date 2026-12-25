"""Stands in for the router on Windows (router/service.py), so that no test needs it."""
from unittest import mock

import merlin_router


class FakeRouter:
    def __init__(self):
        self.plans = {}  # what the owner's plans answer: a text, or nothing while nobody is signed in
        self.found = {}  # what Grok finds
        self.left = 50  # what audits may still take of the free key today
        self.asked, self.kinds, self.card, self.away, self.spent, self.rows = [], [], "", False, 0, {}

    def ask(self, path, body=None, seconds=6):
        body = body or {}
        self.asked.append((path, body))
        if self.away:
            raise merlin_router.Away(merlin_router.AWAY)
        if path == "/usage":
            return {"free_key": {"left_for_audits": self.left}}
        if path == "/dlp":
            kinds = [k for k in self.kinds if not (k == "cad" and body["destination"] == merlin_router.PAID) and not (k == "export" and body.get("cleared"))]
            return {"ok": not kinds, "reasons": [f"It holds {k}" for k in kinds], "kinds": kinds}
        if path == "/cli":
            return {p: {"ready": p in self.plans, "why": ""} for p in ("claude_cli", "codex_cli", "gemini_cli", "grok_cli")}
        if path == "/cli/ask":
            text = self.plans.get(body["by"])
            return {"ok": True, "text": text, "model": f"{body['by']}-model", "seconds": 2.5, "why": ""} if text else {"ok": False, "text": "", "model": "", "seconds": 0, "why": "It isn't signed in on this PC"}
        if path == "/cli/research":
            return self.found or {"ok": False, "text": "", "model": "", "seconds": 0, "why": "Grok isn't signed in on this PC"}
        if path == "/gpu/gemma":
            return {"why": self.card}
        if path == "/spend/reserve":
            if self.spent + body["before"] + body["worst"] > 5_000_000:
                raise merlin_router.No("only little of this month is left")
            self.rows[len(self.rows) + 1] = body["worst"]
            self.spent += body["worst"]
            return {"row": len(self.rows)}
        if path in ("/spend/settle", "/spend/keep", "/spend/release"):
            had = self.rows[body["row"]]
            now = had if path == "/spend/keep" else 0 if path == "/spend/release" else round(body["tokens_in"] * 1.5 + max(body["tokens_out"], body["total"] - body["tokens_in"]) * 7.5)
            self.spent += now - had
            self.rows[body["row"]] = now
            return {"micros": now}
        if path == "/spend":
            spent = self.spent + body["before"]
            return {"month": __import__("spend").month(), "since": "", "spent_micros": spent, "spent_usd": spent / 1e6, "cap_usd": 5.0, "stop_usd": 4.5, "stopped": spent >= 4_500_000, "requests": len(self.rows)}
        raise AssertionError(path)

    def told(self):
        return [b for p, b in self.asked if p == "/cli/ask"]

    def dlp(self):
        return [b for p, b in self.asked if p == "/dlp"]


def use(case) -> FakeRouter:
    fake = FakeRouter()
    for name, new in (("ask", fake.ask), ("V2", True)):
        p = mock.patch.object(merlin_router, name, new)
        p.start()
        case.addCleanup(p.stop)
    p = mock.patch.dict(merlin_router.SETTINGS, {"executors": {}})  # no plans, unless a test is about them
    p.start()
    case.addCleanup(p.stop)
    return fake
