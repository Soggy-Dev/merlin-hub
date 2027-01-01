import json
import math
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import BigInteger, Boolean, Column, DateTime, Integer, String, Text, create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker

import agents
import details
import rating
import routing
import topics

DATABASE_URL = os.getenv("DATABASE_URL", "")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is not set. docker-compose.yml builds it from POSTGRES_PASSWORD in .env.")

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def finite(value: Any) -> Any:
    """The same without NaN and Infinity, which are no JSON: an empty cell of a CSV becomes null. Postgres and browsers refuse a whole text over one of them."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {k: finite(v) for k, v in value.items()}
    return [finite(v) for v in value] if isinstance(value, (list, tuple)) else value


def _json(value: Any) -> str:
    return json.dumps(finite(value), allow_nan=False)


def _dicts(rows: Any) -> List[Dict[str, Any]]:
    """Every row that can be read. One that can't is named in the log and left out, so it never takes the others with it."""
    out = []
    for r in rows:
        try:
            out.append(r.to_dict())
        except Exception as exc:
            print(f"[db] entry {r.id} can't be read and was left out: {type(exc).__name__}: {exc}", flush=True)
    return out


# Statuses that mean "no LLM audit has happened for this row" (so it is never used as trend context).
UNAUDITED_STATUSES = ("AUDIT_DEFERRED", "AUDIT_SKIPPED", "PENDING")


# Models that have since been taken out of the audits because they are too light for it. What they checked is marked as a light check.
LIGHT_MODELS = ("gemini-3.1-flash-lite", "gemma-4-26b", "gemma-4-31b")


def noted_model(summary: Optional[str]) -> str:
    """Audits from before the model was kept say it in their summary when a fallback did them."""
    found = re.search(r"\(Audited by fallback model ([\w.:/-]+?)\.?[ )]", summary or "")
    return found[1] if found else ""


