"""Turns a recording from the hall into text, on this computer. Needs `pip install faster-whisper`; without it, questions are typed."""
import importlib.util
import re
import threading
import time
from typing import Any, Dict, List

RATE, LONGEST = 16_000, 60  # samples a second, seconds
STAY = 180  # seconds the speech model stays in memory after it was last used
CALLED = r"^\W*(?:(?:hey|hi|ok|okay|yo)\W+)?(?:merlin|merlyn|marlin|murlin|merlin's)\b\W*"
SURE = r"^\W*(?:(?:hey|hi|ok|okay|yo)\W+)?merlin\b\W*"  # while he speaks himself, only this counts
HALT = r"^\W*(?:stop|shut up|quiet|be quiet|enough|okay stop|ok stop|wait|hold on)\b[^a-z]*(?:[a-z']+\W*){0,2}$"


def heard_him(text: str, speaking: bool, open_: bool, own: List[str]) -> Dict[str, Any]:
    """What of it was meant for Merlin. Everything else is dropped right here and never reaches the page: only that somebody spoke is told, so that he stays quiet."""
    words = lambda s: re.findall(r"[a-z0-9]+", s.lower())  # noqa: E731
    said, mine = words(text), set(words(" ".join(own)))
    if not said:
        return {"text": "", "spoke": False}
    t = text.replace("’", "'")
    if speaking and re.search(HALT, t, re.I):
        return {"text": "stop", "spoke": True}
    if speaking and own and sum(w in mine for w in said) >= 0.7 * len(said):
        return {"text": "", "spoke": False}  # his own voice, out of the loudspeaker
    if m := re.match(SURE if speaking else CALLED, t, re.I):
        rest = text[m.end():].strip()
        return {"text": rest, "spoke": True, "called": not words(rest)}  # only the name: he listens to what comes next
    return {"text": text if open_ and not speaking else "", "spoke": True}


class Ears:
    def __init__(self, cfg: Dict[str, Any]):
        self.name, self.folder = cfg["speech"], cfg["data_path"] + "/speech"
        self.here = bool(self.name) and importlib.util.find_spec("faster_whisper") is not None
        self._model, self._used, self._lock = None, 0.0, threading.Lock()

    def _load(self):
        from faster_whisper import WhisperModel
        if self._model is None:
            make = lambda **more: WhisperModel(self.name, device="cpu", compute_type="int8", cpu_threads=4, download_root=self.folder, **more)  # noqa: E731
            try:
                self._model = make(local_files_only=True)  # once it is here, nothing goes online any more
            except Exception:
                self._model = make()
        self._used = time.time()
        return self._model

    def wake(self) -> None:
        """Into memory, while the owner is still speaking."""
        with self._lock:
            self._load()

    def hear(self, sound: bytes, sure: bool = False) -> str:
        """`sound`: one channel, 16-bit, 16 kHz. Nothing of it is saved. `sure`: only what was clearly speech, for a microphone that is always on."""
        import numpy
        wave = numpy.frombuffer(sound, dtype="<i2").astype("float32") / 32768
        with self._lock:
            parts, _ = self._load().transcribe(wave, language="en", beam_size=3, vad_filter=True, condition_on_previous_text=False)
            return " ".join(p.text.strip() for p in parts if not sure or p.no_speech_prob < 0.5 and p.avg_logprob > -0.9).strip()

    def rest(self) -> None:
        with self._lock:
            if self._model is not None and time.time() - self._used > STAY:
                self._model = None
