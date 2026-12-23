"""Weather, news, rules, airspace, funding and events. All public, none needs a login."""
import json
import re
import time
import urllib.error
import xml.etree.ElementTree as ET
from typing import Any, Dict, List

from . import Item, Source, host, link, plain, when

WEATHER = "https://api.weather.gov"


def weather(cfg: Dict[str, Any], read) -> List[Item]:
    lat, lon = cfg["home"]
    try:
        point = read.json(f"{WEATHER}/points/{lat:.2f},{lon:.2f}")["properties"]
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        return abroad(cfg, read)  # the National Weather Service only knows the United States
    out = []
    for n, p in enumerate(read.json(point["forecast"])["properties"]["periods"][:8]):
        rain = (p.get("probabilityOfPrecipitation") or {}).get("value")
        out.append({"id": n, "title": f"Weather {p['name']}", "text": plain(p["detailedForecast"]), "at": when(p["startTime"]), "url": f"https://forecast.weather.gov/MapClick.php?lat={lat:.2f}&lon={lon:.2f}",
                    "extra": {"name": p["name"], "short": p["shortForecast"], "degrees": p["temperature"], "unit": p["temperatureUnit"], "rain": rain, "wind": p["windSpeed"], "day": p["isDaytime"], "until": when(p["endTime"]), "by": "National Weather Service"}})
    return out


SKY = {0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Overcast", 45: "Fog", 48: "Freezing fog", 51: "Light drizzle", 53: "Drizzle", 55: "Heavy drizzle", 56: "Freezing drizzle", 57: "Freezing drizzle", 61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Freezing rain", 67: "Freezing rain",
       71: "Light snow", 73: "Snow", 75: "Heavy snow", 77: "Snow grains", 80: "Showers", 81: "Showers", 82: "Heavy showers", 85: "Snow showers", 86: "Heavy snow showers", 95: "Thunderstorms", 96: "Thunderstorms with hail", 99: "Thunderstorms with hail"}


def abroad(cfg: Dict[str, Any], read) -> List[Item]:
    lat, lon = cfg["home"]
    a = read.json("https://api.open-meteo.com/v1/forecast", {"latitude": f"{lat:.2f}", "longitude": f"{lon:.2f}", "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,wind_speed_10m_max", "timezone": "auto", "timeformat": "unixtime", "forecast_days": 5})
    d, out = a["daily"], []
    for n, t in enumerate(d["time"]):
        name, high, low, rain = "Today" if n == 0 else time.strftime("%A", time.gmtime(t + a["utc_offset_seconds"])), round(d["temperature_2m_max"][n]), round(d["temperature_2m_min"][n]), d["precipitation_probability_max"][n]
        short, wind = SKY.get(d["weather_code"][n], "Unknown sky"), f"up to {d['wind_speed_10m_max'][n]:.0f} km/h"
        out.append({"id": n, "title": f"Weather {name}", "text": f"{short}, {low} to {high}°C, wind {wind}" + (f", {rain}% chance of rain." if rain is not None else "."), "at": t, "url": "https://open-meteo.com/",
                    "extra": {"name": name, "short": short, "degrees": high, "low": low, "unit": "C", "rain": rain, "wind": wind, "day": True, "until": t + 86400, "by": "Open-Meteo"}})
    return out


def warnings(cfg: Dict[str, Any], read) -> List[Item]:
    lat, lon = cfg["home"]
    if (cfg.get("country") or "US") != "US":
        return []
    return [{"id": f["properties"]["id"], "title": plain(f["properties"]["headline"] or f["properties"]["event"]), "text": plain(f["properties"]["description"]), "at": when(f["properties"]["sent"]), "extra": {"severity": f["properties"]["severity"]}}
            for f in read.json(f"{WEATHER}/alerts/active", {"point": f"{lat:.2f},{lon:.2f}"})["features"] if f["properties"].get("status", "Actual") == "Actual"]  # the service also sends tests


def feed(text: str) -> List[Item]:
    if re.search(r"<!(DOCTYPE|ENTITY)", text[:4000], re.I):
        raise ValueError("this feed defines entities of its own")  # no ordinary feed does, and they can be made to blow up
    out = []
    for i in ET.fromstring(text).iter("item"):
        get = lambda tag: (i.findtext(tag) or "").strip()  # noqa: E731
        if get("title"):
            out.append({"id": get("guid") or get("link") or get("title"), "title": plain(get("title"), 240), "text": plain(get("description"), 900), "url": link(get("link")), "at": when(get("pubDate")), "extra": {"from": plain(get("source"), 80), "site": link(i.find("source").get("url"))} if get("source") else {}})
    return out


