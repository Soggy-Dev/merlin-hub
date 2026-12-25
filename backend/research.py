"""What Grok found on the web, or Gemini when Grok's free week was full, as an entry: its answer, its links, and what about it is not certain. Whether a claim comes from X is decided here by its link, never left to Grok."""
import re
from typing import Any, Dict, List, Tuple

ON_X = re.compile(r"https?://(?:[\w-]+\.)*(?:x|twitter)\.com(?:/|\b)", re.I)
_MARK = "X (unverified): "
_BULLET = re.compile(r"^(\s*(?:[-*•]|\d+[.)])\s+)?(.*)$", re.S)


def marked(text: str) -> str:
    """Every point with a link to X starts with "X (unverified):"."""
    out = []
    for line in text.splitlines():
        if ON_X.search(line) and "unverified" not in line.lower():
            start, rest = _BULLET.match(line).groups()
            line = f"{start or ''}{_MARK}{rest}"
        out.append(line)
    return "\n".join(out).strip()


def finder(got: Dict[str, Any]) -> Tuple[str, str]:
    """(who the entry is from, that one's name)"""
    return ("GEMINI", "Gemini") if got.get("by") == "gemini_cli" else ("GROK", "Grok")


def entry(question: str, got: Dict[str, Any]) -> Tuple[str, str, Dict[str, Any]]:
    """(title, summary, details) of the entry."""
    links: List[Dict[str, Any]] = got.get("links") or []
    text = marked(got["text"])[:14_000]
    listed = "\n".join(f"{n}. {l['url']}" + (" (on X, unverified)" if ON_X.match(l["url"]) else "" if l.get("seen") else " (check it)" if l.get("seen") is None else " (not among its search results, check it)") for n, l in enumerate(links[:30], 1))
    title = question.strip()
    title = title if len(title) <= 110 else title[:107].rsplit(" ", 1)[0] + "..."
    sure = [f"This is what {finder(got)[1]} found on the web. Nobody has checked it."]
    if any(ON_X.match(l["url"]) for l in links):
        sure.append("What comes from posts on X is unverified.")
    if not links:
        sure.append("It gave no links, so there is nothing to check it against.")
    return title, f"Question: {question.strip()}\n\n{got['note'] + chr(10) * 2 if got.get('note') else ''}{text}\n\nLinks:\n{listed or 'None.'}\n\nAnswered by {got['model']} in {round(got['seconds'])} seconds.", {"assumptions": sure}
