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

    def with_key(self, url: str, name: str, key: str, params: Optional[Dict[str, Any]] = None, timeout: float = 25) -> Any:
        """A page that wants a key. It goes into a header: addresses end up in logs, headers don't."""
        full = f"{url}?{urllib.parse.urlencode(params)}" if params else url
        return json.loads(self._ask(urllib.request.Request(full, headers={"User-Agent": AGENT, name: key}, method="GET"), timeout).decode("utf-8", "replace"))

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


# All that is ever asked of Plaid. Each of these only reads, or belongs to signing in at a bank. Moving money, trading and removing a connection are not on the list.
PLAID = {"sandbox": "https://sandbox.plaid.com", "production": "https://production.plaid.com"}
PLAID_ASKS = frozenset(["/link/token/create", "/item/public_token/exchange", "/item/get", "/accounts/get", "/accounts/balance/get", "/transactions/sync", "/liabilities/get", "/investments/holdings/get", "/investments/transactions/get"])
PLAID_TESTS = frozenset(["/sandbox/public_token/create", "/sandbox/item/reset_login"])  # play money only


class Bank:
    """Asks Plaid one of the questions above. What it raises never holds a key, a token or an answer."""

    def __init__(self, env: str, client: str, secret: str):
        self.env, self._head = env, {"User-Agent": AGENT, "Content-Type": "application/json", "PLAID-CLIENT-ID": client, "PLAID-SECRET": secret, "Plaid-Version": "2020-09-14"}
        self._open = urllib.request.build_opener(_SameHosts([urllib.parse.urlsplit(PLAID[env]).hostname])).open

    def __repr__(self) -> str:
        return f"Bank({self.env})"

    def ask(self, what: str, body: Dict[str, Any], timeout: float = 60) -> Dict[str, Any]:
        if what not in PLAID_ASKS and not (self.env == "sandbox" and what in PLAID_TESTS):
            raise Refused(f"{what} is not something I ask of a bank")
        try:
            with self._open(urllib.request.Request(PLAID[self.env] + what, json.dumps(body).encode(), self._head, method="POST"), timeout=timeout) as answer:
                return json.loads(answer.read(MOST))
        except urllib.error.HTTPError as e:
            try:
                said = json.loads(e.read(100_000))
            except ValueError:
                said = {}
            raise BankError(str(said.get("error_code") or f"HTTP_{e.code}")) from None
        except (OSError, ValueError) as e:
            raise BankError("NO_ANSWER", type(e).__name__) from None


class BankError(Exception):
    def __init__(self, code: str, more: str = ""):
        super().__init__(code)
        self.code, self.more = code, more
