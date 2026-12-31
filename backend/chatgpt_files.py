"""Files that ChatGPT hands over with a tool call (its `openai/fileParams`): it sends a temporary address of its own storage, and the hub
fetches the file from there. ChatGPT's own computer has no way out, so it can't use the links of big_files.py.

Only addresses of OpenAI's file storage are fetched, never anything else a caller might write there, and no redirect is followed.
See https://developers.openai.com/apps-sdk/reference, "Define file inputs".
"""
import asyncio
import re
from typing import Any, Dict, List
from urllib.parse import unquote, urlsplit

import httpx

import big_files
from big_files import Refused

MAX_FILES = 10
WAIT = 45  # seconds a tool call waits; what takes longer goes on by itself. The gateway hangs up after 60
_HOST = re.compile(r"^(?:[a-z0-9-]+\.)*oaiusercontent\.com$|^oaisdmntpr[a-z0-9]+\.blob\.core\.windows\.net$")
_GOING: set = set()  # asyncio only keeps weak references to its tasks

SCHEMA: Dict[str, Any] = {
    "type": "array",
    "maxItems": MAX_FILES,
    "items": {
        "type": "object",
        "properties": {k: {"type": "string"} for k in ("download_url", "file_id", "mime_type", "file_name")},
        "required": ["download_url", "file_id"],
        "additionalProperties": False,
    },
    "description": "Files from this chat, uploaded by the user or made by you, of any type and size. They arrive whole and unchanged. Use this for STEP, ZIP, PDF, images and everything else that isn't short text.",
}


def _address(f: Dict[str, Any]) -> str:
    url = f.get("download_url")
    parts = urlsplit(url) if isinstance(url, str) else None
    if not parts or parts.scheme != "https" or parts.port not in (None, 443) or not _HOST.match((parts.hostname or "").lower()):
        raise Refused(422, f"The address of this file isn't ChatGPT's own file storage ({(parts.hostname if parts else None) or 'no address'}), so it was not fetched.")
    return url


def _name(f: Dict[str, Any]) -> str:
    return str(f.get("file_name") or unquote(urlsplit(f["download_url"]).path).rsplit("/", 1)[-1] or f.get("file_id") or "file")


def check(given: Any) -> List[Dict[str, Any]]:
    """Raises before anything is stored."""
    if not isinstance(given, list) or not all(isinstance(f, dict) for f in given):
        raise Refused(422, "'attachments' must be a list of files from this chat.")
    if len(given) > MAX_FILES:
        raise Refused(422, f"At most {MAX_FILES} files at once.")
    for f in given:
        _address(f)
    return given


async def _fetch(sub_id: str, agent: str, f: Dict[str, Any]) -> Dict[str, Any]:
    name = _name(f)
    try:
        async with httpx.AsyncClient(follow_redirects=False, timeout=60) as web, web.stream("GET", _address(f), headers={"Accept-Encoding": "identity"}) as r:
            if r.status_code != 200:
                raise Refused(502, f"ChatGPT's file storage answered {r.status_code}. Its links are short-lived: attach the file again.")
            length = r.headers.get("content-length", "") if "content-encoding" not in r.headers else ""  # packed for the way, so it says nothing about the file
            done = await big_files.take(sub_id, agent, name, r.aiter_bytes(), int(length) if length.isdigit() else 0)
        return {k: done[k] for k in ("status", "file_name", "size_bytes", "sha256")}
    except Refused as exc:
        return {"status": "failed", "file_name": name, "error": str(exc)}
    except httpx.HTTPError as exc:
        return {"status": "failed", "file_name": name, "error": f"The file could not be fetched from ChatGPT ({type(exc).__name__}). Attach it again."}
    except Exception as exc:
        print(f"[files] {sub_id}: {type(exc).__name__}: {exc}", flush=True)
        return {"status": "failed", "file_name": name, "error": "The hub could not store the file."}


async def attach(sub_id: str, agent: str, given: List[Dict[str, Any]], then: Any = None) -> List[Dict[str, Any]]:
    """Fetches them one after the other. `then` is called with each file that has arrived."""
    out: List[Dict[str, Any]] = []

    async def go() -> None:
        for f in given:
            done = await _fetch(sub_id, agent, f)
            out.append(done)
            print(f"[files] {agent} -> {sub_id}: {done['status']} {done.get('size_bytes', '')} {done.get('error', '')}", flush=True)
            if then and done["status"] == "done":
                await then(done)

    task = asyncio.create_task(go())
    _GOING.add(task)
    task.add_done_callback(_GOING.discard)
    await asyncio.wait({task}, timeout=WAIT)
    late = [{"status": "still arriving", "file_name": _name(f), "note": "Check it with list_files in a minute."} for f in given[len(out):]]
    return [*out, *late]
