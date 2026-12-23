"""Reads text aloud with Kokoro-82M, on this computer's processor. Needs `pip install kokoro-onnx` and two files in the data folder; without them the hall stays silent.
With `pip install misaki[en]` it reads the phonetic spelling it was trained on. Without that it gets eSpeak’s, and says many words wrong. How flat a voice sounds is another matter and lies in the voice itself: Fable moves most, George least, a blend in between."""
import importlib.util
import io
import re
import threading
import time
import wave
from pathlib import Path
from typing import Any, Dict, List

from .aloud import aloud

STAY = 300  # seconds the voice stays in memory after it last spoke
LONGEST = 700  # characters in one go; the hall asks sentence by sentence
VOICES = {"george": ("George", {"bm_george": 1.0}, "en-gb"), "fable": ("Fable", {"bm_fable": 1.0}, "en-gb"), "blend": ("George and Fable", {"bm_george": 0.6, "bm_fable": 0.4}, "en-gb"),
          "lewis": ("Lewis", {"bm_lewis": 1.0}, "en-gb"), "daniel": ("Daniel", {"bm_daniel": 1.0}, "en-gb"), "michael": ("Michael, American", {"am_michael": 1.0}, "en-us")}
FOR = {"merlin": ("blend", "george", "fable"), "banker": ("lewis", "daniel", "michael")}  # who may speak with which
PACE = 1.0  # as the voice was recorded; stretched, it drags
BREATH = 0.32  # seconds of silence after each piece, or the next sentence treads on its heels
LEVEL = 0.085  # how loud speech is made, on average: one voice is recorded half as loud as another
SAMPLE = {"merlin": "Good evening, Sir. It’s Tuesday, December 22, and the rain should clear by 9:30 PM. Nothing is on your calendar until tomorrow, and you’re up 2% today. The S&P managed 1.",
          "banker": "Good evening, Sir. I am pleased to report a rise of 14% over the last month. The market as a whole advanced 3%. The books are in order, and the vault is quiet."}

SAID = [(r"\bM\.E\.R\.L\.I\.N\.?", "Merlin"), (r"\bS&P\b", "S and P"), (r"\s&\s", " and "), (r"\bNWS\b", "National Weather Service"), (r"\be\.g\.", "for example"), (r"\bi\.e\.", "that is"), (r"\bvs\.?(?=\s)", "versus"), (r"\bapprox\.", "approximately"),
        (r"°\s?F\b", " degrees"), (r"°\s?C\b", " degrees Celsius"), (r"(?<=\d)\s?mph\b", " miles an hour"), (r"(?<=\d)\s?km/h\b", " kilometres an hour"), (r"[−–](?=\$?\d)", "minus "), (r"\s[–—]\s", ", ")]


def spoken(text: str) -> str:
    """The way a person would say it: no addresses, marks or code."""
    t = re.sub(r"```.*?```", " A piece of code is left out. ", text, flags=re.S)
    t = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"https?://([^\s/)]+?)(?:/\S*?)?(?=[.,;:!?)\]]*(?:\s|$))", r"\1", t)
    t = re.sub(r"^\s*\|?[\s:|-]+\|?\s*$", "", t, flags=re.M)
    t = re.sub(r"^\s{0,3}(#{1,6}|>|[-*+•]|\d+[.)])\s+", "", t, flags=re.M)
    t = re.sub(r"[*_`~|\\]+", " ", t)
    for a, b in SAID:
        t = re.sub(a, b, t)
    t = aloud(t)
    lines = [ln.strip() for ln in t.splitlines() if re.search(r"\w", ln)]
    return re.sub(r"\s+", " ", " ".join(ln if ln[-1] in ".!?:;," else ln + "." for ln in lines)).strip()


def pieces(text: str, most: int = 260) -> List[str]:
    """Sentences, short ones together, so that the first is heard soon."""
    out: List[str] = []
    for s in re.split(r"(?<=[.!?])\s+(?=[\"“(]?[A-Z0-9])", spoken(text)):
        while len(s) > LONGEST:
            cut = max(s.rfind(c, 0, most * 2) for c in ",; ")
            cut = cut if cut > 0 else most * 2
            out.append(s[:cut + 1].strip())
            s = s[cut + 1:]
        if out and (len(out) > 1 or len(out[0]) < 45) and len(out[-1]) + len(s) < most:  # a word or two alone sounds clipped
            out[-1] += " " + s
        elif s.strip():
            out.append(s.strip())
    return out


class Voice:
    def __init__(self, cfg: Dict[str, Any]):
        folder = Path(cfg.get("data_path") or ".") / "voice"
        self.model, self.styles = folder / "kokoro-v1.0.onnx", folder / "voices-v1.0.bin"
        self.here = self.model.exists() and self.styles.exists() and importlib.util.find_spec("kokoro_onnx") is not None
        self._it, self._sounds, self._used, self._lock = None, {}, 0.0, threading.Lock()
        self.lately: List[Any] = []  # (when, words) of the last half minute, so that he can tell his own voice from the owner's

    def _load(self):
        if self._it is None:
            import onnxruntime
            from kokoro_onnx import Kokoro
            how = onnxruntime.SessionOptions()
            how.intra_op_num_threads = 6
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

    def say(self, text: str, voice: str = "blend", speed: float = 1.0) -> bytes:
        """A WAV of it. Neither the text nor the sound is saved."""
        import numpy
        text = spoken(text)[:LONGEST]
        with self._lock:
            self._load()
            self.own()
            self.lately.append((time.time(), text))
            style = sum(self._it.get_voice_style(name) * part for name, part in VOICES[voice][1].items())
            sounds = self._spell(text, VOICES[voice][2])
            sound, rate = self._it.create(sounds or text, voice=style.astype("float32"), speed=PACE * speed, lang=VOICES[voice][2], is_phonemes=bool(sounds))
            self._used = time.time()
        loud = numpy.sqrt(numpy.mean(sound[numpy.abs(sound) > 0.01] ** 2)) if (numpy.abs(sound) > 0.01).any() else 1.0
        sound = sound * min(LEVEL / loud, 0.95 / max(1e-6, float(numpy.abs(sound).max())))
        sound = numpy.concatenate([sound, numpy.zeros(int(rate * BREATH), sound.dtype)])
        out = io.BytesIO()
        with wave.open(out, "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
            w.writeframes((numpy.clip(sound, -1, 1) * 32767).astype("<i2").tobytes())
        return out.getvalue()

    def rest(self) -> None:
        if self._it is not None and self._lock.acquire(blocking=False):
            try:
                if time.time() - self._used > STAY:
                    self._it, self._sounds = None, {}
            finally:
                self._lock.release()
