"""Settings: the defaults below, overridden by local/briefing.json (or the file named in MERLIN_BRIEFING_CONFIG). Paths may be relative to the repo."""
import json
import os
from pathlib import Path
from typing import Any, Dict

ROOT = Path(__file__).resolve().parent.parent
DEFAULTS: Dict[str, Any] = {
    "port": 8787,
    "data": "local/briefing",  # the cache lives here; Git ignores the folder
    "pages": ["http://localhost:3100", "http://127.0.0.1:3100", "http://localhost:3000", "http://127.0.0.1:3000"],  # the only pages that may ask
    "hall": ["http://localhost:3100", "http://127.0.0.1:3100"],  # the only page that may see money, calendar and place; the dashboard may not
    "vault": "local/vault",  # everything private, encrypted
    "backup_password": "",  # a file with the password of your backups; a second copy of the key is locked with it, so that a backup opens on another computer
    "vault_copies": [],  # folders that get a locked copy of the keys and bank connections at each change
    "public": "",  # the connector's public address, for the privacy check; empty: MERLIN_MCP_HOST from .env
    "home": None,  # [latitude, longitude] of your home, for buses and trails; moved into the vault at the first start, and taken out of the file
    "state": "",  # two letters, for flight restrictions
    "brief_at": "07:00",
    "interests": "drones, unmanned aircraft, aerospace, startups",
    "hub": "http://127.0.0.1:8000",
    "watch": {"The hub": "http://127.0.0.1:8000/api/health", "The hall": "http://127.0.0.1:3100/hall/boot"},
    "disks": ["."],
    "backups": [],  # folders whose newest file should be younger than two days
    "news": ["https://www.suasnews.com/feed/", "https://dronelife.com/feed/", "https://spacenews.com/feed/"],
    "faa_term": "unmanned aircraft",
    "grants_term": "unmanned aircraft",
    "xtech": "https://xtech.army.mil/feed/",
    "events": [],  # JSON feeds of a university calendar, each event with id, title, starts, location and url
    "events_skip": ["Health & Well-being", "Meeting"],  # kinds of event that stay out of the brief
    "bus_timetable": "",  # address of a GTFS file
    "trails_km": 14,
    "trails_server": "https://overpass-api.de/api/interpreter",  # often full; it is tried again later
    "deadlines": [],  # [{"what": "...", "date": "2027-01-31", "url": "https://..."}]
    "speech": "base.en",  # the Whisper model that hears push-to-talk questions; "" turns it off
    "brain": {
        "use": "gemma",  # gemma, server, antigravity or none
        "gemma": {"url": "http://127.0.0.1:11434", "model": "gemma4:e2b", "free_gb": 4.0, "graphics_gb": 5.0},  # fast: sorting and quick answers. graphics_gb: what must be free on the graphics card to load it beside a simulation
        "smart": {"model": "", "free_gb": 6.0, "graphics_gb": 6.0},  # a bigger model in the same Ollama for explaining and follow-ups, for example gemma4:e4b (about 4.6 GB on the graphics card); empty: the fast one does that too
        "expert": True,  # "think harder": one public article and the question go to Gemini through the hub, at most 5 times a day
        "server": {"url": "http://127.0.0.1:8080", "model": ""},  # any server that speaks the OpenAI chat format, for example on another computer
        "antigravity": {"program": "agy"},
        "private_to_cloud": False,  # entries and other private notes go only to a model on your own computers unless this is true
    },
}


def merge(base: Dict[str, Any], over: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(base)
    for key, value in over.items():
        out[key] = merge(base[key], value) if isinstance(value, dict) and isinstance(base.get(key), dict) and key != "watch" else value
    return out


def forget(key: str) -> None:
    """Takes one setting out of the settings file; the others stay as they are."""
    file = path(os.getenv("MERLIN_BRIEFING_CONFIG", "local/briefing.json"))
    if file.exists():
        own = json.loads(file.read_text(encoding="utf-8-sig"))
        if own.pop(key, None) is not None:
            new = file.with_name(file.name + ".new")
            new.write_text(json.dumps(own, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
            os.replace(new, file)


def path(value: str) -> Path:
    p = Path(os.path.expanduser(value))
    return p if p.is_absolute() else ROOT / p


def from_env(name: str, file: str = ".env") -> str:
    """One value of the project's .env, which only this program's checks need."""
    if os.getenv(name):
        return os.environ[name]
    f = ROOT / file
    for line in f.read_text(encoding="utf-8", errors="replace").splitlines() if f.exists() else []:
        if line.split("=", 1)[0].strip() == name and "=" in line:
            return line.split("=", 1)[1].strip().strip("\"'")
    return ""


def load() -> Dict[str, Any]:
    file = path(os.getenv("MERLIN_BRIEFING_CONFIG", "local/briefing.json"))
    return merge(DEFAULTS, json.loads(file.read_text(encoding="utf-8-sig")) if file.exists() else {})