def news(cfg: Dict[str, Any], read) -> List[Item]:
    out, errors = [], []
    for url in cfg["news"]:
        try:
            out += [{**i, "extra": {"from": host(url).removeprefix("www.")}} for i in feed(read.text(url))]
        except Exception as e:  # one paper that is down does not cost the others
            errors.append(e)
    if errors and not out:
        raise errors[0]
    return out


def xtech(cfg: Dict[str, Any], read) -> List[Item]:
    return feed(read.text(cfg["xtech"]))


def rules(cfg: Dict[str, Any], read) -> List[Item]:
    found = read.json("https://www.federalregister.gov/api/v1/documents.json", {"conditions[agencies][]": "federal-aviation-administration", "conditions[term]": f'"{cfg["faa_term"]}"', "order": "newest", "per_page": 20,
                      "fields[]": ["title", "abstract", "html_url", "publication_date", "type", "comments_close_on", "document_number"]})["results"]
    return [{"id": r["document_number"], "title": plain(r["title"], 300), "text": plain(f"{r['type']}. {r.get('abstract') or ''}"), "url": link(r["html_url"]), "at": when(r["publication_date"]), "extra": {"comments_until": r.get("comments_close_on")}} for r in found]


def names(text: str) -> str:
    """Capitals only where a name has them. States and other two-letter words keep theirs."""
    return re.sub(r"\b[A-Z]{3,}\b", lambda m: m.group().title(), text)


def airspace(cfg: Dict[str, Any], read) -> List[Item]:
    return [{"id": t["notam_id"], "title": f"Flight restriction {t['notam_id']}: {names(plain(t['description'], 200))}", "text": {"VIP": "Important person travelling"}.get(t["type"], plain(t["type"]).capitalize()) + f". In force or coming up; listed since {plain(t['creation_date'])}.", "at": when(t["creation_date"]), "url": "https://tfr.faa.gov/"}
            for t in read.json("https://tfr.faa.gov/tfrapi/exportTfrList") if t["state"] == cfg["state"].upper()]


def grants(cfg: Dict[str, Any], read) -> List[Item]:
    hits = read.search("https://api.grants.gov/v1/api/search2", {"keyword": cfg["grants_term"], "oppStatuses": "posted", "sortBy": "openDate|desc", "rows": 25})["data"]["oppHits"]
    return [{"id": h["id"], "title": plain(h["title"], 300), "text": plain(f"{h.get('agency', '')}. Closes {h.get('closeDate') or 'on a date not given'}."), "url": f"https://www.grants.gov/search-results-detail/{int(h['id'])}", "at": when(h.get("openDate")), "extra": {"closes": when(h.get("closeDate"))}} for h in hits]


def events(cfg: Dict[str, Any], read) -> List[Item]:
    out = []
    for url in cfg["events"]:
        for e in json.loads(read.text(url)):
            at = when(e["starts"])
            if at and at > time.time() - 7200:
                out.append({"id": e["id"], "title": plain(e["title"], 240), "text": plain(e.get("description"), 700), "url": link(e.get("url")), "at": at, "extra": {"where": plain(e.get("location"), 120), "kind": plain(e.get("category"), 60)}})
    return out


here = lambda cfg: bool(cfg["home"])  # noqa: E731
SOURCES = [
    Source("weather", "Weather", 60, lambda c: ["api.weather.gov", "api.open-meteo.com"], weather, here, replace=True, private="here"),
    Source("warnings", "Weather warnings", 20, lambda c: ["api.weather.gov"], warnings, here, replace=True, private="here"),
    Source("news", "Drone and aerospace news", 180, lambda c: [host(u) for u in c["news"]], news, lambda c: bool(c["news"])),
    Source("rules", "FAA rules", 720, lambda c: ["www.federalregister.gov"], rules, lambda c: bool(c["faa_term"])),
    Source("airspace", "Flight restrictions", 60, lambda c: ["tfr.faa.gov"], airspace, lambda c: bool(c["state"]), replace=True, private="here"),
    Source("grants", "Grants and SBIR topics", 720, lambda c: ["api.grants.gov"], grants, lambda c: bool(c["grants_term"])),
    Source("xtech", "Army xTech", 720, lambda c: [host(c["xtech"])], xtech, lambda c: bool(c["xtech"])),
    Source("events", "Local events", 360, lambda c: [host(u) for u in c["events"]], events, lambda c: bool(c["events"]), replace=True),
]
