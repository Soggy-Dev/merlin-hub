"""Questions that aren't about the owner's own things: films, history, science, how things work, news, advice, a chat. Here is decided what such a question is, who answers it, and
what leaves this computer for it: the question alone, never an entry, a figure or what was said before.

  easy    the model on this computer
  facts   Gemini on the owner's own plan, and on the free key when that can't: exact names, dates and numbers, which a small model makes up without noticing
  live    a web search by Gemini, and by Grok when that finds nothing: anything recent
Claude, ChatGPT and the paid key are never asked."""
import json
import re
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlsplit

from . import article, config, manner
from . import brain as brains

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
BACK = r"\b(?:he|she|him|her|his|hers|they|them|their|theirs|it|its|that|this|those|these|there|one|ones|first|second|third|same|other|another|else)\b|^(?:and|or|but|so|then|what about|how about)\b"
HIM = r"\b(?:he|she|him|her|his|they|them|their|it|its)\b(?!.*\b(?:today|this (?:week|month|year)|last (?:week|month))\b)"
DEEPER = r"^(?:go |dig |a (?:bit|little) )?deeper(?: (?:please|on (?:it|that|this)|into (?:it|that|this)))?$|^(?:give me |tell me |i want )?(?:the |a )?(?:longer|long|full|detailed) (?:version|answer|story)\b|^(?:in |with |give me )?more details?\b|^(?:elaborate|expand)(?: on (?:it|that|this))?$|^(?:explain|tell me more about|more about) (?:it|that|this)(?: more| further)?$"
YES = r"^(?:yes|yeah|yep|yup|sure|please|please do|do|do it|do so|do that|go for it|absolutely|of course|by all means|look it up|look that up)(?: (?:please|do|go deeper|look it up|go ahead))*$"
NO = r"^(?:no|nope|nah|no thanks?|no thank you|not now|that's all|that's fine|that is all)(?: (?:thanks|thank you))?$"

NOW = (r"\b(?:latest|newest|current(?:ly)?|right now|these days|nowadays|at the moment|today|yesterday|tomorrow|tonight|this (?:week|weekend|month|year|season|morning|evening)|last (?:night|week|month|weekend|year|season|game|match|race)|next (?:game|match|race|election|launch|season)|"
       r"most recent|recent(?:ly)?|so far|just (?:released|announced|happened|came out)|(?:coming|came|comes) out|release date|out (?:yet|now)|new (?:movies?|films?|shows?|games?|songs?|albums?|phones?|iphone|laptops?|cars?|books?|season|law|rules?)|news|scores?|standings|winning|price of|how much (?:is|are|does|do) .+ costs?|how much (?:is|are) (?:a|an|the)|still alive|202[6-9])\b"
       r"|\bwho(?:'s| is) (?:the )?(?:\w+ )?(?:president|prime minister|ceo|king|queen|pope|mayor|governor|senator|champions?|chancellor|richest|coach|captain|owner)\b|\bwho (?:won|is winning)\b(?!.*\b(?:war|battle|(?:1\d{3}|20[01]\d))\b)|\bwhat(?:'s| is) (?:going on|happening) (?:in|with|at)\b")
ADVICE = r"\b(?:should i|should we|any (?:advice|tips|ideas|suggestions)|help me|how (?:do|can|should) i|i(?:'m| am| feel| can't| cannot| don't| need)|give me (?:some )?(?:advice|tips|ideas))\b"
EXACT = (r"^(?:so |and |but |tell me )?(?:who|whose|when|where|which)\b|^what(?:'s| is| are| was| were)\b(?!.*\b(?:good|nice|fun|best|better|like|wrong|up)\b)|\bhow (?:many|much|long|tall|high|far|old|big|large|fast|heavy|deep|hot|cold|wide)\b|\bwhat (?:year|date|day|country|city|state|team|language|movie|film|book)\b|\b(?:capital|population|distance|speed of|temperature|boil\w*|melt\w*|record|named|called|founded|born|died|dose|dosage|medicine|medication|pills?|symptoms?|legal|illegal|laws?|tax(?:es)?|visa|aircraft|aerodynam\w*|airfoils?|aerofoils?|stall\w*|drag|torque|voltage|thrust to weight|center of gravity|stability|composites?)\b|\d")

RULES = ("You are answering aloud. You can chat, give everyday advice and explain in general terms how things work. Asked for a joke, a riddle or a poem, give a short, clean one. The owner can also ask you about their entries, calendar, weather, stocks and news, or to open a page, but none of that is in front of you now: never state anything about it.\n"
         "Write only spoken sentences: no markup, no lists. Be concrete: asked for names, ideas or tips, give two or three of them at once. Don't offer anything more. {long} Never invent a fact. If a good answer needs an exact name, date, number or quotation, or you are not certain of it, reply with the single word LOOKUP.")
SHORT, LONG = "Answer in 2 or 3 short sentences, at most 50 words. The first one has at most 9 words.", "Give a longer answer of 5 to 8 sentences, at most 140 words. The first one has at most 9 words."
ALONE = ("Rewrite the owner's last question so that it can be understood on its own. Put names in place of he, she, it, him, that, there or \"the second one\", taken from the talk before it. "
         "If it already stands on its own, repeat it unchanged. Never answer it, and add nothing that wasn't asked. Reply with the question only.")


