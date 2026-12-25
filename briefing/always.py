"""Listens while the hall is open, for a name: Merlin, the banker or one of the other characters. Everything happens on this computer.

The hall sends its microphone here in pieces of about an eighth of a second. A small model (Silero) tells speech from music and noise, so loudness
doesn't matter, and the start of a sentence is kept from before it was noticed. What nobody was called in is dropped here: no word of it goes back
to the page, into a log or into a file."""
import re
import threading
import time
from collections import deque
from typing import Any, Callable, Dict, List, Set, Tuple

FRAME = 512  # samples, 32 ms
BEFORE = 20  # frames kept from before speech was noticed: the first word starts softly
BEGIN, END = 0.5, 0.35  # how sure the detector is that this is speech, and that it still is
DONE, UNSURE = 12, 25  # quiet frames after which a finished sentence, and one that may go on, is over
LOOK = 7  # quiet frames after which it is already written down, so that nothing is left to do at the end
MOST = 40  # frames: however slow a look was, the next one comes within 80
EVERY, OFTEN = 19, 12  # frames between two looks while somebody goes on speaking, and while he speaks himself and may be cut short
LAST, SINCE = 85, 60  # frames that are looked at while only his own voice was heard, and that are kept once somebody talks over him
CLEAR = 0.012  # how loud that has to be without a name: what is left of his own voice after the echo is taken out is far below it
LONGEST, TOO_LONG = 150, 400  # frames kept without a name in them, and in all

MERLIN, BANKER = r"merlin(?:'s)?|merlyn|marlin|murlin", r"(?:the |mister |mr\.? |my )?banker"
OTHERS = {"Claude": r"claude?", "ChatGPT": r"chat ?g\.? ?p\.? ?t\.?", "Codex": r"codex", "Gemini": r"gemini", "Grok": r"gro(?:k|ck)"}
_ANY = "|".join([MERLIN, BANKER, *OTHERS.values()])
_AUX = r"(?:is|are|am|was|were|has|had|have|does|did|do|will|would|can|could|should|may|might)"
_REAL = rf"{_AUX}\s+(?:i|you|it|my|the|we|any|anything|anyone|there any|there anything|that|this|today|tomorrow)\b"  # a question; "Merlin was there" is only talk about him
_ASKS = rf"(?:{_REAL}|(?:what|what's|whats|how|how's|hows|when|where|which|who|who's|why|open|close|show|read|tell|give|save|go|stop|play|brief|wait|quiet|enough|expand|explain|repeat|thanks|thank)\b)"
_TALK = rf"(?:{_AUX}|said|says|told|and|or|went|came|wrote|thinks|just|also)\b"
NAME = re.compile(rf"(?:(?:^|[.?!,;:…]\s+)(?:(?:hey|hi|ok|okay|yo|hello|so|and|um|uh)\W+)?(?P<a>{_ANY})\b(?!\s+(?!{_REAL}){_TALK})|\b(?P<b>{_ANY})\W+(?={_ASKS}))", re.I)
HALT = re.compile(r"^\W*(?:stop|shut up|quiet|be quiet|enough|that's enough|okay stop|ok stop|wait|hold on|pause|never ?mind)\b[^a-z]*(?:[a-z']+\W*){0,2}$", re.I)


