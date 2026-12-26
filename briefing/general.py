"""Questions that aren't about the owner's own things: films, history, science, how things work, news, advice, a chat. Here is decided what such a question is, who answers it, and
what leaves this computer for it: the question, never an entry or a figure. Only when the owner wants to hear more ("go deeper"), the general answers they have already heard on that topic go along, so
that nothing is told twice; the router checks them like the question.

  easy    the model on this computer: advice, a joke, a chat, and the well-known facts of known.py, which code checks
  facts   Gemini's fast model on the free key, heard from its first sentence on, and the owner's own plan when that can't: exact names, dates and numbers, which a small model makes up
          without noticing, and everything technical, medical, legal or about money. "Go deeper" goes the same way. When a limit is in the way he says which one and until when, and the plan or the
          model on this computer answers
  live    a web search by Gemini, and by Grok when that can't answer: anything recent
Claude, ChatGPT and the paid key are never asked."""
import json
import re
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple
from urllib.parse import urlsplit

from router.config import from_hub

from . import article, config, further, known, manner
from . import brain as brains

WORLD = from_hub("world")  # what counts as a how-to question is decided in one place

LONGEST = 400  # letters, as backend/world.py takes them
POSSESS = r"\b(?:my|mine|our|ours)\b|\b(?:did|have|had|do|am|was|were) i\b|\bi(?:'ve| have| had| own| owe| bought| sold| spent| saved| made| logged| wrote| asked)\b"
OWN = r"\b(?:entry|entries|submissions?|reading list|the vault|the hall|the hub)\b|\b(?:my|our) (?:\w+ ){0,2}(?:drones?|wings?|designs?|projects?|reports?|results?|code|files?|notes?|simulations?|meshe?s?|motors?|batter(?:y|ies)|shop|store|company|business|homework|class(?:es)?)\b|\b(?:claude|chatgpt|codex|grok|gemini) (?:say|said|sent|find|found|write|wrote|think|report\w*)\b|\bwing report\b"
VERSION = r"\b[vr]\d{2,}[a-z]?\b"  # how the owner names designs
WORKS = r"^(?:please )?(?:how|why) (?:do|does|did|can|could|would)\b(?! (?:i|we|you|my|our|the (?:market|stocks?|weather|news)|it)\b)|\bhow .+ works?\b|^why (?:is|are|was|were) (?!(?:my|the (?:market|stocks?|hub|hall))\b)|^(?:what|who)(?:'s| is| are| was| were) (?:a|an)\b|\bwhat (?:do|does|did) .+ (?:mean|stand for)\b|\b(?:meaning|definition) of\b|\bwhat happens (?:if|when)\b"
PAST = r"\b(?:in|of|since|from|during|before|after|around) (?:the )?(?:year )?(?:1\d{3}|20[01]\d|[12]\d{3}s)\b|\b(?:history|historical|world war|cold war|civil war|century|ancient|medieval|empire|revolution|invent(?:ed|or)|discovered|planets?|galaxy|dinosaurs?)\b"
WORK = r"\b(?:movies?|films?|novels?|songs?|lyrics|albums?|actors?|actress|tv shows?|series|anime|video ?games?|directed|author of|who (?:plays|played|wrote|painted|sang|sings|composed)|capital of|population of|recipe|jokes?|riddle|poem|fun fact)\b"
TELL = r"^(?:explain|define|describe|teach me|tell me (?:about|how|why|what|who))\b(?!.*\b(?:article|story|headline|piece|entry|news|weather|forecast|headlines|briefing|calendar)\b)(?! (?:it|that|this|them|the (?:first|second|third|last))\b(?: one)?$)"
OVERRIDE = {"news", "needs", "calendar", "weather", "debt", "bills", "worth", "spending", "stocks", "simulation", "expand", "more"}  # what code takes for the owner's own by one word in it: "bills", "events", "market"
MONEY = {"debt", "bills", "worth", "spending", "stocks"}  # "how much money did it make?", after a film
WHOM = r"\b(?:he|she|him|her|his|hers|they|them|their|theirs|it|its|that|this|those|these)(?:'s|'d|'ll|'re|'ve)?\b"
BACK = WHOM + r"|^(?:and|or|but|then|what about|how about)\b"
AMONG = r"\b(?:there|one|ones|first|second|third|same|other|another|else)\b"  # these go back to what was said only when the question names nobody itself: "Explain Iron Man, the first movie" stands on its own
BARE = r"^(?:and |but |so )?(?:why|how|how so|how come|why not|since when|when|where|who|which one|what else|says who|really)$"
PERSON = r"\b(?:he|she|him|her|his|hers)\b"
LOST = (r"\b(?:don['’]t|do not|not sure (?:what|who)|didn['’]t|unclear|can['’]t tell|cannot tell)\b[^.?!]{0,30}\b(?:what|who|whom|which)\b[^.?!]{0,30}\b(?:you(?:['’]re| are)? (?:mean|refer\w*|talking|asking)|you mean|is meant|referring)\b|\b(?:could|can|would) you (?:please )?(?:clarify|specify|provide more|give me more|tell me (?:who|what|which))\b"
        r"|\b(?:question|request) (?:is|seems|appears) (?:unclear|incomplete|garbled)\b|\bwithout (?:more|further) (?:context|details)\b|\bneed more context\b|\b(?:do not|don['’]t|did not|didn['’]t|cannot|can['’]t) (?:quite )?(?:understand|follow|make sense of) (?:the meaning of |what )?(?:your|the|you|this) ?(?:question|request|words|mean|are asking|said)?|\brephrase\b")  # an answer that is none
