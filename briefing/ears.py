"""Turns a recording from the hall into text, on this computer. Needs `pip install faster-whisper wordfreq`; without the first, questions are typed. Two more models can be put beside it and compared on the owner's own voice."""
import importlib.util
import io
import json
import re
import threading
import time
import wave
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

from . import names
from .sources.inside import memory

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


MODELS = {"base.en": "Whisper base", "turbo": "Whisper large v3 turbo", "parakeet": "Parakeet TDT v2"}  # by the name of their folder under speech/, except the first, which is fetched by itself
UNSURE = -0.85  # average log-probability of a word; below it he asks before he answers
KEPT_CLIPS = 7 * 86_400  # recordings that were read out for the test, at most this long


def _whisper(name: str, folder: str) -> Callable:
    from faster_whisper import WhisperModel
    own = Path(folder) / name
    make = lambda **more: WhisperModel(str(own) if own.is_dir() else name, device="cpu", compute_type="int8", cpu_threads=6, download_root=folder, **more)  # noqa: E731
    try:
        model = make(local_files_only=True)  # once it is here, nothing goes online any more
    except Exception:
        model = make()

    def hear(sound, hint: List[str], quick: bool) -> List[Tuple[str, float, float]]:
        said, _ = model.transcribe(sound, language="en", beam_size=1 if quick else 3, vad_filter=True, condition_on_previous_text=False, hotwords=", ".join(hint) or None)
        return [(p.text.strip(), p.avg_logprob, p.no_speech_prob) for p in said]
    return hear


def _parakeet(folder: str) -> Callable:
    import onnx_asr
    import onnxruntime
    from faster_whisper.vad import get_speech_timestamps
    how = onnxruntime.SessionOptions()
    how.intra_op_num_threads = 6
    model = onnx_asr.load_model("nemo-parakeet-tdt-0.6b-v2", str(Path(folder) / "parakeet"), quantization="int8", sess_options=how, providers=["CPUExecutionProvider"]).with_timestamps()

    def hear(sound, hint: List[str], quick: bool) -> List[Tuple[str, float, float]]:
        if not get_speech_timestamps(sound):
            return []
        r = model.recognize(sound, sample_rate=RATE)
        return [(r.text.strip(), sum(r.logprobs) / len(r.logprobs) if r.logprobs else 0.0, 0.0)] if r.text.strip() else []
    return hear


