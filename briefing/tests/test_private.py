"""Money and what guards it. The bank here is a stand-in that answers as Plaid does; no real key, account or amount is in this file."""
import json
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

try:
    import cryptography  # noqa: F401
except ImportError:
    raise unittest.SkipTest("cryptography is not installed")

from briefing import bank, brain, caller, config, keep, net, proof, repeats, server, sums, wording
from briefing.bank import called
from briefing.net import BankError
from briefing.private import Private, Refusal
from briefing.store import Store
from briefing.vault import MARK, Keys, Locked, Shelf, Vault

TODAY = date.today()
ago = lambda n: (TODAY - timedelta(days=n)).isoformat()  # noqa: E731
NOTES = "CREATE TABLE IF NOT EXISTS notes (key TEXT PRIMARY KEY, value TEXT);"
SECRET = "0123456789abcdef0123456789abcd"


def move(n, amount, day=1, name="SHOP", main="GENERAL_MERCHANDISE", detail="", account="chk", **more):
    return {"transaction_id": n, "account_id": account, "date": ago(day), "authorized_date": ago(day), "name": name, "merchant_name": more.pop("merchant", None), "amount": amount, "iso_currency_code": "USD", "pending": False, "pending_transaction_id": None, "personal_finance_category": {"primary": main, "detailed": detail or f"{main}_OTHER"}, "payment_channel": "in store", **more}


class Plaid:
    """Holds what a bank would, and hands it out in pages."""

    def __init__(self):
        self.pages, self.asked, self.wrong, self.made = {None: ([], [], [])}, [], {}, 0
        self.accounts = [{"account_id": "chk", "name": "Checking", "mask": "0001", "type": "depository", "subtype": "checking", "balances": {"current": 1000.10, "available": 900, "limit": None, "iso_currency_code": "USD"}},
                         {"account_id": "card", "name": "Card", "mask": "0002", "type": "credit", "subtype": "credit card", "balances": {"current": 250.05, "available": 750, "limit": 1000, "iso_currency_code": "USD"}}]
        self.holdings, self.papers, self.trades = [], [], []

    def add(self, *moves, removed=(), modified=()):
        last = f"c{len(self.pages)}"
        end = [k for k in self.pages][-1]
        self.pages[end] = (list(moves), list(modified), list(removed))
        self.pages[last] = ([], [], [])

    def __call__(self, what, body):
        self.asked.append((what, body))
        if self.wrong.get(what):
            w = self.wrong[what].pop(0)
            if w:
                raise BankError(w)
        if what == "/link/token/create":
            return {"link_token": "link-sandbox-abc"}
        if what == "/item/public_token/exchange":
            self.made += 1
            return {"item_id": f"item{self.made}", "access_token": f"access-sandbox-SECRET{self.made}"}
        if what == "/transactions/sync":
            keys, at = list(self.pages), body.get("cursor")
            added, modified, removed = self.pages[at]
            here = keys.index(at)
            more = here + 1 < len(keys)
            return {"added": added, "modified": modified, "removed": [{"transaction_id": r} for r in removed], "next_cursor": keys[here + 1] if more else at, "has_more": here + 2 < len(keys), "transactions_update_status": "HISTORICAL_UPDATE_COMPLETE"}
        if what in ("/accounts/balance/get", "/accounts/get"):
            return {"accounts": self.accounts}
        if what == "/liabilities/get":
            return {"liabilities": {"credit": [{"account_id": "card", "next_payment_due_date": (TODAY + timedelta(days=3)).isoformat(), "minimum_payment_amount": 25, "last_statement_balance": 200.5, "is_overdue": False}], "student": None, "mortgage": None}}
        if what == "/investments/holdings/get":
            if not self.holdings:
                raise BankError("PRODUCTS_NOT_SUPPORTED")
            return {"accounts": self.accounts, "holdings": self.holdings, "securities": self.papers}
        if what == "/investments/transactions/get":
            if not self.holdings:
                raise BankError("PRODUCTS_NOT_SUPPORTED")
            o = body["options"]["offset"]
            return {"investment_transactions": self.trades[o:o + 2], "total_investment_transactions": len(self.trades), "securities": self.papers}
        raise AssertionError(what)


