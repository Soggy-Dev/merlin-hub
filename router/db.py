"""The router's own database, data/merlin.db: SQLite in WAL mode. Only programs on Windows open it; the hub in Docker asks router/service.py instead, because WAL doesn't work across that border."""
import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS rounds (
  round_id TEXT PRIMARY KEY,
  mode TEXT NOT NULL CHECK(mode IN ('HUMAN_ROUND','LOCAL_BG','API_BG')),
  status TEXT NOT NULL CHECK(status IN ('ACTIVE','COMPLETED','ABORTED','PAUSED_CAP')),
  max_turns INTEGER NOT NULL DEFAULT 12, max_wall_sec INTEGER NOT NULL DEFAULT 1200,
  created_at TEXT NOT NULL, finished_at TEXT,
  turns_used INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS tasks (
  task_id TEXT PRIMARY KEY, round_id TEXT NOT NULL REFERENCES rounds(round_id),
  idempotency_key TEXT NOT NULL UNIQUE,
  tier INTEGER NOT NULL CHECK(tier IN (0,1,2)),
  tos_class TEXT NOT NULL CHECK(tos_class IN ('PERMITTED','GRAY','LOCAL_ONLY')),
  status TEXT NOT NULL CHECK(status IN ('QUEUED','LEASED','RUNNING','VERIFYING','DONE','WAITING_QUOTA','BLOCKED_DLP','FAILED')),
  owner_worker TEXT, lease_until TEXT, etag_version INTEGER NOT NULL DEFAULT 1,
  target_provider TEXT, prompt_path TEXT NOT NULL, output_path TEXT, retry_count INTEGER DEFAULT 0,
  -- below: more than the brief's table
  kind TEXT NOT NULL DEFAULT 'generate' CHECK(kind IN ('generate','audit')),
  engineering INTEGER NOT NULL DEFAULT 0,       -- drone, CAD, CFD: only the paid key or this PC
  export_controlled INTEGER NOT NULL DEFAULT 0, -- never leaves this PC
  untrusted INTEGER NOT NULL DEFAULT 0,         -- holds text from the web, mail or strangers
  critical INTEGER NOT NULL DEFAULT 0,          -- doesn't move to the local model at 70 percent
  needs_json TEXT NOT NULL DEFAULT '[]',        -- tasks that must be done first
  schema_path TEXT, executed_by TEXT, cost_usd REAL, label TEXT, note TEXT,
  not_before TEXT, created_at TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_tasks_claim ON tasks(status, tier, lease_until);
CREATE TABLE IF NOT EXISTS quota_windows (
  provider TEXT NOT NULL, window_type TEXT NOT NULL CHECK(window_type IN ('5HR','DAILY','WEEKLY')),
  window_start TEXT NOT NULL, est_tokens INTEGER NOT NULL DEFAULT 0, req_count INTEGER NOT NULL DEFAULT 0,
  est_pct REAL NOT NULL DEFAULT 0.0, cooldown_until TEXT, consec_429 INTEGER NOT NULL DEFAULT 0,
  failed_count INTEGER NOT NULL DEFAULT 0, halted INTEGER NOT NULL DEFAULT 0, -- halted: over 85 percent, until it is under 60
  told_pct REAL, told_until TEXT,               -- what the provider itself said, which wins over the estimate
  PRIMARY KEY (provider, window_type)
);
CREATE TABLE IF NOT EXISTS usage_events (provider TEXT NOT NULL, at TEXT NOT NULL, tokens INTEGER NOT NULL DEFAULT 0, cached INTEGER NOT NULL DEFAULT 0, test INTEGER NOT NULL DEFAULT 0); -- cached: how many of the tokens were read before; test: not one of the owner's own questions
CREATE TABLE IF NOT EXISTS grok_answers (asked TEXT PRIMARY KEY, at TEXT NOT NULL, answer_json TEXT NOT NULL); -- asked: a hash of the question. The same one again doesn't cost his free week anything
CREATE INDEX IF NOT EXISTS idx_usage ON usage_events(provider, at);
CREATE TABLE IF NOT EXISTS api_spend_ledger (
  spend_id INTEGER PRIMARY KEY AUTOINCREMENT, month_ym TEXT NOT NULL, provider TEXT NOT NULL,
  model TEXT NOT NULL, input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL,
  cost_usd REAL NOT NULL, created_at TEXT NOT NULL,
  micros INTEGER NOT NULL DEFAULT 0,            -- the same cost in millionths of a dollar: sums of these are exact
  state TEXT NOT NULL DEFAULT 'done' CHECK(state IN ('open','done','refused','unknown','before')),
  ref TEXT                                      -- the entry or task it was for
);
CREATE INDEX IF NOT EXISTS idx_spend_month ON api_spend_ledger(month_ym, provider);
CREATE TABLE IF NOT EXISTS audit_events (
  event_id INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT, event_type TEXT NOT NULL,
  payload_json TEXT NOT NULL, prev_hash TEXT NOT NULL, event_hash TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS gpu_state (
  one INTEGER PRIMARY KEY CHECK(one = 1), manual TEXT NOT NULL DEFAULT 'auto' CHECK(manual IN ('auto','paused')),
  busy_with TEXT NOT NULL DEFAULT '', busy_kind TEXT NOT NULL DEFAULT '', closed_at TEXT,
  holder TEXT, holder_until TEXT
);
INSERT OR IGNORE INTO gpu_state (one) VALUES (1);
"""


def now() -> datetime:
    return datetime.now(timezone.utc)


def stamp(at: Optional[datetime] = None) -> str:
    """UTC with a fixed length, so that text compares like time."""
    return (at or now()).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def when(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)


def google_time(at: datetime) -> datetime:
    """Google's clock, US Pacific time: its days and months are the ones that count for limits and bills. Worked out here, because Python on Windows has no time zones of its own."""
    at = at.astimezone(timezone.utc)
    sunday = lambda month, nth: 1 + (6 - datetime(at.year, month, 1).weekday()) % 7 + 7 * (nth - 1)  # noqa: E731
    summer = datetime(at.year, 3, sunday(3, 2), 10, tzinfo=timezone.utc) <= at < datetime(at.year, 11, sunday(11, 1), 9, tzinfo=timezone.utc)
    return at.astimezone(timezone(timedelta(hours=-7 if summer else -8)))


class Database:
    """Opens a connection per use, so that threads and programs never share one."""

    def __init__(self, file: Path | str):
        self.file = Path(file)
        self.file.parent.mkdir(parents=True, exist_ok=True)
        with self.open() as c:
            c.executescript("PRAGMA journal_mode = WAL;" + SCHEMA)
            there = [r["name"] for r in c.execute("PRAGMA table_info(usage_events)")]
            for name in ("cached", "test"):  # a database from before 2026-12-25
                if name not in there:
                    c.execute(f"ALTER TABLE usage_events ADD COLUMN {name} INTEGER NOT NULL DEFAULT 0")

    @contextmanager
    def open(self) -> Iterator[sqlite3.Connection]:
        c = sqlite3.connect(self.file, timeout=5, isolation_level=None)
        c.row_factory = sqlite3.Row
        try:
            c.executescript("PRAGMA foreign_keys = ON; PRAGMA busy_timeout = 5000;")
            yield c
        finally:
            c.close()

    @contextmanager
    def change(self) -> Iterator[sqlite3.Connection]:
        """One piece of work that happens whole or not at all. It takes the write lock at once, so what it read can't change under it."""
        with self.open() as c:
            c.execute("BEGIN IMMEDIATE")
            try:
                yield c
            except BaseException:
                c.execute("ROLLBACK")
                raise
            c.execute("COMMIT")

    def event(self, kind: str, task_id: Optional[str] = None, **payload: Any) -> None:
        """Adds a line to the log. Each holds the hash of the one before, so a changed or missing line shows. Never put a prompt, an answer or a finding's text in it."""
        with self.change() as c:
            write_event(c, kind, task_id, payload)

    def chain_ok(self) -> bool:
        with self.open() as c:
            before = "0" * 64
            for r in c.execute("SELECT * FROM audit_events ORDER BY event_id"):
                if r["prev_hash"] != before or r["event_hash"] != _hash(before, r["task_id"], r["event_type"], r["payload_json"], r["created_at"]):
                    return False
                before = r["event_hash"]
        return True


def _hash(before: str, task_id: Optional[str], kind: str, payload: str, at: str) -> str:
    return hashlib.sha256("\x1f".join([before, task_id or "", kind, payload, at]).encode()).hexdigest()


def write_event(c: sqlite3.Connection, kind: str, task_id: Optional[str], payload: Dict[str, Any]) -> None:
    """The same inside a change that is already open."""
    last = c.execute("SELECT event_hash FROM audit_events ORDER BY event_id DESC LIMIT 1").fetchone()
    before, at, said = last[0] if last else "0" * 64, stamp(), json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    c.execute("INSERT INTO audit_events (task_id, event_type, payload_json, prev_hash, event_hash, created_at) VALUES (?,?,?,?,?,?)", (task_id, kind, said, before, _hash(before, task_id, kind, said, at), at))