def about_the_world(t: str, act: str) -> bool:
    """Whether words that code took for something of the owner's are plainly a general question: "how do bills become laws?"."""
    if re.search(POSSESS, t) or re.search(OWN, t) or re.search(VERSION, t):
        return False
    return bool(re.search(WORKS, t) or re.search(PAST, t) or re.search(WORK, t) or re.search(TELL, t))


def own(t: str, names: List[str]) -> bool:
    """Whether it is about what the owner keeps here. Then only that is searched, and it never leaves. `names`: unusual words of the owner's entries."""
    return bool(re.search(OWN, t) or re.search(VERSION, t)) or any(re.search(rf"\b{re.escape(n.lower())}\b", t) for n in names)


def level(text: str, t: str) -> str:
    """easy, facts or live. A small model is sure of itself also when it is wrong, so code decides this, not the model."""
    if re.search(ADVICE, t) and not re.search(r"\b(?:latest|news|price|cost|dose|dosage|medicine|medication|pills?|legal|tax(?:es)?|visa)\b|\d", t):
        return "easy"
    if re.search(NOW, t):
        return "live"
    named = [w for w in re.findall(r"(?<=[\w,;] )([A-Z][\w’'-]+)", text) if not re.match(r"(?:I|I['’]\w+|Merlin|Sir|Mr|Mrs|Banker)$", w)]  # the ears write names with a capital
    return "facts" if named or re.search(EXACT, t) or re.search(PAST, t) or re.search(WORK, t) and not re.search(r"\b(?:joke|riddle|poem)\b", t) else "easy"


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
    try:
        said = brain.ask(ALONE, brains.notes(f"{talk_before(before)}\nLast question: {text}"), most=70, stay=brains.STAY) if brain is not None and brains.here(brain) else ""
    except brains.Unavailable:
        said = ""
    said = re.sub(r"^(?:last )?question:\s*", "", said.strip().strip('"“”').split("\n")[0], flags=re.I)
    return said if 5 < len(said) <= 200 and "<" not in said else f"{before[-1][0].rstrip('.?!')}. {text}"[:LONGEST]


def think(brain: Any, who: str, question: str, before: List[Tuple[str, str]], long: bool = False) -> str:
    """The answer of the model on this computer, or "" when it isn't sure. A number that it brings up itself counts as unsure: that is where small models make things up."""
    asked = (f"What was said before:\n{talk_before(before)}\n\n" if before else "") + f"Question: {question}"
    said = brain.ask(f"{manner.STYLE[who]} Don't say 'Sir'.\nToday is {datetime.now():%A, %B %d, %Y}.\n{RULES.format(long=LONG if long else SHORT)}", asked, most=260 if long else 110, stay=brains.STAY)
    said = " ".join(re.sub(r"[*_`#]+", "", said).split())
    if not said or re.search(r"\bLOOK ?UP\b", said):
        return ""
    said = re.sub(r"(?<=[.!?])\s+(?:I can|I could|Would you like|Shall I|Let me know|Do you want)\b[^.!?]*[.!?]$", "", said)  # code offers more, once
    said = re.sub(r"(?:(?<=^)|(?<=[.!?] ))((?:Why|What|How|Who|Where) (?:did|do|does|is|are|was|were|can|can't|don't|has|have)\b[^.!?]*)\.(?=\s|$)", r"\1?", said)  # the first line of a riddle
    if said[-1] not in ".!?”\"":  # it was cut off
        said = said[:max(said.rfind(c) for c in ".!?") + 1]
    return "" if [n for n in re.findall(r"\d[\d.,]*\d", said) if n not in f"{question} {talk_before(before)}"] else said


def _post(url: str, body: Dict[str, Any], secret: str, seconds: float) -> Tuple[int, Dict[str, Any]]:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", "X-Merlin-Secret": secret}), timeout=seconds) as r:
            return r.status, json.loads(r.read(400_000))
    except urllib.error.HTTPError as e:
        return e.code, {}
    except (OSError, ValueError):
        return 0, {}


def look(cfg: Dict[str, Any], question: str, live: bool, long: bool, who: str) -> Dict[str, Any]:
    """{ok, said, word, links, model, private}. The router compares the question with the owner's own designs, runs DLP and asks the plan. The free key is tried only after the router said
    that the question may leave, so without a router nothing leaves at all."""
    from router import config as settings

    nothing = {"ok": False, "said": "", "word": "", "links": [], "model": "", "private": False}
    try:
        s = settings.load()["service"]
    except (OSError, KeyError, ValueError, settings.Wrong):
        return nothing
    secret, body = settings.secret(s["secret_env"]), {"question": question[:LONGEST], "long": long, "who": who}
    code, a = _post(f"http://{s['host']}:{s['port']}/cli/general", {**body, "live": live}, secret, 140)
    if code != 200 or a.get("ok") or a.get("private") or live:  # the free key has no web search
        return {**nothing, **a} if code == 200 else nothing
    code, a = _post(f"{cfg['hub']}/api/general", body, secret, 45)
    return {**nothing, **a, "ok": True} if code == 200 and (a.get("said") or a.get("word")) else nothing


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
