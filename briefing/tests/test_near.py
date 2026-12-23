"""Place, weather, local news, calendar and the spoken briefing. Made-up places and people; nothing here asks the network."""
import io
import sqlite3
import tempfile
import time
import unittest
import urllib.error
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

try:
    import cryptography  # noqa: F401
except ImportError:
    raise unittest.SkipTest("cryptography is not installed")

from briefing import brain, config, server, spoken, write
from briefing.catalog import BY_NAME
from briefing.place import Place
from briefing.private import KEYS, Private, Refusal
from briefing.sources import near, outside
from briefing.store import Hidden, Store
from briefing.tests.test_private import Plaid

NOW = time.time()
SECRET = "https://calendar.google.com/calendar/ical/demo%40example.com/private-0123456789abcdef/basic.ics"


class Read:
    """Answers with what it was given for the start of an address, and remembers what was asked."""

    def __init__(self, **by):
        self.by, self.asked = by, []

    def _get(self, url, params=None):
        self.asked.append(url + (str(params) if params else ""))
        a = next((v for k, v in self.by.items() if k in url), OSError("down"))
        if isinstance(a, Exception):
            raise a
        return a
    json = text = bytes = _get


def missing(code=404):
    return urllib.error.HTTPError("https://x", code, "no", {}, io.BytesIO())


