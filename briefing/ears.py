"""Turns a recording from the hall into text, on this computer. Needs `pip install faster-whisper wordfreq`; without the first, questions are typed. Two more models can be put beside it and compared on the owner's own voice."""
import importlib.util
import io
import hashlib
import json
import os
import re
import threading
import time
import wave
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import names
from .heard import Heard
from .sources.inside import memory

RATE, LONGEST = 16_000, 60  # samples a second, seconds
STAY = 180  # seconds the speech model stays in memory after it was last used, once the hall is closed
MISHEARD = ["What needs me?", "Who won the last Formula One race?", "Explain Iron Man, the first movie.", "Who plays him?", "Go deeper.", "How much torque do car lug nuts need?", "When did the Berlin Wall fall?"]
MODELS = {"base.en": "Whisper base", "turbo": "Whisper large v3 turbo", "parakeet": "Parakeet TDT v2"}  # by the name of their folder under speech/, except the first, which is fetched by itself
# Below this mark he may have misheard. Measured on 50 recordings, half of them spoilt with noise, echo or a cut start. Whisper: the mean of a sentence. Parakeet: its weakest piece, because
# its mean stays near 0 even when half the words are wrong; every sentence that it got right was above -0.75
UNSURE = {"parakeet": -0.78, "turbo": -0.5}
OTHERS = -0.85  # the other models
APART = 2  # words in which two models must differ before he asks: when they agree, the low mark meant nothing
GPU_GB = 1.6  # what must be free on the graphics card for the large model, which takes 1.0
WORDS = ["Merlin", "Formula One", "Iron Man", "Grok", "Gemini", "Claude", "ChatGPT", "Codex", "God’s Eye View"]  # said often, and easily misheard. More of the owner's own: one per line in speech/words.txt under the data folder
ROOMS = ["the vault", "the workshop", "the hall", "the library", "the calendar", "the briefing"]
KEPT_CLIPS = 7 * 86_400  # recordings that were read out for the test, at most this long


def cuda() -> bool:
    """Whether the graphics card can be used: ctranslate2 needs NVIDIA's libraries, and Ollama brings them along."""
    if os.name != "nt":
        return False
    folder = Path(os.path.expandvars(r"%LOCALAPPDATA%\Programs\Ollama\lib\ollama\cuda_v12"))
    if not (folder / "cublas64_12.dll").exists():
        return False
    if str(folder) not in os.environ["PATH"]:
        os.add_dll_directory(str(folder))
        os.environ["PATH"] = f"{folder};{os.environ['PATH']}"
    try:
        import ctranslate2
        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def _on_card(folder: str) -> Any:
    """The large model on the graphics card, tried once: the very first sentence takes many seconds there."""
    import numpy
    from faster_whisper import WhisperModel
    model = WhisperModel(str(Path(folder) / "turbo"), device="cuda", compute_type="int8_float16", local_files_only=True)
    for seconds in (1, 4):
        list(model.transcribe(numpy.random.default_rng(1).normal(0, 0.01, RATE * seconds).astype("float32"), language="en", beam_size=3)[0])
    return model


def _topics() -> List[str]:
    try:
        return [t["name"] for t in json.loads((Path(__file__).parents[1] / "frontend" / "public" / "topics.json").read_text(encoding="utf-8"))["topics"]]
    except (OSError, ValueError, KeyError):
        return []


TOPICS = _topics()


LOOP = 2.4  # text that can be packed this well only repeats itself, and nobody said it


