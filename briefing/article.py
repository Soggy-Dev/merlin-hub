"""Reads one public article and explains it: what happened, why it matters, what's unclear. The model only gets the article's words, and what it says is checked against them."""
import base64
import importlib.util
import json
import re
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Dict, List, Tuple
from urllib.parse import urljoin, urlsplit

from . import brain as brains, further
from . import manner, sums
from .write import clean

_spec = importlib.util.spec_from_file_location("merlin_public_page", Path(__file__).resolve().parent.parent / "backend" / "public_page.py")  # one reader for the hub and for here, so there is one set of rules about where it may go
page = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(page)
NotRead = page.NotRead
GOOGLE = "news.google.com"
LONGEST = 9000  # letters of an article that the model gets


def _same(a: str, b: str) -> float:
    a, b = (re.sub(r"\W+", " ", x.lower()).strip() for x in (a, b))
    return 0.0 if min(len(a), len(b)) < 15 else 1.0 if (a in b or b in a) and min(len(a), len(b)) > 25 else SequenceMatcher(None, a, b).ratio()


def _inside(url: str) -> str:
    """Older Google News links carry the paper's address in themselves."""
    part = urlsplit(url).path.rsplit("/", 1)[-1]
    try:
        found = re.search(rb"https?://[\x21-\x7e]{12,}", base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
    except ValueError:
        return ""
    return re.split(r"[^\x21-\x7e]", found[0].decode("ascii"))[0] if found else ""


def _at_the_paper(site: str, title: str) -> str:
    """The same headline on the paper's own front page or in its own feed."""
    root = f"{urlsplit(site).scheme}://{urlsplit(site).hostname}/"
    best: Tuple[float, str] = (0.0, "")
    feeds = [urljoin(root, "feed/")]
    try:
        end, front = page.fetch(root, seconds=5)
        got = page.words(front)
        feeds = [urljoin(end, f) for f in got["feeds"]][:2] or feeds
        best = max(((_same(title, t), urljoin(end, h)) for h, t in got["links"]), default=best)
    except NotRead:
        pass
    for f in feeds if best[0] < 0.9 else []:
        try:
            _, text = page.fetch(f, seconds=4)
        except NotRead:
            continue
        for item in re.findall(r"(?s)<(?:item|entry)\b.*?</(?:item|entry)>", text)[:80]:
            t, link = re.search(r"(?s)<title[^>]*>(.*?)</title>", item), re.search(r"(?s)<link>\s*(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?\s*</link>", item) or re.search(r"<link[^>]+href=[\"']([^\"']+)", item)
            if t and link:
                best = max(best, (_same(title, page.tidy(re.sub(r"<!\[CDATA\[|\]\]>", "", t[1]))), link[1].strip()))
    return best[1] if best[0] >= 0.86 else ""


def find(item: Dict[str, Any]) -> str:
    """The article's own address. A Google News link often doesn't lead there by itself."""
    if urlsplit(item["url"]).hostname != GOOGLE:
        return item["url"]
    direct = _inside(item["url"]) or (_at_the_paper(item["site"], item["title"]) if item.get("site") else "")
    if not direct:
        raise NotRead("Google News only gives me its own link, and I couldn’t find the story at the paper itself")
    return direct


def read(item: Dict[str, Any]) -> Dict[str, Any]:
    got = page.article(find(item))
    if got["title"] and _same(got["title"], item["title"]) < 0.35 and not set(re.findall(r"\w{5,}", item["title"].lower())) & set(re.findall(r"\w{5,}", got["title"].lower())):
        raise NotRead("the link leads to a different story now")
    return {**got, "title": got["title"] or item["title"]}


ASK = ("Explain the article in the notes to the owner. Use only what the article says; add nothing you know from elsewhere. Copy numbers and names exactly.\n"
       "Reply with JSON only, without 'Sir' in it: {\"what\": \"...\", \"why\": \"...\", \"unclear\": \"...\"}. what: what happened, at most 32 words. why: why it matters according to the article, at most 26 words; empty if the article doesn't say. "
       "unclear: one thing the article leaves open or doesn't say, at most 18 words; empty if nothing stands out.")
MORE = "Answer the owner's question from the article in the notes, in at most 70 words of plain text. Use only what the article says. Copy numbers and names exactly. If the article doesn't answer it, say that the article doesn't say."
ON = ("The owner has heard a part of this and asks you to go deeper. The notes hold only what they have not heard yet. Tell the two to four most telling things from them, in connected sentences and at most 75 words of plain text: {level}. "
      "Begin at once with the first new fact, without an introduction, a summary or words like 'the article says'. Use only what stands in the notes, and copy numbers and names exactly. If they hold nothing worth telling, reply with the single word DONE.")
LEVELS = ("first of all why it is so and how it was done", "first of all what came before it and which problem was behind it", "first of all the details that are easily missed, and what is still open")
COMMON = set("i the a an it its he she they we you this that these those there then but and so or if when while what why how who where in on at of to for from by with as no not yes one two three also still even now today yesterday tomorrow according article report sir january february march april may june july august september october november december monday tuesday wednesday thursday friday saturday sunday".split())


def checked(said: str, text: str) -> str:
    """Only the sentences whose every number and every name stands in the article. A name at the start of a sentence can't be told from a word, so it is looked up as well when it is an unusual one."""
    known = {w.lower().removesuffix("’s").removesuffix("'s") for w in re.findall(r"[\w’'&-]+", text)}
    known |= {p for w in known for p in re.split(r"[-’']", w)}
    out = []
    for s in re.split(r"(?<=[.!?])\s+", clean(said).replace("\n", " ")):
        names = [n for m in re.finditer(r"(?<![\w])([A-Z][\w’'&-]*)", s) for n in [m[1].lower().removesuffix("’s").removesuffix("'s")] if n not in COMMON and (m.start() > 1 or m[1].isupper() and len(n) > 1)]
        if s.strip() and sums.only_known(s, [text]) and all(n in known or n.rstrip("s") in known or all(p in known for p in re.split(r"[-’']", n) if p) for n in names):
            out.append(s.strip())
    return " ".join(out)


def _notes(got: Dict[str, Any]) -> str:
    return brains.notes(f"{got['title']}\n{got['site']}, {got['day']}\n\n{got['text'][:LONGEST]}")


def explain(brain, who: str, got: Dict[str, Any]) -> str:
    """About 75 words, or nothing when too little of it held up."""
    whole = f"{got['title']} {got['site']} {got['text']}"
    reply = brain.ask(f"{manner.STYLE[who]}\n{ASK}", _notes(got), most=320, as_json=True, stay=brains.STAY)
    try:
        said = json.loads(re.search(r"\{.*\}", reply, re.S).group())
    except (AttributeError, ValueError):
        return ""
    part = lambda k: checked(re.sub(r"^(?:n/?a|none|nothing|empty)\.?$", "", str(said.get(k) or "").strip(), flags=re.I), whole)  # noqa: E731
    what, why, unclear = part("what"), part("why"), part("unclear")
    if not what:
        return ""
    end = lambda s: s if s[-1:] in ".!?" else s + "."  # noqa: E731
    return " ".join([end(what), f"Why it matters: {end(why)}" if why else "The article doesn’t say why it matters.", *([f"What’s unclear: {end(unclear)}"] if unclear else [])])


def unheard(text: str, heard: List[str]) -> List[str]:
    """The sentences that weren't told yet, not even in other words."""
    return [s for s in (x.strip() for x in re.split(r"(?<=[.!?])\s+|\n+", text)) if len(s.split()) > 2 and not further.same(s, heard)]


def deeper(brain, who: str, title: str, text: str, heard: List[str], depth: int, most: int = 5000) -> str:
    """The next things from an article or an entry, or "" when there is nothing left. The model gets only what wasn't told yet, so it can't tell it again, and what it says is checked against the text."""
    left = unheard(text, [title, *heard])
    if not left:
        return ""
    given = " ".join(left)[:most]
    said = brain.ask(f"{manner.STYLE[who]} {manner.EAR}\n{ON.format(level=LEVELS[min(max(depth, 1), len(LEVELS)) - 1])}", f"The subject: {title}\n{brains.notes(given)}", most=240, stay=brains.STAY)
    said = re.sub(r"</?notes>", " ", said)
    if re.match(r"\W*DONE\b", said):
        return ""
    return further.fresh(checked(said, f"{title} {text}"), [title, *heard]) or " ".join(left[:2])[:400]  # its own words, when nothing of the model's held up


def ask(brain, who: str, got: Dict[str, Any], question: str, before: List[str]) -> str:
    """A question about the article that was just read."""
    whole = f"{got['title']} {got['site']} {got['text']}"
    told = "" if not before else "\n\nAlready said: " + " ".join(before)[-1200:].replace("<notes>", "").replace("</notes>", "")
    said = brain.ask(f"{manner.STYLE[who]} {manner.EAR}\n{MORE}", f"{_notes(got)}{told}\n\nQuestion: {question}", most=240, stay=brains.STAY)
    said = re.sub(r"</?notes>", " ", said)  # a small model sometimes puts its answer in the same marks, or repeats what it was given: from the headline on, that is no answer
    return checked(said.split(got["title"])[0], whole)
