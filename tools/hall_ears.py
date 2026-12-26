"""The always-on microphone from end to end: the owner's recordings are played into the real hall page as its microphone (Edge's fake audio capture), and what the hall would ask Merlin is compared with what was read.

  python tools/hall_ears.py named|called|follow|talking|effects|stop|echo|busy|startup|talk   (with local/briefenv; first build the hall for it, see BUILD)
  python tools/hall_ears.py check   (named, talking and effects, in the hall and in light mode, one after the other: about 15 minutes, and what came out of each)
  M.E.R.L.I.N. has to be stopped first: it has the graphics card, and without it only the backup model would be tested. --backup does that all the same.
  --light plays them into light mode instead of the hall. "effects": one of the hall's short sounds just before each sentence, in the middle of it (where none may start) and after it; the first and the last are in the microphone's sound too, as a room would add them.
  options: --loud (he is really heard, so the browser's echo canceller works while the recordings are its microphone)   --room --nobody-else-is-here (his voice and the recordings really come out of the loudspeakers, and the real microphone hears both; but the echo canceller takes out whatever the computer plays, so this is right for his own voice, and for the recordings only while he is silent)   --pause 1.2 (seconds between the name and the question in "called")   --gaps 30,12,12 ("talk": seconds of quiet after each sentence, and no name; else the later ones begin with his name and may interrupt him)   --only 2,3,4   --show (leaves the window open until Enter)   --page http://localhost:3110

It has a briefing of its own (port 8797, an empty vault, no news, no bank), an empty hub and a window with its own profile, so nothing of the owner's is touched. Nothing is sent anywhere,
except in "talk", where Merlin really answers: marked as a test, so it isn't counted and never asks Grok. What was heard goes to local/dev/out/ears-*.json; the sentences stay in local/.
"""
import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from briefing import always, brain, config, ears, names, server, voice  # noqa: E402
from briefing.private import Private  # noqa: E402
from briefing.store import Hidden  # noqa: E402

PORT, HUB, HALL = 8797, 8798, 3110
BUILD = "cd frontend; $env:MERLIN_DIST_DIR='.next-test'; $env:NEXT_PUBLIC_BRIEFING_URL='http://127.0.0.1:8797'; $env:NEXT_PUBLIC_API_URL='http://127.0.0.1:8798'; $env:NEXT_PUBLIC_EFFECTS='1'; npx next build; git checkout tsconfig.json"
OUT, QUIET = ROOT / "local" / "dev" / "out", getattr(subprocess, "CREATE_NO_WINDOW", 0)
AHEAD = 0.07  # seconds between the reading of the file and the first sound out of it, less what the first microphone is behind; `lag` shows whether it is right
RATE, LEAD, PAUSE = ears.RATE, 3.0, 0.5  # seconds of quiet before the first word, and after the name when he is called first
LONG = "Iron Man is a film from 2008, Sir. Jon Favreau directed it, and the screenwriters built the story around Tony Stark, an inventor who is captured and builds a suit of armor to escape. Robert Downey Junior plays him, and the film began a long series. It was praised for its humor and its pace, and it earned more than half a billion dollars around the world."


class Hub(BaseHTTPRequestHandler):
    """An empty hub: enough for the hall to open."""

    def do_GET(self):
        body = b"[]" if "submissions" in self.path else b"{}"
        self.send_response(200)
        for k, v in (("Access-Control-Allow-Origin", "*"), ("Access-Control-Allow-Headers", "*"), ("Content-Type", "application/json"), ("Content-Length", str(len(body)))):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    do_POST = do_OPTIONS = do_GET

    def log_message(self, *a):
        pass


