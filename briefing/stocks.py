"""Stocks: what is held (from the broker, through Plaid) against prices (from Finnhub and Tiingo).

Out go ticker symbols and fixed or price dates, never shares, amounts or the day something was bought. Facts and trends only:
nothing here says what a price will do or what to buy."""
import json
import math
import re
import threading
import time
import urllib.error
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Callable, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from .bank import retired
from .net import Reader
from .vault import Shelf

NEW_YORK = ZoneInfo("America/New_York")
INDEX = "SPY"  # a fund that follows the S&P 500: the index itself is not in the free data
FIRST = "1990-01-01"  # asked for every symbol alike, so the date says nothing about the owner
SYMBOL = re.compile(r"[A-Z]{1,5}(?:[.-][A-Z]{1,2})?")
RANGES = {"1w": 7, "1m": 31, "3m": 92, "1y": 366, "all": 0}
LIMITS = {"finnhub": ((60, 45),), "tiingo": ((3600, 40), (86_400, 800))}  # (seconds, calls): below what the free plans allow
ALERTS = {"move": 5, "highs": True, "earnings": 7, "weight": 25}
SCHEMA = """
CREATE TABLE IF NOT EXISTS notes (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS prices (symbol TEXT, day TEXT, close REAL, split REAL, dividend REAL, PRIMARY KEY (symbol, day));
CREATE TABLE IF NOT EXISTS quotes (symbol TEXT PRIMARY KEY, price REAL, before REAL, at REAL, got REAL);
CREATE TABLE IF NOT EXISTS news (symbol TEXT, url TEXT, title TEXT, source TEXT, at REAL, PRIMARY KEY (symbol, url));
CREATE TABLE IF NOT EXISTS earnings (symbol TEXT PRIMARY KEY, day TEXT, hour TEXT);
CREATE TABLE IF NOT EXISTS watch (symbol TEXT PRIMARY KEY, added REAL);
CREATE TABLE IF NOT EXISTS done (symbol TEXT, part TEXT, at REAL, error TEXT, PRIMARY KEY (symbol, part));
CREATE TABLE IF NOT EXISTS alerts (id TEXT PRIMARY KEY, symbol TEXT, kind TEXT, day TEXT, text TEXT, at REAL);
"""


class Pause(Exception):
    """The free plan is used up for now, or the service asks for a rest."""


def ny(at: Optional[float] = None) -> datetime:
    return datetime.fromtimestamp(at if at is not None else time.time(), NEW_YORK)


def trading(at: Optional[float] = None) -> bool:
    """Regular hours. Holidays are not known here; on one, the price simply keeps its older time."""
    t = ny(at)
    return t.weekday() < 5 and (9, 30) <= (t.hour, t.minute) < (16, 0)


def last_close(at: Optional[float] = None) -> date:
    """The last weekday whose closing prices should be published by now."""
    t = ny(at)
    d = t.date() if (t.hour, t.minute) >= (18, 0) else t.date() - timedelta(days=1)
    while d.weekday() > 4:
        d -= timedelta(days=1)
    return d


def cents(v: float) -> int:
    return int((Decimal(str(v)) * 100).to_integral_value())


