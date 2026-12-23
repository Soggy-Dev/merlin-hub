"""Files too big for one request, sent in chunks to a link that works for one file only.

An agent asks for the link with request_upload (same login as its other tools) and sends the file in order. Every chunk goes
straight to disk. After the last one the size and SHA-256 must match what was announced: then the file belongs to the entry,
otherwise it is deleted. Nothing is ever unpacked, opened or run, and an audit never sees these files: they are kept in a table of
their own, not in the entry.

The link holds a token; only its hash is stored, and the gateway passes it on in a header, so that it is in no log.
"""
import asyncio
import hashlib
import os
import re
import secrets
import shutil
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, AsyncIterator, Dict, List, Optional, Set

import db
from artifacts import LARGE, UPLOAD_ROOT, kind_of, path_for, uri_for
from db import SubmissionRow, UploadRow

MB, GB = 1024**2, 1024**3
CHUNK_BYTES = 50 * MB  # what Cloudflare lets through is 100 MB; the gateway stops at 50 too
MAX_BYTES = int(float(os.getenv("MERLIN_UPLOAD_MAX_GB") or 1) * GB)
KEEP_FREE_BYTES = int(float(os.getenv("MERLIN_UPLOAD_KEEP_FREE_GB") or 20) * GB)
SILENCE = timedelta(minutes=float(os.getenv("MERLIN_UPLOAD_LINK_MINUTES") or 30))
MAX_OPEN = 10  # links of one agent at the same time
REMEMBER = timedelta(days=7)  # how long a closed link can still say why it is closed
EXTS = (".step", ".stp", ".stl", ".xlsx", ".csv", ".zip", ".png", ".jpg", ".pdf", ".md", ".txt", ".json", ".py")
PARTS = os.path.join(UPLOAD_ROOT, ".incoming")

_TOKEN = re.compile(r"^[A-Za-z0-9_-]{43}$")
_HOST = re.compile(r"^[A-Za-z0-9.-]{1,253}(:\d{1,5})?$")
_SHA = re.compile(r"^[0-9a-fA-F]{64}$")
_BUSY: Set[str] = set()  # links that a chunk is arriving on right now


class Refused(Exception):
    """Why a request is not carried out. `code` is the HTTP status; `more` goes into the answer, e.g. where to go on."""

    def __init__(self, code: int, message: str, **more: Any):
        super().__init__(message)
        self.code, self.more = code, more


def clean_name(name: str) -> str:
    """The last part of the name, in plain characters: it can only ever be a file inside the entry's own folder."""
    last = str(name).replace("\\", "/").rsplit("/", 1)[-1]
    stem, ext = os.path.splitext(re.sub(r"[^A-Za-z0-9._-]+", "_", last).lstrip("."))
    if not stem or ext.lower() not in EXTS:
        raise Refused(422, f"This type of file is not accepted. Allowed: {', '.join(EXTS)}")
    return stem[:100] + ext


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _part(upload_id: str) -> str:
    return os.path.join(PARTS, f"{upload_id}.part")


def _drop(path: str) -> None:
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


def _say(size: float) -> str:
    return f"{size / GB:.1f} GB" if size >= GB else f"{size / MB:.1f} MB"


def _check_room(still_to_come: int) -> None:
    left = shutil.disk_usage(UPLOAD_ROOT).free - still_to_come
    if left < KEEP_FREE_BYTES:
        raise Refused(507, f"There is not enough room: {_say(KEEP_FREE_BYTES)} of the disk must stay free.")


