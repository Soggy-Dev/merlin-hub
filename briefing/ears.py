"""Turns a recording from the hall into text, on this computer. Needs `pip install faster-whisper`; without it, questions are typed."""
import importlib.util
import threading
import time
from typing import Any, Dict

RATE, LONGEST = 16_000, 60  # samples a second, seconds
STAY = 180  # seconds the speech model stays in memory after it was last used


class Ears:
    def __init__(self, cfg: Dict[str, Any]):
        self.name, self.folder = cfg["speech"], cfg["data_path"] + "/speech"
        self.here = bool(self.name) and importlib.util.find_spec("faster_whisper") is not None
        self._model, self._used, self._lock = None, 0.0, threading.Lock()

    def hear(self, sound: bytes) -> str:
        """`sound`: one channel, 16-bit, 16 kHz. Nothing of it is saved."""
        import numpy
        from faster_whisper import WhisperModel
        wave = numpy.frombuffer(sound, dtype="<i2").astype("float32") / 32768
        with self._lock:
            if self._model is None:
                make = lambda **more: WhisperModel(self.name, device="cpu", compute_type="int8", cpu_threads=4, download_root=self.folder, **more)  # noqa: E731
                try:
                    self._model = make(local_files_only=True)  # once it is here, nothing goes online any more
                except Exception:
                    self._model = make()
            self._used = time.time()
            parts, _ = self._model.transcribe(wave, beam_size=3, vad_filter=True, condition_on_previous_text=False)
            return " ".join(p.text.strip() for p in parts).strip()

    def rest(self) -> None:
        with self._lock:
            if self._model is not None and time.time() - self._used > STAY:
                self._model = None
