"""What the rest of M.E.R.L.I.N. asks the router: may this leave, what has been spent, is the graphics card free.

The hub runs in Docker and can't open the router's database itself. Only this computer can reach this service, it wants the hub's
own secret, and it answers no web page.
"""
import hmac
import json
import threading
import time
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

from . import ask, config, db, dlp_gate, gpu, meter, spend, throttle

NAMES = {"127.0.0.1", "localhost", "host.docker.internal"}
MOST = 8_000_000


class Service:
    def __init__(self, cfg: Dict[str, Any], base: Optional[db.Database] = None, gate: Optional[dlp_gate.Gate] = None, lease: Optional[gpu.Lease] = None, asker: Optional[ask.Asker] = None):
        self.cfg, self.db = cfg, base or db.Database(config.path(cfg["paths"]["database"]))
        self.gate, self.lease = gate or dlp_gate.Gate(cfg), lease or gpu.Lease(cfg, self.db)
        self.ledger, self.counts = spend.Ledger(cfg, self.db), throttle.DailyCounts(cfg, self.db)
        self.asker = asker or ask.Asker(cfg, self.db, self.gate)
        self.ways: Dict[str, Callable[[Dict[str, Any]], Any]] = {
            "/health": self.health, "/dlp": self.dlp, "/cli": lambda b: self.asker.state(), "/cli/ask": self.ask_cli, "/cli/research": self.research, "/cli/general": self.general, "/quick": self.quick, "/spend": self.spend, "/spend/reserve": self.reserve,
            "/spend/settle": lambda b: {"micros": self.ledger.settle(int(b["row"]), str(b["model"]), int(b["tokens_in"]), int(b["tokens_out"]), int(b.get("total") or 0))},
            "/spend/keep": lambda b: {"micros": self.ledger.keep(int(b["row"]))}, "/spend/release": lambda b: {"micros": self.ledger.release(int(b["row"]))},
            "/calls/take": lambda b: {"ok": self.counts.take(str(b["day"]), str(b["model"]), b.get("cap"), int(b.get("at_least") or 0), b.get("spoken") is True)},
            "/calls/failed": lambda b: self.counts.failed(str(b["day"]), str(b["model"])) or {"ok": True}, "/calls/on": lambda b: self.counts.on(str(b["day"])),
            "/limits": self.limits, "/usage": self.usage, "/gpu": lambda b: self.lease.state(), "/gpu/switch": self.switch, "/gpu/gemma": lambda b: {"why": self.lease.for_gemma()},
        }

    def health(self, _: Dict[str, Any]) -> Dict[str, Any]:
        return {"ok": True, "paid": not config.paid_key(self.cfg)[1], "paid_problem": config.paid_key(self.cfg)[1], "approved_for": self.cfg["local_gpu"]["approved_for"]}

    def limits(self, _: Dict[str, Any]) -> Dict[str, Any]:
        """The owner's limits for the paid key, in millionths of a dollar. The hub runs in a container and can't read them itself."""
        return {"cap": self.ledger.cap, "stop": self.ledger.stop, "ask": self.ledger.ask}

    def usage(self, b: Dict[str, Any]) -> Dict[str, Any]:
        """What today has used, for the characters' cards, and with `plans` how full the two plans are that say so themselves. Google's day begins at midnight US Pacific time. Nobody waits
        here for a program: an old reading is shown with its time while a new one is fetched."""
        now = db.google_time(self.asker.clock())
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        return {"free_key": {**self.counts.key(f"{now:%Y-%m-%d}"), "used_up": self.asker.free.used_up(), "resets_at": db.stamp(midnight)},
                "grok": {**self.asker.throttle.today("grok_cli"), "max_steps": self.cfg["executors"]["grok_cli"]["max_steps"], **(self.plan("grok_cli") if b.get("plans") else {})},
                **({"google_plan": self.plan("gemini_cli")} if b.get("plans") else {})}

    def plan(self, name: str) -> Dict[str, Any]:
        """{state, windows, read_at, stopped}. `state`: known, estimate (only Grok), unknown, or reading while the first look is under way."""
        m, t = self.asker.meters, self.asker.throttle
        r, now = m.last(name), m.clock()
        if name not in m.failed or now - m.failed[name] > meter.AGAIN:
            if not r or (now - r.at).total_seconds() >= self.cfg["plan_meter"]["fresh_sec"]:
                m.fetch(name)
        with self.db.open() as c:
            rows, room = t.windows(name, c), t.look(name, c)
        limit = self.asker._limit(name, *room)
        return {"state": "known" if r else "reading" if name not in m.failed else "estimate" if rows else "unknown", "read_at": db.stamp(r.at) if r else "", "stopped": limit["why"] if limit else "",
                "windows": [{"kind": w.kind, "used": w.used, "left": round(w.left, 1), "resets_at": db.stamp(w.resets) if w.resets else ""} for w in rows]}

    def dlp(self, b: Dict[str, Any]) -> Dict[str, Any]:
        to = str(b["destination"])
        if to not in (dlp_gate.PAID, dlp_gate.FREE):
            raise ValueError("unknown destination")
        v = self.gate.check(str(b["text"]), to, True, bool(b.get("engineering")), bool(b.get("cleared")), bool(b.get("public")))
        if not v.ok:
            self.db.event("DLP_BLOCKED", str(b.get("ref") or "")[:60] or None, to=to, kinds=v.kinds)
        return {"ok": v.ok, "reasons": v.reasons, "kinds": v.kinds}

    def ask_cli(self, b: Dict[str, Any]) -> Dict[str, Any]:
        """An everyday audit or a second opinion, on one of the owner's plans. See router/ask.py."""
        return self.asker.ask(str(b["by"]), str(b["system"]), str(b["text"]), str(b["kind"]), bool(b.get("engineering")), bool(b.get("cleared")), str(b.get("ref") or ""))

    def research(self, b: Dict[str, Any]) -> Dict[str, Any]:
        return self.asker.research(str(b["question"]))

    def general(self, b: Dict[str, Any]) -> Dict[str, Any]:
        """A general question to Merlin on the owner's plans. There is no field for anything but the question, how it is to be answered, and what was already told on it."""
        if set(b) - {"question", "live", "long", "who", "test", "heard", "depth"} or b.get("who", "merlin") not in ask.WORLD.STYLE:
            raise ValueError("a question, live, long, who, test, heard and depth")
        return self.asker.general(str(b["question"]), bool(b.get("live")), bool(b.get("long")), str(b.get("who") or "merlin"), b.get("test") is True, *self.told(b))

    @staticmethod
    def told(b: Dict[str, Any]) -> Tuple[List[str], int]:
        heard, depth = b.get("heard") or [], b.get("depth", 1)
        if not isinstance(heard, list) or len(heard) > 50 or not all(isinstance(h, str) and len(h) <= 4000 for h in heard) or not isinstance(depth, int):
            raise ValueError("heard is a list of short answers, depth a number")
        return heard, depth

    def quick(self, b: Dict[str, Any]) -> Iterator[Dict[str, Any]]:
        """The same on the free key, line by line while it is being written."""
        if set(b) - {"question", "long", "who", "test", "heard", "depth"} or b.get("who", "merlin") not in ask.WORLD.STYLE:
            raise ValueError("a question, long, who, test, heard and depth")
        return self.asker.spoken(str(b["question"]), bool(b.get("long")), str(b.get("who") or "merlin"), b.get("test") is True, *self.told(b))

    def spend(self, b: Dict[str, Any]) -> Dict[str, Any]:
        self.ledger.before(int(b.get("before") or 0), int(b.get("estimated") or 0))
        return self.ledger.summary()

    def reserve(self, b: Dict[str, Any]) -> Dict[str, Any]:
        """The hub sends what the request can cost by its own count; the dearer of that and nothing at all is never enough on its own, so it must be above zero."""
        self.ledger.before(int(b.get("before") or 0), int(b.get("estimated") or 0))
        if why := config.paid_key(self.cfg)[1]:
            raise spend.Stopped(why)
        return {"row": self.ledger.reserve(str(b["ref"])[:60], str(b["model"]), int(b["worst"]))}

    def switch(self, b: Dict[str, Any]) -> Dict[str, Any]:
        if b.get("to") not in ("paused", "auto"):
            raise ValueError("to must be paused or auto")
        return self.lease.switch(b["to"])

    def watch(self) -> None:
        """Looks every few seconds whether a game or a solver has the card."""
        while True:
            try:
                self.lease.tick()
            except Exception as exc:  # the next look may work again
                print(f"[router] could not look at the graphics card: {type(exc).__name__}: {exc}", flush=True)
            time.sleep(self.cfg["gpu_lease"]["check_every_sec"])


