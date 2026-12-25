"""Reads text aloud with Kokoro-82M, on this computer's processor. Needs `pip install kokoro-onnx` and two files in the data folder; without them the hall stays silent.
With `pip install misaki[en]` it reads the phonetic spelling it was trained on. Without that it gets eSpeak’s, and says many words wrong. How flat a voice sounds is another matter and lies in the voice itself: Fable moves most, George least, a blend in between."""
import importlib.util
import io
import os
import re
import threading
import time
import wave
from collections import OrderedDict
from pathlib import Path
from typing import Any, Dict, List

from .aloud import aloud

STAY = 300  # seconds the voice stays in memory after it last spoke, once the hall is closed
FIRST = (62, 150)  # letters in the first pieces: each is made while the one before is heard, and the first is waited for (about a second)
LONGEST = 700  # characters in one go; the hall asks sentence by sentence
VOICES = {"george": ("George", {"bm_george": 1.0}, "en-gb"), "fable": ("Fable", {"bm_fable": 1.0}, "en-gb"), "blend": ("George and Fable", {"bm_george": 0.6, "bm_fable": 0.4}, "en-gb"),
          "lewis": ("Lewis", {"bm_lewis": 1.0}, "en-gb"), "daniel": ("Daniel", {"bm_daniel": 1.0}, "en-gb"), "michael": ("Michael, American", {"am_michael": 1.0}, "en-us")}
FOR = {"merlin": ("blend", "george", "fable"), "banker": ("lewis", "daniel", "michael")}  # who may speak with which
PAUSE = 0.12  # seconds left after "one moment": the answer may be waiting for it to end
PACE = 1.0  # as the voice was recorded; stretched, it drags
BREATH, COMMA = 0.34, 0.14  # seconds of silence after a sentence, or the next one treads on its heels, and after a part of one
LEVEL = 0.085  # how loud speech is made, on average: one voice is recorded half as loud as another
EVEN = 0.25  # how much of its own loudness a piece adds to what is known of the voice: every piece set to LEVEL on its own would make the joins jump
SAMPLE = {"merlin": "Good evening, Sir. It’s Tuesday, December 22, and the rain should clear by 9:30 PM. Nothing is on your calendar until tomorrow, and you’re up 2% today. The S&P managed 1.",
          "banker": "Good evening, Sir. I am pleased to report a rise of 14% over the last month. The market as a whole advanced 3%. The books are in order, and the vault is quiet."}

SAID = [(r"\bM\.E\.R\.L\.I\.N\.?", "Merlin"), (r"\bNWS\b", "National Weather Service"), (r"\be\.g\.", "for example"), (r"\bi\.e\.", "that is"), (r"\bvs\.?(?=\s)", "versus"), (r"\betc\.(?=\s+[A-Z]|\s*$)", "and so on."), (r"\betc\.", "and so on"),
        (r"\bapprox\.", "approximately"), (r"\bmax\.(?=\s)", "maximum"), (r"\bmin\.(?=\s[a-z])", "minimum"), (r"\bavg\.?(?=\s)", "average"), (r"\bincl\.", "including"), (r"\bw/o\s", "without "), (r"\bw/\s?", "with "), (r"\bNo\.\s?(?=\d)", "number "), (r"\bJr\.?(?=\W|$)", "Junior"), (r"\bSr\.(?=\W|$)", "Senior"),
        (r"\bL/D\b", "lift to drag ratio"), (r"\bAoA\b", "angle of attack"), (r"\bASAP\b", "as soon as possible"), (r"\bETA\b", "expected arrival"), (r"\bTBD\b", "still open"), (r"\b([A-Z])\s?&\s?([A-Z])\b", r"\1 and \2"), (r"\s&\s", " and "),
        (r"(?:~|≈|≃)\s?(?=[$\d])", "about "), (r"(?:≤|<=)\s?(?=[$\d])", "at most "), (r"(?:≥|>=)\s?(?=[$\d])", "at least "), (r"(?<=\s)<\s?(?=[$\d])", "less than "), (r"(?<=\s)>\s?(?=[$\d])", "more than "), (r"\s(?:→|->|=>)\s", " to "), (r"\s=\s", " is "), (r"\s\+\s", " plus "),
        (r"(?<![\w%°)])[−–](?=\$?\d)", "minus "), (r"\s[–—]\s|(?<=[A-Za-z])—(?=[A-Za-z])", ", "), (r"\s\(([^()]{1,90})\)", r", \1,"), (r",(?=\s?[.,;:!?])", "")]


