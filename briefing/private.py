"""What only the hall may ask for: settings, money, and later stocks, calendar and place. server.py lets nothing else reach these."""
import json
import re
import secrets as chance
import threading
import time
import urllib.error
import urllib.request
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import urlsplit

from . import config, machine, manner, proof, repeats, spoken, stocks, sums, wording
from . import place as places
from . import talk as talking
from . import voice as voices
from .bank import LIMIT, Banks, say
from .net import BankError
from .vault import Keys, Shelf, Vault

NOTES = "CREATE TABLE IF NOT EXISTS notes (key TEXT PRIMARY KEY, value TEXT);"
# Every key that can be entered: its name on the page, and what it looks like. A key is checked, locked away and never shown again.
KEYS = {"plaid_client": ("Plaid client ID", r"[0-9a-f]{24}"), "plaid_sandbox": ("Plaid Sandbox secret", r"[0-9a-f]{30}"), "plaid_production": ("Plaid Production secret", r"[0-9a-f]{30}"),
        "finnhub": ("Finnhub key", r"[A-Za-z0-9]{15,60}"), "tiingo": ("Tiingo key", r"[A-Za-z0-9]{30,60}"),
        "calendar": ("Google Calendar secret address", r"https://calendar\.google\.com/calendar/ical/[A-Za-z0-9%._@+-]+/private-[A-Za-z0-9]+/basic\.ics")}
DEFAULTS = {"mode": "sandbox", "money_at": "06:00"}
VOICE = {"voice": "blend", "volume": 80, "muted": False, "quiet": True, "from": "22:00", "to": "07:00", "banker": "lewis", "banker_volume": 80, "speed": 1.0, "banker_speed": 1.0, "listen": True, "captions": False, "ears": ""}  # "wake" of older versions was off by itself, so it is ignored
FIXED_BY = {w: [t for k in ("thinking", "called") for t in manner.LINES[k][w]] for w in manner.WHO}  # said so often that they are kept ready
FIXED = {t for ways in manner.LINES.values() for ts in ways.values() for t in ts if "{" not in t}  # these are kept once they were said
CLOCK = r"([01]\d|2[0-3]):[0-5]\d"


class Refusal(Exception):
    """An answer to the owner that says what to do."""


