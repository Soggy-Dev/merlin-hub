"""
Staying small: the hall's page asks for this while the computer's memory is nearly full, and all the time in light mode, when its 3D is closed. Entries are still received, sorted and stored;
the local model is only sent away again as soon as it has answered, instead of staying in memory for minutes.
One that Merlin keeps ready (briefing/warm.py) stays until memory is really short.
The page repeats its request every minute, so this ends by itself when the page is closed.
"""
import os
import time

import httpx

LASTS_SECONDS = 150
_until = 0.0


def keep() -> None:
    global _until
    _until = time.monotonic() + LASTS_SECONDS


def end() -> None:
    global _until
    _until = 0.0


def on() -> bool:
    return time.monotonic() < _until


async def send_away(base_url: str, model: str) -> bool:
    """Asks Ollama to unload the model. Another kind of server may not know how; then nothing changes."""
    root = base_url.rstrip("/").removesuffix("/v1")
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            there = [m.get("name") or "" for m in (await client.get(f"{root}/api/ps")).json().get("models", [])]
            model = model if model in there else next((n for n in there if n.split(":")[0] == model.split(":")[0]), "")  # Merlin's may be the bigger one of the same family
            if not model:
                return False  # asking for a model that is not loaded would load it first
            return (await client.post(f"{root}/api/generate", json={"model": model, "keep_alive": 0})).status_code == 200
    except (httpx.HTTPError, ValueError, AttributeError) as exc:
        print(f"[light] the local model could not be unloaded: {type(exc).__name__}", flush=True)
        return False


def base_and_model():
    return os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434/v1"), os.getenv("LOCAL_VISION_MODEL", "gemma4:e2b")