def request(args: Dict[str, Any], agent: str, host: str) -> Dict[str, Any]:
    """Opens a link for one file of one entry. `agent` and `host` come from the gateway, never from the arguments."""
    sub_id, name, size, sha = (args.get(k) for k in ("submission_id", "file_name", "size_bytes", "sha256"))
    if not isinstance(sub_id, str) or not isinstance(name, str) or not name.strip():
        raise Refused(422, "'submission_id' and 'file_name' are required text.")
    if not isinstance(size, int) or isinstance(size, bool) or size < 1:
        raise Refused(422, "'size_bytes' must be the exact size of the file, a whole number above 0.")
    if not isinstance(sha, str) or not _SHA.match(sha):
        raise Refused(422, "'sha256' must be the SHA-256 of the whole file, 64 hex characters.")
    if size > MAX_BYTES:
        raise Refused(413, f"The file is too big: {_say(size)}. The limit is {_say(MAX_BYTES)}.")
    name, sha = clean_name(name), sha.lower()
    if not _HOST.match(host or ""):
        raise Refused(503, "Large files can only be sent through MERLIN's public address.")
    os.makedirs(PARTS, exist_ok=True)
    session = db.SessionLocal()
    try:
        # The lock makes two requests at the same moment count each other's files. It ends with the transaction.
        session.execute(db.text("SELECT pg_advisory_xact_lock(4207)"))
        entry = session.query(SubmissionRow).filter(SubmissionRow.id == sub_id, SubmissionRow.source_agent == agent, SubmissionRow.deleted_at.is_(None)).first()
        if not entry:
            raise Refused(404, f"No entry with ID {sub_id[:32]} that you submitted.")
        if session.query(UploadRow).filter(UploadRow.submission_id == sub_id, UploadRow.sha256 == sha, UploadRow.status == "done").first():
            raise Refused(409, "This file is already attached to that entry.")
        waiting = session.query(UploadRow).filter(UploadRow.status == "open", UploadRow.last_at > _now() - SILENCE).all()
        if sum(r.agent == agent for r in waiting) >= MAX_OPEN:
            raise Refused(429, f"You have {MAX_OPEN} open upload links. Finish one, or wait until they expire.")
        _check_room(size + sum(r.size_bytes - r.received for r in waiting))
        token = secrets.token_urlsafe(32)
        row = UploadRow(id=uuid.uuid4().hex, token_hash=_hash(token), submission_id=sub_id, agent=agent, name=name, size_bytes=size, sha256=sha, received=0, status="open", created_at=_now(), last_at=_now())
        session.add(row)
        session.commit()
    finally:
        session.close()
    url = f"https://{host}/upload/{token}"
    return {
        "upload_url": url,
        "file_name": name,
        "size_bytes": size,
        "max_chunk_bytes": CHUNK_BYTES,
        "next_offset": 0,
        "expires_after_silence_minutes": SILENCE.total_seconds() / 60,
        "how": (
            f"Send the raw bytes in order, at most {CHUNK_BYTES} per request: PUT {url}?offset=<next_offset>, for example "
            "curl -X PUT --data-binary @chunk \"<upload_url>?offset=0\". Every answer gives the next_offset. If the connection drops, "
            "GET the upload_url and go on from its next_offset. After the last chunk the size and SHA-256 are checked: status 'done' "
            "means that the file is attached. The link works for this file only, so keep it to yourself."
        ),
    }


def _view(row: UploadRow) -> Dict[str, Any]:
    out = {"status": row.status, "submission_id": row.submission_id, "file_name": row.name, "size_bytes": row.size_bytes, "next_offset": row.received}
    if row.status == "open":
        out["expires_at"] = (row.last_at + SILENCE).isoformat()
    if row.error:
        out["error"] = row.error
    return out


def _close(row: UploadRow, status: str, why: str) -> None:
    row.status, row.error = status, why
    _drop(_part(row.id))


def _find(key: str, mine: bool) -> Dict[str, Any]:
    """The upload behind a link. One that has been silent for too long ends here; `mine` says that nobody else is sending on it."""
    session = db.SessionLocal()
    try:
        row = session.query(UploadRow).filter(UploadRow.token_hash == key).first()
        if not row:
            raise Refused(404, "This upload link does not exist.")
        if row.status == "open" and _now() - row.last_at > SILENCE and (mine or key not in _BUSY):
            _close(row, "expired", "The link expired because nothing arrived for too long. The unfinished file was deleted: ask for a new link.")
            session.commit()
        return {**_view(row), "id": row.id, "sha256": row.sha256}
    finally:
        session.close()


