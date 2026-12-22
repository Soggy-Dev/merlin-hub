"""Who may talk to the backend from a browser.

The API listens on this computer only, but any website open in a browser here can still send requests to it. This guard
runs before everything else, for HTTP and WebSocket alike, and refuses:
  - an Origin that is not one of the MERLIN pages (MERLIN_ALLOWED_ORIGINS);
  - a Host that is not this machine, so a site cannot point its own name at 127.0.0.1 and pass as same-origin (DNS rebinding);
  - pictures, scripts and frames requested by a page on another site, which browsers send without an Origin.
Programs that are not browsers send none of these headers; what they may write is decided by X-Merlin-Secret.
"""
import json
import os
from urllib.parse import urlsplit


def _csv(name: str, default: str) -> frozenset:
    return frozenset(v.strip().rstrip("/").lower() for v in (os.getenv(name) or default).split(",") if v.strip())


ALLOWED_ORIGINS = _csv(
    "MERLIN_ALLOWED_ORIGINS",
    "http://localhost:3000,http://127.0.0.1:3000,http://localhost:3100,http://127.0.0.1:3100",
)
ALLOWED_HOSTS = _csv("MERLIN_ALLOWED_HOSTS", "localhost,127.0.0.1,::1,backend")  # backend: the gateway, inside Docker


def _hostname(host: str) -> str:
    try:
        return (urlsplit(f"//{host}").hostname or "").lower()
    except ValueError:
        return ""


def _origin_of(url: str) -> str:
    try:
        u = urlsplit(url)
        return f"{u.scheme}://{u.netloc}".lower()
    except ValueError:
        return ""


def refusal(path: str, headers: dict) -> str:
    """Why this request is refused, or an empty string."""
    if _hostname(headers.get("host", "")) not in ALLOWED_HOSTS:
        return "Host not allowed"
    if path == "/mcp":  # remote agents arrive through the gateway; the endpoint checks their Origin and the secret itself
        return ""
    origin = headers.get("origin")
    if origin is not None:
        return "" if origin.lower() in ALLOWED_ORIGINS else "Origin not allowed"
    if headers.get("sec-fetch-site") == "cross-site" and headers.get("sec-fetch-mode") != "navigate":
        return "" if _origin_of(headers.get("referer", "")) in ALLOWED_ORIGINS else "Origin not allowed"
    return ""


class OriginGuard:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket"):
            headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
            why = refusal(scope["path"], headers)
            if why and scope["type"] == "websocket":
                await receive()
                await send({"type": "websocket.close", "code": 1008, "reason": why})
                return
            if why:
                body = json.dumps({"detail": why}).encode()
                await send({"type": "http.response.start", "status": 403, "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
                await send({"type": "http.response.body", "body": body})
                return
        await self.app(scope, receive, send)
