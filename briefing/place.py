"""Where this computer is now, for weather and news. Only the present place is kept, encrypted, and only roughly (two decimals, about a kilometre) is it ever sent on."""
import json
import re
import subprocess
import sys
import threading
import time
import urllib.error
from typing import Any, Callable, Dict, List, Optional

from .net import Reader
from .vault import Shelf

EVERY = 1800
HOSTS = ["api.weather.gov", "ipwho.is", "geocoding-api.open-meteo.com", "nominatim.openstreetmap.org"]
NEAR = ("weather", "warnings", "airspace", "near_news")  # what has to be read again somewhere else
ASK = """$ProgressPreference='SilentlyContinue'; Add-Type -AssemblyName System.Device
$w = New-Object System.Device.Location.GeoCoordinateWatcher([System.Device.Location.GeoPositionAccuracy]::High); [void]$w.TryStart($false,[TimeSpan]::FromSeconds(12))
for ($i=0; $i -lt 60 -and $w.Position.Location.IsUnknown -and $w.Permission -ne 'Denied'; $i++) { Start-Sleep -Milliseconds 200 }
$p = $w.Position.Location; $c = [Globalization.CultureInfo]::InvariantCulture
if ($p.IsUnknown) { 'none' } else { $p.Latitude.ToString($c) + ' ' + $p.Longitude.ToString($c) + ' ' + $p.HorizontalAccuracy.ToString($c) }; $w.Stop()"""


def windows() -> Optional[Dict[str, float]]:
    """Asks Windows' own location service. Nothing if it is turned off or doesn't know."""
    if sys.platform != "win32":
        return None
    try:
        said = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ASK], capture_output=True, text=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW).stdout.split()
        lat, lon, off = (float(x) for x in said[-3:])
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return {"lat": lat, "lon": lon, "off": off} if abs(lat) <= 90 and abs(lon) <= 180 else None


def network_changed() -> bool:
    """Waits until Windows says that an address of this computer changed."""
    if sys.platform != "win32":
        return False
    import ctypes
    return ctypes.windll.iphlpapi.NotifyAddrChange(None, None) == 0