def _change(upload_id: str, **values: Any) -> None:
    session = db.SessionLocal()
    try:
        row = session.query(UploadRow).filter(UploadRow.id == upload_id).first()
        if not row:
            raise Refused(410, "The entry was deleted, so its upload was too.")
        for k, v in values.items():
            setattr(row, k, v)
        session.commit()
    finally:
        session.close()


def _open_at(path: str, offset: int):
    """The unfinished file, cut back to its last good chunk. None if the disk holds less than that."""
    if (os.path.getsize(path) if os.path.exists(path) else 0) < offset:
        return None
    f = open(path, "r+b" if os.path.exists(path) else "w+b")
    f.truncate(offset)
    f.seek(offset)
    return f


def _keep(f) -> None:
    f.flush()
    os.fsync(f.fileno())


def _finish(up: Dict[str, Any]) -> Dict[str, Any]:
    """Everything has arrived: compare it with what was announced, then attach it or throw it away."""
    part = _part(up["id"])
    with open(part, "rb") as f:
        size, sha = os.fstat(f.fileno()).st_size, hashlib.file_digest(f, "sha256").hexdigest()
    session, dest = db.SessionLocal(), ""
    try:
        row = session.query(UploadRow).filter(UploadRow.id == up["id"]).with_for_update().first()
        entry = row and session.query(SubmissionRow.id).filter(SubmissionRow.id == row.submission_id).with_for_update().first()
        if not entry:
            _drop(part)
            raise Refused(410, "The entry was deleted, so its upload was too.")
        if size != row.size_bytes or sha != row.sha256:
            why = f"The file does not match what was announced: SHA-256 {sha} instead of {row.sha256}. It was deleted. Ask for a new link and send it again."
            _close(row, "failed", why)
            session.commit()
            raise Refused(422, why, status="failed")
        folder = os.path.join(UPLOAD_ROOT, row.submission_id, LARGE)
        os.makedirs(folder, exist_ok=True)
        dest = os.path.join(folder, f"{uuid.uuid4().hex[:6]}_{row.name}")
        os.replace(part, dest)
        row.status, row.received, row.last_at, row.uri = "done", size, _now(), uri_for(dest)
        session.commit()
        return {**_view(row), "sha256": sha, "agent": row.agent}
    except Refused:
        raise
    except Exception:
        session.rollback()
        if dest:
            _drop(dest)
        raise
    finally:
        session.close()


async def receive(token: str, offset: int, stream: AsyncIterator[bytes]) -> Dict[str, Any]:
    """Takes one chunk. It counts only when all of it is on disk; after a drop the file is as it was before."""
    if not _TOKEN.match(token or ""):
        raise Refused(404, "This upload link does not exist.")
    key = _hash(token)
    if key in _BUSY:
        raise Refused(409, "Another chunk is still arriving on this link. Wait a moment, then GET the link and go on from its next_offset.")
    _BUSY.add(key)
    try:
        return await _receive(await asyncio.to_thread(_find, key, True), offset, stream)
    finally:
        _BUSY.discard(key)