class SubmissionRow(Base):
    __tablename__ = "submissions"

    id = Column(String(32), primary_key=True, index=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
    source_agent = Column(String(32), nullable=False, index=True)  # an ID from agents.json
    domain = Column(String(32), nullable=False, index=True)  # a topic from topics.json
    title = Column(String(256), nullable=False)
    summary = Column(Text, default="")
    local_visual_notes = Column(Text, default="")
    triage_warning = Column(Text, default="")  # set when the local model failed and keywords were used instead
    source_notice = Column(Text, default="")  # why everything in this entry is unverified, e.g. its agent reads posts on X
    audit_status = Column(String(32), default="PENDING")  # VERIFIED, MISMATCH_DETECTED, DISCREPANCY_FOUND, PENDING
    audit_model = Column(String(128), nullable=False, default="", server_default="")  # which model did the audit; empty: none yet, or from before this was kept
    audit_tries_json = Column(Text, default="[]")  # the models that were asked and did not answer, each with its error
    audit_route = Column(String(8), nullable=False, default="", server_default="")  # which key it may go to, see routing.py; empty: not decided yet
    opinions_json = Column(Text, default="[]")  # second opinions the owner asked for: by, model, seconds, text, at
    audit_note = Column(Text, default="")  # why the last try was put off, for an entry that keeps an earlier audit
    audit_ask_micros = Column(BigInteger, nullable=False, default=0, server_default="0")  # waits for the owner's OK: the most it could cost, in millionths of a dollar
    audit_ask_best = Column(Boolean, nullable=False, default=False, server_default="false")  # that OK is for an audit with Neon
    audit_cost_micros = Column(BigInteger, nullable=False, default=0, server_default="0")  # what this audit cost on the paid key
    unconfirmed_json = Column(Text, default="[]")  # what the audit could not confirm
    auto_state = Column(String(8), nullable=False, default="", server_default="")  # auto-audit: waiting, retry or done; empty: it never audits this one
    auto_after = Column(DateTime(timezone=True))  # not before this moment
    export_state = Column(String(10), nullable=False, default="", server_default="")  # export control: held (waits for the owner), cleared or controlled (never leaves this PC); empty: nothing to ask
    export_words = Column(Text, default="")  # why it is held
    executive_summary = Column(Text, default="")
    metrics_json = Column(Text, default="[]")
    discrepancies_json = Column(Text, default="[]")
    trends_json = Column(Text, default="[]")
    next_steps_json = Column(Text, default="[]")
    python_verification_output = Column(Text, default="")
    plotly_chart_json = Column(Text, default="null")
    images_json = Column(Text, default="[]")
    files_json = Column(Text, default="[]")
    archived = Column(Boolean, nullable=False, default=False, server_default="false")
    is_test = Column(Boolean, nullable=False, default=False, server_default="false")
    is_baseline = Column(Boolean, nullable=False, default=False, server_default="false")  # one per domain
    content_hash = Column(String(64), index=True)  # duplicate-drop detection
    artifacts_json = Column(Text, default="[]")  # [{name, size_bytes, sha256, uri, kind}] for every stored file
    context_json = Column(Text, default="{}")  # CSV stats + text excerpts, kept so an audit can be re-run later
    details_json = Column(Text, default="{}")  # the optional parts the sender gave, see details.py
    rating = Column(String(16), nullable=False, default="", server_default="")  # needs_you, result or noise; empty: not rated yet
    rated_by = Column(String(8), nullable=False, default="", server_default="")  # rule, gemma or you
    short_title = Column(String(80), nullable=False, default="", server_default="")
    preview = Column(Text, default="")
    asks = Column(Text, default="")  # what the entry waits for the owner to do
    why = Column(Text, default="")  # the reason for the rating, in plain words
    on_board = Column(Boolean, nullable=False, default=False, server_default="false")  # moved from the orb to the Great Board
    doubts_json = Column(Text, default="[]")  # per discrepancy: what it rests on, and whether it could be intentional
    never_came_json = Column(Text, default="[]")  # names of files that the sender wanted to send along and that didn't arrive, see missing.py
    deleted_at = Column(DateTime(timezone=True))  # in the trash since then; removed for good after TRASH_DAYS

    def words(self) -> str:
        """All its words and those of its files."""
        return "\n".join(filter(None, [self.title, self.summary, self.local_visual_notes, self.metrics_json, self.files_json, self.details_json, self.context_json]))

    def to_dict(self) -> Dict[str, Any]:
        given = json.loads(self.details_json or "{}")
        model = self.audit_model or noted_model(self.executive_summary)
        words = self.words()
        export = export_of(self.domain, self.export_state)
        waits = export == "held" and not self.archived
        return {
            "export_state": export,
            "export_topic": self.domain in _export_topics,  # its whole project is export controlled
            "export_words": self.export_words or "" if export == "held" else "",
            "details": given,
            "worked_out": details.worked_out(given),
            "rating": "needs_you" if waits else self.rating or "",
            "rated_by": self.rated_by or "",
            "short_title": self.short_title or rating.short_title("", self.title),
            "preview": self.preview or "",
            "asks": "Say whether it is export controlled" if waits else self.asks or "",
            "why": f"It mentions {self.export_words}. Until you say, no cloud model sees it." if waits else self.why or "",
            "on_board": bool(self.on_board),
            "doubts": json.loads(self.doubts_json or "[]"),
            "deleted_at": self.deleted_at.isoformat() if self.deleted_at else None,
            "id": self.id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "source_agent": self.source_agent,
            "domain": self.domain,
            "title": self.title,
            "summary": self.summary,
            "local_visual_notes": self.local_visual_notes,
            "triage_warning": self.triage_warning or "",
            "source_notice": self.source_notice or "",
            "audit_status": self.audit_status,
            "audit_model": model,
            "audit_light": model.startswith(LIGHT_MODELS) and self.audit_status not in UNAUDITED_STATUSES,
            "audit_route": routing.by_code(self.domain, words) or self.audit_route or "",
            "audit_note": self.audit_note or "",
            "opinions": json.loads(self.opinions_json or "[]"),
            "audit_ask_usd": (self.audit_ask_micros or 0) / 1e6,
            "audit_ask_neon": bool(self.audit_ask_best),
            "audit_cost_usd": (self.audit_cost_micros or 0) / 1e6,
            "unconfirmed": json.loads(self.unconfirmed_json or "[]"),
            "auto_state": self.auto_state or "",
            "audit_tries": json.loads(self.audit_tries_json or "[]"),
            "executive_summary": self.executive_summary,
            "metrics": json.loads(self.metrics_json or "[]"),
            "discrepancies": json.loads(self.discrepancies_json or "[]"),
            "trends": json.loads(self.trends_json or "[]"),
            "next_steps": json.loads(self.next_steps_json or "[]"),
            "python_verification_output": self.python_verification_output,
            "plotly_chart": json.loads(self.plotly_chart_json or "null"),
            "images": json.loads(self.images_json or "[]"),
            "files": json.loads(self.files_json or "[]"),
            "artifacts": json.loads(self.artifacts_json or "[]"),
            "archived": self.archived,
            "is_test": self.is_test,
            "is_baseline": self.is_baseline,
        }


class ExportTopicRow(Base):
    """A project (a topic of topics.json) whose work is all export controlled. No rows: none is."""

    __tablename__ = "export_topics"

    topic = Column(String(32), primary_key=True)
    since = Column(DateTime(timezone=True), nullable=False)


_export_topics: set = set()  # the same, read once and kept up to date: there is one backend
HOLD = "*"  # not a topic: a row with this name means that new entries which mention export control wait for the owner. Off unless they switch it on
_hold = False


def export_of(topic: str, state: Optional[str]) -> str:
    """What holds for an entry: its project's switch goes before its own."""
    return "controlled" if topic in _export_topics else state or ""


def export_topics() -> List[str]:
    return sorted(_export_topics)


def set_export_topic(topic: str, on: bool) -> List[str]:
    db = SessionLocal()
    try:
        row = db.get(ExportTopicRow, topic)
        if on and not row:
            db.add(ExportTopicRow(topic=topic, since=datetime.now(timezone.utc)))
        elif row and not on:
            db.delete(row)
        db.commit()
    finally:
        db.close()
    (_export_topics.add if on else _export_topics.discard)(topic)
    return export_topics()


def export_hold() -> bool:
    return _hold


def set_export_hold(on: bool) -> bool:
    global _hold
    db = SessionLocal()
    try:
        row = db.get(ExportTopicRow, HOLD)
        if on and not row:
            db.add(ExportTopicRow(topic=HOLD, since=datetime.now(timezone.utc)))
        elif row and not on:
            db.delete(row)
        db.commit()
    finally:
        db.close()
    _hold = on
    return on


def export_mentions(text: str) -> List[str]:
    """The words that make an entry wait for the owner. None while they have that switched off."""
    return routing.mentions_export(text) if _hold else []


def read_export_topics() -> None:
    global _hold
    db = SessionLocal()
    try:
        on = {r.topic for r in db.query(ExportTopicRow).all()}
        _hold = HOLD in on
        _export_topics.clear()
        _export_topics.update(on - {HOLD})
    finally:
        db.close()


def set_export(sub_id: str, state: str, words: str = "") -> Optional[Dict[str, Any]]:
    """held, cleared, controlled, or empty for nothing."""
    db = SessionLocal()
    try:
        row = db.query(SubmissionRow).filter(SubmissionRow.id == sub_id).with_for_update().first()
        if not row:
            return None
        row.export_state, row.export_words = state, words or row.export_words or ""
        db.commit()
        db.refresh(row)
        return row.to_dict()
    finally:
        db.close()


_TEST_TITLE = re.compile(r"^\s*\[(test|smoke)\]|\bsmoke[ _-]?test\b", re.IGNORECASE)


def looks_like_test(title: str) -> bool:
    """Titles that follow the test/smoke conventions are tagged is_test automatically."""
    return bool(_TEST_TITLE.search(title or ""))


class HandoffRow(Base):
    """A release hand-off between agents: what was built (commit + manifest hash) and which agents acknowledged it."""

    __tablename__ = "handoffs"

    id = Column(String(32), primary_key=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
    division = Column(String(32), nullable=False, index=True)
    title = Column(String(256), nullable=False)
    summary = Column(Text, default="")
    commit_sha = Column(String(64), nullable=False)
    manifest_sha256 = Column(String(64), nullable=False)
    artifacts_json = Column(Text, default="[]")  # metadata only: [{name, sha256, size_bytes, uri}]
    acks_json = Column(Text, default="[]")
    revision = Column(String(64))
    run_id = Column(String(64))
    iteration_id = Column(String(128))
    manifest_uri = Column(Text)
    submission_id = Column(String(32))
    is_test = Column(Boolean, nullable=False, default=False, server_default="false")
    is_active = Column(Boolean, nullable=False, default=False, server_default="false")  # at most one per division

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "division": self.division,
            "title": self.title,
            "summary": self.summary,
            "commit_sha": self.commit_sha,
            "manifest_sha256": self.manifest_sha256,
            "artifacts": json.loads(self.artifacts_json or "[]"),
            "acks": json.loads(self.acks_json or "[]"),
            "revision": self.revision,
            "run_id": self.run_id,
            "iteration_id": self.iteration_id,
            "manifest_uri": self.manifest_uri,
            "submission_id": self.submission_id,
            "is_test": self.is_test,
            "is_active": self.is_active,
        }


class ModelCallRow(Base):
    """Requests sent to one model on one Google day (midnight to midnight, Pacific time), see usage.py."""

    __tablename__ = "model_calls"

    day = Column(String(10), primary_key=True)
    model = Column(String(128), primary_key=True)
    calls = Column(Integer, nullable=False, default=0, server_default="0")  # every request, also failed ones and retries
    failed = Column(Integer, nullable=False, default=0, server_default="0")  # how many of them failed


class AuditSpendRow(Base):
    """One request on the paid key: first the most it can cost, then what it did cost. See spend.py."""

    __tablename__ = "audit_spend"

    id = Column(Integer, primary_key=True, autoincrement=True)
    month = Column(String(7), nullable=False, index=True)  # Pacific time, as Google bills
    at = Column(DateTime(timezone=True), nullable=False)
    submission_id = Column(String(32), nullable=False, index=True)
    model = Column(String(128), nullable=False)
    micros = Column(BigInteger, nullable=False)  # millionths of a dollar
    tokens_in = Column(Integer)
    tokens_out = Column(Integer)  # with what it thought
    state = Column(String(8), nullable=False)  # open, done, refused, or unknown when nobody can say what was billed


class ReplyRow(Base):
    """What the owner answers to the sender of an entry. Only approved text is ever stored: a draft stays in the page it is written in."""

    __tablename__ = "replies"

    id = Column(String(32), primary_key=True)
    submission_id = Column(String(32), nullable=False, index=True)
    agent = Column(String(32), nullable=False, index=True)  # who it is for: the entry's sender when it was approved
    text = Column(Text, nullable=False)
    approved_at = Column(DateTime(timezone=True), nullable=False)
    picked_up_at = Column(DateTime(timezone=True))  # when its agent said that it has it

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "submission_id": self.submission_id,
            "status": "picked_up" if self.picked_up_at else "approved",
            "text": self.text,
            "approved_at": self.approved_at.isoformat(),
            "picked_up_at": self.picked_up_at.isoformat() if self.picked_up_at else None,
        }