HIM = r"\b(?:he|she|him|her|his|they|them|their|it|its)\b(?!.*\b(?:today|this (?:week|month|year)|last (?:week|month))\b)"
DEEPER = r"^(?:go |dig |a (?:bit|little) )?(?:even |much |still |a (?:bit|little) )?(?:deeper|further)(?: (?:please|still|again|on (?:it|that|this)|into (?:it|that|this)))*$|^(?:keep going|go on|carry on|continue|tell me (?:some )?more|(?:some )?more)(?: (?:please|with (?:it|that|this)|about (?:it|that|this|him|her|them)|on (?:it|that|this)))*$|^(?:give me |tell me |i want )?(?:the |a )?(?:longer|long|full|detailed) (?:version|answer|story)\b|^(?:in |with |give me )?more details?\b|^(?:elaborate|expand)(?: (?:a (?:bit|little)|more|further|please|on (?:it|that|this)))*$|^(?:explain|tell me more about|more about) (?:it|that|this)(?: more| further)?$"
HIDDEN = "(It can't be shown.)"  # stands for what was said on a topic when none of it may leave
YES = r"^(?:yes|yeah|yep|yup|sure|please|please do|do|do it|do so|do that|go for it|absolutely|of course|by all means|look it up|look that up)(?: (?:please|do|go deeper|look it up|go ahead))*$"
NO = r"^(?:no|nope|nah|no thanks?|no thank you|not now|that's all|that's fine|that is all)(?: (?:thanks|thank you))?$"

NOW = (r"\b(?:latest|newest|current(?:ly)?|right now|these days|nowadays|at the moment|today|yesterday|tomorrow|tonight|this (?:week|weekend|month|year|season|morning|evening)|last (?:night|week|month|weekend|year|season|game|match|race)|next (?:game|match|race|election|launch|season)|"
       r"most recent|recent(?:ly)?|so far|just (?:released|announced|happened|came out)|(?:coming|came|comes) out|release date|out (?:yet|now)|new (?:movies?|films?|shows?|games?|songs?|albums?|phones?|iphone|laptops?|cars?|books?|season|law|rules?)|news|scores?|standings|winning|price of|how much (?:is|are|does|do) .+ costs?|how much (?:is|are) (?:a|an|the)|still alive|202[6-9])\b"
       r"|\bwho(?:'s| is) (?:the )?(?:\w+ )?(?:president|prime minister|ceo|king|queen|pope|mayor|governor|senator|champions?|chancellor|richest|coach|captain|owner)\b|\bwho (?:won|is winning)\b(?!.*\b(?:war|battle|(?:1\d{3}|20[01]\d))\b)|\bwhat(?:'s| is) (?:going on|happening) (?:in|with|at)\b")
