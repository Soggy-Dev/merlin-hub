"""Stocks: worked by hand, against stand-ins for the broker and the price services. Every holding here is made up."""
import unittest
import urllib.error
from datetime import date, datetime, timedelta
from pathlib import Path
import tempfile
import time

try:
    import cryptography  # noqa: F401
except ImportError:
    raise unittest.SkipTest("cryptography is not installed")

from briefing import stocks
from briefing.bank import SCHEMA
from briefing.private import Private, Refusal
from briefing.vault import Keys, Shelf, Vault

TODAY = date.today()


def weekdays(n):
    """The last n weekdays before today, oldest first."""
    out, d = [], TODAY - timedelta(days=1)
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d -= timedelta(days=1)
    return out[::-1]


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.vault = Vault(Path(folder.name) / "v", None, [])
        self.addCleanup(lambda: self.vault._hold and self.vault._hold.close())
        self.keys = Keys(self.vault)
        self.keys.put("finnhub", "f" * 20)
        self.keys.put("tiingo", "t" * 40)
        self.asked, self.answers = [], {}
        self.p = stocks.Prices(self.vault, self.keys, self.ask)
        self.money = Shelf(self.vault, "money", SCHEMA)
        with self.money.open() as db:
            db.execute("INSERT INTO items (id, bank, made) VALUES ('i','Demo Broker',0)")
            db.execute("INSERT INTO accounts (id,item,name,type,subtype,current,available,currency,at,live) VALUES ('a','i','Investing','investment','brokerage',0,0,'USD',0,1)")

    def ask(self, who, path, params):
        self.asked.append((who, path, params))
        a = self.answers.get((path, params.get("symbol")), self.answers.get(path))
        if isinstance(a, Exception):
            raise a
        return a if a is not None else {}

    def paper(self, symbol, kind="equity", shares=0, cost=None, value=None, price=None, id=None):
        with self.money.open() as db:
            db.execute("INSERT OR REPLACE INTO papers VALUES (?,?,?,?,?,?,?,?,?)", (id or symbol, symbol, f"Demo {symbol}", kind, price, "", "USD", 0, ""))
            if shares:
                db.execute("INSERT OR REPLACE INTO held VALUES ('a',?,?,?,?,?,?)", (id or symbol, str(shares), cost, price, "2026-01-02", value))

    def trade(self, n, day, symbol, kind, shares, amount, subtype=None):
        with self.money.open() as db:
            db.execute("INSERT INTO trades VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (str(n), "a", symbol, day, "", str(shares), amount, None, 0, kind, subtype or kind, "USD"))

    def closes(self, symbol, rows):
        with self.p.shelf.open() as db:
            db.executemany("INSERT INTO prices VALUES (?,?,?,?,0)", [(symbol, r[0], r[1], r[2] if len(r) > 2 else 1) for r in rows])

    def quote(self, symbol, price, before, at=None):
        with self.p.shelf.open() as db:
            db.execute("INSERT OR REPLACE INTO quotes VALUES (?,?,?,?,?)", (symbol, price, before, at or time.time(), time.time()))


class Asking(Case):
    def test_only_symbols_and_shared_dates_go_out(self):
        self.paper("AAA", shares="12.3456", cost=98765, value=123456)
        self.trade(1, "2024-03-07", "AAA", "buy", "12.3456", 98765)
        self.p.refresh(stocks.symbols(self.money, self.p), True)
        self.assertTrue(self.asked)
        for who, path, params in self.asked:
            said = path + str(params)
            for secret in ("12.3456", "987", "1234", "2024-03-07"):
                self.assertNotIn(secret, said)
            self.assertLessEqual(set(params), {"symbol", "from", "to", "startDate"})
        self.assertEqual({p["startDate"] for w, _, p in self.asked if w == "tiingo"}, {stocks.FIRST})

    def test_stays_inside_the_free_plans(self):
        for n in range(90):
            self.paper(f"{chr(65 + n // 26)}{chr(65 + n % 26)}X", shares=1, value=100)
        self.answers["/quote"] = {"c": 10, "pc": 9, "t": time.time()}
        self.p.refresh(stocks.symbols(self.money, self.p), True)
        by = [w for w, _, _ in self.asked]
        self.assertLessEqual(by.count("finnhub"), 45)
        self.assertLessEqual(by.count("tiingo"), 40)
        again = stocks.Prices(self.vault, self.keys, self.ask)  # a restart doesn't forget what was used
        n = len(self.asked)
        with self.assertRaises(stocks.Pause):
            for _ in range(41):
                again.ask("tiingo", "/x")
        self.assertLessEqual(len(self.asked) - n + by.count("tiingo"), 40)

    def test_a_refused_key_and_a_rest_are_respected(self):
        self.answers["/quote"] = urllib.error.HTTPError("https://finnhub.io", 401, "no", {}, None)
        self.p.quote("AAA")
        self.assertEqual(self.p.when("AAA", "quote")[1], "key")
        self.assertIn("the key was refused", " ".join(stocks.missing(self.p, ["AAA"])))
        with self.assertRaises(stocks.Pause):
            self.p.ask("finnhub", "/quote", symbol="AAA")

    def test_without_keys_nothing_is_asked(self):
        self.keys.drop("finnhub"), self.keys.drop("tiingo")
        self.p.refresh(["AAA"], True)
        self.assertEqual(self.asked, [])
        self.assertEqual(len(stocks.missing(self.p, ["AAA"])), 2)

    def test_unsafe_links_are_dropped(self):
        self.answers["/company-news"] = [{"url": "javascript:alert(1)", "headline": "x", "source": "s", "datetime": 1}, {"url": "https://e.example/1", "headline": " A  b ", "source": "Paper", "datetime": 2}]
        self.p.headlines("AAA")
        self.assertEqual([r["title"] for r in self.p.shelf.all("SELECT title FROM news")], ["A b"])


class Holding(Case):
    def test_a_gap_is_never_a_zero(self):
        """What a real broker left out: a cost, a number of shares, a value, a ticker."""
        self.paper("AAA", shares="10", cost=None, value=90000)
        with self.money.open() as db:
            db.execute("INSERT INTO papers VALUES ('c','','Demo Coin','cryptocurrency',NULL,'','USD',0,'')")
            db.execute("INSERT INTO held VALUES ('a','c',NULL,NULL,NULL,'',NULL)")
        h = stocks.holdings(self.money, self.p)
        coin = next(r for r in h["rows"] if r["name"] == "Demo Coin")
        self.assertEqual([coin[k] for k in ("shares", "cost", "average", "price", "price_at", "value", "today", "gain", "gain_percent", "share")], [None] * 10)
        self.assertEqual((h["total"], h["gain"], h["cost"], h["gain_unknown"], h["today"]), (90000, None, None, 2, None))
        self.assertNotIn("Demo Coin", " ".join(h["notes"]), "a gap is labelled where the figure would be")
        with self.money.open() as db:
            db.execute("UPDATE held SET value=NULL")
        h = stocks.holdings(self.money, self.p)
        self.assertEqual((h["total"], h["checks"][0]["holdings"], h["checks"][0]["gap"]), (None, None, None))

    def test_value_gain_and_share(self):
        self.paper("AAA", shares="10", cost=80000, value=90000)
        self.paper("BBB", shares="0.5", cost=20000, value=10000, price="200")
        self.quote("AAA", 110.0, 100.0)
        h = stocks.holdings(self.money, self.p)
        a = next(r for r in h["rows"] if r["symbol"] == "AAA")
        self.assertEqual((a["value"], a["today"], a["gain"], a["average"]), (110000, 10000, 30000, 80.0))
        self.assertEqual(h["total"], 120000)
        self.assertEqual(h["gain"], 20000)
        self.assertAlmostEqual(a["share"], 91.6667, 3)
        self.assertAlmostEqual(h["today_percent"], 10)

    def test_only_a_total_that_does_not_fit_is_a_note(self):
        self.paper("AAA", shares="10", cost=None, value=90000)
        with self.money.open() as db:
            db.execute("UPDATE accounts SET current=150000, available=1000")
        h = stocks.holdings(self.money, self.p)
        self.assertFalse(h["checks"][0]["fits"])
        self.assertEqual(h["checks"][0]["gap"], 60000)
        self.assertEqual(len(h["notes"]), 1)
        self.assertIn("don’t add up", h["notes"][0])
        with self.money.open() as db:
            db.execute("UPDATE accounts SET current=90000")
        h = stocks.holdings(self.money, self.p)
        self.assertEqual((h["checks"][0]["fits"], h["notes"]), (True, []))

    def test_crypto_and_options_are_listed_with_the_brokers_price(self):
        self.paper("BTC", kind="cryptocurrency", shares="0.01", cost=50000, value=60000, price="60000")
        self.paper("AAA270115C00100000", kind="derivative", shares="1", cost=30000, value=25000, price="250")
        h = stocks.holdings(self.money, self.p)
        self.assertEqual({r["kind"] for r in h["rows"]}, {"crypto", "options"})
        self.assertFalse(any(r["live"] for r in h["rows"]))
        self.assertEqual(stocks.symbols(self.money, self.p), [])


class Past(Case):
    def test_first_shares_are_sold_first(self):
        d = weekdays(10)
        self.paper("AAA", shares="5", value=100)
        self.trade(1, d[0], "AAA", "buy", 10, 10000)   # 10 at $10
        self.trade(2, d[1], "AAA", "buy", 10, 20000)   # 10 at $20
        self.trade(3, d[2], "AAA", "sell", -15, -45000)  # 15 at $30: cost 100 + 100
        r = stocks.realized(self.money, self.p)
        self.assertEqual((r["sold"][0]["cost"], r["gain"], r["unknown"]), (20000, 25000, 0))

    def test_what_was_bought_in_the_morning_can_be_sold_that_day(self):
        d = weekdays(3)
        self.paper("AAA")
        self.trade(1, d[0], "AAA", "sell", -5, -6000)  # the broker lists the sale first
        self.trade(2, d[0], "AAA", "buy", 5, 5000)
        r = stocks.realized(self.money, self.p)
        self.assertEqual((r["gain"], r["unknown"]), (1000, 0))

    def test_the_roth_is_kept_apart(self):
        d = weekdays(4)
        with self.money.open() as db:
            db.execute("INSERT INTO accounts (id,item,name,type,subtype,current,available,currency,at,live) VALUES ('r','i','Roth','investment','roth',4000,0,'USD',0,1)")
            db.execute("INSERT INTO papers VALUES ('BBB','BBB','Demo BBB','equity','20','','USD',0,'')")
            db.execute("INSERT INTO held VALUES ('r','BBB','2',3000,'20','2026-01-02',4000)")
            db.execute("INSERT INTO trades VALUES ('b1','r','BBB',?,'','2',3000,NULL,0,'buy','buy','USD')", (d[0],))
            db.execute("INSERT INTO trades VALUES ('b2','r',NULL,?,'','0',-55,NULL,0,'cash','dividend','USD')", (d[1],))
        self.paper("AAA", shares="10", cost=8000, value=10000, price="10")
        self.trade(1, d[0], "AAA", "buy", 10, 8000)
        self.closes("AAA", [(x, 10.0) for x in d])
        self.closes("BBB", [(d[0], 10.0), (d[1], 10.0), (d[2], 10.0), (d[3], 20.0)])
        a, b = (stocks.overview(self.money, self.p, stocks.ALERTS, k) for k in ("regular", "retirement"))
        self.assertEqual([x["name"] for x in a["parts"]], ["Regular investing", "Roth IRA"])
        self.assertEqual(((a["total"], a["gain"], len(a["trades"]), a["dividends"]["total"]), (b["total"], b["gain"], len(b["trades"]), b["dividends"]["total"])), ((10000, 2000, 1, 0), (4000, 1000, 2, 55)))
        self.assertEqual(([c["holdings"] for c in b["checks"]], [r["share"] for r in b["rows"]]), ([4000], [100]))
        change = {k: stocks.performance(self.money, self.p, "all", v["accounts"])["change"] for k, v in stocks.parts(self.money).items()}
        self.assertAlmostEqual(change["regular"], 0)
        self.assertAlmostEqual(change["retirement"], 100)
        self.assertEqual({x["text"] for x in a["alerts"] if x["kind"].startswith("weight")}, {"AAA is 100% of your regular investing.", "BBB is 100% of your Roth IRA."})

    def test_unknown_cost_is_said_not_guessed(self):
        d = weekdays(5)
        self.paper("AAA", shares="4", value=100)
        self.trade(1, d[0], "AAA", "sell", -6, -6000)
        r = stocks.realized(self.money, self.p)
        self.assertEqual((r["sold"][0]["gain"], r["gain"], r["unknown"]), (None, None, 1))

    def test_a_split_is_neither_a_gain_nor_a_purchase(self):
        d = weekdays(6)
        self.paper("AAA", shares="20", cost=10000, value=20000)
        self.trade(1, d[0], "AAA", "buy", 10, 10000)
        self.trade(2, d[3], "AAA", "transfer", 10, 0, "split")
        self.closes("AAA", [(d[0], 10.0), (d[1], 10.0), (d[2], 10.0), (d[3], 5.0, 2), (d[4], 5.0), (d[5], 5.0)])
        r = stocks.performance(self.money, self.p, "all")
        self.assertAlmostEqual(r["change"], 0)
        self.assertEqual(r["value"], [10000] * 6)
        self.assertEqual(r["broken"], "")
        self.assertEqual([x for _, x in self.p.series("AAA")], [5.0] * 6)

    def test_deposits_are_not_gains(self):
        d = weekdays(4)
        self.paper("AAA", shares="30", value=36000)
        self.trade(1, d[0], "AAA", "buy", 10, 10000)
        self.trade(2, d[2], "AAA", "buy", 20, 22000)
        self.closes("AAA", [(d[0], 10.0), (d[1], 11.0), (d[2], 11.0), (d[3], 12.0)])
        self.closes("SPY", [(d[0], 100.0), (d[1], 100.0), (d[2], 100.0), (d[3], 110.0)])
        r = stocks.performance(self.money, self.p, "all")
        self.assertEqual(r["value"], [10000, 11000, 33000, 36000])
        self.assertAlmostEqual(r["change"], 20)
        self.assertAlmostEqual(r["index_change"], 10)

    def test_holdings_the_trades_do_not_explain_are_flagged(self):
        d = weekdays(4)
        self.paper("AAA", shares="1", value=1000)
        self.trade(1, d[0], "AAA", "buy", 1, 1000)
        self.trade(2, d[2], "AAA", "buy", 5, 5000)
        self.closes("AAA", [(x, 10.0) for x in d])
        self.assertEqual(stocks.performance(self.money, self.p, "all")["broken"], d[1])

    def test_dividends_apart_from_deposits(self):
        self.paper("AAA", shares="1", value=1000)
        self.trade(1, TODAY.isoformat(), "AAA", "cash", 0, -250, "dividend")
        self.trade(2, TODAY.isoformat(), None, "cash", 0, -99900, "deposit")
        r = stocks.dividends(self.money)
        self.assertEqual((r["total"], r["year"]), (250, 250))


class Figures(Case):
    def test_averages_swing_and_fall(self):
        self.assertEqual(stocks.average([1, 2, 3, 4], 2), [None, 1.5, 2.5, 3.5])
        self.assertAlmostEqual(stocks.fall([10, 20, 15, 18])[0], -25)
        self.assertAlmostEqual(stocks.fall([10, 20, 15, 18])[1], -10)
        self.assertAlmostEqual(stocks.swing([100.0] * 30), 0)
        self.assertIsNone(stocks.swing([1, 2, 3]))

    def test_a_trend_against_the_index(self):
        d = weekdays(260)
        self.closes("AAA", [(x, 100.0 + i) for i, x in enumerate(d)])
        self.closes("SPY", [(x, 400.0) for x in d])
        t = stocks.trend(self.p, "AAA", "1m")
        self.assertEqual((t["price"][-1], t["high"], t["index_change"]), (359.0, 359.0, 0))
        self.assertEqual(t["a50"][-1], sum(range(310, 360)) / 50)
        self.assertEqual(t["index"][0], t["price"][0])
        self.assertTrue(t["full"])
        self.assertFalse(stocks.trend(self.p, "AAA", "1y")["full"] and d[0] > (date.fromisoformat(d[-1]) - timedelta(days=366)).isoformat())

    def test_a_split_this_morning_is_not_a_crash(self):
        d = weekdays(3)
        self.closes("AAA", [(x, 100.0) for x in d])
        self.quote("AAA", 25.5, 25.0)
        self.assertEqual([x for _, x in self.p.series("AAA")][-1], 100.0)


class Telling(Case):
    def test_alerts_follow_the_owners_lines(self):
        d = weekdays(255)
        self.paper("AAA", shares="10", cost=1, value=1000)
        self.paper("BBB", shares="10", cost=1, value=100, price="0.1")
        self.closes("AAA", [(x, 100.0) for x in d])
        self.quote("AAA", 107.0, 100.0)
        soon = stocks.ny().date() + timedelta(days=3)
        with self.p.shelf.open() as db:
            db.execute("INSERT INTO earnings VALUES ('AAA',?,'amc')", (soon.isoformat(),))
        said = {a["kind"]: a["text"] for a in stocks.alerts(self.money, self.p, stocks.ALERTS)}
        self.assertEqual(set(said), {"move", "high", "earnings", "weight"})
        self.assertIn("up 7.0%", said["move"])
        self.assertIn("after it closes", said["earnings"])
        off = stocks.alerts(self.money, self.p, {"move": 10, "highs": False, "earnings": 0, "weight": 0})
        self.assertEqual(off, [])
        stocks.alerts(self.money, self.p, stocks.ALERTS)
        self.assertEqual(self.p.shelf.one("SELECT COUNT(*) n FROM alerts")["n"], 4)  # once a day each

    def test_an_old_price_raises_no_alarm(self):
        self.paper("AAA", shares="10", cost=1, value=1000)
        self.quote("AAA", 150.0, 100.0, at=time.time() - 3 * 86400)
        self.assertEqual([a["kind"] for a in stocks.alerts(self.money, self.p, stocks.ALERTS)], ["weight"])

    def test_a_broad_fund_is_not_one_stock(self):
        self.paper("VTI", kind="etf", shares="10", cost=1, value=60000)
        self.paper("AAA", shares="10", cost=1, value=40000)
        weighed = lambda: [a["symbol"] for a in stocks.alerts(self.money, self.p, stocks.ALERTS) if a["kind"].startswith("weight")]
        self.assertEqual(weighed(), ["AAA"])
        for kind, name, broad in (("fund", "Vanguard Total Stock Market ETF", True), ("stock", "Vanguard Total Stock Market Index Fund ETF", True), ("stock", "SPDR S&P 500 ETF Trust", True), ("stock", "Unusual Machines Inc", False), ("fund", "Demo 2X Long AAA Daily ETF", False), ("fund", None, True), ("stock", None, False), ("stock", "Demo Trust Bank Corp", False), ("crypto", "Demo Coin", False)):
            self.assertEqual(stocks.spread_out(kind, name), broad, name)


class Page(unittest.TestCase):
    def test_watching_and_rules(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        me = Private({"vault": str(Path(folder.name) / "v"), "port": 1, "hall": []}, lambda w, b: {}, lambda w, p, q: {})
        self.addCleanup(lambda: me.vault._hold and me.vault._hold.close())
        me._soon = lambda: None
        me.watch({"symbol": " $aaa "})
        self.assertEqual([w["symbol"] for w in me.stocks({})["watch"]], ["AAA"])
        for bad in ("", "../x", "TOOLONGNAME", "A B"):
            with self.assertRaises(Refusal):
                me.watch({"symbol": bad})
        me.alerts({"move": 3, "highs": False})
        self.assertEqual((me.rules()["move"], me.rules()["highs"], me.rules()["weight"]), (3, False, 25))
        for bad in ({"move": -1}, {"move": True}, {"other": 1}, {"earnings": 90}):
            with self.assertRaises(Refusal):
                me.alerts(bad)
        with self.assertRaises(Refusal):
            me.trend({"symbol": "ZZZ"})
        me.watch({"symbol": "AAA", "off": True})
        self.assertEqual(me.stocks({})["watch"], [])


if __name__ == "__main__":
    unittest.main()
