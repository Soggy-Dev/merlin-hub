"""Answers the hall on this computer only, and reads the sources on their schedule."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict

from . import ears as speech
from . import music, write
from .catalog import SOURCES
from .net import Reader

LONGEST = 600  # letters in a question
LISTENERS = threading.BoundedSemaphore(3)  # open halls that may follow the music at once


def due(source, state: Dict[str, Any], now: float) -> bool:
    if not state:
        return True
    if state["fails"]:  # wait longer after each failure, but never longer than a day
        return now - state["tried"] > min(86400, 300 * 2 ** min(state["fails"], 9), max(300, source.minutes * 60))
    return now - (state["ok"] or 0) > source.minutes * 60


def refresh(cfg, store, only=None, force=False) -> Dict[str, str]:
    """Reads every source whose time has come. One that fails never stops the others."""
    said, states = {}, store.state()
    for s in SOURCES:
        if (only and s.name not in only) or not s.ready(cfg) or not (force or due(s, states.get(s.name), time.time())):
            continue
        try:
            said[s.name] = f"{store.put(s.name, s.fetch(cfg, Reader(s.hosts(cfg))), s.replace)} read"
        except Exception as e:
            store.failed(s.name, f"{type(e).__name__}: {e}")
            said[s.name] = f"failed: {type(e).__name__}"
    return said


class Worker(threading.Thread):
    def __init__(self, cfg, store, brain):
        super().__init__(daemon=True)
        self.cfg, self.store, self.brain, self.busy, self.ears = cfg, store, brain, threading.Lock(), speech.Ears(cfg)

    def run(self):
        while True:
            try:
                self.ears.rest()
                refresh(self.cfg, self.store)
                if time.strftime("%H:%M") >= self.cfg["brief_at"] and not self.store.brief(time.strftime("%Y-%m-%d")):
                    with self.busy:
                        write.morning(self.cfg, self.store, self.brain)
            except Exception as e:
                print(f"[briefing] {type(e).__name__}: {e}", flush=True)
            time.sleep(30)


def handler(cfg, store, brain, worker):
    names = {f"127.0.0.1:{cfg['port']}", f"localhost:{cfg['port']}"}

    class Handler(BaseHTTPRequestHandler):
        server_version, sys_version, timeout = "briefing", "", 30

        def allowed(self) -> bool:
            """Only this computer, by its own name, and only the hall's pages: a website that is open in the browser gets nothing."""
            origin = self.headers.get("Origin")
            if self.client_address[0] != "127.0.0.1" or self.headers.get("Host") not in names or (origin and origin not in cfg["pages"]) or (not origin and self.headers.get("Sec-Fetch-Site", "none") not in ("none", "same-origin")):
                self.reply(403, {"error": "not allowed"})
                return False
            return True

        def reply(self, code: int, body: Dict[str, Any]) -> None:
            data = json.dumps(body).encode()
            self.send_response(code)
            origin = self.headers.get("Origin")
            if origin in cfg["pages"]:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
            for k, v in (("Vary", "Origin"), ("Content-Type", "application/json; charset=utf-8"), ("Content-Length", str(len(data))), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff")):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def drop(self, size: int) -> None:
            """Takes in what is refused, up to a point: closing the line on it would lose the answer on its way."""
            left = min(size, 8_000_000)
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
            if not self.allowed():
                return
            if self.path == "/health":
                self.reply(200, {"status": "ok", "music": music.here()})
            elif self.path == "/music":
                self.play()
            elif self.path == "/brief":
                kept = store.brief(time.strftime("%Y-%m-%d"))  # put together again each time, so what was dealt with is gone
                self.reply(200, {**write.compose(cfg, store), "made": kept["made"] if kept else time.time(), "early": not kept, "without_model": kept["without_model"] if kept else "", "hears": worker.ears.here})
            elif self.path == "/sources":
                state = store.state()
                self.reply(200, {"sources": [{"name": s.name, "title": s.title, "ready": s.ready(cfg), "ok": state.get(s.name, {}).get("ok"), "error": state.get(s.name, {}).get("error", "")} for s in SOURCES]})
            else:
                self.reply(404, {"error": "not found"})

        def do_POST(self):
            if not self.allowed():
                return
            size = int(self.headers.get("Content-Length") or 0) if (self.headers.get("Content-Length") or "0").isdigit() else 0
            if self.path == "/hear":
                if not worker.ears.here or size % 2 or not speech.RATE // 2 < size <= speech.RATE * 2 * speech.LONGEST or self.headers.get("Content-Type") != "application/octet-stream":
                    self.drop(size)
                    return self.reply(400, {"error": "not a recording of up to a minute"})
                try:
                    return self.reply(200, {"text": worker.ears.hear(self.rfile.read(size))})
                except Exception as e:
                    print(f"[briefing] hear: {type(e).__name__}: {e}", flush=True)
                    return self.reply(500, {"error": "I couldn’t make that out. Type the question instead."})
            if self.path != "/ask" or not 0 < size < 8000 or "application/json" not in (self.headers.get("Content-Type") or ""):
                self.drop(size)
                return self.reply(404 if self.path != "/ask" else 400, {"error": "not a question"})
            try:
                question = " ".join(str(json.loads(self.rfile.read(size))["question"]).split())
            except (ValueError, KeyError, TypeError):
                question = ""
            if not 2 <= len(question) <= LONGEST:
                return self.reply(400, {"error": f"A question has 2 to {LONGEST} letters."})
            with worker.busy:  # one at a time: the model is heavy
                try:
                    self.reply(200, write.answer(cfg, store, brain, question))
                except Exception as e:
                    print(f"[briefing] ask: {type(e).__name__}: {e}", flush=True)
                    self.reply(500, {"error": "That went wrong. The briefing's log says why."})

        def log_message(self, *args):  # questions and addresses stay out of the log
            pass

    return Handler


def serve(cfg, store, brain) -> ThreadingHTTPServer:
    worker = Worker(cfg, store, brain)
    server = ThreadingHTTPServer(("127.0.0.1", cfg["port"]), handler(cfg, store, brain, worker))
    server.worker = worker
    return server