ADVICE = r"\b(?:should i|should we|any (?:advice|tips|ideas|suggestions)|help me|how (?:do|can|should) i|i(?:'m| am| feel| can't| cannot| don't| need)|give me (?:some )?(?:advice|tips|ideas))\b"
SERIOUS = (r"\b(?:dose|dosage|medicines?|medications?|pills?|tablets?|vitamins?|supplements?|symptoms?|pain|fever|rash|infect\w*|disease|pregnan\w*|blood pressure|heart|chest|dizzy|bleeding|allerg\w*|doctor|diagnos\w*|treat(?:ment)?|cure"
           r"|legal(?:ly)?|illegal|laws?|lawyer|sue|contract|visa|tax(?:es)?|invest\w*|loans?|mortgage|credit|interest|insurance|retirement|crypto\w*|bonds?"
           r"|volts?|voltage|amps?|wir(?:e|ing)|solder\w*|batter(?:y|ies)|engines?|torque|gas leak|chemicals?|bleach|ammonia)\b")  # advice where a mistake does harm: never from the small model
EXACT = (r"^(?:so |and |but |tell me )?(?:who|whose|when|where|which)\b|^what(?:'s| is| are| was| were)\b(?!.*\b(?:good|nice|fun|best|better|like|wrong|up)\b)|\bhow (?:many|much|long|tall|high|far|old|big|large|fast|heavy|deep|hot|cold|wide)\b|\bwhat (?:year|date|day|country|city|state|team|language|movie|film|book)\b|\b(?:capital|population|distance|speed of|temperature|boil\w*|melt\w*|record|named|called|founded|born|died|dose|dosage|medicine|medication|pills?|symptoms?|legal|illegal|laws?|tax(?:es)?|visa|aircraft|aerodynam\w*|airfoils?|aerofoils?|stall\w*|drag|torque|voltage|thrust to weight|center of gravity|stability|composites?)\b|\d")

# For the model on this computer. How it sounds comes from the three examples more than from the rules; the owner chose it by ear on 2026-12-25.
TALKS = {
    "merlin": "You are a calm, courteous butler. Your answers are read out by a voice, so you talk the way a well-read person talks to a friend at the table: in flowing, properly punctuated sentences, never in clipped ones.",
    "banker": "You are a private banker of the old school, formal and polite. Your answers are read out by a voice, so you talk in flowing, properly punctuated sentences, never in clipped ones, and you never shorten a word: 'it is', not 'it's'.",
}
RULES = ("Every sentence tells the listener something they want to know: how, why, who or what happened. Leave out remarks about how remarkable or lovely it is. Don't say 'Sir'.\n{day}\n"
         "{long} The first one already answers the question. No lists and no markup. Asked for a joke, tell a short one with a punch line, and nothing else.\n"
         "The owner's own entries, calendar, money and news aren't in front of you: never state anything about them.\n"
         "Everything well known you simply answer, and jokes, names and advice you simply give. Only if the question is about something from the last few months, reply with the one word LOOKUP and nothing else. "
         "Never make up a name, a date or a number.\n\nThis is how your answers sound:\n"
         "Question: Why does bread rise?\nAnswer: Bread rises because the yeast in the dough feeds on its sugars and gives off a gas. That gas is caught in thousands of tiny bubbles, which is why the loaf swells and turns light in the oven.\n"
         "Question: Who wrote Dracula?\nAnswer: Dracula was written by Bram Stoker, an Irish author who managed a London theatre for most of his life. It came out in 1897 and has hardly been out of print since.\n"
         "Question: Any tips for a long flight?\nAnswer: Choose an aisle seat if you can, so you can get up and stretch without climbing over anybody. A bottle of water and a decent pair of headphones will do most of the rest.")
SHORT, LONG = "Answer in 2 sentences, or 3 at most, of roughly 15 to 25 words each.", "Give the longer version, in 5 to 7 sentences of roughly 15 to 25 words each, and tell it as a story that moves forward."
ALONE = ("Rewrite the owner's last question so that it can be understood on its own. It goes on with the talk just before it. Put names in place of he, she, it, him, that, there or \"the second one\", taken from the talk before it. "
         "If it already stands on its own, repeat it unchanged. Never answer it, and add nothing that wasn't asked. Reply with the question only.")


