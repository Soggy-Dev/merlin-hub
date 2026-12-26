"""A spoken general question on the free Gemini key: a fast model, hardly any thinking, and the answer word by word, so that he can begin with the first sentence.

It gets a finished prompt and no say in whether it may be sent: router/ask.py checks that first. The paid key is never used here, not even when both slots of .env hold the same one.
"""
import http.client
import json
import queue
import re
import threading
import time
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple
from urllib.parse import urlsplit

from . import config, db, throttle

SILENCE = 6  # seconds between two pieces of an answer that has begun


class Nothing(Exception):
    """No answer, and why, in plain words."""


class Refused(Exception):
    """Google said no: too much for now, or something else."""

    def __init__(self, code: int, said: str):
        super().__init__(f"HTTP {code}")
        self.code, self.daily = code, bool(re.search(r"per ?day", said, re.I))
        wait = re.search(r'retryDelay"?\W+(\d+)', said)
        self.wait = int(wait[1]) if wait else 60


def open_line(url: str, seconds: float) -> http.client.HTTPSConnection:
    """A line to Google with nothing said on it yet."""
    line = http.client.HTTPSConnection(urlsplit(url).netloc, timeout=seconds)
    line.connect()
    return line


def google(url: str, key: str, body: Dict[str, Any], line: Optional[http.client.HTTPSConnection], stop: threading.Event) -> Iterator[str]:
    """The answer in pieces, as they come."""
    line = line or open_line(url, SILENCE)
    try:
        at = urlsplit(url)
        line.request("POST", f"{at.path}?{at.query}", json.dumps(body), {"x-goog-api-key": key, "Content-Type": "application/json"})
        r = line.getresponse()
        if r.status != 200:
            raise Refused(r.status, r.read(20_000).decode("utf-8", errors="replace"))
        for row in r:
            if stop.is_set():
                return
            if row.startswith(b"data:"):
                for c in json.loads(row[5:]).get("candidates") or []:
                    if text := "".join(p.get("text", "") for p in (c.get("content") or {}).get("parts") or [] if not p.get("thought")):
                        yield text
    finally:
        line.close()


class Free:
    def __init__(self, cfg: Dict[str, Any], base: db.Database, clock: Callable[[], datetime] = db.now, ask: Callable[..., Iterator[str]] = google, connect: Callable[..., Any] = open_line):
        self.cfg, self.own, self.clock, self.ask, self.connect = cfg, cfg["quick"], clock, ask, connect
        self.counts = throttle.DailyCounts(cfg, base)
        self.rests: Dict[str, datetime] = {}  # until when a model that was refused is left alone
        self.spent: Dict[str, str] = {}  # the day on which Google itself said that a model's day is used up

    def day(self) -> str:
        return f"{db.google_time(self.clock()):%Y-%m-%d}"

    def key(self) -> str:
        m = self.cfg["metered_api"]
        free = config.secret(m["free_key_env"])
        if not free or free == config.secret(m["key_env"]):
            raise Nothing("there is no free Gemini key" if not free else "the free key in .env is the same as the paid one")
        return free

    def used_pct(self) -> float:
        """How much of today is gone: of the requests to the model that is used most, or of the whole key."""
        now = self.counts.key(self.day())
        return 100 * max(now["used"] / now["per_day"], *(now["models"].get(m, 0) / self.own["per_day"] for m in self.own["models"]))

    def used_up(self) -> bool:
        """Whether no spoken question can be answered on this key any more today."""
        now = self.counts.key(self.day())
        return not now["left"] or all(now["models"].get(m, 0) >= self.own["per_day"] or self.spent.get(m) == self.day() for m in self.own["models"])

    def limit(self) -> Optional[Dict[str, Any]]:
        """Whose limit it is once the day is used up: Google's, when it said so itself for every model, or the hub's own careful one. None while there is something left."""
        if not self.used_up():
            return None
        midnight = db.google_time(self.clock()).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        return {"what": "google" if all(self.spent.get(m) == self.day() for m in self.own["models"]) else "hub", "of": "the free Gemini key", "until": db.stamp(midnight)}

    def warm(self) -> Any:
        """The line, while the question is still being checked. None if there is none; then it is tried again with the question."""
        try:
            return self.connect(self.own["url"].format(model=self.own["models"][0]), SILENCE)
        except (OSError, http.client.HTTPException):
            return None

    def stream(self, prompt: str, long: bool, line: Any = None, deeper: bool = False) -> Iterator[Tuple[str, str]]:
        """`deeper`: with more thought, and so with more patience. (model, piece of its answer). Raises Nothing when none begins in time. The second model is asked when the first is silent or refused; the first to begin is heard and the other let go."""
        key, came, stop = self.key(), queue.Queue(), {m: threading.Event() for m in self.own["models"]}
        how = self.cfg["deeper"] if deeper else self.own
        body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": {"thinkingConfig": {"thinkingLevel": how["thinking"]}, "maxOutputTokens": 3000 if deeper else 900 if long else 400}}  # its thoughts count too
        todo: List[str] = [m for m in self.own["models"] if self.rests.get(m, self.clock()) <= self.clock()]
        asked: List[str] = []
        why = "the free key is resting after a refusal" if not todo else "the free key's requests for today are used up"

        def run(model: str, line: Any) -> None:
            try:
                for piece in self.ask(self.own["url"].format(model=model), key, body, line, stop[model]):
                    came.put((model, piece, None))
                came.put((model, "", None))
            except Exception as exc:  # it is judged by whoever listens
                came.put((model, "", exc))

        def next_one() -> bool:
            nonlocal line
            while todo:
                model = todo.pop(0)
                if self.counts.take(self.day(), model, self.own["per_day"], spoken=True):  # counted before it is sent
                    threading.Thread(target=run, args=(model, line), daemon=True).start()
                    asked.append(model)
                    line = None
                    return True
            return False

        try:
            began, talks, silent = time.monotonic(), "", set()
            if not next_one():
                raise Nothing(why)
            while True:
                left = began + how["first_word_sec"] - time.monotonic()
                wait = SILENCE if talks else min(left, max(0.01, began + how["second_after_sec"] - time.monotonic())) if todo else left
                try:
                    model, piece, wrong = came.get(timeout=max(0.01, wait))
                except queue.Empty:
                    if talks:
                        raise Nothing("the answer broke off") from None
                    if time.monotonic() - began >= how["first_word_sec"]:
                        raise Nothing("Google's fast models didn't answer in time") from None
                    next_one()
                    continue
                if talks and model != talks:
                    continue
                if piece:
                    if not talks:
                        talks = model
                        for m in asked:
                            if m != model:
                                stop[m].set()
                    yield model, piece
                    continue
                if wrong is None and talks:
                    return
                if isinstance(wrong, Refused):
                    self.counts.failed(self.day(), model)
                    if wrong.code == 429:
                        if wrong.daily:
                            self.spent[model] = self.day()
                        self.rests[model] = self.clock() + timedelta(seconds=6 * 3600 if wrong.daily else wrong.wait)
                why = f"the free key gave no answer ({wrong if isinstance(wrong, Refused) else type(wrong).__name__ if wrong else 'it was empty'})"
                if talks:
                    raise Nothing("the answer broke off")
                silent.add(model)
                if not next_one() and silent >= set(asked):
                    raise Nothing(why)
        finally:
            for s in stop.values():
                s.set()
            if hasattr(line, "close"):
                line.close()
