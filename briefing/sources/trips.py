"""Trails and nature reserves that can be reached by bike, or by a bus that stops near home. Read once a month, then combined here."""
import csv
import io
import math
import time
import zipfile
from collections import defaultdict
from typing import Any, Dict, List

from . import Item, Source, host, plain

WALK = 900  # metres from home to a stop, and from a stop to a trail


def metres(a: float, b: float, c: float, d: float) -> float:
    x = math.radians(d - b) * math.cos(math.radians((a + c) / 2))
    return math.hypot(math.radians(c - a), x) * 6371000


def buses(cfg: Dict[str, Any], read) -> List[Item]:
    """One item per weekend route that stops near home, with every stop it goes on to."""
    lat, lon = cfg.get("base") or cfg["home"]
    z = zipfile.ZipFile(io.BytesIO(read.bytes(cfg["bus_timetable"], timeout=60)))
    rows = lambda n: ({k.strip(): v.strip() for k, v in r.items() if k} for r in csv.DictReader(io.TextIOWrapper(z.open(n), "utf-8-sig")))  # noqa: E731
    stops = {r["stop_id"]: (r["stop_name"], float(r["stop_lat"]), float(r["stop_lon"])) for r in rows("stops.txt")}
    near = {i for i, s in stops.items() if metres(lat, lon, s[1], s[2]) <= WALK}
    today = time.strftime("%Y%m%d")
    weekend = {r["service_id"] for r in rows("calendar.txt") if (r["saturday"] == "1" or r["sunday"] == "1") and r["end_date"] >= today}
    names = {r["route_id"]: (r["route_short_name"], r["route_long_name"].title()) for r in rows("routes.txt")}
    trips = {r["trip_id"]: r["route_id"] for r in rows("trips.txt") if r["service_id"] in weekend}
    on: Dict[str, List[tuple]] = defaultdict(list)
    for r in rows("stop_times.txt"):
        if r["trip_id"] in trips:
            on[r["trip_id"]].append((int(r["stop_sequence"]), r["stop_id"]))
    reach: Dict[str, set] = defaultdict(set)
    for trip, calls in on.items():
        calls.sort()
        start = next((n for n, c in enumerate(calls) if c[1] in near), None)
        if start is not None:
            reach[trips[trip]].update(c[1] for c in calls[start + 1:])
    return [{"id": r, "title": f"Bus {names[r][0]}, {names[r][1]}", "text": f"Runs on weekends from a stop near home to {len(s)} others.", "extra": {"route": names[r][0], "stops": [[round(v, 5) if isinstance(v, float) else v for v in stops[i]] for i in s]}} for r, s in reach.items()]


def trails(cfg: Dict[str, Any], read) -> List[Item]:
    lat, lon = cfg.get("base") or cfg["home"]
    up, side = 0.2, 0.25
    box = f"{lat - up:.2f},{lon - side:.2f},{lat + up:.2f},{lon + side:.2f}"
    found = read.json(cfg["trails_server"], {"data": f'[out:json][timeout:25];(way["highway"="cycleway"]["name"]({box});nwr["leisure"="nature_reserve"]["name"]({box}););out tags center 900;'}, timeout=40)
    places: Dict[str, Dict[str, Any]] = {}
    for e in found["elements"]:
        spot = e.get("center") or e
        if "lat" not in spot:
            continue
        name = plain(e["tags"]["name"], 90)
        p = places.setdefault(name, {"kind": "trail" if e["tags"].get("highway") else "nature reserve", "spots": []})
        p["spots"].append([round(spot["lat"], 5), round(spot["lon"], 5)])
    return [{"id": n, "title": n, "text": f"A {p['kind']}.", "extra": {**p, "spots": p["spots"][:60]}} for n, p in places.items()]


def reachable(cfg: Dict[str, Any], places: List[Item], lines: List[Item]) -> List[Dict[str, str]]:
    """Each place with how to get there, nearest first."""
    lat, lon = cfg.get("base") or cfg["home"]
    out = []
    for p in places:
        far = min(metres(lat, lon, *s) for s in p["extra"]["spots"]) / 1000
        ways = [f"about {far * 1.3:.0f} km by bike"] if 1 < far <= cfg["trails_km"] else []
        best = min(((metres(s[1], s[2], *t), b["extra"]["route"], s[0]) for b in lines for s in b["extra"]["stops"] for t in p["extra"]["spots"]), default=None) if far > 2 else None
        if best and best[0] <= WALK:
            ways.append(f"bus {best[1]} to {best[2].title()}, then {best[0]:.0f} m on foot")
        if ways:
            out.append({"name": p["title"], "kind": p["extra"]["kind"], "how": ", or ".join(ways), "far": far})
    return sorted(out, key=lambda p: p["far"])


SOURCES = [
    Source("buses", "Bus timetable", 43200, lambda c: [host(c["bus_timetable"])], buses, lambda c: bool((c.get("base") or c["home"]) and c["bus_timetable"]), replace=True, private="here"),
    Source("trails", "Trails and reserves", 86400, lambda c: [host(c["trails_server"])], trails, lambda c: bool((c.get("base") or c["home"]) and c["trails_server"]), replace=True, private="here"),
]