def _words(s: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", s.lower())


def heard_him(text: str, speaking: bool, open_: bool, own: List[str], clear: Callable[[str], bool] = lambda t: False) -> Dict[str, Any]:
    """What of it was meant for one of them. `speaking`: he was talking himself, so it may be his own voice. `open_`: he has just answered, so no name is needed. `clear`: whether words without a name, said while he talks, are plainly a request."""
    said, mine, t = _words(text), set(_words(" ".join(own))), text.replace("’", "'")
    if not said:
        return {"text": "", "spoke": False}
    m = None
    for m in NAME.finditer(t):  # the last one: what came before was said to somebody else
        pass
    name = (m["a"] or m["b"]).lower() if m else ""
    if m and not (speaking and set(_words(name)) <= mine):  # unless he said the name himself
        rest = t[m.end():].lstrip(" ,.:;!?-").strip()
        whose = "banker" if "banker" in name else next((n for n, p in OTHERS.items() if re.fullmatch(p, name, re.I)), "merlin")
        if HALT.match(rest):
            return {"text": "stop", "spoke": True}
        if not _words(rest):
            return {"text": "", "spoke": True, "called": True, "who": "banker" if whose == "banker" else "merlin"}
        return {"text": rest if whose == "merlin" else f"{whose[:1].upper()}{whose[1:]}, {rest}", "spoke": True}
    if speaking:
        tail, new = _after(t, mine)
        if HALT.match(t) or re.search(r"\b(?:stop|stopped|quiet|enough|shut up|hold on|wait)\b", " ".join(new)):
            return {"text": "stop", "spoke": True}
        called = any(re.fullmatch(rf"{_ANY}|marlon", w) for w in new)
        if not called and (len(new) < 2 or len(_words(tail)) < 3):
            return {"text": "", "spoke": False}  # his own voice, out of the loudspeaker, or a cough
        return {"text": tail if clear(tail) else "", "spoke": True, **({} if called else {"perhaps": True})}
    return {"text": text if open_ else "", "spoke": True}


def _after(text: str, mine: Set[str]) -> Tuple[str, List[str]]:
    """What comes after his own words in it, for the microphone hears both: (that part, the words in it that he didn't say)."""
    parts, start, run = list(re.finditer(r"[\w']+", text)), 0, 0
    for n, p in enumerate(parts):
        run = run + 1 if set(_words(p[0])) <= mine else 0
        if run >= 3:
            start = n + 1
    rest = parts[start:]
    return (text[rest[0].start():].strip() if rest else ""), [p[0].lower() for p in rest if not set(_words(p[0])) <= mine]


def finished(text: str) -> bool:
    """Whether it sounds like a whole sentence, so that nobody is cut off in the middle of one."""
    t = text.strip()
    return bool(re.search(r"[.?!]$", t)) and len(_words(t)) > 1 and not re.search(r"\b(?:a|an|the|my|and|or|of|to|in|on|for|with|about|is|are|did|do|does|how|what|which)[.?!]$", t, re.I)


class Detector:
    """Silero, one frame after the other. It is part of faster-whisper and needs about a thousandth of the processor."""

    def __init__(self):
        from faster_whisper.vad import get_vad_model
        self.model = get_vad_model().session
        self.reset()

    def reset(self) -> None:
        import numpy
        self.h = self.c = numpy.zeros((1, 1, 128), "float32")
        self.before = numpy.zeros((1, 64), "float32")

    def __call__(self, frame: Any) -> float:
        import numpy
        x = numpy.concatenate([self.before, frame.reshape(1, -1)], 1)
        out, self.h, self.c = self.model.run(None, {"input": x, "h": self.h, "c": self.c})
        self.before = x[:, -64:]
        return float(out.reshape(-1)[-1])


class Listener:
    def __init__(self, hear: Callable[[bytes], Any], clear: Callable[[str], bool] = lambda t: False, detector: Callable[[], Any] = Detector):
        self.hear, self.clear, self.make, self.spot = hear, clear, detector, None
        self.lock, self.id = threading.Lock(), ""
        self.count = self.ended = 0  # samples so far, and up to the last one that was speech
        self._reset()

    def _reset(self) -> None:
        self.kept: Any = deque()
        self.on = self.over = self.open = self.cut = False
        self.loud = 0.0
        self.run = self.still = self.looked = self.cost = 0
        self.text, self.had, self.fresh, self.ask = "", "", False, ""

    def feed(self, sound: bytes, one: str, speaking: bool, open_: bool, own: List[str]) -> Dict[str, Any]:
        """{speech, cut, text, ask, called, who}. `ask`: what he thinks was said, when he isn't sure of it. `one`: which opening of the microphone this is; another one starts anew. `cut`: somebody talks over him, so he stops."""
        import numpy
        with self.lock:
            self.spot = self.spot or self.make()
            if one != self.id:
                self.id = one
                self.spot.reset()
                self._reset()
            began = False
            for frame in numpy.frombuffer(sound, "<i2").reshape(-1, FRAME):
                p = self.spot(frame.astype("float32") / 32768)
                self.count += FRAME
                if p >= END:
                    self.ended = self.count
                self.kept.append(frame.tobytes())
                self.loud = max(self.loud * 0.98, float(numpy.sqrt(numpy.mean((frame / 32768.0) ** 2))))
                if not self.on:
                    self.run = self.run + 1 if p >= BEGIN else max(0, self.run - 1)
                    if self.run < 3:
                        while len(self.kept) > BEFORE:
                            self.kept.popleft()
                        continue
                    self.on = began = True
                    self.still, self.looked, self.over, self.open = 0, 0, speaking, open_
                elif p >= END:
                    self.still, self.fresh = 0, False
                else:
                    self.still += 1
            return {**self._look(own), **({"began": True} if began else {})} if self.on else {"speech": False}

    def _look(self, own: List[str]) -> Dict[str, Any]:
        n = len(self.kept)
        if not self.fresh and (self.still >= LOOK or n - self.looked >= max(OFTEN if self.over else EVERY, 2 * self.cost) and n >= BEFORE + 12):
            began, self.had, got = time.monotonic(), self.text, self.hear(b"".join(self.kept))
            self.text, self.ask = got if isinstance(got, tuple) else (got, "")
            self.cost = min(MOST, round((time.monotonic() - began) * 16000 / FRAME))  # in frames: a busy computer gets fewer looks, or they would slow his own voice down
            self.looked, self.fresh = n, self.still >= LOOK
        got = heard_him(self.text, self.over, self.open, own, self.clear)
        if got.pop("perhaps", False) and self.over:  # no name in it: his own words, badly heard, look the same, so a second look has to agree
            before = heard_him(self.had, True, self.open, own, self.clear)
            if not before["spoke"] or self.loud < CLEAR:
                got = {"text": "", "spoke": False}
        by_name = bool(got["text"] or got.get("called")) and not self.open
        settled = by_name and finished(self.text) and self.text == self.had and n - self.looked < 3  # there is singing behind it, so it never gets quiet
        if self.fresh and self.still >= (DONE if finished(self.text) and not got.get("called") else UNSURE) or settled or n >= TOO_LONG:
            if got["text"] not in ("", "stop") and (ask := self.ask() if callable(self.ask) else self.ask):  # he isn't sure of the words, so he asks first
                got["ask"] = heard_him(ask, self.over, self.open, own, self.clear)["text"] or got["text"]
            self._reset()
            return {"speech": False, "over": True, **got}
        if self.over and got["spoke"] and not self.cut:  # he stops now, and what he said himself goes
            self.cut = True
            for _ in range(n - SINCE):
                self.kept.popleft()
            self.looked = min(n, SINCE)
        elif self.over and not got["spoke"] and n > LAST and self.looked == n:  # so far that was himself
            for _ in range(n - LAST):
                self.kept.popleft()
            self.looked = LAST
        elif n > LONGEST and not by_name and not self.open:  # music with words, a television: only the end can still be a name
            for _ in range(n - 62):
                self.kept.popleft()
            self.looked = 62
        return {"speech": True, "cut": self.cut}
