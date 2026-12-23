"""Subscriptions and bills, worked out here from the bank's own list of charges. No service is asked and no model has a part in it.

Three charges at even intervals are "confirmed", two are "likely", one from a service that is known to be a subscription is "possible".
The owner can confirm, rename or dismiss each; that is remembered by a charge in the row, so it holds when the price changes."""
import calendar
import re
import time
from collections import defaultdict
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

D = date.fromisoformat
# name, days from one to the next, how far a gap may be off, times a month
PERIODS = {"week": (7, 1, 52 / 12), "two weeks": (14, 2, 26 / 12), "month": (30.4, 5, 1), "three months": (91.3, 9, 1 / 3), "year": (365.25, 15, 1 / 12)}
STEP = 1.35  # a price may rise this much from one charge to the next and still be the same subscription
LATE = {"week": 4, "two weeks": 6, "month": 10, "three months": 15, "year": 25}  # days after which a charge that hasn't come means it stopped

# What the bank writes, the name to show, and whether that place also sells other things (then only an even price counts).
KNOWN = [(re.compile(p, re.I), n, shop) for p, n, shop in (
    (r"\bnetflix", "Netflix", 0), (r"\bspotify", "Spotify", 0), (r"\bhulu\b", "Hulu", 0), (r"disney ?(\+|plus)", "Disney+", 0), (r"\b(hbo|max\.com|hbomax)\b", "HBO Max", 0), (r"paramount ?(\+|plus)", "Paramount+", 0), (r"peacock", "Peacock", 0),
    (r"youtube ?(premium|music|tv|prem)", "YouTube", 0), (r"crunchyroll", "Crunchyroll", 0), (r"sirius ?xm", "SiriusXM", 0), (r"\bpandora (media|plus|premium)", "Pandora", 0), (r"\baudible", "Audible", 0), (r"kindle (unltd|unlimited)", "Kindle Unlimited", 0),
    (r"(amazon|amzn) ?prime|prime video", "Amazon Prime", 0), (r"apple\.com/bill|apple (music|tv|one|arcade)|icloud|itunes", "Apple", 1), (r"google (one|storage|workspace|gsuite)|gsuite", "Google", 0),
    (r"openai|chatgpt", "ChatGPT", 0), (r"anthropic|claude\.ai|claude (pro|max|sub)", "Claude", 0), (r"\bx\.ai\b|\bxai\b|\bgrok\b|\bx (premium|corp)", "X and Grok", 0), (r"perplexity", "Perplexity", 0), (r"midjourney", "Midjourney", 0), (r"\bcursor\b", "Cursor", 0),
    (r"\bgithub", "GitHub", 0), (r"vercel", "Vercel", 0), (r"\bnotion\b", "Notion", 0), (r"dropbox", "Dropbox", 0), (r"\bcanva\b", "Canva", 0), (r"\bfigma\b", "Figma", 0), (r"adobe", "Adobe", 0), (r"microsoft ?\*? ?(365|office|ultimate|store|subscr)|office 365", "Microsoft", 1), (r"zoom\.(us|com)", "Zoom", 0), (r"grammarly", "Grammarly", 0),
    (r"shopify", "Shopify", 0), (r"squarespace", "Squarespace", 0), (r"\bwix\b", "Wix", 0), (r"godaddy", "GoDaddy", 1), (r"namecheap", "Namecheap", 1), (r"cloudflare", "Cloudflare", 0), (r"zoho", "Zoho", 0), (r"mailchimp", "Mailchimp", 0), (r"metricool", "Metricool", 0),
    (r"game ?pass|xbox (live|game)", "Xbox Game Pass", 0), (r"playstation ?(plus|network)|\bps ?plus", "PlayStation", 1), (r"nintendo", "Nintendo", 1), (r"discord", "Discord", 1), (r"twitch", "Twitch", 1), (r"patreon", "Patreon", 0), (r"substack", "Substack", 0),
    (r"nord ?vpn", "NordVPN", 0), (r"express ?vpn", "ExpressVPN", 0), (r"1password", "1Password", 0), (r"lastpass", "LastPass", 0), (r"planet fit", "Planet Fitness", 0), (r"\bla fitness", "LA Fitness", 0), (r"crunch (fit|gym)", "Crunch Fitness", 0), (r"\bpeloton", "Peloton", 0), (r"\bstrava", "Strava", 0), (r"duolingo", "Duolingo", 0),
    (r"new york times|nytimes", "The New York Times", 0), (r"wall st(reet)? journal|\bwsj\b", "The Wall Street Journal", 0), (r"hello ?fresh", "HelloFresh", 0), (r"walmart ?(\+|plus)", "Walmart+", 0), (r"dash ?pass", "DashPass", 0), (r"uber ?one", "Uber One", 0), (r"instacart\+", "Instacart+", 0), (r"tradingview", "TradingView", 0))]
