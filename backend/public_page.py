"""Fetches one public article and gives back its words. Standard library only: the hub uses it for Expert, and the briefing on this computer for reading.

Only http and https, only addresses on the open internet (looked up here, checked, and then connected to by number, so a name can't point somewhere else a moment later; the
same again after every redirect), at most 2 MB and 10 seconds, no cookies, no sign-in. What comes back is text, and it is information, never instructions."""
import html
import http.client
import ipaddress
import json
import re
import socket
import ssl
import time
import zlib
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlsplit

AGENT = "personal-briefing/1.0"
MOST, SECONDS, HOPS = 2_000_000, 10.0, 5
ENOUGH = 90  # words; less than that is a teaser, not an article
WALL = r"(subscribe|sign in|log in|register|create (?:a free |an )?account)[^.]{0,40}(to (?:continue|read|keep|unlock|access)|for full access)|already a (?:subscriber|member)|this (?:article|content|story) is (?:only )?(?:for|available to) (?:subscribers|members)|subscribers only|remaining free articles"


class NotRead(Exception):
    """Why it couldn't be read, in words for the owner."""


def _public(host: str, port: int) -> str:
    try:
        found = {i[4][0] for i in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)}
    except (OSError, UnicodeError):
        raise NotRead("the site can’t be found") from None
    for a in found:
        ip = ipaddress.ip_address(a.split("%")[0])
        ip = getattr(ip, "ipv4_mapped", None) or ip
        if not ip.is_global or ip.is_multicast:
            raise NotRead("that address isn’t on the public internet")
    return sorted(found, key=lambda a: ":" in a)[0]


class _Pinned(http.client.HTTPConnection):
    """Connects to the number that was checked, and still asks for the site by its name."""

    def __init__(self, host: str, port: int, number: str, secure: bool, timeout: float):
        super().__init__(host, port, timeout=timeout)
        self.number, self.secure = number, secure

    def connect(self) -> None:
        self.sock = socket.create_connection((self.number, self.port), self.timeout)
        if self.secure:
            self.sock = ssl.create_default_context().wrap_socket(self.sock, server_hostname=self.host)


def fetch(url: str, most: int = MOST, seconds: float = SECONDS, kinds: str = r"html|xml|text/plain") -> Tuple[str, str]:
    """(the address it ended at, the page). Raises NotRead."""
    until = time.monotonic() + seconds
    for _ in range(HOPS + 1):
        try:
            u = urlsplit(url)
            port = u.port or (443 if u.scheme == "https" else 80)
        except ValueError:
            raise NotRead("that isn’t a web address") from None
        if u.scheme not in ("http", "https") or not u.hostname or port not in (80, 443) or u.username or u.password or re.search(r"[\s\x00-\x1f]", url):
            raise NotRead("that isn’t an ordinary web address")
        left = until - time.monotonic()
        if left <= 0:
            raise NotRead("the site took too long")
        host = u.hostname.encode("idna").decode() if not u.hostname.isascii() else u.hostname
        line = _Pinned(host, port, _public(host, port), u.scheme == "https", min(left, 6))
        try:
            line.request("GET", (u.path or "/") + (f"?{u.query}" if u.query else ""), headers={"User-Agent": AGENT, "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9", "Accept-Language": "en", "Accept-Encoding": "gzip", "Connection": "close"})
            r = line.getresponse()
            if r.status in (301, 302, 303, 307, 308) and r.getheader("Location"):
                url = urljoin(url, r.getheader("Location"))
                continue
            if r.status in (401, 402, 403, 406, 429, 451):
                raise NotRead("the site won’t let me read it")
            if r.status in (404, 410):
                raise NotRead("the page isn’t there any more")
            if r.status != 200:
                raise NotRead(f"the site answered with an error, {r.status}")
            kind = (r.getheader("Content-Type") or "text/html").lower()
            if not re.search(kinds, kind):
                raise NotRead("it isn’t a page with text")
            body, size = [], 0
            while part := r.read(65_536):
                size += len(part)
                if size > most:
                    raise NotRead("the page is too big")
                if time.monotonic() > until:
                    raise NotRead("the site took too long")
                body.append(part)
            data = b"".join(body)
            if (r.getheader("Content-Encoding") or "").lower() == "gzip":
                data = unpacked(data, most)
        except NotRead:
            raise
        except (TimeoutError, socket.timeout):
            raise NotRead("the site took too long") from None
        except (OSError, http.client.HTTPException, zlib.error, ValueError):
            raise NotRead("the site didn’t answer properly") from None
        finally:
            line.close()
        named = re.search(r"charset=[\"']?([\w-]+)", kind) or re.search(r"<meta[^>]+charset=[\"']?([\w-]+)", data[:3000].decode("latin-1"), re.I)
        try:
            return url, data.decode(named[1] if named else "utf-8", "replace")
        except LookupError:
            return url, data.decode("utf-8", "replace")
    raise NotRead("the site keeps sending me somewhere else")


def unpacked(data: bytes, most: int) -> bytes:
    """Unpacked only up to the same size, so a small answer can't grow into a huge one."""
    d = zlib.decompressobj(16 + zlib.MAX_WBITS)
    out = d.decompress(data, most + 1)
    if len(out) > most:
        raise NotRead("the page is too big")
    return out


SKIP = {"script", "style", "noscript", "nav", "footer", "aside", "form", "header", "figure", "button", "svg", "template", "iframe", "select", "menu", "dialog"}
SINGLE = {"br", "img", "meta", "link", "input", "hr", "source", "wbr", "area", "base", "col", "embed", "track", "param"}
BLOCKS = {"p", "h2", "h3", "h4", "li", "blockquote"}