class Case(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.cfg = config.merge(config.DEFAULTS, {"vault": str(self.dir / "vault"), "data_path": d.name, "port": 0, "follow": False})
        self.me = Private(self.cfg, Plaid(), lambda w, p, q: {})
        self.addCleanup(lambda: self.me.vault._hold and self.me.vault._hold.close())
        self.store = self.me.store = Hidden.take(self.me.vault, self.dir / "cache.sqlite")

    def files(self):
        return b"".join(f.read_bytes() for f in self.dir.rglob("*") if f.is_file() and f.name != "in-use")


class Places(Case):
    POINT = {"properties": {"timeZone": "America/Chicago", "relativeLocation": {"properties": {"city": "Sampleville", "state": "IA"}}}}

    def place(self, where, read):
        return Place(self.me.vault, self.cfg, lambda: where, read)

    def test_only_a_rough_place_goes_out_and_only_one_is_kept(self):
        read = Read(points=self.POINT)
        p = self.place({"lat": 41.587654, "lon": -93.623456, "off": 80}, read)
        self.assertEqual((p.update()["area"], p.now()["how"], self.cfg["home"], self.cfg["zone"], self.cfg["state"]), ("Sampleville, IA", "windows", [41.59, -93.62], "America/Chicago", "IA"))
        self.assertNotIn("41.58", " ".join(read.asked))
        p.ask = lambda: {"lat": 42.1, "lon": -93.0, "off": 80}
        p.update()
        notes = p.shelf.all("SELECT key, value FROM notes")
        self.assertEqual(sum("lat" in n["value"] for n in notes), 1)
        self.assertNotIn("41.59", str(notes))
        self.assertNotIn(b"Sampleville", self.files())

    def test_the_address_is_the_second_choice_and_says_so(self):
        read = Read(ipwho={"success": True, "country_code": "US", "latitude": 41.5, "longitude": -93.5, "city": "Sampleville", "region_code": "IA", "country": "United States", "timezone": {"id": "America/Chicago"}})
        self.assertEqual(self.place(None, read).update()["how"], "approximate")
        kept = self.place(None, Read())
        self.assertEqual(kept.update()["area"], "Sampleville, IA")  # nothing answers: the last place stands, with its time

    def test_a_city_by_hand_and_back(self):
        read = Read(**{"geocoding": {"results": [{"name": "Sampleville", "admin1": "New York", "country": "United States", "country_code": "US", "latitude": 41, "longitude": -74, "timezone": "America/New_York"}]}, "points": self.POINT})
        self.me.place.read, self.me.place.ask = read, lambda: {"lat": 41.59, "lon": -93.62, "off": 50}
        label = self.me.city({"name": "Sampleville"})["found"][0]
        self.me.city({"name": "Sampleville", "pick": label})
        self.assertTrue(self.me.place.due())
        self.me.place.update(self.store)
        self.assertEqual((self.me.place.now()["how"], self.me.place.now()["area"]), ("city", "Sampleville, NY"))
        self.me.city({"auto": True})
        self.me.place.update(self.store)
        self.assertEqual(self.me.place.now()["how"], "windows")
        with self.assertRaises(Refusal):
            self.me.city({"name": "x"})

    def test_what_was_said_about_another_place_goes(self):
        self.store.put("weather", [{"id": 1, "title": "old"}], True)
        self.store.put("news", [{"id": 1, "title": "stays"}], True)
        p = self.place({"lat": 41.59, "lon": -93.62, "off": 50}, Read(points=self.POINT))
        p.update(self.store)
        self.assertEqual((self.store.items("weather"), len(self.store.items("news"))), ([], 1))
        self.assertNotIn("weather", self.store.state())

    def test_every_half_hour_and_when_the_network_changes(self):
        p = self.place({"lat": 41.59, "lon": -93.62, "off": 50}, Read(points=self.POINT))
        self.assertTrue(p.due())
        p.update()
        self.assertFalse(p.due())
        p.moved.set()
        self.assertTrue(p.due())
        p.update()
        with mock.patch("briefing.place.time.time", return_value=NOW + 1900):
            self.assertTrue(p.due())

    def test_the_home_leaves_the_settings_file(self):
        f = self.dir / "briefing.json"
        f.write_text('{"home": [41.587654, -93.623456], "state": "IA"}', encoding="utf-8")
        with mock.patch.dict("os.environ", {"MERLIN_BRIEFING_CONFIG": str(f)}):
            self.cfg["home"] = [41.587654, -93.623456]
            p = self.place(None, Read())
            p.adopt(config.forget)
            self.assertNotIn("41.58", f.read_text())
            self.assertIn("IA", f.read_text())
        self.assertEqual(p.shelf.note("base"), [41.587654, -93.623456])
        self.assertNotIn(b"41.587654", self.files())


class Cache(Case):
    def test_the_old_cache_moves_in_whole_and_only_then_goes(self):
        old = self.dir / "old.sqlite"
        s = Store(old)
        s.put("news", [{"id": n, "title": f"Planted title {n}"} for n in range(5)], True)
        s.save_brief("2026-01-02", {"sections": ["planted brief"]})
        self.assertIn(b"Planted title", self.files())
        me = Hidden.take(self.me.vault, old)
        self.assertEqual((len(me.items("news")), me.brief("2026-01-02")["sections"], len(me.find("planted title", 9))), (5, ["planted brief"], 5))
        self.assertFalse(old.exists())
        self.assertNotIn(b"lanted", self.files())

    def test_a_cache_that_cannot_be_read_stays(self):
        old = self.dir / "old.sqlite"
        old.write_bytes(b"not a database at all, but the owner's")
        with self.assertRaises(sqlite3.DatabaseError):
            Hidden.take(self.me.vault, old)
        self.assertTrue(old.exists())

    def test_place_and_calendar_never_reach_a_model_elsewhere(self):
        g = lambda url: brain.Gemma({"brain": {"gemma": {"url": url, "model": "x", "free_gb": 0}}})  # noqa: E731
        cfg = {"brain": {"private_to_cloud": True}}
        for s in ("weather", "warnings", "airspace", "near_news", "topics", "calendar", "buses", "trails"):
            self.assertEqual(BY_NAME[s].private, "here")
            self.assertFalse(brain.may_see(cfg, brain.Server({"brain": {"server": {"url": "http://127.0.0.1:1", "model": ""}}}), BY_NAME[s].private))
            self.assertFalse(brain.may_see(cfg, g("http://192.168.1.9:11434"), BY_NAME[s].private))
            self.assertTrue(brain.may_see(cfg, g("http://127.0.0.1:11434"), BY_NAME[s].private))


class Around(Case):
    def test_weather_elsewhere_comes_from_the_other_service(self):
        day = {"time": [int(NOW)], "temperature_2m_max": [18.4], "temperature_2m_min": [9.6], "precipitation_probability_max": [None], "weather_code": [61], "wind_speed_10m_max": [20.2]}
        w = outside.weather({"home": [48.0, 2.0]}, Read(**{"api.weather.gov": missing(), "open-meteo": {"utc_offset_seconds": 3600, "daily": day}}))
        self.assertEqual((w[0]["extra"]["short"], w[0]["extra"]["degrees"], w[0]["extra"]["unit"], w[0]["extra"]["by"]), ("Light rain", 18, "C", "Open-Meteo"))
        with self.assertRaises(urllib.error.HTTPError):  # a service that is down is not a place abroad
            outside.weather({"home": [41.0, -93.0]}, Read(**{"api.weather.gov": missing(503)}))

    def test_a_test_of_the_warning_service_is_no_warning(self):
        f = lambda n, status: {"properties": {"id": n, "status": status, "headline": n, "event": n, "description": "", "sent": "2026-01-01T00:00:00Z", "severity": "Severe"}}  # noqa: E731
        self.assertEqual([w["id"] for w in outside.warnings({"home": [41.0, -93.0], "country": "US"}, Read(alerts={"features": [f("real", "Actual"), f("test", "Test")]}))], ["real"])

    def rss(self, *rows):
        return "<rss><channel>" + "".join(f'<item><title>{t} - {o}</title><link>https://n.example/{n}</link><guid>{n}</guid><pubDate>{time.strftime("%a, %d %b %Y %H:%M:%S GMT", time.gmtime(NOW - h * 3600))}</pubDate><source url="https://o.example">{o}</source></item>' for n, (t, o, h) in enumerate(rows)) + "</channel></rss>"

    def test_news_is_fresh_named_and_from_many_outlets(self):
        got = near.near_news({"area": "Sampleville, IA", "state": "IA"}, Read(news=self.rss(("One", "A", 1), ("Two", "A", 2), ("Three", "A", 3), ("Old", "B", 25), ("Four", "C", 5), ("One", "D", 6))))
        self.assertEqual([(r["title"], r["extra"]["from"]) for r in got], [("One", "A"), ("Four", "C"), ("Two", "A"), ("Three", "A")])

    ICS = b"""BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:x\r\nX-WR-TIMEZONE:America/New_York\r\n%s\r\nEND:VCALENDAR\r\n"""

    def cal(self, *events, zone="America/Chicago"):
        body = b"\r\n".join(b"BEGIN:VEVENT\r\nDTSTAMP:20260101T000000Z\r\n" + e.encode() + b"\r\nEND:VEVENT" for e in events)
        return near.calendar({"zone": zone, "calendar": lambda: SECRET}, Read(calendar=self.ICS % body))

    def test_events_in_the_present_time_zone(self):
        d = (datetime.now(ZoneInfo("America/New_York")) + timedelta(days=2)).strftime("%Y%m%d")
        got = self.cal(f"UID:1\r\nSUMMARY:Demo\r\nDTSTART;TZID=America/New_York:{d}T100000\r\nDTEND;TZID=America/New_York:{d}T110000\r\nDESCRIPTION:private words\r\nATTENDEE:mailto:x@example.com", f"UID:2\r\nSUMMARY:Gone\r\nSTATUS:CANCELLED\r\nDTSTART:{d}T100000Z")
        self.assertEqual([datetime.fromtimestamp(e["at"], ZoneInfo("America/Chicago")).hour for e in got], [9])
        self.assertNotIn("private words", str(got))
        self.assertNotIn("example.com", str(got))

    def test_repeats_and_whole_days(self):
        d = date.today() - timedelta(days=70)
        got = self.cal(f"UID:1\r\nSUMMARY:Weekly\r\nRRULE:FREQ=WEEKLY\r\nDTSTART;TZID=America/New_York:{d:%Y%m%d}T100000", f"UID:2\r\nSUMMARY:Holiday\r\nDTSTART;VALUE=DATE:{date.today() + timedelta(days=3):%Y%m%d}")
        self.assertIn(sum(e["title"] == "Weekly" for e in got), (2, 3))
        self.assertTrue(next(e for e in got if e["title"] == "Holiday")["extra"]["whole"])

    def test_the_calendar_address_is_checked_and_never_shown(self):
        for bad in ("https://evil.example/calendar/ical/a/private-1/basic.ics", "https://calendar.google.com/calendar/ical/a%40b.c/public/basic.ics", "http://calendar.google.com/calendar/ical/a/private-1/basic.ics"):
            with self.assertRaises(Refusal):
                self.me.key({"name": "calendar", "value": bad})
        self.me.key({"name": "calendar", "value": SECRET})
        self.assertNotIn("0123456789abcdef", str(self.me.settings({})) + str(self.me.around({})))
        self.assertNotIn(b"0123456789abcdef", self.files())
        with mock.patch.object(server, "Reader", lambda hosts: Read()):
            server.refresh(self.cfg, self.store, only=["calendar"], force=True)
        self.assertNotIn("private-", str(self.store.state()["calendar"]))
        self.assertIn("calendar", KEYS)


class Speaking(Case):
    def setUp(self):
        super().setUp()
        self.cfg.update(area="Sampleville, IA", home=[41.6, -93.6], zone="America/Chicago", country="US")
        long = "A rather long headline about a council that met and decided on something of local weight"
        self.store.put("weather", [{"id": 0, "title": "Weather Today", "text": "x", "at": NOW, "extra": {"name": "Today", "short": "Mostly Sunny", "degrees": 77, "unit": "F", "rain": 40, "wind": "5 mph", "day": True, "until": NOW + 9999}}], True)
        self.store.put("near_news", [{"id": 1, "title": long, "at": NOW - 60, "extra": {"from": "Demo Post", "rank": 0}}], True)
        self.store.put("topics", [{"id": 1, "title": long + " elsewhere", "at": NOW - 60, "extra": {"from": "Demo Wire", "rank": 0}}], True)
        self.store.put("merlin", [{"id": n, "title": f"Demo entry {n}", "at": NOW, "extra": {"rating": "needs_you", "agent": "CLAUDE", "status": "PENDING"}} for n in range(2)], True)

    def test_says_the_parts_in_order(self):
        d = spoken.daily(self.cfg, self.store, self.me)
        self.assertEqual([x["part"] for x in d["lines"]], ["hello", "weather", "needs", "news", "news"])
        self.assertIn("It’ll be mostly sunny today, with a high of 77, and a 40 percent chance of rain.", d["text"])
        self.assertRegex(d["text"], r"(?i)two things (are )?waiting")

    def test_never_too_long(self):
        self.store.put("merlin", [{"id": 1, "title": "word " * 70, "at": NOW, "extra": {"rating": "needs_you", "agent": "CLAUDE", "status": "PENDING"}}], True)
        self.assertLessEqual(spoken.length([spoken.daily(self.cfg, self.store, self.me)["text"]]), spoken.MOST + 30)

    def test_no_amounts_unless_asked(self):
        self.cfg.update(zone="")  # the same clock as the made-up bill, or this fails for an hour every night
        for name, value in (("plaid_client", "0123456789abcdef01234567"), ("plaid_sandbox", "0" * 30)):
            self.me.key({"name": name, "value": value})
        b = self.me.bank
        b.finish(b.begin("bank"), "public-sandbox-1", {"institution": {"name": "First Bank", "institution_id": "ins_1"}, "accounts": []})
        self.me.read_all(True)
        said = next(x["text"] for x in spoken.daily(self.cfg, self.store, self.me)["lines"] if x["part"] == "money")
        self.assertRegex(said, r"^In the practice accounts, one bill is due (today|tomorrow|on )")
        self.assertNotRegex(said, r"\$|dollar|First Bank|\d")
        self.assertIn("750 dollars and 5 cents", self.me.amounts({})["text"])

    def test_a_silent_source_is_named_and_the_rest_goes_on(self):
        self.store.failed("weather", "down")
        d = spoken.daily(self.cfg, self.store, self.me)
        self.assertIn("I couldn’t reach the weather service.", d["text"])
        with mock.patch("briefing.spoken.money", side_effect=RuntimeError):
            d = spoken.daily(self.cfg, self.store, self.me)
        self.assertIn("couldn’t put together the part on money", d["text"])
        self.assertRegex(d["text"], r"(?i)two things (are )?waiting")

    def test_a_reason_only_from_a_headline_that_fits(self):
        p, row = self.me.prices, {"symbol": "AAA", "name": "Demo Works Inc", "today_percent": 4.0, "price_at": NOW}
        def say(title):
            with p.shelf.open() as db:
                db.execute("DELETE FROM news")
                db.execute("INSERT INTO news VALUES ('AAA','https://x.example',?,'Demo Wire',?)", (title, NOW))
            return bool(spoken.why(p, row, NOW))
        self.assertTrue(say("Demo Works shares jump after contract"))
        for no in ("Demo Works shares fall after contract", "Demo Works names a new chair", "Markets rise broadly", "Demo Works rises, then falls", "Aaa batteries are up in price", "Made-up headline about Demo Works", "Demo Works start-up arm hires", "Demo Works steps up safety"):
            self.assertFalse(say(no), no)

    def test_once_a_day(self):
        d = self.me.spoken({})
        self.assertFalse(d["said"])
        self.me.was_said({"day": d["day"]})
        self.assertTrue(self.me.spoken({})["said"])

    def test_the_page_has_the_calendar_in_the_present_zone(self):
        t = datetime.now(ZoneInfo("America/Chicago")).replace(hour=9, minute=30) + timedelta(days=1)
        self.store.put("calendar", [{"id": 1, "title": "Demo visit", "at": t.timestamp(), "extra": {"until": t.timestamp() + 60, "whole": False, "where": ""}}], True)
        b = write.compose(self.cfg, self.store)
        self.assertIn("09:30", str(next(s for s in b["sections"] if s["title"] == "Your calendar")))


if __name__ == "__main__":
    unittest.main()
