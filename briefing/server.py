"""Answers the hall on this computer only, and reads the sources on their schedule."""
import json
import secrets as chance
import socket
import sys
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict

from . import always, caller, hall_window
from . import ears as speech
from . import machine, music, names, talk, warm, write
from .sources.inside import memory
from .brain import game
from .catalog import SOURCES
from .net import Reader
from .private import Private, Refusal

LONGEST = 600  # letters in a question
NEAR = ("weather", "warnings", "airspace", "near_news", "topics", "calendar")
READING = threading.Lock()  # one reading of the sources at a time, whoever asks
LISTENERS = threading.BoundedSemaphore(3)  # open halls that may follow the music at once


def due(source, state: Dict[str, Any], now: float) -> bool:
    if not state:
        return True
    if state["fails"]:  # wait longer after each failure, but never longer than a day
        return now - state["tried"] > min(86400, 300 * 2 ** min(state["fails"], 9), max(300, source.minutes * 60))
    return now - (state["ok"] or 0) > source.minutes * 60


def refresh(cfg, store, only=None, force=False) -> Dict[str, str]:
    """Reads every source whose time has come. One that fails never stops the others."""
    with READING:
        return _refresh(cfg, store, only, force)


def waiting(cfg, store, only=None, force=False) -> list:
    states = store.state()
    return [s for s in SOURCES if (not only or s.name in only) and s.ready(cfg) and (force or due(s, states.get(s.name), time.time()))]


def _refresh(cfg, store, only, force) -> Dict[str, str]:
    said: Dict[str, str] = {}

    def one(s) -> None:
        try:
            said[s.name] = f"{store.put(s.name, s.fetch(cfg, Reader(s.hosts(cfg))), s.replace)} read"
        except Exception as e:
            store.failed(s.name, f"{type(e).__name__}: {e}")
            said[s.name] = f"failed: {type(e).__name__}"
    todo = waiting(cfg, store, only, force)
    if only and len(todo) > 1:  # somebody is looking: side by side
        with ThreadPoolExecutor(len(todo)) as all_at_once:
            list(all_at_once.map(one, todo))
    else:
        for s in todo:
            one(s)
    return said


class Worker(threading.Thread):
    def __init__(self, cfg, store, brain, private=None):
        super().__init__(daemon=True)
        self.private, self.near = private, threading.Lock()
        if private:
            private.store, private.nearby = store, self.soon
            private.reading_near = self.near.locked
            private.place.changed = self.soon
        self.cfg, self.store, self.brain, self.busy, self.ears = cfg, store, brain, threading.Lock(), speech.Ears(cfg)
        if private:
            private.ears, private.talk = self.ears, talk.Talk(cfg, store, private, brain)
            self.ears.chosen, self.ears.names = private.ears_model, lambda: names.gather(private, store)
            private.playing = game
            self.warm = private.warm = warm.Warm(cfg, brain, self.ears, private.lines)
            self.window = hall_window.Window()
            self.always = always.Listener(self.ears.catch, private.talk.clear, keep=self.ears.met)

    def stay(self) -> bool:
        """Whether the ears and the voice stay in memory: always, unless little of it is left and the hall is closed."""
        return bool(self.private) and (self.private.open() or memory()["free"] >= warm.SHORT)

    def run(self):
        if self.private:
            self.warm.start()
            self.window.start()
        while True:
            try:
                self.ears.rest(keep=self.stay())
                if self.private and self.private.place.due():
                    self.private.place.update(self.store)
                refresh(self.cfg, self.store)
                if time.strftime("%H:%M") >= self.cfg["brief_at"] and not self.store.brief(time.strftime("%Y-%m-%d")):
                    with self.busy:
                        write.morning(self.cfg, self.store, self.brain)
            except Exception as e:
                print(f"[briefing] {type(e).__name__}: {e}", flush=True)
            try:
                if self.private:
                    self.private.read_all(brain=self.brain)
                    self.private.price_all()
                    self.private.voice.rest(keep=self.stay())
            except Exception as e:  # only its kind: what it says could hold something private
                print(f"[briefing] private: {type(e).__name__}", flush=True)
            for _ in range(6):
                if self.private and self.private.talk.turns and machine.locked():
                    self.private.talk.forget()
                time.sleep(5)

    def nearby(self):
        """Finds the place again if that is due, then reads what depends on it."""
        if self.private.place.due():
            self.private.place.update(self.store)
        refresh(self.cfg, self.store, only=NEAR)

    def soon(self):
        """The same, at once and in the background, for a hall that was just opened or a network that changed."""
        if not self.private.place.due() and not waiting(self.cfg, self.store, NEAR):
            return

        def go():
            if not self.near.acquire(blocking=False):
                return
            try:
                self.nearby()
            except Exception as e:
                print(f"[briefing] place: {type(e).__name__}", flush=True)
            finally:
                self.near.release()
        threading.Thread(target=go, daemon=True).start()


