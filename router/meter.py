"""How full Gemini's and Grok's plans really are, from their own programs: `agy usage --json` and `grok usage`.

Neither asks a model anything, so looking uses nothing of a plan. What can't be read is unknown, and never a guess: Gemini is then asked all the same, and for Grok the
throttle makes an estimate and calls it one. The output may hold an account's name, so nothing of it is kept or logged but percentages and times.
"""
import json
import re
import tempfile
import threading
from concurrent.futures import Future, TimeoutError as TooLong
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, Optional, Tuple

from . import config, db
from .executors import base

FIVE, WEEK = "5HR", "WEEKLY"
KINDS = {"gemini_cli": (FIVE, WEEK), "grok_cli": (WEEK,)}  # the plans that say it themselves, and the windows they have
MONTHS = {m: n for n, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
PATIENCE = 20  # seconds the program itself gets
AGAIN = timedelta(seconds=60)  # so long nobody tries again after it couldn't be read
OLD = timedelta(hours=3)  # with much left, a reading this old is good enough to go on while a new one is fetched


@dataclass(frozen=True)
class Window:
    kind: str
    used: float  # percent
    resets: Optional[datetime] = None
    guess: bool = False  # worked out here, not said by the provider

    @property
    def left(self) -> float:
        return max(0.0, 100 - self.used)


@dataclass(frozen=True)
class Reading:
    windows: Tuple[Window, ...]
    at: datetime

    @property
    def used(self) -> float:
        return max(w.used for w in self.windows)


def google(out: str, now: datetime) -> Tuple[Window, ...]:
    """`agy usage --json`. The groups of other models than Gemini don't matter here."""
    said = json.loads(out)
    lines = {x[1].strip().lower(): x[2] for row in str(said.get("response") or "").splitlines() if len(x := row.split("\t")) > 2}
    found = {}
    for group in said["command"]["data"]["groups"]:
        if "gemini" not in f"{group.get('name')} {group.get('description')}".lower():
            continue
        for b in group["buckets"]:
            kind = {"5h": FIVE, "weekly": WEEK}.get(b.get("window"))
            if not kind:
                continue
            left = b.get("remaining_fraction")
            if left is None:  # a nought may be left out of such a list, but never out of the text beside it
                left = float(lines[str(b["name"]).strip().lower()].strip().rstrip("%")) / 100
            if isinstance(left, bool) or not 0 <= left <= 1:
                raise ValueError("no percentage")
            found[kind] = Window(kind, round(100 * (1 - left), 1), datetime.fromisoformat(b["reset_time"].replace("Z", "+00:00")))
    return tuple(found[k] for k in KINDS["gemini_cli"])  # both, or it counts as unread


def grok(out: str, now: datetime) -> Tuple[Window, ...]:
    """`grok usage`: "Weekly limit: 52%" is what is used, "Next reset: December 28, 19:57" is this computer's time, without a year."""
    used = float(re.search(r"^Weekly limit:\s*(\d+(?:\.\d+)?)\s*%", out, re.M)[1])
    m = re.search(r"^Next reset:\s*([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2}),\s*(\d{1,2}):(\d\d)", out, re.M)
    here = now.astimezone()
    at = datetime(here.year, MONTHS[m[1].lower()], int(m[2]), int(m[3]), int(m[4])) if m else None
    if at and at.astimezone() < now - timedelta(days=1):
        at = at.replace(year=at.year + 1)
    return (Window(WEEK, used, at.astimezone() if at else None),)


READ = {"gemini_cli": google, "grok_cli": grok}


class Meters:
    """The last reading of each plan. One program at a time per plan, in an empty folder, and nobody waits longer than they said."""

    def __init__(self, cfg: Dict[str, Any], start: base.Spawn = base.spawn, clock: Callable[[], datetime] = db.now):
        self.cfg, self.start, self.clock, self.lock = cfg, start, clock, threading.Lock()
        self.read: Dict[str, Reading] = {}
        self.failed: Dict[str, datetime] = {}
        self.jobs: Dict[str, Future] = {}

    def last(self, name: str) -> Optional[Reading]:
        """What it said last, as long as none of its windows has begun anew since. None: unknown."""
        r = self.read.get(name)
        return r if r and self.clock() - r.at < 2 * OLD and all(w.resets is None or w.resets > self.clock() for w in r.windows) else None

    def _ask(self, name: str) -> Optional[Reading]:
        own = self.cfg["executors"][name]
        try:
            with tempfile.TemporaryDirectory(prefix="merlin-", ignore_cleanup_errors=True) as folder:
                done = self.start([config.program(own["program"]), *own["usage_args"]], b"", PATIENCE, folder, own.get("env"))
            if done.returncode:
                raise ValueError(f"it ended with code {done.returncode}")
            got = Reading(READ[name](done.stdout.decode("utf-8", errors="replace"), self.clock()), self.clock())
        except Exception as exc:  # signed out, another version, no network: unknown, whatever the reason
            print(f"[meter] {name}: its usage can't be read ({type(exc).__name__})", flush=True)
            got = None
        with self.lock:
            self.read.pop(name, None)  # an old number beside a program that can't say it any more would only look exact
            self.failed.pop(name, None)
            if got:
                self.read[name] = got
            else:
                self.failed[name] = self.clock()
        return got

    def fetch(self, name: str) -> Future:
        """Has it read again, beside whatever else goes on."""
        with self.lock:
            job = self.jobs.get(name)
            if job and not job.done():
                return job
            job = self.jobs[name] = Future()

        def run() -> None:
            job.set_result(self._ask(name))
        threading.Thread(target=run, daemon=True).start()
        return job

    def look(self, name: str, within: float = -1, wait: float = PATIENCE + 2) -> Optional[Reading]:
        """A reading of the last `within` seconds, a new one otherwise. None when it can't be read, or not in time."""
        r, bad = self.last(name), self.failed.get(name)
        if r and (self.clock() - r.at).total_seconds() < (self.cfg["plan_meter"]["fresh_sec"] if within < 0 else within):
            return r
        if within and bad and self.clock() - bad < AGAIN:
            return None
        try:
            return self.fetch(name).result(wait)
        except TooLong:
            return None

    def before(self, name: str, wait: float) -> None:
        """Before a question is sent. The program takes about three seconds, so with more than half of Gemini's plan left the question doesn't wait for it."""
        if name not in KINDS:
            return
        r = self.last(name)
        if name == "gemini_cli" and r and r.used < 50 and self.clock() - r.at < OLD:
            if (self.clock() - r.at).total_seconds() >= self.cfg["plan_meter"]["fresh_sec"]:
                self.fetch(name)
            return
        self.look(name, wait=wait)
