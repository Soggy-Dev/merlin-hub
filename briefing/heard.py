"""The last ten things he heard, to look into when he got something wrong: the sound, the words, the model and the time. Off unless the owner turns it on under the gear.
Only what was taken as meant for him is kept, never what was said without a name. It stays in local/, goes after a day, and one button deletes it."""
import io
import json
import re
import secrets as chance
import threading
import time
import wave
from pathlib import Path
from typing import Any, Dict, List

MOST, DAY = 10, 86_400
RATE = 16_000


class Heard:
    def __init__(self, folder: Path):
        self.folder, self.lock = Path(folder), threading.Lock()

    @property
    def on(self) -> bool:
        return (self.folder / "on").exists()  # a file, so that it can be set while the private files are locked

    def turn(self, on: bool) -> None:
        """Turned off, what was kept is deleted too."""
        if on:
            self.folder.mkdir(parents=True, exist_ok=True)
            (self.folder / "on").touch()
        else:
            (self.folder / "on").unlink(missing_ok=True)
            self.forget()

    def _files(self) -> List[Path]:
        """The newest first. The name begins with the time."""
        return sorted(self.folder.glob("*.json"), reverse=True) if self.folder.is_dir() else []

    def _drop(self, f: Path) -> None:
        f.with_suffix(".wav").unlink(missing_ok=True)
        f.unlink(missing_ok=True)

    def keep(self, sound: bytes, text: str, what: Dict[str, Any], model: str, way: str) -> None:
        """`sound`: 16-bit, 16 kHz, one channel. `what`: what he made of it. Never fails: hearing goes on without it."""
        if not self.on:
            return
        try:
            out, now = io.BytesIO(), time.time()
            with wave.open(out, "wb") as w:
                w.setnchannels(1), w.setsampwidth(2), w.setframerate(RATE)
                w.writeframes(sound)
            meant = what.get("text") or ("his name" if what.get("called") else "")
            row = {"id": f"{int(now * 1000)}-{chance.token_hex(4)}", "at": now, "heard": text, "meant": meant, "ask": what.get("ask", ""), "model": model, "way": way, "seconds": round(len(sound) / 2 / RATE, 1)}
            with self.lock:
                (self.folder / f"{row['id']}.wav").write_bytes(out.getvalue())
                (self.folder / f"{row['id']}.json").write_text(json.dumps(row, ensure_ascii=False), encoding="utf-8")
            self.tidy()
        except OSError as e:
            print(f"[briefing] last heard: {type(e).__name__}", flush=True)

    def tidy(self) -> None:
        """At most ten, and none older than a day. A sound without its words goes too."""
        with self.lock:
            for n, f in enumerate(self._files()):
                if n >= MOST or time.time() - int(f.stem.split("-")[0]) / 1000 > DAY:
                    self._drop(f)
            for f in self.folder.glob("*.wav") if self.folder.is_dir() else []:
                if not f.with_suffix(".json").exists():
                    f.unlink(missing_ok=True)

    def forget(self) -> int:
        with self.lock:
            files = self._files()
            for f in files:
                self._drop(f)
        self.tidy()
        return len(files)

    def rows(self) -> Dict[str, Any]:
        self.tidy()
        out = []
        for f in self._files():
            try:
                out.append(json.loads(f.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                pass
        return {"on": self.on, "rows": out}

    def sound(self, one: str) -> bytes:
        """The recording as a WAV, or nothing."""
        f = self.folder / f"{one}.wav"
        return f.read_bytes() if re.fullmatch(r"\d{13}-[0-9a-f]{8}", one) and f.exists() else b""
