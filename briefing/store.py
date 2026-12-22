"""The cache: what each source said last, what was already summarized, and the briefs. One SQLite file."""
import json
import re
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

KEEP_DAYS = 60
SCHEMA = """
CREATE TABLE IF NOT EXISTS items (source TEXT, id TEXT, title TEXT, text TEXT, url TEXT, at REAL, extra TEXT, seen REAL, first REAL, line TEXT, keep INTEGER, PRIMARY KEY (source, id));
CREATE TABLE IF NOT EXISTS sources (name TEXT PRIMARY KEY, ok REAL, tried REAL, fails INTEGER DEFAULT 0, error TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS briefs (day TEXT PRIMARY KEY, made REAL, body TEXT);
CREATE VIRTUAL TABLE IF NOT EXISTS words USING fts5(source UNINDEXED, id UNINDEXED, title, text, tokenize = 'porter unicode61');
"""


class Store:
    def __init__(self, file: Path):
        self.file = Path(file)
        self.file.parent.mkdir(parents=True, exist_ok=True)
        with self.open() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def open(self):
        db = sqlite3.connect(self.file, timeout=20)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def put(self, source: str, items: Iterable[Dict[str, Any]], replace: bool) -> int:
        """Saves what a source returned. `replace`: it returned everything there is, so what is missing now is over."""
        now, n = time.time(), 0
        with self.open() as db:
            for i in items:
                n += 1
                row = (source, str(i["id"]), i["title"], i.get("text", ""), i.get("url", ""), i.get("at"), json.dumps(i.get("extra") or {}), now)
                old = db.execute("SELECT title, text FROM items WHERE source=? AND id=?", row[:2]).fetchone()
                db.execute("INSERT INTO items (source,id,title,text,url,at,extra,seen,first) VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(source,id) DO UPDATE SET title=excluded.title, text=excluded.text, url=excluded.url, at=excluded.at, extra=excluded.extra, seen=excluded.seen", (*row, now))
                if old is None or (old["title"], old["text"]) != (row[2], row[3]):
                    db.execute("DELETE FROM words WHERE source=? AND id=?", row[:2])
                    db.execute("INSERT INTO words (source,id,title,text) VALUES (?,?,?,?)", row[:4])
            db.execute("DELETE FROM items WHERE source=? AND seen<?" if replace else "DELETE FROM items WHERE source=? AND first<?", (source, now if replace else now - KEEP_DAYS * 86400))
            db.execute("DELETE FROM words WHERE source=? AND id NOT IN (SELECT id FROM items WHERE source=?)", (source, source))
            db.execute("INSERT INTO sources (name,ok,tried) VALUES (?,?,?) ON CONFLICT(name) DO UPDATE SET ok=excluded.ok, tried=excluded.tried, fails=0, error=''", (source, now, now))
        return n

    def failed(self, source: str, why: str) -> None:
        with self.open() as db:
            db.execute("INSERT INTO sources (name,tried,fails,error) VALUES (?,?,1,?) ON CONFLICT(name) DO UPDATE SET tried=excluded.tried, fails=fails+1, error=excluded.error", (source, time.time(), why[:300]))

    def state(self) -> Dict[str, Dict[str, Any]]:
        with self.open() as db:
            return {r["name"]: dict(r) for r in db.execute("SELECT * FROM sources")}

    def items(self, source: str, since: float = 0, most: int = 200) -> List[Dict[str, Any]]:
        with self.open() as db:
            return [self._item(r) for r in db.execute("SELECT * FROM items WHERE source=? AND first>=? ORDER BY COALESCE(at, first) DESC LIMIT ?", (source, since, most))]

    def unread(self, sources: Iterable[str], most: int) -> List[Dict[str, Any]]:
        names = list(sources)
        with self.open() as db:
            return [self._item(r) for r in db.execute(f"SELECT * FROM items WHERE line IS NULL AND source IN ({','.join('?' * len(names))}) ORDER BY COALESCE(at, first) DESC LIMIT ?", (*names, most))]

    def summarized(self, source: str, item: str, line: str, keep: Any) -> None:
        with self.open() as db:
            # keep is None when the model didn't say; the item then stays in
            db.execute("UPDATE items SET line=?, keep=? WHERE source=? AND id=?", (line, int(keep) if isinstance(keep, bool) else None, source, item))

    def find(self, question: str, most: int, sources: Optional[Iterable[str]] = None) -> List[Dict[str, Any]]:
        """The notes that fit the words of a question best. Rare words count for more than common ones."""
        words = [w for w in dict.fromkeys(re.findall(r"[^\W_]{2,}", question.lower())) if w not in STOP][:24]
        if not words:
            return []
        with self.open() as db:
            rows = db.execute("SELECT i.* FROM words w JOIN items i ON i.source=w.source AND i.id=w.id WHERE words MATCH ? ORDER BY bm25(words, 0, 0, 4.0, 1.0) LIMIT ?", (" OR ".join(f'"{w}"' for w in words), most * 3)).fetchall()
        allowed = set(sources) if sources is not None else None
        return [self._item(r) for r in rows if allowed is None or r["source"] in allowed][:most]

    def brief(self, day: str) -> Optional[Dict[str, Any]]:
        with self.open() as db:
            r = db.execute("SELECT * FROM briefs WHERE day=?", (day,)).fetchone()
        return {"made": r["made"], **json.loads(r["body"])} if r else None

    def save_brief(self, day: str, body: Dict[str, Any]) -> None:
        with self.open() as db:
            db.execute("INSERT INTO briefs VALUES (?,?,?) ON CONFLICT(day) DO UPDATE SET made=excluded.made, body=excluded.body", (day, time.time(), json.dumps(body)))

    @staticmethod
    def _item(r: sqlite3.Row) -> Dict[str, Any]:
        return {**dict(r), "extra": json.loads(r["extra"] or "{}")}


STOP = set("a an the and or of for to in on at by is are was were be been do does did have has had i me my we you your it its this that these those what which who when where why how any some with from about can could should would will there tell show give please merlin".split())
