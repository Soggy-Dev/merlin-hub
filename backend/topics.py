"""What entries can be about: read from topics.json, the one list shared by the backend, both pages and the local tools.

The last topic is where everything goes that fits none of the others. `older_names` are names that agents may still send.
They are accepted, but only as a hint: they come from a time when there were two topics and everything had to be one of them.
"""
import json
import os
import re
from typing import Any, Dict, List, Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
TOPICS_FILE = os.getenv("MERLIN_TOPICS_FILE") or next(
    (p for p in (os.path.join(_HERE, "topics.json"), os.path.join(_HERE, "..", "frontend", "public", "topics.json")) if os.path.isfile(p)),
    os.path.join(_HERE, "topics.json"),
)
_ID = re.compile(r"^[A-Z][A-Z0-9_]{0,31}$")


def load(path: str = TOPICS_FILE) -> tuple:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        rows = {t["id"]: t for t in data["topics"]}
        older = dict(data.get("older_names", {}))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise RuntimeError(f"topics.json could not be read: {type(exc).__name__}: {exc}")
    problem = (
        "it lists no topics" if not rows
        else "a topic is listed twice" if len(rows) != len(data["topics"])
        else "every id must be capitals, digits and _" if not all(_ID.match(t) and t != "ALL" for t in rows)
        else "every topic needs a name and what it covers" if not all(str(t.get("name", "")).strip() and str(t.get("covers", "")).strip() for t in rows.values())
        else "older_names must point from names no longer used to topics" if any(new not in rows or old in rows for old, new in older.items())
        else ""
    )
    if problem:
        raise RuntimeError(f"topics.json: {problem}")
    return rows, older


TOPICS, OLDER = load()
IDS = tuple(TOPICS)
DEFAULT = IDS[-1]


def exact(name: Optional[str]) -> Optional[str]:
    """The topic, if this is the name of one today."""
    name = (name or "").strip().upper()
    return name if name in TOPICS else None


def resolve(name: Optional[str]) -> Optional[str]:
    """The topic for a name of today or an older one."""
    return exact(name) or OLDER.get((name or "").strip().upper())


def by_words(title: str, summary: str, files: List[str]) -> str:
    """The stand-in for the local model: the topic whose words occur most; the title counts three times."""
    def score(topic: Dict[str, Any]) -> int:
        found = [re.compile(rf"(?<![a-z0-9]){re.escape(w.lower())}(?![a-z0-9])") for w in topic.get("words", [])]
        return sum(3 * bool(p.search(title.lower())) + bool(p.search(f"{summary} {' '.join(files)}".lower())) for p in found)

    best = max(TOPICS.values(), key=score)
    return best["id"] if score(best) else DEFAULT


def described() -> str:
    return "\n".join(f"- {t['id']}: {t['covers']}" for t in TOPICS.values())
