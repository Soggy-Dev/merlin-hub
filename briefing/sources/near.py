"""What is around the owner and on their calendar. These notes never leave this computer, not even to a model on another one."""
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from typing import Any, Dict, List
from urllib.parse import quote
from zoneinfo import ZoneInfo

from ..place import STATES
from . import Item, Source, plain
from .outside import feed

GOOGLE = "https://news.google.com/rss"
DAY = 86_400
MEANT = {"CFD": '"computational fluid dynamics"', "VTOL": "VTOL aircraft"}  # letters that mean something else in most papers
STATE_NAMES = {c: n for n, c in STATES.items()}


def edition(cfg: Dict[str, Any]) -> str:
    c = cfg.get("country") or "US"
    return f"hl=en-{c}&gl={c}&ceid={c}:en"


def fresh(rows: List[Item], topic: str = "") -> List[Item]:
    """The last 24 hours only, each story once, and no outlet twice before every outlet had its turn."""
    now, seen, by = time.time(), set(), {}
    for r in sorted(rows, key=lambda r: -(r["at"] or 0)):
        source = r["extra"].get("from") or ""
        title = r["title"].removesuffix(f" - {source}").strip() if source else r["title"]
        key = re.sub(r"\W+", " ", title.lower())[:60]
        if not r["at"] or not now - DAY < r["at"] <= now + 600 or not source or key in seen:
            continue
        seen.add(key)
        by.setdefault(source, []).append({"id": r["id"], "title": title, "text": "", "url": r["url"], "at": r["at"], "extra": {"from": source, "topic": topic, "site": r["extra"].get("site", "")}})
    out = []
    while any(by.values()):
        out += [v.pop(0) for v in by.values() if v]
    for n, r in enumerate(out):
        r["extra"]["rank"] = n
    return out


def near_news(cfg: Dict[str, Any], read) -> List[Item]:
    got = fresh(feed(read.text(f"{GOOGLE}/headlines/section/geo/{quote(cfg['area'])}?{edition(cfg)}")))
    if len(got) < 4 and "," in cfg["area"]:  # a small town: the wider area as well
        got += [r for r in fresh(feed(read.text(f"{GOOGLE}/headlines/section/geo/{quote(STATE_NAMES.get(cfg.get('state') or '', cfg['area'].split(', ')[-1]))}?{edition(cfg)}"))) if r["id"] not in {g["id"] for g in got}]
        for n, r in enumerate(got):
            r["extra"]["rank"] = n
    return got[:30]


def topics(cfg: Dict[str, Any], read) -> List[Item]:
    out, errors = [], []
    with ThreadPoolExecutor(4) as few:
        asked = [(t, few.submit(read.text, f"{GOOGLE}/search?q={quote(MEANT.get(t, t) + ' when:1d')}&{edition(cfg)}")) for t in cfg["topics"][:12]]
    for t, answer in asked:
        try:
            out += fresh(feed(answer.result()), t)[:6]
        except Exception as e:
            errors.append(e)
    if errors and not out:
        raise errors[0]
    return list({r["id"]: r for r in out}.values())


def calendar(cfg: Dict[str, Any], read) -> List[Item]:
    """The next two weeks, repeats worked out, in the time zone the owner is in now. Notes, guests and links of an event are not kept."""
    import icalendar
    import recurring_ical_events
    zone = ZoneInfo(cfg["zone"]) if cfg.get("zone") else datetime.now().astimezone().tzinfo
    book, now = icalendar.Calendar.from_ical(read.bytes(cfg["calendar"]())), datetime.now(zone)
    own = str(book.get("X-WR-TIMEZONE") or "")
    out = []
    for e in recurring_ical_events.of(book).between(now - timedelta(days=1), now + timedelta(days=14)):
        if str(e.get("STATUS", "")).upper() == "CANCELLED":
            continue
        start = e["DTSTART"].dt
        end = e["DTEND"].dt if e.get("DTEND") else start
        whole = not isinstance(start, datetime)
        if whole:
            at, till = (datetime(d.year, d.month, d.day, tzinfo=zone).timestamp() for d in (start, end if isinstance(end, date) else start))
            till = max(till, at + DAY - 1)
        else:
            home = ZoneInfo(own) if own else zone  # a time without a zone means the calendar's own
            at, till = ((d if d.tzinfo else d.replace(tzinfo=home)).timestamp() for d in (start, end))
        if till < now.timestamp():
            continue
        out.append({"id": f"{e.get('UID', '')}/{at:.0f}", "title": plain(e.get("SUMMARY") or "Busy", 200), "text": plain(e.get("LOCATION"), 160), "at": at, "extra": {"until": till, "whole": whole, "where": plain(e.get("LOCATION"), 160)}})
    return sorted(out, key=lambda r: r["at"])


SOURCES = [
    Source("near_news", "News near you", 60, lambda c: ["news.google.com"], near_news, lambda c: bool(c.get("area")), replace=True, private="here"),
    Source("topics", "News on your topics", 60, lambda c: ["news.google.com"], topics, lambda c: bool(c.get("topics")), replace=True, private="here"),
    Source("calendar", "Calendar", 15, lambda c: ["calendar.google.com"], calendar, lambda c: bool(c.get("calendar") and c["calendar"]()), replace=True, private="here"),
]
