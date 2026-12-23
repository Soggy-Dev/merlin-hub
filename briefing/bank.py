"""The owner's banks, cards and broker, through Plaid. It only reads: see PLAID_ASKS in net.py for everything that is ever asked.

A real connection is precious: there are ten, and removing one doesn't give it back. So a token is saved before anything else is done with it, the same
accounts are never connected twice, a broken connection is repaired in place, and nothing here can remove one."""
import json
import re
import secrets as chance
import threading
import time
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional

from .net import Bank, BankError
from .vault import Keys, Shelf, Vault

LIMIT = 10  # real connections on the Trial plan
HISTORY = 730  # days; the most there is, and it can't be changed after the first connection
SCHEMA = """
CREATE TABLE IF NOT EXISTS notes (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS items (id TEXT PRIMARY KEY, bank_id TEXT, bank TEXT, kind TEXT, made REAL, state TEXT DEFAULT 'ok', cursor TEXT DEFAULT '', history TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS parts (item TEXT, part TEXT, ok REAL, tried REAL, fails INTEGER DEFAULT 0, error TEXT DEFAULT '', PRIMARY KEY (item, part));
CREATE TABLE IF NOT EXISTS accounts (id TEXT PRIMARY KEY, item TEXT, name TEXT, mask TEXT, type TEXT, subtype TEXT, current INTEGER, available INTEGER, most INTEGER, currency TEXT, at REAL, live INTEGER, gone INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS days (account TEXT, day TEXT, current INTEGER, PRIMARY KEY (account, day));
CREATE TABLE IF NOT EXISTS moves (id TEXT PRIMARY KEY, account TEXT, day TEXT, posted TEXT, name TEXT, merchant TEXT, amount INTEGER, currency TEXT, pending INTEGER, main TEXT, detail TEXT, channel TEXT);
CREATE TABLE IF NOT EXISTS fixes (key TEXT PRIMARY KEY, category TEXT, at REAL);
CREATE TABLE IF NOT EXISTS marks (move TEXT PRIMARY KEY, category TEXT, why TEXT, batch TEXT, at REAL);
CREATE TABLE IF NOT EXISTS subs (move TEXT PRIMARY KEY, word TEXT, name TEXT, every TEXT, at REAL);
CREATE TABLE IF NOT EXISTS debts (account TEXT PRIMARY KEY, kind TEXT, body TEXT, at REAL);
CREATE TABLE IF NOT EXISTS papers (id TEXT PRIMARY KEY, symbol TEXT, name TEXT, type TEXT, price TEXT, price_day TEXT, currency TEXT, cash INTEGER, contract TEXT);
CREATE TABLE IF NOT EXISTS held (account TEXT, paper TEXT, shares TEXT, cost INTEGER, price TEXT, price_day TEXT, value INTEGER, PRIMARY KEY (account, paper));
CREATE TABLE IF NOT EXISTS trades (id TEXT PRIMARY KEY, account TEXT, paper TEXT, day TEXT, name TEXT, shares TEXT, amount INTEGER, price TEXT, fees INTEGER, type TEXT, subtype TEXT, currency TEXT);
CREATE TABLE IF NOT EXISTS wordings (kind TEXT, start TEXT, facts TEXT, text TEXT, at REAL, PRIMARY KEY (kind, start));
CREATE INDEX IF NOT EXISTS moves_day ON moves (day);
"""
# What Plaid says when a bank simply has no such thing. That is not a fault.
NOT_THERE = {"PRODUCTS_NOT_SUPPORTED", "NO_LIABILITY_ACCOUNTS", "NO_INVESTMENT_ACCOUNTS", "NO_ACCOUNTS", "PRODUCT_NOT_ENABLED", "NO_INVESTMENT_AUTH_ACCOUNTS"}
NEEDS_YOU = {"ITEM_LOGIN_REQUIRED", "PENDING_EXPIRATION", "PENDING_DISCONNECT", "INVALID_CREDENTIALS", "ACCESS_NOT_GRANTED", "USER_SETUP_REQUIRED", "ITEM_LOCKED", "INSUFFICIENT_CREDENTIALS", "ADDITIONAL_CONSENT_REQUIRED"}
SAY = {"INVALID_API_KEYS": "Plaid doesn’t accept these keys. Check the client ID and the secret for this mode in Settings.", "NO_ANSWER": "Plaid didn’t answer. I’ll try again by myself.", "INSTITUTION_DOWN": "The bank isn’t answering just now. I’ll try again by myself.",
       "INSTITUTION_NOT_RESPONDING": "The bank isn’t answering just now. I’ll try again by myself.", "ITEM_LOGIN_REQUIRED": "The bank wants you to sign in again. Press Repair.", "PRODUCT_NOT_READY": "The bank is still getting this ready. I’ll try again by myself.",
       "RATE_LIMIT_EXCEEDED": "Too many questions at once. I’ll try again later."}


