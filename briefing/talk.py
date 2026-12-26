"""What Merlin and the banker can do when they are spoken to. A fixed list: code matches the words first, and the model only sorts what code doesn't know into the same list.
Nothing here can delete, send, buy or change a setting. The last ten minutes are kept in memory only, and are gone after that, when the computer is locked and at a restart."""
import json
import re
import secrets as chance
import threading
import time
from datetime import date, datetime, timedelta
from typing import Any, Callable, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from . import article, further, general, known, machine, manner, names, spoken, stocks, sums, write
from . import brain as brains
from .sources import link

KEEP = 600  # seconds of the conversation that are remembered
OWN_ANSWERS = {"brief", "entry", "simulation", "needs", "weather", "calendar", "stocks", "spending", "worth", "bills", "debt", "news", "expand", "question"}  # what he told of the owner's own things; opening a board or asking back is no answer
NO_NAME = lambda text: re.sub(r"^\W*(?:(?:hey|ok|okay|hi),? )?(?:merlin|merlyn|marlin|(?:the )?banker)\b[\s,.!:]*", "", text, flags=re.I) or text  # noqa: E731
NAMED = {"gemini": "Gemini", "grok": "Grok"}
NEW: Dict[str, Any] = {"heard": [], "depth": 0, "more": False}  # a question on which nothing was said yet
AFTER = "what came of it afterwards"  # offered when nothing is left on a topic and whoever answers names nothing related
LATER = 60  # articles on the reading list, at most
DAY = 86_400
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
PAPERS = ("near_news", "topics", "news", "xtech", "rules")
PUBLIC = ("topics", "news", "xtech", "rules")  # what may go to Gemini: not the news near the owner, which gives away the place, and not headlines about what they own
BOARDS = {"vault": r"\b(vault|treasury|safe|bank(er)?)\b", "needs": r"\bneeds? (you|me)\b|\bto.?do\b", "results": r"\bresults?\b", "great": r"\bgreat board\b|\bmain board\b|\bbig board\b", "brief": r"\b(morning )?brief(ing)?\b", "bell": r"\b(bell|settings|reading list)\b", "topics": r"\b(orb|topics|entries)\b"}
SPANS = {"day": "today", "1w": "over the last week", "1m": "over the last month", "3m": "over the last three months", "1y": "over the last year", "all": "since you started"}
NTH = {"first": 0, "1st": 0, "second": 1, "2nd": 1, "third": 2, "3rd": 2, "fourth": 3, "4th": 3, "fifth": 4, "5th": 4, "last": -1}

POLITE = r"^(?:(?:hey|hi|ok|okay|yo|so|well|um|uh|and|but|please|now|just|alright|all right|bro|man|dude|then)[, ]+)*(?:(?:can|could|would|will) (?:you|u)(?: please| just| maybe)? |(?:i|i’d|i'd) (?:want|need|would like|like) you to |go ahead and |let(?:’s|'s) |i (?:want|wanna|need) to )?(?:please |just |quickly )*"
FORBIDDEN = (r"(?:delete|remove|erase|trash|clear|wipe|archive|restore|get rid of|throw (?:out|away)|send|email|e-mail|mail|text|message|reply|respond|write (?:to|back|a reply)|post|tweet|publish|upload|share|forward|call|buy|sell|trade|invest|purchase|order|pay|transfer|wire|move (?:\$?\d|my|the|some|all)|deposit|withdraw|donate|"
             r"change|set|switch|adjust|rename|edit|update|connect|disconnect|unlink|cancel|subscribe|unsubscribe|turn (?:on|off|up|down)|enable|disable|install|uninstall|download|run|execute|start|launch|restart|shut ?down|reboot|kill|approve|accept|decline|sign|submit|book|schedule|create|make (?:a|an|me)|add (?!.*(?:reading )?list)|merge|commit|push|rate|mark)\b")


FUTURE = (r"\b(?:will|won't|would|could|might|going to|gonna|'ll|how likely|likely|odds|chances?|probability|predict|expect|do you think|when (?:will|does|is))\b.*\b(?:rebounds?|recovers?|recovery|bounces?|(?:go|goes|going|come|comes|coming|get|gets) (?:back )?(?:up|down|back)|rises?|falls?|drops?|crash(?:es)?|climbs?|doubles?|turns? around|break(?:s)? even)\b"
          r"|\b(?:rebound|recover|bounce back|break even|come back up|go back up)\b.*\?$")


class Refused(Exception):
    pass


def tidy(text: str) -> Tuple[str, str]:
    """(the words without courtesies, who was addressed)"""
    t = " ".join(text.lower().replace("’", "'").split())
    who = ""
    m = re.match(r"^(?:(?:hey|hi|ok|okay|yo|hello)[, ]+)?(?:(merlin|merlyn|marlin|merlins)|((?:mister |mr\.? |the |ask (?:the )?|my )*banker))\b[,.!:]*\s*", t)
    if m and (m[2] is None or len(t) > m.end() or t.startswith(("banker", "hey", "ask"))):
        who, rest = ("merlin" if m[1] else "banker"), t[m.end():]
        t = rest or "hello"
    elif re.search(r"[, ](merlin|banker)[.?!]*$", t):
        who = "merlin" if "merlin" in t[-9:] else "banker"
        t = re.sub(r"[, ]+(merlin|banker)[.?!]*$", "", t)
    t = re.sub(r"[.!]+$", "", re.sub(POLITE, "", t)).strip()
    return t, who


def day_in(t: str, today: date) -> Tuple[Optional[date], str]:
    if re.search(r"day after tomorrow", t):
        return today + timedelta(days=2), "the day after tomorrow"
    if "tomorrow" in t:
        return today + timedelta(days=1), "tomorrow"
    if re.search(r"\b(today|tonight|this (morning|afternoon|evening))\b", t):
        return today, "tonight" if "tonight" in t else "today"
    if "weekend" in t:
        return today + timedelta(days=(5 - today.weekday()) % 7 if today.weekday() < 5 else 0), "this weekend"
    for n, name in enumerate(WEEKDAYS):
        if re.search(rf"\b{name}\b", t):
            return today + timedelta(days=(n - today.weekday()) % 7 or 7), name.capitalize()
    return None, ""


def span_in(t: str) -> str:
    for span, words in (("all", r"since (?:i|we) (?:started|began)|overall|all[ -]time|\bever\b|in total|so far in total|from the start|since the beginning"), ("3m", r"three months|3 months|quarter"), ("1y", r"\byear"), ("1m", r"\bmonth"), ("1w", r"\bweek")):
        if re.search(words, t):
            return span
    return "day"


def content(t: str) -> List[str]:
    """The words that say which one is meant."""
    drop = r"^(?:article|story|stories|news|headline|piece|post|entry|entries|note|one|ones|thing|expand|elaborate|explain|read|open|show|save|later|more|about|on|upon|that|this|those|for|out|loud|aloud|again|please|from|with|into|up|down|go|dig|deeper|break|tell|say|says|said|does|mean|means|latest|new|last|next|first|second|third|fourth|fifth|another|other|same|it|its|me|my|the|a|an|to|of|in|and|is|was|what|what's|whats|which|who|how|why|you|your|i|bro|man|dude|harder|think|summarize|summary|sum)$"
    return [w for w in re.findall(r"[a-z0-9][a-z0-9'&-]+", t) if not re.match(drop, w)]


def short(title: str, most: int = 9) -> str:
    words = title.split()
    return " ".join(words[:most]).rstrip(",;:-–—") + ("…" if len(words) > most else "")