BILL = [(re.compile(p, re.I), n) for p, n in (
    (r"\b(t-?mobile|verizon|at ?& ?t|at&t|mint mobile|cricket wireless|visible|boost mobile|us mobile|google fi|metro by)\b", "Phone"), (r"\b(geico|progressive|state farm|allstate|usaa|liberty mutual|root ins|insurance|insur)\b", "Insurance"),
    (r"\b(xfinity|comcast|spectrum|centurylink|frontier comm|starlink|internet)\b", "Internet"), (r"\b(rent|apartments?|property m\w+|leasing|landlord)\b", "Rent"), (r"\b(electric|energy|power (co|company)|utilit\w+|water (dept|util\w*)|sewer|duke energy|gas (co|company))\b", "Utilities"),
    (r"\b(loan|lending|navient|nelnet|mohela|sallie mae|financ(e|ial) svc)\b", "Loan"))]
BILL_DETAIL = (("TELEPHONE", "Phone"), ("INTERNET_AND_CABLE", "Internet"), ("RENT_AND_UTILITIES_RENT", "Rent"), ("INSURANCE", "Insurance"), ("RENT_AND_UTILITIES", "Utilities"), ("LOAN_PAYMENTS", "Loan"))
# Never a subscription, unless it is one of the known services: groceries, restaurants, gas, parking, tolls, fees and taxes.
NEVER = re.compile(r"^(FOOD_AND_DRINK|TRANSPORTATION|BANK_FEES|GOVERNMENT|TRANSFER|INCOME|LOAN_PAYMENTS_CREDIT_CARD|MEDICAL_PHARMAC|GENERAL_MERCHANDISE_(SUPERSTORES|CONVENIENCE|DISCOUNT))")
NOISE = re.compile(r"^(?:(?:sq|tst|py|pp|sp|paypal|pos|ach|debit|recurring|purchase|card|checkcard|web|ppd|des|payment|withdrawal|external|visa|mc)\b[\s*:.-]*)+", re.I)


def clean(merchant: str, name: str) -> str:
    """The name to show: no payment words in front, no numbers, cities or web endings behind."""
    said = f"{merchant or ''} {name or ''}"
    known = next((n for p, n, _ in KNOWN if p.search(said)), "")
    if known:
        return known
    if merchant:
        return merchant.strip()
    s = NOISE.sub("", " ".join((name or "").split()))
    s = re.split(r"\s{2,}|\s[#*]|\s\d{3,}|\s+x{2,}\d*|\s\d{1,2}/\d{1,2}", s, flags=re.I)[0]
    s = re.sub(r"\.(com|net|org|io)\b.*$", "", re.sub(r"[*#_]+", " ", s), flags=re.I).strip(" -.,")
    return (s.title() if s.isupper() or s.islower() else s)[:40] or "Unnamed"


def bill_kind(t: Dict[str, Any]) -> str:
    """Rent, phone, insurance, loans and utilities are bills. The owner's own category counts before the bank's."""
    said = f"{t.get('merchant') or ''} {t.get('name') or ''}"
    if t["category"] not in ("RENT_AND_UTILITIES", "LOAN_PAYMENTS") and t.get("fixed"):
        return ""
    return next((n for w, n in BILL_DETAIL if w in (t.get("detail") or "")), "") or (next((n for p, n in BILL if p.search(said)), "") if not any(p.search(said) for p, _, _ in KNOWN) else "") or ("Utilities" if t["category"] == "RENT_AND_UTILITIES" else "Loan" if t["category"] == "LOAN_PAYMENTS" else "")


def later(day: date, every: str) -> date:
    if every in ("week", "two weeks"):
        return day + timedelta(days=PERIODS[every][0])
    y, m = divmod(day.year * 12 + day.month - 1 + {"month": 1, "three months": 3, "year": 12}[every], 12)
    return date(y, m + 1, min(day.day, calendar.monthrange(y, m + 1)[1]))


def _fits(a: Dict[str, Any], b: Dict[str, Any], every: str, bill: bool, exact: bool) -> bool:
    long, give, _ = PERIODS[every]
    if abs((D(b["day"]) - D(a["day"])).days - long) > give:
        return False
    x, y = a["amount"], b["amount"]
    return x == y if exact else True if bill else max(x, y) <= min(x, y) * STEP