def handler(service: Service, secret: str):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = 30

        def _say(self, code: int, body: Any) -> None:
            data = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            if code >= 400:
                self.send_header("Connection", "close")
                self.close_connection = True
            self.end_headers()
            self.wfile.write(data)

        def _lines(self, rows: Iterator[Dict[str, Any]]) -> None:
            """One JSON line at a time. Whoever listens may leave in the middle, and then nothing more is asked for."""
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.send_header("Connection", "close")
            self.close_connection = True
            self.end_headers()
            try:
                for row in rows:
                    self.wfile.write(json.dumps(row, ensure_ascii=False).encode() + b"\n")
                    self.wfile.flush()
            except OSError:
                pass
            except Exception as exc:  # the answer has begun, so it can only stop
                print(f"[router] {self.path}: {type(exc).__name__}", flush=True)
            finally:
                rows.close()

        def _answer(self, body: bool) -> None:
            if self.headers.get("Origin") or self.headers.get("Sec-Fetch-Site") or (self.headers.get("Host") or "").rsplit(":", 1)[0] not in NAMES:
                return self._say(403, {"detail": "not for web pages"})
            if not secret or not hmac.compare_digest((self.headers.get("X-Merlin-Secret") or "").encode(), secret.encode()):
                return self._say(401, {"detail": "wrong or missing secret"})
            way = service.ways.get(self.path)
            if not way:
                return self._say(404, {"detail": "no such thing"})
            try:
                size = int(self.headers.get("Content-Length") or 0) if body else 0
                if not 0 <= size <= MOST:
                    return self._say(413, {"detail": "too large"})
                said = json.loads(self.rfile.read(size) or b"{}") if size else {}
                got = way(said if isinstance(said, dict) else {})
                self._lines(got) if isinstance(got, Iterator) else self._say(200, got)
            except spend.Stopped as exc:
                self._say(409, {"detail": str(exc)})
            except (KeyError, TypeError, ValueError) as exc:
                self._say(400, {"detail": f"{type(exc).__name__}: {exc}"[:200]})
            except Exception as exc:
                print(f"[router] {self.path}: {type(exc).__name__}", flush=True)
                self._say(500, {"detail": type(exc).__name__})

        def do_GET(self) -> None:
            self._answer(False)

        def do_POST(self) -> None:
            self._answer(True)

        def log_message(self, *_: Any) -> None:
            pass  # what is asked here may hold private text, so nothing is logged

    return Handler


def server(service: Service, secret: str, port: Optional[int] = None) -> ThreadingHTTPServer:
    s = service.cfg["service"]
    ThreadingHTTPServer.allow_reuse_address = False
    return ThreadingHTTPServer((s["host"], s["port"] if port is None else port), handler(service, secret))


def main() -> None:
    cfg = config.load()
    secret = config.secret(cfg["service"]["secret_env"])
    if not secret:
        raise SystemExit("[router] MERLIN_INGEST_SECRET is missing in .env")
    service = Service(cfg)
    http = server(service, secret)
    threading.Thread(target=service.watch, daemon=True).start()
    for name in meter.KINDS:  # so that the first question doesn't have to wait for it
        service.asker.meters.fetch(name)
    print(f"[router] listening on {cfg['service']['host']}:{cfg['service']['port']}", flush=True)
    http.serve_forever()


if __name__ == "__main__":
    main()