class UploadRow(Base):
    """One large file on its way to an entry, and once its status is "done" the record of it there. See big_files.py."""

    __tablename__ = "uploads"

    id = Column(String(32), primary_key=True)
    token_hash = Column(String(64), nullable=False, unique=True)  # the link itself is never stored
    submission_id = Column(String(32), nullable=False, index=True)
    agent = Column(String(32), nullable=False)
    name = Column(String(255), nullable=False)  # as it was sent; on the disk it has a plainer one
    size_bytes = Column(BigInteger, nullable=False)  # size and hash as announced
    sha256 = Column(String(64), nullable=False)
    received = Column(BigInteger, nullable=False, default=0)  # up to the last good chunk
    status = Column(String(8), nullable=False, index=True)  # open, done, failed or expired
    created_at = Column(DateTime(timezone=True), nullable=False)
    last_at = Column(DateTime(timezone=True), nullable=False)  # when something last arrived
    uri = Column(Text)
    error = Column(Text)


def init_db():
    Base.metadata.create_all(bind=engine)
    # create_all never alters an existing table, so add newer columns here.
    with engine.begin() as conn:
        for column in ("archived", "is_test", "is_baseline"):
            conn.execute(text(f"ALTER TABLE submissions ADD COLUMN IF NOT EXISTS {column} BOOLEAN NOT NULL DEFAULT FALSE"))
        conn.execute(text("ALTER TABLE submissions ADD COLUMN IF NOT EXISTS content_hash VARCHAR(64)"))
        conn.execute(text("ALTER TABLE submissions ADD COLUMN IF NOT EXISTS context_json TEXT DEFAULT '{}'"))
        conn.execute(text("ALTER TABLE submissions ADD COLUMN IF NOT EXISTS triage_warning TEXT DEFAULT ''"))
        conn.execute(text("ALTER TABLE submissions ADD COLUMN IF NOT EXISTS source_notice TEXT DEFAULT ''"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_submissions_content_hash ON submissions (content_hash)"))
        for column, kind in (
            ("details_json", "TEXT DEFAULT '{}'"),
            ("rating", "VARCHAR(16) NOT NULL DEFAULT ''"),
            ("rated_by", "VARCHAR(8) NOT NULL DEFAULT ''"),
            ("short_title", "VARCHAR(80) NOT NULL DEFAULT ''"),
            ("preview", "TEXT DEFAULT ''"),
            ("asks", "TEXT DEFAULT ''"),
            ("why", "TEXT DEFAULT ''"),
            ("deleted_at", "TIMESTAMPTZ"),
            ("on_board", "BOOLEAN NOT NULL DEFAULT FALSE"),
            ("doubts_json", "TEXT DEFAULT '[]'"),
            ("audit_model", "VARCHAR(128) NOT NULL DEFAULT ''"),
            ("audit_tries_json", "TEXT DEFAULT '[]'"),
            ("audit_route", "VARCHAR(8) NOT NULL DEFAULT ''"),
            ("audit_note", "TEXT DEFAULT ''"),
            ("opinions_json", "TEXT DEFAULT '[]'"),
            ("audit_ask_micros", "BIGINT NOT NULL DEFAULT 0"),
            ("audit_ask_best", "BOOLEAN NOT NULL DEFAULT FALSE"),
            ("audit_cost_micros", "BIGINT NOT NULL DEFAULT 0"),
            ("unconfirmed_json", "TEXT DEFAULT '[]'"),
            ("auto_state", "VARCHAR(8) NOT NULL DEFAULT ''"),
            ("auto_after", "TIMESTAMPTZ"),
            ("export_state", "VARCHAR(10) NOT NULL DEFAULT ''"),
            ("export_words", "TEXT DEFAULT ''"),
            ("never_came_json", "TEXT DEFAULT '[]'"),
        ):
            conn.execute(text(f"ALTER TABLE submissions ADD COLUMN IF NOT EXISTS {column} {kind}"))
        conn.execute(text("ALTER TABLE submissions ADD COLUMN IF NOT EXISTS artifacts_json TEXT DEFAULT '[]'"))
        conn.execute(text("ALTER TABLE uploads ALTER COLUMN name TYPE VARCHAR(255)"))
        for column, kind in (
            ("revision", "VARCHAR(64)"),
            ("run_id", "VARCHAR(64)"),
            ("iteration_id", "VARCHAR(128)"),
            ("manifest_uri", "TEXT"),
            ("submission_id", "VARCHAR(32)"),
            ("is_test", "BOOLEAN NOT NULL DEFAULT FALSE"),
        ):
            conn.execute(text(f"ALTER TABLE handoffs ADD COLUMN IF NOT EXISTS {column} {kind}"))
        had_active = conn.execute(
            text("SELECT 1 FROM information_schema.columns WHERE table_name = 'handoffs' AND column_name = 'is_active'")
        ).first()
        if not had_active:  # first upgrade: the newest hand-off per division was the current one until now
            conn.execute(text("ALTER TABLE handoffs ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT FALSE"))
            conn.execute(
                text(
                    "UPDATE handoffs SET is_active = TRUE WHERE id IN "
                    "(SELECT DISTINCT ON (division) id FROM handoffs ORDER BY division, created_at DESC)"
                )
            )
        conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ux_handoffs_active ON handoffs (division) WHERE is_active"))
        conn.execute(
            text("CREATE UNIQUE INDEX IF NOT EXISTS ux_handoffs_run ON handoffs (revision, run_id) WHERE revision IS NOT NULL")
        )
        _mend_numbers(conn)
        _rename_older_topics(conn)
    read_export_topics()


def _mend_numbers(conn) -> None:
    """Takes NaN and Infinity out of what was stored before finite() did that on the way in. Nothing else in the text changes."""
    for column in ("context_json", "metrics_json", "details_json", "plotly_chart_json"):
        for sub_id, kept in conn.execute(text(f"SELECT id, {column} FROM submissions WHERE {column} ~ '(NaN|Infinity)'")).all():
            try:
                mended = _json(json.loads(kept))
            except ValueError:
                print(f"[db] entry {sub_id}: its {column} can't be read, so it stays as it is", flush=True)
                continue
            if mended != kept:
                conn.execute(text(f"UPDATE submissions SET {column} = :kept WHERE id = :id"), {"kept": mended, "id": sub_id})
                print(f"[db] entry {sub_id}: invalid numbers in its {column} are empty now", flush=True)


def _context(kept: Optional[str]) -> Dict[str, Any]:
    """What is kept beside an entry; empty when it can't be read."""
    try:
        found = json.loads(kept or "{}")
    except ValueError:
        return {}
    return found if isinstance(found, dict) else {}


def _rename_older_topics(conn) -> None:
    """Moves everything filed under a name that topics.json lists as older. The old name stays with the entry."""
    for old, new in topics.OLDER.items():
        names = {"old": old, "new": new}
        for sub_id, kept in conn.execute(text("SELECT id, context_json FROM submissions WHERE domain = :old"), {"old": old}).all():
            context = {**_context(kept), "division_by": "older name", "older_name": old}  # one by one: what can't be read stops nothing
            conn.execute(text("UPDATE submissions SET domain = :new, context_json = :context WHERE id = :id"), {"new": new, "context": _json(context), "id": sub_id})
        conn.execute(  # at most one hand-off per topic is active
            text("UPDATE handoffs SET is_active = FALSE WHERE division = :old AND is_active AND EXISTS (SELECT 1 FROM handoffs h WHERE h.division = :new AND h.is_active)"),
            names,
        )
        conn.execute(text("UPDATE handoffs SET division = :new WHERE division = :old"), names)


def list_unsorted(limit: int = 200) -> List[Dict[str, Any]]:
    """Entries whose topic nobody has really chosen yet, newest first. Tests and baselines stay where they are."""
    db = SessionLocal()
    try:
        kept = SubmissionRow.context_json
        q = db.query(SubmissionRow).filter(SubmissionRow.deleted_at.is_(None), SubmissionRow.is_test.is_(False), SubmissionRow.is_baseline.is_(False))
        q = q.filter(kept.contains('"division_by": "older name"') | kept.contains('"division_by": "keywords"'))  # as text: Postgres would refuse the whole list over one bad entry
        rows = [r for r in q.order_by(SubmissionRow.created_at.desc()).all() if _context(r.context_json).get("division_by") in ("older name", "keywords")]
        return _dicts(rows[:limit])
    finally:
        db.close()


def set_topic(sub_id: str, topic: str, chosen_by: str) -> Optional[Dict[str, Any]]:
    """Files an entry under another topic. A baseline that moves to a topic with its own baseline stops being one."""
    db = SessionLocal()
    try:
        row = db.query(SubmissionRow).filter(SubmissionRow.id == sub_id).with_for_update().first()
        if not row:
            return None
        if row.is_baseline and row.domain != topic:
            row.is_baseline = not db.query(SubmissionRow).filter(SubmissionRow.domain == topic, SubmissionRow.is_baseline.is_(True)).first()
        row.domain = topic
        row.context_json = _json({**_context(row.context_json), "division_by": chosen_by})
        db.commit()
        db.refresh(row)
        return row.to_dict()
    finally:
        db.close()


def note_never_came(sub_id: str, names: List[str]) -> None:
    """Files that the sender wanted to send along and that didn't arrive. Once one is there, missing.py no longer names it."""
    db = SessionLocal()
    try:
        row = db.query(SubmissionRow).filter(SubmissionRow.id == sub_id).with_for_update().first()
        if row and names:
            row.never_came_json = _json(list(dict.fromkeys([*json.loads(row.never_came_json or "[]"), *names]))[:50])
            db.commit()
    finally:
        db.close()


def list_unrated(limit: int = 200) -> List[Dict[str, Any]]:
    """Active entries without a rating or a preview, newest first."""
    db = SessionLocal()
    try:
        q = db.query(SubmissionRow).filter(SubmissionRow.deleted_at.is_(None), SubmissionRow.archived.is_(False))
        q = q.filter((SubmissionRow.rated_by == "") | (SubmissionRow.short_title == ""))
        return _dicts(q.order_by(SubmissionRow.created_at.desc()).limit(limit).all())
    finally:
        db.close()


def list_later(entry: Dict[str, Any], limit: int = 200) -> List[Dict[str, Any]]:
    """Entries that came after this one, newest first, without tests. Archived ones count: what they settled stays settled."""
    db = SessionLocal()
    try:
        q = db.query(SubmissionRow).filter(SubmissionRow.deleted_at.is_(None), SubmissionRow.is_test.is_(False), SubmissionRow.id != entry["id"])
        q = q.filter(SubmissionRow.created_at > datetime.fromisoformat(entry["created_at"]))
        return _dicts(q.order_by(SubmissionRow.created_at.desc()).limit(limit).all())
    finally:
        db.close()


def list_waiting(limit: int = 40) -> List[Dict[str, Any]]:
    """Active entries that the local model found to wait for the owner."""
    db = SessionLocal()
    try:
        q = db.query(SubmissionRow).filter(SubmissionRow.deleted_at.is_(None), SubmissionRow.archived.is_(False), SubmissionRow.rating == "needs_you", SubmissionRow.rated_by == "gemma")
        return _dicts(q.order_by(SubmissionRow.created_at.desc()).limit(limit).all())
    finally:
        db.close()


def list_corrections(limit: int = 10) -> List[Dict[str, Any]]:
    """The owner's own ratings, newest entries first. They go to the local model as examples."""
    db = SessionLocal()
    try:
        q = db.query(SubmissionRow).filter(SubmissionRow.deleted_at.is_(None), SubmissionRow.rated_by == "you")
        return [{"title": r.title, "rating": r.rating} for r in q.order_by(SubmissionRow.created_at.desc()).limit(limit).all()]
    finally:
        db.close()


def set_rating(sub_id: str, value: str, by: str, short_title: str = "", preview: str = "", asks: str = "", why: str = "") -> Optional[Dict[str, Any]]:
    """Stores a rating, a title and a preview. The owner's choice is final: a rule or the model never replaces it."""
    if value not in rating.RATINGS and value != "":
        raise ValueError(f"Unknown rating: {value}")
    db = SessionLocal()
    try:
        row = db.query(SubmissionRow).filter(SubmissionRow.id == sub_id).with_for_update().first()
        if not row:
            return None
        if by == "you" or row.rated_by != "you":
            row.rating, row.rated_by = value, by
        if short_title:
            row.short_title = short_title[:80]
        if preview:
            row.preview = preview
        if by == "you":
            row.why = "You rated it so."
        elif row.rated_by != "you":
            row.asks, row.why = asks, why
        db.commit()
        db.refresh(row)
        return row.to_dict()
    finally:
        db.close()


def backfill_artifacts(scan) -> int:
    """Records name/size/hash/uri for entries that stored files before artifacts were tracked. scan(sub_id) -> artifacts."""
    db = SessionLocal()
    try:
        rows = db.query(SubmissionRow).filter(SubmissionRow.files_json != "[]").all()
        count = 0
        for row in rows:
            if json.loads(row.artifacts_json or "[]"):
                continue
            found = scan(row.id)
            if found:
                row.artifacts_json = _json(found)
                count += 1
        db.commit()
        return count
    finally:
        db.close()


def save_submission(data: Dict[str, Any]) -> Dict[str, Any]:
    db = SessionLocal()
    try:
        row = db.query(SubmissionRow).filter(SubmissionRow.id == data["id"]).first()
        new = row is None
        if new:
            # Tags are set once at creation (explicit flag or title convention); later changes go through set_flags.
            row = SubmissionRow(
                id=data["id"],
                is_test=bool(data.get("is_test")) or looks_like_test(data.get("title", "")),
                archived=bool(data.get("archived")),
                source_notice=agents.notice(data.get("source_agent", "")),  # stays with the entry if the list changes later
            )
            db.add(row)
        if data.get("content_hash"):
            row.content_hash = data["content_hash"]
        if data.get("context") is not None:
            row.context_json = _json(data["context"])

        row.source_agent = data.get("source_agent", "USER")
        row.domain = data.get("domain") or topics.DEFAULT
        row.title = data.get("title", "Untitled Submission")
        row.summary = data.get("summary", "")
        row.local_visual_notes = data.get("local_visual_notes", "")
        row.triage_warning = data.get("triage_warning", "")
        before, row.audit_status = row.audit_status, data.get("audit_status", "PENDING")
        row.audit_model, row.audit_tries_json = data.get("audit_model", ""), _json(data.get("audit_tries", []))
        row.audit_route, row.audit_note = data.get("audit_route") or row.audit_route or "", data.get("audit_note", "")
        row.audit_ask_micros, row.audit_cost_micros = data.get("audit_ask_micros", 0), data.get("audit_cost_micros", 0)
        row.audit_ask_best = bool(data.get("audit_ask_best"))
        row.unconfirmed_json = _json(data.get("unconfirmed", []))
        if "auto_state" in data:  # only when it comes in: later audits don't touch it
            row.auto_state = data["auto_state"]
        row.executive_summary = data.get("executive_summary", "")
        row.metrics_json = _json(data.get("metrics", []))
        row.discrepancies_json = _json(data.get("discrepancies", []))
        row.doubts_json = _json(data.get("doubts", []))
        row.trends_json = _json(data.get("trends", []))
        row.next_steps_json = _json(data.get("next_steps", []))
        row.python_verification_output = data.get("python_verification_output", "")
        row.plotly_chart_json = _json(data.get("plotly_chart"))
        row.images_json = _json(data.get("images", []))
        row.files_json = _json(data.get("files", []))
        if data.get("details"):  # these, too, are the sender's and outlive a re-audit
            row.details_json = _json(data["details"])
        if data.get("artifacts"):  # a re-audit without them must never erase what was stored
            row.artifacts_json = _json(data["artifacts"])

        if new and not row.is_test and (found := export_mentions(row.words())):  # nothing reads it before the owner has answered
            row.export_state, row.export_words = "held", ", ".join(found)

        sure = rating.by_rule({"is_test": row.is_test, "audit_status": row.audit_status, "executive_summary": row.executive_summary})
        if sure and row.rated_by != "you":
            row.rating, row.rated_by = sure, "rule"
        elif not sure and row.rated_by == "rule":
            row.rating, row.rated_by = "", ""  # the reason is gone
        elif row.rated_by == "gemma" and before != row.audit_status and {before, row.audit_status} & set(rating.BAD_AUDIT):
            row.rating, row.rated_by = "", ""  # an audit found something, or no longer does: look at it again

        db.commit()
        db.refresh(row)
        return row.to_dict()
    finally:
        db.close()


def list_submissions(
    domain: Optional[str] = None,
    limit: int = 40,
    archived: bool = False,
    include_test: bool = True,
    only_test: bool = False,
    trashed: bool = False,
    may_leave: bool = False,
) -> List[Dict[str, Any]]:
    """`may_leave`: without what is export controlled or waits for the owner's answer about that, for readers outside this PC."""
    db = SessionLocal()
    try:
        q = db.query(SubmissionRow)
        q = q.filter(~SubmissionRow.export_state.in_(["held", "controlled"]), ~SubmissionRow.domain.in_(export_topics())) if may_leave else q
        q = q.filter(SubmissionRow.deleted_at.isnot(None)) if trashed else q.filter(SubmissionRow.deleted_at.is_(None), SubmissionRow.archived == archived)
        if only_test:
            q = q.filter(SubmissionRow.is_test.is_(True))
        elif not include_test:
            q = q.filter(SubmissionRow.is_test.is_(False))
        if topics.resolve(domain):
            q = q.filter(SubmissionRow.domain == topics.resolve(domain))
        rows = q.order_by(SubmissionRow.created_at.desc()).limit(limit).all()
        return _dicts(rows)
    finally:
        db.close()


def get_submission(sub_id: str) -> Optional[Dict[str, Any]]:
    db = SessionLocal()
    try:
        row = db.query(SubmissionRow).filter(SubmissionRow.id == sub_id).first()
        return row.to_dict() if row else None
    finally:
        db.close()


def set_flags(
    sub_id: str, archived: Optional[bool] = None, is_test: Optional[bool] = None, is_baseline: Optional[bool] = None, on_board: Optional[bool] = None
) -> Optional[Dict[str, Any]]:
    db = SessionLocal()
    try:
        row = db.query(SubmissionRow).filter(SubmissionRow.id == sub_id).first()
        if not row:
            return None
        if archived is not None:
            row.archived = archived
        if on_board is not None:
            row.on_board = on_board
        if is_test is not None:
            row.is_test = is_test
            if row.rated_by != "you":  # a test is noise; an entry that is not a test after all is rated again
                row.rating, row.rated_by = ("noise", "rule") if is_test else ("", "")
        if is_baseline is not None:
            if is_baseline:  # only one active baseline per domain
                db.query(SubmissionRow).filter(
                    SubmissionRow.domain == row.domain, SubmissionRow.id != sub_id
                ).update({"is_baseline": False})
            row.is_baseline = is_baseline
        db.commit()
        db.refresh(row)
        return row.to_dict()
    finally:
        db.close()


TRASH_DAYS = 30


def _in_trash(row: "SubmissionRow", trashed: bool) -> None:
    row.deleted_at = datetime.now(timezone.utc) if trashed else None
    if trashed:
        row.is_baseline = False  # nothing may be compared with it any more


def change_many(ids: List[str], action: str) -> List[str]:
    """Archives, restores or bins several entries at once, all or none, and says which ones changed. action: archive, unarchive, trash or restore."""
    if action not in ("archive", "unarchive", "trash", "restore"):
        raise ValueError(f"Unknown action: {action}")
    db = SessionLocal()
    try:
        rows = db.query(SubmissionRow).filter(SubmissionRow.id.in_(ids)).with_for_update().all()
        rows = [r for r in rows if (r.deleted_at is not None) == (action == "restore")]
        for r in rows:
            if action in ("trash", "restore"):
                _in_trash(r, action == "trash")
            else:
                r.archived = action == "archive"
        db.commit()
        return [r.id for r in rows]
    finally:
        db.close()


def trash_tests() -> List[str]:
    """Puts every test entry in the trash, archived ones too, and says which ones."""
    db = SessionLocal()
    try:
        rows = db.query(SubmissionRow).filter(SubmissionRow.is_test.is_(True), SubmissionRow.deleted_at.is_(None)).all()
        for r in rows:
            _in_trash(r, True)
        db.commit()
        return [r.id for r in rows]
    finally:
        db.close()


def past_trash_time() -> List[str]:
    """Entries that have been in the trash for TRASH_DAYS."""
    db = SessionLocal()
    try:
        until = datetime.now(timezone.utc) - timedelta(days=TRASH_DAYS)
        return [r.id for r in db.query(SubmissionRow).filter(SubmissionRow.deleted_at.isnot(None), SubmissionRow.deleted_at < until).all()]
    finally:
        db.close()


def delete_submission(sub_id: str) -> None:
    db = SessionLocal()
    try:
        db.query(ReplyRow).filter(ReplyRow.submission_id == sub_id).delete()
        db.query(UploadRow).filter(UploadRow.submission_id == sub_id).delete()  # an unfinished file goes with the next clean-up
        db.query(SubmissionRow).filter(SubmissionRow.id == sub_id).delete()
        db.commit()
    finally:
        db.close()


def add_reply(sub_id: str, words: str) -> Optional[Dict[str, Any]]:
    """Stores an approved reply for the entry's sender. None if there is no such entry, or it is in the trash."""
    db = SessionLocal()
    try:
        entry = db.query(SubmissionRow).filter(SubmissionRow.id == sub_id, SubmissionRow.deleted_at.is_(None)).first()
        if not entry:
            return None
        row = ReplyRow(id=uuid.uuid4().hex[:12], submission_id=sub_id, agent=entry.source_agent, text=words, approved_at=datetime.now(timezone.utc))
        db.add(row)
        db.commit()
        db.refresh(row)
        return row.to_dict()
    finally:
        db.close()


def newest_replies(sub_ids: List[str]) -> Dict[str, Dict[str, Any]]:
    """The last approved reply of each of these entries."""
    db = SessionLocal()
    try:
        rows = db.query(ReplyRow).filter(ReplyRow.submission_id.in_(sub_ids)).order_by(ReplyRow.approved_at).all()
        return {r.submission_id: r.to_dict() for r in rows}
    finally:
        db.close()


def pending_replies(agent: str, limit: int = 50) -> List[Dict[str, Any]]:
    """Approved replies that this agent has not picked up, oldest first, without those of entries in the trash."""
    db = SessionLocal()
    try:
        q = db.query(ReplyRow, SubmissionRow.title).join(SubmissionRow, SubmissionRow.id == ReplyRow.submission_id)
        q = q.filter(ReplyRow.agent == agent, ReplyRow.picked_up_at.is_(None), SubmissionRow.deleted_at.is_(None))
        q = q.filter(~SubmissionRow.export_state.in_(["held", "controlled"]), ~SubmissionRow.domain.in_(export_topics()))  # the agents are cloud models
        return [
            {"reply_id": r.id, "submission_id": r.submission_id, "title": title, "approved_at": r.approved_at.isoformat(), "text": r.text}
            for r, title in q.order_by(ReplyRow.approved_at).limit(limit).all()
        ]
    finally:
        db.close()


def ack_reply(reply_id: str, agent: str) -> Optional[Dict[str, Any]]:
    """Marks a reply as picked up. None if this agent has no such reply. A second time changes nothing."""
    db = SessionLocal()
    try:
        row = db.query(ReplyRow).filter(ReplyRow.id == reply_id, ReplyRow.agent == agent).with_for_update().first()
        if not row:
            return None
        if not row.picked_up_at:
            row.picked_up_at = datetime.now(timezone.utc)
            db.commit()
            db.refresh(row)
        return row.to_dict()
    finally:
        db.close()


def _compact(r: "SubmissionRow", role: str) -> Dict[str, Any]:
    return {
        "role": role,  # "baseline" or "previous_run"
        "id": r.id,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "source_agent": r.source_agent,
        "title": r.title,
        "audit_status": r.audit_status,
        "source_notice": r.source_notice or "",
        "summary": (r.summary or "")[:400],
        "metrics": json.loads(r.metrics_json or "[]"),
    }


def get_recent_history_for_trends(domain: str, exclude_id: str, limit: int = 1) -> List[Dict[str, Any]]:
    """
    Scoped audit context: the active baseline for the domain plus the immediately preceding run(s).
    Archived, test and never-audited (deferred/skipped) rows are excluded, so old exports are never replayed.
    """
    db = SessionLocal()
    try:
        live = db.query(SubmissionRow).filter(
            SubmissionRow.domain == domain,
            SubmissionRow.id != exclude_id,
            SubmissionRow.deleted_at.is_(None),
            SubmissionRow.archived.is_(False),
            SubmissionRow.is_test.is_(False),
            ~SubmissionRow.audit_status.in_(list(UNAUDITED_STATUSES)),
        )
        baseline = live.filter(SubmissionRow.is_baseline.is_(True)).first()
        prior = live.order_by(SubmissionRow.created_at.desc()).limit(limit + 1).all()
        prior = [r for r in prior if not baseline or r.id != baseline.id][:limit]
        out = [_compact(baseline, "baseline")] if baseline else []
        out += [_compact(r, "previous_run") for r in reversed(prior)]
        return out
    finally:
        db.close()


def find_duplicate(content_hash: str, exclude_id: str) -> Optional[Dict[str, Any]]:
    """An existing, still-active submission with identical content."""
    db = SessionLocal()
    try:
        row = (
            db.query(SubmissionRow)
            .filter(
                SubmissionRow.content_hash == content_hash,
                SubmissionRow.id != exclude_id,
                SubmissionRow.deleted_at.is_(None),
                SubmissionRow.archived.is_(False),
            )
            .order_by(SubmissionRow.created_at.asc())
            .first()
        )
        return row.to_dict() if row else None
    finally:
        db.close()


def note_audit(sub_id: str, note: str, route: str, ask_micros: int, best: bool) -> Optional[Dict[str, Any]]:
    """A new audit of an entry that already has one was put off: the earlier one stays, with a line about this try. None when there is none to keep."""
    db = SessionLocal()
    try:
        row = db.query(SubmissionRow).filter(SubmissionRow.id == sub_id).with_for_update().first()
        if not row or row.audit_status in UNAUDITED_STATUSES:
            return None
        row.audit_note, row.audit_ask_micros, row.audit_ask_best, row.audit_route = note, ask_micros, bool(ask_micros and best), route or row.audit_route
        db.commit()
        db.refresh(row)
        return row.to_dict()
    finally:
        db.close()


def add_opinion(sub_id: str, opinion: Dict[str, Any]) -> None:
    """Keeps a second opinion with its entry: the newest of each model, newest first. Nothing else about the entry changes."""
    with SessionLocal() as db:
        row = db.query(SubmissionRow).filter(SubmissionRow.id == sub_id).with_for_update().first()
        if row:
            kept = [o for o in json.loads(row.opinions_json or "[]") if o["by"] != opinion["by"]]
            row.opinions_json = _json([{**opinion, "at": datetime.now(timezone.utc).isoformat()}, *kept])
            db.commit()


AUTO_DAYS = 3  # what is older than this is never audited by itself, whatever its state


def list_auto(now: datetime, limit: int = 5) -> List[Dict[str, Any]]:
    """What auto-audit may do now, oldest first: entries that came in while it was on and are rated a result, and those put off until after the daily reset."""
    db = SessionLocal()
    try:
        q = db.query(SubmissionRow).filter(
            SubmissionRow.audit_status == "AUDIT_DEFERRED",
            SubmissionRow.rating == "result",
            SubmissionRow.deleted_at.is_(None),
            SubmissionRow.archived.is_(False),
            SubmissionRow.is_test.is_(False),
            SubmissionRow.created_at > now - timedelta(days=AUTO_DAYS),
            SubmissionRow.export_state != "held",
            (SubmissionRow.auto_state == "waiting") | ((SubmissionRow.auto_state == "retry") & (SubmissionRow.auto_after <= now)),
        )
        return _dicts(q.order_by(SubmissionRow.created_at.asc()).limit(limit).all())
    finally:
        db.close()


def set_auto(sub_id: str, state: str, after: Optional[datetime] = None) -> None:
    db = SessionLocal()
    try:
        db.query(SubmissionRow).filter(SubmissionRow.id == sub_id).update({"auto_state": state, "auto_after": after})
        db.commit()
    finally:
        db.close()


def get_context(sub_id: str) -> Dict[str, Any]:
    db = SessionLocal()
    try:
        row = db.query(SubmissionRow).filter(SubmissionRow.id == sub_id).first()
        return _context(row.context_json) if row else {}
    finally:
        db.close()


_QUOTA_ERROR_TEXT = re.compile(r"Error code: (429|5\d\d)|RESOURCE_EXHAUSTED|exceeded your current quota", re.IGNORECASE)


def archive_bulk(kind: str) -> List[str]:
    """Quarantines rows in one step. kind: 'quota_errors' (provider 429/5xx text stored as findings) or 'tests'."""
    db = SessionLocal()
    try:
        q = db.query(SubmissionRow).filter(SubmissionRow.archived.is_(False), SubmissionRow.deleted_at.is_(None))
        if kind == "tests":
            rows = q.filter(SubmissionRow.is_test.is_(True)).all()
        elif kind == "quota_errors":
            rows = [
                r
                for r in q.filter(SubmissionRow.audit_status.in_(["DISCREPANCY_FOUND", "UNVERIFIED", "AUDIT_DEFERRED"])).all()
                if _QUOTA_ERROR_TEXT.search(f"{r.discrepancies_json or ''} {r.executive_summary or ''}")
            ]
        else:
            raise ValueError(f"Unknown bulk kind: {kind}")
        for r in rows:
            r.archived = True
        db.commit()
        return [r.id for r in rows]
    finally:
        db.close()


def create_handoff(data: Dict[str, Any]) -> Dict[str, Any]:
    """Stores a hand-off and makes it the active one for its division. Earlier hand-offs are kept as history."""
    db = SessionLocal()
    try:
        # One publisher per division at a time, so two can never both become active.
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:d))"), {"d": "handoff:" + data["division"]})
        db.query(HandoffRow).filter(HandoffRow.division == data["division"], HandoffRow.is_active.is_(True)).update({"is_active": False})
        row = HandoffRow(
            id=data["id"],
            division=data["division"],
            title=data["title"],
            summary=data.get("summary", ""),
            commit_sha=data["commit_sha"],
            manifest_sha256=data["manifest_sha256"],
            artifacts_json=_json(data.get("artifacts", [])),
            revision=data.get("revision"),
            run_id=data.get("run_id"),
            iteration_id=data.get("iteration_id"),
            manifest_uri=data.get("manifest_uri"),
            submission_id=data.get("submission_id"),
            is_test=bool(data.get("is_test")),
            is_active=True,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row.to_dict()
    finally:
        db.close()


def get_latest_handoff(division: str) -> Optional[Dict[str, Any]]:
    db = SessionLocal()
    try:
        row = (
            db.query(HandoffRow).filter(HandoffRow.division == division, HandoffRow.is_active.is_(True)).first()
        )
        return row.to_dict() if row else None
    finally:
        db.close()


def find_handoff(revision: str, run_id: str) -> Optional[Dict[str, Any]]:
    db = SessionLocal()
    try:
        row = db.query(HandoffRow).filter(HandoffRow.revision == revision, HandoffRow.run_id == run_id).first()
        return row.to_dict() if row else None
    finally:
        db.close()


def get_handoff(handoff_id: str) -> Optional[Dict[str, Any]]:
    db = SessionLocal()
    try:
        row = db.query(HandoffRow).filter(HandoffRow.id == handoff_id).first()
        return row.to_dict() if row else None
    finally:
        db.close()


def list_handoffs(division: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
    """Iteration history, newest first."""
    db = SessionLocal()
    try:
        q = db.query(HandoffRow)
        if division:
            q = q.filter(HandoffRow.division == division)
        return _dicts(q.order_by(HandoffRow.created_at.desc()).limit(limit).all())
    finally:
        db.close()


def set_handoff_active(handoff_id: str, active: bool) -> Optional[Dict[str, Any]]:
    """Rolls back to an earlier hand-off (active=True) or withdraws the current one (active=False). Deletes nothing."""
    db = SessionLocal()
    try:
        row = db.query(HandoffRow).filter(HandoffRow.id == handoff_id).first()
        if not row:
            return None
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:d))"), {"d": "handoff:" + row.division})
        if active:
            db.query(HandoffRow).filter(HandoffRow.division == row.division, HandoffRow.id != row.id).update({"is_active": False})
            db.flush()
        row.is_active = active
        db.commit()
        db.refresh(row)
        return row.to_dict()
    finally:
        db.close()


def ack_handoff(handoff_id: str, agent: str, commit_sha: str, manifest_sha256: str) -> Optional[Dict[str, Any]]:
    """Appends an acknowledgement (idempotent per agent+commit+manifest). Returns the ack, or None if the handoff is unknown."""
    db = SessionLocal()
    try:
        row = db.query(HandoffRow).filter(HandoffRow.id == handoff_id).with_for_update().first()
        if not row:
            return None
        acks = json.loads(row.acks_json or "[]")
        for existing in acks:
            if (existing["agent"], existing["commit_sha"], existing["manifest_sha256"]) == (agent, commit_sha, manifest_sha256):
                return {**existing, "already_acknowledged": True}
        ack = {
            "agent": agent,
            "commit_sha": commit_sha,
            "manifest_sha256": manifest_sha256,
            "acked_at": datetime.now(timezone.utc).isoformat(),
            "matches_handoff": commit_sha == row.commit_sha and manifest_sha256 == row.manifest_sha256,
        }
        acks.append(ack)
        row.acks_json = _json(acks)
        db.commit()
        return {**ack, "already_acknowledged": False}
    finally:
        db.close()
