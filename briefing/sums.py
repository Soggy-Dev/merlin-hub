"""Every sum about money. Whole cents, no estimates: what isn't known is said, not filled in. No model has a part in this."""
import calendar
import json
import re
import statistics
import time
from collections import defaultdict
from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Tuple

from .bank import called, merchant_key, retired

NAMES = {"FOOD_AND_DRINK": "Food and drink", "GENERAL_MERCHANDISE": "Shopping", "RENT_AND_UTILITIES": "Rent and utilities", "TRANSPORTATION": "Transport", "TRAVEL": "Travel", "ENTERTAINMENT": "Entertainment", "MEDICAL": "Health",
         "PERSONAL_CARE": "Personal care", "GENERAL_SERVICES": "Services", "HOME_IMPROVEMENT": "Home", "GOVERNMENT_AND_NON_PROFIT": "Taxes and giving", "LOAN_PAYMENTS": "Loan payments", "BANK_FEES": "Fees and interest", "OTHER": "Not sorted"}
CHOICES = {**NAMES, "INCOME": "Income", "TRANSFER": "Transfer, not counted"}  # what the owner can choose
LOOKS_MOVED = re.compile(r"payment|transfer|autopay|thank you|robinhood|brokerage|\bach\b|deposit|withdraw|savings", re.I)
BILLS = {"RENT_AND_UTILITIES", "LOAN_PAYMENTS"}
D = date.fromisoformat


def accounts(shelf) -> Dict[str, Dict[str, Any]]:
    return {a["id"]: a for a in shelf.all("SELECT a.*, i.bank, i.state FROM accounts a JOIN items i ON i.id=a.item")}


def sorted_moves(shelf) -> List[Dict[str, Any]]:
    """All transactions, each with its category and what it is: spend, refund, income, in, card (a payment to a card), moved, cash or loan."""
    mine, fixes, marks = accounts(shelf), {r["key"]: r["category"] for r in shelf.all("SELECT key, category FROM fixes")}, {r["move"]: r for r in shelf.all("SELECT * FROM marks")}
    out = shelf.all("SELECT * FROM moves ORDER BY day DESC, posted DESC, id")
    for t in out:
        t["key"] = merchant_key(t["merchant"] or t["name"])
        a = mine.get(t["account"], {})
        t["where"], t["place"] = a.get("name", "Account"), a.get("type", "")
        t["fixed"] = fixes.get(f"move:{t['id']}") or fixes.get(f"merchant:{t['key']}") or ""
        m = marks.get(t["id"])
        t["mark"], t["reason"], t["unmarked"] = (m["category"], m["why"], not m["category"]) if m else ("", "", False)
    _pair(out)
    _meet(out, shelf)
    for t in out:
        t["kind"], t["category"] = _kind(t)
    return out


def _pair(moves: List[Dict[str, Any]]) -> None:
    """The two ends of one transfer between the owner's own accounts: same amount, opposite signs, a few days apart, and at least one end says so."""
    says = lambda t: t["main"].startswith("TRANSFER") or t["detail"] == "LOAN_PAYMENTS_CREDIT_CARD_PAYMENT" or bool(LOOKS_MOVED.search(t["name"]))  # noqa: E731
    into = defaultdict(list)
    for t in moves:
        if t["amount"] < 0 and not t["fixed"] and t["place"] != "loan" and t["main"] != "INCOME":
            into[(-t["amount"], t["currency"])].append(t)
    for t in sorted((t for t in moves if t["amount"] > 0 and not t["fixed"] and t["place"] != "loan"), key=lambda t: t["day"]):
        near = [o for o in into[(t["amount"], t["currency"])] if "twin" not in o and o["account"] != t["account"] and abs((D(o["day"]) - D(t["day"])).days) <= 5 and (says(t) or says(o)) and (t["main"].startswith(("TRANSFER", "LOAN_PAYMENTS", "OTHER")) or says(t))]
        if near:
            o = min(near, key=lambda o: abs((D(o["day"]) - D(t["day"])).days))
            t["twin"], o["twin"] = o["id"], t["id"]
            t["other"], o["other"] = o["place"], t["place"]