class Place:
    def __init__(self, vault, cfg: Dict[str, Any], ask: Callable[[], Optional[Dict[str, float]]] = windows, read=None):
        self.cfg, self.ask, self.read = cfg, ask, read or Reader(HOSTS)
        self.shelf = Shelf(vault, "place", "CREATE TABLE IF NOT EXISTS notes (key TEXT PRIMARY KEY, value TEXT);")
        self.moved, self.busy, self.changed = threading.Event(), threading.Lock(), None
        self._tell()

    # ---------------------------------------------------------------- what is known

    def now(self) -> Optional[Dict[str, Any]]:
        return self.shelf.note("now")

    def city(self) -> Optional[Dict[str, Any]]:
        return self.shelf.note("city") or None

    def _tell(self) -> None:
        """The sources read the place from the settings in memory; it never goes into a file that can be read."""
        p, base = self.now(), self.shelf.note("base")
        if base:
            self.cfg["base"] = base
        if p:
            self.cfg.update(home=[p["lat"], p["lon"]], area=p["area"], country=p["country"], zone=p.get("zone") or "")
            if p["country"] == "US":
                self.cfg["state"] = p["state"]
            else:
                self.cfg["state"] = ""
        elif base:
            self.cfg["home"] = base

    def adopt(self, forget: Callable[[str], None]) -> None:
        """Takes the home out of the settings file, which anyone who has a copy could read."""
        home = self.cfg.get("home")
        if home and not self.shelf.note("base"):
            self.shelf.note("base", home)
        if self.shelf.note("base"):
            forget("home")
        self._tell()

    # ---------------------------------------------------------------- finding out

    def due(self) -> bool:
        p = self.now()
        return self.moved.is_set() or not p or time.time() - max(p["at"], self.shelf.note("tried") or 0) > EVERY

    def update(self, store=None) -> Optional[Dict[str, Any]]:
        if not self.busy.acquire(blocking=False):
            return self.now()
        try:
            self.moved.clear()
            self.shelf.note("tried", time.time())
            old, new = self.now(), self._find()
            if new:
                self.shelf.note("now", new)  # one row, replaced and wiped: there is no list of places
                self._tell()
                if store and (not old or old["area"] != new["area"] or abs(old["lat"] - new["lat"]) + abs(old["lon"] - new["lon"]) > 0.04):
                    store.forget(NEAR)
            return new or old
        finally:
            self.busy.release()

    def _find(self) -> Optional[Dict[str, Any]]:
        city = self.city()
        if city:
            return {**city, "how": "city", "at": time.time()}
        got = self.ask()
        if got:
            lat, lon, old = round(got["lat"], 2), round(got["lon"], 2), self.now()
            how = "windows" if got["off"] <= 5000 else "approximate"
            if old and [old["lat"], old["lon"]] == [lat, lon] and old["how"] != "city":
                return {**old, "how": how, "at": time.time()}
            try:
                return {"lat": lat, "lon": lon, "how": how, "at": time.time(), **self._name(lat, lon)}
            except (OSError, ValueError, KeyError, TypeError):
                return {"lat": lat, "lon": lon, "how": how, "at": time.time(), "area": "", "state": "", "country": "", "zone": ""}
        try:
            r = self.read.json("https://ipwho.is/")
            if r.get("success"):
                us = r["country_code"] == "US"
                return {"lat": round(r["latitude"], 2), "lon": round(r["longitude"], 2), "how": "approximate", "at": time.time(), "area": f"{r['city']}, {r['region_code'] if us else r['country']}", "state": r["region_code"] if us else "", "country": r["country_code"], "zone": (r.get("timezone") or {}).get("id", "")}
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return None

    def _name(self, lat: float, lon: float) -> Dict[str, str]:
        try:
            p = self.read.json(f"https://api.weather.gov/points/{lat},{lon}")["properties"]
            near = p["relativeLocation"]["properties"]
            return {"area": f"{near['city']}, {near['state']}", "state": near["state"], "country": "US", "zone": p["timeZone"]}
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
        a = self.read.json("https://nominatim.openstreetmap.org/reverse", {"lat": lat, "lon": lon, "zoom": 10, "format": "jsonv2", "accept-language": "en"})["address"]
        town = next((a[k] for k in ("city", "town", "municipality", "county", "state") if a.get(k)), "")
        return {"area": ", ".join(x for x in (town, a.get("country", "")) if x), "state": "", "country": a.get("country_code", "").upper(), "zone": ""}

    # ---------------------------------------------------------------- a city chosen by hand

    def cities(self, name: str) -> List[Dict[str, Any]]:
        found = self.read.json("https://geocoding-api.open-meteo.com/v1/search", {"name": name, "count": 6, "language": "en"}).get("results") or []
        out = []
        for r in found:
            us = r.get("country_code") == "US"
            state = STATES.get(r.get("admin1", ""), "") if us else ""
            out.append({"lat": round(r["latitude"], 2), "lon": round(r["longitude"], 2), "area": f"{r['name']}, {state or r.get('country', '')}", "label": ", ".join(x for x in (r["name"], r.get("admin1"), r.get("country")) if x), "state": state, "country": r.get("country_code", ""), "zone": r.get("timezone", "")})
        return out

    def choose(self, city: Optional[Dict[str, Any]]) -> None:
        self.shelf.note("city", city or {})
        self.moved.set()

    def watch(self) -> None:
        def wait():
            while network_changed():
                time.sleep(6)  # let the new network come up
                self.moved.set()
                if self.changed:
                    self.changed()
        threading.Thread(target=wait, daemon=True).start()


STATES = {n: c for c, n in (p.split(":") for p in "AL:Alabama AK:Alaska AZ:Arizona AR:Arkansas CA:California CO:Colorado CT:Connecticut DE:Delaware FL:Florida GA:Georgia HI:Hawaii ID:Idaho IL:Illinois IN:Indiana IA:Iowa KS:Kansas KY:Kentucky LA:Louisiana ME:Maine MD:Maryland MA:Massachusetts MI:Michigan MN:Minnesota MS:Mississippi MO:Missouri MT:Montana NE:Nebraska NV:Nevada NH:New_Hampshire NJ:New_Jersey NM:New_Mexico NY:New_York NC:North_Carolina ND:North_Dakota OH:Ohio OK:Oklahoma OR:Oregon PA:Pennsylvania RI:Rhode_Island SC:South_Carolina SD:South_Dakota TN:Tennessee TX:Texas UT:Utah VT:Vermont VA:Virginia WA:Washington WV:West_Virginia WI:Wisconsin WY:Wyoming DC:District_of_Columbia PR:Puerto_Rico".split())}
STATES = {n.replace("_", " "): c for n, c in STATES.items()}