def say(code: str) -> str:
    return SAY.get(code) or ("The bank needs your permission again. Press Repair." if code in NEEDS_YOU else f"The bank’s service said {code.replace('_', ' ').lower()}. I’ll try again by myself.")


def cents(amount: Any) -> Optional[int]:
    return None if amount is None else int((Decimal(str(amount)) * 100).to_integral_value())


def text(amount: Any) -> Optional[str]:
    """A number of shares or a price, kept exactly as it came."""
    return None if amount is None else format(Decimal(str(amount)), "f")


RETIREMENT = {"roth", "ira", "roth 401k", "401k", "401a", "403b", "457b", "sep ira", "simple ira", "sarsep", "keogh", "pension", "profit sharing plan", "thrift savings plan", "retirement"}


def retired(account: Dict[str, Any]) -> bool:
    """Money for later. It counts in net worth, but is kept apart from regular investing."""
    return (account.get("subtype") or "").lower() in RETIREMENT


def called(bank: str, name: str) -> str:
    """An account's name to show. The bank is said once, and "individual" gets its capital; names that already have some, such as IRA, stay as they are."""
    bank, name = " ".join((bank or "").split()), " ".join((name or "").split())
    if bank and name.lower().startswith(bank.lower()) and not name[len(bank):len(bank) + 1].isalnum():
        name = name[len(bank):].strip(" ,:-")
    return " ".join([bank] * bool(bank) + [w[:1].upper() + w[1:] if w.islower() and w not in ("and", "of", "for", "the") else w for w in name.split()])


def merchant_key(name: str) -> str:
    """The same shop under the same name: without shop numbers, cities' digits and payment prefixes."""
    s = re.sub(r"^(sq|tst|py|pp|sp|paypal)\s*\*\s*", "", (name or "").lower())
    return " ".join(re.sub(r"[^a-z& ]+", " ", s).split())[:60] or (name or "").lower()[:60]