def _meet(moves: List[Dict[str, Any]], shelf) -> None:
    """The same between a bank and a broker. The broker lists what came in and went out apart from trades; whatever the bank calls its end, it is neither spending nor income."""
    flows = shelf.all("SELECT t.id, t.day, t.amount, t.account, i.bank FROM trades t JOIN accounts a ON a.id=t.account JOIN items i ON i.id=a.item LEFT JOIN papers q ON q.id=t.paper"
                      " WHERE (t.type='transfer' OR t.subtype IN ('deposit','withdrawal','contribution','transfer')) AND t.amount<>0 AND (q.id IS NULL OR q.type='cash')")
    words = {w for f in flows for w in re.findall(r"[a-z]{5,}", f["bank"].lower())} - {"investments", "investment", "financial", "brokerage", "securities"}
    by = defaultdict(list)
    for f in flows:
        by[-f["amount"]].append(f)
    for t in sorted(moves, key=lambda t: t["day"]):
        said = f"{t['name']} {t['merchant']}".lower()
        if "twin" in t or t["fixed"] or t["place"] != "depository" or not (t["main"].startswith("TRANSFER") or any(w in said for w in words)):
            continue
        near = [f for f in by[t["amount"]] if "met" not in f and abs((D(f["day"]) - D(t["day"])).days) <= 7]
        if near:
            f = min(near, key=lambda f: abs((D(f["day"]) - D(t["day"])).days))
            f["met"], t["twin"], t["other"] = True, f["id"], "investment"


def _kind(t: Dict[str, Any]) -> Tuple[str, str]:
    out, main, fix = t["amount"] > 0, t["main"], t["fixed"]
    if fix == "TRANSFER":
        return "moved", "TRANSFER"
    if fix:
        return ("spend", fix) if out else ("income", "INCOME") if fix == "INCOME" else ("refund", fix)
    if "twin" in t:
        return ("card" if "credit" in (t["place"], t["other"]) else "moved"), "TRANSFER"
    if t.get("mark") == "INCOME" and not out:
        return "income", "INCOME"
    if t["detail"] == "LOAN_PAYMENTS_CREDIT_CARD_PAYMENT":
        return "card", "TRANSFER"
    if t["place"] in ("credit", "loan") and not out and main in ("LOAN_PAYMENTS", "TRANSFER_IN", "TRANSFER_OUT", "INCOME", "OTHER", "LOAN_DISBURSEMENTS"):
        return "card", "TRANSFER"
    if t["place"] == "loan":
        return ("spend", main) if main == "BANK_FEES" else ("loan", "TRANSFER")
    if main == "LOAN_DISBURSEMENTS":
        return "loan", "TRANSFER"
    if t["detail"] == "TRANSFER_OUT_WITHDRAWAL":
        return "cash", "TRANSFER"
    if main in ("TRANSFER_IN", "TRANSFER_OUT"):
        return "moved", "TRANSFER"
    if out:
        return "spend", main if main in NAMES else "OTHER"
    if main == "INCOME":
        return "income", "INCOME"
    return ("refund", main) if main in NAMES and main != "OTHER" else ("in", "OTHER")


# ---------------------------------------------------------------- deposits the bank only calls a transfer

APP = re.compile(r"\b(cash ?app|square cash|venmo|zelle|pay ?pal|apple cash|google pay|gpay|meta pay|facebook pay|remitly|xoom|western union|moneygram|wise)\b", re.I)
OWN = re.compile(r"\b(transfer from|online transfer|internal transfer|from (checking|savings)|xfer|refund|return(ed)?|reversal|loan|advance|cash back|cashback|reward)\b", re.I)
CLEAR = (  # what a deposit says about itself, and what that makes it. Anything else stays as it is and is shown to the owner.
    ("It says it is pay from an employer.", re.compile(r"\b(payroll|salary|wages|paychecks?|direct dep(osit)?|dir(ect)? dep|reg\.? ?salary)\b", re.I)),
    ("It is a payout from a sales platform or a card processor.", re.compile(r"\b(shopify|stripe|square inc|etsy|ebay|depop|poshmark|mercari|grailed|stockx|tiktok shop|gumroad|patreon|amazon (seller|payments|mktplace pmts)|bankcard|merchant (services|bankcd|dep(osit)?))\b", re.I)),
    ("It is interest.", re.compile(r"\binterest (paid|payment|earned|credit)\b|\bintrst\b", re.I)),
    ("It is a payment from the government.", re.compile(r"\b(irs treas|us treasury|treas 310|ssa treas|tax ref(und)?|vaed treas|unemployment (benefit|insurance|comp))\b", re.I)))