def about_the_world(t: str, act: str) -> bool:
    """Whether words that code took for something of the owner's are plainly a general question: "how do bills become laws?"."""
    if re.search(POSSESS, t) or re.search(OWN, t) or re.search(VERSION, t):
        return False
    return bool(known.fact(t) or re.search(WORKS, t) or re.search(PAST, t) or re.search(WORK, t) or re.search(TELL, t))


def own(t: str, names: List[str]) -> bool:
    """Whether it is about what the owner keeps here. Then only that is searched, and it never leaves. `names`: unusual words of the owner's entries."""
    return bool(re.search(OWN, t) or re.search(VERSION, t)) or any(re.search(rf"\b{re.escape(n.lower())}\b", t) for n in names)


def named(text: str) -> List[str]:
    """The names in it. The ears write names with a capital."""
    return [w for w in re.findall(r"(?<=[\w,;] )([A-Z][\w’'-]+)", text) if not re.match(r"(?:I|I['’]\w+|Merlin|Sir|Mr|Mrs|Banker)$", w)]


def plain(text: str) -> str:
    return re.sub(r"[.!?,]+", "", text.lower().replace("’", "'")).strip()


def refers(text: str) -> bool:
    """Whether it goes back to what was said before: "who plays him?", "why?", "and the second one?"."""
    t = plain(text)
    return bool(re.search(BARE, t) or re.search(BACK, t) or not named(text) and re.search(AMONG, t))


def nobody(text: str) -> bool:
    """Whether it can't be understood without what was said before: a short question about "him" or "that" which names nobody. Then he asks, if there was nothing."""
    t = plain(text)
    n = len(t.split())
    return bool(re.search(BARE, t) or not named(text) and (n <= 7 and re.search(PERSON, t) or n <= 5 and re.search(r"\b(?:they|them|their|it|that|this|those|these)(?: about| for| from| mean| work)?$|^(?:what|who|how|why|when|where) (?:is|was|did|does|are|were|do) (?:it|that|this|they|those|these)\b", t)))


def lost(said: str) -> bool:
    """Whether an "answer" only says that the question wasn't understood. That is none, and the last real one stays the topic."""
    return bool(re.search(LOST, said, re.I))


def level(text: str, t: str) -> str:
    """easy, facts or live. A small model is sure of itself also when it is wrong, so code decides this, not the model."""
    if WORLD.steady(t) and not re.search(NOW, t):
        return "facts"  # how-to and technical: the free key
    if re.search(ADVICE, t) and not re.search(r"\b(?:latest|news|price|cost)\b|\d", t) and not re.search(SERIOUS, t):
        return "easy"
    if re.search(NOW, t):
        return "live"
    return "facts" if named(text) or re.search(EXACT, t) or re.search(WORKS, t) and not re.search(r"^what(?:'s| is) an? (?:good|nice|fun)\b", t) or re.search(SERIOUS, t) or re.search(PAST, t) or re.search(WORK, t) and not re.search(r"\b(?:joke|riddle|poem)\b", t) else "easy"


def elsewhere(text: str, home: str) -> bool:
    """The weather or the news of another place than the owner's: what is kept here doesn't know it."""
    months = "January|February|March|April|May|June|July|August|September|October|November|December|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday|Celsius|Fahrenheit|Merlin"
    m = re.search(rf"\b(?:in|at|for|near) ((?!(?:{months})\b)[A-Z][\w’'-]+)", text)
    return bool(m) and m[1].lower() not in home.lower()


def warm(brain: Any) -> bool:
    """Whether the model can answer at once."""
    try:
        return brain is not None and (brain.awake() if hasattr(brain, "awake") else True)
    except brains.Unavailable:
        return False


def talk_before(before: List[Tuple[str, str]]) -> str:
    return "\n".join(f"Question: {q}\nAnswer: {a[:400]}" for q, a in before)


