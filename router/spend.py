"""The one ledger of what the paid key costs, for the hub's audits and the router's own tasks alike.

Before a request goes out, the most it can cost is set aside. Afterwards the real cost takes its place. A request that got no
answer may still be billed, so its whole reserve stays counted, and so does one that was cut off by a restart.
"""
import math
from datetime import datetime
from typing import Any, Dict, Optional

from . import db


class Stopped(Exception):
    """No paid request may be sent. Said to the owner as it is."""


def usd(micros: float) -> str:
    return f"${micros / 1e6:.2f}" if micros >= 995_000 or not micros else f"{micros / 1e4:.1f} cents"


class Ledger:
    def __init__(self, cfg: Dict[str, Any], base: db.Database, clock=db.now):
        self.cfg, self.db, self.clock = cfg, base, clock
        cap = cfg["api_cap"]
        self.cap = round(cap["monthly_hard_cap_usd"] * 1e6)
        self.stop = self.cap * cap["kill_switch_pct"] // 100
        self.ask = round(cap["ask_above_usd"] * 1e6)

    def month(self, at: Optional[datetime] = None) -> str:
        return db.google_time(at or self.clock()).strftime("%Y-%m")

    def price(self, model: str, tokens_in: int, tokens_out: int) -> int:
        if model not in self.cfg["prices"]:
            raise Stopped(f"the price of {model} isn't known here, so it can't be used on the paid key")
        a, b = self.cfg["prices"][model]
        return math.ceil(tokens_in * a + tokens_out * b)

    def most(self, model: str, words: str, longest_answer: int, images: int = 0) -> int:
        """The most one request can cost: every digit counts as a token, other text as one per three letters."""
        digits = sum(ch.isdigit() for ch in words)
        return self.price(model, digits + math.ceil((len(words) - digits) / 3) + 2500 * images, longest_answer)

    def _spent(self, c) -> int:
        return int(c.execute("SELECT COALESCE(SUM(micros), 0) FROM api_spend_ledger WHERE month_ym = ?", (self.month(),)).fetchone()[0])

    def spent(self) -> int:
        with self.db.open() as c:
            return self._spent(c)

    def stopped(self) -> bool:
        return self.spent() >= self.stop

    def before(self, micros: int, estimated: int = 0) -> None:
        """What the hub's older table counted this month, before this ledger took over or while the old routing was on. One line that is kept up to date, and it says how much of it is an estimate."""
        month = self.month()
        with self.db.change() as c:
            c.execute("DELETE FROM api_spend_ledger WHERE month_ym = ? AND state = 'before'", (month,))
            if micros > 0:
                c.execute("INSERT INTO api_spend_ledger (month_ym, provider, model, input_tokens, output_tokens, cost_usd, created_at, micros, state, ref) VALUES (?,?,?,0,0,?,?,?,'before',?)", (month, "gemini", "various", micros / 1e6, db.stamp(), micros, "the hub's older table" + (f", {usd(estimated)} of it is an ESTIMATE" if estimated else "")))

    def reserve(self, ref: str, model: str, worst: int) -> int:
        """Sets the most it can cost aside, before it is sent. Raises Stopped when the month has no room for it. Two requests can't both take the last of the money: the sum is read under the write lock."""
        self.price(model, 0, 0)
        if worst <= 0:
            raise Stopped("a request without a price can't be sent")
        with self.db.change() as c:
            now = self._spent(c)
            if now >= self.stop:
                raise Stopped(f"the paid audits have used {usd(now)} of this month's {usd(self.cap)}, so I've stopped them")
            if now + worst > self.cap:
                raise Stopped(f"it could cost up to {usd(worst)}, and only {usd(self.cap - now)} of this month's {usd(self.cap)} is left")
            row = c.execute("INSERT INTO api_spend_ledger (month_ym, provider, model, input_tokens, output_tokens, cost_usd, created_at, micros, state, ref) VALUES (?,?,?,0,0,?,?,?,'open',?)", (self.month(), "gemini", model, worst / 1e6, db.stamp(self.clock()), worst, ref)).lastrowid
            db.write_event(c, "SPEND_RESERVED", ref, {"model": model, "micros": worst})
            return int(row)

    def _end(self, row: int, state: str, micros: Optional[int] = None, tokens_in: int = 0, tokens_out: int = 0) -> int:
        with self.db.change() as c:
            had = c.execute("SELECT micros, state, ref, model FROM api_spend_ledger WHERE spend_id = ?", (row,)).fetchone()
            if not had or had["state"] == "before":
                raise Stopped(f"there is no spending line {row}")
            if had["state"] != "open":  # it was settled already; a repeated message changes nothing
                return int(had["micros"])
            cost = int(had["micros"]) if micros is None else micros
            c.execute("UPDATE api_spend_ledger SET micros = ?, cost_usd = ?, input_tokens = ?, output_tokens = ?, state = ? WHERE spend_id = ?", (cost, cost / 1e6, tokens_in, tokens_out, state, row))
            db.write_event(c, "SPEND_" + state.upper(), had["ref"], {"model": had["model"], "micros": cost})
            return cost

    def settle(self, row: int, model: str, tokens_in: int, tokens_out: int, total: int = 0) -> int:
        """Puts the real cost in place of the reserve. Thinking isn't in the answer's count, only in the total. Without a count the reserve stays."""
        out = max(tokens_out, total - tokens_in)
        return self._end(row, "done", self.price(model, tokens_in, out), tokens_in, out) if tokens_in > 0 and out > 0 else self.keep(row)

    def keep(self, row: int) -> int:
        """It may have been billed and nobody can say for how much: the reserve counts."""
        return self._end(row, "unknown")

    def release(self, row: int) -> int:
        """Google refused it, and refused requests aren't billed."""
        return self._end(row, "refused", 0)

    def summary(self) -> Dict[str, Any]:
        with self.db.open() as c:
            spent = self._spent(c)
            older = c.execute("SELECT ref FROM api_spend_ledger WHERE month_ym = ? AND state = 'before'", (self.month(),)).fetchone()
            n = c.execute("SELECT COUNT(*) FROM api_spend_ledger WHERE month_ym = ? AND state IN ('done','unknown')", (self.month(),)).fetchone()[0]
        return {"month": self.month(), "since": f"{self.month()}-01", "spent_micros": spent, "spent_usd": round(spent / 1e6, 4), "cap_usd": self.cap / 1e6, "stop_usd": self.stop / 1e6, "ask_usd": self.ask / 1e6, "stopped": spent >= self.stop, "requests": int(n), "older": older["ref"] if older else ""}
