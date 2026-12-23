"""The morning brief and the answers. Code decides what goes in and does every sum; the model only shortens and words it."""
import json
import re
import time
from datetime import datetime
from zoneinfo import ZoneInfo
from typing import Any, Dict, List, Optional

from . import brain as brains
from . import manner
from .catalog import BY_NAME
from .sources import day_of
from .sources.trips import metres, reachable

DIGEST = ("news", "rules", "grants", "xtech")  # what the model reads once and gives one sentence each
BATCH = 24
DAY = 86400


def digest(cfg: Dict[str, Any], store, brain, most: int = 48) -> int:
    """Lets the model read what is new, many items per call. Each item is read once, ever."""
    done = 0
    while brain and done < most:
        new = store.unread(DIGEST, BATCH)
        if not new:
            break
        listed = "\n".join(f"{n}. [{BY_NAME[i['source']].title}] {i['title']}: {i['text'][:280]}" for n, i in enumerate(new, 1))
        system = (f"You sort items for a reader who cares about: {cfg['interests']}. Reply with JSON only: {{\"items\": [{{\"n\": 1, \"keep\": true, \"line\": \"...\"}}]}}, one per note.\n"
                  "keep: true only if it matters to this reader. line: one plain sentence of at most 24 words with the main fact, only from the note.")
        reply = brain.ask(system, brains.notes(listed), most=2600, as_json=True)
        said: Dict[int, Dict[str, Any]] = {}
        try:
            for r in json.loads(re.search(r"\{.*\}", reply, re.S).group())["items"]:
                if isinstance(r, dict) and isinstance(r.get("n"), int):
                    said[r["n"]] = r
        except (AttributeError, KeyError, TypeError, ValueError):
            pass  # unreadable: the titles stand
        for n, i in enumerate(new, 1):
            line = clean(str(said.get(n, {}).get("line", "")))
            store.summarized(i["source"], i["id"], line if 12 <= len(line) <= 260 else "", said.get(n, {}).get("keep"))
        done += len(new)
    return done


def clean(text: str) -> str:
    """Model text as plain text: no addresses, markup or control characters, so nothing in it can be clicked or loaded."""
    t = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    t = re.sub(r"(?i)\b(?:https?|ftp|file|javascript|data):\S+|\bwww\.\S+", "", t)
    t = re.sub(r"[<>`*#|]|[\x00-\x09\x0b-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069]", "", t)
    return re.sub(r"[ \t]+", " ", t).strip()


def ago(at: Optional[float], now: float) -> str:
    h = (now - (at or now)) / 3600
    return "just now" if h < 1 else f"{h:.0f} h ago" if h < 36 else f"{h / 24:.0f} days ago"


def line(text: str, url: str = "", tone: str = "", entry: str = "", note: str = "") -> Dict[str, str]:
    return {k: v for k, v in {"text": text, "url": url, "tone": tone, "entry": entry, "note": note}.items() if v}