class Prices:
    """Fetches and keeps prices, headlines and earnings days."""

    def __init__(self, vault, keys, ask: Optional[Callable] = None):
        self.keys, self.shelf, self.given = keys, Shelf(vault, "stocks", SCHEMA), ask
        self.calls: Dict[str, List[float]] = {k: [t for t in self.shelf.note(f"calls:{k}") or []] for k in LIMITS}
        self.rest: Dict[str, float] = {}
        self.lock = threading.RLock()
        self.readers = {"finnhub": Reader(["finnhub.io"]), "tiingo": Reader(["api.tiingo.com"])}

    def ask(self, who: str, path: str, **params) -> Any:
        now = time.time()
        with self.lock:
            calls = self.calls[who] = [t for t in self.calls[who] if t > now - 86_400]
            if self.rest.get(who, 0) > now or any(sum(t > now - span for t in calls) >= most for span, most in LIMITS[who]):
                raise Pause(who)
            calls.append(now)
            if who == "tiingo":  # its limits outlast a restart
                self.shelf.note("calls:tiingo", calls)
        try:
            if self.given:
                return self.given(who, path, params)
            if who == "finnhub":
                return self.readers[who].with_key(f"https://finnhub.io/api/v1{path}", "X-Finnhub-Token", self.keys.get("finnhub"), params)
            return self.readers[who].with_key(f"https://api.tiingo.com{path}", "Authorization", f"Token {self.keys.get('tiingo')}", params)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                self.rest[who] = now + (90 if who == "finnhub" else 3600)
                raise Pause(who)
            raise

    def part(self, symbol: str, part: str, error: str = "") -> None:
        with self.shelf.open() as db:
            db.execute("INSERT OR REPLACE INTO done VALUES (?,?,?,?)", (symbol, part, time.time(), error))

    def when(self, symbol: str, part: str) -> Tuple[float, str]:
        r = self.shelf.one("SELECT at, error FROM done WHERE symbol=? AND part=?", symbol, part)
        return (r["at"], r["error"]) if r else (0, "")

    def _one(self, who: str, symbol: str, part: str, get: Callable[[], None]) -> None:
        try:
            get()
            self.part(symbol, part)
        except urllib.error.HTTPError as e:
            self.part(symbol, part, {401: "key", 403: "plan", 404: "unknown"}.get(e.code, "down"))
            if e.code == 401:
                self.rest[who] = time.time() + 600
        except (OSError, ValueError, KeyError, TypeError):
            self.part(symbol, part, "down")

    def quote(self, symbol: str) -> None:
        def get():
            q = self.ask("finnhub", "/quote", symbol=symbol.replace("-", "."))
            if not q.get("c") or not q.get("t"):
                raise ValueError("no price")
            with self.shelf.open() as db:
                db.execute("INSERT OR REPLACE INTO quotes VALUES (?,?,?,?,?)", (symbol, float(q["c"]), float(q.get("pc") or 0) or None, float(q["t"]), time.time()))
        self._one("finnhub", symbol, "quote", get)

    def daily(self, symbol: str) -> None:
        def get():
            last = self.shelf.one("SELECT MAX(day) d FROM prices WHERE symbol=?", symbol)["d"]
            rows = self.ask("tiingo", f"/tiingo/daily/{symbol.replace('.', '-').lower()}/prices", startDate=last or FIRST)
            with self.shelf.open() as db:
                db.executemany("INSERT OR REPLACE INTO prices VALUES (?,?,?,?,?)", [(symbol, r["date"][:10], float(r["close"]), float(r.get("splitFactor") or 1), float(r.get("divCash") or 0)) for r in rows])
        self._one("tiingo", symbol, "daily", get)

    def headlines(self, symbol: str) -> None:
        def get():
            t = ny().date()
            rows = self.ask("finnhub", "/company-news", symbol=symbol.replace("-", "."), **{"from": (t - timedelta(days=6)).isoformat(), "to": t.isoformat()})
            with self.shelf.open() as db:
                db.execute("DELETE FROM news WHERE symbol=?", (symbol,))
                for r in sorted(rows, key=lambda r: -r["datetime"])[:25]:
                    if str(r.get("url", "")).startswith("https://") and r.get("headline"):
                        db.execute("INSERT OR IGNORE INTO news VALUES (?,?,?,?,?)", (symbol, r["url"], " ".join(r["headline"].split())[:300], r.get("source") or "unnamed", float(r["datetime"])))
        self._one("finnhub", symbol, "news", get)

    def dates(self, symbol: str) -> None:
        def get():
            t = ny().date()
            a = self.ask("finnhub", "/calendar/earnings", symbol=symbol.replace("-", "."), **{"from": t.isoformat(), "to": (t + timedelta(days=60)).isoformat()})
            rows = sorted((r for r in a.get("earningsCalendar") or [] if r.get("date", "") >= t.isoformat()), key=lambda r: r["date"])
            with self.shelf.open() as db:
                db.execute("DELETE FROM earnings WHERE symbol=?", (symbol,))
                if rows:
                    db.execute("INSERT INTO earnings VALUES (?,?,?)", (symbol, rows[0]["date"], rows[0].get("hour") or ""))
        self._one("finnhub", symbol, "earnings", get)

    def refresh(self, symbols: List[str], watched: bool, at: Optional[float] = None) -> None:
        """Whatever is due, the most useful first, until a free plan is used up; the rest comes in a later round."""
        now = at or time.time()
        funds = [s for s in dict.fromkeys([INDEX, *symbols])]
        try:
            if self.keys.has("finnhub"):
                closed = datetime.combine(last_close(now), datetime.min.time(), NEW_YORK).replace(hour=16).timestamp()
                for s in funds:
                    got, _ = self.when(s, "quote")
                    if now - got > (300 if watched else 3600) if trading(now) else got < closed + 300 and now - got > 900:
                        self.quote(s)
                for part, every, go in (("news", 7200 if watched else 21_600, self.headlines), ("earnings", 86_400, self.dates)):
                    for s in symbols:
                        if now - self.when(s, part)[0] > every:
                            go(s)
        except Pause:
            pass
        try:
            if self.keys.has("tiingo"):
                due = last_close(now).isoformat()
                for s in funds:
                    got, wrong = self.when(s, "daily")
                    have = self.shelf.one("SELECT MAX(day) d FROM prices WHERE symbol=?", s)["d"] or ""
                    if have < due and now - got > (86_400 if wrong == "unknown" else 7200 if have else 1800):
                        self.daily(s)
        except Pause:
            pass

    # ---------------------------------------------------------------- what is kept

    def series(self, symbol: str) -> List[Tuple[str, float]]:
        """Closing prices, with splits taken out, and the live price as the last one."""
        rows = self.shelf.all("SELECT day, close, split FROM prices WHERE symbol=? ORDER BY day", symbol)
        out, k = [], 1.0
        for r in reversed(rows):
            out.append((r["day"], r["close"] / k))
            k *= r["split"] or 1
        out.reverse()
        q = self.shelf.one("SELECT * FROM quotes WHERE symbol=?", symbol)
        if q and out:
            day = ny(q["at"]).date().isoformat()
            odd = q["before"] and abs(q["before"] / out[-1][1] - 1) > 0.3  # a split this morning: wait for tonight's prices, which say so
            if day > out[-1][0] and not odd:
                out.append((day, q["price"]))
        return out

    def splits(self, symbol: str) -> List[Tuple[str, float]]:
        return [(r["day"], r["split"]) for r in self.shelf.all("SELECT day, split FROM prices WHERE symbol=? AND split<>1 ORDER BY day", symbol)]


