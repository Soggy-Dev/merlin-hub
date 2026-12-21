import json
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import Boolean, Column, DateTime, String, Text, create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://merlin:CHANGE_ME@localhost:5432/merlin_hub")

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class SubmissionRow(Base):
    __tablename__ = "submissions"

    id = Column(String(32), primary_key=True, index=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
    source_agent = Column(String(32), nullable=False, index=True)  # CLAUDE, CHATGPT, CODEX, GITHUB, INBOX, USER
    domain = Column(String(32), nullable=False, index=True)  # AEROSPACE, APPAREL
    title = Column(String(256), nullable=False)
    summary = Column(Text, default="")
    local_visual_notes = Column(Text, default="")
    audit_status = Column(String(32), default="PENDING")  # VERIFIED, MISMATCH_DETECTED, DISCREPANCY_FOUND, PENDING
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

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "source_agent": self.source_agent,
            "domain": self.domain,
            "title": self.title,
            "summary": self.summary,
            "local_visual_notes": self.local_visual_notes,
            "audit_status": self.audit_status,
            "executive_summary": self.executive_summary,
            "metrics": json.loads(self.metrics_json or "[]"),
            "discrepancies": json.loads(self.discrepancies_json or "[]"),
            "trends": json.loads(self.trends_json or "[]"),
            "next_steps": json.loads(self.next_steps_json or "[]"),
            "python_verification_output": self.python_verification_output,
            "plotly_chart": json.loads(self.plotly_chart_json or "null"),
            "images": json.loads(self.images_json or "[]"),
            "files": json.loads(self.files_json or "[]"),
            "archived": self.archived,
            "is_test": self.is_test,
        }


def init_db():
    Base.metadata.create_all(bind=engine)
    # create_all never alters an existing table, so add newer columns here.
    with engine.begin() as conn:
        for column in ("archived", "is_test"):
            conn.execute(text(f"ALTER TABLE submissions ADD COLUMN IF NOT EXISTS {column} BOOLEAN NOT NULL DEFAULT FALSE"))


def save_submission(data: Dict[str, Any]) -> Dict[str, Any]:
    db = SessionLocal()
    try:
        row = db.query(SubmissionRow).filter(SubmissionRow.id == data["id"]).first()
        if not row:
            # A "[TEST]" title prefix tags new entries; later changes go through set_flags.
            is_test = data.get("title", "").lstrip().upper().startswith("[TEST]")
            row = SubmissionRow(id=data["id"], is_test=is_test)
            db.add(row)

        row.source_agent = data.get("source_agent", "USER")
        row.domain = data.get("domain", "AEROSPACE")
        row.title = data.get("title", "Untitled Submission")
        row.summary = data.get("summary", "")
        row.local_visual_notes = data.get("local_visual_notes", "")
        row.audit_status = data.get("audit_status", "PENDING")
        row.executive_summary = data.get("executive_summary", "")
        row.metrics_json = json.dumps(data.get("metrics", []))
        row.discrepancies_json = json.dumps(data.get("discrepancies", []))
        row.trends_json = json.dumps(data.get("trends", []))
        row.next_steps_json = json.dumps(data.get("next_steps", []))
        row.python_verification_output = data.get("python_verification_output", "")
        row.plotly_chart_json = json.dumps(data.get("plotly_chart"))
        row.images_json = json.dumps(data.get("images", []))
        row.files_json = json.dumps(data.get("files", []))

        db.commit()
        db.refresh(row)
        return row.to_dict()
    finally:
        db.close()


def list_submissions(
    domain: Optional[str] = None, limit: int = 40, archived: bool = False, include_test: bool = True
) -> List[Dict[str, Any]]:
    db = SessionLocal()
    try:
        q = db.query(SubmissionRow).filter(SubmissionRow.archived == archived)
        if not include_test:
            q = q.filter(SubmissionRow.is_test.is_(False))
        if domain and domain in ("AEROSPACE", "APPAREL"):
            q = q.filter(SubmissionRow.domain == domain)
        rows = q.order_by(SubmissionRow.created_at.desc()).limit(limit).all()
        return [r.to_dict() for r in rows]
    finally:
        db.close()


def get_submission(sub_id: str) -> Optional[Dict[str, Any]]:
    db = SessionLocal()
    try:
        row = db.query(SubmissionRow).filter(SubmissionRow.id == sub_id).first()
        return row.to_dict() if row else None
    finally:
        db.close()


def set_flags(sub_id: str, archived: Optional[bool] = None, is_test: Optional[bool] = None) -> Optional[Dict[str, Any]]:
    db = SessionLocal()
    try:
        row = db.query(SubmissionRow).filter(SubmissionRow.id == sub_id).first()
        if not row:
            return None
        if archived is not None:
            row.archived = archived
        if is_test is not None:
            row.is_test = is_test
        db.commit()
        db.refresh(row)
        return row.to_dict()
    finally:
        db.close()


def delete_submission(sub_id: str) -> None:
    db = SessionLocal()
    try:
        db.query(SubmissionRow).filter(SubmissionRow.id == sub_id).delete()
        db.commit()
    finally:
        db.close()


def get_recent_history_for_trends(domain: str, exclude_id: str, limit: int = 6) -> List[Dict[str, Any]]:
    """Fetches compact historical runs for the same domain so M.E.R.L.I.N. can compute trends & cross-check Round Table consensus."""
    db = SessionLocal()
    try:
        rows = (
            db.query(SubmissionRow)
            .filter(SubmissionRow.domain == domain, SubmissionRow.id != exclude_id)
            .filter(SubmissionRow.archived.is_(False), SubmissionRow.is_test.is_(False))
            .order_by(SubmissionRow.created_at.desc())
            .limit(limit)
            .all()
        )
        compact = []
        for r in reversed(rows):
            compact.append(
                {
                    "id": r.id,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                    "source_agent": r.source_agent,
                    "title": r.title,
                    "summary": r.summary[:400],
                    "metrics": json.loads(r.metrics_json or "[]"),
                }
            )
        return compact
    finally:
        db.close()
