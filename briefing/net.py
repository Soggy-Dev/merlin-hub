"""The only way out. Sources get a Reader that can ask for a page, from the hosts they named, and nothing else."""
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Iterable, Optional

AGENT = "personal-briefing/1.0"
MOST = 40_000_000  # bytes
# Searches that a service only takes as a POST. They change nothing there.
SEARCHES = {"https://api.grants.gov/v1/api/search2"}


class Refused(Exception):
    pass


class _SameHosts(urllib.request.HTTPRedirectHandler):
    def __init__(self, hosts):
        self.hosts = hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check(newurl, self.hosts)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def check(url: str, hosts: Iterable[str]) -> None:
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or (parts.hostname or "") not in hosts:
        raise Refused(f"{parts.scheme}://{parts.hostname} is not one of this source's addresses")


class Reader:
    def __init__(self, hosts: Iterable[str]):
        self.hosts = frozenset(hosts)
        self._open = urllib.request.build_opener(_SameHosts(self.hosts)).open

    def _ask(self, request: urllib.request.Request, timeout: float) -> bytes:
        check(request.full_url, self.hosts)
        with self._open(request, timeout=timeout) as answer:
            body = answer.read(MOST + 1)
        if len(body) > MOST:
            raise Refused("the answer is too large")
        return body

    def bytes(self, url: str, params: Optional[Dict[str, Any]] = None, timeout: float = 25) -> bytes:
        full = f"{url}{'&' if '?' in url else '?'}{urllib.parse.urlencode(params, doseq=True)}" if params else url
        return self._ask(urllib.request.Request(full, headers={"User-Agent": AGENT}, method="GET"), timeout)

    def text(self, url: str, params: Optional[Dict[str, Any]] = None, timeout: float = 25) -> str:
        return self.bytes(url, params, timeout).decode("utf-8", "replace")

    def json(self, url: str, params: Optional[Dict[str, Any]] = None, timeout: float = 25) -> Any:
        return json.loads(self.text(url, params, timeout))

    def search(self, url: str, question: Dict[str, Any], timeout: float = 25) -> Any:
        if url not in SEARCHES:
            raise Refused("only a known search may be sent")
        return json.loads(self._ask(urllib.request.Request(url, data=json.dumps(question).encode(), headers={"User-Agent": AGENT, "Content-Type": "application/json"}, method="POST"), timeout))