def spoken(text: str) -> str:
    """The way a person would say it: no addresses, marks or code."""
    t = re.sub(r"```.*?```", " A piece of code is left out. ", text, flags=re.S)
    t = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"https?://([^\s/)]+?)(?:/\S*?)?(?=[.,;:!?)\]]*(?:\s|$))", r"\1", t)
    t = re.sub(r"^\s*\|?[\s:|-]+\|?\s*$", "", t, flags=re.M)
    t = re.sub(r"^\s{0,3}(?:[-*+•]|\d+[.)])\s+([A-Z][\w /&-]{1,40}): (?=[~≈<>±$+−-]?\d)", r"\1 is ", t, flags=re.M)  # "- Drag: 41 N"
    t = re.sub(r"^\s{0,3}(#{1,6}|>|[-*+•]|\d+[.)])\s+", "", t, flags=re.M)
    for a, b in SAID:
        t = re.sub(a, b, t)
    t = re.sub(r"[*_`~|\\]+", " ", t)
    t = aloud(t)
    lines = [ln[0].upper() + ln[1:] if ln[1:2].islower() or ln[1:2] == " " else ln for ln in (x.strip() for x in t.splitlines()) if re.search(r"\w", ln)]
    return re.sub(r"\s+", " ", " ".join(ln if ln[-1] in ".!?:;," else ln + "." for ln in lines)).strip()


def _pause(s: str, room: int) -> int:
    """Where somebody reading this aloud would breathe, as near to `room` letters as can be, or 0. Only at a comma, a colon or a semicolon, or before a new clause in a very long sentence: anywhere else the cut is heard."""
    fits = lambda n: n >= 14 and len(s) - n > 14  # noqa: E731
    marks = [m.end() for m in re.finditer(r"[,;:](?=\s)", s) if fits(m.end()) and not re.match(r"\s(?:good )?Sir\b", s[m.end():])]
    if len(s) > 1.6 * room and not [n for n in marks if n <= 1.3 * room]:
        marks += [m.start() for m in re.finditer(r"\s(?=(?:but|while|because|which|although|whereas|so that|when|where|if|(?:and|or|so) (?:it|he|she|they|we|you|I|nobody|somebody|nothing|this|that|there|the|then))\s)", s) if fits(m.start())]
    early = [n for n in marks if n <= 1.3 * room]
    return max(early) if early else min(marks, default=0)


def pieces(text: str, most: int = 260) -> List[str]:
    """What is made in one go. A new piece begins where a person would pause: after a sentence, and in a long first one after a comma. So the first is soon there, and no join is heard."""
    todo, out = [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[\"“(]?[A-Z0-9])", spoken(text)) if s.strip()], []
    while todo:
        s, room = todo.pop(0), FIRST[len(out)] if len(out) < len(FIRST) else most
        while todo and len(s) + len(todo[0]) < room:
            s += " " + todo.pop(0)
        if (len(s) > room and len(out) < len(FIRST) or len(s) > LONGEST) and (n := _pause(s, min(room, LONGEST - 1))) and n <= LONGEST:
            todo.insert(0, s[n:].strip())
            s = s[:n].strip()
        while len(s) > LONGEST:  # words without any pause
            n = s.rfind(" ", 0, 2 * most)
            out.append(s[:n if n > 0 else 2 * most].strip())
            s = s[n if n > 0 else 2 * most:].strip()
        if s:
            out.append(s)
    return out


