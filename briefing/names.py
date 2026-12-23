"""The names the owner uses: tickers, companies, accounts, projects and appointments. They help the speech model, and close mistakes are set right with them. They never leave this computer.
An ordinary English word is never changed. If ordinary words only sound like a name, the owner is asked."""
import difflib
import re
from typing import Any, Callable, Dict, Iterable, List, Tuple

try:
    from wordfreq import zipf_frequency
except ImportError:  # without the list of ordinary words nothing is changed at all
    zipf_frequency = None

COMMON = 2.5  # from here on (a word in three million) a word counts as ordinary
MOST = 80


def ordinary(word: str) -> bool:
    return zipf_frequency is None or zipf_frequency(_letters(re.sub(r"[’']s$", "", word)), "en") >= COMMON


def unusual(text: str) -> List[str]:
    """The words of a title that a speech model won't know: names, codes and made-up words, no numbers."""
    return [w for w in re.findall(r"[A-Za-z][\w.&-]*\w", text) if len(w) > 2 and not re.search(r"\d", w) and not ordinary(w.replace(".", ""))]


def gather(private: Any, store: Any) -> List[str]:
    """Shares first, then accounts, entries and appointments."""
    shelf, out = private.bank.shelf, ["Merlin"]
    for p in shelf.all("SELECT DISTINCT p.symbol, p.name FROM papers p JOIN held h ON h.paper=p.id"):
        out += [p["symbol"] or ""] + [w for w in re.findall(r"[A-Za-z]{4,}", p["name"] or "")[:2] if not ordinary(w)]
    for a in shelf.all("SELECT bank AS name FROM items UNION SELECT name FROM accounts WHERE gone=0"):
        out += unusual(a["name"] or "")
    out += [w for i in [*store.items("merlin", most=200), *store.items("calendar")] for w in unusual(i["title"])]
    seen: Dict[str, str] = {}
    for w in out:
        if re.fullmatch(r"[A-Za-z][A-Za-z.&-]{1,23}", w):
            seen.setdefault(_letters(w), w)
    return list(seen.values())[:MOST]


def _letters(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def sound(s: str) -> str:
    """Roughly how it sounds: "you mock", "U-Mok" and "eumok" come out the same."""
    s = re.sub(r"^(you|yu|eu|ew|hu|u)", "U", _letters(s))
    for a, b in (("ph", "f"), ("ck|ch|[cqk]", "k"), ("x", "ks"), ("z", "s"), ("wh", "w"), ("[aeiouy]+", "a"), (r"(.)\1+", r"\1")):
        s = re.sub(a, b, s)
    return s


def _alike(a: str, b: str, same: bool) -> bool:
    x, y = sound(a), sound(b)
    return x == y or not same and abs(len(_letters(a)) - len(_letters(b))) < 3 and len(min(x, y, key=len)) >= 5 and difflib.SequenceMatcher(None, x, y).ratio() >= 0.88


def mend(text: str, names: Iterable[str]) -> Tuple[str, str]:
    """(the text with close mistakes set right, the text as it may have been meant, or "" if there is no doubt)"""
    text = re.sub(r"\b((?:[A-Za-z]\.){2,})(?=\s+[a-z])", lambda m: m[1][:-1], text)  # the last dot of "V.T.I. do" ends no sentence
    names, guess = [n for n in names if len(_letters(n)) > 2], []
    text = _swap(text, names, lambda said, plain, size: next((w for w in names if _letters(w) == _letters(said)), "") if size > 1 or not plain[0] or "." in said else "")  # only the spaces, dots or capitals differ
    near = lambda said, same=False: next((w for w in names if len(_letters(w)) > 3 and not ordinary(w) and _alike(said, w, same)), "") if len(_letters(said)) > 3 else ""  # noqa: E731
    text = _swap(text, names, lambda said, plain, size: "" if any(plain) else near(said))
    asked = _swap(text, names, lambda said, plain, size: near(said, True) if size > 1 and _letters(said) not in map(_letters, names) and not any(w in said for w in names) else "")
    return text, asked if asked != text else ""


def _swap(text: str, names: List[str], find: Callable[[str, List[bool], int], str]) -> str:
    """Puts names in for one to three words that stand side by side, the longest first."""
    parts = re.findall(r"[\w.&’'-]*\w|\W+", text)
    words, n = [i for i, p in enumerate(parts) if re.search(r"\w", p)], 0
    while n < len(words):
        for size in (3, 2, 1):
            span = words[n:n + size]
            if len(span) < size or any(parts[i].strip() for i in range(span[0], span[-1]) if i not in span):
                continue  # a comma in between
            own = re.search(r"[’']s$", parts[span[-1]])
            said = "".join(parts[i] for i in span)
            found = find(said[:-2] if own else said, [ordinary(parts[i]) for i in span], size)
            if found:
                parts[span[0]:span[-1] + 1] = [found + (own[0] if own else "")] + [""] * (span[-1] - span[0])
                n += size - 1
                break
        n += 1
    return "".join(parts)
