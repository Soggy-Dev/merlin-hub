"""Listens while the hall is open, for a name: Merlin, the banker or one of the other characters. Everything happens on this computer.

The hall sends its microphone here in pieces of about an eighth of a second. A small model (Silero) tells speech from music and noise, so loudness
doesn't matter, and the start of a sentence is kept from before it was noticed. What nobody was called in is dropped here: no word of it goes back
to the page, into a log or into a file."""
import difflib
import re
import threading
import time
from collections import deque
from typing import Any, Callable, Dict, List, Union

FRAME = 512  # samples, 32 ms
BEFORE = 20  # frames (0.64 s) kept from before speech was noticed, also right after another sentence: the first word starts softly
BEGIN, END = 0.5, 0.35  # how sure the detector is that this is speech, and that it still is
DONE, UNSURE, CALLED = 24, 38, 52  # quiet frames (0.8, 1.2 and 1.7 s) after which a finished sentence, one that may go on, and his name alone are over: people pause at a comma, and longest after a name
LOOK = 7  # quiet frames after which the whole of it is already written down, so that nothing is left to do at the end; if more is said, it is written down anew
MOST = 40  # frames: however slow a look was, the next one comes within 80
EVERY, OFTEN = 19, 12  # frames between two looks while somebody goes on speaking, and while he speaks himself and may be cut short
SUNG = 60  # frames without a new word after which a sentence with a name is over, although the sound goes on: there is singing behind it
CLEAR, NEAR = 0.012, 16  # how loud somebody has to be over his voice: what is left of it after the echo is taken out is below, and frames of that from which it is surely somebody
HIS, FREE = 4, 8  # frames of speech while he was heard himself, from which it may be his own voice, and while he was silent, from which somebody else surely spoke
PLAIN, CALL = 80, 16  # while he speaks: frames of the plain sound that are searched for his name or a "stop", and how often
YES, ASKED = {"yes", "sir"}, 190  # what Merlin says when he was only called, and frames (6 s) in which the question is expected then. Not the banker's "At your service, Sir.": it is longer, and badly heard it passed for the owner in 2 of 20 tries
LONGEST, SHORTER, TOO_LONG = 250, 125, 800  # frames kept without anything for him in them, what is left of them then, and the most in all: a speech model hears 30 seconds at once

MERLIN, BANKER = r"merlin(?:'s)?|merlyn|marlin|murlin", r"(?:the |mister |mr\.? |my )?banker"
OTHERS = {"Claude": r"claude?", "ChatGPT": r"chat ?g\.? ?p\.? ?t\.?", "Codex": r"codex", "Gemini": r"gemini", "Grok": r"gro(?:k|ck)"}
_ANY = "|".join([MERLIN, BANKER, *OTHERS.values()])
_AUX = r"(?:is|are|am|was|were|has|had|have|does|did|do|will|would|can|could|should|may|might)"
_REAL = rf"{_AUX}\s+(?:i|you|it|my|the|we|any|anything|anyone|there any|there anything|that|this|today|tomorrow)\b"  # a question; "Merlin was there" is only talk about him
_ASKS = rf"(?:{_REAL}|(?:what|what's|whats|how|how's|hows|when|where|which|who|who's|why|open|close|show|read|tell|give|save|go|stop|play|brief|wait|quiet|enough|expand|explain|repeat|thanks|thank)\b)"
_TALK = rf"(?:{_AUX}|said|says|told|and|or|went|came|wrote|thinks|just|also)\b"
NAME = re.compile(rf"(?:(?:^|[.?!,;:…]\s+)(?:(?:hey|hi|ok|okay|yo|hello|so|and|um|uh)\W+)?(?P<a>{_ANY})\b(?!\s+(?!{_REAL}){_TALK})|\b(?P<b>{_ANY})\W+(?={_ASKS}))", re.I)
LOOSE = re.compile(rf"\b(?:{_ANY}|marlon)\b", re.I)
SHOUT = re.compile(r"(?:st[a-z]{2,3}|top)\W*$", re.I)  # "stop" over his own voice is often heard as "Stopp", "Stock" or "Style"
HALT = re.compile(r"^\W*(?:stop|shut up|quiet|be quiet|enough|that's enough|okay stop|ok stop|wait|hold on|pause|never ?mind)\b[^a-z]*(?:[a-z']+\W*){0,2}$", re.I)