class Private:
    warm = None  # keeps him loaded, see warm.py

    def __init__(self, cfg: Dict[str, Any], ask=None, ask_prices=None):
        self.cfg = cfg
        password = cfg.get("backup_password")
        self.vault = Vault(config.path(cfg["vault"]), config.path(password) if password else None, [config.path(c) for c in cfg.get("vault_copies", [])])
        self.keys, self.home = Keys(self.vault), Shelf(self.vault, "home", NOTES)
        self.banks = {env: Banks(self.vault, self.keys, env, ask) for env in ("sandbox", "production")}
        self.voice, self.ears, self.talk, self.told_of = voices.Voice(cfg), None, None, []  # the server puts the ears and the conversation in here
        self.place = places.Place(self.vault, cfg)
        self.reading_near = lambda: False
        self.playing, self._game, self.opened = lambda: "", (0.0, ""), 0.0  # the server says who is playing; `opened`: when the hall last asked, so that ears and voice stay ready
        self.store, self.nearby = None, lambda: None  # the server puts the cache and its reader in here
        cfg["calendar"] = lambda: self.keys.get("calendar")  # asked for when it is needed, so the address stands nowhere else
        cfg["topics"] = self.home.note("topics") or [t.strip() for t in cfg.get("interests", "").split(",") if t.strip()]
        self.prices = stocks.Prices(self.vault, self.keys, ask_prices)
        self.reading, self.told, self.pricing, self.seen = threading.Lock(), "", threading.Lock(), 0.0
        self.gets = {"settings": self.settings, "money": self.money, "report": self.report, "marks": self.marks, "stocks": self.stocks, "trend": self.trend, "voice": self.hall_asks, "place": self.around, "spoken": self.spoken, "later": self.later, "clips": lambda q: self.ears.tested(), "heard": self.last_heard}
        self.posts = {"key": self.key, "settings": self.change, "connect": self.connect, "read": self.read_now, "category": self.category, "repeat": self.repeat, "unmark": self.unmark, "prove": self.prove, "watch": self.watch, "alerts": self.alerts, "voice": self.tune, "words": self.words, "say": self.say, "city": self.city, "topics": self.topics, "spoken": self.was_said, "amounts": self.amounts, "talk": self.speak_with, "ready": self.ready, "later": self.not_later, "clips": self.clips, "heard": self.keep_heard}

    # ---------------------------------------------------------------- settings

    def set(self, name: str) -> Any:
        v = self.home.note(f"set:{name}")
        return DEFAULTS.get(name) if v is None else v

    def canary(self) -> str:
        """A word that exists nowhere else. If it ever turns up outside, something leaked."""
        return self.home.note("canary") or self.home.note("canary", "merlin-private-" + chance.token_hex(12))

    @property
    def bank(self) -> Banks:
        return self.banks[self.set("mode")]

    def settings(self, q: Dict[str, str]) -> Dict[str, Any]:
        real = self.banks["production"]
        return {"canary": self.canary(), "keys": [{"id": k, "name": n, "set": self.keys.has(k)} for k, (n, _) in KEYS.items()], "mode": self.set("mode"), "money_at": self.set("money_at"),
                "used": real.used(), "limit": LIMIT, "ready": self.bank.ready(), "connections": self.bank.connections(), "reading": self.reading.locked(), "proof": self.home.note("proof")}

    def key(self, b: Dict[str, Any]) -> Dict[str, Any]:
        name, value = str(b.get("name")), "".join(str(b.get("value") or "").split())
        if name not in KEYS:
            raise Refusal("There is no such key.")
        if not value:
            self.keys.drop(name)
            return {"said": f"{KEYS[name][0]} removed."}
        if not re.fullmatch(KEYS[name][1], value):
            raise Refusal(f"That doesn’t look like a {KEYS[name][0]}. Copy it again; nothing was saved.")
        self.keys.put(name, value)
        return {"said": f"{KEYS[name][0]} saved and locked."}

    def change(self, b: Dict[str, Any]) -> Dict[str, Any]:
        for name, value in b.items():
            if name == "mode" and value in ("sandbox", "production") or name == "money_at" and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(value)):
                self.home.note(f"set:{name}", value)
            else:
                raise Refusal("That setting can’t have this value.")
        return {"said": "Saved."}

    def prove(self, b: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        r = proof.run(self.cfg, self, self.cfg["port"], deep=bool((b or {}).get("deep")))
        self.home.note("proof", {"at": time.time(), **r})
        return r

    # ---------------------------------------------------------------- money

    def connect(self, b: Dict[str, Any]) -> Dict[str, Any]:
        bank, item = self.bank, str(b.get("item") or "")
        if not bank.ready():
            raise Refusal(f"Enter your Plaid client ID and {'Sandbox' if bank.env == 'sandbox' else 'Production'} secret first.")
        if bank.env == "production" and not item:
            r = self.prove()
            if not r["passed"]:
                raise Refusal("The privacy check did not pass, so I won’t connect a real account yet. " + " ".join(f"{x['what']}: {x['detail']}." for x in r["rows"] if not x["ok"]))
        try:
            one = bank.begin("broker" if b.get("kind") == "broker" else "bank", item)
        except BankError as e:
            raise Refusal("All ten real connections of the Trial plan are used. Repair one of them, or ask Plaid for a larger plan." if e.code == "ALL_TEN_USED" else say(e.code))
        return {"url": f"http://localhost:{self.cfg['port']}/connect/{one}"}

    def session(self, one: str):
        return next(((b, b.sessions[one]) for b in self.banks.values() if one in b.sessions and b.sessions[one]["at"] > time.time() - 3600), None)

    def page(self, one: str, nonce: str) -> Optional[str]:
        found = self.session(one)
        if not found:
            return None
        link = found[1]["link"]
        if not re.fullmatch(r"[A-Za-z0-9-]+", link) or not re.fullmatch(r"[A-Za-z0-9_-]+", one):
            return None
        return Path(__file__).with_name("connect.html").read_text(encoding="utf-8").replace("{{NONCE}}", nonce).replace("{{LINK}}", link).replace("{{ONE}}", one)

    def finished(self, one: str, b: Dict[str, Any]) -> Dict[str, Any]:
        found = self.session(one)
        public = str(b.get("public_token") or "")
        if not found or not re.fullmatch(r"[A-Za-z0-9-]{10,200}", public):
            return {"error": "This window is too old. Close it and press the button again."}
        r = found[0].finish(one, public, {"institution": b.get("institution"), "accounts": b.get("accounts")})
        if r.get("done"):
            threading.Thread(target=self.read_all, daemon=True).start()
        return r

    def read_all(self, force: bool = False, brain=None) -> None:
        """Reads what is due. One at a time, whoever asks."""
        if not self.reading.acquire(blocking=False):
            return
        try:
            for b in self.banks.values():
                if b.ready() and (b is self.bank or b.env == "production"):  # practice data isn't kept up to date while the real is shown
                    read = b.refresh(force and b is self.bank, self.set("money_at"))
                    sums.income_marks(b.shelf)
                    if read and brain:
                        try:
                            wording.all_due(b.shelf, brain)
                        except Exception as e:  # without sentences the figures still stand
                            print(f"[briefing] wording: {type(e).__name__}", flush=True)
        finally:
            self.reading.release()

    def read_now(self, b: Dict[str, Any]) -> Dict[str, Any]:
        last = self.home.note("asked") or 0
        if time.time() - last < 120:
            raise Refusal("I read them moments ago. Give the banks two minutes.")
        self.home.note("asked", time.time())
        threading.Thread(target=self.read_all, args=(True,), daemon=True).start()
        return {"said": "Reading your accounts now."}

    def money(self, q: Dict[str, str]) -> Dict[str, Any]:
        return {**sums.overview(self.bank.shelf, self.bank.env), "reading": self.reading.locked(), "ready": self.bank.ready(), "connections": self.bank.connections()}

    def report(self, q: Dict[str, str]) -> Dict[str, Any]:
        kind = q.get("kind", "day")
        try:
            day = date.fromisoformat(q["day"]) if q.get("day") else date.today()
        except ValueError:
            raise Refusal("That is not a day.")
        if kind not in ("day", "week", "month"):
            raise Refusal("That is not a report.")
        r = sums.report(self.bank.shelf, kind, day)
        return {**r, "words": wording.kept(self.bank.shelf, kind, r)}

    def category(self, b: Dict[str, Any]) -> Dict[str, Any]:
        if not sums.fix(self.bank.shelf, str(b.get("move")), str(b.get("category") or ""), b.get("always") is not False):
            raise Refusal("That charge or category doesn’t exist any more.")
        return {"said": "Saved. I’ll remember it."}

    def repeat(self, b: Dict[str, Any]) -> Dict[str, Any]:
        """The owner confirms, renames or dismisses a subscription or a bill, or takes that back."""
        word, name = str(b.get("word") or ""), b.get("name")
        if name is not None and not isinstance(name, str) or not repeats.tell(self.bank.shelf, str(b.get("id")), word, name, str(b.get("every") or "")):
            raise Refusal("That payment isn’t there any more.")
        return {"said": "Saved. I’ll remember it."}

    def marks(self, q: Dict[str, str]) -> Dict[str, Any]:
        return sums.marks(self.bank.shelf)

    def unmark(self, b: Dict[str, Any]) -> Dict[str, Any]:
        move = str(b.get("move") or "")
        if not move and b.get("all") is not True:
            raise Refusal("Say which mark to take off.")
        n = sums.unmark(self.bank.shelf, move)
        if not n:
            raise Refusal("There is no such mark any more.")
        return {"said": "The mark is off." if n == 1 else f"{n} marks are off."}

    # ---------------------------------------------------------------- voice

    def how(self, q: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        """How Merlin and the banker speak. `hush`: it is quiet time, so nothing is said unasked."""
        v = {**VOICE, **{k: x for k, x in (self.home.note("voice") or {}).items() if k in VOICE}}
        v["banker_volume"] = (self.home.note("voice") or {}).get("banker_volume", v["volume"])  # one volume for both, until he has his own; what an older version kept besides is ignored
        now = time.strftime("%H:%M")
        hush = v["quiet"] and v["from"] != v["to"] and (v["from"] <= now < v["to"] if v["from"] < v["to"] else now >= v["from"] or now < v["to"])
        return {**v, "hush": hush, "here": self.voice.here, "locked": machine.locked(), "hears": self.ears is not None and self.ears.here, "choices": self._choices("merlin"), "banker_choices": self._choices("banker")}

    def hall_asks(self, q: Dict[str, str]) -> Dict[str, Any]:
        """The same for the open hall, which asks every ten seconds."""
        new, self.opened = time.time() - self.opened > 150, time.time()
        if new:
            self.ready({})
        return {**self.how(), "game": self.game(), "warm": self.warm.state() if self.warm else None}

    def open(self) -> bool:
        """Whether the hall is open, and nobody is playing: then the ears and the voice stay in memory."""
        return time.time() - self.opened < 150 and not self.game()

    def game(self) -> str:
        """The game that is running. It is looked up beside, at most every four seconds, so that nobody waits for it."""
        at, name = self._game
        if time.time() - at > 4:
            self._game = (time.time(), name)

            def look():
                self._game = (time.time(), self.playing())
            threading.Thread(target=look, daemon=True).start()
        return name

    def deaf(self) -> str:
        """Why he doesn't listen for his name just now, or "" if he does."""
        how = self.how()
        return "off" if not how["listen"] else "muted" if how["muted"] else "locked" if how["locked"] else "game" if self.game() else ""

    @staticmethod
    def _choices(who: str):
        return [{"id": k, "name": voices.VOICES[k][0]} for k in voices.FOR[who]]

    def tune(self, b: Dict[str, Any]) -> Dict[str, Any]:
        new = {k: v for k, v in self.how().items() if k in VOICE}
        for k, v in b.items():
            fits = {"voice": isinstance(v, str) and v in voices.FOR["merlin"], "banker": isinstance(v, str) and v in voices.FOR["banker"], "listen": isinstance(v, bool), "captions": isinstance(v, bool), "ears": isinstance(v, str) and self.ears is not None and v in self.ears.installed(), **{x: isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 100 for x in ("volume", "banker_volume")}, **{x: isinstance(v, (int, float)) and not isinstance(v, bool) and 0.8 <= v <= 1.25 for x in ("speed", "banker_speed")}, "muted": isinstance(v, bool), "quiet": isinstance(v, bool),
                    "from": bool(re.fullmatch(CLOCK, str(v))), "to": bool(re.fullmatch(CLOCK, str(v)))}
            if not fits.get(k):
                raise Refusal("The voice can’t be set like that.")
            new[k] = v
        self.home.note("voice", new)
        return self.how()

    def ears_model(self) -> str:
        return (self.home.note("voice") or {}).get("ears", "")

    def clips(self, b: Dict[str, Any]) -> Dict[str, Any]:
        """The sentences that are read out: compare the speech models on them, or delete them. `reading`: one is about to be read, so the hall doesn't listen meanwhile."""
        if b.get("reading") is True:
            self.ears.reading = time.time() + 25
            return self.ears.tested()
        if b.get("delete") is True:
            n = self.ears.forget_clips()
            return {**self.ears.tested(), "said": f"{n} recordings deleted." if n else "There are none."}
        if b.get("compare") is not True or self.ears.busy or not any(s["read"] for s in self.ears.tested()["sentences"]):
            raise Refusal("Read at least one sentence first." if not self.ears.busy else "They are being compared already.")
        self.ears.busy = "Starting…"

        def go():
            try:
                self.ears.compare()
            except Exception as e:
                print(f"[briefing] compare: {type(e).__name__}: {e}", flush=True)
            finally:
                self.ears.busy = ""
        threading.Thread(target=go, daemon=True).start()
        return self.ears.tested()

    def last_heard(self, q: Dict[str, str]) -> Any:
        """The last ten things he heard, or with `sound` the recording of one."""
        if "sound" in q:
            if not (sound := self.ears.lately.sound(q["sound"])):
                raise Refusal("That recording is deleted.")
            return sound
        return self.ears.lately.rows()

    def keep_heard(self, b: Dict[str, Any]) -> Dict[str, Any]:
        if isinstance(b.get("on"), bool):
            self.ears.lately.turn(b["on"])
            return {**self.ears.lately.rows(), "said": "I keep the last ten from now on, for a day." if b["on"] else "Off, and what was kept is deleted."}
        if b.get("delete") is not True:
            raise Refusal("That isn’t something I can do.")
        n = self.ears.lately.forget()
        return {**self.ears.lately.rows(), "said": f"{n} deleted." if n else "There are none."}

    def words(self, b: Dict[str, Any]) -> Dict[str, Any]:
        return {"parts": voices.pieces(str(b.get("text") or ""))}

    def say(self, b: Dict[str, Any]) -> bytes:
        text, whose = str(b.get("text") or ""), "banker" if b.get("who") == "banker" else "merlin"
        how = self.how()
        who, speed = b.get("voice") or how["banker" if whose == "banker" else "voice"], how["banker_speed" if whose == "banker" else "speed"]
        if not self.voice.here:
            raise Refusal("The voice isn’t installed on this computer.")
        if b.get("sample"):
            text = voices.SAMPLE[whose]
        if b.get("line") in ("thinking", "called"):  # one of his fixed lines, which is ready
            return self.voice.say(manner.say(whose, b["line"]), who, speed, keep=True, short=b["line"] == "thinking")
        if who not in voices.VOICES or not 0 < len(text) <= 2 * voices.LONGEST:
            raise Refusal("I can’t say that.")
        return self.voice.say(text, who, speed, keep=text in FIXED)

    # ---------------------------------------------------------------- place, news, calendar, and the briefing

    def around(self, q: Dict[str, str]) -> Dict[str, Any]:
        """Everything about here and now. `open`: the hall was just opened, so the place is looked up again."""
        if q.get("open"):
            p = self.place.now()
            if not p or time.time() - p["at"] > 60:
                self.place.moved.set()
        self.nearby()
        now, state = time.time(), self.store.state()
        items = lambda s, most=12: [{"title": i["title"], "url": i["url"], "at": i["at"], **{k: i["extra"].get(k) for k in ("from", "topic")}} for i in sorted((i for i in self.store.items(s) if (i["at"] or 0) > now - 86_400), key=lambda i: i["extra"].get("rank", 99))[:most]]  # noqa: E731
        p = self.place.now()
        return {"place": {k: p[k] for k in ("area", "how", "at", "zone", "country")} if p else None, "city": (self.place.city() or {}).get("area"), "looking": self.place.busy.locked(), "topics": self.cfg["topics"], "calendar": self.keys.has("calendar"),
                "weather": [{"text": w["text"], "at": w["at"], **{k: w["extra"].get(k) for k in ("name", "short", "degrees", "low", "unit", "rain", "wind", "day", "by")}} for w in sorted(self.store.items("weather"), key=lambda w: w["at"]) if (w["extra"]["until"] or now + 1) > now][:6],
                "warnings": [{"title": w["title"], "text": w["text"]} for w in self.store.items("warnings")], "near": items("near_news"), "mine": items("topics"),
                "events": [{"title": e["title"], "at": e["at"], **{k: e["extra"][k] for k in ("until", "whole", "where")}} for e in sorted(self.store.items("calendar"), key=lambda e: e["at"]) if e["extra"]["until"] > now][:20],
                "read": {s: {"ok": state.get(s, {}).get("ok"), "down": state.get(s, {}).get("fails", 0) > 0} for s in ("weather", "warnings", "near_news", "topics", "calendar")}}

    def city(self, b: Dict[str, Any]) -> Dict[str, Any]:
        if b.get("auto"):
            self.place.choose(None)
            self.nearby()
            return {"said": "I’ll find out where you are again."}
        name = " ".join(str(b.get("name") or "").split())[:80]
        if len(name) < 2:
            raise Refusal("Enter the name of a city.")
        try:
            found = self.place.cities(name)
        except (OSError, ValueError, KeyError):
            raise Refusal("I can’t look up cities right now. Try again in a moment.")
        if b.get("pick") is None:
            return {"found": [c["label"] for c in found]}
        pick = next((c for c in found if c["label"] == b["pick"]), None)
        if not pick:
            raise Refusal("I can’t find that city any more.")
        self.place.choose({k: v for k, v in pick.items() if k != "label"})
        self.nearby()
        return {"said": f"I’ll use {pick['area']} until you tell me otherwise."}

    def topics(self, b: Dict[str, Any]) -> Dict[str, Any]:
        new = list(dict.fromkeys(" ".join(str(t).split())[:60] for t in b.get("topics") or [] if str(t).strip()))[:12]
        self.home.note("topics", new)
        self.cfg["topics"] = new or [t.strip() for t in self.cfg.get("interests", "").split(",") if t.strip()]
        self.store.forget(["topics"])
        self.nearby()
        return {"said": "Topics saved."}

    def spoken(self, q: Dict[str, str]) -> Dict[str, Any]:
        d = spoken.daily(self.cfg, self.store, self)
        self.told_of = d["about"]
        return {**d, "said": self.home.note("spoken") == d["day"], "waiting": self.place.busy.locked() or self.reading_near()}

    def was_said(self, b: Dict[str, Any]) -> Dict[str, Any]:
        self.home.note("spoken", str(b.get("day") or "")[:10])
        if self.talk:
            self.talk.was_told(self.told_of)
        return {}

    # ---------------------------------------------------------------- being spoken to

    def speak_with(self, b: Dict[str, Any]) -> Dict[str, Any]:
        try:
            a = self.talk.ask(b)
            return {**a, "parts": voices.pieces(a["said"])}  # cut already, which saves the page a question
        except talking.Refused as e:
            raise Refusal(str(e))

    def lines(self) -> None:
        """The voice, and the short lines he says again and again."""
        if not self.voice.here:
            return
        self.voice.wake()
        how = self.how()
        for whose in ("merlin", "banker"):
            for text in FIXED_BY[whose]:
                self.voice.say(text, how["banker" if whose == "banker" else "voice"], how["banker_speed" if whose == "banker" else "speed"], keep=True, aloud=False, short=text in manner.LINES["thinking"][whose])

    def ready(self, b: Dict[str, Any]) -> Dict[str, Any]:
        """The hall was opened or the button is being held. As a rule everything is loaded already, see warm.py; this is for what had to go."""
        if self.talk is not None and self.warm is None:
            threading.Thread(target=self.talk.wake, daemon=True).start()
        for part, go in ((self.ears, getattr(self.ears, "wake", None)), (self.voice, self.lines)):
            if part is not None and part.here:
                threading.Thread(target=go, daemon=True).start()
        return {}

    def later(self, q: Dict[str, str]) -> Dict[str, Any]:
        return {"rows": self.home.note("later") or []}

    def not_later(self, b: Dict[str, Any]) -> Dict[str, Any]:
        """Taken off by hand, under the bell. Nobody can say it away."""
        rows = self.home.note("later") or []
        self.home.note("later", [r for r in rows if r["url"] != b.get("url")])
        return {"said": "Taken off your list."}

    def secret_in(self, text: str) -> bool:
        """Whether a question that would go to Gemini holds something private: an amount, an account, a bank, a holding, a place, an appointment, an entry."""
        t = f" {re.sub(r'[^a-z0-9$%]+', ' ', text.lower())} "
        names = [str(a[k]) for a in self.bank.shelf.all("SELECT a.name, i.bank FROM accounts a JOIN items i ON i.id=a.item") for k in ("name", "bank") if a[k]]
        names += [r["name"] for r in self.bank.shelf.all("SELECT q.name FROM held h JOIN papers q ON q.id=h.paper") if r["name"]] + [r["symbol"] for r in self.bank.shelf.all("SELECT q.symbol FROM held h JOIN papers q ON q.id=h.paper") if len(r["symbol"] or "") > 2]
        p = self.place.now() or {}
        names += re.split(r",\s*", f"{p.get('area') or ''},{self.cfg.get('area') or ''}") + ([i["title"] for s in ("calendar", "merlin") for i in self.store.items(s, most=500)] if self.store else [])
        flat = lambda n: re.sub(r"[^a-z0-9]+", " ", n.lower()).strip()  # noqa: E731
        return bool(re.search(r"\$ ?\d|\b\d[\d ]* dollars\b|\bmy (?:money|account|bank|stocks?|portfolio|balance|debt|loan|rent|salary|calendar|address|home|house|city|town|design|company|entry|entries|project)\b|\b(?:you|we) (?:said|told|talked)\b", t)) or any(len(f) > 2 and f" {f} " in t for n in names if (f := flat(n))) or any(f" {' '.join(w[k:k + 4])} " in t for n in names for w in [flat(n).split()] for k in range(len(w) - 3))

    def ask_expert(self, url: str, question: str):
        """(code, answer) from the hub, which fetches the article itself and counts the request against its limits. Only these two things are sent."""
        body = json.dumps({"url": url, "question": question[:300]}).encode()
        ask = urllib.request.Request(f"{self.cfg['hub']}/api/expert", body, {"Content-Type": "application/json", "X-Merlin-Secret": config.from_env("MERLIN_INGEST_SECRET")})
        try:
            with urllib.request.urlopen(ask, timeout=90) as r:
                return r.status, json.loads(r.read(400_000))
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read(20_000))
            except ValueError:
                return e.code, {}
        except (OSError, ValueError):
            return 0, {"detail": "The hub didn’t answer, so nothing was sent."}

    def amounts(self, b: Dict[str, Any]) -> Dict[str, Any]:
        return {"text": spoken.amounts(self)}

    # ---------------------------------------------------------------- stocks

    def rules(self) -> Dict[str, Any]:
        return {**stocks.ALERTS, **(self.home.note("alerts") or {})}

    def price_all(self) -> None:
        """Fetches the prices that are due. More often while somebody looks at them."""
        if not self.pricing.acquire(blocking=False):
            return
        try:
            money = self.bank.shelf
            self.prices.refresh(stocks.symbols(money, self.prices), time.time() - self.seen < 600)
            stocks.alerts(money, self.prices, self.rules())
        finally:
            self.pricing.release()

    def _soon(self) -> None:
        self.seen = time.time()

        def go():
            try:
                self.price_all()
            except Exception as e:
                print(f"[briefing] prices: {type(e).__name__}", flush=True)
        if not self.pricing.locked():
            threading.Thread(target=go, daemon=True).start()

    def stocks(self, q: Dict[str, str]) -> Dict[str, Any]:
        self._soon()
        return {**stocks.overview(self.bank.shelf, self.prices, self.rules(), q.get("part", "regular")), "env": self.bank.env, "reading": self.pricing.locked()}

    def trend(self, q: Dict[str, str]) -> Dict[str, Any]:
        span, symbol = q.get("span", "3m"), q.get("symbol", "").upper()
        if span not in stocks.RANGES or symbol and symbol not in stocks.symbols(self.bank.shelf, self.prices):
            raise Refusal("There is no such chart.")
        part = stocks.parts(self.bank.shelf).get(q.get("part", "regular"))
        return stocks.trend(self.prices, symbol, span) if symbol else stocks.performance(self.bank.shelf, self.prices, span, part and part["accounts"])

    def watch(self, b: Dict[str, Any]) -> Dict[str, Any]:
        symbol = str(b.get("symbol") or "").strip().upper().lstrip("$")
        if not stocks.SYMBOL.fullmatch(symbol):
            raise Refusal("Enter a ticker symbol, such as the letters a stock trades under.")
        with self.prices.shelf.open() as db:
            if b.get("off"):
                db.execute("DELETE FROM watch WHERE symbol=?", (symbol,))
                return {"said": f"{symbol} is off your watchlist."}
            if db.execute("SELECT COUNT(*) FROM watch").fetchone()[0] >= 40:
                raise Refusal("The watchlist is full: forty is what the free price plans can keep up with.")
            db.execute("INSERT OR IGNORE INTO watch VALUES (?,?)", (symbol, time.time()))
        self._soon()
        return {"said": f"{symbol} is on your watchlist."}

    def alerts(self, b: Dict[str, Any]) -> Dict[str, Any]:
        new = self.rules()
        for name, value in b.items():
            if name == "highs" and isinstance(value, bool):
                new[name] = value
            elif name in ("move", "earnings", "weight") and isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= (30 if name == "earnings" else 100):
                new[name] = value
            else:
                raise Refusal("That alert can’t have this value. Zero turns it off.")
        self.home.note("alerts", new)
        return {"said": "Alerts saved."}