def compose(cfg: Dict[str, Any], store, now: Optional[float] = None) -> Dict[str, Any]:
    now = now or time.time()
    today = datetime.fromtimestamp(now)
    out: List[Dict[str, Any]] = []
    add = lambda title, lines: lines and out.append({"title": title, "lines": lines})  # noqa: E731

    sky = [w for w in sorted(store.items("weather"), key=lambda w: w["at"]) if (w["extra"]["until"] or now + 1) > now]
    lines = [line(w["title"], tone="red") for w in store.items("warnings")]
    for w in sky[:2]:
        x = w["extra"]
        lines.append(line(f"{x['name']}: {x['degrees']}°{x['unit']}, {x['short'].lower()}" + (f", {x['rain']}% chance of rain" if x["rain"] else "") + f", wind {x['wind']}."))
    add("Weather", lines)

    zone = ZoneInfo(cfg["zone"]) if cfg.get("zone") else None
    clock = lambda e: "all day" if e["extra"]["whole"] else f"{datetime.fromtimestamp(e['at'], zone):%H:%M}"  # noqa: E731
    dates = [e for e in sorted(store.items("calendar"), key=lambda e: e["at"]) if e["extra"]["until"] > now and e["at"] < now + 2 * DAY]
    add("Your calendar", [line(f"{e['title']}, {'today' if datetime.fromtimestamp(max(e['at'], now), zone).date() == datetime.fromtimestamp(now, zone).date() else format(datetime.fromtimestamp(e['at'], zone), '%A')}, {clock(e)}" + (f", {e['extra']['where']}" if e["extra"]["where"] else "") + ".") for e in dates[:6]])

    entries = store.items("merlin", most=500)
    waiting = [e for e in entries if e["extra"].get("rating") == "needs_you"]
    lines = [line(e["title"] + (f": {e['extra']['asks']}" if e["extra"].get("asks") else ""), entry=e["id"], note=f"{e['extra']['agent'].title()}, {ago(e['at'], now)}", tone="red" if e["extra"]["status"] in ("DISCREPANCY_FOUND", "MISMATCH_DETECTED") else "") for e in waiting[:5]]
    if len(waiting) > 5:
        lines.append(line(f"{len(waiting) - 5} more on the board."))
    add("Needs you", lines)

    soon = sorted((d for d in store.items("deadlines") if d["at"] and d["at"] > now - DAY), key=lambda d: d["at"])
    closing = sorted((g for g in store.items("grants") if g["keep"] and g["extra"].get("closes") and now < g["extra"]["closes"] < now + 21 * DAY), key=lambda g: g["extra"]["closes"])
    left = lambda at: (datetime.fromtimestamp(at).date() - today.date()).days  # noqa: E731
    say = lambda n: "today" if n <= 0 else "tomorrow" if n == 1 else f"in {n} days"  # noqa: E731
    add("Deadlines", [line(f"{d['title']}, {say(left(d['at']))}.", d["url"], "red" if left(d["at"]) < 4 else "amber" if left(d["at"]) < 14 else "") for d in soon if left(d["at"]) <= 45][:6] + [line(f"{g['title']} closes {say(left(g['extra']['closes']))}.", g["url"]) for g in closing[:3]])

    fresh = [e for e in entries if e["extra"].get("rating") == "result" and e["at"] and e["at"] > now - DAY]
    add("New results", [line(e["title"], entry=e["id"], note=f"{e['extra']['agent'].title()}, {ago(e['at'], now)}") for e in fresh[:4]])

    limits = store.items("airspace")
    recent = [t for t in limits if (t["at"] or t["first"]) > now - 3 * DAY]
    if limits:
        standing = f"{len(limits) - len(recent)} older flight restriction{'s' * (len(limits) - len(recent) != 1)} in {cfg['state'].upper()} still listed. " if len(limits) > len(recent) else ""
        add("Airspace", [line("New: " + t["title"].split(": ", 1)[-1].rstrip(".") + ".", t["url"], note=t["text"].split(". ")[0]) for t in recent[:4]] + [line(f"{standing}Information only: check the FAA before you fly.", limits[0]["url"])])

    picked = [i for s in ("news", "rules", "xtech") for i in store.items(s, most=60) if (i["at"] or i["first"]) > now - (2 if s == "news" else 10) * DAY and i["keep"] != 0]
    picked.sort(key=lambda i: (i["keep"] is None, -(i["at"] or i["first"])))
    add("News for you", [line(i["line"] or i["title"], i["url"], note=i["extra"].get("from") or BY_NAME[i["source"]].title) for i in picked[:6]])

    ranked = lambda s: sorted((i for i in store.items(s) if (i["at"] or 0) > now - DAY), key=lambda i: i["extra"].get("rank", 99))  # noqa: E731
    add("News near you", [line(i["title"], i["url"], note=f"{i['extra']['from']}, {ago(i['at'], now)}") for i in ranked("near_news")[:4]])
    add("Your topics", [line(i["title"], i["url"], note=f"{i['extra']['from']}, {ago(i['at'], now)}") for i in ranked("topics")[:4]])

    days = [e for e in sorted(store.items("events"), key=lambda e: e["at"]) if e["at"] < now + 2 * DAY and e["extra"]["kind"] not in cfg["events_skip"]]
    add("Near you", [line(f"{e['title']}, {'today' if day_of(e['at']) == day_of(now) else datetime.fromtimestamp(e['at']).strftime('%A')} at {datetime.fromtimestamp(e['at']).strftime('%H:%M')}" + (f", {e['extra']['where']}" if e["extra"]["where"] else "") + ".", e["url"]) for e in days[:4]])

    base = cfg.get("base") or cfg["home"]
    if base and metres(*base, *(cfg["home"] or base)) < 40_000 and today.weekday() >= 4 and not any((w["extra"]["rain"] or 0) >= 50 for w in sky[:3] if w["extra"]["day"]):
        places = reachable(cfg, store.items("trails", most=900), store.items("buses"))
        if places:
            week = today.isocalendar()[1]
            add("Out of the house", [line(f"{p['name']}, a {p['kind']}: {p['how']}.") for p in dict((places[(week * 2 + k) % len(places)]["name"], places[(week * 2 + k) % len(places)]) for k in range(2)).values()])

    health = store.items("pc")
    bad = [h for h in health if h["extra"]["bad"]]
    add("This computer", [line(f"{h['title']}: {h['text']}.", tone="red") for h in bad] or ([line("Everything answers. " + ", ".join(f"{h['title'].lower()} {h['text']}" for h in health if h["title"].startswith(("Memory", "Disk"))) + ".")] if health else []))

    state = store.state()
    silent = [s.title for s in BY_NAME.values() if s.ready(cfg) and state.get(s.name, {}).get("fails", 0) > 2]
    return {"day": day_of(now), "sections": out, "silent": silent, "worded": any(i["line"] for i in picked)}