def _whisper(name: str, folder: str, model: Any = None) -> Callable:
    from faster_whisper import WhisperModel
    own = Path(folder) / name
    make = lambda **more: WhisperModel(str(own) if own.is_dir() else name, device="cpu", compute_type="int8", cpu_threads=6, download_root=folder, **more)  # noqa: E731
    try:
        model = model or make(local_files_only=True)  # once it is here, nothing goes online any more
    except Exception:
        model = make()

    def hear(sound, hint: List[str], quick: bool) -> List[Tuple[str, float, float]]:
        # Two tries instead of six, and no more text than anybody can say in that time: noise and his own voice made the model repeat itself, which took up to 5 s while the hall was busy
        said, _ = model.transcribe(sound, language="en", beam_size=1 if quick else 3, temperature=(0.0, 0.4), best_of=2, max_new_tokens=30 + 10 * len(sound) // RATE, vad_filter=True, vad_parameters={"speech_pad_ms": 600}, condition_on_previous_text=False, hotwords=", ".join(hint) or None)
        return [(p.text.strip(), p.avg_logprob, p.no_speech_prob) for p in said if p.compression_ratio < LOOP]
    return hear


def _parakeet(folder: str) -> Callable:
    import onnx_asr
    import onnxruntime
    from faster_whisper.vad import get_speech_timestamps
    how = onnxruntime.SessionOptions()
    how.intra_op_num_threads = 3  # with 6 for the voice, both are quickest when they work at once
    how.add_session_config_entry("session.intra_op.allow_spinning", "0")  # or its idle threads slow the voice down
    model = onnx_asr.load_model("nemo-parakeet-tdt-0.6b-v2", str(Path(folder) / "parakeet"), quantization="int8", sess_options=how, providers=["CPUExecutionProvider"]).with_timestamps()

    def hear(sound, hint: List[str], quick: bool) -> List[Tuple[str, float, float]]:
        if not get_speech_timestamps(sound):
            return []
        r = model.recognize(sound, sample_rate=RATE)
        return [(r.text.strip(), sum(r.logprobs) / len(r.logprobs) if r.logprobs else 0.0, 0.0, min(r.logprobs or [0.0]))] if r.text.strip() else []
    return hear


class Ears:
    def __init__(self, cfg: Dict[str, Any]):
        self.first, self.folder, self.clips = cfg["speech"], cfg["data_path"] + "/speech", Path(cfg["data_path"]) / "ears-test"
        self.here = bool(self.first) and importlib.util.find_spec("faster_whisper") is not None
        self._models: Dict[str, Any] = {}
        self._used, self._lock, self.chosen, self.names = 0.0, threading.Lock(), lambda: "", lambda: []
        self._known: Tuple[float, List[str]] = (0.0, [])
        self.busy = ""  # what the comparison is doing
        self.card: Any = None  # the large model while it is on the graphics card, see lift()
        self.lately = Heard(Path(cfg["data_path"]) / "last-heard")
        self.reading = 0.0  # until when sentences are read out for the test, so that the hall doesn't answer them

    def installed(self) -> List[str]:
        return [m for m in MODELS if m == self.first or (Path(self.folder) / m).is_dir() and (m != "parakeet" or importlib.util.find_spec("onnx_asr"))]

    def name(self) -> str:
        """The one the owner chose. Without a choice the large one while it is on the graphics card: it hears best. Else Parakeet, if it is here: it needs a sixth of a second on the processor."""
        here, own = self.installed(), self.chosen()
        if own in here and own != "turbo":
            return own
        return "turbo" if self.card else "parakeet" if "parakeet" in here else self.first

    def lift(self, free: Optional[float]) -> bool:
        """Puts the large model on the graphics card when there is room. Until it is ready the other one goes on."""
        if self.card or not self.here or "turbo" not in self.installed() or self.chosen() not in ("", "turbo") or free is None or free < GPU_GB or not cuda():
            return bool(self.card)
        self.card = _whisper("turbo", self.folder, _on_card(self.folder))
        return True

    def drop(self) -> None:
        """Gives the graphics card back, for a game, a solver or the language model."""
        with self._lock:
            self.card = None

    def extra(self) -> List[str]:
        """The owner's own words that aren't in any entry."""
        try:
            return [w.strip() for w in (Path(self.folder) / "words.txt").read_text(encoding="utf-8").splitlines() if w.strip()][:40]
        except OSError:
            return []

    def told(self, hint: List[str]) -> List[str]:
        """What a speech model gets to know beforehand: the names, the topics and the rooms. The last two are ordinary words, so nothing is set right with them afterwards."""
        return [*hint, *TOPICS, *ROOMS]

    def hint(self) -> List[str]:
        """The owner's own names, read again every ten minutes."""
        if time.time() - self._known[0] > 600:
            try:
                self._known = (time.time(), list(dict.fromkeys([*WORDS, *self.extra(), *self.names()])))
            except Exception as e:  # the private files may be locked: then without them
                print(f"[briefing] names: {type(e).__name__}", flush=True)
                self._known = (time.time() - 540, self._known[1] or [*WORDS, *self.extra()])
        return self._known[1]

    def _load(self, name: str = ""):
        name = name or self.name()
        if name == "turbo" and self.card:
            return self.card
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
            return [p for p in self._load(name)(numpy.frombuffer(sound, dtype="<i2").astype("float32") / 32768, self.told(hint), quick) if p[0]]

    def hear(self, sound: bytes, sure: bool = False, quick: bool = False) -> str:
        """`sound`: one channel, 16-bit, 16 kHz. Nothing of it is saved. `sure`: only what was clearly speech, for a microphone that is always on. `quick`: the words so far, while somebody still speaks."""
        hint = self.hint()
        said = " ".join(p[0] for p in self._hear(sound, hint, quick) if not sure or p[2] < 0.5 and p[1] > -0.9)
        return names.mend(market(said), hint)[0]

    def catch(self, sound: bytes, name: str = "") -> Tuple[str, Callable[[], str], float]:
        """For the microphone that is always on: (what was clearly speech, what tells whether he should ask "Did you say…?" first, and with which words, how sure the model is). That is only worked out for a sentence that is over and meant for him."""
        hint, name = self.hint(), name or self.name()
        parts = [p for p in self._hear(sound, hint, name=name) if p[2] < 0.5 and p[1] > -1.2]
        text, meant = names.mend(market(" ".join(p[0] for p in parts)), hint)
        return text, lambda: meant or (text if parts and self.doubts(parts, text, sound, hint, name) else ""), sum(p[1] * len(p[0]) for p in parts) / max(1, sum(len(p[0]) for p in parts)) if parts else -9.0

    def doubts(self, parts: List[Any], text: str, sound: bytes, hint: List[str], name: str) -> bool:
        """Whether he may have misheard: the mark is low, and the other quick model, if there is one, hears something else."""
        mark = min(p[3] for p in parts) if len(parts[0]) > 3 else sum(p[1] * len(p[0]) for p in parts) / sum(len(p[0]) for p in parts)
        if mark >= UNSURE.get(name, OTHERS) or len(text.split()) < 2:  # "yes" and "stop" are never asked back
            return False
        other = "parakeet" if name != "parakeet" and "parakeet" in self.installed() else "turbo" if name == "parakeet" and self.card else ""
        if not other:
            return True
        second = names.mend(market(" ".join(p[0] for p in self._hear(sound, hint, name=other))), hint)[0]
        return mistakes(text, second)[0] >= APART

    def listen(self, sound: bytes, keep: bool = True) -> Dict[str, Any]:
        """A question. `ask`: what he thinks was meant, when he isn't sure and has to ask first. A speech model makes words up out of noise; those come with a low mark, and mere noise is nothing at all."""
        hint, name = self.hint(), self.name()
        parts = [p for p in self._hear(sound, hint, name=name) if p[2] < 0.6 or p[1] > -0.5]
        if not parts:
            return {"text": "", "ask": ""}
        text, meant = names.mend(market(" ".join(p[0] for p in parts)), hint)
        out = {"text": text, "ask": meant or (text if self.doubts(parts, text, sound, hint, name) else "")}
        if keep:
            self.lately.keep(sound, " ".join(p[0] for p in parts), out, self.called(name), "the button")
        return out

    def called(self, name: str = "") -> str:
        name = name or self.name()
        return MODELS.get(name, name) + (" on the graphics card" if name == "turbo" and self.card else "")

    def met(self, sound: bytes, text: str, what: Dict[str, Any]) -> None:
        """Something that the always-on microphone took as meant for him."""
        self.lately.keep(sound, text, what, self.called(), "always on")

    def rest(self, keep: bool = False) -> None:
        """`keep`: the hall is open, so he stays ready."""
        with self._lock:
            if not keep and self._models and time.time() - self._used > STAY:
                self._models = {}
        self.lately.tidy()
        for f in self.clips.glob("*.wav"):
            if time.time() - f.stat().st_mtime > KEPT_CLIPS:
                f.unlink(missing_ok=True)

    # ---------------------------------------------------------------- the test with the owner's own voice

    def sentences(self) -> List[str]:
        """What is read out: the ones that were misheard once, and the owner's own list if there is one, which stays out of the public code."""
        return [*MISHEARD, *[s for s in self._own() if s not in MISHEARD]][:15]

    def _own(self) -> List[str]:
        try:
            return [str(s) for s in json.loads((self.clips / "sentences.json").read_text(encoding="utf-8"))]
        except (OSError, ValueError):
            return ["What needs me in M.E.R.L.I.N. today?", "How did my stocks do this month?", "Which bills are due this week?", "Read me the latest entry.", "Did the simulation finish?", "What is next on my calendar?", "How is the weather tomorrow afternoon?", "Expand on that article about cargo drones.", "How much did I spend last week?", "Save that one for later and open the vault."]

    def _clip(self, n: int) -> Path:
        """Named after its sentence, so that another list never mixes them up."""
        return self.clips / f"said-{hashlib.sha256(self.sentences()[n].encode()).hexdigest()[:12]}.wav"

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
        """Every setup on every clip, the way the hall does it: piece by piece through the listener of always.py, as if he had just answered, so that no name is needed.
        `seconds`: from the last sound of the voice until the words were there, the wait for the end of the sentence included."""
        clips = [(s, self._clip(n)) for n, s in enumerate(self.sentences()) if self._clip(n).exists()]
        hint, rows = self.hint(), []
        for model in [m for m in self.installed() if m != "turbo" or self.card or not cuda()]:
            self.busy = f"{MODELS[model]} is listening to them…"
            with self._lock:
                self._models = {}
            before = memory()["free"]
            self._hear(b"\0" * RATE, hint, name=model)
            size, wrong, words, took, said = max(0.0, before - memory()["free"]), 0, 0, [], []
            for s, f in clips:
                with wave.open(str(f)) as w:
                    sound = w.readframes(w.getnframes())
                heard, ask, late = through_the_hall(sound, lambda x: self.catch(x, model))
                took.append(late)
                bad, n = mistakes(s, heard)
                wrong, words = wrong + bad, words + n
                said.append({"meant": s, "heard": heard, "wrong": bad, "asks": bool(ask), "seconds": round(late, 2)})
            rows.append({"id": model, "name": self.called(model), "wrong": wrong, "words": words, "seconds": round(sum(took) / len(took), 2), "gb": round(size, 1), "lines": said})
        with self._lock:
            self._models = {}
        result = {"at": time.time(), "clips": len(clips), "models": rows}
        (self.clips / "results.json").write_text(json.dumps(result), encoding="utf-8")
        return result


def through_the_hall(sound: bytes, hear: Callable[[bytes], Any]) -> Tuple[str, str, float]:
    """One recording as the hall sends it: (what was heard, what he would ask back, seconds from the end of the voice until then)."""
    from . import always
    ear, piece = always.Listener(hear, detector=always.Detector), 4 * always.FRAME * 2
    sound = bytes(RATE // 2 * 2) + sound + bytes(RATE * 2 * 2)
    heard, ask, voice, behind = [], "", 0.0, 0.0
    for at in range(0, len(sound) - piece + 1, piece):
        now, began = (at + piece) / 2 / RATE, time.monotonic()
        a = ear.feed(sound[at:at + piece], "test", False, True, [])
        behind = max(0.0, behind - piece / 2 / RATE) + time.monotonic() - began  # a slow look holds up what comes after it
        if a.get("text"):
            heard, ask, voice = [*heard, a["text"]], a.get("ask", "") or ask, max(voice, now + behind - ear.ended / RATE)
    return " ".join(heard), ask, voice


def market(text: str) -> str:
    """The index the way it is written. A speech model spells it as it sounds: "Sp", "S and P", "S&P"."""
    return re.sub(r"\b(?:S ?(?:&|and|n|'n'?) ?P|SP|Sp)\b(?:\s?(?:500|five hundred))?(?!\.\w)", "S&P", text)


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
