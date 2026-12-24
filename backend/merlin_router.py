"""The hub's line to the router on Windows (router/service.py): may this leave, what has been spent, is the graphics card free.

MERLIN_ROUTING=v2 (the default) uses it. MERLIN_ROUTING=v1 goes back to how it was: the hub's own tables and no DLP check.
What was spent and counted under v2 is kept in those tables too, so that switching back never starts from zero.
When the router can't be reached, nothing goes to Gemini. Sorting and rating on this computer go on.
"""
import asyncio
import os
import tomllib
from typing import Any, Dict

import httpx

V2 = os.getenv("MERLIN_ROUTING", "v2").strip().lower() != "v1"
URL = os.getenv("MERLIN_ROUTER_URL", "http://host.docker.internal:8790").rstrip("/")
_SECRET = os.getenv("MERLIN_INGEST_SECRET", "").strip()
FREE, PAID = "gemini_free", "metered_api"
AWAY = "the router on this PC isn't running, so nothing was sent. Start M.E.R.L.I.N. with its launcher"


def _settings() -> Dict[str, Any]:
    """config/merlin.toml, the same file as the router's. Under v1 it isn't used."""
    try:
        with open(os.getenv("MERLIN_CONFIG", "/config/merlin.toml"), "rb") as f:
            return tomllib.load(f) if V2 else {}
    except (OSError, tomllib.TOMLDecodeError) as exc:
        print(f"[router] config/merlin.toml can't be read ({type(exc).__name__}), so the paid key stays unused", flush=True)
        return {}


SETTINGS = _settings()


class Away(Exception):
    """It can't be reached. Its text is said to the owner as it is."""


class No(Exception):
    """It said no, and why."""


def ask(path: str, body: Dict[str, Any] | None = None, seconds: float = 6) -> Dict[str, Any]:
    try:
        r = httpx.post(URL + path, json=body or {}, headers={"X-Merlin-Secret": _SECRET}, timeout=seconds, trust_env=False)
        said = r.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise Away(AWAY) from exc
    if r.status_code == 409:
        raise No(str(said.get("detail") or "the router refused it"))
    if r.status_code != 200:
        raise Away(f"the router answered with an error ({r.status_code}), so nothing was sent")
    return said


async def dlp(text: str, destination: str, **more: Any) -> Dict[str, Any]:
    """May this text go there? {ok, reasons, kinds}. What can't be checked stays here."""
    if not V2:
        return {"ok": True, "reasons": [], "kinds": []}
    try:
        return await asyncio.to_thread(ask, "/dlp", {"text": text, "destination": destination, **more}, 40)
    except (Away, No) as exc:
        return {"ok": False, "reasons": [str(exc)[:1].upper() + str(exc)[1:]], "kinds": ["scanner"]}


async def card_taken() -> str:
    """Why Gemma can't have the graphics card now: a game, or the owner's own switch. Empty when it can, and also when the router is away: then it is as it was before there was one."""
    if not V2:
        return ""
    try:
        return str((await asyncio.to_thread(ask, "/gpu/gemma", None, 12)).get("why") or "")
    except (Away, No):
        return ""