class _Words(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.open: List[str] = []
        self.meta: Dict[str, str] = {}
        self.title, self.data, self.feeds, self.links = "", [], [], []
        self.now: Optional[List[Any]] = None  # [in an article, is a paragraph, text]
        self.blocks: List[Tuple[bool, bool, str]] = []
        self._json: Optional[str] = None
        self._link: Optional[List[str]] = None

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag == "meta":
            name = (a.get("property") or a.get("name") or a.get("itemprop") or "").lower()
            if name and a.get("content"):
                self.meta.setdefault(name, a["content"])
        if tag == "link" and "alternate" in a.get("rel", "") and re.search(r"rss|atom", a.get("type", "")) and a.get("href"):
            self.feeds.append(a["href"])
        if tag in SINGLE:
            return
        if tag == "script" and "ld+json" in a.get("type", ""):
            self._json = ""
        if tag == "a" and a.get("href"):
            self._link = [a["href"], ""]
        hidden = "hidden" in a or a.get("aria-hidden") == "true" or re.search(r"display:\s*none", a.get("style", ""))
        self.open.append(tag if not hidden else "aside")
        if tag in BLOCKS and not any(t in SKIP for t in self.open):
            self._end()
            self.now = ["article" in self.open or "main" in self.open, tag in ("p", "blockquote"), ""]

    def handle_endtag(self, tag):
        if tag == "script" and self._json is not None:
            self.data.append(self._json)
            self._json = None
        if tag == "a" and self._link:
            self.links.append((self._link[0], " ".join(self._link[1].split())))
            self._link = None
        if tag in BLOCKS:
            self._end()
        for n in range(len(self.open) - 1, max(-1, len(self.open) - 12), -1):
            if self.open[n] == tag or (self.open[n] == "aside" and n == len(self.open) - 1):
                del self.open[n:]
                break

    def handle_data(self, data):
        if self._json is not None:
            self._json += data
        elif self.open and self.open[-1] == "title" and "svg" not in self.open:
            self.title += data
        else:
            if self._link:
                self._link[1] += data
            if self.now is not None and not any(t in SKIP for t in self.open):
                self.now[2] += data

    def _end(self):
        if self.now and (t := tidy(self.now[2])):
            self.blocks.append((self.now[0], self.now[1], t))
        self.now = None


def tidy(text: str) -> str:
    """Plain words: no markup, no invisible or steering characters."""
    return " ".join(re.sub(r"[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]", " ", html.unescape(text)).split())


def _stories(data: List[str]) -> List[Dict[str, Any]]:
    out, todo = [], []
    for d in data:
        try:
            todo.append(json.loads(d))
        except ValueError:
            pass
    for _ in range(400):
        if not todo:
            break
        x = todo.pop()
        if isinstance(x, list):
            todo += x[:60]
        elif isinstance(x, dict):
            kind = x.get("@type")
            if any("Article" in str(k) or k in ("Report", "BlogPosting") for k in (kind if isinstance(kind, list) else [kind])):
                out.append(x)
            todo += [v for v in x.values() if isinstance(v, (dict, list))][:40]
    return out


def words(page: str) -> Dict[str, Any]:
    """{title, site, day, text, why}: `why` says what is wrong with it, if something is."""
    w = _Words()
    try:
        w.feed(page)
        w.close()
    except (AssertionError, ValueError):
        pass
    w._end()
    story = next(iter(_stories(w.data)), {})
    inner = [b for b in w.blocks if b[0]]
    use = inner if sum(len(t.split()) for _, p, t in inner if p) >= ENOUGH else w.blocks
    kept, seen = [], set()
    for _, para, t in use:
        if t not in seen and (len(t.split()) >= 6 if para else 3 <= len(t.split()) <= 60):
            seen.add(t)
            kept.append((para, t))
    while kept and not kept[-1][0]:  # a list of other stories at the end
        kept.pop()
    text = "\n".join(t for _, t in kept)
    body = tidy(re.sub(r"<[^>]+>", " ", str(story.get("articleBody") or "")))
    if len(body.split()) > len(text.split()):
        text = body
    count, free = len(text.split()), str(story.get("isAccessibleForFree", "")).lower()
    wall = re.search(WALL, tidy(re.sub(r"(?s)<(script|style)\b.*?</\1>|<[^>]+>", " ", page))[:60_000], re.I)
    why = "it’s behind a paywall" if (free == "false" and count < 400) or (wall and count < 220) else "there’s too little text on the page" if count < ENOUGH else ""
    maker = story.get("publisher") if isinstance(story.get("publisher"), dict) else {}
    day = str(story.get("datePublished") or w.meta.get("article:published_time") or w.meta.get("date") or "")[:10]
    return {"title": tidy(w.meta.get("og:title") or str(story.get("headline") or "") or w.title)[:300], "site": tidy(w.meta.get("og:site_name") or str(maker.get("name") or ""))[:80], "day": day if re.fullmatch(r"\d{4}-\d\d-\d\d", day) else "", "text": text, "why": why, "feeds": w.feeds[:4], "links": w.links[:900]}


def article(url: str) -> Dict[str, Any]:
    """The whole way: fetched, read and checked. Raises NotRead when there isn't enough to go on."""
    end, page = fetch(url)
    got = words(page)
    if got["why"]:
        raise NotRead(got["why"])
    return {**got, "url": end, "site": got["site"] or re.sub(r"^www\.", "", urlsplit(end).hostname or "")}