def handler(cfg, store, brain, worker, private=None):
    hosts = {f"127.0.0.1:{cfg['port']}", f"localhost:{cfg['port']}"}

    class Handler(BaseHTTPRequestHandler):
        server_version, sys_version, timeout = "briefing", "", 30

        def allowed(self) -> bool:
            """Only this computer, by its own name, and only the hall's pages: a website that is open in the browser gets nothing."""
            origin = self.headers.get("Origin")
            if self.client_address[0] != "127.0.0.1" or self.headers.get("Host") not in hosts or (origin and origin not in cfg["pages"]) or (not origin and self.headers.get("Sec-Fetch-Site", "none") not in ("none", "same-origin")):
                self.reply(403, {"error": "not allowed"})
                return False
            return True

        def take(self, size: int) -> bytes:
            self.taken = True
            return self.rfile.read(size)

        def reply(self, code: int, body: Any) -> None:
            """`body`: something for JSON, or a sound."""
            if self.command == "POST" and not getattr(self, "taken", False):  # refused before it was read: Windows would cut the line before the answer arrives
                size = self.headers.get("Content-Length") or "0"
                self.drop(int(size) if size.isdigit() else 0)
            sound = isinstance(body, bytes)
            data = body if sound else json.dumps(body).encode()
            self.send_response(code)
            origin = self.headers.get("Origin")
            if origin in (cfg["hall"] if self.path.startswith("/private/") else cfg["pages"]):
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
            for k, v in (("Vary", "Origin"), ("Content-Type", "audio/wav" if sound else "application/json; charset=utf-8"), ("Content-Length", str(len(data))), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff")):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def of_the_hall(self) -> bool:
            """Money, calendar and place are for the hall's own page. The dashboard, other programs' pages and anything without an origin get nothing."""
            if private and self.headers.get("Origin") in cfg["hall"] and caller.from_here(self.client_address[1], self.server.server_address[1]):
                return True
            self.reply(403, {"error": "only the hall may ask this"})
            return False

        def told(self, how, given) -> None:
            try:
                self.reply(200, how(given))
            except Refusal as e:
                self.reply(400, {"error": str(e)})
            except Exception as e:
                print(f"[briefing] private: {type(e).__name__}", flush=True)
                self.reply(500, {"error": "That went wrong on this computer. Nothing was changed."})

        def body(self, most: int = 64_000):
            size = int(self.headers.get("Content-Length") or 0) if (self.headers.get("Content-Length") or "0").isdigit() else 0
            if not 0 < size <= most or "application/json" not in (self.headers.get("Content-Type") or ""):
                self.drop(size)
                return None
            try:
                b = json.loads(self.take(size))
                return b if isinstance(b, dict) else None
            except ValueError:
                return None

        def connect(self, one: str) -> None:
            """The window in which Plaid runs. It has an address of its own, apart from the hall, so that Plaid's program can't see the hall, and it may only talk to Plaid and back to here."""
            nonce = chance.token_urlsafe(16)
            page = private.page(one, nonce) if private else None
            data = (page or "<!doctype html><title>Too old</title><p>This window is too old. Close it and press the button in the hall again.").encode()
            self.send_response(200 if page else 404)
            rules = f"default-src 'none'; script-src 'nonce-{nonce}' https://cdn.plaid.com/link/v2/stable/link-initialize.js; frame-src https://cdn.plaid.com/; connect-src 'self' https://production.plaid.com https://sandbox.plaid.com; style-src 'unsafe-inline'; img-src data: https://cdn.plaid.com; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
            for k, v in (("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(data))), ("Cache-Control", "no-store"), ("Referrer-Policy", "no-referrer"), ("X-Content-Type-Options", "nosniff"), ("Content-Security-Policy", rules)):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def listen(self, q: Dict[str, str]) -> None:
            """The next moment from a microphone that is always on, see always.py. Only what was said to one of them comes back; the rest is dropped there, unread and unsaved."""
            size = int(self.headers.get("Content-Length") or 0) if (self.headers.get("Content-Length") or "0").isdigit() else 0
            if not worker.ears.here or size % (2 * always.FRAME) or not 0 < size <= speech.RATE * 2 * 16 or self.headers.get("Content-Type") != "application/octet-stream":
                self.drop(size)
                return self.reply(400, {"error": "not a recording"})
            if why := private.deaf() or ("reading" if time.time() < worker.ears.reading else ""):
                self.drop(size)
                return self.reply(200, {"speech": False, "off": why})
            try:
                self.reply(200, worker.always.feed(self.take(size), q.get("id", "")[:40], q.get("his", "0")[:500], q.get("open") == "1", private.voice.own()))
            except Exception as e:
                print(f"[briefing] listen: {type(e).__name__}", flush=True)
                self.reply(500, {"error": "I couldn’t make that out."})

        def clip(self, q: Dict[str, str]) -> None:
            """One sentence that was read out for the comparison. The only sound that is ever saved, in local/, until the test is over."""
            size = int(self.headers.get("Content-Length") or 0) if (self.headers.get("Content-Length") or "0").isdigit() else 0
            n = int(q.get("n", "-1")) if q.get("n", "").isdigit() else -1
            if not 0 <= n < len(worker.ears.sentences()) or size % 2 or not speech.RATE // 2 < size <= speech.RATE * 2 * 20 or self.headers.get("Content-Type") != "application/octet-stream":
                self.drop(size)
                return self.reply(400, {"error": "not a sentence of the test"})
            worker.ears.keep(n, self.take(size))
            self.reply(200, worker.ears.tested())

        def drop(self, size: int) -> None:
            """Takes in what is refused, up to a point: closing the line on it would lose the answer on its way."""
            self.taken, left = True, min(size, 8_000_000)
            while left > 0 and (got := len(self.rfile.read(min(left, 65_536)))):
                left -= got

        def play(self) -> None:
            """Sends the three levels until the hall closes the line."""
            if not music.here() or not LISTENERS.acquire(blocking=False):
                return self.reply(503, {"error": "not now"})
            try:
                self.send_response(200)
                origin = self.headers.get("Origin")
                if origin in cfg["pages"]:
                    self.send_header("Access-Control-Allow-Origin", origin)
                for k, v in (("Vary", "Origin"), ("Content-Type", "text/event-stream"), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff")):
                    self.send_header(k, v)
                self.end_headers()
                for level in music.levels():
                    self.wfile.write(f"data: {json.dumps(level)}\n\n".encode())
                    self.wfile.flush()
            except OSError:
                pass  # the hall was closed or the switch turned off
            except Exception as e:
                print(f"[briefing] music: {type(e).__name__}: {e}", flush=True)
            finally:
                LISTENERS.release()

        def do_OPTIONS(self):
            if self.allowed():
                self.reply(200, {})

        def do_GET(self):
            if self.path.startswith("/connect/") and self.client_address[0] == "127.0.0.1" and self.headers.get("Host") in hosts and caller.from_here(self.client_address[1], self.server.server_address[1]):
                return self.connect(self.path[9:])  # opened from the hall as a window; the address itself is the ticket, and it is good for one connection
            if not self.allowed():
                return
            if self.path.startswith("/private/"):
                if self.of_the_hall():
                    path, _, query = self.path[9:].partition("?")
                    how = private.gets.get(path)
                    self.told(how, dict(urllib.parse.parse_qsl(query))) if how else self.reply(404, {"error": "not found"})
                return
            if self.path == "/health":
                self.reply(200, {"status": "ok", "music": music.here(), "warm": private.warm.state() if private and private.warm else None})
            elif self.path == "/music":
                self.play()
            elif private and self.path in ("/brief", "/sources") and not self.of_the_hall():  # weather, place and calendar are in there
                return
            elif self.path == "/brief":
                kept = store.brief(time.strftime("%Y-%m-%d"))  # put together again each time, so what was dealt with is gone
                self.reply(200, {**write.compose(cfg, store), "made": kept["made"] if kept else time.time(), "early": not kept, "without_model": kept["without_model"] if kept else "", "hears": worker.ears.here})
            elif self.path == "/sources":
                state = store.state()
                self.reply(200, {"sources": [{"name": s.name, "title": s.title, "ready": s.ready(cfg), "ok": state.get(s.name, {}).get("ok"), "error": state.get(s.name, {}).get("error", "")} for s in SOURCES]})
            else:
                self.reply(404, {"error": "not found"})

        def do_POST(self):
            if self.path.startswith("/connect/"):
                if not private or self.client_address[0] != "127.0.0.1" or not caller.from_here(self.client_address[1], self.server.server_address[1]) or self.headers.get("Host") not in hosts or self.headers.get("Origin") != f"http://{self.headers.get('Host')}":
                    return self.reply(403, {"error": "not allowed"})
                given = self.body()
                return self.told(lambda b: private.finished(self.path[9:], b), given) if given else self.reply(400, {"error": "not an answer"})
            if not self.allowed():
                return
            if self.path.startswith("/private/"):
                if not self.of_the_hall():
                    return
                if self.path.partition("?")[0] == "/private/listen":
                    return self.listen(dict(urllib.parse.parse_qsl(self.path.partition("?")[2])))
                if self.path.partition("?")[0] == "/private/clip":
                    return self.clip(dict(urllib.parse.parse_qsl(self.path.partition("?")[2])))
                how, given = private.posts.get(self.path[9:]), self.body()
                return self.told(how, given) if how and given is not None else self.reply(400 if how else 404, {"error": "not something I can do"})
            if self.path == "/crash":  # the hall's page says that something broke; the answer is whether it may load itself anew
                if not self.of_the_hall():
                    return
                given = self.body(8000)
                if not given or not isinstance(given.get("error"), str):
                    return self.reply(400, {"error": "not an error"})
                return self.reply(200, {"again": worker.window.crash("picture" if given.get("what") == "picture" else "error", given["error"], itself=True)})
            size = int(self.headers.get("Content-Length") or 0) if (self.headers.get("Content-Length") or "0").isdigit() else 0
            if self.path in ("/hear", "/hear?part=1", "/hear?test=1"):
                if not worker.ears.here or size % 2 or not speech.RATE // 2 < size <= speech.RATE * 2 * speech.LONGEST or self.headers.get("Content-Type") != "application/octet-stream":
                    self.drop(size)
                    return self.reply(400, {"error": "not a recording of up to a minute"})
                try:
                    return self.reply(200, {"text": worker.ears.hear(self.take(size), quick=True)} if self.path.endswith("part=1") else worker.ears.listen(self.take(size), keep=not self.path.endswith("test=1")))
                except Exception as e:
                    print(f"[briefing] hear: {type(e).__name__}: {e}", flush=True)
                    return self.reply(500, {"error": "I couldn’t make that out. Type the question instead."})
            if self.path != "/ask" or not 0 < size < 8000 or "application/json" not in (self.headers.get("Content-Type") or ""):
                self.drop(size)
                return self.reply(404 if self.path != "/ask" else 400, {"error": "not a question"})
            try:
                question = " ".join(str(json.loads(self.take(size))["question"]).split())
            except (ValueError, KeyError, TypeError):
                question = ""
            if not 2 <= len(question) <= LONGEST:
                return self.reply(400, {"error": f"A question has 2 to {LONGEST} letters."})
            if private and not self.of_the_hall():
                return
            with worker.busy:  # one at a time: the model is heavy
                try:
                    self.reply(200, write.answer(cfg, store, brain, question))
                except Exception as e:
                    print(f"[briefing] ask: {type(e).__name__}: {e}", flush=True)
                    self.reply(500, {"error": "That went wrong. The briefing's log says why."})

        def log_message(self, *args):  # questions and addresses stay out of the log
            pass

    return Handler


class Alone(ThreadingHTTPServer):
    """Windows would let a second program share the port and answer in this one's place. Here the port has one owner."""
    allow_reuse_address = sys.platform != "win32"
    daemon_threads = True

    def server_bind(self):
        if sys.platform == "win32":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def serve(cfg, store, brain, private=None) -> ThreadingHTTPServer:
    worker = Worker(cfg, store, brain, private)
    server = Alone(("127.0.0.1", cfg["port"]), handler(cfg, store, brain, worker, private))
    server.worker = worker
    if private and cfg.get("follow", True):
        private.place.watch()
    return server