async def _receive(up: Dict[str, Any], offset: int, stream: AsyncIterator[bytes]) -> Dict[str, Any]:
    if up["status"] != "open":
        raise Refused(410, up.get("error") or "This file has arrived and the link is used up.", status=up["status"])
    if offset != up["next_offset"]:
        raise Refused(409, f"The next byte to send is {up['next_offset']}, not {offset}.", next_offset=up["next_offset"])
    left = up["size_bytes"] - offset
    await asyncio.to_thread(_check_room, left)
    f = await asyncio.to_thread(_open_at, _part(up["id"]), offset)
    if f is None:
        await asyncio.to_thread(_change, up["id"], received=0)
        raise Refused(409, "The part that had arrived is gone from the disk. Start again at 0.", next_offset=0)
    got, held, whole = 0, bytearray(), False
    try:
        async for piece in stream:
            got += len(piece)
            if got > CHUNK_BYTES:
                raise Refused(413, f"A chunk may hold at most {CHUNK_BYTES} bytes. Nothing of this one was kept.", next_offset=offset)
            if got > left:
                raise Refused(413, f"This is more than the {up['size_bytes']} bytes that were announced. Nothing of this chunk was kept.", next_offset=offset)
            held += piece
            if len(held) >= MB:
                full, held = held, bytearray()
                await asyncio.to_thread(f.write, full)
        if not got:
            raise Refused(422, "The chunk is empty.", next_offset=offset)
        await asyncio.to_thread(f.write, held)
        await asyncio.to_thread(_keep, f)
        whole = True
    finally:
        if not whole:
            f.truncate(offset)
        f.close()
        if got and not whole:  # something arrived, so the link lives on
            await asyncio.to_thread(_change, up["id"], last_at=_now())
    if got == left:
        return await asyncio.to_thread(_finish, up)
    await asyncio.to_thread(_change, up["id"], received=offset + got, last_at=_now())
    return {**_public(up), "next_offset": offset + got, "expires_at": (_now() + SILENCE).isoformat()}


def _public(up: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in up.items() if k not in ("id", "sha256")}


def status(token: str) -> Dict[str, Any]:
    """Where an upload stands. Asking does not keep the link alive."""
    if not _TOKEN.match(token or ""):
        raise Refused(404, "This upload link does not exist.")
    return _public(_find(_hash(token), False))


def attached(sub_ids: List[str]) -> Dict[str, List[Dict[str, Any]]]:
    """The large files of each of these entries, oldest first. Metadata only."""
    session = db.SessionLocal()
    try:
        out: Dict[str, List[Dict[str, Any]]] = {}
        for r in session.query(UploadRow).filter(UploadRow.submission_id.in_(sub_ids), UploadRow.status == "done").order_by(UploadRow.last_at).all():
            out.setdefault(r.submission_id, []).append({"id": r.id, "name": r.name, "size_bytes": r.size_bytes, "sha256": r.sha256, "uri": r.uri, "kind": kind_of(r.name), "added_at": r.last_at.isoformat()})
        return out
    finally:
        session.close()


def file_of(upload_id: str) -> Optional[Dict[str, str]]:
    session = db.SessionLocal()
    try:
        row = session.query(UploadRow).filter(UploadRow.id == upload_id, UploadRow.status == "done").first()
        path = path_for(row.uri) if row else None
        return {"path": path, "name": row.name} if path else None
    finally:
        session.close()


def sweep() -> int:
    """Ends the links that have been silent for too long and removes what they left. Says how many."""
    parts = os.listdir(PARTS) if os.path.isdir(PARTS) else []  # before the table is read: a row is always there before its file
    session = db.SessionLocal()
    try:
        late = [r for r in session.query(UploadRow).filter(UploadRow.status == "open", UploadRow.last_at < _now() - SILENCE).all() if r.token_hash not in _BUSY]
        for r in late:
            _close(r, "expired", "The link expired because nothing arrived for too long. The unfinished file was deleted: ask for a new link.")
        session.query(UploadRow).filter(UploadRow.status.in_(("failed", "expired")), UploadRow.last_at < _now() - REMEMBER).delete()
        session.commit()
        going = {f"{i}.part" for (i,) in session.query(UploadRow.id).filter(UploadRow.status == "open").all()}
    finally:
        session.close()
    for name in parts:
        if name.endswith(".part") and name not in going:
            _drop(os.path.join(PARTS, name))
    return len(late)


async def sweep_loop():
    while True:
        try:
            ended = await asyncio.to_thread(sweep)
            if ended:
                print(f"[uploads] {ended} unfinished upload(s) expired and were removed", flush=True)
        except Exception as exc:
            print(f"[uploads] clean-up stopped: {type(exc).__name__}: {exc}", flush=True)
        await asyncio.sleep(60)