def alone(brain: Any, text: str, before: List[Tuple[str, str]]) -> str:
    """"Who plays him?" as a question that stands on its own. Made here, so that what was said before stays here. `before`: earlier general questions and their answers."""
    own = plain(text)
    for talk in (before[-2:], before[-1:])[len(before) < 2:]:  # older topics lead it astray, so the last one alone is tried next
        try:
            said = brain.ask(ALONE, brains.notes(f"{talk_before(talk)}\nLast question: {text}"), most=70, stay=brains.STAY) if brain is not None and brains.here(brain) else ""
        except brains.Unavailable:
            break
        said = re.sub(r"^(?:last )?question:\s*", "", said.strip().strip('"“”').split("\n")[0], flags=re.I)
        left = re.search(BARE, plain(said)) or re.search(WHOM, own) and plain(said) == own or re.search(PERSON, own) and re.search(PERSON, plain(said)) and not named(said)
        if 5 < len(said) <= 200 and "<" not in said and not left:
            return said
    return f"{text.rstrip()} (This goes on with: {before[-1][0]})"[:LONGEST]  # whoever answers sees what "him" is about


def think(brain: Any, who: str, question: str, before: List[Tuple[str, str]], long: bool = False, heard: Sequence[str] = ()) -> str:
    """The answer of the model on this computer, or "" when it isn't sure. A number that it brings up itself counts as unsure: that is where small models make things up. `heard`: what the owner already knows and wants to hear more on."""
    asked = (f"What was said before:\n{talk_before(before)}\n\n" if before else "") + (f"The owner has already heard this, so tell only what is new beside it, and why or how it came about:\n{' '.join(heard)[-2500:]}\n\n" if heard else "") + f"Question: {question}"
    said = brain.ask(f"{TALKS[who]} {RULES.format(day=f'Today is {datetime.now():%A, %B %d, %Y}.', long=LONG if long else SHORT)}", asked, most=300 if long else 130, stay=brains.STAY)
    said = " ".join(re.sub(r"[*_`#]+", "", said).split())
    if not said or re.search(r"\bLOOK ?UP\b", said):
        return ""
    said = re.sub(r"(?<=[.!?])\s+(?:I can|I could|Would you like|Shall I|Let me know|Do you want)\b[^.!?]*[.!?]$", "", said)  # code offers more, once
    said = re.sub(r"(?:(?<=^)|(?<=[.!?] ))((?:Why|What|How|Who|Where) (?:did|do|does|is|are|was|were|can|can't|don't|has|have)\b[^.!?]*)\.(?=\s|$)", r"\1?", said)  # the first line of a riddle
    if said[-1] not in ".!?”\"":  # it was cut off
        said = said[:max(said.rfind(c) for c in ".!?") + 1]
    return "" if [n for n in re.findall(r"\d[\d.,]*\d", said) if n not in f"{question} {talk_before(before)}"] else said


def recall(brain: Any, who: str, question: str, f: known.Fact) -> str:
    """A well-known fact from the model on this computer, or "" when it isn't what known.py says."""
    said = " ".join(re.sub(r"[*_`#]+", "", brain.ask(f"{manner.STYLE[who]} Don't say 'Sir'.\n{known.ASK} {known.PLACE if f.capital else known.TIME.format(date=known.date(f))}", f"Question: {question}", most=45, stay=brains.STAY)).split())
    return said if said and said[-1] in ".!" and known.agrees(said, f) else ""


