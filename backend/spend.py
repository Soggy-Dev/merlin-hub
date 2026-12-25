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
import merlin_router

# Low on purpose, like config/merlin.toml: they only count until the router has said the owner's own, see limits().
CAP = 1_000_000  # millionths of a dollar a month: never passed, not even by the dearest answer
STOP = 500_000  # from here on no new paid audit starts
ASK = 100_000  # what could cost more than this waits for the owner's OK
# Dollars per million tokens, in and out; what the model thinks counts as out. From aistudio.google.com/docs/pricing, 23 December 2026.
PRICES = {"gemini-helium": (1.50, 7.50), "gemini-4-neon": (3.00, 15.00)}
if merlin_router.SETTINGS:  # under v2 there is one home for these: config/merlin.toml
    _cap = merlin_router.SETTINGS["api_cap"]
    CAP, ASK = round(_cap["monthly_hard_cap_usd"] * 1e6), round(_cap["ask_above_usd"] * 1e6)
    STOP = CAP * _cap["kill_switch_pct"] // 100
    PRICES = {k: tuple(v) for k, v in merlin_router.SETTINGS["prices"].items()}
_told: Dict[str, int] = {}  # what the router said last
_one = threading.Lock()  # one backend process: two audits can't both take the last of the money


class Stopped(Exception):
    """No paid request may be sent. Said to the owner as it is."""


def limits() -> Dict[str, int]:
    """The month's cap, where new paid audits stop, and what waits for the owner's OK. The owner's own are in local/settings/merlin.toml, and no container may see that folder, so the router says them.
    When it can't be reached, what it said last counts, and before that the low ones above."""
    try:
        said = merlin_router.ask("/limits", {}, 3)
        _told.update({k: int(said[k]) for k in ("cap", "stop", "ask")})
    except (merlin_router.Away, merlin_router.No, KeyError, TypeError, ValueError):
        pass
    return {"cap": CAP, "stop": STOP, "ask": ASK, **_told}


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
        own = limits()
        with _one:
            now = self.spent()
            if now >= own["stop"]:
                raise Stopped(f"the paid audits have used {usd(now)} of this month's {usd(own['cap'])}, so I've stopped them")
            if now + worst > own["cap"]:
                raise Stopped(f"it could cost up to {usd(worst)}, and only {usd(own['cap'] - now)} of this month's {usd(own['cap'])} is left")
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

    def estimate(self, micros: int, what: str) -> None:
        """What was probably spent before it was counted here. It counts like the rest and is shown apart, as an estimate."""
        self._do("INSERT INTO audit_spend (month, at, submission_id, model, micros, state) VALUES (:m, :at, 'estimate', :w, :c, 'estimate')", m=month(), at=datetime.now(timezone.utc), w=what[:128], c=micros)

    def estimated(self) -> int:
        return int(self._do("SELECT COALESCE(SUM(micros), 0) FROM audit_spend WHERE month = :m AND state = 'estimate'", m=month())[0])

    def summary(self) -> Dict[str, Any]:
        spent, own = self.spent(), limits()
        n = int(self._do("SELECT COUNT(*) FROM audit_spend WHERE month = :m AND state IN ('done', 'unknown')", m=month())[0])
        return {"month": month(), "since": f"{month()}-01", "spent_usd": round(spent / 1e6, 4), "estimated_usd": round(self.estimated() / 1e6, 4), "cap_usd": own["cap"] / 1e6, "stop_usd": own["stop"] / 1e6, "stopped": spent >= own["stop"], "requests": n}



class RouterSpending(Spending):
    """The same, with the router's ledger (data/merlin.db, api_spend_ledger) as the one that counts. The table here keeps one line, state "mirror", with what was spent there,
    so that the old routing knows it if you switch back; and what the table had counted before goes along to the router."""

    def _tell(self, path: str, **body: Any) -> Dict[str, Any]:
        try:
            return merlin_router.ask(path, body)
        except (merlin_router.No, merlin_router.Away) as exc:
            raise Stopped(str(exc)) from exc

    def _before(self) -> int:
        return int(self._do("SELECT COALESCE(SUM(micros), 0) FROM audit_spend WHERE month = :m AND state != 'mirror'", m=month())[0])

    def _look(self) -> Dict[str, Any]:
        before = self._before()
        got = self._tell("/spend", before=before, estimated=self.estimated())
        with _one:
            there = got["spent_micros"] - before
            if not self._do("UPDATE audit_spend SET micros = :c, at = :at WHERE month = :m AND state = 'mirror' RETURNING id", c=there, at=datetime.now(timezone.utc), m=got["month"]) and there:
                self._do("INSERT INTO audit_spend (month, at, submission_id, model, micros, state) VALUES (:m, :at, 'router', 'various', :c, 'mirror')", m=got["month"], at=datetime.now(timezone.utc), c=there)
        return got

    def spent(self) -> int:
        return int(self._look()["spent_micros"])

    def reserve(self, sub_id: str, model: str, worst: int) -> int:
        row = int(self._tell("/spend/reserve", ref=sub_id, model=model, worst=worst, before=self._before(), estimated=self.estimated())["row"])
        self._look()
        return row

    def _end(self, path: str, **body: Any) -> int:
        cost = int(self._tell(path, **body)["micros"])
        self._look()
        return cost

    def settle(self, row: int, model: str, usage: Any) -> int:
        given, said, total = (int(getattr(usage, k, 0) or 0) for k in ("prompt_tokens", "completion_tokens", "total_tokens"))
        return self._end("/spend/settle", row=row, model=model, tokens_in=given, tokens_out=said, total=total)

    def keep(self, row: int) -> int:
        return self._end("/spend/keep", row=row)

    def release(self, row: int) -> None:
        self._end("/spend/release", row=row)

    def summary(self) -> Dict[str, Any]:
        got = self._look()
        n = int(self._do("SELECT COUNT(*) FROM audit_spend WHERE month = :m AND state IN ('done', 'unknown')", m=month())[0])
        return {**{k: got[k] for k in ("month", "since", "spent_usd", "cap_usd", "stop_usd", "stopped")}, "estimated_usd": round(self.estimated() / 1e6, 4), "requests": got["requests"] + n}


spending = RouterSpending() if merlin_router.V2 else Spending()
