"""What Merlin says about the day, put together by code from what is known, in Merlin’s manner (manner.py). No model writes it, so nothing in it is made up. Amounts are only in what is asked for."""
import re
import time
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from . import manner, stocks, sums

DAY = 86_400
MOST = 540  # letters, with a digit counting for three: the slowest voice reads them in 38 seconds, and the promise is 45
UP = r"(?<![\w-])(ris(e|es|ing)|rose|jump(s|ed|ing)?|surg(e|es|ed|ing)|soar(s|ed|ing)?|gain(s|ed|ing)?|climb(s|ed|ing)?|rall(y|ies|ied)|higher|up (?=\d)|upgrade[sd]?|record high|pop(s|ped))(?![\w-])"
DOWN = r"(?<![\w-])(fall(s|ing)?|fell|drop(s|ped|ping)?|sink(s|ing)?|sank|slump(s|ed|ing)?|slid(e|es|ing)?|tumbl(e|es|ed|ing)|plung(e|es|ed|ing)|lower|down (?=\d)|downgrade[sd]?|decline[sd]?)(?![\w-])"


def number(n: int) -> str:
    return {0: "no", 1: "one", 2: "two", 3: "three", 4: "four", 5: "five"}.get(n, str(n))


def count(n: int, one: str, many: str) -> str:
    return f"{number(n)} {one if n == 1 else many}"


def plain_name(name: str) -> str:
    """A company as people call it."""
    name = re.split(r"\s[-–]\s", name)[-1]  # a fund comes with the house it belongs to in front
    name = re.sub(r",? (Inc|Corp|Corporation|Company|Co|Ltd|PLC|N\.?V|Class [A-Z]|Common Stock)\b.*$", "", name, flags=re.I).strip()
    return re.sub(r"(?<=\w\w) (?:Index Fund|Fund|ETF)\b.*$", "", name) or name


def clock(t: datetime) -> str:
    return "noon" if (t.hour, t.minute) == (12, 0) else f"{t.hour % 12 or 12}{f':{t.minute:02d}' if t.minute else ''} {'AM' if t.hour < 12 else 'PM'}"


def named(day: date, today: date, on: str = "") -> str:
    n = (day - today).days
    return "today" if n == 0 else "tomorrow" if n == 1 else "yesterday" if n == -1 else f"{on}{day:%A}" if 0 < n < 7 else f"{on}{day:%B} {day.day}"


def whole(text: str) -> str:
    text = text.strip().rstrip(".")
    return text + ("" if text[-1:] in "?!" else ".")


def quote(outlet: str, title: str, lead: str = "") -> str:
    """A headline word for word, with who printed it."""
    verb = "asks" if title.strip().endswith("?") else "reports"
    return f"{lead}{', ' if lead else ''}{outlet} {verb}: {whole(title)}"


def _sky(x: Dict[str, Any], when: str) -> str:
    short = re.sub(r"\b(slight )?chance (?!of)", lambda m: f"a {m[1] or ''}chance of ", x["short"].lower())
    falls = re.search(r"rain|shower|storm|snow|sleet|drizzle|hail|flurr|ice", short)
    said = f"Expect {short} {when}" if falls or not re.search(r"(sunny|clear|cloudy|overcast|windy|breezy|hot|cold)$", short) else f"It’ll be {short} {when}"
    rain = f", and {'an' if str(x['rain'])[0] == '8' or x['rain'] in (11, 18) else 'a'} {x['rain']} percent chance of rain" if (x["rain"] or 0) >= 20 and (not falls or "chance" in short) else ""
    return f"{said}, with a {'high' if x['day'] else 'low'} of {x['degrees']}{' Celsius' if x['unit'] == 'C' else ''}{rain}."


def _red(store) -> str:
    red = [w["title"].split(" issued")[0] for w in store.items("warnings") if w["extra"]["severity"] in ("Severe", "Extreme")]
    return f" Do mind this, though: {whole(red[0])}" if red else ""


def weather(store, now: float) -> str:
    sky = [w for w in sorted(store.items("weather"), key=lambda w: w["at"]) if (w["extra"]["until"] or now + 1) > now]
    if not sky:
        return ""
    x, low = sky[0]["extra"], sky[0]["extra"]["name"].lower()
    return _sky(x, low if low.split()[0] in ("this", "today", "tonight", "overnight", "rest") else f"on {x['name']}") + _red(store)