def _rows(charges: List[Dict[str, Any]], bill: bool, shop: bool) -> List[Dict[str, Any]]:
    """Rows of charges at even intervals, the longest first; a charge is in one row only. Where somebody also buys other things, two charges alone must be to the cent."""
    left, out = sorted(charges, key=lambda t: (t["day"], t["id"])), []
    while len(left) > 1:
        best: List[Dict[str, Any]] = []
        way = ""
        for every in PERIODS:
            for i, first in enumerate(left):
                for exact in (True, False):
                    row = [first]
                    for t in left[i + 1:]:
                        if _fits(row[-1], t, every, bill, exact):
                            row.append(t)
                    enough = 2 if exact or not (shop or every in ("week", "two weeks")) else 3
                    if len(row) >= enough and len(row) > len(best):
                        best, way = row, every
        if not best:
            break
        out.append({"every": way, "row": best})
        ids = {t["id"] for t in best}
        left = [t for t in left if t["id"] not in ids]
    return out


def find(moves: List[Dict[str, Any]], today: date, words: Optional[Dict[str, Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """Everything that comes back. `moves` as `sums.sorted_moves` gives them; `words` is what the owner said, by a charge in the row."""
    words, by = words or {}, defaultdict(list)
    for t in moves:
        if t["amount"] <= 0 or t["currency"] not in ("USD", "") or t.get("pending") or t["kind"] not in ("spend", "loan"):
            continue
        t = {**t, "called": clean(t["merchant"], t["name"]), "bill": bill_kind(t), "known": next(((n, s) for p, n, s in KNOWN if p.search(f"{t['merchant'] or ''} {t['name'] or ''}")), None)}
        if t["known"] or t["bill"] or not NEVER.match(t["detail"] or t["main"] or "") and t["category"] not in ("FOOD_AND_DRINK", "TRANSPORTATION", "BANK_FEES", "GOVERNMENT_AND_NON_PROFIT"):
            by[t["called"].lower()].append(t)
    out = []
    for charges in by.values():
        bill, known = next((t["bill"] for t in charges if t["bill"]), ""), next((t["known"] for t in charges if t["known"]), None)
        rows = _rows(charges, bool(bill), not bill and len(charges) > 3 and (not known or bool(known[1])))
        if not rows and known:  # never seen twice, but it is a subscription by its nature
            rows = [{"every": "", "row": [max(charges, key=lambda t: t["day"])]}]
        for r in rows:
            row, every = r["row"], r["every"]
            told = next((words[t["id"]] for t in reversed(row) if t["id"] in words), {})
            if told.get("word") == "dismissed":
                state = "dismissed"
            else:
                state = "confirmed" if len(row) > 2 or told.get("word") == "confirmed" else "likely" if len(row) == 2 else "possible"
            every = every or told.get("every") or ""
            last, due = row[-1], later(D(row[-1]["day"]), every) if every else None
            before = next((t["amount"] for t in reversed(row[:-1]) if t["amount"] != last["amount"]), None)
            out.append({"id": last["id"], "name": told.get("name") or last["called"], "found": last["called"], "every": every, "amount": last["amount"], "last": last["day"], "next": due.isoformat() if due else "", "times": len(row), "state": state, "yours": told.get("word") == "confirmed",
                        "bill": bill, "monthly": round(last["amount"] * PERIODS[every][2]) if every else 0, "before": before, "rose": max(0, last["amount"] - before) if before and not bill else 0, "category": last["category"], "ended": bool(due and (today - due).days > LATE[every]) or not every and (today - D(last["day"])).days > 45})
    return sorted(out, key=lambda r: (r["ended"], r["next"] or "9", r["name"]))


def words(shelf) -> Dict[str, Dict[str, Any]]:
    return {r["move"]: r for r in shelf.all("SELECT * FROM subs")}


def tell(shelf, move: str, word: str = "", name: Optional[str] = None, every: str = "") -> bool:
    """The owner's word on one row: confirmed, dismissed, or "" to take it back. A name stays with it until it is emptied."""
    if word not in ("", "confirmed", "dismissed") or every and every not in PERIODS or not shelf.one("SELECT id FROM moves WHERE id=?", move):
        return False
    old = shelf.one("SELECT * FROM subs WHERE move=?", move) or {"name": "", "every": ""}
    with shelf.open() as db:
        db.execute("INSERT OR REPLACE INTO subs VALUES (?,?,?,?,?)", (move, word, old["name"] if name is None else " ".join(name.split())[:60], every or old["every"], time.time()))
    return True