class Ears:
    def __init__(self, cfg: Dict[str, Any]):
        self.first, self.folder, self.clips = cfg["speech"], cfg["data_path"] + "/speech", Path(cfg["data_path"]) / "ears-test"
        self.here = bool(self.first) and importlib.util.find_spec("faster_whisper") is not None
        self._models: Dict[str, Any] = {}
        self._used, self._lock, self.chosen, self.names = 0.0, threading.Lock(), lambda: "", lambda: []
        self._known: Tuple[float, List[str]] = (0.0, [])
        self.busy = ""  # what the comparison is doing

    def installed(self) -> List[str]:
        return [m for m in MODELS if m == self.first or (Path(self.folder) / m).is_dir() and (m != "parakeet" or importlib.util.find_spec("onnx_asr"))]

    def name(self) -> str:
        return self.chosen() if self.chosen() in self.installed() else self.first

    def hint(self) -> List[str]:
        """The owner's own names, read again every ten minutes."""
        if time.time() - self._known[0] > 600:
            try:
                self._known = (time.time(), self.names())
            except Exception as e:  # the private files may be locked: then without them
                print(f"[briefing] names: {type(e).__name__}", flush=True)
                self._known = (time.time() - 540, self._known[1])
        return self._known[1]

    def _load(self, name: str = ""):
        name = name or self.name()
        if name not in self._models:
            self._models = {}  # one at a time
            self._models[name] = _parakeet(self.folder) if name == "parakeet" else _whisper(name, self.folder)
        self._used = time.time()
        return self._models[name]

    def wake(self) -> None:
        """Into memory, while the owner is still speaking."""
        with self._lock:
            self._load()
        self.hint()

    def _hear(self, sound: bytes, hint: List[str], quick: bool = False, name: str = "") -> List[Tuple[str, float, float]]:
        import numpy
        with self._lock:
            return [p for p in self._load(name)(numpy.frombuffer(sound, dtype="<i2").astype("float32") / 32768, hint, quick) if p[0]]

    def hear(self, sound: bytes, sure: bool = False, quick: bool = False) -> str:
        """`sound`: one channel, 16-bit, 16 kHz. Nothing of it is saved. `sure`: only what was clearly speech, for a microphone that is always on. `quick`: the words so far, while somebody still speaks."""
        hint = self.hint()
        said = " ".join(t for t, p, none in self._hear(sound, hint, quick) if not sure or none < 0.5 and p > -0.9)
        return names.mend(said, hint)[0]

    def listen(self, sound: bytes) -> Dict[str, Any]:
        """A question. `ask`: what he thinks was meant, when he isn't sure and has to ask first. A speech model makes words up out of noise; those come with a low mark, and mere noise is nothing at all."""
        hint = self.hint()
        parts = [p for p in self._hear(sound, hint) if p[2] < 0.6 or p[1] > -0.5]
        if not parts:
            return {"text": "", "ask": ""}
        text, meant = names.mend(" ".join(p[0] for p in parts), hint)
        mark = sum(p[1] * len(p[0]) for p in parts) / sum(len(p[0]) for p in parts)
        return {"text": text, "ask": meant or (text if mark < UNSURE else "")}

    def rest(self) -> None:
        with self._lock:
            if self._models and time.time() - self._used > STAY:
                self._models = {}
        for f in self.clips.glob("*.wav"):
            if time.time() - f.stat().st_mtime > KEPT_CLIPS:
                f.unlink(missing_ok=True)

    # ---------------------------------------------------------------- the test with the owner's own voice

    def sentences(self) -> List[str]:
        """What is read out: the owner's own list if there is one, which stays out of the public code."""
        try:
            return [str(s) for s in json.loads((self.clips / "sentences.json").read_text(encoding="utf-8"))][:10]
        except (OSError, ValueError):
            return ["What needs me in M.E.R.L.I.N. today?", "How did my stocks do this month?", "Which bills are due this week?", "Read me the latest entry.", "Did the simulation finish?", "What is next on my calendar?", "How is the weather tomorrow afternoon?", "Expand on that article about cargo drones.", "How much did I spend last week?", "Save that one for later and open the vault."]

    def _clip(self, n: int) -> Path:
        return self.clips / f"clip-{n + 1:02}.wav"

    def tested(self) -> Dict[str, Any]:
        try:
            last = json.loads((self.clips / "results.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            last = None
        return {"sentences": [{"text": s, "read": self._clip(n).exists()} for n, s in enumerate(self.sentences())], "busy": self.busy, "results": last, "using": self.name(), "models": [{"id": m, "name": MODELS[m]} for m in self.installed()]}

    def keep(self, n: int, sound: bytes) -> None:
        self.clips.mkdir(parents=True, exist_ok=True)
        out = io.BytesIO()
        with wave.open(out, "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(RATE)
            w.writeframes(sound)
        self._clip(n).write_bytes(out.getvalue())

    def forget_clips(self) -> int:
        clips = list(self.clips.glob("*.wav"))
        for f in clips:
            f.unlink(missing_ok=True)
        last = self.tested()["results"]
        if last:  # the figures stay, what was said goes
            (self.clips / "results.json").write_text(json.dumps({**last, "models": [{**m, "lines": []} for m in last["models"]]}), encoding="utf-8")
        return len(clips)

    def compare(self) -> Dict[str, Any]:
        """Every model on every clip, as it would be used: with the owner's names, and close mistakes set right."""
        clips = [(s, self._clip(n)) for n, s in enumerate(self.sentences()) if self._clip(n).exists()]
        hint, rows = self.hint(), []
        for model in self.installed():
            self.busy = f"{MODELS[model]} is listening to them…"
            with self._lock:
                self._models = {}
            before = memory()["free"]
            self._hear(b"\0" * RATE, hint, name=model)
            size, wrong, words, took, said = max(0.0, before - memory()["free"]), 0, 0, [], []
            for s, f in clips:
                with wave.open(str(f)) as w:
                    sound = w.readframes(w.getnframes())
                t = time.time()
                heard = names.mend(" ".join(p[0] for p in self._hear(sound, hint, name=model)), hint)[0]
                took.append(time.time() - t)
                bad, n = mistakes(s, heard)
                wrong, words = wrong + bad, words + n
                said.append({"meant": s, "heard": heard, "wrong": bad})
            rows.append({"id": model, "name": MODELS[model], "wrong": wrong, "words": words, "seconds": round(sum(took) / len(took), 2), "gb": round(size, 1), "lines": said})
        with self._lock:
            self._models = {}
        result = {"at": time.time(), "clips": len(clips), "models": rows}
        (self.clips / "results.json").write_text(json.dumps(result), encoding="utf-8")
        return result


def mistakes(meant: str, heard: str) -> Tuple[int, int]:
    """(words that are wrong, missing or too many; words there were)"""
    plain = lambda t: re.findall(r"[a-z0-9]+", re.sub(r"['’]s\b", " is", re.sub(r"(?<=\b\w)\.(?=\w\b)", "", t.lower().replace("&", " and "))))  # noqa: E731
    a, b = plain(meant), plain(heard)
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (x != y))
    return row[-1], len(a)