def grown(symbol_splits: List[Tuple[str, float]], day: str) -> Decimal:
    """What one share of that day has become since."""
    k = Decimal(1)
    for d, f in symbol_splits:
        if d > day:
            k *= Decimal(str(f))
    return k


# ---------------------------------------------------------------- figures

def average(xs: List[float], n: int) -> List[Optional[float]]:
    out, total = [], 0.0
    for i, x in enumerate(xs):
        total += x - (xs[i - n] if i >= n else 0)
        out.append(total / n if i >= n - 1 else None)
    return out


def swing(xs: List[float]) -> Optional[float]:
    """Volatility: how far daily moves spread, as a yearly percentage."""
    r = [math.log(b / a) for a, b in zip(xs, xs[1:]) if a > 0 and b > 0]
    if len(r) < 20:
        return None
    m = sum(r) / len(r)
    return math.sqrt(sum((x - m) ** 2 for x in r) / (len(r) - 1)) * math.sqrt(252) * 100


def fall(xs: List[float]) -> Tuple[float, float]:
    """The deepest fall from a high, and how far below its high it is now, both in percent."""
    top, worst = 0.0, 0.0
    for x in xs:
        top = max(top, x)
        worst = min(worst, x / top - 1)
    return worst * 100, (xs[-1] / top - 1) * 100 if xs else 0.0


def since(rows: List[Tuple[str, float]], days: int, end: Optional[str] = None) -> List[int]:
    """Which rows fall in a range. It starts at the last close on or before its first day, so that a month's change is a whole month's."""
    if not rows or not days:
        return list(range(len(rows)))
    first = (date.fromisoformat(end or rows[-1][0]) - timedelta(days=days)).isoformat()
    start = max((i for i, r in enumerate(rows) if r[0] <= first), default=0)
    return list(range(start, len(rows)))


def thin(idx: List[int], most: int = 520) -> List[int]:
    step = math.ceil(len(idx) / most) or 1
    return idx if step <= 1 else sorted({*idx[::step], idx[-1]})