class Talk:
    def __init__(self, cfg: Dict[str, Any], store, private, brain):
        self.cfg, self.store, self.private, self.brain = cfg, store, private, brain
        self.turns: List[Dict[str, Any]] = []
        self.later: Dict[str, Tuple[float, Callable[[], Dict[str, Any]]]] = {}
        self.lock = threading.RLock()
        self.said_so = threading.local()  # whether "one moment" was said already for the question this thread works on
        self.heard = ""  # the question as it was heard, with its capitals
        self.limit: Dict[str, Any] = {}  # whose limit kept the free key from the question at hand, and until when
        self.test = False  # asked by tools/twenty_questions.py: saved answers, and never more than half of the owner's allowance

    # ---------------------------------------------------------------- memory

    def forget(self) -> None:
        with self.lock:
            self.turns, self.later = [], {}

    def recent(self) -> List[Dict[str, Any]]:
        now = time.time()
        with self.lock:
            self.turns = [t for t in self.turns if now - t["at"] < KEEP][-30:]
            self.later = {k: v for k, v in self.later.items() if now - v[0] < KEEP}
            return self.turns

    def remember(self, act: str, about: Optional[List[Dict[str, Any]]] = None, **more: Any) -> None:
        self.recent()
        with self.lock:
            self.turns.append({"at": time.time(), "act": act, "about": about or [], "said": "", "asked": self.heard, **more})

    def topic(self) -> Optional[Dict[str, Any]]:
        """The last turn with a real answer, whoever gave it and however it was asked. One that failed, wasn't understood or only opened something is passed over, so it wipes nothing."""
        return next((x for x in reversed(self.recent()) if x.get("answer") or x["act"] in OWN_ANSWERS and (x["said"] or x.get("heard"))), None)

    def was_told(self, items: List[Dict[str, Any]]) -> None:
        """The briefing named these, so "that article" can mean them."""
        self.remember("brief", items)

    # ---------------------------------------------------------------- the way in

    def ask(self, b: Dict[str, Any]) -> Dict[str, Any]:
        """`text` is what was heard, `screen` what is open: ids that are looked up here, never words to trust."""
        if b.get("later"):
            with self.lock:
                job = self.later.pop(str(b["later"]), None)
            if not job:
                raise Refused("I’ve lost the thread, Sir. Ask me again.")
            return self._out(job[1](), "")
        text = " ".join(str(b.get("text") or "").split())[:600]
        screen = {k: str(v)[:600] for k, v in (b.get("screen") or {}).items() if k in ("entry", "board", "article", "vault", "piece", "symbol", "list") and isinstance(v, (str, bool)) and v} if isinstance(b.get("screen"), dict) else {}
        t, called = tidy(text)
        self.heard, self.test = text, b.get("test") is True
        self.who = called or ("banker" if screen.get("vault") else "merlin")
        if machine.locked():
            self.forget()
            raise Refused("The computer is locked.")
        self.recent()
        if not re.search(r"\w", t):
            return self._out({"said": self.say("unheard")}, text)
        return self._out(self.answer(t, text, screen), text)

    def _out(self, a: Dict[str, Any], heard: str) -> Dict[str, Any]:
        who = a.pop("who", None) or self.who
        if a.get("said"):
            a["said"] = manner.once(manner.formal(a["said"]) if who == "banker" else a["said"])
        with self.lock:
            if self.turns and a.get("said"):
                self.turns[-1]["said"] = f"{self.turns[-1]['said']} {a['said']}".strip() if a.get("goes_on") else a["said"]
        return {"heard": heard, "who": who, "name": manner.WHO[who], "said": "", "sources": [], "do": {}, "later": "", "by": "", **a}

    def say(self, key: str, **values: Any) -> str:
        return manner.say(self.who, key, **values)

    def soon(self, line: str, job: Callable[[], Dict[str, Any]], first: bool = False) -> Dict[str, Any]:
        """Something to say now, and a ticket for the rest: silence longer than three seconds feels like nothing happened. `first`: the line is said to the end before the rest is asked for."""
        token, who, heard, test = chance.token_urlsafe(9), self.who, self.heard, self.test

        def run():
            self.who, self.heard, self.test, self.said_so.yes = who, heard, test, True
            try:
                return {"who": who, **job()}
            finally:
                self.said_so.yes = False
        with self.lock:
            self.later[token] = (time.time(), run)
        return {"said": line, "later": token, "first": first}

    def moment(self, job: Callable[[], Dict[str, Any]]) -> Dict[str, Any]:
        """"One moment, Sir", and then the job. Once: a job that turns out to need another one goes straight on."""
        return job() if getattr(self.said_so, "yes", False) else self.soon(self.say("thinking"), job)

    # ---------------------------------------------------------------- what was meant

    def clear(self, text: str) -> bool:
        """Whether words that name nobody are plainly a request: only those cut him short and are answered."""
        t, _ = tidy(text)
        return len(t.split()) > 1 and self.meant(t, {})[0] not in ("", "more", "thanks", "hi", "fine", "again")

    def answer(self, t: str, text: str, screen: Dict[str, str]) -> Dict[str, Any]:
        if q := self.for_grok(t, text, screen):
            self.remember("research")
            return {"said": self.say("ask_grok"), "do": {"research": q}}
        if m := re.match(r"(claude|chatgpt|codex|gemini|grok)\b[,.!:?]*\s*", t):  # one of the others was called: they have no voice, so what they sent is told for them
            t = t[m.end():]
            if not t or not self.meant(t, screen)[0] or re.search(r"\b(?:you|your|latest|last|newest)\b", t):
                return self.do_theirs(m[1])
        act, extra = self.meant(t, screen)
        if a := self.about_world(t, text, screen, act, extra):
            return a
        if act:
            return getattr(self, f"do_{act}")(t, screen, **extra)
        return self.at_once(lambda: self.sorted(t, text, screen))

    def for_grok(self, t: str, text: str, screen: Dict[str, str]) -> str:
        """The question Grok should look up: only after "ask Grok", or when it was called by its name. The router still checks it, and the hall sends it; nothing goes out from here."""
        asked = re.search(r"^(?:can you |could you |please )?(?:ask|have|get|let|tell)\s+grok\b", t)
        if not asked and not re.match(r"grok\b", t):
            return ""
        q = re.split(r"\bgrok\b", " ".join(text.split()), maxsplit=1, flags=re.I)[-1]
        q = re.sub(r"^[\W_]*(?:(?:to|please|can you|could you|and|about|search for|look up|look for|research|find out|find)\b[\s,]*)*", "", q, flags=re.I).strip()
        low = re.sub(r"[.!?]+$", "", q.lower().replace("’", "'"))
        if len(low.split()) < 3 or len(q) < 8:
            return ""
        if not asked and (re.search(r"\b(?:you|your)\b|^(?:what'?s |what is |what was )?(?:the )?(?:latest|last|newest)(?: entry| one)?$", low) or self.meant(low, screen)[0] in ("stop", "close", "advice", "refuse", "thanks", "again", "fine", "hi")):
            return ""
        return q[0].upper() + q[1:]

    def meant(self, t: str, screen: Dict[str, str]) -> Tuple[str, Dict[str, Any]]:
        last = self.turns[-1] if self.turns else {}
        has = lambda words: re.search(words, t) is not None  # noqa: E731
        if has(r"^(?:stop|shut up|shut it|quiet|be quiet|silence|enough|that's enough|okay enough|never ?mind|forget it|hush|pause|cancel that|zip it)(?: (?:it|now|talking|please|bro|man|speaking|reading|that))*$"):
            return "stop", {}
        if last.get("options"):  # the answer to "which one?"
            n = self.chosen(t, last["options"])
            if n is not None:
                return last["then"], {"item": last["options"][n], **last.get("extra", {})}
        if has(r"\b(?:should|shall|do) (?:i|we)\b.*\b(?:buy|sell|invest|hold|dump|short|get (?:in|out)|cash out)\b|\b(?:good|right|bad) (?:time|idea|moment) to (?:buy|sell|invest)|\b(?:what|which) (?:stock|stocks|shares?|company|etf)?\b.*\b(?:should|to) (?:i )?(?:buy|sell|invest)|worth buying|is .{2,40} a (?:good )?(?:buy|sell)\b"):
            return "advice", {}
        if has(FUTURE) and not has(r"\b(?:rain|snow|temperatures?|weather|degrees|storm|wind)\b"):
            which = self.held(t) or self.lately_held(screen) if not has(r"\b(?:stocks|portfolio|shares|investments|holdings|market|s ?& ?p|s and p)\b") else None
            if which or has(r"\b(?:stocks?|portfolio|shares?|investments?|holdings|market|s ?& ?p|s and p|etf)\b"):
                return "future", {"one": which}
        if has(r"\bthink (?:a lot |much |way )?harder\b|\bask gemini\b|\buse gemini\b|\bexpert\b"):
            return "expert", {}
        listed = has(r"\breading list\b|\bsaved (?:for later|articles|stories)\b|\bwhat did i save\b|\bmy saved\b")
        if has(r"^(?:save|keep|bookmark|remember)\b.*\b(?:that|this|it|article|story|one|later|headline)\b|\bfor later$|^read (?:it|that|this) later|^add .*\blist\b"):
            return "save", {}
        if has("^" + FORBIDDEN) and not has(r"^(?:text|post|mail|order|share|shares|call|trade|run|rate|mark|book|start) (?:of|from|is|was|were|are|did|for)\b|^run (?:me )?(?:through|down)|^start (?:with|the brief|my brief)|^update me|^make me (?:smarter|laugh)|^set (?:me )?straight"):
            return "refuse", {}
        if has(r"\b(?:and|then|also) (?:please )?" + FORBIDDEN) and not has(r"^(?:what|how|why|when|who|where|did|does|is|are|was)\b"):
            return "refuse", {}
        if listed:
            return "saved_list", {}
        if has(r"^(?:open|enter|go (?:in)?to|take me (?:in)?to|show me|let me see|bring up|pull up|show)\b"):
            board = next((b for b, words in BOARDS.items() if has(words)), "")
            if has(r"\b(?:article|story|link|page|website|source|original)\b") and not board:
                return "open_article", {}
            if has(r"\b(?:entry|submission)\b") or has(r"^(?:open|show(?: me)?|pull up|bring up) (?:it|that|this|(?:the )?(?:first|second|third|fourth|fifth|last)(?: one)?)$"):
                return ("open_article" if last.get("about") and last["about"][0]["kind"] == "article" and not has("entry") else "open_entry"), {}
            if board and has(r"^(?:open|enter|go|take|bring|pull|show)\b") and not (board in ("results", "needs", "topics") and has(r"\bstocks?\b")):
                return "open_board", {"board": board}
        if has(r"^(?:close|leave|exit|go back|get out)\b"):
            return "close", {}
        if has(r"\bread\b.*\b(?:entry|submission|result|note)\b|\bread (?:me )?(?:it|that|this|(?:the )?(?:first|second|third|fourth|fifth|last)(?: one)?)(?: (?:to me|out(?: loud)?|aloud|out loud))?\??$"):
            return ("expand" if last.get("about") and last["about"][0]["kind"] == "article" and not has("entry|submission|result|note") and not screen.get("entry") else "read_entry"), {}
        if has(r"^(?:say (?:that|it) again|repeat(?: that| it)?|what did you (?:just )?say|come again|pardon|what\??)$"):
            return "again", {}
        if has(r"^(?:brief me|(?:give me |do )?(?:my |the )?(?:morning |daily )?brief(?:ing)?|catch me up|update me|what did i miss)\b"):
            return "brief", {}
        if has(r"\b(?:expand|elaborate)\b|\b(?:article|story|headline)\b.*\b(?:about|say|mean|summar)|\b(?:explain|summari[sz]e|sum up|break down|go deeper|dig (?:deeper )?into|tell me (?:more )?about|read|what's|what is)\b.*\b(?:article|story|headline|piece)\b|^(?:explain|break down|summari[sz]e) (?:it|that|this)\b|^(?:tell me more|more) about (?:it|that|this|the (?:first|second|third|fourth|fifth|last))\b|^(?:explain|expand on) the (?:first|second|third|fourth|fifth|last)"):
            if has(r"^(?:tell me more|more) about (?:it|that|this)\b") and last.get("read"):
                return "more", {}
            return "expand", {}
        if has(r"^(?:go on|continue|keep going|carry on|and then|then what|more|tell me more|what else|anything else|go ahead)\??$"):
            return "more", {}
        if has(r"^(?:the )?(?:first|second|third|fourth|fifth|last)(?: one)?$") and last.get("about"):
            return ("expand" if last["about"][0]["kind"] == "article" else "read_entry"), {}
        if has(r"^(?:hello|hi|hey|yo|sup|good (?:morning|afternoon|evening|day))(?: (?:there|merlin|bro|man|sir))?\??$|^what's up\??$"):
            return "hi", {}
        if has(r"\bhow (?:are|r) (?:you|u)\b|\bhow's it going\b|\bhow you doing\b|\byou (?:ok|good|alright)\b"):
            return "fine", {}
        if has(r"^(?:thanks|thank you|thx|cheers|nice|great|cool|awesome|perfect|good (?:job|work))\b.{0,24}$"):
            return "thanks", {}
        if has(r"\bwhat (?:time|day|date)(?: is it| is today|'s today)?\b|\bwhat's the (?:time|date|day)\b"):
            return "clock", {}
        if has(r"\bneeds? (?:me|my)\b|\bwaiting (?:for|on) me\b|\b(?:do i|i) (?:need|have) to do\b|\bon my plate\b|\bto.?do list\b|\banything (?:urgent|waiting)\b|\bwhat should i do\b|\bwhat's (?:urgent|waiting)\b"):
            return "needs", {}
        if has(r"\b(?:weather|forecast|umbrella|jacket|temperature|degrees|rain|raining|snow|snowing|windy|sunny|hot out|cold out|how (?:hot|cold|warm)|is it (?:cold|hot|warm))\b"):
            return "weather", {}
        if has(r"\b(?:calendar|appointments?|meetings?|schedule|agenda|events?)\b|\bam i (?:free|busy)\b|\b(?:do i have|have i got|what do i have|what've i got) (?:anything |something )?(?:on |going on |planned )?(?:today|tonight|tomorrow|this|next|on|" + "|".join(WEEKDAYS) + r")\b|^what's next\??$|\bwhen's my next\b"):
            return "calendar", {}
        if has(r"\b(?:overdraft|overdrawn|debts?|owe|owing|below zero|in the red|behind on)\b"):
            return "debt", {}
        if has(r"\b(?:bills?|due|rent)\b"):
            return "bills", {}
        if has(r"\bnet worth\b|\bhow much (?:am i|are we) worth\b|\bhow much (?:money )?(?:do i|have i|i) (?:have|got)\b|\b(?:balance|balances)\b|\bhow much is in\b"):
            return "worth", {}
        if has(r"\b(?:spend|spent|spending|expenses|income|earn(?:ed)?|money (?:in|come|came)|(?:did|do|have) i (?:make|made)|subscriptions?|money|finances)\b") and not has(r"\bstocks?|shares|portfolio|market\b"):
            return "spending", {}
        if has(r"\b(?:stocks?|portfolio|shares|investments?|holdings|market|s ?& ?p|s and p|etfs?|movers?|winners?|losers?|roth|ira)\b") or self.held(t):
            return "stocks", {}
        if has(r"\b(?:simulation|solver|fluent|cfd run|run)\b.*\b(?:finish(?:ed)?|done|complete[d]?|ready|running|over|through|converged?)\b|\b(?:finish(?:ed)?|running)\b.*\bsimulation\b"):
            return "simulation", {}
        if has(r"\baccounts?\b.*\b(?:up|down|doing|done|gain(?:ed)?|lost|perform\w*)\b|\b(?:up|down) .*\baccounts?\b"):
            return "stocks", {}
        if has(r"\b(?:news|headlines?|going on|happening|stories|articles?)\b"):
            return "news", {}
        if m := re.match(r"^(?:what about |how about |for |on )?((?:\S+ ?){1,5}?)\??$", t):
            if last.get("act") in ("weather", "calendar", "stocks", "spending") and (day_in(m[1], date.today())[0] or re.search(r"\b(?:week|month|year|quarter|started|overall)", m[1])):
                return last["act"], {}
        if last.get("read") and (has(r"\b(?:it|that|this|they|them|he|she|those|there)\b") or has(r"^(?:why|how|who|when|where|what|so|and|does|did|is|are|was|will)\b")):
            return "more", {"question": t}
        return "", {}

    def chosen(self, t: str, options: List[Dict[str, Any]]) -> Optional[int]:
        for w, n in NTH.items():
            if re.search(rf"\b{w}\b", t) and (n < len(options)):
                return n % len(options)
        if m := re.match(r"^(?:number |the )?(one|two|three|1|2|3)\b(?: one)?$", t):
            n = {"one": 0, "1": 0, "two": 1, "2": 1, "three": 2, "3": 2}[m[1]]
            return n if n < len(options) else None
        words = set(content(t))
        hits = [len(words & set(content(o["title"].lower()))) for o in options]
        return hits.index(max(hits)) if words and max(hits) and hits.count(max(hits)) == 1 else None

    def sorted(self, t: str, text: str, screen: Dict[str, str]) -> Dict[str, Any]:
        """The model puts what code didn't know into the same list. It has no say beyond that."""
        kinds = {"needs": "what is waiting for them or needs a decision", "calendar": "their own appointments", "weather": "the weather where they are", "stocks": "how their own stocks or the market did", "spending": "their own spending or income", "news": "the news in general", "expand": "wants a news article explained", "vault": "wants the vault opened", "own": "about something of their own: an entry, a design, a project, a report", "world": "general knowledge, films, people, history, science, how something works, advice or a chat"}
        brain, kind = brains.quick(self.cfg, self.brain), ""
        if self.brain is not None and brains.here(self.brain) and general.warm(brain):
            try:
                said = brain.ask("Sort what the owner said into one kind. Reply with JSON only: {\"kind\": \"...\"}. The kinds: " + "; ".join(f"{k}: {v}" for k, v in kinds.items()) + ".", brains.notes(text), most=20, as_json=True, stay=brains.STAY)
                kind = str(json.loads(re.search(r"\{.*?\}", said, re.S).group()).get("kind"))
                if kind == "vault":
                    return self.do_open_board(t, screen, board="vault")
                if kind in kinds and kind not in ("own", "world"):
                    return getattr(self, f"do_{kind}")(t, screen)
            except (brains.Unavailable, AttributeError, ValueError):
                pass
        mine = general.own(t, self.own_names())
        found = self.do_question(t, screen, text) if mine or kind != "world" or self.store.find(text, 3, ("merlin", "deadlines", "events")) else None
        return found or ({"said": self.say("unknown")} if mine else self.general(text))

    # ---------------------------------------------------------------- general questions, see general.py

    def own_names(self) -> List[str]:
        """The unusual words in the titles of the owner's entries."""
        return [w for e in self.store.items("merlin", most=200) for w in names.unusual(e["title"]) if len(w) > 3] if names.zipf_frequency else []

    def at_once(self, job: Callable[[], Dict[str, Any]]) -> Dict[str, Any]:
        """With the model loaded the answer comes before "one moment" would be over. Without it he says so first, and it is fetched for the next time."""
        brain = brains.quick(self.cfg, self.brain)
        return job() if general.warm(brain) else self.moment(job)

    def wake(self) -> None:
        """The hall was opened: the model is loaded before it is needed."""
        brain = brains.smart(self.cfg, self.brain)
        if isinstance(brain, brains.Gemma) and not machine.locked():
            brain.wake()

    def before(self) -> List[Tuple[str, str]]:
        """The last general questions and answers, from every model and route. Nothing of the owner's own is among them, since what is made of them may leave."""
        return [(x["q"], x["answer"]) for x in self.recent() if x["act"] == "general" and x.get("answer")][-3:]

    def about_world(self, t: str, text: str, screen: Dict[str, str], act: str, extra: Dict[str, Any] = {}) -> Optional[Dict[str, Any]]:
        """The answer when this is surely a general question, or goes on with one. Else nothing."""
        last = self.turns[-1] if self.turns and self.turns[-1]["act"] == "general" else None
        raw_text = NO_NAME(text)
        raw = general.plain(raw_text)
        if last:
            if re.search(general.NO, raw):
                return {"said": self.say("very_well")}
            if last["offer"] == "look" and re.search(general.YES, raw):
                return self.moment(lambda: self.looked(last["q"], "live"))
        topic = self.topic()
        deeper = re.search(general.DEEPER, t.rstrip("? ")) or act == "more" and not re.search(r"\b(?:article|story)\b", t) and not extra
        if last and last["offer"] == "angle" and (deeper or re.search(general.YES, raw)):  # what he offered when nothing solid was left on the last one
            return self.general(f"Tell me about {last['angle']}. (This goes on with: {last['q'].split(' (This goes on')[0]})", long=True, level="live" if last["level"] == "live" else "facts", whole=True, more={**last, "depth": 0})
        if self.turns and self.turns[-1].get("offer") == "entry" and re.search(general.YES, raw):
            return self.do_more(t, screen)
        if deeper or last and last["offer"] == "deeper" and re.search(general.YES, raw):
            if not topic:
                return {"said": self.say("no_topic")} if not any(x["about"] or x.get("read") for x in self.turns) else self.do_more(t, screen)
            if not topic.get("answer"):  # something of the owner's own, or an article
                return self.do_more(t, screen)
            return self.general(topic["q"], long=True, level=topic["level"], whole=True, more=topic)
        if not act and not topic and general.nobody(raw_text):
            return {"said": self.say("no_topic")}
        if topic and not re.search(general.POSSESS, t) and not general.own(t, self.own_names()):
            general_one = topic.get("answer") or re.search(general.PERSON, raw) and self.before()  # "him" is nobody in the owner's figures
            follows = re.search(general.HIM, raw) and act in general.MONEY and topic.get("answer") if act else general.refers(raw_text) or len(raw.split()) < 4 and not general.named(raw_text) and not re.search(general.TELL, raw)
            if follows and general_one:
                return self.general(text, follows=True)
            if follows and not act and general.nobody(raw_text):  # about the owner's own things: answered from them, and nothing leaves
                return self.at_once(lambda: self.do_question(t, screen, f"{topic['asked']} {text}") or {"said": self.say("unknown")})
        if act == "stocks" and self.held(t):
            return None
        if act == "weather" and general.elsewhere(text, str(self.cfg.get("area") or "") + str((self.private.place.now() or {}).get("area") or "")):
            return self.general(text, level="live")
        if (not act or act in general.OVERRIDE) and general.about_the_world(t, act) and not general.own(t, self.own_names()):
            return self.general(text)
        return None

    def general(self, text: str, follows: bool = False, long: bool = False, level: str = "", whole: bool = False, more: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Easy ones are answered here at once, facts as soon as the first sentence is there. What a program looks up takes longer, and he says "one moment" first. `whole`: the question already stands on its own.
        `more`: the turn that the owner wants to go deeper into. Then whoever answers gets everything that was said on this topic."""
        before, brain = self.before(), brains.quick(self.cfg, self.brain)
        ready, q = general.warm(brain) and brains.here(brain), " ".join(text.split())[:general.LONGEST] if whole else NO_NAME(text)
        on: Dict[str, Any] = {"heard": more["heard"], "depth": more["depth"] + 1, "more": True, "angle": more.get("angle", ""), "ahead": more.get("ahead")} if more else {"heard": [], "depth": 0, "more": False}
        if not whole and before and (follows or general.refers(q)):
            q = general.alone(brain if ready else None, q, before)
            on["heard"] = next(x["heard"] for x in reversed(self.turns) if x["act"] == "general" and x.get("answer"))  # still the same topic
        low = q.lower().replace("’", "'")
        level = level or general.level(q, low)
        if follows and level == "easy" and (self.topic() or {}).get("level") != "easy":
            level = "facts"  # it is still about the same film or person
        if level == "facts" and ready and not long and (f := known.fact(q)):
            try:
                if said := general.recall(brain, self.who, q, f):
                    return self.told(q, said, level, long, brain.cfg.get("model", ""), on=on)
            except brains.Unavailable:
                pass
        if level == "easy" and ready and not long:
            try:
                if (said := general.think(brain, self.who, q, before if follows else [])) and not general.lost(said):
                    return self.told(q, said, level, long, brain.cfg.get("model", ""), on=on)
            except brains.Unavailable:
                pass
        self.limit = {}
        if level != "live" and (a := self.quickly(q, level, long, on)):
            return a
        limit = self.limit
        return self.moment(lambda: self.looked(q, level, long, limit, on))

    def onward(self, on: Dict[str, Any]) -> tuple:
        """What going deeper gives along: all that was heard, how deep it is by now, and as much of it as may leave. A sentence that sounds like something of the owner's own stays here."""
        if not on["more"]:
            return ()
        along = on["heard"]
        if self.private.secret_in(" ".join(along)):
            along = [k for h in along if (k := " ".join(s for s in re.split(r"(?<=[.!?])\s+", h) if not self.private.secret_in(s)))]
        return on["heard"], on["depth"], along

    def fetch_ahead(self, turn: Dict[str, Any], on: Dict[str, Any]) -> None:
        """Who has asked to go deeper once often does so again, and thinking takes seconds. So the next level is fetched while he tells this one. Never after an ordinary answer: that would double what every question costs."""
        if on["more"]:
            turn["ahead"] = (self.who, general.ahead(turn["q"], self.who, self.test, *self.onward({"more": True, "heard": turn["heard"], "depth": turn["depth"] + 1})))

    def nothing_more(self, q: str, level: str, on: Dict[str, Any], angle: str, by: str) -> Dict[str, Any]:
        """Nothing solid is left on it, so he says that, and what he could tell instead. "Yes" or "go deeper" then means that."""
        angle = angle or ("" if on.get("angle") == AFTER else AFTER)
        self.remember("general", q=q, level=level, long=True, offer="angle" if angle else "", angle=angle or on.get("angle", ""), answer=on["heard"][-1], heard=on["heard"], depth=on["depth"])
        return {"said": self.say("no_more", angle=angle) if angle else self.say("that_is_all"), "by": by}

    def quickly(self, q: str, level: str, long: bool = False, on: Dict[str, Any] = NEW) -> Optional[Dict[str, Any]]:
        """The free key's answer from its first sentence on; the rest follows while that is said. None when it can't, and then the plan is asked. Only `q` leaves, and for going deeper what was already said on it, and not when something private is in it."""
        if self.private.secret_in(q):
            return None
        who, a = on.get("ahead") or ("", None)
        if a is None or who != self.who or a.end and not a.end.get("ok"):
            a = general.Answer(q, long, self.who, self.test, *self.onward(on))
        first = a.first()
        if on["more"] and (general.lost(first) if first else a.end.get("ok") and a.end.get("word") != "SEARCH"):  # it has nothing more, or only said again what was heard
            return self.nothing_more(q, level, on, a.end.get("angle") or "", a.end.get("model", ""))
        if first and general.lost(first) or not first and a.end.get("word") == "UNCLEAR":
            return {"said": self.say("unclear"), "by": a.end.get("model", "")}  # nothing is remembered of it: what was talked about before still counts
        if not first:
            self.limit = a.end.get("limit") or {}
            if a.end.get("word") == "SEARCH" and not general.WORLD.steady(q):
                return self.moment(lambda: self.looked(q, "live", long, on=on))
            return None  # it can't, or doesn't know: the plan is asked next
        if a.end:
            out = self.told(q, " ".join(a.said), level, long, a.end.get("model", ""), on=on)
            self.fetch_ahead(self.turns[-1], on)
            return out
        self.remember("general", q=q, level=level, long=long, offer="deeper", answer=first, heard=[*on["heard"], first], depth=on["depth"])
        turn = self.turns[-1]

        def rest() -> Dict[str, Any]:
            more = a.rest()
            turn["answer"] = " ".join([first, *more])
            turn["heard"] = [*on["heard"], turn["answer"]]
            self.fetch_ahead(turn, on)
            return {"said": " ".join([*more, *([] if long and more else [self.say("deeper")])]), "by": a.end.get("model", ""), "goes_on": True}
        return {**self.soon(manner.sir(first), rest), "goes_on": True}

    def looked(self, q: str, level: str, long: bool = False, limit: Dict[str, Any] = {}, on: Dict[str, Any] = NEW) -> Dict[str, Any]:
        """The answer from outside. Only `q` leaves, and for going deeper what was already said on it, and not even that when something private is in it. Where that can't be, the model here does what it is sure of.
        `limit`: what kept the free key from it. Whatever limit was in the way, he says which one, until when, and where the answer comes from instead."""
        live, private = level == "live", self.private.secret_in(q)
        got = {} if private else general.look(q, live, long, self.who, self.test, *self.onward(on))
        met = manner.limits([x for x in (limit, *(got.get("limits") or [])) if x])
        if on["more"] and not got.get("said") and got.get("word"):
            return self.nothing_more(q, level, on, got.get("angle") or "", got["model"])
        if got.get("word") == "UNCLEAR" or general.lost(got.get("said") or ""):
            return {"said": self.say("unclear"), "by": got["model"]}
        if got.get("said"):
            return self.told(q, got["said"], level, long, got["model"], general.pages(got["links"]), self.say("from_grok" if got["model"].startswith("grok") else "from_plan", limits=met) if met else "", on)
        if got.get("word"):  # it was asked, and didn't know
            self.remember("general", q=q, level=level, long=long, offer="" if live else "look")
            return {"said": self.say("not_found" if live else "unsure") + (f" {met}." if met and live else ""), "by": got["model"]}
        private = private or bool(got.get("private"))
        brain = brains.quick(self.cfg, self.brain)
        if (level == "easy" or met and not live and not private and not re.search(general.SERIOUS, q.lower())) and brain is not None and brains.here(brain):
            try:
                said = general.think(brain, self.who, q, [], long, on["heard"] if on["more"] else ())
                if said and (said := further.fresh(said, [q, *on["heard"]]) if on["more"] else said):
                    return self.told(q, said, level, long, brain.cfg.get("model", ""), notice=self.say("from_here", limits=met) if met else "", on=on)
            except brains.Unavailable:
                pass
        self.remember("general", q=q, level=level, long=long, offer="")
        return {"said": self.say("stays_here") if private else self.say("used_up", limits=met) if met else self.say("cant_look")}

    def told(self, q: str, said: str, level: str, long: bool, by: str, pages: List[Dict[str, Any]] = [], notice: str = "", on: Dict[str, Any] = NEW) -> Dict[str, Any]:
        more = not long and len(re.findall(r"[.!?](?:\s|$)", said)) > 1 and not re.search(r"\b(?:joke|riddle|poem|hello)\b", q.lower())
        self.remember("general", q=q, level=level, long=long, offer="deeper" if more or on["more"] else "", answer=said, heard=[*on["heard"], said], depth=on["depth"])
        return {"said": (f"{notice} {said}" if notice else manner.sir(said)) + (f" {self.say('deeper')}" if more else ""), "by": by, "sources": [{**p, "by": NAMED.get(by.split("-")[0], "")} for p in pages]}

    # ---------------------------------------------------------------- which one

    def row(self, kind: str) -> List[Dict[str, Any]]:
        """The last list that was read out: "the second one" counts from there, also after one of them was opened."""
        return next((x["about"] for x in reversed(self.turns) if len(x["about"]) > 1 and x["about"][0]["kind"] == kind), [])

    def articles(self) -> Dict[str, Dict[str, Any]]:
        """Every article that is known here, by its address."""
        out: Dict[str, Dict[str, Any]] = {}
        for s in PAPERS:
            for i in self.store.items(s, most=120):
                if link(i["url"]):
                    out[i["url"]] = {"kind": "article", "id": i["url"], "url": i["url"], "title": i["title"], "from": i["extra"].get("from") or {"xtech": "Army xTech", "rules": "Federal Register"}.get(s, ""), "site": i["extra"].get("site", ""), "at": i["at"], "source": s, "rank": i["extra"].get("rank", 99)}
        for n in self.private.prices.shelf.all("SELECT * FROM news ORDER BY at DESC LIMIT 300"):
            if link(n["url"]):
                out.setdefault(n["url"], {"kind": "article", "id": n["url"], "url": n["url"], "title": n["title"], "from": n["source"], "site": "", "at": n["at"], "source": "stocks", "symbol": n["symbol"], "rank": 99})
        return out

    def which(self, t: str, screen: Dict[str, str], then: str, **extra: Any) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
        """(the article, or what to ask back)"""
        known = self.articles()
        told = next((x for x in reversed(self.turns) if x["about"] and x["about"][0]["kind"] == "article"), None)
        near = told["about"] if told else []
        row = self.row("article")
        for w, n in NTH.items():
            if re.search(rf"\b{w}\b", t) and row and n < len(row) and not (w == "last" and re.search(r"last (?:night|week|month|year)", t)):
                return row[n], None
        words = content(t)
        if words:
            score = lambda a: sum(1 if w in (h := set(re.findall(r"[a-z0-9'&-]+", a["title"].lower()))) else 0.8 if any(len(w) > 3 and (x.startswith(w[:max(4, len(w) - 2)])) for x in h) else 0.6 if w in (a["from"] or "").lower().split() else 0 for w in words)  # noqa: E731
            for pool in (near, list(known.values())):
                best = sorted(((score(a), a) for a in pool), key=lambda x: (-x[0], -(x[1]["at"] or 0)))
                if best and best[0][0] >= max(0.8, 0.5 * len(words)):
                    top = [a for s, a in best if s >= best[0][0] - 0.01]
                    if len(top) == 1 or best[0][0] >= 3:
                        return top[0], None
                    return None, self.choose(top[:3], then, **extra)
            return None, None
        if screen.get("article") in known:
            return known[screen["article"]], None
        if len(near) == 1 or told and told.get("read"):
            return near[0], None
        if near:
            return None, self.choose(near[:3], then, **extra)
        seen = [a for a in known.values() if a["source"] == "stocks" and a.get("symbol") == screen.get("symbol")] if screen.get("symbol") else self.shown() if screen.get("list") else []
        if len(seen) == 1:
            return seen[0], None
        return (None, self.choose(seen[:3], then, **extra)) if seen else (None, None)

    def shown(self) -> List[Dict[str, Any]]:
        """The headlines as the bell and the brief list them."""
        now = time.time()
        return [a for s in ("near_news", "topics") for a in sorted((a for a in self.articles().values() if a["source"] == s and (a["at"] or 0) > now - DAY), key=lambda a: a["rank"])[:2]]

    def choose(self, options: List[Dict[str, Any]], then: str, **extra: Any) -> Dict[str, Any]:
        self.remember("which", options, options=options, then=then, extra=extra)
        nth = ["First", "second", "third"]
        return {"said": self.say("which", list=", ".join(f"{'the ' if n else ''}{nth[n] if n else 'The first'}: {short(o['title'], 7)}" for n, o in enumerate(options)) + "?"), "sources": [self.card(o) for o in options]}

    @staticmethod
    def card(a: Dict[str, Any]) -> Dict[str, Any]:
        return {"title": a["title"], "url": a.get("url", ""), "from": a.get("from", ""), "at": a.get("at"), "entry": a["id"] if a["kind"] == "entry" else ""}

    def entries(self) -> List[Dict[str, Any]]:
        return [{"kind": "entry", "id": e["id"], "title": e["title"], "at": e["at"], "needs": e["extra"].get("rating") == "needs_you", "from": str(e["extra"].get("agent") or "").title()} for e in self.store.items("merlin", most=500)]

    def entry(self, t: str, screen: Dict[str, str]) -> Optional[Dict[str, Any]]:
        all_ = self.entries()
        told = next((x["about"] for x in reversed(self.turns) if x["about"] and x["about"][0]["kind"] == "entry"), [])
        row = self.row("entry")
        for w, n in NTH.items():
            if re.search(rf"\b{w}\b", t) and row and n < len(row):
                return row[n]
        words = [w for w in content(t) if w not in ("submission", "result", "results", "latest", "newest")]
        if words:
            hits = sorted(((len(set(words) & set(re.findall(r"\w+", e["title"].lower()))), e["at"] or 0, n) for n, e in enumerate(all_)), reverse=True)
            if hits and hits[0][0]:
                return all_[hits[0][2]]
        if screen.get("entry"):
            return next((e for e in all_ if e["id"] == screen["entry"]), None)
        if re.search(r"\b(?:latest|newest|new|last)\b", t) and all_:
            return max(all_, key=lambda e: e["at"] or 0)
        return told[0] if told else None

    # ---------------------------------------------------------------- what he does

    def do_stop(self, t, screen):
        return {"do": {"stop": True}}

    def do_refuse(self, t, screen):
        self.remember("refuse")
        return {"said": self.say("refuse")}

    def do_advice(self, t, screen):
        self.remember("advice")
        return {"said": self.say("advice")}

    def do_hi(self, t, screen):
        return {"said": self.say("hi")}

    def do_fine(self, t, screen):
        return {"said": self.say("fine")}

    def do_thanks(self, t, screen):
        return {"said": self.say("thanks")}

    def do_again(self, t, screen):
        said = next((x["said"] for x in reversed(self.turns) if x["said"]), "")
        return {"said": said or self.say("unheard")}

    def do_clock(self, t, screen):
        now = datetime.now(self.zone())
        return {"said": manner.sir(f"It’s {spoken.clock(now)}, {now:%A}, {now:%B} {now.day}.")}

    def do_brief(self, t, screen):
        d = self.private.spoken({})
        self.was_told(d["about"])
        return {"who": "merlin", "said": d["text"], "sources": [self.card(a) for a in d["about"]]}

    def do_close(self, t, screen):
        return {"do": {"close": True}}

    def do_open_board(self, t, screen, board=""):
        self.remember("open")
        if board == "vault":
            return {"said": self.say("vault"), "do": {} if screen.get("vault") else {"open": "vault"}}
        return {"said": self.say("opened"), "do": {"open": board}}

    def do_open_article(self, t, screen, item=None):
        a, ask = (item, None) if item else self.which(t, screen, "open_article")
        if not a:
            return ask or {"said": self.say("no_article")}
        self.remember("open", [a])
        return {"said": self.say("opened"), "sources": [self.card(a)], "links": True}  # it opens with a click, so the link is shown even without captions

    def do_open_entry(self, t, screen):
        e = self.entry(t, screen)
        if not e:
            return {"said": self.say("no_entry")}
        self.remember("entry", [e])
        return {"said": self.say("opened"), "do": {"entry": e["id"]}}

    def do_read_entry(self, t, screen):
        e = self.entry(t, screen)
        if not e:
            return {"said": self.say("no_entry")}
        self.remember("entry", [e], heard=[self.text_of(e["id"], read=True)])  # the hall reads it out, see `aloud` there
        return {"do": {"read": e["id"]}}

    def do_simulation(self, t, screen):
        """Whether the solver is at work is known here; how it went is in the latest entry about it."""
        if on := machine.simulation():
            self.remember("simulation")
            return {"said": self.say("sim_on", name=on)}
        e = max((e for e in self.entries() if re.search(r"\b(?:simulations?|fluent|cfd|openfoam|mesh|solver)\b", e["title"].lower())), key=lambda e: e["at"] or 0, default=None)
        self.remember("entry", [e] if e else [])
        return {"said": self.say("sim_off") + (f" The latest entry on one is {spoken.whole(e['title'])}" if e else ""), "sources": [self.card(e)] if e else []}

    def do_theirs(self, name: str) -> Dict[str, Any]:
        shown = {"chatgpt": "ChatGPT"}.get(name, name.title())
        e = max((e for e in self.entries() if re.sub(r"[^a-z]", "", e["from"].lower()).startswith(name)), key=lambda e: e["at"] or 0, default=None)
        if not e:
            return {"said": self.say("none_theirs", name=shown)}
        self.remember("entry", [e])
        return {"said": self.say("their_latest", name=shown, title=spoken.whole(e["title"])), "sources": [self.card(e)]}

    def do_needs(self, t, screen):
        rows = [e for e in self.entries() if e["needs"]]
        self.remember("needs", rows[:5])
        n = len(rows)
        said = self.say("nothing_needs") if not n else self.say("one_need", first=spoken.whole(rows[0]["title"])) if n == 1 else self.say("needs", N=spoken.number(n).capitalize(), n=spoken.number(n), first=spoken.whole(rows[0]["title"]))
        return {"said": said, "sources": [self.card(e) for e in rows[:5]]}

    def zone(self):
        return ZoneInfo(self.cfg["zone"]) if self.cfg.get("zone") else datetime.now().astimezone().tzinfo

    def do_weather(self, t, screen):
        now, zone = time.time(), self.zone()
        today = datetime.fromtimestamp(now, zone).date()
        day, name = day_in(t, today)
        self.remember("weather")
        if day is None or day == today:
            said = spoken.weather(self.store, now)
            return {"said": self.wet(said or self.say("no_weather", day="today"), said)}
        days = [day] + ([day + timedelta(days=1)] if name == "this weekend" and day.weekday() == 5 else [])
        said = " ".join(x for d in days if (x := spoken.weather_on(self.store, d, zone, now, f"on {d:%A}" if name == "this weekend" else name if name.startswith(("t", "T")) and name != "Thursday" and name != "Tuesday" else f"on {name}")))
        return {"said": self.wet(said, said) if said else self.say("no_weather", day=name)}

    def wet(self, said: str, words: str) -> str:
        chance_ = max([int(x) for x in re.findall(r"(\d+) percent chance", words)] or [0])
        sure = re.search(r"\b(rain|showers|storms?|snow|sleet)\b", words) and "chance" not in words
        return manner.sir(f"{said} {self.say('umbrella')}" if chance_ >= 60 or sure else said)

    def do_calendar(self, t, screen):
        self.remember("calendar")
        if not self.private.keys.has("calendar"):
            return {"said": self.say("no_calendar")}
        now, zone = time.time(), self.zone()
        today = datetime.fromtimestamp(now, zone).date()
        day, name = day_in(t, today)
        rows = sorted((e for e in self.store.items("calendar") if e["extra"]["until"] > now), key=lambda e: (e["at"], e["extra"]["whole"]))
        when = lambda e: spoken.named(datetime.fromtimestamp(e["at"], zone).date(), today, "on ") + ("" if e["extra"]["whole"] else f" at {spoken.clock(datetime.fromtimestamp(e['at'], zone))}")  # noqa: E731
        if day is None:
            nxt = next((e for e in rows if not e["extra"]["whole"] and e["at"] > now - 900), None)
            whole = next((e for e in rows if e["extra"]["whole"]), None)
            e = min((x for x in (nxt, whole) if x), key=lambda x: x["at"], default=None)
            return {"said": self.say("next", title=e["title"].rstrip("."), when=when(e)) if e else self.say("calendar_clear", span="the next two weeks")}
        days = {day, day + timedelta(days=1)} if name == "this weekend" and day.weekday() == 5 else {day}
        on = [e for e in rows if any(datetime.fromtimestamp(e["at"], zone).date() <= d <= datetime.fromtimestamp(max(e["at"], e["extra"]["until"] - 1), zone).date() for d in days)]
        if not on:
            return {"said": self.say("calendar_clear", span=name)}
        list_ = "; ".join(f"{e['title'].rstrip('.')}, {'all day' if e['extra']['whole'] else 'at ' + spoken.clock(datetime.fromtimestamp(e['at'], zone))}" for e in on[:5])
        return {"said": f"{spoken.count(len(on), 'thing', 'things').capitalize()} {name if name[0] == 't' else 'on ' + name}, Sir: {list_}." + (f" And {len(on) - 5} more." if len(on) > 5 else "")}

    # ---- money: percentages and names, amounts only when the question asks for one

    def money(self) -> Optional[Dict[str, Any]]:
        m = sums.overview(self.private.bank.shelf, self.private.bank.env)
        return m if m["accounts"] else None

    def real(self, said: str) -> str:
        return manner.sir(said) if self.private.bank.env == "production" else f"{self.say('practice')} {said}"

    def held(self, t: str) -> Optional[Dict[str, Any]]:
        """A holding that is named: by its letters, as they were said, or by the first word of its name."""
        rows = stocks.holdings(self.private.bank.shelf, self.private.prices)["rows"]
        for r in rows:
            first = re.sub(r"[^\w ]", " ", (r["name"] or "").lower()).split()
            if first and len(first[0]) > 3 and first[0] not in spoken.GENERAL and re.search(rf"\b{re.escape(first[0])}(?:'s)?\b", t):
                return r
            if r["symbol"] and len(r["symbol"]) > 2 and re.search(rf"\b{re.escape(r['symbol'].lower())}\b", t):
                return r
        return None

    def lately_held(self, screen: Dict[str, str]) -> Optional[Dict[str, Any]]:
        """The share that was just talked about, or whose page is open: what "it" and "this stock" mean."""
        symbol = next((x["symbol"] for x in reversed(self.turns) if x.get("symbol")), "") or screen.get("symbol", "")
        return next((r for r in stocks.holdings(self.private.bank.shelf, self.private.prices)["rows"] if symbol and r["symbol"] == symbol), None)

    def do_future(self, t, screen, one=None):
        """"Will it rebound?" has no answer, so none is given: only what is known, all of it worked out here."""
        shelf, prices, now = self.private.bank.shelf, self.private.prices, time.time()
        if not one:
            self.remember("stocks")
            return {"said": self.say("no_odds") + " " + (self.do_stocks("my stocks over the last three months", screen)["said"] if stocks.holdings(shelf, prices)["rows"] else "")}
        own = stocks.holdings(shelf, prices)
        rows, name = [r for r in own["rows"] if r["symbol"] == one["symbol"]], spoken.plain_name(one["name"])
        value, cost = [r["value"] for r in rows], [r["cost"] for r in rows]
        said = []
        if None not in value and None not in cost and sum(cost) > 0 and sum(value) > 0:
            p = (sum(value) / sum(cost) - 1) * 100
            said.append(f"{name} is down {manner.percent(p)} since you bought it, so it has to rise {manner.percent((sum(cost) / sum(value) - 1) * 100)} for you to break even." if p <= -0.05 else f"{name} is up {manner.percent(p)} since you bought it, so you are past break-even." if p >= 0.05 else f"{name} is just where it was when you bought it.")
        else:
            said.append(f"I don’t know what you paid for {name}, so I can’t work out where you break even.")
        if not all(r["live"] for r in rows):
            said.append("That is on the broker’s last price, not today’s.")
        c = stocks.trend(prices, one["symbol"], "3m")
        if c.get("change") is not None:
            begun = date.fromisoformat(c["from"])
            index = c.get("index_change")
            when = "Over the last three months" if (date.today() - begun).days >= stocks.RANGES["3m"] - 5 else f"Since {begun:%B} {begun.day}"
            said.append(f"{when} it is {'up' if c['change'] >= 0 else 'down'} {manner.percent(c['change'])}" + (f", and the S&P is {'up' if index >= 0 else 'down'} {manner.percent(index)}." if index is not None else "."))
        if own["total"] and None not in value:
            said.append(f"It makes up {manner.percent(sum(value) / own['total'] * 100)} of your portfolio.")
        news = spoken.about(prices, one, now)[:2]
        items = [{"kind": "article", "id": n["url"], "url": n["url"], "title": n["title"], "from": n["source"], "site": "", "at": n["at"], "source": "stocks", "symbol": one["symbol"], "rank": 0} for n in news if link(n["url"])]
        said += [spoken.quote(n["from"], n["title"], "" if k else "In the news") for k, n in enumerate(items)] or ["I have no news on it from the last week."]
        self.remember("stocks", items, symbol=one["symbol"])
        return {"said": self.real(f"{self.say('no_odds')} {' '.join(said)}"), "sources": [self.card(a) for a in items]}

    def do_stocks(self, t, screen):
        shelf, prices, now = self.private.bank.shelf, self.private.prices, time.time()
        self.private._soon()
        part = stocks.parts(shelf)
        if not part:
            return {"said": self.say("no_accounts")}
        self.remember("stocks")
        id_ = "retirement" if re.search(r"\b(roth|ira|retirement)\b", t) and "retirement" in part else next(iter(part))
        who, span, one = part[id_]["accounts"], span_in(t), self.held(t)
        if one and one["symbol"]:
            self.turns[-1]["symbol"] = one["symbol"]
            return {"said": self.real(self.one_stock(one, span, now))}
        if re.search(r"\b(movers?|winners?|losers?|moved (?:the )?most|best|worst)\b", t):
            said = spoken.stock(shelf, prices, now, self.who, fresh=True)
            return {"said": self.real(said) if said else self.say("no_stocks", why="there are no fresh prices.")}
        if span == "day":
            return {"said": self.real(self.today(who, now))}
        p = stocks.performance(shelf, prices, span, who)
        if p.get("missing"):
            return {"said": self.say("no_stocks", why=p["missing"])}
        own, why, said = stocks.holdings(shelf, prices, who), "", SPANS[span]
        late = (date.today() - date.fromisoformat(p["days"][-1])).days
        gap = sum(r["share"] or 0 for r in own["rows"] if r["name"] in p["left_out"] or r["symbol"] in p["left_out"])
        unknown = any((r["name"] in p["left_out"] or r["symbol"] in p["left_out"]) and r["share"] is None for r in own["rows"])
        begun = (date.today() - date.fromisoformat(p["from"])).days
        if p["broken"]:
            said = f"since {date.fromisoformat(p['from']):%B} {int(p['from'][-2:])}" if span == "all" or begun < stocks.RANGES[span] - 5 else said
            why = "my trades don’t go back to the beginning" if span == "all" or begun < stocks.RANGES[span] - 5 else ""
        elif span not in ("all",) and begun < stocks.RANGES[span] - 5:
            said = "since you started"
        if late > 5:
            why = f"my last prices are {late} days old"
        elif gap >= 5 or unknown:
            why = "I have no prices for part of what you hold"
        end = manner.stocks(self.who, p["change"], p["index_change"], span, said, why)
        return {"said": self.real(end + (" That leaves out what has no daily price." if gap and not why else ""))}

    def today(self, who: set, now: float) -> str:
        shelf, prices = self.private.bank.shelf, self.private.prices
        rows = [r for r in stocks.holdings(shelf, prices, who)["rows"] if r["kind"] in ("stock", "fund")]
        live = [r for r in rows if r["today"] is not None and r["value"]]
        if not live:
            return self.say("no_stocks", why="there are no fresh prices.")
        at = max(r["price_at"] for r in live)
        same = [r for r in live if stocks.ny(r["price_at"]).date() == stocks.ny(at).date()]
        was = sum(r["value"] - r["today"] for r in same)
        change = sum(r["today"] for r in same) / was * 100 if was else 0.0
        spy = prices.shelf.one("SELECT * FROM quotes WHERE symbol=?", stocks.INDEX)
        index = (spy["price"] / spy["before"] - 1) * 100 if spy and spy["before"] and stocks.ny(spy["at"]).date() == stocks.ny(at).date() else None
        day, here = stocks.ny(at).date(), stocks.ny(now).date()
        said = "so far today" if day == here and stocks.trading(now) else spoken.named(day, here) if (here - day).days <= 1 else f"on {day:%A}"
        rest = sum(r["value"] or 0 for r in rows if r not in same)
        old = (here - day).days > 5
        why = "my last prices are days old" if old else "I have no fresh prices for part of what you hold" if rest > 0.05 * (was + rest) or any(r["value"] is None for r in rows) else ""
        best = max(same, key=lambda r: abs(r["today_percent"]))
        end = manner.stocks(self.who, change, index, "day", said, why)
        return end + (f" {spoken.plain_name(best['name'])} moved the most, {'up' if best['today_percent'] > 0 else 'down'} {manner.percent(best['today_percent'])}." if len(same) > 1 and abs(best["today_percent"]) >= 1 and not why else "")

    def one_stock(self, r: Dict[str, Any], span: str, now: float) -> str:
        name = spoken.plain_name(r["name"])
        if span == "day":
            if not r["live"] or r["today_percent"] is None:
                return self.say("no_stocks", why=f"there’s no fresh price for {name}.")
            day, here = stocks.ny(r["price_at"]).date(), stocks.ny(now).date()
            when = "so far today" if day == here and stocks.trading(now) else spoken.named(day, here) if (here - day).days <= 1 else f"on {day:%A}"
            n = spoken.why(self.private.prices, r, now) if abs(r["today_percent"]) >= 1 else None
            return f"{name} is {'up' if r['today_percent'] >= 0 else 'down'} {manner.percent(r['today_percent'])} {when}." + (f" {spoken.quote(n['source'], n['title'])}" if n else "")
        c = stocks.trend(self.private.prices, r["symbol"], "1y" if span == "all" else span)
        if c.get("change") is None:
            return self.say("no_stocks", why=f"there are no daily prices for {name} yet.")
        index = c.get("index_change")
        return f"{name} is {'up' if c['change'] >= 0 else 'down'} {manner.percent(c['change'])} {SPANS['1y' if span == 'all' else span]}" + (f", and the S&P is {'up' if index >= 0 else 'down'} {manner.percent(index)}." if index is not None else ".")

    def do_spending(self, t, screen):
        m, shelf, today = self.money(), self.private.bank.shelf, date.today()
        if not m:
            return {"said": self.say("no_accounts")}
        self.remember("spending")
        amount, inward = re.search(r"\bhow much\b|\bamount\b|\bin total\b", t), re.search(r"\b(income|earn(?:ed)?|make|made|come in|came in|money in)\b", t)
        if "subscription" in t:
            its = [s for s in m["subscriptions"] if sums.counted(s)]
            n = len(its)
            return {"said": self.real((f"You have {spoken.count(n, 'subscription', 'subscriptions')}" if n else "I see no subscriptions") + (f", about {usd(m['subscriptions_monthly'])} a month." if amount and n else ".") + (f" {', '.join(s['name'] for s in its[:4])}{' and others' if n > 4 else ''}." if n else ""))}
        kind, day, name = ("day", today - timedelta(days=1), "yesterday") if "yesterday" in t else ("day", today, "today") if re.search(r"\btoday\b", t) else ("month", today.replace(day=1) - timedelta(days=1), "last month") if "last month" in t and "this month" not in t else ("month", today, "this month") if "month" in t else ("week", today - timedelta(days=7), "last week") if "last week" in t and "this week" not in t else ("week", today, "this week")
        r = sums.report(shelf, kind, day)
        if amount:
            return {"said": self.real(f"{'You had ' + usd(r['money_in']) + ' come in' if inward else 'You spent ' + usd(r['net_spent'])} {name}.")}
        if inward:
            return {"said": self.real(f"Money {'came in' if r['money_in'] > 0 else 'hasn’t come in'} {name}. Ask how much if you want the figure.")}
        if r["before"] and r["before"]["net_spent"] > 0 and r["net_spent"] >= 0:
            p = (r["net_spent"] / r["before"]["net_spent"] - 1) * 100
            than = {"day": "the day before", "week": "the week before, up to the same day", "month": "the month before, up to the same day"}[kind]
            return {"said": self.real(f"You’ve spent {'about as much' if abs(p) < 5 else manner.percent(p) + (' more' if p > 0 else ' less')} {name} {'as' if abs(p) < 5 else 'than'} {than}.")}
        return {"said": self.real(spoken.money(shelf, self.private.bank.env, today, plain=True))}

    def do_worth(self, t, screen):
        m = self.money()
        if not m:
            return {"said": self.say("no_accounts")}
        self.remember("worth")
        kind = next((k for k in ("checking", "savings", "roth") if k in t), "")
        if kind or re.search(r"\bbalances?\b|\bhow much is in\b", t):
            rows = [a for a in m["accounts"] if a["current"] is not None and a["type"] in ("depository", "investment", "brokerage") and (not kind or a["subtype"] == kind)]
            if kind and rows:
                return {"said": self.real(f"Your {'Roth IRA' if kind == 'roth' else kind} {'accounts hold' if len(rows) > 1 else 'account holds'} {usd(sum(a['current'] for a in rows))}.")}
        w = m["worth"]
        return {"said": self.real(f"Your net worth is {usd(w['net'])}." + (" Not everything could be counted." if w.get("left_out") else ""))}

    def do_bills(self, t, screen):
        m, today = self.money(), date.today()
        if not m:
            return {"said": self.say("no_accounts")}
        self.remember("bills")
        late = [b for b in m["bills"] if b["overdue"]]
        soon = [b for b in m["bills"] if b["day"] and not b["overdue"] and date.fromisoformat(b["day"]) <= today + timedelta(days=31)]
        amount = re.search(r"\bhow much\b", t)
        said = [self.say("overdue", what=spoken.count(len(late), "bill looks", "bills look").capitalize())] if late else []
        if soon:
            said.append("; ".join(f"{b['name']} is due {spoken.named(date.fromisoformat(b['day']), today, 'on ')}" + (f", {usd(b['amount'])}" if amount and b["amount"] else "") for b in soon[:4]) + ".")
        return {"said": self.real(" ".join(said) or self.say("no_bills"))}

    def do_debt(self, t, screen):
        m, today = self.money(), date.today()
        if not m:
            return {"said": self.say("no_accounts")}
        self.remember("debt")
        under = [a for a in m["accounts"] if a["type"] == "depository" and (a["current"] or 0) < 0]
        owed = [a for a in m["accounts"] if a["type"] in ("credit", "loan") and (a["current"] or 0) > 0]
        late = [b for b in m["bills"] if b["overdue"]]
        said = [self.say("overdrawn")] if under else []
        if late:
            said.append(self.say("overdue", what=spoken.count(len(late), "bill looks", "bills look").capitalize()))
        if owed:
            due = min((b for b in m["bills"] if b["day"] and not b["overdue"]), key=lambda b: b["day"], default=None)
            said.append(self.say("owing", n=spoken.count(len(owed), "account", "accounts") + (f", {usd(sum(a['current'] for a in owed))} in all" if re.search(r"\bhow much\b", t) else ""), next=f"The next payment is due {spoken.named(date.fromisoformat(due['day']), today, 'on ')}." if due else "Nothing is due soon that I know of."))
        return {"said": self.real(" ".join(said) or self.say("no_debt"))}

    # ---- articles

    def do_news(self, t, screen):
        now, known = time.time(), self.articles()
        words = [w for w in content(t) if w not in ("going", "happening", "today", "any", "there", "around", "here", "near", "local", "world", "anything", "some")]
        rows = sorted((a for a in known.values() if (a["at"] or 0) > now - 2 * DAY), key=lambda a: (a["rank"], -(a["at"] or 0)))
        if re.search(r"\b(local|near|around here|town)\b", t):
            rows = [a for a in rows if a["source"] == "near_news"]
        elif words:
            rows = [a for a in rows if any(w in a["title"].lower() for w in words)] or ([] if len(words) < 3 else rows)
        else:
            by: Dict[str, List[Dict[str, Any]]] = {}
            for a in rows:
                by.setdefault(a["source"], []).append(a)
            rows = [v[n] for n in range(3) for s in ("near_news", "topics", "news") if len(v := by.get(s, [])) > n]
        rows = rows[:3]
        if not rows:
            return self.general(self.heard, level="live") if words and self.heard else {"said": self.say("no_news")}
        self.remember("news", rows)
        return {"said": " ".join(spoken.quote(a["from"], a["title"], lead) for a, lead in zip(rows, ("", "Then", "And"))), "sources": [self.card(a) for a in rows]}

    def do_expand(self, t, screen, item=None):
        a, ask = (item, None) if item else self.which(t, screen, "expand")
        if not a:
            return ask or ({"said": self.say("no_article")} if re.search(r"\b(?:it|that|this|article|story|headline|piece|first|second|third|last)\b", t) else self.general(self.heard))
        return self.soon(self.say("reading"), lambda: self.explained(a))

    def explained(self, a: Dict[str, Any]) -> Dict[str, Any]:
        cards = [self.card(a)]
        try:
            got = article.read(a)
        except article.NotRead as e:
            self.remember("expand", [a])
            return {"said": self.say("not_loaded", why=e), "sources": cards}
        cards = [{**self.card(a), "url": got["url"], "from": got["site"] or a["from"], "at": a["at"], "day": got["day"]}]
        self.remember("expand", [a], read=got, told=[])
        lead = f"{got['site'] or a['from']}{', ' + spoken.named(date.fromisoformat(got['day']), date.today()) if got['day'] else ''}. " if got["site"] or a["from"] else ""
        brain = brains.smart(self.cfg, self.brain)
        try:
            if brain is None or not brains.here(brain) and a["source"] not in PUBLIC:
                raise brains.Unavailable("")
            said = article.explain(brain, self.who, got)
        except brains.Unavailable as e:
            first = " ".join(re.split(r"(?<=[.!?])\s+", got["text"].replace("\n", " "))[:2])[:420]
            return {"said": f"{self.say(getattr(e, 'line', 'no_brain'))} {self.say('opens_with', text=first)}", "sources": cards}
        if not said:
            return {"said": self.say("no_sum"), "sources": cards}
        self.turns[-1]["told"] = [said]
        return {"said": lead + said, "sources": cards}

    def do_more(self, t, screen, question=""):
        last = next((x for x in reversed(self.turns) if x.get("read")), None) if question else None
        last = last or next((x for x in reversed(self.turns) if x.get("read") or x["about"] and (not question or x["about"][0]["kind"] == "article")), None)
        if not last:
            return {"said": self.say("that_is_all" if self.topic() else "unheard")}
        if last.get("read"):
            return self.soon(self.say("thinking"), lambda: self.further(last, question))
        if last["about"][0]["kind"] == "article":
            return self.do_expand("that", screen)
        if last["act"] == "needs" and len(last["about"]) > 1:
            rest = last["about"][1:5]
            self.remember("entry", last["about"], heard=[last["said"]])  # asked once more, he goes into the first one
            return {"said": f"Then there’s this, Sir: {'; '.join(short(e['title'], 14) for e in rest)}.", "sources": [self.card(e) for e in rest]}
        if last["about"][0]["kind"] != "entry":
            return {"said": self.say("that_is_all")}
        return self.at_once(lambda: self.entry_further(last))

    def further(self, last: Dict[str, Any], question: str) -> Dict[str, Any]:
        got, a = last["read"], last["about"][0]
        cards = [{**self.card(a), "url": got["url"], "day": got["day"]}]
        brain = brains.smart(self.cfg, self.brain)
        try:
            if brain is None or not brains.here(brain) and a["source"] not in PUBLIC:
                raise brains.Unavailable("")
            last["depth"] = last.get("depth", 0) + (not question)
            said = article.ask(brain, self.who, got, question, last["told"]) if question else article.deeper(brain, self.who, got["title"], got["text"], last["told"], last["depth"])
        except brains.Unavailable as e:
            return {"said": self.say(getattr(e, "line", "no_brain")), "sources": cards}
        if said:
            last["told"].append(said)
            last["at"] = time.time()
        return {"said": said or (self.say("no_sum") if question else self.say("no_more_article")), "sources": cards}

    def text_of(self, id_: str, read: bool = False) -> str:
        """What is kept here of an entry. `read`: only what the hall reads out, so neither its figures one by one nor what it assumes."""
        text = next((x["text"] for x in self.store.items("merlin", most=500) if x["id"] == id_), "")
        return " ".join(s for s in re.split(r"(?<=[.!?])\s+", text) if not re.match(r"(?:Next|It assumes): |[^.:]{2,60}: -?[\d.,]+ ?\S{0,12}\.$", s)) if read else text

    def entry_further(self, last: Dict[str, Any]) -> Dict[str, Any]:
        """The next level of one of the owner's entries: first what it holds that wasn't told, then the earlier ones on the same subject. All of it stays on this computer."""
        rows, offered = {e["id"]: e for e in self.entries()}, last.get("offer") == "entry"
        first, heard, depth = last["about"][0], list(last.get("heard") or [last["said"]]), last.get("depth", 0) + 1
        gone = [*last.get("gone", []), first["id"]]  # the entries he has been through
        near = [rows[i["id"]] for i in self.store.find(first["title"], 8, ("merlin",)) if i["id"] in rows and i["id"] != first["id"]]
        older = [e for e in near if e["id"] not in gone and (e["at"] or 0) <= (rows.get(first["id"], first).get("at") or 0)][:2] if not offered else []
        brain = brains.smart(self.cfg, self.brain)
        try:
            if brain is None or not brains.may_see(self.cfg, brain, True):
                raise brains.Unavailable("")
            for e in [first, *older]:
                if said := article.deeper(brain, self.who, e["title"], self.text_of(e["id"]), heard, depth, 1800):
                    self.remember("entry", last["about"], heard=[*heard, said], depth=depth, gone=last.get("gone", []))
                    lead = self.say("earlier", day=spoken.named(datetime.fromtimestamp(e["at"]).date(), date.today())) + " " if e is not first and e["at"] else ""
                    return {"said": lead + said, "sources": [self.card(e)]}
        except brains.Unavailable as e:
            return {"said": self.say(getattr(e, "line", "no_brain")), "sources": [self.card(first)]}
        gone += [e["id"] for e in older]
        other = next((e for e in near if e["id"] not in gone), None)
        if not other:
            return {"said": self.say("that_is_all"), "sources": [self.card(first)]}
        self.remember("entry", [other], heard=heard, offer="entry", gone=gone)
        return {"said": self.say("no_more_entry", angle=spoken.whole(other["title"])), "sources": [self.card(other)]}

    def do_expert(self, t, screen, item=None):
        """The only thing here that leaves this computer: the address of one public article and the words of this question."""
        question = re.sub(r"^[,:. ]*(?:and |about (?:it|that|this)[,:. ]*)?", "", re.sub(r"\b(?:please )?(?:think (?:a lot |much |way )?harder|ask gemini|use gemini|(?:ask )?(?:the )?expert)\b", "", t)).strip(" ,.:")
        last = next((x for x in reversed(self.turns) if x["about"] and x["about"][0]["kind"] == "article"), None)
        a = item or (last["about"][0] if last and (last.get("read") or len(last["about"]) == 1) else self.articles().get(screen.get("article", "")))
        if not a and content(question):
            a, _ = self.which(question, screen, "expert")
        if not a or not self.cfg["brain"].get("expert"):
            return {"said": self.say("gemini_only_articles")}
        if a["source"] not in PUBLIC or self.private.secret_in(question):
            return {"said": self.say("gemini_private")}
        url = (last or {}).get("read", {}).get("url", "") if last and last["about"][0]["id"] == a["id"] else ""
        return self.soon(self.say("gemini"), lambda: self.sent(a, url, question or "Explain this article: what happened, why it matters and what is unclear."), first=True)

    def sent(self, a: Dict[str, Any], url: str, question: str) -> Dict[str, Any]:
        try:
            url = url or article.find(a)
        except article.NotRead as e:
            return {"said": self.say("not_loaded", why=e), "sources": [self.card(a)]}
        code, r = self.private.ask_expert(url, question)
        cards = [{**self.card(a), "url": url, "by": "Gemini" if code == 200 else ""}]
        if code != 200:
            return {"said": str(r.get("detail") or "Gemini didn’t answer."), "sources": cards}
        said = article.checked(r["answer"], f"{a['title']} {r['text']}")
        self.remember("expand", [a], read={"title": a["title"], "site": a["from"], "day": "", "url": url, "text": r["text"]}, told=[said])
        return {"said": said or self.say("no_sum"), "sources": cards}

    # ---- the reading list: kept encrypted with the rest

    def saved(self) -> List[Dict[str, Any]]:
        return self.private.home.note("later") or []

    def do_save(self, t, screen, item=None):
        a, ask = (item, None) if item else self.which(re.sub(r"\b(save|keep|bookmark|remember|add|list|reading)\b", "", t), screen, "save")
        if not a:
            return ask or {"said": self.say("no_article")}
        rows = self.saved()
        if any(r["url"] == a["url"] for r in rows):
            return {"said": self.say("already")}
        if len(rows) >= LATER:
            return {"said": self.say("list_full")}
        self.private.home.note("later", [{"title": a["title"], "url": a["url"], "from": a["from"], "at": time.time()}, *rows])
        self.remember("save", [a])
        return {"said": self.say("saved"), "sources": [self.card(a)]}

    def do_saved_list(self, t, screen):
        known = self.articles()
        rows = [known.get(r["url"]) or {"kind": "article", "id": r["url"], "url": r["url"], "title": r["title"], "from": r["from"], "site": "", "at": r["at"], "source": "saved", "rank": 0} for r in self.saved()]
        if not rows:
            return {"said": self.say("list_empty")}
        self.remember("saved", rows[:5])
        return {"said": f"{spoken.count(len(rows), 'article', 'articles').capitalize()} on your list, Sir. " + " ".join(f"{spoken.whole(short(r['title'], 12))}" for r in rows[:3]), "sources": [self.card(r) for r in rows[:5]]}

    # ---- anything else: the notes that were collected, with the sources shown

    def do_question(self, t, screen, text="") -> Optional[Dict[str, Any]]:
        """Nothing when no note answers it."""
        a = write.answer(self.cfg, self.store, brains.quick(self.cfg, self.brain), text or t, f"{manner.STYLE[self.who]} {manner.EAR}", stay=brains.STAY)
        cards = [{"title": n["title"], "url": n["url"], "from": n["source"], "at": n["at"], "entry": n["entry"]} for n in a["notes"][:4]]
        if not a["notes"] or re.search(r"\b(?:notes?|entries|entry)\b[^.]{0,40}\b(?:do(?:es)? not|don['’]t|doesn['’]t|did not|didn['’]t|contains? no|provides? no|says? nothing)\b|\bno (?:information|mention|details?)\b", re.split(r"(?<=[.!?])\s", a["answer"])[0]):
            return None
        self.remember("question", [{"kind": "entry", "id": n["entry"], "title": n["title"], "at": n["at"], "from": n["source"]} for n in a["notes"][:4] if n["entry"]])
        said = re.sub(r"\s*\[\d+\]", "", a["answer"]).strip()
        if not said:
            return {"said": f"{self.say(a['busy'])} {self.say('found')}" if a.get("busy") else self.say("found"), "sources": cards}
        return {"said": said, "sources": cards}


def usd(c: int) -> str:
    return "nothing" if c == 0 else f"{'minus ' if c < 0 else ''}{abs(c) // 100:,} dollars" + (f" and {abs(c) % 100} cents" if abs(c) % 100 and abs(c) < 100_000 else "")
