"""What the paid Gemini key has cost this month, counted here from the tokens Google reports, thinking included.

Before a paid request goes out, the most it can cost is set aside. Afterwards the real cost takes its place. A request that
got no answer in time may still be billed, so its whole reserve stays counted, and so does one that was cut off by a restart.
"""
import math
import threading
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

import db

CAP = 5_000_000  # millionths of a dollar a month: never passed, not even by the dearest answer
STOP = 4_500_000  # from here on no new paid audit starts
ASK = 250_000  # what could cost more than this waits for the owner's OK
# Dollars per million tokens, in and out; what the model thinks counts as out. From aistudio.google.com/docs/pricing, 23 December 2026.
PRICES = {"gemini-helium": (1.50, 7.50), "gemini-4-neon": (3.00, 15.00)}
_one = threading.Lock()  # one backend process: two audits can't both take the last of the money


class Stopped(Exception):
    """No paid request may be sent. Said to the owner as it is."""


def usd(micros: float) -> str:
    return f"${micros / 1e6:.2f}" if micros >= 995_000 or not micros else f"{micros / 1e4:.1f} cents"


def price(model: str, tokens_in: int, tokens_out: int) -> int:
    if model not in PRICES:
        raise Stopped(f"the price of {model} isn't known here, so it can't be used on the paid key")
    a, b = PRICES[model]
    return math.ceil(tokens_in * a + tokens_out * b)


def most(model: str, words: str, images: int, longest_answer: int) -> int:
    """The most one request can cost. Every digit is counted as a token, other text as one per three letters, and an image generously."""
    digits = sum(c.isdigit() for c in words)
    return price(model, digits + math.ceil((len(words) - digits) / 3) + 2500 * images, longest_answer)


def month(now: Optional[datetime] = None) -> str:
    return (now or datetime.now(timezone.utc)).astimezone(ZoneInfo("America/Los_Angeles")).strftime("%Y-%m")


class Spending:
    def __init__(self, engine=None):
        self._engine = engine or db.engine

    def _do(self, sql: str, **given) -> Any:
        try:
            with self._engine.begin() as conn:
                got = conn.execute(text(sql), given)
                return got.first() if got.returns_rows else None
        except SQLAlchemyError as exc:
            print(f"[spend] the month's spending is not available: {type(exc).__name__}", flush=True)
            raise Stopped("this month's spending could not be read, so nothing was sent on the paid key") from exc

    def spent(self) -> int:
        return int(self._do("SELECT COALESCE(SUM(micros), 0) FROM audit_spend WHERE month = :m", m=month())[0])

    def reserve(self, sub_id: str, model: str, worst: int) -> int:
        """Sets the most it can cost aside, before it is sent. Raises Stopped when the month has no room for it."""
        with _one:
            now = self.spent()
            if now >= STOP:
                raise Stopped(f"the paid audits have used {usd(now)} of this month's {usd(CAP)}, so I've stopped them")
            if now + worst > CAP:
                raise Stopped(f"it could cost up to {usd(worst)}, and only {usd(CAP - now)} of this month's {usd(CAP)} is left")
            return int(self._do("INSERT INTO audit_spend (month, at, submission_id, model, micros, state) VALUES (:m, :at, :s, :model, :worst, 'open') RETURNING id",
                                m=month(), at=datetime.now(timezone.utc), s=sub_id, model=model, worst=worst)[0])

    def settle(self, row: int, model: str, usage: Any) -> int:
        """Puts the real cost in place of the reserve. Thinking isn't in completion_tokens, only in the total. Without a count the reserve stays."""
        given, said, total = (int(getattr(usage, k, 0) or 0) for k in ("prompt_tokens", "completion_tokens", "total_tokens"))
        out = max(said, total - given)
        if not given or not out:
            return self.keep(row)
        cost = price(model, given, out)
        self._do("UPDATE audit_spend SET micros = :c, tokens_in = :i, tokens_out = :o, state = 'done' WHERE id = :id", c=cost, i=given, o=out, id=row)
        return cost

    def keep(self, row: int) -> int:
        """It may have been billed and nobody can say for how much: the reserve counts."""
        self._do("UPDATE audit_spend SET state = 'unknown' WHERE id = :id", id=row)
        return int(self._do("SELECT micros FROM audit_spend WHERE id = :id", id=row)[0])

    def release(self, row: int) -> None:
        """Google refused it, and refused requests aren't billed."""
        self._do("UPDATE audit_spend SET micros = 0, state = 'refused' WHERE id = :id", id=row)

    def summary(self) -> Dict[str, Any]:
        spent = self.spent()
        n = int(self._do("SELECT COUNT(*) FROM audit_spend WHERE month = :m AND state IN ('done', 'unknown')", m=month())[0])
        return {"month": month(), "since": f"{month()}-01", "spent_usd": round(spent / 1e6, 4), "cap_usd": CAP / 1e6, "stop_usd": STOP / 1e6, "stopped": spent >= STOP, "requests": n}


spending = Spending()