def deposit(t: Dict[str, Any]) -> bool:
    """Money that came into a bank account and is counted neither as income nor as anything else."""
    return t["place"] == "depository" and t["amount"] < 0 and t["kind"] in ("moved", "in") and "twin" not in t and not t["fixed"]


def clear(t: Dict[str, Any]) -> str:
    """Why a deposit is certainly income, or nothing. A payment app never is: it can be a customer, a friend or the owner's own money."""
    said = f"{t['name']} {t['merchant']}"
    if t["currency"] not in ("USD", "") or APP.search(said) or OWN.search(re.sub(r"\btax refund\b", "", said, flags=re.I)):
        return ""
    why, says = next(((w, s) for w, s in CLEAR if s.search(said)), ("", None))
    if says is CLEAR[0][1] and not re.search(r"payroll|salary|wages|paycheck", said, re.I) and not re.search(r"[a-z]{3}", re.sub(r"\b(ach|credit|ppd|ccd|web|des|indn|deposit|bank|electronic|from|mobile)\b", "", says.sub("", said.lower()))):
        return ""  # a direct deposit that doesn't name who paid
    return why


def income_marks(shelf) -> int:
    """Marks what is clearly income, apart from what the owner set, so that it can be taken back. One that was taken back isn't marked again."""
    new = [(t["id"], why) for t in sorted_moves(shelf) if deposit(t) and not t["pending"] and not t["unmarked"] and (why := clear(t))]
    if new:
        now = time.time()
        with shelf.open() as db:
            db.executemany("INSERT INTO marks VALUES (?,'INCOME',?,?,?)", [(i, why, f"{now:.0f}", now) for i, why in new])
    return len(new)


def unmark(shelf, move: str = "") -> int:
    """Takes one mark back, or all of them. It is remembered, or the next reading would set it again."""
    with shelf.open() as db:
        return db.execute("UPDATE marks SET category='' WHERE category<>''" + (" AND move=?" if move else ""), (move,) if move else ()).rowcount