class Banks:
    """Everything of one mode: practice (Sandbox) or real (Production). The two never share a file."""

    def __init__(self, vault: Vault, keys: Keys, env: str, ask=None):
        self.env, self.keys, self.shelf = env, keys, Shelf(vault, "money" if env == "production" else "money-practice", SCHEMA)
        self._ask, self.sessions, self._lock = ask, {}, threading.Lock()

    def ready(self) -> bool:
        return self.keys.has("plaid_client") and self.keys.has(f"plaid_{self.env}")

    def ask(self, what: str, **body: Any) -> Dict[str, Any]:
        if self._ask:
            return self._ask(what, body)
        if not self.ready():
            raise BankError("INVALID_API_KEYS")
        return Bank(self.env, self.keys.get("plaid_client"), self.keys.get(f"plaid_{self.env}")).ask(what, body)

    # ---------------------------------------------------------------- connecting

    def used(self) -> int:
        """Connections ever made. A token without its row counts too: it was paid for all the same."""
        return len({i["id"] for i in self.shelf.all("SELECT id FROM items")} | {n.split(":", 2)[2] for n in self.keys.names(f"token:{self.env}:")})

    def begin(self, kind: str, item: str = "") -> str:
        """Opens a session at Plaid. `item`: repairs that connection, which uses none of the ten."""
        body: Dict[str, Any] = {"client_name": "M.E.R.L.I.N.", "language": "en", "country_codes": ["US"], "user": {"client_user_id": self._me()}}
        if item:
            token = self.keys.get(f"token:{self.env}:{item}")
            if not token:
                raise BankError("NO_SUCH_CONNECTION")
            body.update(access_token=token, update={"account_selection_enabled": True})
        else:
            if self.env == "production" and self.used() >= LIMIT:
                raise BankError("ALL_TEN_USED")
            first, others = ("investments", ["transactions", "liabilities"]) if kind == "broker" else ("transactions", ["investments", "liabilities"])
            body.update(products=[first], required_if_supported_products=others, transactions={"days_requested": HISTORY})
        link = self.ask("/link/token/create", **body)["link_token"]
        one = chance.token_urlsafe(24)
        with self._lock:
            self.sessions = {k: s for k, s in self.sessions.items() if s["at"] > time.time() - 3600}
            self.sessions[one] = {"link": link, "kind": kind, "item": item, "at": time.time(), "result": None}
        return one

    def _me(self) -> str:
        """Plaid wants to tell users apart. It gets a random number, not a name."""
        return self.shelf.note("me") or self.shelf.note("me", chance.token_hex(12))

    def same(self, bank_id: str, accounts: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """A connection that already holds one of these accounts."""
        theirs = {((a.get("name") or "").lower(), a.get("mask") or "") for a in accounts}
        for i in self.shelf.all("SELECT * FROM items WHERE bank_id=?", bank_id):
            mine = {(a["name"].lower(), a["mask"] or "") for a in self.shelf.all("SELECT name, mask FROM accounts WHERE item=?", i["id"])}
            if not theirs or not mine or mine & theirs:
                return i
        return None

    def finish(self, one: str, public: str, about: Dict[str, Any]) -> Dict[str, Any]:
        """What Plaid's window came back with. The new connection only costs one of the ten once its token is fetched, so the check for doubles comes first."""
        with self._lock:
            s = self.sessions.get(one)
            if not s:
                return {"error": "This window is too old. Close it and press the button again."}
            if s["result"]:
                return s["result"]  # the page asked twice
            if s["item"]:
                with self.shelf.open() as db:
                    db.execute("UPDATE items SET state='ok' WHERE id=?", (s["item"],))
                    db.execute("UPDATE parts SET tried=0, fails=0 WHERE item=?", (s["item"],))
                s["result"] = {"done": "Repaired. It used none of your ten connections.", "item": s["item"]}
                return s["result"]
            bank, accounts = about.get("institution") or {}, [a for a in about.get("accounts") or [] if isinstance(a, dict)]
            bank_id, name = str(bank.get("institution_id") or ""), str(bank.get("name") or "Bank")[:80]
            twin = self.same(bank_id, accounts) if bank_id else None
            if twin:
                s["result"] = {"error": f"{twin['bank']} is already connected with these accounts, so I did not connect it again and none of your connections was used. If it isn’t working, press Repair next to it.", "item": twin["id"]}
                return s["result"]
            self.keys.put(f"coming:{self.env}:{one}", json.dumps({"public": public, "bank_id": bank_id, "bank": name, "kind": s["kind"], "at": time.time()}))
            s["result"] = self._fetch(one)
            if s["result"].get("again"):
                return s["result"]
            return s["result"]

    def _fetch(self, one: str) -> Dict[str, Any]:
        """Swaps the short-lived token for the lasting one, and saves that before anything else can go wrong."""
        c = json.loads(self.keys.get(f"coming:{self.env}:{one}"))
        try:
            got = self.ask("/item/public_token/exchange", public_token=c["public"])
        except BankError as e:
            if e.code == "NO_ANSWER" and time.time() - c["at"] < 1700:  # it stays good for half an hour
                return {"done": f"{c['bank']} answered, but Plaid didn’t hand over the connection yet. It is saved and I’ll keep trying.", "again": True}
            self.keys.drop(f"coming:{self.env}:{one}")
            return {"error": say(e.code)}
        self.keys.put(f"token:{self.env}:{got['item_id']}", got["access_token"])
        with self.shelf.open() as db:
            db.execute("INSERT OR IGNORE INTO items (id, bank_id, bank, kind, made) VALUES (?,?,?,?,?)", (got["item_id"], c["bank_id"], c["bank"], c["kind"], time.time()))
        self.keys.drop(f"coming:{self.env}:{one}")
        return {"done": f"{c['bank']} is connected and saved. The first reading takes a few minutes; up to two years of history can take longer.", "item": got["item_id"]}

    def resume(self) -> None:
        """What was cut off: a token that was still on its way, or one whose row is missing."""
        for n in self.keys.names(f"coming:{self.env}:"):
            self._fetch(n.split(":", 2)[2])
        known = {i["id"] for i in self.shelf.all("SELECT id FROM items")}
        for n in self.keys.names(f"token:{self.env}:"):
            item = n.split(":", 2)[2]
            if item not in known:
                with self.shelf.open() as db:
                    db.execute("INSERT INTO items (id, bank_id, bank, kind, made) VALUES (?,?,?,?,?)", (item, "", "Bank", "bank", time.time()))

    # ---------------------------------------------------------------- reading

    def due(self, item: Dict[str, Any], now: float, at: str = "06:00") -> bool:
        """Once a day, at the hour in the settings or as soon as the computer is on again. Sooner while the history is still coming in or after a failure."""
        parts = self.shelf.all("SELECT * FROM parts WHERE item=?", item["id"])
        if not parts:
            return True
        tried, fails = max(p["tried"] or 0 for p in parts), max(p["fails"] for p in parts)
        if item["state"] == "repair":
            return now - tried > 6 * 3600  # another app may have repaired it
        if fails:
            return now - tried > min(3 * 3600, 300 * 2 ** min(fails, 6))
        if item["history"] in ("", "NOT_READY", "INITIAL_UPDATE_COMPLETE") and now - item["made"] < 2 * 86400:
            return now - tried > (120 if now - item["made"] < 3600 else 1800)
        hour, minute = map(int, at.split(":"))
        last = datetime.fromtimestamp(now).replace(hour=hour, minute=minute, second=0, microsecond=0)
        if last.timestamp() > now:
            last -= timedelta(days=1)
        return min(p["ok"] or p["tried"] or 0 for p in parts) < last.timestamp()

    def refresh(self, force: bool = False, at: str = "06:00") -> Dict[str, str]:
        self.resume()
        said = {}
        for item in self.shelf.all("SELECT * FROM items ORDER BY made"):
            if force or self.due(item, time.time(), at):
                said[item["id"]] = self.read(item)
        return said

    def read(self, item: Dict[str, Any]) -> str:
        token, wrong = self.keys.get(f"token:{self.env}:{item['id']}"), []
        for part, how in (("moves", self._moves), ("balances", self._balances), ("debts", self._debts), ("holdings", self._holdings), ("trades", self._trades)):
            now = time.time()
            try:
                how(item, token)
                self._tell(item["id"], part, now, now)
            except BankError as e:
                if e.code in NOT_THERE:
                    self._tell(item["id"], part, now, now, "none")
                    continue
                self._tell(item["id"], part, None, now, e.code)
                wrong.append(e.code)
                if e.code in NEEDS_YOU:
                    with self.shelf.open() as db:
                        db.execute("UPDATE items SET state='repair' WHERE id=?", (item["id"],))
                if e.code in NEEDS_YOU or e.code in ("INVALID_API_KEYS", "NO_ANSWER"):
                    break
        if not wrong:
            with self.shelf.open() as db:
                db.execute("UPDATE items SET state='ok' WHERE id=? AND state<>'ok'", (item["id"],))
        return ", ".join(wrong) or "read"

    def _tell(self, item: str, part: str, ok: Optional[float], tried: float, error: str = "") -> None:
        with self.shelf.open() as db:
            db.execute("INSERT INTO parts VALUES (?,?,?,?,?,?) ON CONFLICT(item, part) DO UPDATE SET ok=COALESCE(excluded.ok, ok), tried=excluded.tried, fails=CASE WHEN excluded.ok IS NULL THEN fails+1 ELSE 0 END, error=excluded.error", (item, part, ok, tried, 0 if ok else 1, error))

    def _moves(self, item: Dict[str, Any], token: str) -> None:
        """All pages first, then all of it at once: half an update would be a wrong sum."""
        for attempt in range(4):
            cursor, new, gone, status = item["cursor"], [], [], ""
            try:
                while True:
                    a = self.ask("/transactions/sync", access_token=token, count=500, **({"cursor": cursor} if cursor else {}))
                    new += a["added"] + a["modified"]
                    gone += [r["transaction_id"] for r in a["removed"]]
                    cursor, status = a["next_cursor"], a.get("transactions_update_status") or ""
                    if not a["has_more"]:
                        break
                break
            except BankError as e:
                if e.code != "TRANSACTIONS_SYNC_MUTATION_DURING_PAGINATION" or attempt == 3:
                    raise
        with self.shelf.open() as db:
            for t in new:
                before = t.get("pending_transaction_id")
                if before:  # the charge that was pending is this one now: it goes, and what the owner said about it stays
                    db.execute("INSERT OR IGNORE INTO fixes SELECT ?, category, at FROM fixes WHERE key=?", (f"move:{t['transaction_id']}", f"move:{before}"))
                    db.execute("INSERT OR IGNORE INTO marks SELECT ?, category, why, batch, at FROM marks WHERE move=?", (t["transaction_id"], before))
                    db.execute("DELETE FROM moves WHERE id=?", (before,))
                c = t.get("personal_finance_category") or {}
                db.execute("INSERT OR REPLACE INTO moves VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (t["transaction_id"], t["account_id"], t.get("authorized_date") or t["date"], t["date"], t.get("name") or "", t.get("merchant_name") or "", cents(t["amount"]), t.get("iso_currency_code") or t.get("unofficial_currency_code") or "", int(bool(t.get("pending"))), c.get("primary") or "OTHER", c.get("detailed") or "", t.get("payment_channel") or ""))
            db.executemany("DELETE FROM moves WHERE id=?", [(g,) for g in gone])
            db.execute("DELETE FROM marks WHERE move NOT IN (SELECT id FROM moves)")
            db.execute("UPDATE items SET cursor=?, history=? WHERE id=?", (cursor, status, item["id"]))
        item["cursor"] = cursor

    def _balances(self, item: Dict[str, Any], token: str) -> None:
        live = True
        try:
            old = (datetime.now().astimezone() - timedelta(days=7)).isoformat(timespec="seconds")  # some banks have no newer one for cards and say so with its time
            a = self.ask("/accounts/balance/get", access_token=token, options={"min_last_updated_datetime": old})
        except BankError as e:
            if e.code in NEEDS_YOU or e.code in ("INVALID_API_KEYS", "NO_ANSWER"):
                raise
            live, a = False, self.ask("/accounts/get", access_token=token)
        now, today = time.time(), date.today().isoformat()
        with self.shelf.open() as db:
            db.execute("UPDATE accounts SET gone=1 WHERE item=?", (item["id"],))
            for x in a["accounts"]:
                b, told = x["balances"], None
                try:
                    told = datetime.fromisoformat(b["last_updated_datetime"].replace("Z", "+00:00")).timestamp()
                except (KeyError, AttributeError, ValueError):
                    pass
                current = b.get("current") if b.get("current") is not None else (b.get("available") if x["type"] == "depository" else None)
                row = (x["account_id"], item["id"], x.get("name") or x.get("official_name") or "Account", x.get("mask") or "", x["type"], x.get("subtype") or "", cents(current), cents(b.get("available")), cents(b.get("limit")), b.get("iso_currency_code") or b.get("unofficial_currency_code") or "", told or now, int(live or bool(told)))
                db.execute("INSERT OR REPLACE INTO accounts VALUES (?,?,?,?,?,?,?,?,?,?,?,?,0)", row)
                if row[6] is not None:
                    db.execute("INSERT OR REPLACE INTO days VALUES (?,?,?)", (x["account_id"], today, row[6]))

    def _debts(self, item: Dict[str, Any], token: str) -> None:
        got = self.ask("/liabilities/get", access_token=token)["liabilities"]
        with self.shelf.open() as db:
            for kind in got:
                for d in got[kind] or []:
                    if d.get("account_id"):
                        db.execute("INSERT OR REPLACE INTO debts VALUES (?,?,?,?)", (d["account_id"], kind, json.dumps({k: d.get(k) for k in ("next_payment_due_date", "minimum_payment_amount", "last_statement_balance", "last_statement_issue_date", "is_overdue", "next_monthly_payment", "last_payment_amount", "last_payment_date", "aprs", "interest_rate", "interest_rate_percentage")}), time.time()))

    def _papers(self, db, papers: List[Dict[str, Any]]) -> None:
        for p in papers:
            db.execute("INSERT OR REPLACE INTO papers VALUES (?,?,?,?,?,?,?,?,?)", (p["security_id"], (p.get("ticker_symbol") or "").upper(), p.get("name") or p.get("ticker_symbol") or "Unnamed", p.get("type") or "other", text(p.get("close_price")), p.get("close_price_as_of") or "", p.get("iso_currency_code") or p.get("unofficial_currency_code") or "", int(bool(p.get("is_cash_equivalent")) or p.get("type") == "cash"), json.dumps(p.get("option_contract"))))

    def _holdings(self, item: Dict[str, Any], token: str) -> None:
        a = self.ask("/investments/holdings/get", access_token=token)
        both: Dict[Any, List[Any]] = {}
        for h in a["holdings"]:  # a broker may split one holding into several lines
            k, shares, cost, value = (h["account_id"], h["security_id"]), None if h.get("quantity") is None else Decimal(str(h["quantity"])), cents(h.get("cost_basis")), cents(h.get("institution_value"))
            o = both.get(k)
            both[k] = [shares, cost, text(h.get("institution_price")), h.get("institution_price_as_of") or "", value] if not o else [None if None in (o[0], shares) else o[0] + shares, None if None in (o[1], cost) else o[1] + cost, o[2], o[3], None if None in (o[4], value) else o[4] + value]
        with self.shelf.open() as db:
            self._papers(db, a["securities"])
            db.executemany("DELETE FROM held WHERE account=?", [(x["account_id"],) for x in a["accounts"]])
            db.executemany("INSERT INTO held VALUES (?,?,?,?,?,?,?)", [(*k, text(v[0]), *v[1:]) for k, v in both.items()])

    def _trades(self, item: Dict[str, Any], token: str) -> None:
        day, end, got, papers = (date.today() - timedelta(days=HISTORY)).isoformat(), date.today().isoformat(), [], {}
        while True:
            a = self.ask("/investments/transactions/get", access_token=token, start_date=day, end_date=end, options={"count": 500, "offset": len(got)})
            got += a["investment_transactions"]
            papers.update({p["security_id"]: p for p in a["securities"]})
            if len(got) >= a["total_investment_transactions"] or not a["investment_transactions"]:
                break
        with self.shelf.open() as db:
            self._papers(db, [p for k, p in papers.items() if not db.execute("SELECT 1 FROM papers WHERE id=?", (k,)).fetchone()])
            mine = [r["id"] for r in db.execute("SELECT id FROM accounts WHERE item=?", (item["id"],))]
            db.executemany("DELETE FROM trades WHERE account=? AND day>=?", [(m, day) for m in mine])  # the answer is complete for these days; older ones are kept
            for t in got:
                db.execute("INSERT OR REPLACE INTO trades VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (t["investment_transaction_id"], t["account_id"], t.get("security_id"), t["date"], t.get("name") or "", text(t.get("quantity")), cents(t["amount"]), text(t.get("price")), cents(t.get("fees")), t["type"], t.get("subtype") or "", t.get("iso_currency_code") or t.get("unofficial_currency_code") or ""))
            db.execute("INSERT INTO notes VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (f"trades_from:{item['id']}", json.dumps(min([t["date"] for t in got], default=""))))

    # ---------------------------------------------------------------- what the settings page shows

    def connections(self) -> List[Dict[str, Any]]:
        out = []
        for i in self.shelf.all("SELECT * FROM items ORDER BY made"):
            parts = {p["part"]: p for p in self.shelf.all("SELECT * FROM parts WHERE item=?", i["id"])}
            wrong = next((p["error"] for p in parts.values() if p["fails"]), "")
            out.append({"id": i["id"], "bank": i["bank"], "made": i["made"], "repair": i["state"] == "repair", "wrong": say(wrong) if wrong else "", "history": i["history"] == "HISTORICAL_UPDATE_COMPLETE" or parts.get("moves", {}).get("error") == "none",
                        "ok": min((p["ok"] for p in parts.values() if p["ok"]), default=None) if not wrong else max((p["ok"] or 0 for p in parts.values()), default=0) or None,
                        "accounts": [{**a, "called": called(i["bank"], a["name"])} for a in self.shelf.all("SELECT name, mask, type, subtype, at, live, gone FROM accounts WHERE item=?", i["id"])]})
        return out