class Case(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.plaid = Plaid()
        self.cfg = config.merge(config.DEFAULTS, {"vault": str(self.dir / "vault"), "data_path": d.name, "port": 0})
        self.private = Private(self.cfg, self.plaid)
        self.addCleanup(lambda: self.private.vault._hold and self.private.vault._hold.close())
        self.private.key({"name": "plaid_client", "value": "0123456789abcdef01234567"})
        for env in ("sandbox", "production"):
            self.private.key({"name": f"plaid_{env}", "value": SECRET})
        self.bank = self.private.banks["sandbox"]

    def join(self, name="First Bank", bank_id="ins_1", accounts=(("Checking", "0001"),), kind="bank", b=None):
        b = b or self.bank
        one = b.begin(kind)
        return b.finish(one, "public-sandbox-1", {"institution": {"name": name, "institution_id": bank_id}, "accounts": [{"name": n, "mask": m} for n, m in accounts]})

    def read(self):
        for i in self.bank.shelf.all("SELECT * FROM items"):
            self.bank.read(i)
        return sums.sorted_moves(self.bank.shelf)


class Locks(Case):
    def test_nothing_readable_is_on_the_disk(self):
        self.join()
        self.plaid.add(move("m1", 12.34, name="VERY PRIVATE SHOP"))
        self.read()
        files = [f for f in (self.dir / "vault").iterdir() if f.name != "in-use"]
        self.assertGreater(len(files), 3)
        for f in files:
            data = f.read_bytes()
            for word in (b"PRIVATE", b"access-sandbox", SECRET.encode(), b"Checking", b"SQLite", b"plaid"):
                self.assertNotIn(word, data, f.name)
            if f.suffix in (".locked", ".before"):
                self.assertTrue(data.startswith(MARK), f.name)

    def test_comes_back_after_a_restart(self):
        self.join()
        self.plaid.add(move("m1", 12.34))
        self.read()
        self.private.vault._hold.close()
        self.private.vault._hold = None
        again = Private(self.cfg, self.plaid)
        self.assertEqual(again.banks["sandbox"].shelf.one("SELECT amount FROM moves")["amount"], 1234)
        self.assertEqual(again.keys.get("token:sandbox:item1"), "access-sandbox-SECRET1")

    def test_a_changed_or_swapped_file_is_refused_and_kept(self):
        v = self.private.vault
        f = v.folder / "keys.locked"
        good = f.read_bytes()
        f.write_bytes(good[:-1] + bytes([good[-1] ^ 1]))
        with self.assertRaises(Locked):
            v.read("keys")
        f.write_bytes(good)
        (v.folder / "home.locked").write_bytes(good)
        with self.assertRaises(Locked):
            v.read("home")

    def test_a_lost_key_never_starts_over(self):
        (self.dir / "vault/key").unlink()
        with self.assertRaises(Locked):
            Vault(self.dir / "vault")
        self.assertFalse((self.dir / "vault/key").exists())

    def test_the_backup_password_opens_a_copy_elsewhere(self):
        password = self.dir / "password.txt"
        password.write_text("correct horse battery staple\n", encoding="utf-8")
        v = Vault(self.dir / "v2", password, [self.dir / "copy"])
        Keys(v).put("token:production:x", "kept")
        self.assertEqual({f.name for f in (self.dir / "copy").iterdir()}, {"keys.locked", "key.recovery"})
        Vault.recover(self.dir / "copy", password)  # as on a new computer: only the copy and the password
        self.assertEqual(Keys(Vault(self.dir / "copy")).get("token:production:x"), "kept")
        password.write_text("another password entirely", encoding="utf-8")
        with self.assertRaises(Locked):
            Vault.recover(self.dir / "copy", password)
        v._hold.close()

    def test_a_backup_is_proven_by_restoring_it(self):
        self.join()
        self.plaid.add(move("a", 5))
        self.read()
        word = self.dir / "word.txt"
        word.write_text("a long backup password")
        with self.assertRaises(Locked):
            keep.backup(self.private.vault, self.dir / "out")  # without a password the copy would be worthless elsewhere
        v = Vault(self.dir / "vault", word)
        said = keep.backup(v, self.dir / "out")
        made = Path(said["at"])
        name = self.bank.shelf.name
        self.assertGreater(said[name], 3)
        self.assertFalse((made / "key").exists())
        self.assertNotIn(b"SHOP", b"".join(f.read_bytes() for f in made.iterdir()))
        bad = made / f"{name}.locked"
        bad.write_bytes(bad.read_bytes()[:-1] + b"x")
        with self.assertRaises(Locked):
            Vault.recover(made, word)

    def test_only_one_program_writes(self):
        code = "import sys; from pathlib import Path; from briefing.vault import Vault; print(Vault(Path(sys.argv[1])).hold())"
        self.assertTrue(self.private.vault.hold())
        done = subprocess.run([sys.executable, "-c", code, str(self.dir / "vault")], capture_output=True, text=True, cwd=config.ROOT)
        self.assertEqual(done.stdout.strip(), "False", done.stderr)

    def test_replaced_text_is_wiped(self):
        s = Shelf(self.private.vault, "t", NOTES)
        s.note("a", "OLD-PLACE-OLD-PLACE")
        s.note("a", "new")
        self.assertNotIn(b"OLD-PLACE", s._db.serialize())


class Connecting(Case):
    def test_asks_for_reading_only_and_the_longest_history(self):
        self.bank.begin("bank")
        what, body = self.plaid.asked[-1]
        self.assertEqual((body["products"], body["transactions"]), (["transactions"], {"days_requested": 730}))
        self.assertEqual(set(body["required_if_supported_products"]), {"investments", "liabilities"})
        self.bank.begin("broker")
        self.assertEqual(self.plaid.asked[-1][1]["products"], ["investments"])
        self.assertEqual(self.plaid.asked[-1][1]["transactions"], {"days_requested": 730})

    def test_nothing_that_moves_money_can_be_asked(self):
        for what in ("/transfer/create", "/item/remove", "/transfer/authorization/create", "/processor/token/create", "/auth/get", "/identity/get", "/investments/refresh"):
            with self.assertRaises(net.Refused):
                net.Bank("production", "a", "b").ask(what, {})
        with self.assertRaises(net.Refused):
            net.Bank("production", "a", "b").ask("/sandbox/public_token/create", {})
        source = "".join(f.read_text(encoding="utf-8") for f in Path(bank.__file__).parent.glob("*.py"))
        self.assertNotIn('"/item/remove"', source)

    def test_the_same_accounts_are_not_connected_twice(self):
        self.join()
        self.read()
        again = self.join()
        self.assertIn("already connected", again["error"])
        self.assertEqual((self.plaid.made, self.bank.used()), (1, 1), "no token was fetched, so none of the ten was used")
        self.assertIn("done", self.join(accounts=(("Other", "7777"),)), "another login at the same bank is fine")

    def test_ten_and_no_more(self):
        real = self.private.banks["production"]
        for n in range(10):
            self.assertIn("done", self.join(bank_id=f"ins_{n}", b=real))
        with self.assertRaisesRegex(BankError, "ALL_TEN_USED"):
            real.begin("bank")
        real.begin("bank", item="item3")  # repairing goes on
        self.assertEqual(self.plaid.asked[-1][1]["access_token"], "access-sandbox-SECRET3")
        self.assertNotIn("products", self.plaid.asked[-1][1])

    def test_a_cut_line_does_not_cost_the_connection(self):
        self.plaid.wrong["/item/public_token/exchange"] = ["NO_ANSWER"]
        self.assertIn("keep trying", self.join()["done"])
        self.assertEqual(self.bank.used(), 0)
        self.bank.resume()
        self.assertEqual((self.bank.used(), self.private.keys.names("coming:")), (1, []))

    def test_a_token_without_its_row_is_found_again(self):
        self.private.keys.put("token:sandbox:lost", "access-x")
        self.assertEqual(self.bank.used(), 1)
        self.bank.resume()
        self.assertEqual(self.bank.shelf.one("SELECT id FROM items")["id"], "lost")

    def test_a_page_that_asks_twice_gets_the_same_answer(self):
        one = self.bank.begin("bank")
        a = [self.bank.finish(one, "public-1", {"institution": {"name": "B", "institution_id": "i"}, "accounts": []}) for _ in range(2)]
        self.assertEqual((a[0], self.plaid.made), (a[1], 1))

    def test_repair_keeps_the_connection(self):
        self.join()
        self.plaid.wrong["/transactions/sync"] = ["ITEM_LOGIN_REQUIRED"]
        self.read()
        self.assertTrue(self.bank.connections()[0]["repair"])
        self.assertIn("sign in again", " ".join(sums.missing(self.bank.shelf, "production")))
        r = self.bank.finish(self.bank.begin("bank", "item1"), "public-2", {})
        self.assertIn("none of your ten", r["done"])
        self.assertEqual((self.plaid.made, self.bank.used(), self.bank.connections()[0]["repair"]), (1, 1, False))

    def test_practice_and_real_never_mix(self):
        self.join()
        self.assertEqual((self.bank.used(), self.private.banks["production"].used()), (1, 0))

    def test_real_accounts_wait_for_the_privacy_check(self):
        self.private.change({"mode": "production"})
        with mock.patch.object(proof, "run", return_value={"passed": False, "rows": [{"what": "X", "ok": False, "detail": "y"}]}), self.assertRaisesRegex(Refusal, "did not pass"):
            self.private.connect({"kind": "bank"})
        self.assertEqual(self.plaid.asked, [])
        with mock.patch.object(proof, "run", return_value={"passed": True, "rows": []}):
            self.assertIn("/connect/", self.private.connect({"kind": "bank"})["url"])


class Reading(Case):
    def setUp(self):
        super().setUp()
        self.join()

    def test_pages_are_read_to_the_end_and_only_once(self):
        for n in range(3):
            self.plaid.add(move(f"m{n}", 1 + n))
        self.assertEqual(len(self.read()), 3)
        self.plaid.asked.clear()
        self.assertEqual(len(self.read()), 3)
        self.assertEqual(len([1 for w, _ in self.plaid.asked if w == "/transactions/sync"]), 1)

    def test_a_change_during_paging_starts_over_without_doubles(self):
        for n in range(3):
            self.plaid.add(move(f"m{n}", 1 + n))
        self.plaid.wrong["/transactions/sync"] = [None, "TRANSACTIONS_SYNC_MUTATION_DURING_PAGINATION"]
        self.assertEqual(sorted(t["amount"] for t in self.read()), [100, 200, 300])

    def test_a_failure_half_way_saves_nothing(self):
        self.plaid.add(move("a", 1))
        self.plaid.add(move("b", 2))
        self.plaid.wrong["/transactions/sync"] = [None, "INTERNAL_SERVER_ERROR"]
        self.assertEqual(self.read(), [])
        self.assertEqual(len(self.read()), 2)

    def test_a_pending_charge_becomes_the_posted_one(self):
        self.plaid.add(move("p", 20, pending=True))
        self.assertTrue(self.read()[0]["pending"])
        sums.fix(self.bank.shelf, "p", "TRAVEL", False)
        self.plaid.add(move("q", 23.5, pending_transaction_id="p"), removed=["p"])
        t = self.read()
        self.assertEqual([(x["id"], x["amount"], x["category"]) for x in t], [("q", 2350, "TRAVEL")], "once, with the tip, and the owner's category stays")

    def test_once_a_day_and_late_if_the_computer_was_off(self):
        self.read()
        item = self.bank.shelf.one("SELECT * FROM items")
        noon = time.mktime((*TODAY.timetuple()[:3], 12, 0, 0, 0, 0, -1))
        with self.bank.shelf.open() as db:
            db.execute("UPDATE items SET made=?", (noon - 9 * 86400,))
            db.execute("UPDATE parts SET ok=?, tried=?", (noon - 5 * 3600, noon - 5 * 3600))  # read at 07:00 today
        item = self.bank.shelf.one("SELECT * FROM items")
        self.assertFalse(self.bank.due(item, noon))
        self.assertTrue(self.bank.due(item, noon + 18.5 * 3600), "after 06:00 the next day")
        self.assertTrue(self.bank.due(item, noon + 4 * 86400), "after four days off")

    def test_the_stored_balance_is_used_and_labelled_when_the_live_one_fails(self):
        self.plaid.wrong["/accounts/balance/get"] = ["INTERNAL_SERVER_ERROR"]
        self.read()
        self.assertEqual({a["live"] for a in sums.overview(self.bank.shelf, "production")["accounts"]}, {0})

    def test_only_what_went_wrong_is_missing(self):
        self.plaid.accounts[0]["balances"].update(current=None, available=None)
        self.plaid.accounts[1]["balances"]["iso_currency_code"] = "EUR"
        self.read()
        w = sums.worth(self.bank.shelf)
        self.assertEqual((w["net"], len(w["left_out"])), (0, 2), "a balance that never comes is labelled in the sum itself")
        with self.bank.shelf.open() as db:
            db.execute("UPDATE items SET history='HISTORICAL_UPDATE_COMPLETE'")
        self.assertEqual(sums.missing(self.bank.shelf, "production"), [])
        with self.bank.shelf.open() as db:
            db.execute("UPDATE parts SET ok=ok-300000 WHERE part='moves'")
            db.execute("UPDATE accounts SET gone=1 WHERE id='card'")
        said = " ".join(sums.missing(self.bank.shelf, "production"))
        self.assertIn("days ago", said)
        self.assertIn("no longer shared", said)

    def test_what_the_bank_never_sends_is_named(self):
        self.read()
        shelf, row = self.bank.shelf, "INSERT INTO accounts VALUES (?,?,?,'',?,?,?,NULL,NULL,'USD',0,1,0)"
        item = shelf.one("SELECT id FROM items")["id"]
        with shelf.open() as db:
            db.execute("UPDATE items SET history='HISTORICAL_UPDATE_COMPLETE'")
            for one in (("mm", "Savings", "depository", "money market", 500), ("new", "Empty", "depository", "savings", 0), ("coin", "Crypto", "investment", "crypto exchange", 0)):
                db.execute(row, (one[0], item, *one[1:]))
            db.execute("INSERT INTO trades VALUES ('x','coin','p',?,'Sell','-1',-100,'1',0,'sell','sell','USD')", (ago(3),))
        lacks = {r["id"]: r["lacks"] for r in sums.reach(shelf)}
        self.assertEqual((lacks["mm"], lacks["new"], lacks["coin"]), ("Transactions are not provided, only the balance.", "", "Purchases are not provided, only sales."))
        self.assertEqual(sums.missing(shelf, "production"), [])
        with shelf.open() as db:
            db.execute("UPDATE items SET history='INITIAL_UPDATE_COMPLETE'")
        self.assertEqual({r["id"]: r["lacks"] for r in sums.reach(shelf)}["mm"], "", "it may still come")

    def test_split_holdings_are_added_up(self):
        self.plaid.papers = [{"security_id": "s", "ticker_symbol": "abc", "name": "ABC", "type": "equity", "close_price": 10, "iso_currency_code": "USD"}]
        self.plaid.holdings = [{"account_id": "chk", "security_id": "s", "quantity": q, "cost_basis": c, "institution_price": 10, "institution_value": q * 10, "institution_price_as_of": ago(1)} for q, c in ((0.1, 1), (0.2, 1.5))]
        self.plaid.trades = [{"investment_transaction_id": f"t{n}", "account_id": "chk", "security_id": "s", "date": ago(n + 1), "name": "BUY", "quantity": 1, "amount": 10, "price": 10, "fees": 0, "type": "buy", "subtype": "buy"} for n in range(5)]
        self.read()
        h = self.bank.shelf.one("SELECT * FROM held")
        self.assertEqual((h["shares"], h["cost"], h["value"]), ("0.3", 250, 300))
        self.assertEqual(self.bank.shelf.one("SELECT COUNT(*) n FROM trades")["n"], 5)


class Sums(Case):
    def setUp(self):
        super().setUp()
        self.join()

    def month(self, *moves):
        self.plaid.add(*moves)
        return sums.totals(self.read())

    def test_card_payments_and_transfers_are_not_spending(self):
        t = self.month(move("a", 40, account="card"), move("b", 200, name="CARD AUTOPAY", main="LOAN_PAYMENTS", detail="LOAN_PAYMENTS_CREDIT_CARD_PAYMENT"), move("c", -200, day=2, name="PAYMENT THANK YOU", main="LOAN_PAYMENTS", detail="LOAN_PAYMENTS_CREDIT_CARD_PAYMENT", account="card"),
                       move("d", 500, name="ROBINHOOD", main="TRANSFER_OUT", detail="TRANSFER_OUT_INVESTMENT_AND_RETIREMENT_FUNDS"), move("e", -1000, name="PAYROLL", main="INCOME", detail="INCOME_SALARY"), move("f", 60, name="ATM", main="TRANSFER_OUT", detail="TRANSFER_OUT_WITHDRAWAL"))
        self.assertEqual((t["net_spent"], t["money_in"], t["card"], t["moved"], t["cash"], t["kept"]), (4000, 100000, 20000, 50000, 6000, 96000))

    def test_a_payment_the_bank_names_badly_is_still_paired(self):
        t = self.month(move("b", 80.12, name="ONLINE PAYMENT 991", main="GENERAL_SERVICES"), move("c", -80.12, name="Payment received", main="OTHER", account="card"))
        self.assertEqual((t["net_spent"], t["money_in"], t["card"]), (0, 0, 8012))

    def broker(self, *flows):
        """A broker beside the bank, with money that came in (+) or went out (-)."""
        with self.bank.shelf.open() as db:
            db.execute("INSERT INTO items (id, bank, made) VALUES ('br','Demobroker',0)")
            for i, sub, has in (("inv", "brokerage", 7000), ("roth", "roth", 3000)):
                db.execute("INSERT INTO accounts (id,item,name,type,subtype,current,available,currency,at,live) VALUES (?,'br',?,'investment',?,?,0,'USD',0,1)", (i, sub.title(), sub, has))
            for n, (account, kind, sub, cents, day) in enumerate(flows):
                db.execute("INSERT INTO trades VALUES (?,?,NULL,?,'','0',?,NULL,0,?,?,'USD')", (f"f{n}", account, ago(day), -cents, kind, sub))

    def test_money_to_and_from_the_broker_is_neither_spending_nor_income(self):
        self.broker(("inv", "transfer", "transfer", 50000, 2), ("roth", "cash", "contribution", 10000, 1), ("inv", "cash", "withdrawal", -20000, 1), ("inv", "cash", "dividend", 700, 1))
        t = self.month(move("a", 500, day=5, name="DEMOBROKER DEBITS", main="GENERAL_SERVICES"), move("b", 100, day=3, name="ONLINE 22", main="TRANSFER_OUT"), move("c", -200, name="DEMOBROKER CREDIT", main="INCOME", detail="INCOME_OTHER_INCOME"), move("d", 7, name="LUNCH", main="FOOD_AND_DRINK"))
        self.assertEqual((t["net_spent"], t["money_in"], t["moved"], t["moved_in"]), (700, 0, 60000, 0))

    def test_an_equal_amount_alone_is_no_transfer(self):
        self.broker(("inv", "transfer", "transfer", 50000, 2), ("inv", "transfer", "transfer", 60000, 30))
        t = self.month(move("a", 500, day=2, name="TV SHOP"), move("p", -500, day=2, name="PAYROLL", main="INCOME", detail="INCOME_WAGES"), move("b", 600, name="DEMOBROKER GOLD", main="GENERAL_SERVICES"))
        self.assertEqual((t["net_spent"], t["money_in"], t["moved"]), (110000, 50000, 0))

    def deposits(self):
        self.broker(("inv", "cash", "withdrawal", -30000, 1))
        into = lambda n, dollars, name, **more: move(n, -dollars, name=name, main="TRANSFER_IN", detail="TRANSFER_IN_DEPOSIT", **more)  # noqa: E731
        self.plaid.add(into("pay", 900, "ACME WIDGETS DES:PAYROLL ID:0001"), into("dd", 700, "ACME WIDGETS DIRECT DEP"), into("bare", 650, "DIRECT DEPOSIT ACH CREDIT 0001"), into("shop", 210, "SHOPIFY DES:TRANSFER ID:0002"), into("gov", 40, "IRS TREAS 310 TAX REF"), into("int", 1, "INTEREST PAID"),
                       into("app", 55, "CASH APP*DEMO PERSON"), into("app2", 66, "VENMO CASHOUT PAYROLL"), into("friend", 77, "Zelle payment from DEMO FRIEND"), into("plain", 88, "COUNTER CREDIT 0099"),
                       into("own", 300, "DEMOBROKER PAYROLL"), into("set", 500, "ACME WIDGETS PAYROLL BONUS"), into("wait", 12, "ACME WIDGETS PAYROLL", pending=True),
                       move("card", -90, name="PAYROLL CARD PAYMENT", main="TRANSFER_IN", account="card"), move("out", 20, name="PAYROLL FEE", main="TRANSFER_OUT"))
        self.read()
        sums.fix(self.bank.shelf, "set", "TRANSFER", False)

    def test_clear_income_is_marked_and_the_rest_is_left_to_the_owner(self):
        self.deposits()
        shelf, before = self.bank.shelf, sums.totals(sums.sorted_moves(self.bank.shelf))
        worth = sums.worth(shelf)
        self.assertEqual(sums.income_marks(shelf), 5)
        m, now = sums.marks(shelf), sums.totals(sums.sorted_moves(shelf))
        self.assertEqual({t["id"] for t in m["marked"]}, {"pay", "dd", "shop", "gov", "int"})
        self.assertEqual({t["id"] for t in m["unclear"]}, {"bare", "app", "app2", "friend", "plain", "wait"})
        self.assertTrue(all(t["marked"] for t in m["marked"]) and all(t["why"] and not t["marked"] for t in m["unclear"]))
        self.assertIn("Cash App", next(t["why"] for t in m["unclear"] if t["id"] == "app"))
        self.assertEqual((now["income"] - before["income"], before["moved_in"] - now["moved_in"]), (185100, 185100), "what one gains the other loses")
        self.assertEqual((now["net_spent"], sums.worth(shelf)), (before["net_spent"], worth))
        self.assertEqual(sums.months(sums.sorted_moves(shelf), TODAY)[-1]["money_in"] if TODAY.day > 1 else now["money_in"], now["money_in"])
        self.assertEqual((sums.income_marks(shelf), sums.overview(shelf, "sandbox")["unclear"]), (0, 6), "once is enough")

    def test_a_mark_can_be_taken_back_and_the_owner_wins(self):
        self.deposits()
        shelf = self.bank.shelf
        before = sums.totals(sums.sorted_moves(shelf))
        self.private.read_all()
        self.assertEqual(len(self.private.marks({})["marked"]), 5, "the rules run with every reading")
        self.private.unmark({"move": "pay"})
        self.assertEqual(sums.income_marks(shelf), 0, "one that was taken back stays off")
        self.assertIn("pay", {t["id"] for t in sums.marks(shelf)["unclear"]})
        sums.fix(shelf, "shop", "TRANSFER", False)
        self.assertEqual({t["id"]: t["kind"] for t in sums.sorted_moves(shelf)}["shop"], "moved")
        sums.fix(shelf, "shop", "", False)
        with self.assertRaises(Refusal):
            self.private.unmark({})
        self.assertEqual(self.private.unmark({"all": True})["said"], "4 marks are off.")
        self.assertEqual(sums.totals(sums.sorted_moves(shelf)), before)
        with self.assertRaises(Refusal):
            self.private.unmark({"all": True})

    def test_a_mark_goes_with_its_deposit(self):
        self.deposits()
        sums.income_marks(self.bank.shelf)
        self.plaid.add(move("pay2", -900, name="ACME WIDGETS PAYROLL", main="TRANSFER_IN", pending_transaction_id="pay"), removed=["pay", "dd"])
        self.read()
        self.assertEqual({r["move"] for r in self.bank.shelf.all("SELECT move FROM marks")}, {"pay2", "shop", "gov", "int"})

    def test_an_account_is_called_by_its_bank_once(self):
        for bank, name, said in (("Demobroker", "Demobroker individual", "Demobroker Individual"), ("Demobroker", "Roth IRA", "Demobroker Roth IRA"), ("First Bank", "ABC checking", "First Bank ABC Checking"), ("First Bank", "First Banking club", "First Bank First Banking Club"), ("First Bank", "FIRST BANK", "First Bank"), ("", "savings", "Savings")):
            self.assertEqual(called(bank, name), said)

    def test_the_roth_is_named_apart_and_counted_in_net_worth(self):
        self.read()
        self.assertIsNone(sums.worth(self.bank.shelf)["retirement"])
        before = sums.worth(self.bank.shelf)["net"]
        self.broker()
        w = sums.worth(self.bank.shelf)
        self.assertEqual((w["net"] - before, w["retirement"]), (10000, {"name": "Roth IRA", "amount": 3000}))

    def test_how_far_back_each_account_goes(self):
        self.broker(("inv", "transfer", "transfer", 50000, 40))
        self.month(move("a", 5, day=90), move("b", 5, day=2))
        r = {x["id"]: (x["count"], x["first"], x["last"]) for x in sums.reach(self.bank.shelf)}
        self.assertEqual(r, {"chk": (2, ago(90), ago(2)), "card": (0, None, None), "inv": (1, ago(40), ago(40)), "roth": (0, None, None)})

    def test_a_purchase_and_an_equal_refund_elsewhere_are_not_a_transfer(self):
        t = self.month(move("b", 50, name="SHOES", account="card"), move("c", -50, name="HATS", main="GENERAL_MERCHANDISE"))
        self.assertEqual((t["spent"], t["refunds"], t["net_spent"]), (5000, 5000, 0))

    def test_refunds_lower_spending_and_are_not_income(self):
        t = self.month(move("b", 50), move("c", -20))
        self.assertEqual((t["net_spent"], t["money_in"]), (3000, 0))

    def test_cents_are_exact(self):
        t = self.month(*[move(f"m{n}", 0.1) for n in range(1000)], move("x", 1.005 + 0.0))
        self.assertEqual(t["net_spent"], 10000 + 100)

    def test_other_currencies_are_apart(self):
        t = self.month(move("a", 10), move("b", 99, iso_currency_code="EUR"))
        self.assertEqual((t["net_spent"], t["foreign"][0]["currency"]), (1000, "EUR"))

    def test_the_owner_corrects_once_for_all(self):
        self.plaid.add(move("a", 10, name="ACME STORE 0012"), move("b", 11, name="ACME STORE 0977"), move("z", 5, name="ELSE"))
        self.read()
        self.assertTrue(sums.fix(self.bank.shelf, "a", "MEDICAL", True))
        self.plaid.add(move("c", 12, name="ACME STORE 1443"))
        got = {t["id"]: t["category"] for t in self.read()}
        self.assertEqual(got, {"a": "MEDICAL", "b": "MEDICAL", "c": "MEDICAL", "z": "GENERAL_MERCHANDISE"})
        sums.fix(self.bank.shelf, "b", "TRANSFER", False)
        self.assertEqual({t["id"]: t["kind"] for t in self.read()}["b"], "moved")
        self.assertFalse(sums.fix(self.bank.shelf, "a", "NONSENSE", True))

    def test_subscriptions_bills_and_what_stopped(self):
        self.plaid.add(*[move(f"s{n}", 15.49, day=30 * n + 5, name="STREAMY", main="ENTERTAINMENT") for n in range(5)], *[move(f"p{n}", 90 + 20 * n, day=30 * n + 3, name="POWER CO", main="RENT_AND_UTILITIES") for n in range(4)],
                       *[move(f"g{n}", 40 + 13 * n, day=7 * n + 1, name="GROCER", main="FOOD_AND_DRINK") for n in range(8)], *[move(f"o{n}", 9, day=30 * n + 100, name="OLD THING") for n in range(4)])
        every = repeats.find(self.read(), TODAY)
        got = {r["name"]: r for r in every if not r["ended"]}
        self.assertEqual((set(got), [r["name"] for r in every if r["ended"]]), ({"Streamy", "Power Co"}, ["Old Thing"]))
        self.assertEqual((got["Streamy"]["bill"], got["Streamy"]["monthly"], got["Power Co"]["bill"]), ("", 1549, "Utilities"))
        due = sums.bills(self.bank.shelf, list(got.values()), TODAY)
        self.assertEqual([(b["sure"], b["amount"]) for b in due if b["sure"]], [(True, 2500)])
        self.assertTrue([b for b in due if not b["sure"] and b["name"] == "Streamy"])

    def test_what_stands_out(self):
        self.plaid.add(*[move(f"c{n}", 5, day=10 + n, name="CAFE") for n in range(4)], move("big", 60, name="CAFE"), move("d1", 33, name="TWICE"), move("d2", 33, name="TWICE"), move("ok", 6, name="CAFE"))
        odd = {u["id"]: u["why"] for u in sums.unusual(self.read(), TODAY - timedelta(days=2), TODAY)}
        self.assertEqual(set(odd), {"big", "d2"})

    def test_a_report_compares_equal_lengths(self):
        self.plaid.add(move("a", 10, day=0), move("z", 1, day=500))
        self.read()
        r = sums.report(self.bank.shelf, "month", TODAY)
        self.assertEqual((r["net_spent"], r["over"], r["days"], r["before"]["net_spent"]), (1000, False, TODAY.day, 0))
        self.assertIsNone(sums.report(self.bank.shelf, "month", TODAY - timedelta(days=500))["before"], "nothing is known before the history starts")

    def test_worth_grows_by_what_accounts_do_not_by_new_accounts(self):
        self.read()
        with self.bank.shelf.open() as db:
            db.execute("INSERT INTO days VALUES ('chk',?,90000)", (ago(5),))
        w = sums.worth(self.bank.shelf)
        self.assertEqual((w["have"], w["owe"], w["net"]), (100010, 25005, 75005))
        c = sums.worth_change(self.bank.shelf, TODAY - timedelta(days=4), TODAY)
        self.assertEqual((c["change"], c["accounts"], c["of"]), (10010, 1, 2))
        self.assertEqual([(d["net"], d["known"]) for d in sums.worth_by_day(self.bank.shelf)], [(90000, 1), (75005, 2)])


class Words(Case):
    class Model(brain.Gemma):
        def __init__(self, reply, url="http://127.0.0.1:11434"):
            self.cfg, self.reply, self.seen = {"url": url}, reply, []

        def ask(self, system, text, **more):
            self.seen.append(text)
            return self.reply

    def setUp(self):
        super().setUp()
        self.join()
        self.plaid.add(move("a", 40, name="CAFE"))
        self.read()
        self.day = TODAY - timedelta(days=1)

    def test_only_figures_it_was_given(self):
        self.assertEqual(wording.word(self.bank.shelf, self.Model("You spent $40.00 at CAFE."), "day", self.day), "You spent $40.00 at CAFE.")
        for wrong in ("You spent $41.00.", "That is twice the usual.", "Spending rose 12%."):
            with self.bank.shelf.open() as db:
                db.execute("DELETE FROM wordings")
            self.assertEqual(wording.word(self.bank.shelf, self.Model(wrong), "day", self.day), "", wrong)

    def test_no_model_elsewhere_ever_sees_money(self):
        for other in (self.Model("x", "http://192.168.1.9:11434"), self.Model("x", "https://models.example"), brain.Server({"brain": {"server": {"url": "http://127.0.0.1:1", "model": ""}}}), None):
            self.assertEqual(wording.word(self.bank.shelf, other, "day", self.day), "")
            self.assertFalse(getattr(other, "seen", []))

    def test_old_sentences_are_not_shown_over_new_figures(self):
        wording.word(self.bank.shelf, self.Model("You spent $40.00."), "day", self.day)
        self.plaid.add(move("b", 5))
        self.read()
        self.assertEqual(self.private.report({"kind": "day", "day": self.day.isoformat()})["words"], "")


class Doors(Case):
    def setUp(self):
        super().setUp()
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.cfg["port"] = s.getsockname()[1]
        self.server = server.serve(self.cfg, Store(self.dir / "c.sqlite"), None, self.private)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.hall = {"Origin": "http://localhost:3100"}

    def ask(self, path, data=None, **head):
        body = json.dumps(data).encode() if data is not None else None
        r = urllib.request.Request(f"http://127.0.0.1:{self.cfg['port']}{path}", body, {"Content-Type": "application/json", **{k.replace("_", "-"): v for k, v in head.items()}})
        try:
            with urllib.request.urlopen(r, timeout=5) as a:
                return a.status, a.read().decode(), a.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(), e.headers

    def test_only_the_hall_gets_in(self):
        self.assertEqual(self.ask("/private/settings", **self.hall)[0], 200)
        for head in ({}, {"Origin": "http://localhost:3000"}, {"Origin": "https://evil.example"}, {"Origin": "null"}, {**self.hall, "Host": "merlin.example.com"}, {**self.hall, "Host": "host.docker.internal:8787"}, {"Sec_Fetch_Site": "same-origin"}):
            for path in ("/private/settings", "/private/money", "/private/report", "/private/none"):
                code, body, got = self.ask(path, **head)
                self.assertEqual(code, 403, (head, path))
                self.assertNotIn(self.private.canary(), body)
                self.assertNotIn("http://localhost:3100", got.get("Access-Control-Allow-Origin") or "") if head.get("Origin") != "http://localhost:3100" else None
            self.assertEqual(self.ask("/private/key", {"name": "finnhub", "value": "x" * 20}, **head)[0], 403)

    def test_only_the_hall_gets_what_he_heard_last(self):
        kept = self.server.worker.ears.lately
        self.assertEqual(json.loads(self.ask("/private/heard", **self.hall)[1]), {"on": False, "rows": []})  # off until the owner turns it on
        self.assertTrue(json.loads(self.ask("/private/heard", {"on": True}, **self.hall)[1])["on"])
        kept.keep(b"P\1" * 16000, "Merlin, open the vault.", {"text": "open the vault."}, "Whisper", "always on")
        one = json.loads(self.ask("/private/heard", **self.hall)[1])["rows"][0]["id"]
        with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{self.cfg['port']}/private/heard?sound={one}", headers=self.hall), timeout=5) as r:
            self.assertEqual((r.headers["Content-Type"], r.read()[:4]), ("audio/wav", b"RIFF"))
        for head in ({}, {"Origin": "http://localhost:3000"}, {"Origin": "https://evil.example"}):
            for path in ("/private/heard", f"/private/heard?sound={one}"):
                self.assertEqual(self.ask(path, **head)[0], 403)
        self.assertEqual(self.ask("/private/heard?sound=../on", **self.hall)[0], 400)
        self.assertEqual(self.ask("/private/heard", {"delete": "yes"}, **self.hall)[0], 400)
        self.assertEqual(json.loads(self.ask("/private/heard", {"delete": True}, **self.hall)[1])["rows"], [])
        self.assertEqual(self.ask(f"/private/heard?sound={one}", **self.hall)[0], 400)

    def test_only_the_hall_can_say_that_it_broke(self):
        with mock.patch("briefing.hall_window.Window.crash", return_value=True) as crash:
            for head in ({}, {"Origin": "http://localhost:3000"}, {"Origin": "https://evil.example"}):
                self.assertEqual(self.ask("/crash", {"error": "x"}, **head)[0], 403)
            self.assertEqual(self.ask("/crash", {"error": 5}, **self.hall)[0], 400)
            crash.assert_not_called()
            code, body, _ = self.ask("/crash", {"what": "error", "error": "TypeError"}, **self.hall)
            self.assertEqual((code, json.loads(body)), (200, {"again": True}))
            crash.assert_called_once_with("error", "TypeError", itself=True)

    def test_keys_go_in_and_never_come_out(self):
        code, said, _ = self.ask("/private/key", {"name": "finnhub", "value": "abcdefabcdefabcdefab"}, **self.hall)
        self.assertEqual(code, 200)
        for path in ("/private/settings", "/private/money", "/private/report", "/health", "/sources", "/brief"):
            body = self.ask(path, **self.hall)[1]
            for word in ("abcdefabcdefabcdefab", SECRET, "access-sandbox", "0123456789abcdef01234567"):
                self.assertNotIn(word, body + said, path)
        code, said, _ = self.ask("/private/key", {"name": "finnhub", "value": "<script>"}, **self.hall)
        self.assertEqual((code, "script" in said), (400, False))

    def test_plaids_window_is_apart_and_good_for_one_connection(self):
        url = json.loads(self.ask("/private/connect", {"kind": "bank"}, **self.hall)[1])["url"]
        path = "/connect/" + url.rsplit("/", 1)[1]
        code, page, head = self.ask(path, Sec_Fetch_Site="same-site")
        self.assertEqual(code, 200)
        self.assertIn("frame-ancestors 'none'", head["Content-Security-Policy"])
        self.assertIsNone(head.get("Access-Control-Allow-Origin"))
        self.assertEqual(self.ask("/connect/guess")[0], 404)
        me = {"Origin": f"http://127.0.0.1:{self.cfg['port']}"}
        for origin in ({}, self.hall, {"Origin": "https://cdn.plaid.com"}):
            self.assertEqual(self.ask(path, {"public_token": "public-sandbox-1"}, **origin)[0], 403)
        self.assertEqual(self.ask("/private/money", **me)[0], 403, "Plaid's window can't read the figures")
        done = json.loads(self.ask(path, {"public_token": "public-sandbox-1", "institution": {"name": "B", "institution_id": "i"}, "accounts": []}, **me)[1])
        self.assertIn("connected", done["done"])

    def test_errors_and_the_log_hold_nothing_private(self):
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out), mock.patch.object(sums, "overview", side_effect=ValueError("SECRET-SHOP 12.00")):
            self.private.gets["money"] = self.private.money
            code, body, _ = self.ask("/private/money", **self.hall)
        self.assertEqual(code, 500)
        self.assertNotIn("SECRET", body + out.getvalue())
        for thing in (self.private.keys, self.private.vault, net.Bank("sandbox", "a", SECRET)):
            self.assertNotIn(SECRET, repr(thing))

    def test_carried_traffic_is_refused_whatever_it_says(self):
        for name in ("com.docker.backend.exe", "wslrelay.exe", "cloudflared.exe", ""):
            with mock.patch.object(caller, "program", return_value=name), mock.patch.object(caller.sys, "platform", "win32"):
                self.assertEqual(self.ask("/private/settings", **self.hall)[0], 403, name)
        if sys.platform == "win32":
            with socket.create_connection(("127.0.0.1", self.cfg["port"])) as s:
                self.assertIn("python", caller.program(s.getsockname()[1], self.cfg["port"]))

    def test_no_second_program_can_take_the_port(self):
        with socket.socket() as other:
            other.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            with self.assertRaises(OSError):
                other.bind(("127.0.0.1", self.cfg["port"]))

    def test_the_check_from_inside_passes(self):
        self.cfg["port"] = self.server.server_address[1]
        rows = proof.inside(self.cfg, self.cfg["port"])
        self.assertEqual([r for r in rows if not r[1]], [])

    def test_the_check_notices_a_leak(self):
        word = self.private.canary()
        with mock.patch.object(proof, "ask", side_effect=lambda url, *a, **k: (200, f"x {word}") if "/private/money" in url else (404, "")):
            rows = proof.outside("h", [word])
        self.assertEqual([ok for _, ok, _ in rows], [True, False, False])


if __name__ == "__main__":
    unittest.main()
