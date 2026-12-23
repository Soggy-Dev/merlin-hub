"""Gemma's part in the money pages: two or three sentences over figures that are already worked out. It has to run on this very computer, and a text with a number that wasn't given to it is dropped."""
import hashlib
import json
import time
from datetime import date, timedelta
from urllib.parse import urlsplit

from . import brain as brains
from . import sums
from .write import clean

SYSTEM = ("You are Merlin, a close friend of the owner: relaxed, direct, everyday words, never 'Sir'. Sum up the notes on the owner's money in two or three short sentences of plain text. Stay calm about fees and debt, no jokes. "
          "Copy every amount exactly as it is written. Never add, subtract, compare or estimate, and never give advice. If nothing stands out, say so in one sentence.")


here = brains.here  # only a model whose address is this computer itself


def _mark(given) -> str:
    """The same figures in the same manner of speaking."""
    return hashlib.sha256(json.dumps([SYSTEM, given]).encode()).hexdigest()


def word(shelf, brain, kind: str, day: date, moves=None) -> str:
    r = sums.report(shelf, kind, day, moves=moves)
    given = sums.facts(r)
    mark = _mark(given)
    old = shelf.one("SELECT * FROM wordings WHERE kind=? AND start=?", kind, r["start"])
    if old and old["facts"] == mark:
        return old["text"]
    if not r["moves"] or not here(brain):
        return ""
    said = clean(brain.ask(SYSTEM, brains.notes("\n".join(given)), most=160))
    good = said if said and sums.only_known(said, given) else ""
    with shelf.open() as db:
        db.execute("INSERT OR REPLACE INTO wordings VALUES (?,?,?,?,?)", (kind, r["start"], mark, good, time.time()))
    return good


def kept(shelf, kind: str, r) -> str:
    """The sentences for this report, if they were written about these very figures."""
    old = shelf.one("SELECT * FROM wordings WHERE kind=? AND start=?", kind, r["start"])
    return old["text"] if old and old["facts"] == _mark(sums.facts(r)) else ""


def all_due(shelf, brain) -> None:
    """After the daily reading: yesterday, last week and last month, each once."""
    today, moves = date.today(), sums.sorted_moves(shelf)
    for kind, day in (("day", today - timedelta(days=1)), ("week", today - timedelta(days=today.weekday() + 1)), ("month", today.replace(day=1) - timedelta(days=1)), ("month", today)):
        word(shelf, brain, kind, day, moves)