def _words(s: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", s.lower())


def heard_him(text: str, speaking: bool, open_: bool, own: List[str], clear: Callable[[str], bool] = lambda t: False, free: bool = False, near: bool = False) -> Dict[str, Any]:
    """What of it was meant for one of them. `speaking`: he was heard himself during it, so his own voice may be in it. `free`: some of it was said while he was silent, so somebody else spoke. `near`: it was too loud, for too long, to be what is left of his voice.
    `open_`: he has just answered, so no name is needed once he is silent. `clear`: whether words without a name, said while he talks, are plainly a request."""
    t = text.replace("’", "'")
    if speaking:
        t = without(t, own, free)
    if not _words(t):
        return {"text": "", "spoke": False}
    mine, m = set(_words(" ".join(own))) if speaking and not free else set(), None
    for m in NAME.finditer(t):  # the last one: what came before was said to somebody else
        pass
    if speaking and not m:  # over his voice the words before the name are often lost, so it may stand anywhere
        for m in LOOSE.finditer(t):
            pass
    name = (m.groupdict().get("a") or m.groupdict().get("b") or m[0]).lower() if m else ""
    if m and not set(_words(name)) <= mine:  # unless he said the name himself
        rest = t[m.end():].lstrip(" ,.:;!?-").strip()
        whose = "banker" if "banker" in name else next((n for n, p in OTHERS.items() if re.fullmatch(p, name, re.I)), "merlin")
        if HALT.match(rest) or speaking and SHOUT.match(rest):
            return {"text": "stop", "spoke": True}
        if not _words(rest):
            return {"text": "", "spoke": True, "called": True, "who": "banker" if whose == "banker" else "merlin"}
        return {"text": rest if whose == "merlin" else f"{whose[:1].upper()}{whose[1:]}, {rest}", "spoke": True}
    if speaking:
        new = [w for w in _words(t) if w not in mine]
        if HALT.match(t) or re.search(r"\b(?:stop|stopped|quiet|enough|shut up|hold on|wait)\b", " ".join(new)) and (not free or not open_):
            return {"text": "stop", "spoke": True}
        if free:
            return {"text": t if open_ or clear(t) else "", "spoke": open_ or clear(t)}
        if len(_words(t)) < 2 or not near and (len(new) < 2 or len(_words(t)) < 3) or not clear(t):
            return {"text": "", "spoke": False}  # his own voice, badly heard, a cough, or somebody who talks to somebody else: over his voice it takes a name, "stop" or a plain command
        return {"text": t, "spoke": True, **({} if near else {"perhaps": True})}
    return {"text": text if open_ else "", "spoke": True}


def without(text: str, own: List[str], free: bool = False) -> str:
    """The text without his own words at its beginning, for the microphone hears both. Only words in the order in which he said them count as his: a question about what he has just told uses the same words."""
    parts, his = list(re.finditer(r"[a-z0-9]+", text.lower())), _words(" ".join(own))
    words, mark = [p[0] for p in parts], set()
    for at, _, n in difflib.SequenceMatcher(None, words, his, autojunk=False).get_matching_blocks():
        if n >= 3 or n == len(words):
            mark |= set(range(at, at + n))
    end = max((n + 1 for n in mark if sum(k in mark for k in range(n + 1)) >= 0.6 * (n + 1)), default=0)
    if end >= len(parts):
        return text if free else ""  # `free`: somebody said the same after him, as in "Shall I go deeper?" "Go deeper."
    return text[parts[end].start():].strip()


def lacks(less: str, more: str, own: List[str]) -> bool:
    """Whether `less` is `more` with words missing that he didn't say himself: they were taken out together with his echo."""
    a, b = set(_words(less)), set(_words(more))
    return bool(a) and "stop" not in (less, more) and a <= b and bool(b - a - set(_words(" ".join(own))))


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
    """The one way from a microphone to words, for the open hall and for the test with the recorder. `keep(sound, text, what)` is told of everything that was meant for him, see heard.py."""

    def __init__(self, hear: Callable[[bytes], Any], clear: Callable[[str], bool] = lambda t: False, detector: Callable[[], Any] = Detector, keep: Callable[[bytes, str, Dict[str, Any]], None] = lambda s, t, w: None):
        self.hear, self.clear, self.make, self.spot, self.second, self.keep = hear, clear, detector, None, None, keep
        self.ring: Any = deque(maxlen=PLAIN)  # the same as `kept`, with the plain sound first
        self.lock, self.id = threading.Lock(), ""
        self.due = 0  # until which sample a question is expected, because he was only called
        self.count = self.ended = 0  # samples so far, and up to the last one that was speech
        self.kept: Any = deque()  # (the frame, whether it is speech, whether he was heard himself, how loud it is, the frame in the other version: as the microphone gave it, or with his echo taken out, whether one of the hall's effects sounded)
        self._reset()

    def _reset(self) -> None:
        while len(self.kept) > BEFORE:  # the next sentence may begin at once, and its first word softly
            self.kept.popleft()
        self.on = self.open = self.cut = self.told = self.other = self.called = self.asked = False
        self.voices = self.gone = self.took = 0
        self.ring.clear()
        self.loud = 0.0
        self.run = self.still = self.looked = self.cost = self.since = 0
        self.text, self.had, self.fresh, self.ask = "", "", False, ""

    def feed(self, sound: bytes, one: str, his: Union[bool, str], open_: bool, own: List[str]) -> Dict[str, Any]:
        """{speech, began, cut, text, ask, called, who}. `his`: for each frame "1" if he was heard himself while it was recorded, "2" if only one of the hall's short effects was, else "0", or one word for all of them. `one`: which opening of the
        microphone this is; another one starts anew. After the frames may come those with a "1" once more, with his echo still in them: taking it out also damages what is said over it; and those with a "2", with the effect taken out: that tells whether anybody spoke, and the words are read from the frame itself. `ask`: what he thinks was said, when he isn't sure of it. `began`: somebody speaks, so he gets softer. `cut`: it is meant for him, so he stops."""
        import numpy
        with self.lock:
            self.spot, self.second = self.spot or self.make(), self.second or self.make()
            if one != self.id:
                self.id = one
                self.spot.reset(), self.second.reset()
                self.kept.clear()
                self._reset()
            frames = numpy.frombuffer(sound, "<i2").reshape(-1, FRAME)
            kinds = his if isinstance(his, str) and his else ("1" if his else "0") * len(frames)
            again = iter(frames[len(kinds):] if len(frames) == 2 * len(kinds) - kinds.count("0") else [])
            for frame, kind in zip(frames, kinds):
                mark, effect = kind == "1", kind == "2"
                bare = next(again, frame) if kind != "0" else frame
                if mark and not self.cut:
                    q = self.second(bare.astype("float32") / 32768) >= BEGIN
                    self.ring.append((bare.tobytes(), q, mark, float(numpy.sqrt(numpy.mean((bare / 32768.0) ** 2))), frame.tobytes(), False))
                    self.voices, self.gone = self.voices + q, self.gone + 1
                if self.called and not effect:
                    frame, bare = bare, frame
                calm = bare if effect else frame
                p = self.spot(calm.astype("float32") / 32768)
                if effect and not self.on and (bare is frame or numpy.array_equal(bare, frame)):
                    p = 0.0  # the echo canceller isn't there yet, so this may be the effect itself; whoever speaks goes on, and his first word is kept
                self.count += FRAME
                if p >= END:
                    self.ended = self.count
                loud = float(numpy.sqrt(numpy.mean((calm / 32768.0) ** 2)))
                self.kept.append((frame.tobytes(), p >= BEGIN, mark, loud, frame.tobytes() if effect else bare.tobytes(), effect))
                self.loud = max(self.loud * 0.98, loud)
                if not self.on:
                    self.run = self.run + 1 if p >= BEGIN else max(0, self.run - 1)
                    if self.run < 3:
                        while len(self.kept) > BEFORE:
                            self.kept.popleft()
                        continue
                    self.on, self.still, self.looked, self.since, self.open = True, 0, 0, 0, open_
                elif p >= END:
                    self.still, self.fresh = 0, False
                else:
                    self.still += 1
            if "1" in kinds and self._over_him(own, open_):
                return {"speech": True, "cut": True}
            return self._look(own) if self.on else {"speech": False}

    def _over_him(self, own: List[str], open_: bool) -> bool:
        """While he speaks, his name and "stop" are also looked for in the plain sound: taking his echo out can take the owner's words out with it, most of all in the first second.
        Only these count here, for his own voice is in it too. From then on the plain sound is followed, and he is silent."""
        if self.cut or self.voices < 6 or self.gone < max(CALL, 2 * self.took):
            return False
        began, got = time.monotonic(), self.hear(b"".join(k[0] for k in self.ring))
        self.voices, self.gone, self.took = 0, 0, min(MOST, round((time.monotonic() - began) * 16000 / FRAME))
        text = got[0] if isinstance(got, tuple) else got
        asked = self.count < self.due and set(_words(" ".join(own[-1:]))) <= YES and len([w for w in _words(without(text, own)) if w not in YES]) >= 2  # over his "Yes, Sir?" it needs no name: whoever called him goes on. Over anything else that he says, it does
        if not asked and not heard_him(text, True, False, own)["spoke"]:
            return False
        self.kept = deque(self.ring)
        self.on = self.cut = self.told = self.called = True
        self.asked = asked
        self.still, self.looked, self.since, self.fresh, self.open, self.text = 0, 0, 0, False, open_, text
        return True

    def _look(self, own: List[str]) -> Dict[str, Any]:
        n, speech = len(self.kept), [k for k in self.kept if k[1]]
        over = sum(k[2] for k in speech)
        free, over, near = len(speech) - over >= FREE, over >= HIS, sum(k[2] and k[3] >= 2 * CLEAR for k in speech) >= NEAR
        during = sum(k[5] for k in speech)
        faint = during > 0 and len(speech) - during < FREE and sum(k[5] and k[3] >= CLEAR for k in speech) < HIS  # next to nothing was said outside an effect, and nothing loud during it: that was the effect
        judge = lambda t: {"text": "", "spoke": False} if faint else heard_him(t, over, self.open or self.called, own, self.clear, free or self.asked, near)  # noqa: E731
        if not self.fresh and (self.still >= LOOK or n - self.looked >= max(OFTEN if over else EVERY, 2 * self.cost) and n >= BEFORE + 12):
            began, self.had, got = time.monotonic(), self.text, self.hear(b"".join(k[0] for k in self.kept))  # always the whole sentence, from before its first word
            self.text, self.ask, mark = (*got, 0.0)[:3] if isinstance(got, tuple) else (got, "", 0.0)
            self.other = False
            if over and self.still >= LOOK and any(k[2] and k[4] != k[0] for k in self.kept):  # both versions of the whole sentence, and the one that the speech model is surer of, unless words are missing in it
                other = self.hear(b"".join(k[4] for k in self.kept))
                one, two = judge(self.text), judge(other[0] if isinstance(other, tuple) else "")
                if one["spoke"] and two["spoke"] and len(other) > 2 and (lacks(one["text"], two["text"], own) or other[2] > mark and not lacks(two["text"], one["text"], own)):  # only for somebody who was heard without his echo too
                    (self.text, self.ask, _), self.other = other, True
            self.cost = min(MOST, round((time.monotonic() - began) * 16000 / FRAME))  # in frames: a busy computer gets fewer looks, or they would slow his own voice down
            self.looked, self.fresh = n, self.still >= LOOK
            if _words(self.text) != _words(self.had):
                self.since = n
        got = judge(self.text)
        if got.pop("perhaps", False) and (self.loud < CLEAR or not judge(self.had)["spoke"]):  # his own words, badly heard, look the same, so a second look has to agree
            got = {"text": "", "spoke": False}
        by_name = bool(got["text"] or got.get("called")) and not self.open
        sung = by_name and finished(self.text) and n - self.since >= SUNG and self.looked > self.since
        if self.fresh and self.still >= (CALLED if got.get("called") else DONE if finished(self.text) else UNSURE) or sung or n >= TOO_LONG:
            if got["text"] not in ("", "stop") and (ask := self.ask() if callable(self.ask) else self.ask):  # he isn't sure of the words, so he asks first
                got["ask"] = judge(ask)["text"] or got["text"]
            if got["text"] or got.get("called"):
                self.keep(b"".join(k[4 if self.other else 0] for k in self.kept), self.text, got)
            self._reset()
            self.due = self.count + ASKED * FRAME if got.get("called") else 0
            return {"speech": False, "over": True, **got}
        if over and got["spoke"]:
            self.cut = True  # he stops now
        elif n > LONGEST and not by_name and (over or not self.open):  # his own voice, music with words, a television: only the end can still be for him
            for _ in range(n - SHORTER):
                self.kept.popleft()
            self.looked = self.since = SHORTER
        began = not self.told and (self.loud >= CLEAR or not over)
        self.told = self.told or began
        return {"speech": True, "cut": self.cut, **({"began": True} if began else {})}