class Voice:
    def __init__(self, cfg: Dict[str, Any]):
        folder = Path(cfg.get("data_path") or ".") / "voice"
        self.model, self.styles = folder / "kokoro-v1.0.onnx", folder / "voices-v1.0.bin"
        self.here = self.model.exists() and self.styles.exists() and importlib.util.find_spec("kokoro_onnx") is not None
        self._it, self._sounds, self._used, self._lock = None, {}, 0.0, threading.Lock()
        self._loud: Dict[str, float] = {}  # how loud each voice is by itself
        self._made: "OrderedDict[Any, bytes]" = OrderedDict()  # the short lines he says all the time, ready before they are needed; in memory only
        self.lately: List[Any] = []  # (when, words) of the last half minute, so that he can tell his own voice from the owner's

    def _load(self):
        if self._it is None:
            import onnxruntime
            from kokoro_onnx import Kokoro
            how = onnxruntime.SessionOptions()
            how.intra_op_num_threads = min(8, max(2, (os.cpu_count() or 8) // 2))  # one per real core: a fifth faster than six, and ten are no faster
            self._it = Kokoro.from_session(onnxruntime.InferenceSession(str(self.model), how, providers=["CPUExecutionProvider"]), str(self.styles))
        self._used = time.time()

    def _spell(self, text: str, lang: str) -> str:
        """The text in the sounds the model was trained on, or "" if that isn't installed."""
        if lang not in self._sounds:
            try:
                from misaki import en, espeak
                self._sounds[lang] = en.G2P(trf=False, british=lang == "en-gb", fallback=espeak.EspeakFallback(british=lang == "en-gb"))
            except Exception as e:  # not installed, or not whole
                print(f"[briefing] voice without misaki: {type(e).__name__}", flush=True)
                self._sounds[lang] = None
        return self._sounds[lang](text)[0] if self._sounds[lang] else ""

    def wake(self) -> None:
        with self._lock:
            self._load()

    def own(self) -> List[str]:
        self.lately = [x for x in self.lately if time.time() - x[0] < 45]
        return [t for _, t in self.lately]

    def say(self, text: str, voice: str = "blend", speed: float = 1.0, keep: bool = False, aloud: bool = True, short: bool = False) -> bytes:
        """A WAV of it. Neither the text nor the sound is saved. `keep`: one of his fixed lines, held in memory for the next time. `aloud`: False while it is only made ready. `short`: without the silence at its end."""
        import numpy
        text, key = spoken(text)[:LONGEST], (text, voice, speed, short)
        if aloud:
            self.own()
            self.lately.append((time.time(), text))
        if keep and key in self._made:
            return self._made[key]
        with self._lock:
            self._load()
            style = sum(self._it.get_voice_style(name) * part for name, part in VOICES[voice][1].items())
            sounds = self._spell(text, VOICES[voice][2])
            sound, rate = self._it.create(sounds or text, voice=style.astype("float32"), speed=PACE * speed, lang=VOICES[voice][2], is_phonemes=bool(sounds))
            self._used = time.time()
        loud = numpy.sqrt(numpy.mean(sound[numpy.abs(sound) > 0.01] ** 2)) if (numpy.abs(sound) > 0.01).any() else 1.0
        known = self._loud[voice] = loud if voice not in self._loud else (1 - EVEN) * self._loud[voice] + EVEN * loud
        sound = sound * min(LEVEL / known, 0.95 / max(1e-6, float(numpy.abs(sound).max())))
        edge = min(len(sound) // 2, int(0.006 * rate))  # no click where a piece begins or ends
        if edge:
            sound[:edge] *= numpy.linspace(0, 1, edge)
            sound[-edge:] *= numpy.linspace(1, 0, edge)
        if short and (numpy.abs(sound) > 0.01).any():
            sound = sound[:numpy.flatnonzero(numpy.abs(sound) > 0.01)[-1] + 1]
        sound = numpy.concatenate([sound, numpy.zeros(int(rate * (PAUSE if short else BREATH if re.search(r"[.!?][\"”)]*$", text) else COMMA)), sound.dtype)])
        out = io.BytesIO()
        with wave.open(out, "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
            w.writeframes((numpy.clip(sound, -1, 1) * 32767).astype("<i2").tobytes())
        if keep:
            self._made[key] = out.getvalue()
            while len(self._made) > 60:
                self._made.popitem(last=False)
        return out.getvalue()

    def rest(self, keep: bool = False) -> None:
        """`keep`: the hall is open, so he stays ready."""
        if not keep and self._it is not None and self._lock.acquire(blocking=False):
            try:
                if time.time() - self._used > STAY:
                    self._it, self._sounds = None, {}
                    self._made.clear()
            finally:
                self._lock.release()