def weather_on(store, day: date, zone, now: float, when: str) -> str:
    """The forecast for another day: its daytime, and how cold the night gets."""
    on = [w for w in sorted(store.items("weather"), key=lambda w: w["at"]) if datetime.fromtimestamp(w["at"], zone).date() == day]
    main = next((w for w in on if w["extra"]["day"]), on[0] if on else None)
    if not main:
        return ""
    night, x = next((w["extra"] for w in on if not w["extra"]["day"] and w is not main), None), main["extra"]
    low = night["degrees"] if night else x.get("low")
    return _sky(x, when) + (f" It drops to {low} at night." if low is not None and x["day"] else "")


def event(store, zone, now: float) -> str:
    soon = sorted((e for e in store.items("calendar") if e["extra"]["until"] > now), key=lambda e: (e["at"], e["extra"]["whole"]))
    today = datetime.fromtimestamp(now, zone).date()
    timed = [e for e in soon if not e["extra"]["whole"] and e["at"] > now - 900]
    allday = [e for e in soon if e["extra"]["whole"] and datetime.fromtimestamp(e["at"], zone).date() <= today]
    out = f"Today is marked for {whole(allday[0]['title'])} " if allday else ""
    if timed and timed[0]["at"] < now + 7 * DAY:
        t = datetime.fromtimestamp(timed[0]["at"], zone)
        out += f"Your next appointment is {named(t.date(), today, 'on ')} at {clock(t)}: {whole(timed[0]['title'])}"
    return out.strip() or "Your calendar is clear for the next seven days."


def waiting(store, today: date, who: str = "merlin") -> str:
    rows, n = [e for e in store.items("merlin", most=500) if e["extra"].get("rating") == "needs_you"], 0
    n = len(rows)
    key = "nothing_needs" if not n else "one_need" if n == 1 else "needs"
    return manner.steady(today, who, key, first=whole(rows[0]["title"]) if n else "", n=number(n), N=number(n).capitalize())


def money(shelf, env: str, today: date, who: str = "merlin", plain: bool = False) -> str:
    """One headline, the most pressing. No amounts, and no bank's name for the whole room to hear."""
    m = sums.overview(shelf, env)
    if not m["accounts"]:
        return ""
    say = ""
    if any(c.get("state") == "repair" for c in shelf.all("SELECT state FROM items")):
        say = "a bank wants you to sign in again"
    elif late := [b for b in m["bills"] if b["overdue"]]:
        say = f"{count(len(late), 'bill looks', 'bills look')} overdue, and that’s usually quick to sort out"
    elif odd := sums.report(shelf, "day", today - timedelta(days=1))["unusual"]:
        say = f"{count(len(odd), 'charge', 'charges')} yesterday looked unusual"
    elif due := [b for b in m["bills"] if b["day"] and date.fromisoformat(b["day"]) <= today + timedelta(days=3)]:
        say = f"{count(len(due), 'bill is', 'bills are')} due{', the first' if len(due) > 1 else ''} {named(date.fromisoformat(due[0]['day']), today, 'on ')}"
    else:
        r = sums.report(shelf, "week", today)
        if r["before"] and r["before"]["net_spent"] > 0 and r["net_spent"] >= 0:
            p = round((r["net_spent"] / r["before"]["net_spent"] - 1) * 100)
            say = "you’ve spent about as much this week as by this day last week" if abs(p) < 10 else f"you’ve spent {'more' if p > 0 else 'less'} this week than by this day last week"
    say = say or "there’s nothing out of the ordinary"
    if plain:
        return say[0].upper() + say[1:] + "."
    return ("In the practice accounts, " if env == "sandbox" else manner.steady(today, who, "money_lead")) + say + "."


def mover(shelf, prices, now: float) -> Optional[Dict[str, Any]]:
    rows = [r for r in stocks.holdings(shelf, prices)["rows"] if r["live"] and r["today_percent"] is not None and r["price_at"] > now - 5 * DAY]
    return max(rows, key=lambda r: abs(r["today_percent"]), default=None)


