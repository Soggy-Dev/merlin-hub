"""Keeps each provider inside its plan: rolling windows, one call at a time, a pause between calls, and a rest after a refusal.

Gemini and Grok say themselves how full they are (meter.py), and that alone counts for them. For Claude and ChatGPT it is worked out from what was sent, against a careful guess."""
import random
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from . import db, meter

LENGTH = {"5HR": timedelta(hours=5), "DAILY": timedelta(days=1), "WEEKLY": timedelta(days=7)}
OPEN, SOFT, HARD, RESTING, PACING, FULL = "open", "soft", "hard", "resting", "pacing", "full"


class Throttle:
    def __init__(self, cfg: Dict[str, Any], base: db.Database, clock=db.now, dice=random.uniform, meters: Optional[meter.Meters] = None):
        self.cfg, self.db, self.clock, self.dice, self.meters = cfg, base, clock, dice, meters

    def _refresh(self, c, provider: str) -> None:
        """Works the windows out again from what was really sent, and from what the provider said about itself."""
        if provider in meter.KINDS:
            return self._note(c, provider)
        now, t = self.clock(), self.cfg["throttle"]
        for kind, limit in self.cfg["windows"].get(provider, {}).items():
            since = db.stamp(now - LENGTH[kind])
            n, tokens, first = c.execute("SELECT COUNT(*), COALESCE(SUM(tokens), 0), MIN(at) FROM usage_events WHERE provider = ? AND at > ?", (provider, since)).fetchone()
            c.execute("INSERT OR IGNORE INTO quota_windows (provider, window_type, window_start) VALUES (?,?,?)", (provider, kind, db.stamp(now)))
            row = c.execute("SELECT * FROM quota_windows WHERE provider = ? AND window_type = ?", (provider, kind)).fetchone()
            pct = 100 * max(tokens / limit["tokens"], n / limit["requests"])
            told = row["told_pct"] if row["told_until"] and db.when(row["told_until"]) > now else None
            pct = told if told is not None else pct
            halted = 1 if pct >= t["hard_window_pct"] else 0 if pct < t["resume_window_pct"] else row["halted"]
            c.execute("UPDATE quota_windows SET window_start = ?, est_tokens = ?, req_count = ?, est_pct = ?, halted = ? WHERE provider = ? AND window_type = ?", (first or db.stamp(now), tokens, n, round(pct, 2), halted, provider, kind))

    def windows(self, provider: str, c) -> List[meter.Window]:
        """How full a plan is that says so itself. Empty: unknown. Only for Grok there is an estimate then, marked as one: his free week is small, and nobody else would stop him."""
        if r := self.meters.last(provider) if self.meters else None:
            return list(r.windows)
        if provider != "grok_cli":
            return []
        tokens = c.execute("SELECT COALESCE(SUM(tokens), 0) FROM usage_events WHERE provider = ? AND at > ?", (provider, db.stamp(self.clock() - LENGTH["WEEKLY"]))).fetchone()[0]
        return [meter.Window("WEEKLY", round(100 * tokens / self.cfg["windows"][provider]["WEEKLY"]["tokens"], 1), None, True)]

    def _note(self, c, provider: str) -> None:
        """Writes that down for `merlin status`. What was asked in a test isn't among the counts; what it really used is in the provider's own percentage."""
        now, kinds, known = self.clock(), meter.KINDS[provider], {w.kind: w for w in self.windows(provider, c)}
        c.execute(f"DELETE FROM quota_windows WHERE provider = ? AND window_type NOT IN ({','.join('?' * len(kinds))})", (provider, *kinds))  # from when these were guessed
        for kind in kinds:
            n, tokens, first = c.execute("SELECT COUNT(*), COALESCE(SUM(tokens), 0), MIN(at) FROM usage_events WHERE provider = ? AND at > ? AND test = 0", (provider, db.stamp(now - LENGTH[kind]))).fetchone()
            w = known.get(kind)
            c.execute("INSERT OR IGNORE INTO quota_windows (provider, window_type, window_start) VALUES (?,?,?)", (provider, kind, db.stamp(now)))
            c.execute("UPDATE quota_windows SET window_start = ?, est_tokens = ?, req_count = ?, est_pct = ?, halted = ?, told_pct = ?, told_until = ? WHERE provider = ? AND window_type = ?",
                      (first or db.stamp(now), tokens, n, w.used if w else 0, int(bool(w) and self._over(provider, w)), w.used if w and not w.guess else None, db.stamp(w.resets) if w and w.resets else None, provider, kind))

    def _over(self, provider: str, w: meter.Window) -> bool:
        own = self.cfg["plan_meter"]
        return w.left < own["gemini_least_left_pct"] if provider == "gemini_cli" else w.used >= own["grok_most_used_pct"]

    def full(self, provider: str, c=None) -> Optional[meter.Window]:
        """The window that stops Gemini or Grok now, the one that lasts longest if there are two. None when there is room, or when nobody knows."""
        if c is None:
            with self.db.open() as c:
                return self.full(provider, c)
        return max((w for w in self.windows(provider, c) if self._over(provider, w)), key=lambda w: (w.resets or self.clock(), w.used), default=None)

    def _room_again(self, c, provider: str) -> datetime:
        """When a plan that is only guessed at is below the line again if nothing more is asked."""
        now, t, at = self.clock(), self.cfg["throttle"], self.clock()
        for r in c.execute("SELECT * FROM quota_windows WHERE provider = ? AND halted = 1", (provider,)).fetchall():
            if r["told_until"] and db.when(r["told_until"]) > now:
                at = max(at, db.when(r["told_until"]))
                continue
            limit, kind = self.cfg["windows"][provider][r["window_type"]], r["window_type"]
            n, tokens = r["req_count"], r["est_tokens"]
            for e in c.execute("SELECT at, tokens FROM usage_events WHERE provider = ? AND at > ? ORDER BY at", (provider, db.stamp(now - LENGTH[kind]))):
                if 100 * max(tokens / limit["tokens"], n / limit["requests"]) < t["resume_window_pct"]:
                    break
                n, tokens, at = n - 1, tokens - e["tokens"], max(at, db.when(e["at"]) + LENGTH[kind])
        return max(at, now + timedelta(minutes=1))

    def look(self, provider: str, c=None) -> tuple[str, Optional[datetime]]:
        """(state, when to look again). open: go. soft: only what is critical. The others: nothing now."""
        if c is None:
            with self.db.change() as c:
                return self.look(provider, c)
        now, t = self.clock(), self.cfg["throttle"]
        self._refresh(c, provider)
        rows = c.execute("SELECT * FROM quota_windows WHERE provider = ?", (provider,)).fetchall()
        rest = max((db.when(r["cooldown_until"]) for r in rows if r["cooldown_until"]), default=None)
        if rest and rest > now:
            return RESTING, rest
        own = provider in meter.KINDS
        if own and (w := self.full(provider, c)):
            return HARD, w.resets
        if not own and any(r["halted"] for r in rows):
            return HARD, self._room_again(c, provider)
        clouds = list(self.cfg["executors"])
        busy = [r["executed_by"] for r in c.execute("SELECT executed_by FROM tasks WHERE status = 'RUNNING' AND lease_until > ?", (db.stamp(now),)) if r["executed_by"] in clouds]
        if busy.count(provider) >= t["max_concurrent_per_provider"] or len(busy) >= t["max_concurrent_cloud"]:
            return FULL, now + timedelta(seconds=5)
        last = c.execute("SELECT MAX(at) FROM usage_events WHERE provider = ?", (provider,)).fetchone()[0]
        if last and db.when(last) + timedelta(seconds=t["spacing_sec_range"][0]) > now:
            return PACING, max(db.when(last) + timedelta(seconds=self.dice(*t["spacing_sec_range"])), now + timedelta(seconds=1))
        return (SOFT if not own and any(r["est_pct"] >= t["soft_window_pct"] for r in rows) else OPEN), None

    def filling(self, provider: str) -> bool:
        """Past the soft limit. `look` says "pacing" first when somebody has only just asked. A plan that says itself how full it is has none."""
        if provider in meter.KINDS:
            return False
        with self.db.change() as c:
            self._refresh(c, provider)
            return any(r["est_pct"] >= self.cfg["throttle"]["soft_window_pct"] for r in c.execute("SELECT est_pct FROM quota_windows WHERE provider = ?", (provider,)))

    def after_one_more(self, provider: str) -> float:
        """How full its five hours would be, in percent, after one more question as large as the largest of the last days."""
        with self.db.change() as c:
            self._refresh(c, provider)
            most = c.execute("SELECT COALESCE(MAX(tokens), 0) FROM usage_events WHERE provider = ?", (provider,)).fetchone()[0]
            now = c.execute("SELECT est_pct FROM quota_windows WHERE provider = ? AND window_type = '5HR'", (provider,)).fetchone()["est_pct"]
        return now + 100 * most / self.cfg["windows"][provider]["5HR"]["tokens"]

    def spent(self, provider: str, tokens: int, cached: int = 0, test: bool = False) -> None:
        """A call without an answer uses the plan as well."""
        with self.db.change() as c:
            c.execute("INSERT INTO usage_events (provider, at, tokens, cached, test) VALUES (?,?,?,?,?)", (provider, db.stamp(self.clock()), tokens, cached, int(test)))
            self._refresh(c, provider)

    def today(self, provider: str) -> Dict[str, int]:
        """How often the owner had it run since midnight here, and the tokens: new ones, and those it had read before. Tests aren't among them."""
        midnight = self.clock().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
        with self.db.open() as c:
            n, tokens, cached = c.execute("SELECT COUNT(*), COALESCE(SUM(tokens), 0), COALESCE(SUM(cached), 0) FROM usage_events WHERE provider = ? AND at >= ? AND test = 0", (provider, db.stamp(midnight))).fetchone()
        return {"runs": n, "new": tokens - cached, "cached": cached}

    def used(self, provider: str, tokens: int, told: Optional[Dict[str, tuple[float, datetime]]] = None, cached: int = 0, test: bool = False) -> None:
        """A call that was answered. `told`: how full the provider says its windows are, and until when that holds."""
        with self.db.change() as c:
            c.execute("INSERT INTO usage_events (provider, at, tokens, cached, test) VALUES (?,?,?,?,?)", (provider, db.stamp(self.clock()), tokens, cached, int(test)))
            c.execute("DELETE FROM usage_events WHERE at < ?", (db.stamp(self.clock() - timedelta(days=8)),))
            self._refresh(c, provider)
            c.execute("UPDATE quota_windows SET consec_429 = 0, cooldown_until = NULL WHERE provider = ?", (provider,))
            for kind, (pct, until) in (told or {}).items():
                c.execute("UPDATE quota_windows SET told_pct = ?, told_until = ? WHERE provider = ? AND window_type = ?", (pct, db.stamp(until), provider, kind))
            self._refresh(c, provider)

    def refused(self, provider: str, until: Optional[datetime] = None) -> datetime:
        """A 429, or a plan that says it is used up. Once: a short rest. Twice in a row: the breaker opens for 15 minutes. Longer when the provider names a time itself."""
        t = self.cfg["throttle"]
        with self.db.change() as c:
            self._refresh(c, provider)
            c.execute("INSERT INTO usage_events (provider, at) VALUES (?,?)", (provider, db.stamp(self.clock())))
            n = (c.execute("SELECT MAX(consec_429) FROM quota_windows WHERE provider = ?", (provider,)).fetchone()[0] or 0) + 1
            seconds = t["backoff_429_sec"][min(n, len(t["backoff_429_sec"])) - 1]
            if n >= t["circuit_breaker_429_threshold"]:
                seconds = max(seconds, t["circuit_breaker_cooldown_sec"])
            rest = max(self.clock() + timedelta(seconds=seconds), until or self.clock())
            c.execute("UPDATE quota_windows SET consec_429 = ?, cooldown_until = ?, failed_count = failed_count + 1 WHERE provider = ?", (n, db.stamp(rest), provider))
            db.write_event(c, "BREAKER_OPEN" if n >= t["circuit_breaker_429_threshold"] else "BACKOFF_429", None, {"provider": provider, "in_a_row": n, "until": db.stamp(rest)})
        return rest

    def overview(self) -> list[Dict[str, Any]]:
        with self.db.change() as c:
            for p in {*self.cfg["windows"], *meter.KINDS}:
                self._refresh(c, p)
            return [dict(r) for r in c.execute("SELECT * FROM quota_windows WHERE window_type != 'DAILY' OR provider NOT LIKE 'gemini:%' ORDER BY provider, window_type")]