def marks(shelf, moves: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """What was marked by rule, and the deposits only the owner can explain, each with the reason."""
    moves = sorted_moves(shelf) if moves is None else moves

    def why(t):
        app = APP.search(f"{t['name']} {t['merchant']}")
        if t["unmarked"]:
            return "You took my mark off."
        if app or t["detail"].endswith("FROM_APPS"):
            return f"It came through {app[0].title() if app else 'a payment app'}. That can be a customer, a friend or your own money."
        return "Cash put in at a machine. The bank can’t know where it came from." if re.match(r"\W*atm\b", t["name"], re.I) else "The bank names nobody who paid it."
    return {"marked": [slim(t) for t in moves if t["kind"] == "income" and t["mark"] and not t["fixed"]], "unclear": [{**slim(t), "why": why(t)} for t in moves if deposit(t)]}


# ---------------------------------------------------------------- a day, a week, a month

def span(kind: str, day: date) -> Tuple[date, date]:
    if kind == "week":
        start = day - timedelta(days=day.weekday())
        return start, start + timedelta(days=6)
    if kind == "month":
        return day.replace(day=1), day.replace(day=calendar.monthrange(day.year, day.month)[1])
    return day, day


def totals(moves: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Money in, spending after refunds, and by category and shop. Dollars only; anything else is counted apart."""
    o: Dict[str, Any] = {k: 0 for k in ("income", "other_in", "spent", "refunds", "net_spent", "fees", "moved", "moved_in", "cash", "card", "loan", "pending")}
    by, shops = defaultdict(int), defaultdict(int)
    foreign = [t for t in moves if t["currency"] not in ("USD", "")]
    for t in moves:
        if t in foreign:
            continue
        a, k = t["amount"], t["kind"]
        if k in ("spend", "refund"):
            by[t["category"]] += a
            shops[t["merchant"] or t["name"]] += a
            o["spent" if k == "spend" else "refunds"] += abs(a)
            o["pending"] += a if t["pending"] else 0
            o["fees"] += a if t["category"] == "BANK_FEES" else 0
        elif k in ("income", "in"):
            o["income" if k == "income" else "other_in"] -= a
        elif a > 0 or k == "loan":  # a transfer has two ends; it is counted once, by the end it left
            o[k] += abs(a)
        elif k == "moved" and "twin" not in t:
            o["moved_in"] -= a  # from an account that isn't connected
    o["net_spent"], o["money_in"] = o["spent"] - o["refunds"], o["income"] + o["other_in"]
    o["kept"] = o["money_in"] - o["net_spent"]
    o["categories"] = [{"id": c, "name": NAMES.get(c, c), "amount": a} for c, a in sorted(by.items(), key=lambda x: -x[1]) if a]
    o["merchants"] = [{"name": n, "amount": a} for n, a in sorted(shops.items(), key=lambda x: -x[1]) if a > 0]
    o["foreign"] = [{"name": t["merchant"] or t["name"], "amount": t["amount"], "currency": t["currency"]} for t in foreign]
    return o


def report(shelf, kind: str, day: date, today: Optional[date] = None, moves: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    today = today or date.today()
    moves = sorted_moves(shelf) if moves is None else moves
    start, end = span(kind, day)
    seen = min(end, today)
    here = [t for t in moves if start.isoformat() <= t["day"] <= end.isoformat()]
    before_start, before_end = span(kind, start - timedelta(days=1))
    if seen < end:  # a period that isn't over is compared with as many days of the one before
        before_end = min(before_end, before_start + (seen - start))
    before = totals([t for t in moves if before_start.isoformat() <= t["day"] <= before_end.isoformat()])
    first = min((t["day"] for t in moves), default="")
    whole = bool(first) and first <= before_start.isoformat()
    now, was = totals(here), {c["id"]: c["amount"] for c in before["categories"]}
    for c in now["categories"]:
        c["before"] = was.get(c["id"], 0) if whole else None
    odd = unusual(moves, start, seen)
    return {"kind": kind, "start": start.isoformat(), "end": end.isoformat(), "over": end < today, "days": (seen - start).days + 1, **now, "before": {k: before[k] for k in ("money_in", "net_spent", "kept", "fees")} if whole else None,
            "moves": [slim(t) for t in here], "unusual": odd, "fees_list": [slim(t) for t in here if t["kind"] == "spend" and t["category"] == "BANK_FEES"], "worth": worth_change(shelf, start, seen), "covers": bool(first) and first <= start.isoformat()}


def slim(t: Dict[str, Any]) -> Dict[str, Any]:
    return {"id": t["id"], "day": t["day"], "name": t["merchant"] or t["name"], "said": t["name"], "amount": t["amount"], "currency": t["currency"], "pending": bool(t["pending"]), "kind": t["kind"], "category": t["category"], "where": t["where"], "fixed": bool(t["fixed"]), "marked": t["reason"] if t["mark"] and t["kind"] == "income" and not t["fixed"] else ""}


def months(moves: List[Dict[str, Any]], today: date, most: int = 13) -> List[Dict[str, Any]]:
    """In and out of each month. The first month of the history may be cut off, so it says so."""
    by = defaultdict(list)
    for t in moves:
        by[t["day"][:7]].append(t)
    first = min((t["day"] for t in moves), default="")
    out = []
    for m in sorted(by)[-most:]:
        s = totals(by[m])
        out.append({"month": m, "money_in": s["money_in"], "net_spent": s["net_spent"], "kept": s["kept"], "partial": m == today.isoformat()[:7] or (m == first[:7] and first[8:] != "01")})
    return out


# ---------------------------------------------------------------- what stands out

def unusual(moves: List[Dict[str, Any]], start: date, end: date) -> List[Dict[str, Any]]:
    """Fixed rules, each compared only with what came before the charge."""
    spends = sorted((t for t in moves if t["kind"] == "spend" and t["currency"] in ("USD", "")), key=lambda t: (t["day"], t["id"]))
    seen, out = defaultdict(list), []
    size = [t["amount"] for t in spends if t["day"] < start.isoformat() and t["day"] >= (start - timedelta(days=180)).isoformat() and t["category"] not in BILLS]
    large = statistics.quantiles(size, n=20)[-1] if len(size) >= 40 else None
    for t in spends:
        old, why = seen[t["key"]], ""
        if start.isoformat() <= t["day"] <= end.isoformat():
            twins = [o for o in old if o["amount"] == t["amount"] and o["account"] == t["account"] and (D(t["day"]) - D(o["day"])).days <= 1]
            usual = statistics.median([o["amount"] for o in old]) if len(old) >= 3 else None
            if twins and t["amount"] >= 500:
                why = "The same amount from the same place within a day: it could be a double charge."
            elif usual and t["amount"] >= 3 * usual and t["amount"] - usual >= 2500:
                why = f"About {t['amount'] / usual:.0f} times what you usually pay here."
            elif not old and large and t["amount"] > max(large, 10000):
                why = "A first charge from here, and larger than 95% of your charges in the last six months."
        if why:
            out.append({**slim(t), "why": why})
        seen[t["key"]].append(t)
    return out[::-1]


PERIODS = ((7, 1, "week", 4), (14, 2, "two weeks", 3), (30, 4, "month", 3), (91, 7, "three months", 3), (365, 10, "year", 2))
PER_MONTH = {"week": 52 / 12, "two weeks": 26 / 12, "month": 1, "three months": 1 / 3, "year": 1 / 12}


def later(day: date, every: str) -> date:
    if every == "week":
        return day + timedelta(days=7)
    if every == "two weeks":
        return day + timedelta(days=14)
    n = {"month": 1, "three months": 3, "year": 12}[every]
    y, m = divmod(day.year * 12 + day.month - 1 + n, 12)
    return date(y, m + 1, min(day.day, calendar.monthrange(y, m + 1)[1]))


def repeating(moves: List[Dict[str, Any]], today: date) -> List[Dict[str, Any]]:
    """Charges that come back at even intervals. Subscriptions keep their price; bills may change it."""
    by = defaultdict(list)
    for t in moves:
        if t["kind"] == "spend" and t["currency"] in ("USD", ""):
            by[t["key"]].append(t)
    out = []
    for all_ in by.values():
        all_.sort(key=lambda t: t["day"])
        days = sorted({t["day"] for t in all_})
        if len(days) < 2:
            continue
        gaps = [(D(b) - D(a)).days for a, b in zip(days, days[1:])]
        for long, give, every, least in PERIODS:
            last = gaps[-3:]
            if len(days) < least or any(abs(g - long) > give for g in last):
                continue
            new, sums = all_[-1], [sum(t["amount"] for t in all_ if t["day"] == d) for d in days[-4:]]
            bill = new["category"] in BILLS or new["detail"].endswith(("INSURANCE", "TELEPHONE", "INTERNET_AND_CABLE"))
            even = max(sums) <= min(sums) * (1.05 if every in ("week", "two weeks") else 1.3)
            if not even and not bill:
                break
            due = later(D(days[-1]), every)
            if due < today - timedelta(days=10):
                break  # it stopped coming
            out.append({"name": new["merchant"] or new["name"], "every": every, "amount": sums[-1], "last": days[-1], "next": due.isoformat(), "bill": bill, "monthly": round(sums[-1] * PER_MONTH[every]), "rose": sums[-1] - sums[-2] if sums[-1] != sums[-2] and not bill else 0, "category": new["category"]})
            break
    return sorted(out, key=lambda r: r["next"])


def bills(shelf, again: List[Dict[str, Any]], today: date, ahead: int = 30) -> List[Dict[str, Any]]:
    """What must be paid soon. Dates from the bank are facts; dates worked out from earlier charges say that they are expected."""
    mine, out, kinds = accounts(shelf), [], set()
    for d in shelf.all("SELECT * FROM debts"):
        b, a = json.loads(d["body"]), mine.get(d["account"])
        if not a or a["gone"]:
            continue
        kinds.add(d["kind"])
        due = b.get("next_payment_due_date")
        owed = [round((b.get(k) or 0) * 100) for k in ("minimum_payment_amount", "last_statement_balance", "next_monthly_payment")]
        if b.get("is_overdue") or (due and today.isoformat() <= due <= (today + timedelta(days=ahead)).isoformat()):
            out.append({"name": called(a["bank"], a["name"]), "day": due or "", "amount": owed[2] or owed[0], "statement": owed[1] if d["kind"] == "credit" else 0, "overdue": bool(b.get("is_overdue")), "sure": True})
    for r in again:
        if r["category"] == "LOAN_PAYMENTS" and kinds & {"student", "mortgage"}:
            continue  # the bank already gave the date
        if today.isoformat() <= r["next"] <= (today + timedelta(days=ahead)).isoformat():
            out.append({"name": r["name"], "day": r["next"], "amount": r["amount"], "statement": 0, "overdue": False, "sure": False})
    return sorted(out, key=lambda b: (not b["overdue"], b["day"]))


# ---------------------------------------------------------------- balances and worth

def signed(a: Dict[str, Any]) -> int:
    return -1 if a["type"] in ("credit", "loan") else 1


def worth(shelf) -> Dict[str, Any]:
    have = owe = later_ = 0
    left, apart = [], []
    for a in accounts(shelf).values():
        if retired(a):
            apart.append(a)
        if a["current"] is None or a["currency"] not in ("USD", ""):
            left.append(called(a["bank"], a["name"]))
        elif signed(a) > 0:
            have += a["current"]
            later_ += a["current"] if retired(a) else 0
        else:
            owe += a["current"]
    known = [a for a in apart if a["current"] is not None]
    return {"have": have, "owe": owe, "net": have - owe, "left_out": left, "retirement": {"name": "Roth IRA" if all(a["subtype"] == "roth" for a in apart) else "Retirement", "amount": later_ if known else None} if apart else None}


def worth_by_day(shelf) -> List[Dict[str, Any]]:
    """From the first day a balance was read. Earlier days are unknown and stay so. `known` is how many accounts the figure holds: a new account makes a step that isn't a gain."""
    mine, by = {k: a for k, a in accounts(shelf).items() if a["currency"] in ("USD", "")}, defaultdict(dict)
    for r in shelf.all("SELECT * FROM days"):
        if r["account"] in mine:
            by[r["day"]][r["account"]] = r["current"]
    last: Dict[str, int] = {}
    out = []
    for day in sorted(by):
        last.update(by[day])
        out.append({"day": day, "net": sum(v * signed(mine[k]) for k, v in last.items()), "known": len(last), "read": len(by[day])})
    return out


def worth_change(shelf, start: date, end: date) -> Optional[Dict[str, Any]]:
    """Between two days, over the accounts whose balance is known on both."""
    mine = {k: a for k, a in accounts(shelf).items() if a["currency"] in ("USD", "")}
    at = lambda k, day: shelf.one("SELECT current FROM days WHERE account=? AND day<=? ORDER BY day DESC LIMIT 1", k, day)  # noqa: E731
    old, new, both = 0, 0, 0
    for k, a in mine.items():
        x, y = at(k, (start - timedelta(days=1)).isoformat()), at(k, end.isoformat())
        if x and y:
            old, new, both = old + x["current"] * signed(a), new + y["current"] * signed(a), both + 1
    return {"from": old, "to": new, "change": new - old, "accounts": both, "of": len(mine)} if both else None


def lacks(shelf, a: Dict[str, Any]) -> str:
    """What of this account's past never comes, asked for from the very beginning. Said, never filled in. An empty account lacks nothing."""
    if a["type"] in ("investment", "brokerage"):
        sums = {r["type"]: r["n"] for r in shelf.all("SELECT type, COUNT(*) n FROM trades WHERE account=? GROUP BY type", a["id"])}
        if a["subtype"] == "crypto exchange" and sums.get("sell") and not sums.get("buy"):
            return "Purchases are not provided, only sales."
        return "Trades are not provided." if not sums and a["current"] else ""
    if a["type"] != "depository" or not a["current"] or shelf.one("SELECT 1 FROM moves WHERE account=? LIMIT 1", a["id"]):
        return ""
    done = shelf.one("SELECT i.history, p.ok FROM items i JOIN parts p ON p.item=i.id AND p.part='moves' WHERE i.id=?", a["item"])
    return "Transactions are not provided, only the balance." if done and done["ok"] and done["history"] == "HISTORICAL_UPDATE_COMPLETE" else ""


def reach(shelf) -> List[Dict[str, Any]]:
    """How far back each account goes, as far as the bank or broker sent it."""
    out = []
    for a in accounts(shelf).values():
        invests = a["type"] in ("investment", "brokerage")
        r = shelf.one(f"SELECT COUNT(*) n, MIN(day) first, MAX(day) last FROM {'trades' if invests else 'moves'} WHERE account=?", a["id"])
        out.append({"id": a["id"], "name": called(a["bank"], a["name"]), "subtype": a["subtype"] or a["type"], "what": "trades and transfers" if invests else "transactions", "count": r["n"], "first": r["first"], "last": r["last"], "empty": a["current"] == 0, "lacks": lacks(shelf, a),
                    "balances": (shelf.one("SELECT MIN(day) d FROM days WHERE account=?", a["id"]) or {}).get("d")})
    return out


def missing(shelf, env: str, now: Optional[float] = None) -> List[str]:
    """What went wrong or is still to come, in the owner's words. What a bank never sends isn't here: it says "Not provided" where the figure would be."""
    now, out = now or time.time(), []
    items = shelf.all("SELECT * FROM items")
    if not items:
        return ["No bank is connected yet."]
    parts = {(p["item"], p["part"]): p for p in shelf.all("SELECT * FROM parts")}
    what = {"moves": "transactions", "balances": "balances", "debts": "card and loan details", "holdings": "holdings", "trades": "trades"}
    for i in items:
        if i["state"] == "repair":
            out.append(f"{i['bank']} needs you to sign in again, so its figures have stopped. Press Repair under Accounts.")
            continue
        if i["history"] in ("", "NOT_READY", "INITIAL_UPDATE_COMPLETE") and parts.get((i["id"], "moves"), {}).get("error") != "none":
            out.append(f"{i['bank']} is still sending older transactions, so earlier months are not complete.")
        for part, name in what.items():
            p = parts.get((i["id"], part))
            if p and p["error"] == "none":
                continue
            if not p or not p["ok"]:
                out.append(f"{i['bank']}: {name} have not been read yet.")
            elif now - p["ok"] > 36 * 3600:
                out.append(f"{i['bank']}: {name} were last read {round((now - p['ok']) / 86400)} days ago.")
    for a in accounts(shelf).values():
        if a["gone"]:
            out.append(f"{called(a['bank'], a['name'])} is no longer shared by the bank. Its last balance is still counted.")
    if env != "production":
        out.insert(0, "This is Plaid’s practice data, not your money.")
    return out


def overview(shelf, env: str, today: Optional[date] = None) -> Dict[str, Any]:
    """All that doesn't depend on the chosen day."""
    today = today or date.today()
    moves = sorted_moves(shelf)
    again = repeating(moves, today)
    subs = [r for r in again if not r["bill"]]
    debts = {d["account"]: json.loads(d["body"]) for d in shelf.all("SELECT * FROM debts")}
    whole = lambda v: None if v is None else round(v * 100)  # noqa: E731
    debts = {k: {"due": b.get("next_payment_due_date"), "least": whole(b.get("next_monthly_payment") or b.get("minimum_payment_amount")), "statement": whole(b.get("last_statement_balance")), "overdue": bool(b.get("is_overdue"))} for k, b in debts.items()}
    held = accounts(shelf)
    return {"env": env, "today": today.isoformat(), "first": min((t["day"] for t in moves), default=""), "worth": worth(shelf), "by_day": worth_by_day(shelf), "months": months(moves, today),
            "accounts": [{k: a[k] for k in ("id", "name", "bank", "mask", "type", "subtype", "current", "available", "most", "currency", "at", "live", "gone")} | {"called": called(a["bank"], a["name"]), "debt": debts.get(i)} for i, a in held.items()],
            "unclear": sum(deposit(t) for t in moves), "bills": bills(shelf, again, today), "subscriptions": subs, "subscriptions_monthly": sum(r["monthly"] for r in subs), "missing": missing(shelf, env), "reach": reach(shelf), "choices": [{"id": k, "name": v} for k, v in CHOICES.items()]}


def fix(shelf, move: str, category: str, always: bool) -> bool:
    """The owner's word on a category. For one charge, or for everything from that place from now on and before."""
    t = shelf.one("SELECT * FROM moves WHERE id=?", move)
    if not t or category not in {*CHOICES, ""}:
        return False
    key, own = f"merchant:{merchant_key(t['merchant'] or t['name'])}", f"move:{move}"
    with shelf.open() as db:
        if always:
            db.execute("DELETE FROM fixes WHERE key=?", (own,))
        db.execute("DELETE FROM fixes WHERE key=?", (key if always else own,))
        if category:
            db.execute("INSERT INTO fixes VALUES (?,?,?)", (key if always else own, category, time.time()))
    return True


def dollars(c: int) -> str:
    return f"{'−' if c < 0 else ''}${abs(c) // 100:,}.{abs(c) % 100:02d}"


# ---------------------------------------------------------------- the few sentences Gemma may write

def facts(r: Dict[str, Any]) -> List[str]:
    """The report as finished sentences. The model gets these and nothing else."""
    out = [f"Money in: {dollars(r['money_in'])}.", f"Spent after refunds: {dollars(r['net_spent'])}."]
    if r["before"]:
        d = r["net_spent"] - r["before"]["net_spent"]
        out.append(f"That is {dollars(abs(d))} {'more' if d > 0 else 'less'} than in the same time before." if d else "That is the same as in the same time before.")
    out += [f"{c['name']}: {dollars(c['amount'])}." for c in r["categories"][:4]]
    if r["merchants"]:
        out.append(f"Most went to {r['merchants'][0]['name']}: {dollars(r['merchants'][0]['amount'])}.")
    if r["fees"]:
        out.append(f"Fees and interest: {dollars(r['fees'])}.")
    if r["pending"]:
        out.append(f"Of the spending, {dollars(r['pending'])} is still pending.")
    out += [f"Unusual: {u['name']}, {dollars(u['amount'])}. {u['why']}" for u in r["unusual"][:2]]
    return out


def only_known(said: str, given: List[str]) -> bool:
    """True when each number in the model's text stands in the facts too. A text with any other number is thrown away."""
    find = lambda s: {x.rstrip(".,").replace(",", "") for x in re.findall(r"\d[\d,]*(?:\.\d+)?", s)}  # noqa: E731
    known = find(" ".join(given))
    known |= {k[:-3] for k in known if k.endswith(".00")}
    words = r"\b(two|three|four|five|six|seven|eight|nine|ten|twenty|thirty|forty|fifty|hundred|thousand|million|half|twice|double|triple|percent)\b|%"
    return find(said) <= known and not (re.search(words, said, re.I) and not re.search(words, " ".join(given), re.I))