def morning(cfg: Dict[str, Any], store, brain) -> Dict[str, Any]:
    why = ""
    try:
        digest(cfg, store, brain)
    except brains.Unavailable as e:
        why = str(e)  # the brief comes all the same, with the titles as they are
    body = {**compose(cfg, store), "without_model": why}
    store.save_brief(body["day"], body)
    return body


ALWAYS = {"weather": r"\b(weather|rain|temperature|warm|cold|wind|forecast|umbrella|outside)\b", "events": r"\b(events?|happening|going on|tonight|weekend|campus)\b", "airspace": r"\b(airspace|tfr|restrictions?|fly|flying)\b",
          "deadlines": r"\b(deadlines?|due|internships?)\b", "pc": r"\b(computer|pc|memory|disk|backups?|running)\b", "grants": r"\b(grants?|sbir|funding)\b", "rules": r"\b(faa|rules?|regulations?|part 1\d\d)\b", "news": r"\b(news|headlines?)\b"}
WAITING = r"\b(needs? (me|you|my)|waiting|to do|todo|decide|approve|urgent|should i)\b"


def pick(store, question: str, most: int = 12) -> List[Dict[str, Any]]:
    q, out = question.lower(), []
    if re.search(WAITING, q):
        out += [e for e in store.items("merlin", most=500) if e["extra"].get("rating") == "needs_you"][:6]
    for source, words in ALWAYS.items():
        if re.search(words, q):
            rows = store.items(source, most=60)
            out += sorted(rows, key=lambda i: i["at"] or 0)[:5] if source in ("weather", "events", "deadlines") else rows[:5]
    out += store.find(question, most)
    return list({(i["source"], i["id"]): i for i in out}.values())[:most]


def dated(question: str, now: Optional[float] = None) -> str:
    """Small models get "tomorrow" wrong, so the question carries the date."""
    now = now or time.time()
    name = lambda days: datetime.fromtimestamp(now + days * DAY).strftime("%A, %Y-%m-%d")  # noqa: E731
    out = re.sub(r"\b(tomorrow)\b", lambda m: f"{m[1]} ({name(1)})", question, flags=re.I)
    return re.sub(r"\b(today|tonight|yesterday)\b", lambda m: f"{m[1]} ({name(-1 if m[1].lower() == 'yesterday' else 0)})", out, flags=re.I)


def answer(cfg: Dict[str, Any], store, brain, question: str, style: str = manner.STYLE["merlin"], stay: str = "2m") -> Dict[str, Any]:
    found = [i for i in pick(store, question) if brain is None or brains.may_see(cfg, brain, BY_NAME[i["source"]].private)]
    card = lambda n, i: {"n": n, "title": i["title"], "source": BY_NAME[i["source"]].title, "url": i["url"], "entry": i["extra"].get("entry", ""), "at": i["at"]}  # noqa: E731
    all_cards = [card(n, i) for n, i in enumerate(found, 1)]
    nothing = {"answer": "Nothing I have collected mentions that.", "notes": [], "by": "search"}
    if not found:
        return nothing
    listed = "\n\n".join(f"[{n}] {BY_NAME[i['source']].title}{', ' + datetime.fromtimestamp(i['at']).strftime('%A %Y-%m-%d') if i['at'] and i['source'] != 'airspace' else ''}: {i['title']}\n{i['text'][:1100]}" for n, i in enumerate(found, 1))
    system = (f"{style} Answer the owner's question from the numbered notes. It is {time.strftime('%A, %Y-%m-%d %H:%M')}.\n"
              "Answer first, in at most 90 words of plain text without markup. Put the number of each note you used after the fact, like [2]. Copy numbers exactly. If the notes don't answer the question, reply with the single word NOTHING.")
    if brain is None:
        return {"answer": "", "why": "No language model is chosen, so here is what fits your words.", "notes": all_cards[:8], "by": "search"}
    try:
        text = clean(brain.ask(system, f"{brains.notes(listed)}\n\nQuestion: {dated(question)}", most=380, stay=stay))
    except brains.Unavailable as e:
        return {"answer": "", "why": f"{e} Here is what fits your words.", "notes": all_cards[:8], "by": "search", "busy": isinstance(e, brains.Busy)}
    if re.match(r"\W*NOTHING\b", text) or not text:
        return nothing
    text = re.sub(r"\[([\d,\s]+)\]", lambda m: "".join(f"[{n}]" for n in re.findall(r"\d+", m.group(1)) if 1 <= int(n) <= len(found)), text)
    text = re.sub(r"(?<=[.!?\]])\s*(?:\[\d+\][,;\s]*){2,}$", lambda m: "" if re.search(r"\[\d+\]", text[:m.start()]) else m.group(), text).strip()  # a bare list of numbers at the end repeats what stands above
    used = {int(n) for n in re.findall(r"\[(\d+)\]", text)}
    return {"answer": text or "No answer came back.", "notes": [c for c in all_cards if c["n"] in used], "cited": bool(used), "by": cfg["brain"]["use"]}
