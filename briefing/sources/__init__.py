"""Every source is a function that takes the settings and a Reader and returns what it found. It can read and nothing else."""
import html
import re
import time
from dataclasses import dataclass
from datetime import datetime
from email.utils import parsedate_to_datetime
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urlsplit

Item = Dict[str, Any]


@dataclass(frozen=True)
class Source:
    name: str
    title: str
    minutes: int  # between two readings
    hosts: Callable[[Dict[str, Any]], List[str]]
    fetch: Callable[[Dict[str, Any], Any], List[Item]]
    ready: Callable[[Dict[str, Any]], bool] = lambda cfg: True  # False: not set up, and not an error
    replace: bool = False  # each reading is complete: what is gone from it is over
    private: Any = False  # True: goes only to a model on the owner's own computers; "here": only to one on this computer, whatever the settings say


def host(url: str) -> str:
    return urlsplit(url).hostname or ""


def plain(text: Any, most: int = 1500) -> str:
    """Text without markup or control characters, cut at a word."""
    t = re.sub(r"(?is)<(script|style)\b.*?</\1>|<[^>]+>", " ", str(text or ""))
    t = " ".join(re.sub(r"[\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069]", " ", html.unescape(t)).split())
    return t if len(t) <= most else t[:most].rsplit(" ", 1)[0]


def link(url: Any) -> str:
    """Only ordinary web addresses are ever shown as links."""
    u = str(url or "").strip()
    return u if urlsplit(u).scheme in ("http", "https") and not re.search(r"[\s\"'<>]", u) else ""


def when(text: Any) -> Optional[float]:
    s = str(text or "").strip()
    for read in (lambda: datetime.fromisoformat(s.replace("Z", "+00:00")), lambda: parsedate_to_datetime(s), lambda: datetime.strptime(s, "%m/%d/%Y")):
        try:
            d = read()
            return (d if d.tzinfo else d.astimezone()).timestamp()
        except (ValueError, TypeError, IndexError):
            continue
    return None


def day_of(at: float) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(at))
