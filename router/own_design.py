"""Does a question for live research, or a general one to Merlin, give away something of the owner's own? Asked before Grok, which keeps what it is sent, and before Gemini.

"Best motors for a 25 kg VTOL" is a general question and may go. The same question with the name of one of the owner's designs, a sentence out of an entry, or an exact figure
from one, may not. It is compared with every entry about engineering, code or money, the archive and the trash too. If that can't be done, nothing is sent.
Keys, money and code are the job of dlp_gate.py, which reads the question as well.
"""
import json
import re
import urllib.request
from typing import Any, Callable, Iterable, List, Set, Tuple

from . import config

HUB = "http://127.0.0.1:8000/api/submissions"
LONGEST = 600  # letters: a question, not a document
MOST = 500  # what the hub gives in one list
SAME = 6  # words in a row that are also in an entry
WHERE = re.compile(r"\b[\w.+-]+@[\w-]+\.\w+|\b[A-Za-z]:[\\/]\w|(?:^|\s)~?/[\w.-]+/|\b(?:localhost|127\.0\.0\.1|192\.168\.)")
UNITS = {"mm": "mm", "millimeters": "mm", "millimetres": "mm", "cm": "cm", "m": "m", "meters": "m", "metres": "m", "in": "in", "inch": "in", "inches": "in", "ft": "ft", "feet": "ft", "g": "g", "grams": "g",
         "kg": "kg", "kilos": "kg", "kilograms": "kg", "lb": "lb", "lbs": "lb", "pounds": "lb", "n": "n", "kn": "kn", "m/s": "m/s", "km/h": "km/h", "mph": "mph", "kt": "kt", "knots": "kt", "km": "km", "mi": "mi", "miles": "mi", "l": "l"}
FIGURE = re.compile(rf"(?<![\w.])(\d[\d,]*(?:\.\d+)?)[\s-]?({'|'.join(sorted(map(re.escape, UNITS), key=len, reverse=True))})(?![\w/])", re.I)
VERSION = re.compile(r"\b[VR]\d{2,}[A-Za-z]?\b")  # how the owner names designs, e.g. V123
Figure = Tuple[float, str]


def _words(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _runs(text: str) -> Set[str]:
    w = _words(text)
    return {" ".join(w[i:i + SAME]) for i in range(len(w) - SAME + 1)}


def _figures(text: str) -> Set[Figure]:
    return {(float(n.replace(",", "")), UNITS[u.lower()]) for n, u in FIGURE.findall(text)}


def _exact(f: Figure) -> bool:
    """25 kg could be anybody's. 13.37 kg is somebody's."""
    return len(f"{f[0]:g}".replace(".", "").strip("0")) >= 3


def _strings(x: Any) -> Iterable[str]:
    if isinstance(x, str):
        yield x
    elif isinstance(x, (list, dict)):
        for y in x.values() if isinstance(x, dict) else x:
            yield from _strings(y)


def entries() -> List[Any]:
    """Every entry in the hub, with the archive and the trash. Raises when they can't all be read."""
    out: List[Any] = []
    for which in ("", "&archived=true", "&trashed=true"):
        with urllib.request.urlopen(f"{HUB}?limit={MOST}{which}", timeout=20) as r:
            rows = json.loads(r.read())
        if not isinstance(rows, list) or len(rows) >= MOST:
            raise ValueError("not every entry could be read")
        out += rows
    if not out:
        raise ValueError("the hub gave no entries")
    return out


def _own(e: Any) -> bool:
    """Everything but what is surely about something else. What Grok sent itself is known to it."""
    return e.get("source_agent") != "GROK" and (e.get("domain") in ("ENGINEERING", "SOFTWARE") or e.get("audit_route") in ("drone", "private") or bool(e.get("export_state")))


def why_not(question: str, read: Callable[[], List[Any]] = entries, least: int = 3, most: int = LONGEST) -> str:
    """Why this question may not leave, in plain words, or "" when it may. Never says what matched where. `least`: words it must have. `most`: letters it may have."""
    if len(_words(question)) < least or len(question) > most:
        return f"Ask one short question, between {least} words and {most} letters"
    if WHERE.search(question):
        return "It holds an address or the path of a file, so it stays here"
    if any(re.search(rf"(?<!\w){re.escape(w.strip())}(?!\w)", question, re.I) for w in config.secret("MERLIN_DRONE_WORDS").split(",") if w.strip()):
        return "It names one of your own projects, so it stays here. Ask it without the name"
    try:
        own = [e for e in read() if _own(e)]
        texts = [list(_strings(e)) for e in own]
        kept = {(float(m["value"]), UNITS[str(m.get("unit") or "").lower()]) for e in own for m in e.get("metrics") or [] if isinstance(m.get("value"), (int, float)) and str(m.get("unit") or "").lower() in UNITS}
    except Exception as exc:  # whatever it was: unchecked, it stays here
        return f"It could not be compared with your own designs, so it stays here ({type(exc).__name__})"
    asked, plain, figures = _runs(question), f" {' '.join(_words(question))} ", _figures(question)
    versions = {v.upper() for v in VERSION.findall(question)}
    known: Set[Figure] = set(kept)
    for e, strings in zip(own, texts):
        for title in (str(e.get(k) or "") for k in ("title", "short_title")):
            if len(t := _words(title)) > 2 and f" {' '.join(t)} " in plain:
                return "It names one of your own entries, so it stays here"
        for s in strings:
            if asked & _runs(s):
                return "It repeats words of one of your own entries, so it stays here"
            if versions & {v.upper() for v in VERSION.findall(s)}:
                return "It names one of your own designs, so it stays here. Ask it without the name"
            known |= _figures(s)
    same = figures & known
    if any(map(_exact, same)) or len(same) > 1:
        return "It holds figures of your own design, so it stays here. Ask it with round numbers"
    return ""