def trend(p: Prices, symbol: str, span: str) -> Dict[str, Any]:
    rows = p.series(symbol)
    if len(rows) < 2:
        return {"symbol": symbol, "span": span, "days": [], "missing": "No daily prices yet." if p.keys.has("tiingo") else "Enter a Tiingo key in Settings for the history."}
    xs = [x for _, x in rows]
    a50, a200, idx = average(xs, 50), average(xs, 200), since(rows, RANGES[span])
    year = [xs[i] for i in since(rows, 365)]
    cut, spy = thin(idx), dict(p.series(INDEX))
    worst, now = fall([xs[i] for i in idx])
    base = next((i for i in idx if rows[i][0] in spy), None)
    index = None if base is None or symbol == INDEX else [round(spy[rows[i][0]] / spy[rows[base][0]] * xs[base], 4) if i >= base and rows[i][0] in spy else None for i in cut]
    both = [i for i in idx if rows[i][0] in spy]
    return {"symbol": symbol, "span": span, "days": [rows[i][0] for i in cut], "price": [round(xs[i], 4) for i in cut], "a50": [a50[i] and round(a50[i], 4) for i in cut], "a200": [a200[i] and round(a200[i], 4) for i in cut], "index": index,
            "change": (xs[idx[-1]] / xs[idx[0]] - 1) * 100, "index_change": (spy[rows[both[-1]][0]] / spy[rows[both[0]][0]] - 1) * 100 if len(both) > 1 else None, "from": rows[idx[0]][0], "full": not RANGES[span] or rows[0][0] <= (date.fromisoformat(rows[-1][0]) - timedelta(days=RANGES[span])).isoformat(),
            "high": max(year), "low": min(year), "year": len(year) > 240, "swing": swing(year), "deepest": worst, "below": now, "last50": a50[-1], "last200": a200[-1]}


KINDS = {"cryptocurrency": "crypto", "derivative": "options", "cash": "cash", "equity": "stock", "etf": "fund", "mutual fund": "fund", "fixed income": "bond"}


def parts(money: Shelf) -> Dict[str, Dict[str, Any]]:
    """Regular investing, and retirement accounts apart from it: other rules and another time."""
    out: Dict[str, Dict[str, Any]] = {"regular": {"name": "Regular investing", "accounts": set()}, "retirement": {"name": "Retirement", "accounts": set()}}
    kinds = set()
    for a in money.all("SELECT id, type, subtype FROM accounts"):
        if a["type"] in ("investment", "brokerage"):
            out["retirement" if retired(a) else "regular"]["accounts"].add(a["id"])
            kinds |= {a["subtype"]} if retired(a) else set()
    out["retirement"]["name"] = "Roth IRA" if kinds == {"roth"} else "Retirement"
    return {k: v for k, v in out.items() if v["accounts"]}


def _of(rows: List[Dict[str, Any]], who: Optional[set]) -> List[Dict[str, Any]]:
    return rows if who is None else [r for r in rows if r["account"] in who]