def about(prices, r: Dict[str, Any], since: float, days: float = 7) -> List[Dict[str, Any]]:
    """Recent headlines that name this company, the newest first."""
    first = re.sub(r"[^\w ]", " ", r["name"]).split()
    names = [n for n in (r["symbol"], first[0] if first and len(first[0]) > 3 and first[0].lower() not in GENERAL else " ".join(first[:2])) if n]
    rows = prices.shelf.all("SELECT * FROM news WHERE symbol=? AND at>? ORDER BY at DESC", r["symbol"], since - days * DAY)
    return [n for n in rows if any(re.search(rf"\b{re.escape(x)}\b", n["title"], re.I if x != r["symbol"] else 0) for x in names)]


def why(prices, r: Dict[str, Any], now: float) -> Optional[Dict[str, Any]]:
    """A headline that is about this company and says the same direction. Without one, no reason is given."""
    way, other = (UP, DOWN) if r["today_percent"] > 0 else (DOWN, UP)
    return next((n for n in about(prices, r, r["price_at"] or now, 1.5) if re.search(way, n["title"], re.I) and not re.search(other, n["title"], re.I)), None)


GENERAL = {"american", "united", "general", "first", "national", "global", "international", "ishares", "vanguard", "spdr", "invesco", "advanced", "applied", "the"}


def stock(shelf, prices, now: float, who: str = "merlin", fresh: bool = False) -> str:
    r = mover(shelf, prices, now)
    if not r:
        return ""
    day, today = stocks.ny(r["price_at"]).date(), stocks.ny(now).date()
    when = "so far today" if day == today and stocks.trading(now) else named(day, today) if (today - day).days <= 1 else f"on {day:%A}"
    p, say = abs(r["today_percent"]), manner.say if fresh else lambda *a, **k: manner.steady(today, *a, **k)
    out = say(who, "mover", name=plain_name(r["name"]), dir="up" if r["today_percent"] > 0 else "down", p=manner.percent(p), when=when) if p >= 0.05 else "Your stocks hardly moved."
    n = why(prices, r, now) if p >= 1 else None
    return out + (f" {quote(n['source'], n['title'])}" if n else "")


def headlines(store) -> List[Dict[str, Any]]:
    """The one from nearby and the one on the owner's topics that the briefing reads out."""
    return [i for s in ("near_news", "topics") for i in sorted((i for i in store.items(s) if (i["at"] or 0) > time.time() - DAY), key=lambda i: i["extra"].get("rank", 99))[:1]]


def news(store, today: date, who: str = "merlin") -> List[str]:
    return [quote(i["extra"]["from"], i["title"], manner.steady(today, who, "near_lead" if i["source"] == "near_news" else "topics_lead")) for i in headlines(store)]


def down(cfg, store, private) -> str:
    """What could not be read, by name."""
    from .catalog import BY_NAME
    state = store.state()
    names = {"weather": "the weather service", "calendar": "your calendar", "near_news": "the local news", "topics": "the news on your topics", "merlin": "the hub"}
    out = [n for s, n in names.items() if BY_NAME[s].ready(cfg) and state.get(s, {}).get("fails", 0) > 0]
    if private.keys.has("finnhub") and private.prices.shelf.one("SELECT 1 FROM done WHERE part='quote' AND error IN ('down','key') LIMIT 1"):
        out.append("the stock prices")
    if private.bank.shelf.one("SELECT 1 FROM parts WHERE fails>0 LIMIT 1"):
        out.append("one of your banks")
    return f"I couldn’t reach {', '.join(out[:-1]) + ' or ' + out[-1] if len(out) > 1 else out[0]}." if out else ""


def length(parts: List[str]) -> int:
    return sum(len(p) + 1 + 2 * sum(c.isdigit() for c in p) for p in parts)


