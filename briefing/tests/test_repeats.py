"""Subscriptions and bills. Made-up places and prices."""
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

try:
    import cryptography  # noqa: F401
except ImportError:
    raise unittest.SkipTest("cryptography is not installed")

from briefing import repeats
from briefing.bank import SCHEMA
from briefing.vault import Shelf, Vault

TODAY = date(2026, 6, 20)


def charge(id, ago, cents, name, merchant="", category="GENERAL_SERVICES", detail="", kind="spend", **more):
    return {"id": id, "day": (TODAY - timedelta(days=ago)).isoformat(), "amount": cents, "name": name, "merchant": merchant, "currency": "USD", "main": category, "category": category, "detail": detail, "kind": kind, **more}


def every(name, days, cents, first=3, n=4, **more):
    cents = cents if isinstance(cents, list) else [cents] * n
    return [charge(f"{name}{i}", first + days * (len(cents) - 1 - i), c, name, **more) for i, c in enumerate(cents)]


class Finds(unittest.TestCase):
    def one(self, moves, words=None):
        got = repeats.find(moves, TODAY, words)
        self.assertEqual(len(got), 1, got)
        return got[0]

    def test_weekly_monthly_quarterly_yearly(self):
        for days, way, per in ((7, "week", 52 / 12), (14, "two weeks", 26 / 12), (30, "month", 1), (91, "three months", 1 / 3), (365, "year", 1 / 12)):
            r = self.one(every("DEMO CLUB", days, 1000))
            self.assertEqual((r["every"], r["state"], r["monthly"]), (way, "confirmed", round(1000 * per)))

    def test_two_are_likely_three_are_confirmed_one_known_is_possible(self):
        self.assertEqual(self.one(every("DEMO CLUB", 30, 999, n=2))["state"], "likely")
        self.assertEqual(self.one(every("DEMO CLUB", 30, 999, n=3))["state"], "confirmed")
        r = self.one([charge("n", 5, 1549, "NETFLIX.COM 866-579")])
        self.assertEqual((r["state"], r["name"], r["next"], r["monthly"]), ("possible", "Netflix", "", 0))
        self.assertEqual(repeats.find([charge("x", 5, 1549, "DEMO HARDWARE")], TODAY), [])

    def test_a_few_days_and_a_small_rise(self):
        moves = [charge("a", 95, 999, "DEMO CLUB"), charge("b", 62, 999, "DEMO CLUB"), charge("c", 34, 1199, "DEMO CLUB"), charge("d", 2, 1199, "DEMO CLUB")]
        r = self.one(moves)
        self.assertEqual((r["times"], r["before"], r["rose"], r["amount"]), (4, 999, 200, 1199))
        self.assertEqual(repeats.find([charge("a", 32, 999, "DEMO CLUB"), charge("b", 2, 4999, "DEMO CLUB")], TODAY), [], "five times the price is another purchase")

    def test_one_subscription_among_ordinary_orders(self):
        orders = [charge(f"o{n}", d, c, "DEMO MARKET") for n, (d, c) in enumerate(((3, 1234), (9, 4310), (17, 899), (40, 2750), (44, 6120), (71, 1875)))]
        r = self.one([*orders, charge("s1", 65, 1499, "DEMO MARKET"), charge("s2", 35, 1499, "DEMO MARKET"), charge("s3", 5, 1499, "DEMO MARKET")])
        self.assertEqual((r["times"], r["amount"], r["every"]), (3, 1499, "month"))

    def test_groceries_gas_restaurants_transfers_and_cash_never(self):
        for category, detail in (("FOOD_AND_DRINK", "FOOD_AND_DRINK_GROCERIES"), ("FOOD_AND_DRINK", "FOOD_AND_DRINK_RESTAURANT"), ("TRANSPORTATION", "TRANSPORTATION_GAS")):
            self.assertEqual(repeats.find(every("DEMO", 7, 2500, category=category, detail=detail), TODAY), [], detail)
        for kind in ("moved", "cash", "card", "income", "refund"):
            self.assertEqual(repeats.find(every("DEMO", 30, 2500, kind=kind), TODAY), [], kind)

    def test_bills_are_apart_and_may_change_their_price(self):
        for name, category, detail, kind in (("DEMO POWER CO", "RENT_AND_UTILITIES", "RENT_AND_UTILITIES_GAS_AND_ELECTRICITY", "Utilities"), ("DEMO", "GENERAL_SERVICES", "GENERAL_SERVICES_INSURANCE", "Insurance"), ("DEMO", "RENT_AND_UTILITIES", "RENT_AND_UTILITIES_TELEPHONE", "Phone"),
                                             ("DEMO HOMES", "RENT_AND_UTILITIES", "RENT_AND_UTILITIES_RENT", "Rent"), ("DEMO AUTO", "LOAN_PAYMENTS", "LOAN_PAYMENTS_CAR_PAYMENT", "Loan")):
            r = self.one(every(name, 30, [9000, 14000, 7000], category=category, detail=detail))
            self.assertEqual((r["bill"], r["times"], r["rose"]), (kind, 3, 0))

    def test_what_stopped_is_said(self):
        self.assertTrue(self.one(every("DEMO CLUB", 30, 999, first=60))["ended"])
        self.assertFalse(self.one(every("DEMO CLUB", 30, 999, first=33))["ended"], "a few days late is not stopped")

    def test_names_are_cleaned(self):
        for said, name in (("SQ *DEMO CLUB 0042", "Demo Club"), ("PAYPAL *SPOTIFYUSA 402935", "Spotify"), ("RECURRING DEBIT CARD DEMO GYM #12 TAMPA", "Demo Gym"), ("demo.com/bill 5551234", "Demo"), ("AMZN Prime*2K4", "Amazon Prime")):
            self.assertEqual(repeats.clean("", said), name)

    def test_the_owners_word_stays_when_the_price_changes(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            vault = Vault(Path(d))
            vault.hold()
            shelf = Shelf(vault, "demo", SCHEMA)
            moves = every("DEMO CLUB", 30, 999, n=2, first=33)
            with shelf.open() as db:
                db.executemany("INSERT INTO moves (id) VALUES (?)", [(m["id"],) for m in moves])
            last = moves[-1]["id"]
            self.assertTrue(repeats.tell(shelf, last, "confirmed", "  Chess   club "))
            r = self.one([*moves, charge("new", 3, 1199, "DEMO CLUB")], repeats.words(shelf))
            self.assertEqual((r["name"], r["state"], r["yours"], r["rose"]), ("Chess club", "confirmed", True, 200))
            self.assertTrue(repeats.tell(shelf, last, "dismissed"))
            self.assertEqual(self.one(moves, repeats.words(shelf))["state"], "dismissed")
            self.assertTrue(repeats.tell(shelf, last))
            self.assertEqual((self.one(moves, repeats.words(shelf))["state"], self.one(moves, repeats.words(shelf))["name"]), ("likely", "Chess club"))
            self.assertFalse(repeats.tell(shelf, "nobody", "confirmed"))
            self.assertFalse(repeats.tell(shelf, last, "perhaps"))
            vault._hold.close()


if __name__ == "__main__":
    unittest.main()