def holdings(money: Shelf, p: Prices, who: Optional[set] = None) -> Dict[str, Any]:
    """Every line the broker shares. A live price is used where there is one; otherwise the broker's own, with its day."""
    mine = {a["id"]: a for a in money.all("SELECT a.*, i.bank FROM accounts a JOIN items i ON i.id=a.item")}
    rows, notes, by, unvalued = [], [], defaultdict(int), set()
    for h in _of(money.all("SELECT h.*, q.symbol, q.name, q.type, q.currency, q.cash, q.contract FROM held h JOIN papers q ON q.id=h.paper"), who):
        kind, symbol, shares = KINDS.get(h["type"], h["type"]), h["symbol"], Decimal(h["shares"]) if h["shares"] else None
        if h["value"] is not None and h["currency"] in ("USD", ""):
            by[h["account"]] += h["value"]
        elif h["value"] is None:
            unvalued.add(h["account"])
        if shares == 0:  # sold; an unknown number is listed, not hidden
            continue
        a, live = mine.get(h["account"], {}), None
        if kind in ("stock", "fund") and SYMBOL.fullmatch(symbol or "") and h["currency"] in ("USD", ""):
            live = p.shelf.one("SELECT * FROM quotes WHERE symbol=?", symbol)
        price = live["price"] if live else float(h["price"]) if h["price"] else None
        value = int((shares * Decimal(str(live["price"])) * 100).to_integral_value()) if live and shares is not None else h["value"]
        cost = None if kind == "cash" else h["cost"]
        today = int((shares * (Decimal(str(live["price"])) - Decimal(str(live["before"]))) * 100).to_integral_value()) if live and live["before"] and shares is not None else None
        rows.append({"symbol": symbol, "name": h["name"], "kind": kind, "account": f"{a.get('bank', '')} {a.get('name', '')}".strip(), "shares": None if shares is None else str(shares), "cost": cost, "average": float(Decimal(cost) / 100 / shares) if cost is not None and shares and shares > 0 else None,
                     "price": price, "price_at": live["at"] if live else None, "price_day": None if live else h["price_day"], "live": bool(live), "value": value, "today": today, "today_percent": (live["price"] / live["before"] - 1) * 100 if live and live["before"] else None,
                     "gain": value - cost if value is not None and cost is not None else None, "gain_percent": (value - cost) / cost * 100 if value is not None and cost else None, "currency": h["currency"]})
        if shares is None:
            notes.append(f"{h['name']}: the broker gave no number of shares.")
        if value is None:
            notes.append(f"{h['name']}: no value was given, so it is not in the total.")
        if cost is None and kind != "cash":
            notes.append(f"{h['name']}: the broker gave no cost, so its gain isn’t known.")
    valued = [r["value"] for r in rows if r["currency"] in ("USD", "") and r["value"] is not None]
    total = sum(valued) if valued or not rows else None
    for r in rows:
        r["share"] = r["value"] / total * 100 if total and r["value"] is not None and r["currency"] in ("USD", "") else None
    checks = []
    for i, a in mine.items():
        if a["type"] not in ("investment", "brokerage") or a["gone"] or who is not None and i not in who:
            continue
        said, sum_ = a["current"], by.get(i, None if i in unvalued else 0)
        name, gap = f"{a['bank']} {a['name']}", None if None in (said, sum_) else said - sum_
        fits = gap is not None and abs(gap) <= max(100, abs(said) // 200)
        checks.append({"account": name, "broker": said, "holdings": sum_, "gap": gap, "fits": fits, "at": a["at"]})
        if gap is None:
            notes.append(f"{name}: " + ("the broker gave no total to check against." if said is None else "the broker gave no values, so there is nothing to check its total against."))
        elif not fits:
            cash = a["available"] is not None and abs(gap - a["available"]) <= max(100, abs(said) // 200)
            notes.append(f"{name}: the holdings I was given don’t add up to the broker’s total. " + ("The difference matches the cash in the account." if cash else "Crypto, options or cash may not be shared."))
        kinds = {r["kind"] for r in rows if r["account"] == name}
        absent = [n for n in ("crypto", "options") if n not in kinds]
        if absent and (a["current"] != 0 or kinds) and not (a["subtype"] == "crypto exchange" and "crypto" in kinds):
            notes.append(f"{name}: no {' or '.join(absent)} came through. If you have any, look in the broker’s own app.")
    known = [r for r in rows if r["gain"] is not None]
    today = [r for r in rows if r["today"] is not None]
    was = sum(r["value"] - r["today"] for r in today)
    return {"rows": sorted(rows, key=lambda r: -(r["value"] or 0)), "total": total, "cost": sum(r["cost"] for r in known) if known else None, "gain": sum(r["gain"] for r in known) if known else None, "gain_unknown": sum(r["gain"] is None and r["kind"] != "cash" for r in rows), "today": sum(r["today"] for r in today) if today else None, "today_percent": sum(r["today"] for r in today) / was * 100 if was else None,
            "today_known": len(today), "checks": checks, "notes": list(dict.fromkeys(notes))}


def trades(money: Shelf, p: Prices, who: Optional[set] = None) -> List[Dict[str, Any]]:
    return _of(money.all("SELECT t.*, q.symbol, q.type AS paper_type, q.name AS paper_name FROM trades t LEFT JOIN papers q ON q.id=t.paper ORDER BY t.day, t.id"), who)


SHIFTS = ("buy", "sell", "transfer", "cancel")


def _moves(t: Dict[str, Any], splits) -> Decimal:
    """Shares that came (+) or went (-), counted as today's shares. A split changes the count but not the holding, and is already in the factor."""
    if t["type"] not in SHIFTS or t["subtype"] == "split" or not t["shares"]:
        return Decimal(0)
    n = Decimal(t["shares"])
    n = abs(n) if t["type"] == "buy" else -abs(n) if t["type"] == "sell" else n
    return n * grown(splits, t["day"])


def realized(money: Shelf, p: Prices, who: Optional[set] = None) -> Dict[str, Any]:
    """Gains on what was sold, oldest shares first. Shares bought before the history starts have no known cost, and that is said instead of guessed."""
    now: Dict[str, Decimal] = defaultdict(Decimal)
    for h in money.all("SELECT account, paper, shares FROM held"):
        now[(h["account"], h["paper"])] += Decimal(h["shares"] or "0")
    by: Dict[Any, List[Dict[str, Any]]] = defaultdict(list)
    for t in trades(money, p, who):
        if t["paper"]:
            by[(t["account"], t["paper"])].append(t)
    sold = []
    for key, ts in by.items():
        splits = p.splits(ts[0]["symbol"] or "")
        ts.sort(key=lambda t: (t["day"], _moves(t, splits) < 0))  # the broker gives no time: what was bought that day can be sold that day
        moves = [_moves(t, splits) for t in ts]
        before = now.get(key, Decimal(0)) - sum(moves)
        lots: List[List[Any]] = [[before, None]] if before > Decimal("0.0001") else []
        whole = before > Decimal("-0.0001")  # fewer now than the trades explain: some are missing
        for t, n in zip(ts, moves):
            if n > 0:
                lots.append([n, Decimal(t["amount"]) / n if t["type"] == "buy" else None])
            elif n < 0:
                left, cost, known = -n, Decimal(0), whole
                while left > Decimal("0.0001") and lots:
                    take = min(left, lots[0][0])
                    known = known and lots[0][1] is not None
                    cost += take * (lots[0][1] or 0)
                    lots[0][0] -= take
                    left -= take
                    if lots[0][0] <= Decimal("0.0001"):
                        lots.pop(0)
                known = known and left <= Decimal("0.0001")
                if t["type"] == "sell":
                    got = -t["amount"]
                    sold.append({"day": t["day"], "symbol": t["symbol"], "name": t["paper_name"], "shares": str(-n), "got": got, "cost": int(cost.to_integral_value()) if known else None, "gain": got - int(cost.to_integral_value()) if known else None})
    known = [s for s in sold if s["gain"] is not None]
    return {"sold": sorted(sold, key=lambda s: s["day"], reverse=True), "gain": sum(s["gain"] for s in known) if known or not sold else None, "unknown": len(sold) - len(known)}


def dividends(money: Shelf, who: Optional[set] = None) -> Dict[str, Any]:
    rows = _of(money.all("SELECT t.account, t.day, t.amount, t.name, t.currency, q.symbol FROM trades t LEFT JOIN papers q ON q.id=t.paper WHERE t.subtype IN ('dividend','qualified dividend','non-qualified dividend') ORDER BY t.day DESC"), who)
    rows = [{**r, "amount": -r["amount"]} for r in rows if r["currency"] in ("USD", "", None)]
    year = (date.today() - timedelta(days=365)).isoformat()
    return {"rows": rows, "total": sum(r["amount"] for r in rows), "year": sum(r["amount"] for r in rows if r["day"] > year)}


def performance(money: Shelf, p: Prices, span: str, who: Optional[set] = None) -> Dict[str, Any]:
    """How the shares themselves did. Each day compares yesterday's shares at yesterday's and today's price, so money put in or taken out is never a gain."""
    now: Dict[str, Decimal] = defaultdict(Decimal)
    left_out, changes = set(), defaultdict(list)
    for h in _of(money.all("SELECT h.account, h.shares, h.value, q.symbol, q.type, q.name FROM held h JOIN papers q ON q.id=h.paper"), who):
        if KINDS.get(h["type"]) in ("stock", "fund") and SYMBOL.fullmatch(h["symbol"] or ""):
            now[h["symbol"]] += Decimal(h["shares"] or "0")
        elif KINDS.get(h["type"]) != "cash":
            left_out.add(h["name"])
    all_, splits = trades(money, p, who), {}
    for t in all_:
        s = t["symbol"] or ""
        if KINDS.get(t["paper_type"]) in ("stock", "fund") and SYMBOL.fullmatch(s):
            splits.setdefault(s, p.splits(s))
            n = _moves(t, splits[s])
            if n:
                changes[t["day"]].append((s, n))
                now.setdefault(s, Decimal(0))
    rows = {}
    for s in now:
        rows[s] = dict(p.series(s))
        if not rows[s]:
            left_out.add(s)
    rows = {s: r for s, r in rows.items() if r}
    begin = min([t["day"] for t in all_], default="")
    days = sorted({d for r in rows.values() for d in r if begin and d >= begin})
    empty = {"span": span, "days": [], "left_out": sorted(left_out)}
    if len(days) < 2:
        return {**empty, "missing": "There are no trades or daily prices yet to work this out from."}
    count, at = {s: now[s] for s in rows}, {}
    pending = sorted((d for d in changes), reverse=True)
    broken = ""
    for d in reversed(days):  # from today's holdings back in time
        while pending and pending[0] > d:
            for s, n in changes[pending.pop(0)]:
                if s in count:
                    count[s] -= n
        if any(n < Decimal("-0.001") for n in count.values()):
            broken = d  # the trades don't explain the holdings before this day
            break
        at[d] = {s: float(n) for s, n in count.items() if n > 0}
    days = [d for d in days if d in at]
    last: Dict[str, float] = {}
    line, value, level = [], [], 1.0
    for i, d in enumerate(days):
        today = {s: rows[s].get(d, last.get(s)) for s in rows}
        if i:
            held = at[days[i - 1]]
            old = sum(n * last[s] for s, n in held.items() if last.get(s) and today.get(s))
            new = sum(n * today[s] for s, n in held.items() if last.get(s) and today.get(s))
            level *= new / old if old else 1
        line.append((d, level))
        value.append(cents(sum(n * today[s] for s, n in at[d].items())) if all(today.get(s) for s in at[d]) else None)  # one price missing: the sum would be too low
        last = {s: v for s, v in today.items() if v}
    idx, spy = since(line, RANGES[span]), dict(p.series(INDEX))
    if len(idx) < 2:
        return {**empty, "missing": "Not enough days yet."}
    xs, cut = [x for _, x in line], thin(idx)
    base = next((i for i in idx if days[i] in spy), None)
    both = [i for i in idx if days[i] in spy]
    worst, below = fall([xs[i] for i in idx])
    return {"span": span, "days": [days[i] for i in cut], "line": [round((xs[i] / xs[idx[0]] - 1) * 100, 3) for i in cut], "index": None if base is None else [round((spy[days[i]] / spy[days[base]] - 1) * 100, 3) if i >= base and days[i] in spy else None for i in cut], "value": [value[i] for i in cut],
            "change": (xs[idx[-1]] / xs[idx[0]] - 1) * 100, "index_change": (spy[days[both[-1]]] / spy[days[both[0]]] - 1) * 100 if len(both) > 1 else None, "swing": swing([xs[i] for i in since(line, 365)]), "deepest": worst, "below": below, "from": days[idx[0]], "left_out": sorted(left_out), "broken": broken}


def symbols(money: Shelf, p: Prices) -> List[str]:
    """What is held, then what is watched, then what was sold in the last two years (for the history)."""
    held = [r["symbol"] for r in money.all("SELECT q.symbol, SUM(h.value) v FROM held h JOIN papers q ON q.id=h.paper WHERE q.type IN ('equity','etf') GROUP BY q.symbol ORDER BY v DESC")]
    old = [r["symbol"] for r in money.all("SELECT DISTINCT q.symbol FROM trades t JOIN papers q ON q.id=t.paper WHERE q.type IN ('equity','etf')")]
    watch = [r["symbol"] for r in p.shelf.all("SELECT symbol FROM watch ORDER BY added")]
    return [s for s in dict.fromkeys([*held, *watch, *old]) if SYMBOL.fullmatch(s or "")][:150]


def alerts(money: Shelf, p: Prices, rules: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Facts that crossed a line the owner drew. Each is told once a day."""
    own = holdings(money, p)
    today, out = ny().date().isoformat(), []
    watch = [r["symbol"] for r in p.shelf.all("SELECT symbol FROM watch")]
    for s in dict.fromkeys([*(r["symbol"] for r in own["rows"] if r["live"]), *watch]):
        q = p.shelf.one("SELECT * FROM quotes WHERE symbol=?", s)
        if q and ny(q["at"]).date().isoformat() == today:
            if q["before"] and rules["move"]:
                m = (q["price"] / q["before"] - 1) * 100
                if abs(m) >= rules["move"]:
                    out.append((s, "move", f"{s} is {'up' if m > 0 else 'down'} {abs(m):.1f}% today."))
            if rules["highs"]:
                rows = [x for x in p.series(s) if x[0] < today]
                year = [rows[i][1] for i in since(rows, 365)]
                if len(year) > 240 and q["price"] > max(year):
                    out.append((s, "high", f"{s} is above its highest close of the last 52 weeks."))
                elif len(year) > 240 and q["price"] < min(year):
                    out.append((s, "low", f"{s} is below its lowest close of the last 52 weeks."))
        e = p.shelf.one("SELECT * FROM earnings WHERE symbol=?", s)
        if e and rules["earnings"] and today <= e["day"] <= (date.fromisoformat(today) + timedelta(days=rules["earnings"])).isoformat():
            out.append((s, "earnings", f"{s} reports earnings on {date.fromisoformat(e['day']):%A, %B} {date.fromisoformat(e['day']).day}{ {'bmo': ', before the market opens', 'amc': ', after it closes'}.get(e['hour'], '')}."))
    split = parts(money)
    for id_, part in split.items():  # each is weighed on its own
        weigh: Dict[str, float] = defaultdict(float)
        for r in holdings(money, p, part["accounts"])["rows"]:
            if r["kind"] != "cash" and r["share"]:
                weigh[r["symbol"] or r["name"]] += r["share"]
        for s, w in weigh.items():
            if rules["weight"] and w > rules["weight"]:
                out.append((s, "weight" if id_ == "regular" else "weight later", f"{s} is {w:.0f}% of your {'portfolio' if len(split) == 1 else part['name'] if id_ == 'retirement' else 'regular investing'}."))
    with p.shelf.open() as db:
        db.execute("DELETE FROM alerts WHERE day<?", ((date.fromisoformat(today) - timedelta(days=30)).isoformat(),))
        for s, kind, text in out:
            db.execute("INSERT INTO alerts VALUES (?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET text=excluded.text", (f"{s}:{kind}:{today}", s, kind, today, text, time.time()))
    return [{"symbol": s, "kind": k, "text": t} for s, k, t in out]


def missing(p: Prices, names: List[str]) -> List[str]:
    out = []
    for key, what in (("finnhub", "Live prices, headlines and earnings days need a free Finnhub key (Settings)."), ("tiingo", "Charts and averages need a free Tiingo key (Settings).")):
        if not p.keys.has(key):
            out.append(what)
    said = {"key": "the key was refused; enter it again", "plan": "not in the free data", "unknown": "not found there", "down": "no answer"}
    for part, name, key in (("quote", "live price", "finnhub"), ("daily", "daily prices", "tiingo"), ("news", "headlines", "finnhub"), ("earnings", "earnings days", "finnhub")):
        if not p.keys.has(key):
            continue
        by, waiting = defaultdict(list), []
        for s in names:
            at, wrong = p.when(s, part)
            if wrong:
                by[wrong].append(s)
            elif not at:
                waiting.append(s)
        for wrong, ss in by.items():
            out.append(f"{name.capitalize()}: {said[wrong]}{' for ' + ', '.join(ss[:12]) if len(ss) < len(names) else ''}.")
        if waiting:
            out.append(f"{name.capitalize()} still to come for {', '.join(waiting[:12])}{' and others' if len(waiting) > 12 else ''}: the free plan only allows so many an hour.")
    return out


def overview(money: Shelf, p: Prices, rules: Dict[str, Any], part: str = "regular") -> Dict[str, Any]:
    split = parts(money)
    part = part if part in split else next(iter(split), "")
    who = split[part]["accounts"] if part else None
    own = holdings(money, p, who)
    held = [r["symbol"] for r in own["rows"] if r["kind"] in ("stock", "fund") and SYMBOL.fullmatch(r["symbol"] or "")]
    watch = []
    for w in p.shelf.all("SELECT symbol FROM watch ORDER BY added"):
        q = p.shelf.one("SELECT * FROM quotes WHERE symbol=?", w["symbol"]) or {}
        watch.append({"symbol": w["symbol"], "price": q.get("price"), "at": q.get("at"), "today_percent": (q["price"] / q["before"] - 1) * 100 if q.get("before") else None})
    names = list(dict.fromkeys([*held, *(w["symbol"] for w in watch)]))
    marks = ",".join("?" * len(names))
    news = p.shelf.all(f"SELECT url, MIN(title) title, MIN(source) source, MAX(at) at, GROUP_CONCAT(DISTINCT symbol) symbols FROM news WHERE symbol IN ({marks}) GROUP BY url ORDER BY at DESC LIMIT 40", *names) if names else []
    past = trades(money, p, who)
    return {**own, "part": part, "parts": [{"id": k, "name": v["name"]} for k, v in split.items()], "watch": watch, "alerts": alerts(money, p, rules), "rules": rules, "news": news, "earnings": p.shelf.all(f"SELECT * FROM earnings WHERE symbol IN ({marks}) ORDER BY day", *names) if names else [], "open": trading(),
            "realized": realized(money, p, who), "dividends": dividends(money, who), "trades": [{"id": t["id"], "day": t["day"], "symbol": t["symbol"] or "", "name": t["name"], "type": t["type"], "subtype": t["subtype"], "shares": t["shares"], "price": t["price"], "amount": -t["amount"], "fees": t["fees"]} for t in reversed(past)][:1500],
            "trades_from": min((t["day"] for t in past), default=""), "missing": missing(p, names)}