def briefing(folder: Path, answer, real: bool):
    """The real briefing program with nothing in it. `answer`: what he says instead of thinking, unless `real`."""
    data, own = folder / "data", config.load()
    data.mkdir()
    import _winapi
    for part in ("speech", "voice"):  # the models, not copied
        _winapi.CreateJunction(str(config.path(own["data"]) / part), str(data / part))
    pages = [f"http://localhost:{HALL}", f"http://127.0.0.1:{HALL}"]
    cfg = {**own, "port": PORT, "data_path": str(data), "vault": str(folder / "vault"), "pages": pages, "hall": pages, "follow": False, "backup_password": "", "vault_copies": [], "watch": {}, "backups": [], "home": None}
    server.refresh, server.waiting = lambda *a, **k: {}, lambda *a, **k: []
    server.write.morning = lambda *a, **k: None
    private = Private(cfg)
    private.vault.hold()
    s = server.serve(cfg, Hidden.take(private.vault, data / "cache.sqlite"), brain.choose(cfg), private)
    private.nearby = private.place.changed = lambda: None
    private.place.update, private.playing, s.worker.window.start = lambda *a: None, lambda: "", lambda: None
    s.worker.ears.names = lambda: ["Merlin", *{w: 0 for t, _ in clips() for w in names.unusual(t) if "." not in w}]  # the real vault holds these: tickers, banks, titles of entries
    private.home.note("spoken", time.strftime("%Y-%m-%d"))  # no briefing at the start
    ask = private.talk.ask

    def really(b):
        out = ask({**b, "test": True})
        answer({"asked": b.get("text", ""), "said": out.get("said", ""), "by": out.get("by", "")})
        return out
    private.talk.ask = really if real else (lambda b: {"heard": b.get("text", ""), "who": "merlin", "name": "Merlin", "said": answer(b.get("text", "")), "sources": [], "do": {}, "later": "", "by": ""})
    s.worker.start()
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def track(parts: list, file: Path) -> list:
    """The microphone's sound as Edge wants it, and [(from, to)] in seconds for each part. `parts`: (sound, seconds of quiet after it)."""
    all_, at, where = [numpy.zeros(int(LEAD * RATE))], LEAD, []
    for sound, gap in parts:
        where.append((at, at + len(sound) / RATE + gap))
        all_ += [sound, numpy.random.default_rng(1).normal(0, 0.0002, int(gap * RATE))]
        at = where[-1][1]
    x = numpy.concatenate(all_)
    f = numpy.fft.rfft(x)
    up = numpy.fft.irfft(numpy.concatenate([f, numpy.zeros(len(x) * 3 // 2 + 1 - len(f))]), len(x) * 3) * 3
    with wave.open(str(file), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(RATE * 3)
        w.writeframes((numpy.clip(up, -1, 1) * 32767).astype("<i2").tobytes())
    return where


def in_step(file: Path, since, stop) -> None:
    """Edge plays its microphone's file from the beginning whenever a page opens the microphone, and the hall opens a second one while he speaks. So the file always begins with what the first one is hearing at this moment."""
    with wave.open(str(file)) as w:
        rate, all_ = w.getframerate(), w.readframes(w.getnframes())
    beside = file.with_suffix(".next")
    while not stop.is_set():
        if since():
            at = int((time.monotonic() - since() + AHEAD) * rate) * 2
            with wave.open(str(beside), "wb") as w:
                w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
                w.writeframes(all_[at:at + 40 * rate * 2] or bytes(rate * 2))
            try:
                os.replace(beside, file)
            except OSError:  # it is being read
                pass
        stop.wait(0.05)


def lag(calm: bytes, plain: bytes) -> float:
    """How many milliseconds the second microphone is behind the first, by where the two fit best."""
    a, b = (numpy.frombuffer(x, "<i2").astype(float) for x in (calm, plain))
    n = 2 * len(a)
    c = numpy.fft.irfft(numpy.fft.rfft(a, n) * numpy.conj(numpy.fft.rfft(b, n)), n)
    k = int(numpy.argmax(c))
    return round((k if k < n // 2 else k - n) / RATE * 1000)


def clips() -> list:
    """[(sentence, sound)] of what the owner has read for the recorder."""
    e = ears.Ears({**config.load(), "data_path": str(config.path(config.load()["data"]))})
    return [(s, load(e._clip(n))) for n, s in enumerate(e.sentences()) if e._clip(n).exists()]


def load(file: Path):
    with wave.open(str(file)) as w:
        return numpy.frombuffer(w.readframes(w.getnframes()), "<i2") / 32768


def spoken(text: str):
    """A word or two in another man's voice, made on this computer: the owner has read no sentence that begins with the name."""
    v = voice.Voice({"data_path": str(config.path(config.load()["data"]))})
    with wave.open(io.BytesIO(v.say(text, "michael"))) as w:
        a, rate = numpy.frombuffer(w.readframes(w.getnframes()), "<i2") / 32768, w.getframerate()
    n = int(len(a) * RATE / rate)
    y = numpy.fft.irfft(numpy.fft.rfft(a)[:n // 2 + 1], n) * n / len(a)
    k = numpy.flatnonzero(abs(y) > 0.01)
    return 1.4 * y[k[0]:k[-1]]


def edge(folder: Path, url: str, sound: Path, loud: bool = False):
    exe = next(p for p in (Path(os.environ[k]) / "Microsoft/Edge/Application/msedge.exe" for k in ("ProgramFiles(x86)", "ProgramFiles")) if p.exists())
    mic = [f"--use-file-for-fake-audio-capture={sound}%noloop", "--use-fake-device-for-media-stream", *([] if loud else ["--mute-audio"])] if sound else []
    return subprocess.Popen([str(exe), f"--app={url}", f"--user-data-dir={folder / 'edge'}", "--force_high_performance_gpu", "--start-maximized", "--no-first-run", "--no-default-browser-check", "--disable-sync", *mic, "--use-fake-ui-for-media-stream",
                             "--disable-backgrounding-occluded-windows", "--disable-features=msEdgeSidebarV2,Translate,CalculateNativeWinOcclusion", "--autoplay-policy=no-user-gesture-required", "--remote-debugging-port=0"], creationflags=QUIET)


def steer(folder: Path):
    """A way to tell the page something: tell(number, method, ...)."""
    import base64
    import socket
    import struct
    port = 0
    for _ in range(100):
        try:
            port = int((folder / "edge" / "DevToolsActivePort").read_text().split()[0])
            page = next(p for p in json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json")) if "/hall" in p["url"])
            break
        except (OSError, ValueError, IndexError, StopIteration):
            time.sleep(0.2)
    else:
        raise SystemExit("The window can't be steered.")
    line = socket.create_connection(("127.0.0.1", port))
    line.sendall(f"GET /{page['webSocketDebuggerUrl'].split('/', 3)[3]} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode()}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
    if b" 101 " not in line.recv(4096):
        raise SystemExit("The window can't be steered.")

    def tell(n: int, method: str, **params) -> None:
        body = json.dumps({"id": n, "method": method, "params": params}).encode()
        line.sendall(b"\x81" + (struct.pack("!B", 128 | len(body)) if len(body) < 126 else struct.pack("!BH", 254, len(body))) + bytes(4) + body)

    def drain() -> None:
        try:
            while line.recv(65536):
                pass
        except OSError:
            pass

    threading.Thread(target=drain, daemon=True).start()
    return tell


def busy(folder: Path) -> None:
    """Keeps the page as busy as it gets: the mouse moves all the time, so the picture turns, and every third of a second its program stands still for 120 ms."""
    tell = steer(folder)

    def move() -> None:
        tell(1, "Runtime.evaluate", expression="setInterval(() => { const t = performance.now(); while (performance.now() - t < 120); }, 330)")
        n = 2
        try:
            while True:
                tell(n, "Input.dispatchMouseEvent", type="mouseMoved", x=200 + n * 23 % 900, y=200 + n * 11 % 400)
                n += 1
                time.sleep(0.03)
        except OSError:
            pass  # the window is closed
    threading.Thread(target=move, daemon=True).start()


EFFECTS = ("chime", "slam", "thump", "whoosh", "clink")  # in turn


def effects(folder: Path, moments: list, now) -> None:
    """Plays one at each of these moments, in seconds of the track. `now`: where the track is."""
    tell = steer(folder)
    tell(1, "Runtime.evaluate", expression="__effects.wake()", userGesture=True)

    def play() -> None:
        for n, at in enumerate(moments):
            while now() < at:
                time.sleep(0.005)
            try:
                tell(n + 2, "Runtime.evaluate", expression=f"__effects.{EFFECTS[n % len(EFFECTS)]}(1)")
            except OSError:
                return  # the window is closed
    threading.Thread(target=play, daemon=True).start()


def picked_up(file: Path, moments: list) -> None:
    """Adds to the track what a microphone beside the loudspeaker would hear of the effects: half as loud as the loudest of them, which is more than the echo canceller usually has to deal with."""
    with wave.open(str(file)) as w:
        rate, x = w.getframerate(), numpy.frombuffer(w.readframes(w.getnframes()), "<i2") / 32768
    t = numpy.arange(int(0.6 * rate)) / rate
    bell = sum(g * numpy.sin(2 * numpy.pi * f * t) * numpy.exp(-t * 9) for f, g in ((196, 0.5), (392, 0.29), (587, 0.19), (988, 0.08)))
    blow = numpy.sin(2 * numpy.pi * 48 * t) * numpy.exp(-t * 14) + 0.3 * numpy.random.default_rng(2).normal(0, 1, len(t)) * numpy.exp(-t * 60)
    for n, at in moments:
        i, s = int(at * rate), bell if n % 2 == 0 else blow
        part = x[i:i + len(s)]
        part += 0.08 * s[:len(part)] / abs(s).max()
    with wave.open(str(file), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes((numpy.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def aloud(file: Path) -> None:
    """The same track out of the laptop's loudspeakers, as somebody in the room."""
    import soundcard
    with wave.open(str(file)) as w:
        x = numpy.frombuffer(w.readframes(w.getnframes()), "<i2").astype("float32") / 32768
    soundcard.default_speaker().play(x, samplerate=RATE * 3)


def end(folder: Path) -> None:
    import psutil
    for p in psutil.process_iter(["name"]):
        try:
            if p.info["name"] == "msedge.exe" and str(folder).lower() in " ".join(p.cmdline()).lower():
                p.kill()
        except psutil.Error:
            pass


class Watch:
    """Writes down what comes from the page and what goes back, without changing any of it."""

    def __init__(self, s, push: tuple = ()):
        """`push`: when a question is put in his ears, in seconds, so that he talks without anybody in the room."""
        push = list(push)
        self.rows, self.sound, self.looks, self.first, self.both = [], [], [], 0.0, [[]]
        ear, w = s.worker.always, s.worker
        feed, hear = ear.feed, ear.hear

        def heard(sound, *a, **k):
            t = time.monotonic()
            got = hear(sound, *a, **k)
            self.looks.append({"at": round(t - self.first, 2), "took": round(time.monotonic() - t, 2), "frames": len(sound) // 1024, "model": w.ears.name(), "text": got[0] if isinstance(got, tuple) else got})
            return got

        def fed(sound, one, speaking, open_, own, *a, **k):
            t = time.monotonic()
            self.first = self.first or t
            out = feed(sound, one, speaking, open_, own, *a, **k)
            size, twice = 2 * always.FRAME, [n for n, x in enumerate(speaking) if x != "0"]
            his = [(i, n) for i, n in enumerate(twice) if speaking[n] == "1"]
            again = sound[size * len(speaking):]  # after the frames come those with his echo, a second time
            if his:
                self.both[-1] += [(sound[n * size:(n + 1) * size], again[i * size:(i + 1) * size]) for i, n in his]
            elif self.both[-1]:
                self.both.append([])
            sound = sound[:size * len(speaking)]
            self.sound.append(sound)
            if push and t - self.first > push[0]:  # he begins anew each time, with an echo canceller that knows nothing yet
                push.pop(0)
                out = {"speech": False, "text": "echo"} if len(push) % 2 else {"speech": False, "text": "", "called": True, "who": "merlin", "pushed": True}
                if out.get("called"):
                    ear.due = ear.count + always.ASKED * always.FRAME  # now he says "Yes, Sir?" and expects a question
            self.rows.append({"wall": round(t - self.first, 2), "sent": sum(map(len, self.sound)) / 2 / RATE, "frames": len(sound) // 1024, "his": speaking.count("1"), "effect": speaking.count("2"), "speaking": speaking, "open": open_, **{k: v for k, v in out.items() if k != "speech" or v}})
            return out
        ear.hear, ear.feed = heard, fed


def spans(rows: list, kind: str = "1") -> list:
    """[(from, to)] in seconds when he was heard, or an effect ("2")."""
    out, at = [], 0.0
    for r in rows:
        for x in r["speaking"]:
            at += always.FRAME / RATE
            if x == kind:
                if out and at - out[-1][1] < (1 if kind == "1" else 0.1):
                    out[-1][1] = round(at, 1)
                else:
                    out.append([round(at, 1), round(at, 1)])
    return out


def run(scene: str, only: list, show: bool, page: str, room: bool = False, loud: bool = False, gaps: list = (), light: bool = False, backup: bool = False) -> dict:
    folder = Path(tempfile.mkdtemp(prefix="merlin-ears-"))
    all_ = clips()
    picked = [all_[n] for n in only] if only else all_
    said, hush, name = [], 2.6, spoken("Merlin.")
    meant = [s for s, _ in picked]
    if scene == "called":  # the name, a breath, and the question while he still says "Yes, Sir?"
        parts = [(numpy.concatenate([name, numpy.zeros(int(PAUSE * RATE)), x]), hush) for _, x in picked]
    elif scene == "echo":  # one question, and then only his own voice
        parts, meant = [(numpy.zeros(RATE), 26.0)], [""]
    elif scene == "stop":  # he talks at length, and is cut short: by a word, by his name, by both
        words = ["Stop.", "Merlin.", "Merlin, stop."]
        ask = picked[0][1]
        parts = [p for w_ in words for p in ((numpy.concatenate([name, ask[int(0.45 * RATE):]]), 7.0), (spoken(w_), 5.0))]
        meant = [m for m_ in ("stop", "", "stop") for m in (picked[0][0], m_)]
    elif scene in ("named", "talking", "startup", "busy", "effects"):
        parts = [(numpy.concatenate([name, x[int(0.45 * RATE):]]), hush) for _, x in picked]
    else:  # one name, and then as in a conversation
        parts, meant = [(name, 3.0)] + [(x if scene != "talk" or gaps else numpy.concatenate([name, x[int(0.45 * RATE):]]) if n else x, gaps[n] if gaps else 16.0 if scene == "talk" else hush) for n, (_, x) in enumerate(picked)], ["", *meant]
    parts[-1] = (parts[-1][0], parts[-1][1] + 3)  # so that a late answer to the last one still counts
    where, moments = track(parts, folder / "mic.wav"), []
    if scene == "effects":
        long = [len(x) / RATE for x, _ in parts]
        moments = [m for (a, b), s in zip(where, long) for m in (a - 0.25, a + s / 2, b - 1.0)]
        picked_up(folder / "mic.wav", [(n, m) for n, m in enumerate(moments) if n % 3 != 1])

    def answer(text) -> str:
        said.append(text)
        if not isinstance(text, str):
            print(f"  {time.monotonic() - w.first:5.1f} s  {text['asked'] or '(goes on)'}  ->  {text['said']}   [{text['by']}]", flush=True)
        return LONG if scene in ("talking", "startup", "echo", "busy", "stop") else "Very good, Sir."
    hub = ThreadingHTTPServer(("127.0.0.1", HUB), Hub)
    threading.Thread(target=hub.serve_forever, daemon=True).start()
    s = briefing(folder, answer, scene == "talk")
    hall = subprocess.Popen(["node", str(ROOT / "frontend/node_modules/next/dist/bin/next"), "start", "-H", "127.0.0.1", "-p", str(HALL)], cwd=ROOT / "frontend", env={**os.environ, "MERLIN_DIST_DIR": ".next-test", "MERLIN_LIGHT_AT": "0"}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=QUIET)
    w, over = Watch(s, (3, 9, 15, 21) if scene == "echo" else ()), threading.Event()
    try:
        until = time.monotonic() + 60
        while scene != "startup" and time.monotonic() < until and not (s.worker.private.warm.state()["ready"] and s.worker.ears.card):
            time.sleep(0.3)
        print(f"ready: {s.worker.private.warm.state()}, on the card: {bool(s.worker.ears.card)}, using {s.worker.ears.name()}", flush=True)
        if not s.worker.ears.card and not backup and scene != "startup":
            raise SystemExit("There is no room for the main speech model on the graphics card, so nothing was tested. --backup tests the backup model.")
        edge(folder, page + ("/hall/light" if light else "/hall"), None if room else folder / "mic.wav", loud)
        if scene == "busy":
            busy(folder)
        if not room:
            threading.Thread(target=in_step, args=(folder / "mic.wav", lambda: w.first and w.first - 0.128, over), daemon=True).start()
        until = time.monotonic() + 60
        while not w.first and time.monotonic() < until:
            time.sleep(0.1)
        if moments:
            effects(folder, moments, lambda: time.monotonic() - w.first + 0.128)
        if room:
            threading.Thread(target=aloud, args=(folder / "mic.wav",), daemon=True).start()
        time.sleep(where[-1][1] + 2)
        if show:
            input("Enter closes it. ")
    finally:
        over.set()
        end(folder)
        hall.kill()
        s.shutdown()
        hub.shutdown()
        got = numpy.frombuffer(b"".join(w.sound), "<i2")
        if not room:  # what a real microphone hears is never saved: somebody else may be talking there
            with wave.open(str(OUT / f"ears-{scene}{'-light' if light else ''}{'-loud' if loud else ''}.wav"), "wb") as f:
                f.setnchannels(1), f.setsampwidth(2), f.setframerate(RATE)
                f.writeframes(got.tobytes())
    # which sentence something belongs to: by how much sound had come in when it was heard
    texts = [r for r in w.rows if r.get("text") or r.get("called") or r.get("cut") or r.get("over")]
    lines, wrong, words = [], 0, 0
    for (a, b), m in zip(where, meant):
        here = [r for r in texts if a + 0.2 < r["sent"] <= b + 0.2 or scene == "echo"]
        heard = " ".join(r["text"] for r in here if r.get("text"))
        bad, n = ears.mistakes(m, heard) if m else (0 if any(r.get("called") for r in here) else 1, 1)
        if scene == "echo":  # nobody spoke but him, so nothing may come of it, and he may not stop
            bad, n, m = sum(bool(r.get("text") or r.get("called") or r.get("cut")) for r in texts if r.get("text") != "echo" and not r.get("pushed")), 0, "(only his own voice)"
        wrong, words = wrong + bad, words + n
        lines.append({"meant": m or "Merlin.", "heard": heard, "wrong": bad, "asks": next((r["ask"] for r in here if r.get("ask")), ""), "events": here, "looks": [x for x in w.looks if a < x["at"] <= b + 1 or scene == "echo"]})
    result = {"scene": scene, "at": time.strftime("%Y-%m-%d %H:%M"), "wrong": wrong, "words": words, "models": sorted({x["model"] for x in w.looks}), "sound": round(len(got) / RATE, 1), "wall": w.rows[-1]["wall"] if w.rows else 0, "most frames at once": max((r["frames"] for r in w.rows), default=0), "slowest look": max((x["took"] for x in w.looks), default=0), "second microphone behind by ms": [lag(*(b"".join(x) for x in zip(*b))) for b in w.both if len(b) > 30 and any(any(x[0]) for x in b)], "he spoke": round(sum(r["his"] for r in w.rows) * always.FRAME / RATE, 1), "he was heard": spans(w.rows), "effects were heard": spans(w.rows, "2"), "asked": said, "lines": lines}
    (OUT / f"ears-{scene}{'-light' if light else ''}{'-room' if room else '-loud' if loud else ''}.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    try:
        s.worker.private.vault._hold and s.worker.private.vault._hold.close()
        for part in ("speech", "voice"):
            os.rmdir(folder / "data" / part)  # only the way to the models, never what is behind it
        shutil.rmtree(folder, ignore_errors=True)
    except OSError as e:
        print("left behind:", folder, e)
    return result


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("scene", choices=["named", "called", "follow", "talking", "effects", "echo", "stop", "busy", "startup", "talk", "check"])
    a.add_argument("--room", action="store_true")
    a.add_argument("--nobody-else-is-here", action="store_true")
    a.add_argument("--loud", action="store_true")
    a.add_argument("--pause", type=float, default=PAUSE)
    a.add_argument("--gaps", default="")
    a.add_argument("--only", default="")
    a.add_argument("--show", action="store_true")
    a.add_argument("--light", action="store_true")
    a.add_argument("--backup", action="store_true")
    a.add_argument("--page", default=f"http://localhost:{HALL}")
    o = a.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if not (ROOT / "frontend" / ".next-test" / "BUILD_ID").exists():
        sys.exit(f"Build the hall for it first:\n  {BUILD}")
    if not o.backup:
        try:
            urllib.request.urlopen("http://127.0.0.1:8787/health", timeout=3).close()
        except OSError:
            pass
        else:
            sys.exit("M.E.R.L.I.N. is running and has the graphics card, so only the backup model could be tested. Stop M.E.R.L.I.N. first, then run this again.")
    if o.scene == "check":
        bad = 0
        for light in ([], ["--light"]):
            for scene in ("named", "talking", "effects"):
                out = subprocess.run([sys.executable, __file__, scene, "--page", o.page, *light, *(["--loud"] if o.loud else []), *(["--backup"] if o.backup else [])], capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL)
                said = next((x for x in out.stdout.splitlines() if x.startswith(f"{scene}: ")), "") or (out.stderr or out.stdout).strip()[-300:]
                wrong = re.match(rf"{scene}: (\d+) of", said)
                bad += not wrong or int(wrong[1]) > 1
                print(f"{'light mode' if light else 'hall':10} {said.split(';')[0]}", flush=True)
        sys.exit(f"{bad} of 6 have more than 1 word wrong or didn't run." if bad else 0)
    if o.room and not o.nobody_else_is_here:
        sys.exit("--room listens with the real microphone. Ask everybody in the room first, or do it when nobody is there: then add --nobody-else-is-here.")
    globals()["PAUSE"] = o.pause
    r = run(o.scene, [int(n) for n in o.only.split(",") if n], o.show, o.page, o.room, o.loud, [float(x) for x in o.gaps.split(",") if x], o.light, o.backup)
    if o.scene == "echo":
        print("echo: his own voice counted as the owner's", r["wrong"], "times in the", r["he spoke"], "s that he spoke")
    print(f"{r['scene']}: {r['wrong']} of {r['words']} words wrong, {', '.join(r['models'])}; {r['sound']} s of sound in {r['wall']} s, slowest look {r['slowest look']} s, at most {r['most frames at once']} frames at once; he spoke for {r['he spoke']} s; second microphone behind by {r['second microphone behind by ms']} ms")
    for x in r["lines"]:
        print(f"  {x['wrong']}  {x['meant']}  ->  {x['heard'] or '(nothing)'}" + (f"   asks: {x['asks']}" if x["asks"] else ""))
    if r["effects were heard"]:
        print("effects sounded at", ", ".join(f"{a} to {b} s" for a, b in r["effects were heard"]))
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