class DailyCounts:
    """How many requests each Gemini model got per Google day, for the hub's caps. Kept in quota_windows as provider "gemini:<model>"."""

    def __init__(self, cfg: Dict[str, Any], base: db.Database):
        self.cfg, self.db = cfg, base

    def _row(self, c, day: str, model: str):
        name = f"gemini:{model}"
        c.execute("INSERT OR IGNORE INTO quota_windows (provider, window_type, window_start) VALUES (?, 'DAILY', ?)", (name, day))
        c.execute("UPDATE quota_windows SET window_start = ?, req_count = 0, failed_count = 0 WHERE provider = ? AND window_type = 'DAILY' AND window_start < ?", (day, name, day))
        return c.execute("SELECT req_count, failed_count, window_start FROM quota_windows WHERE provider = ? AND window_type = 'DAILY'", (name,)).fetchone()

    @staticmethod
    def _free(c, day: str) -> Dict[str, int]:
        """Today's requests on the free key per model. "paid:..." went out on the other key, and "general" or "expert" count a feature whose requests are counted under their model already."""
        return {r["provider"][7:]: r["req_count"] for r in c.execute("SELECT provider, req_count FROM quota_windows WHERE provider LIKE 'gemini:gem%' AND window_type = 'DAILY' AND window_start = ?", (day,))}

    def take(self, day: str, model: str, cap: Optional[int], at_least: int = 0, spoken: bool = False) -> bool:
        """Counts one request before it is sent. False, and nothing counted, once the cap is reached, or once the free key has only left what is kept for spoken questions and this is none.
        `at_least`: what the hub's older table already counted today."""
        with self.db.change() as c:
            had = max(self._row(c, day, model)["req_count"], at_least)
            if cap is not None and had >= cap:
                return False
            if model.startswith("gem"):
                key = self.cfg["free_key"]
                if sum({**self._free(c, day), model: had}.values()) >= key["per_day"] - (0 if spoken else key["kept_for_spoken"]):
                    return False
            c.execute("UPDATE quota_windows SET req_count = ? WHERE provider = ? AND window_type = 'DAILY'", (had + 1, f"gemini:{model}"))
            return True

    def failed(self, day: str, model: str) -> None:
        with self.db.change() as c:
            self._row(c, day, model)
            c.execute("UPDATE quota_windows SET failed_count = failed_count + 1 WHERE provider = ? AND window_type = 'DAILY'", (f"gemini:{model}",))

    def key(self, day: str) -> Dict[str, Any]:
        """The free key today: how much is used and left, and how much of that an audit may still take."""
        own = self.cfg["free_key"]
        with self.db.open() as c:
            models = self._free(c, day)
        used = sum(models.values())
        left = max(0, own["per_day"] - used)
        return {"used": used, "left": left, "per_day": own["per_day"], "kept_for_spoken": own["kept_for_spoken"], "left_for_audits": max(0, left - own["kept_for_spoken"]), "spoken": sum(n for m, n in models.items() if m in self.cfg["quick"]["models"]), "models": models}

    def on(self, day: str) -> Dict[str, list[int]]:
        with self.db.open() as c:
            return {r["provider"][7:]: [r["req_count"], r["failed_count"]] for r in c.execute("SELECT * FROM quota_windows WHERE provider LIKE 'gemini:%' AND window_type = 'DAILY' AND window_start = ?", (day,))}