def daily(cfg: Dict[str, Any], store, private, now: Optional[float] = None) -> Dict[str, Any]:
    """Merlin's briefing, under 45 seconds. A part that fails is named and the rest goes on."""
    now, me = now or time.time(), ("merlin",)
    zone = ZoneInfo(cfg["zone"]) if cfg.get("zone") else datetime.now().astimezone().tzinfo
    t, shelf, parts, broken = datetime.fromtimestamp(now, zone), private.bank.shelf, {}, []
    for name, make in (("weather", lambda: weather(store, now)), ("calendar", lambda: event(store, zone, now) if cfg.get("calendar") and cfg["calendar"]() and store.state().get("calendar", {}).get("ok") else ""), ("needs", lambda: waiting(store, t.date(), *me) if store.state().get("merlin", {}).get("ok") else ""),
                       ("money", lambda: money(shelf, private.bank.env, t.date(), *me)), ("stock", lambda: stock(shelf, private.prices, now, *me)), ("news", lambda: news(store, t.date(), *me)), ("down", lambda: down(cfg, store, private))):
        try:
            parts[name] = make()
        except Exception as e:  # one part never costs the others
            print(f"[briefing] spoken {name}: {type(e).__name__}", flush=True)
            broken.append(name)
    part = "morning" if 4 <= t.hour < 12 else "afternoon" if 12 <= t.hour < 18 else "evening"
    hello = manner.steady(t.date(), *me, "hello", part=part, Part=part.capitalize(), day=f"{t:%A}, {t:%B} {t.day}")
    lines = [("hello", hello)] + [(k, parts[k]) for k in ("weather", "calendar", "needs", "money", "stock") if parts.get(k)]
    end = ([("down", parts["down"])] if parts.get("down") else []) + ([("broken", f"I couldn’t put together the part on {' and '.join({'needs': 'what needs you', 'stock': 'your stocks'}.get(b, b) for b in broken)}.")] if broken else [])
    for n in parts.get("news") or []:
        if length([x for _, x in lines + end] + [n]) <= MOST:
            lines.append(("news", n))
    lines += end
    while length([x for _, x in lines]) > MOST and (long := max((i for i in range(1, len(lines)) if lines[i][0] not in ("down", "broken")), key=lambda i: len(lines[i][1]), default=None)) is not None:
        k, x = lines[long]
        shorter = re.split(r"(?<=[.!?]) (?=[A-Z])", x)
        lines[long] = (k, " ".join(shorter[:-1]) if len(shorter) > 1 else " ".join(x.split()[:14])[:110].rstrip(",;:") + ", and so on.")
        if len(lines[long][1]) >= len(x):
            break
    said = " ".join(x for _, x in lines)
    if manner.once(said) != said:  # "Sir" once, in the greeting
        lines = lines[:1] + [(k, re.sub(manner.SIR, "", x) if k in ("needs", "money", "stock", "down", "broken") else x) for k, x in lines[1:]]
    told = [{"kind": "article", "id": i["url"], "url": i["url"], "title": i["title"], "from": i["extra"].get("from", ""), "site": i["extra"].get("site", ""), "at": i["at"], "source": i["source"], "rank": 0} for i in headlines(store) if any(whole(i["title"]) in x for k, x in lines if k == "news")]
    return {"about": told, "day": t.date().isoformat(), "lines": [{"part": k, "text": x} for k, x in lines], "text": " ".join(x for _, x in lines)}


def amounts(private, now: Optional[float] = None) -> str:
    """The figures, for when the button is pressed."""
    shelf, today = private.bank.shelf, date.today()
    m = sums.overview(shelf, private.bank.env)
    if not m["accounts"]:
        return "No account is connected yet."
    usd = lambda c: "nothing" if c == 0 else f"{'minus ' if c < 0 else ''}{abs(c) // 100:,} dollars" + (f" and {abs(c) % 100} cents" if abs(c) % 100 and abs(c) < 100_000 else "")  # noqa: E731
    y = sums.report(shelf, "day", today - timedelta(days=1))
    out = ["These are the practice accounts." if private.bank.env == "sandbox" else "", f"Your net worth is {usd(m['worth']['net'])}.", f"Yesterday {usd(y['money_in'])} came in and you spent {usd(y['net_spent'])}."]
    due = [b for b in m["bills"] if b["day"] and date.fromisoformat(b["day"]) <= today + timedelta(days=7) and b["amount"]]
    out += [f"{b['name']} is due {named(date.fromisoformat(b['day']), today)}: {usd(b['amount'])}." for b in due[:3]]
    for id_, part in stocks.parts(shelf).items():
        h, what = stocks.holdings(shelf, private.prices, part["accounts"]), "holdings" if id_ == "regular" else f"{part['name']} holdings"
        if h["rows"]:
            out.append(f"The value of your {what} is not available." if h["total"] is None else f"Your {what} are worth {usd(h['total'])}" + (f", {'up' if h['today'] >= 0 else 'down'} {usd(abs(h['today']))} on the last trading day." if h["today"] is not None else "."))
    return " ".join(x for x in out if x)