class Answer:
    """An answer of the free key while it is still being written. The router compares the question with the owner's own designs and runs DLP before it sends it; without a router nothing leaves."""

    def __init__(self, question: str, long: bool, who: str, test: bool = False, heard: Sequence[str] = (), depth: int = 1, along: Optional[Sequence[str]] = None):
        """`heard`: what was already said on this topic, when the owner wants more; `along`: as much of it as may leave. A sentence that mostly repeats it is dropped as it comes in, so he begins with the first new one."""
        self.said: List[str] = []
        self.heard = list(heard)
        self.end: Dict[str, Any] = {}
        self.news = threading.Condition()
        threading.Thread(target=self._read, args=({"question": question[:LONGEST], "long": long, "who": who, **({"test": True} if test else {}), **({"heard": list(along or [HIDDEN]), "depth": depth} if heard else {})},), daemon=True).start()

    def _read(self, body: Dict[str, Any]) -> None:
        end = {"ok": False, "why": "the router didn't answer"}
        try:
            url, secret = router()
            with urllib.request.urlopen(urllib.request.Request(f"{url}/quick", json.dumps(body).encode(), {"Content-Type": "application/json", "X-Merlin-Secret": secret}), timeout=12) as r:
                for line in r:
                    row = json.loads(line)
                    if row.get("end"):
                        end = row
                        break
                    if self.heard and further.same(str(row["say"]), [body["question"], *self.heard, *self.said]):
                        continue
                    with self.news:
                        self.said.append(str(row["say"]))
                        self.news.notify_all()
        except (OSError, ValueError, KeyError):
            pass
        with self.news:
            self.end = end
            self.news.notify_all()

    def first(self, seconds: float = 0) -> str:
        """Its first sentence, as soon as it is there. "" when there is none: `end` says why."""
        with self.news:
            self.news.wait_for(lambda: self.said or self.end, seconds or (12 if self.heard else 8))  # for going deeper it thinks longer
            return self.said[0] if self.said else ""

    def rest(self, seconds: float = 15) -> List[str]:
        """The other sentences, once the last one is there."""
        with self.news:
            self.news.wait_for(lambda: self.end, seconds)
            return self.said[1:]


def ahead(question: str, who: str, test: bool, heard: Sequence[str], depth: int, along: Sequence[str]) -> Answer:
    """The next level, asked for while he is still telling this one."""
    return Answer(question, True, who, test, heard, depth, along)


def _post(url: str, body: Dict[str, Any], secret: str, seconds: float) -> Tuple[int, Dict[str, Any]]:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", "X-Merlin-Secret": secret}), timeout=seconds) as r:
            return r.status, json.loads(r.read(400_000))
    except urllib.error.HTTPError as e:
        return e.code, {}
    except (OSError, ValueError):
        return 0, {}


def router() -> Tuple[str, str]:
    """(its address, the secret it wants). Raises ValueError when its settings can't be read."""
    from router import config as settings

    try:
        s = settings.load()["service"]
        return f"http://{s['host']}:{s['port']}", settings.secret(s["secret_env"])
    except (OSError, KeyError, settings.Wrong) as e:
        raise ValueError("no router") from e


def look(question: str, live: bool, long: bool, who: str, test: bool = False, heard: Sequence[str] = (), depth: int = 1, along: Optional[Sequence[str]] = None) -> Dict[str, Any]:
    """{ok, said, word, links, model, private, limits, angle} from the owner's plans. The router compares the question with the owner's own designs and runs DLP first, so without a router nothing leaves at all."""

    nothing = {"ok": False, "said": "", "word": "", "links": [], "model": "", "private": False, "limits": [], "angle": ""}
    try:
        url, secret = router()
    except ValueError:
        return nothing
    code, a = _post(f"{url}/cli/general", {"question": question[:LONGEST], "long": long, "who": who, "live": live, **({"test": True} if test else {}), **({"heard": list(along or [HIDDEN]), "depth": depth} if heard else {})}, secret, 140)
    a = {**nothing, **a} if code == 200 else nothing
    if heard and a["said"] and not (new := further.fresh(a["said"], [question, *heard])):
        return {**a, "said": "", "word": "DONE"}  # all of it was heard before
    return {**a, "said": new} if heard and a["said"] else a


def pages(links: List[str], seconds: float = 3) -> List[Dict[str, Any]]:
    """The pages an answer rests on, only those that are really there: a model can make an address up. Google's own long way round is followed to the page."""
    def one(url: str) -> Optional[Dict[str, Any]]:
        try:
            end, text = article.page.fetch(url, seconds=seconds)
            w = article.page.words(text)
            site = w["site"] or (urlsplit(end).hostname or "").removeprefix("www.")
            return {"title": w["title"] or site, "url": end, "from": site, "at": None, "entry": ""}
        except (article.NotRead, OSError, ValueError):
            return None
    if not links:
        return []
    pool = ThreadPoolExecutor(len(links))
    jobs = [pool.submit(one, u) for u in links]
    done, _ = wait(jobs, timeout=seconds + 0.5)
    pool.shutdown(wait=False)
    return [r for j in jobs if j in done and (r := j.result())]
