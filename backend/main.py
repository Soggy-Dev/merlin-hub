import asyncio
import base64
import hashlib
import hmac
import json
import os
import shutil
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Literal, Optional, Set, Tuple
from urllib.parse import urlparse

from fastapi import FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError
from starlette.requests import ClientDisconnect

import agents
import auditor
import big_files
import chatgpt_files
import db
import details
import expert
import light
import handoffs
import merlin_router
import mcp_tools
import missing
import quota
import research
import room
import spend
import stored
import topics
from artifacts import HANDOFF_ROOT, scan_upload_folder
from auditor import process_submission, sort_later_loop
from db import (
    TRASH_DAYS,
    add_reply,
    archive_bulk,
    backfill_artifacts,
    change_many,
    create_handoff,
    delete_submission,
    export_hold,
    export_topics,
    get_handoff,
    get_submission,
    init_db,
    list_handoffs,
    list_submissions,
    newest_replies,
    past_trash_time,
    set_export,
    set_export_hold,
    set_export_topic,
    set_flags,
    set_rating,
    set_topic,
    set_handoff_active,
    trash_tests,
)
from guard import ALLOWED_ORIGINS, OriginGuard
from unpacker import UPLOAD_ROOT, catalog, unpack_submission_files
from watchers import poll_github_repos_loop, watch_inbox_loop

INGEST_SECRET = os.getenv("MERLIN_INGEST_SECRET", "").strip()
SAMPLE_INGEST_SECRET = "merlin-local-secret-change-me"  # the value in .env.example, so it is public
ACTIVE_SOCKETS: Set[WebSocket] = set()


async def broadcast_event(event: dict):
    dead = []
    for ws in list(ACTIVE_SOCKETS):
        try:
            await ws.send_json(event)
        except Exception:
            dead.append(ws)
    for ws in dead:
        ACTIVE_SOCKETS.discard(ws)


async def trigger_ingest(
    source_agent: str,
    title: str,
    summary: str,
    domain: Optional[str],
    raw_files: List[Tuple[str, bytes]],
    metrics: List[dict],
    is_test: bool = False,
    extra: Optional[Dict[str, Any]] = None,
) -> str:
    sub_id = uuid.uuid4().hex[:8]
    unpacked = {**await asyncio.to_thread(unpack_submission_files, sub_id, source_agent, raw_files), "details": extra or {}}
    await _start_processing(sub_id, source_agent, title, summary, domain, unpacked, metrics, is_test)
    return sub_id


async def register_handoff_submission(data: Dict[str, Any], files: List[Tuple[str, str]], artifacts: List[dict]) -> str:
    """The entry for a published bundle. Its files stay in handoffs/; nothing is copied."""
    unpacked = {**await asyncio.to_thread(catalog, files, data["source_agent"]), "artifacts": artifacts}
    unpacked["files"] = [a["name"] for a in artifacts]  # includes files held in a release, not only local ones
    summary = data["summary"] or f"Hand-off {data['revision']}/{data['run_id']}."
    await _start_processing(
        data["submission_id"], data["source_agent"], data["title"], summary, data["division"], unpacked, [], data["is_test"]
    )
    return data["submission_id"]


async def _start_processing(
    sub_id: str,
    source_agent: str,
    title: str,
    summary: str,
    domain: Optional[str],
    unpacked: Dict[str, Any],
    metrics: List[dict],
    is_test: bool,
):
    await broadcast_event(
        {
            "submission_id": sub_id,
            "agent": source_agent,
            "domain": domain or "ALL",
            "stage": "INGESTED",
            "message": f"M.E.R.L.I.N. received '{title}' from {source_agent} ({len(unpacked['files'])} file(s), {len(unpacked['images'])} image(s)).",
            "payload": {"title": title, "files": unpacked["files"]},
        }
    )

    asyncio.create_task(
        process_submission(
            sub_id=sub_id,
            source_agent=source_agent,
            title=title,
            summary=summary,
            domain_hint=domain,
            unpacked=unpacked,
            reported_metrics=metrics,
            event_cb=broadcast_event,
            is_test=is_test,
        )
    )


def _refuse_sample_secret():
    """Anyone can read the sample secret on GitHub, so running with it is the same as having none."""
    if INGEST_SECRET == SAMPLE_INGEST_SECRET:
        raise RuntimeError(
            "MERLIN_INGEST_SECRET is still the sample value from .env.example. Put a long random value in .env "
            "(openssl rand -hex 32), then run: docker compose up -d backend"
        )


def _remove_for_good(sub_id: str) -> None:
    delete_submission(sub_id)
    shutil.rmtree(os.path.join(UPLOAD_ROOT, sub_id), ignore_errors=True)


async def _empty_trash_loop():
    """Removes what has been in the trash for 30 days."""
    while True:
        try:
            for sub_id in await asyncio.to_thread(past_trash_time):
                await asyncio.to_thread(_remove_for_good, sub_id)
                print(f"[trash] {sub_id} removed after {TRASH_DAYS} days", flush=True)
        except Exception as exc:
            print(f"[trash] stopped: {type(exc).__name__}: {exc}", flush=True)
        await asyncio.sleep(6 * 3600)


@asynccontextmanager
async def lifespan(app: FastAPI):
    _refuse_sample_secret()
    init_db()
    backfill_artifacts(scan_upload_folder)
    inbox_task = asyncio.create_task(watch_inbox_loop(trigger_ingest))
    github_task = asyncio.create_task(poll_github_repos_loop(trigger_ingest))
    handoff_task = asyncio.create_task(handoffs.watch_handoffs_loop(register_handoff_submission))
    retry_task = asyncio.create_task(auditor.auto_audit_loop(broadcast_event))  # ends at once unless MERLIN_AUTO_AUDIT is on
    sort_task = asyncio.create_task(sort_later_loop())
    trash_task = asyncio.create_task(_empty_trash_loop())
    uploads_task = asyncio.create_task(big_files.sweep_loop())
    yield
    uploads_task.cancel()
    trash_task.cancel()
    inbox_task.cancel()
    github_task.cancel()
    handoff_task.cancel()
    retry_task.cancel()
    sort_task.cancel()


app = FastAPI(
    title="M.E.R.L.I.N. — Multi-agent Executive Reasoning, Logistics & Intelligence Network",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(ALLOWED_ORIGINS),
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-Merlin-Secret"],
)
app.add_middleware(OriginGuard)  # added last, so it runs first

@app.exception_handler(room.NoRoom)
async def no_room(request: Request, exc: room.NoRoom):
    return JSONResponse(status_code=507, content={"detail": str(exc)})


class KeptFiles(StaticFiles):
    """Stored files as the pages show them. Any type is stored, so a page or a drawing among them must never run a script here."""

    def file_response(self, *args: Any, **kwargs: Any) -> Response:
        answer = super().file_response(*args, **kwargs)
        answer.headers["X-Content-Type-Options"] = "nosniff"
        answer.headers["Content-Security-Policy"] = "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:"
        return answer


os.makedirs(UPLOAD_ROOT, exist_ok=True)
app.mount("/uploads", KeptFiles(directory=UPLOAD_ROOT), name="uploads")
os.makedirs(HANDOFF_ROOT, exist_ok=True)
app.mount("/handoffs", KeptFiles(directory=HANDOFF_ROOT), name="handoffs")


class InlineFile(BaseModel):
    name: str = Field(..., min_length=1, max_length=200, description="File name, e.g. 'build_bracket.py'")
    content: str = Field(..., description="The complete file, not an excerpt")
    encoding: Literal["utf-8", "base64"] = "utf-8"


MAX_INLINE_FILES = 20
MAX_INLINE_BYTES = 8 * 1024 * 1024  # the public gateway stops at 1 MB per request; STEP files go through handoffs/


def _decode_inline(files: List[InlineFile]) -> List[Tuple[str, bytes]]:
    """Files sent inside a JSON body. Raises ValueError rather than storing a partial set."""
    if len(files) > MAX_INLINE_FILES:
        raise ValueError(f"At most {MAX_INLINE_FILES} inline files.")
    out = []
    for f in files:
        try:
            data = f.content.encode("utf-8") if f.encoding == "utf-8" else base64.b64decode(f.content, validate=True)
        except ValueError:
            raise ValueError(f"{f.name}: content is not valid {f.encoding}.")
        if not data:
            raise ValueError(f"{f.name}: file is empty.")
        out.append((f.name, data))
    if sum(len(d) for _, d in out) > MAX_INLINE_BYTES:
        raise ValueError("Inline files are too large. Put them in handoffs/<revision>/<run_id>/ instead.")
    return out


class JsonIngestRequest(BaseModel):
    source_agent: str = Field(default="UNKNOWN", description="An ID from agents.json, e.g. CLAUDE, CHATGPT or USER")
    title: str = Field(..., description="Short title e.g. 'CFD Run 14 Results' or 'Weekly orders'")
    summary: str = Field(..., description="Finished deliverable summary, findings, and assumptions")
    domain: Any = Field(default=None, description=f"Optional: {', '.join(topics.IDS)}. Sorted by the local model if omitted")
    division: Any = Field(default=None, description="The same as domain; if both are sent, this one counts")
    metrics: List[Dict] = Field(default_factory=list, description="List of {label, value, unit} numeric claims")
    is_test: bool = Field(default=False, description="Tag as a test/smoke entry: stored, but never sent to an LLM for audit")
    files: List[InlineFile] = Field(default_factory=list, description="Raw scripts, logs and small text files, sent whole")
    confidence: Any = None  # these six are optional and checked in details.py
    assumptions: Any = None
    next_steps: Any = None
    series: Any = None
    equations: Any = None
    cfd: Any = None


def _require_secret(x_merlin_secret: Optional[str]):
    """Adding an entry, publishing a hand-off or using /mcp needs the shared secret from .env."""
    if not INGEST_SECRET:
        raise HTTPException(status_code=503, detail="Set MERLIN_INGEST_SECRET to enable this endpoint")
    if not x_merlin_secret or not hmac.compare_digest(x_merlin_secret.encode(), INGEST_SECRET.encode()):
        raise HTTPException(status_code=401, detail="Invalid or missing X-Merlin-Secret header")


class HandoffArtifact(BaseModel):
    name: str = Field(..., max_length=256)
    sha256: str = Field(..., pattern=r"^[0-9a-fA-F]{64}$")
    size_bytes: int = Field(..., ge=0)
    uri: str = Field(..., max_length=1024)


class HandoffCreateRequest(BaseModel):
    division: str = Field(..., max_length=32)
    title: str = Field(..., max_length=256)
    summary: str = ""
    commit_sha: str = Field(..., pattern=r"^[0-9a-fA-F]{7,64}$")
    manifest_sha256: str = Field(..., pattern=r"^[0-9a-fA-F]{64}$")
    artifacts: List[HandoffArtifact] = Field(..., min_length=1, max_length=200)


class HandoffPublishRequest(BaseModel):
    revision: str = Field(..., description="Folder under handoffs/, e.g. REV-A")
    run_id: str = Field(..., description="Folder under handoffs/<revision>/, one per iteration")


class HandoffActiveRequest(BaseModel):
    is_active: bool


def _details(given: Any) -> Dict[str, Any]:
    """The optional parts of an entry, or 422 with what is wrong. Nothing is stored in part."""
    try:
        given = json.loads(given or "{}") if isinstance(given, str) else given
        if not isinstance(given, dict):
            raise ValueError("the optional fields must be an object")
        return details.clean(given)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


def _topic(name: str) -> str:
    found = topics.resolve(name)
    if not found:
        raise HTTPException(status_code=422, detail=f"The topic must be one of {', '.join(topics.IDS)}")
    return found


def _sent_topic(division: Any, domain: Any, agent: str) -> Optional[str]:
    """The topic that a sender named. Some call it `division`, others `domain`; if both came, division counts. One that isn't a topic is said in the log, and the entry is sorted as if none was sent."""
    name, given = next(((n, v) for n, v in (("division", division), ("domain", domain)) if v is not None and str(v).strip()), ("", None))
    if given is None:
        return None
    if isinstance(given, str) and topics.resolve(given):
        return given.strip().upper()
    print(f"[topics] WARNING: {agent[:32]!r} sent {name}={str(given)[:40]!r}, which isn't a topic, so the entry is sorted as usual", flush=True)
    return None


class FlagsRequest(BaseModel):
    domain: Optional[str] = None
    archived: Optional[bool] = None
    is_test: Optional[bool] = None
    is_baseline: Optional[bool] = None
    rating: Optional[Literal["needs_you", "result", "noise"]] = None
    on_board: Optional[bool] = None
    export: Optional[Literal["cleared", "controlled"]] = None  # the owner's word on export control


class ExportHoldRequest(BaseModel):
    on: bool


class ExportTopicRequest(BaseModel):
    topic: str
    on: bool


class GpuRequest(BaseModel):
    to: Literal["paused", "auto"]


class ManyRequest(BaseModel):
    ids: List[str] = Field(..., min_length=1, max_length=500)
    action: Literal["archive", "unarchive", "trash", "restore"]


class BulkArchiveRequest(BaseModel):
    kind: str = Field(..., description="quota_errors or tests")


@app.get("/api/health")
async def health():
    return {"status": "online", "network": "M.E.R.L.I.N.", "environment": "local"}


@app.post("/api/light")
async def api_light(on: bool = True):
    """Asked again and again by the hall while memory is short or its light page is open. See light.py."""
    if not on:
        light.end()
    else:
        new = not light.on()
        light.keep()
        if new:
            asyncio.create_task(light.send_away(*light.base_and_model()))
    return {"light": light.on()}


def _with_replies(items: List[dict]) -> List[dict]:
    """For our own pages only. The entries that agents read never carry another agent's mail."""
    ids = [i["id"] for i in items]
    found, large, kept, lacks = newest_replies(ids), big_files.attached(ids), stored.for_pages(ids), missing.of_entries(ids)
    return [{**i, "reply": found.get(i["id"]), "large_files": large.get(i["id"], []), "stored": kept.get(i["id"], []), "files_missing": lacks.get(i["id"], [])} for i in items]


@app.get("/api/submissions")
async def api_list_submissions(
    domain: Optional[str] = None, archived: bool = False, include_test: bool = True, only_test: bool = False, trashed: bool = False, limit: int = Query(40, ge=1, le=500)
):
    return _with_replies(list_submissions(domain=domain, limit=limit, archived=archived, include_test=include_test, only_test=only_test, trashed=trashed))


@app.get("/api/submissions/{sub_id}")
async def api_get_submission(sub_id: str):
    item = get_submission(sub_id)
    if not item:
        raise HTTPException(status_code=404, detail="Submission not found")
    return _with_replies([item])[0]


@app.get("/api/uploads/{upload_id}/file")
async def api_download_large_file(upload_id: str):
    """Always saved, never shown: a file from an agent is not opened in the browser."""
    found = await asyncio.to_thread(big_files.file_of, upload_id)
    if not found:
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(found["path"], filename=found["name"], media_type="application/octet-stream", headers={"X-Content-Type-Options": "nosniff"})


def _saved(f: Dict[str, Any]) -> FileResponse:
    """A file as it arrived, with its name. Always saved, never shown: a file from an agent is not opened in the browser."""
    return FileResponse(f["_path"], filename=f["name"], media_type="application/octet-stream", headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})


@app.get("/api/files/{file_id}/file")
async def api_download_file(file_id: str):
    """Any file of any entry, for the owner's own pages."""
    try:
        return _saved(await asyncio.to_thread(stored.one, file_id, None))
    except stored.Missing as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.api_route("/download", methods=["GET", "HEAD"], include_in_schema=False)
async def download_by_link(x_merlin_download: str = Header(default=""), x_merlin_secret: Optional[str] = Header(default=None)):
    """The file behind a link from get_file. The gateway takes the note out of the link and puts it in X-Merlin-Download."""
    _require_secret(x_merlin_secret)
    try:
        return _saved(await asyncio.to_thread(stored.behind, x_merlin_download))
    except stored.Missing as exc:
        return JSONResponse({"error": str(exc)}, status_code=404)


async def _new_entry_for_files(agent: str, title: str, summary: str, is_test: bool = False, **more: Any) -> str:
    """An entry whose files arrive after it. It is on record when this returns."""
    sub_id = uuid.uuid4().hex[:8]
    unpacked = {**await asyncio.to_thread(unpack_submission_files, sub_id, agent, more.get("raw_files") or []), "details": more.get("extra") or {}, "coming": sub_id}
    await _start_processing(sub_id, agent, title, summary, more.get("domain"), unpacked, more.get("metrics") or [], is_test)
    if await _on_record(sub_id):
        return sub_id
    raise HTTPException(status_code=503, detail="The entry could not be stored")


async def _on_record(sub_id: str) -> bool:
    """A new entry is stored a moment after it was accepted."""
    for _ in range(100):
        if await asyncio.to_thread(get_submission, sub_id):
            return True
        await asyncio.sleep(0.05)
    return False


async def _lacks(sub_id: str, never_came: Optional[List[str]] = None) -> List[str]:
    """Files that the entry names and doesn't have. The entry is safe by now, so trouble in here is only logged."""
    try:
        if not await _on_record(sub_id):
            return []
        if never_came:
            await asyncio.to_thread(db.note_never_came, sub_id, never_came)
        return (await asyncio.to_thread(missing.of_entries, [sub_id])).get(sub_id, [])
    except Exception as exc:
        print(f"[files] {sub_id}: not looked at for missing files: {type(exc).__name__}", flush=True)
        return []


async def _tell_about_file(sub_id: str, agent: str, name: str) -> None:
    message = f"{'You' if agent == 'USER' else agent} attached {name}."
    await broadcast_event({"submission_id": sub_id, "agent": agent, "domain": "ALL", "stage": "FILE_ATTACHED", "message": message, "payload": {}})


@app.post("/api/files", status_code=201)
async def api_drop_file(request: Request, name: str = Query(..., min_length=1, max_length=400), submission_id: str = Query("", max_length=32), title: str = Query("", max_length=200)):
    """One file that the owner dropped on the hall, as the raw body. Without a submission_id it gets an entry of its own, whose ID the next files of the same drop are sent with."""
    _owner_only(request, "add files")
    length = request.headers.get("content-length", "")
    try:
        name = big_files.clean_name(name)
        if int(length or 0) > big_files.MAX_BYTES:
            raise big_files.Refused(413, f"{name} is too big: the limit is {room.say(big_files.MAX_BYTES)}.")
        room.check(int(length or 0))
        new = "" if submission_id else await _new_entry_for_files("USER", title.strip() or os.path.splitext(name)[0], "Files you dropped onto M.E.R.L.I.N.")
        try:
            done = await big_files.take(submission_id or new, "USER", name, request.stream(), int(length or 0))
        except BaseException:
            if new:  # nothing arrived, so there is nothing to keep an entry for
                await asyncio.to_thread(_remove_for_good, new)
            raise
    except big_files.Refused as exc:
        raise HTTPException(status_code=exc.code, detail=str(exc))
    except ClientDisconnect:
        return Response(status_code=400)
    await _tell_about_file(done["submission_id"], "USER", done["file_name"])
    return done


class FileToolRequest(BaseModel):
    agent: str
    arguments: Dict[str, Any] = Field(default_factory=dict)


@app.post("/api/file-tools/{name}")
async def api_file_tool(name: str, req: FileToolRequest, x_merlin_secret: Optional[str] = Header(default=None)):
    """The file tools for the connector on this computer (mcp_server/). It fetches the file itself with the note in `download`."""
    _require_secret(x_merlin_secret)
    agent = agents.known(req.agent)
    try:
        if name == "get_file":
            f = await asyncio.to_thread(stored.one, str(req.arguments.get("file_id")), agent)
            return {**stored.public(f), "download": stored.link(f, agent, "here").split("/")[4]}
        if name not in mcp_tools.FILE_TOOL_NAMES:
            raise HTTPException(status_code=404, detail="No such tool")
        return (await asyncio.to_thread(mcp_tools.call_file_tool, name, req.arguments, agent, ""))["structuredContent"]
    except (stored.Missing, mcp_tools.ToolError) as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.api_route("/upload", methods=["GET", "PUT", "POST"], include_in_schema=False)
async def upload_chunk(request: Request, offset: int = Query(0, ge=0), x_merlin_upload: str = Header(default=""), x_merlin_secret: Optional[str] = Header(default=None)):
    """One chunk of a large file, or with GET how far it is. The gateway takes the token out of the link and puts it in X-Merlin-Upload."""
    _require_secret(x_merlin_secret)
    try:
        if request.method == "GET":
            return await asyncio.to_thread(big_files.status, x_merlin_upload)
        done = await big_files.receive(x_merlin_upload, offset, request.stream())
    except big_files.Refused as exc:
        return JSONResponse({"error": str(exc), **exc.more}, status_code=exc.code)
    except ClientDisconnect:
        return Response(status_code=400)  # nobody is there to read it
    agent = done.pop("agent", "")
    if done["status"] == "done":
        await _tell_about_file(done["submission_id"], agent, done["file_name"])
        done["files_still_missing"] = await _lacks(done["submission_id"])
    return done


@app.post("/api/entry-files", status_code=201)
async def api_add_file(
    request: Request, name: str = Query(..., min_length=1, max_length=400), submission_id: str = Query(..., max_length=32), agent: str = Query(..., max_length=32),
    x_merlin_secret: Optional[str] = Header(default=None),
):
    """One file for an entry that is already there, as the raw body, from the connector on this computer (mcp_server/). Only the entry's own sender adds to it."""
    _require_secret(x_merlin_secret)
    agent, length = agents.known(agent), request.headers.get("content-length", "")
    item = await asyncio.to_thread(get_submission, submission_id)
    if not item or item["deleted_at"] or item["source_agent"] != agent:
        raise HTTPException(status_code=404, detail=f"No entry with ID {submission_id} that you submitted.")
    try:
        done = await big_files.take(submission_id, agent, name, request.stream(), int(length) if length.isdigit() else 0)
    except big_files.Refused as exc:
        raise HTTPException(status_code=exc.code, detail=str(exc))
    except ClientDisconnect:
        return Response(status_code=400)
    await _tell_about_file(submission_id, agent, done["file_name"])
    return {**done, "files_still_missing": await _lacks(submission_id)}


class ReplyRequest(BaseModel):
    text: str = Field(..., max_length=8000)


async def _tell_about_reply(done: dict, agent: str, stage: str, message: str):
    """Pages read the entry again. The words themselves are not sent around."""
    await broadcast_event({"submission_id": done["submission_id"], "agent": agent, "domain": "ALL", "stage": stage, "message": message, "payload": {}})


@app.post("/api/submissions/{sub_id}/reply", status_code=201)
async def api_approve_reply(sub_id: str, req: ReplyRequest, request: Request):
    """The owner approves what they wrote. From here on its agent can read it. Only our own pages may do this, no program and no agent."""
    if (request.headers.get("origin") or "").lower() not in ALLOWED_ORIGINS:
        raise HTTPException(status_code=403, detail="Replies are approved in the hall or the dashboard")
    item = get_submission(sub_id)
    if not item or item["deleted_at"]:
        raise HTTPException(status_code=404, detail="Submission not found")
    if not agents.answers(item["source_agent"]):
        raise HTTPException(status_code=409, detail="This sender has no app to answer in")
    words = req.text.strip()
    if not words:
        raise HTTPException(status_code=422, detail="The reply is empty")
    done = add_reply(sub_id, words)
    if not done:
        raise HTTPException(status_code=404, detail="Submission not found")
    await _tell_about_reply(done, item["source_agent"], "REPLY_APPROVED", "A reply is approved and waits to be picked up.")
    return done


async def _reply_tool(name: str, args: dict, agent: str) -> dict:
    data = await asyncio.to_thread(mcp_tools.call_reply_tool, name, args, agent)
    if name == "ack_reply":
        await _tell_about_reply(data, agent, "REPLY_PICKED_UP", f"{agent} has picked up your reply.")
    return data


class ReplyToolRequest(BaseModel):
    agent: str
    reply_id: Optional[str] = None


@app.post("/api/replies/{name}")
async def api_reply_tool(name: str, req: ReplyToolRequest, x_merlin_secret: Optional[str] = Header(default=None)):
    """The two reply tools for the connector on this computer (mcp_server/), which logs in with the ingest secret as it does for entries."""
    _require_secret(x_merlin_secret)
    agent = agents.known(req.agent)
    if name not in mcp_tools.REPLY_TOOL_NAMES or not agents.answers(agent):
        raise HTTPException(status_code=404, detail="No such tool for this agent")
    try:
        return await _reply_tool(name, {"reply_id": req.reply_id}, agent)
    except mcp_tools.ToolError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


def _owner_only(request: Request, what: str) -> None:
    if (request.headers.get("origin") or "").lower() not in ALLOWED_ORIGINS:
        raise HTTPException(status_code=403, detail=f"Only the hall or the dashboard may {what}")


@app.get("/api/export-topics")
async def api_export_topics():
    """The projects whose work is all export controlled, so that no cloud model sees it."""
    return {"topics": export_topics(), "hold": export_hold()}


@app.post("/api/export-hold")
async def api_set_export_hold(req: ExportHoldRequest, request: Request):
    """Whether a new entry that mentions export control or a military use waits for the owner."""
    _owner_only(request, "change what is export controlled")
    return {"hold": set_export_hold(req.on)}


@app.post("/api/export-topics")
async def api_set_export_topic(req: ExportTopicRequest, request: Request):
    _owner_only(request, "change what is export controlled")
    now = set_export_topic(_topic(req.topic), req.on)
    await broadcast_event({"type": "EXPORT_TOPICS", "topics": now})
    return {"topics": now}


async def _router(path: str, body: Optional[dict] = None) -> dict:
    try:
        return await asyncio.to_thread(merlin_router.ask, path, body, 45)
    except (merlin_router.Away, merlin_router.No):
        raise HTTPException(status_code=503, detail="The router on this PC isn't running")


@app.get("/api/gpu")
async def api_gpu():
    """Who has the graphics card, and the owner's switch."""
    return await _router("/gpu")


@app.post("/api/gpu")
async def api_gpu_switch(req: GpuRequest, request: Request):
    """paused: the local models leave the graphics card and stay away. auto: they come and go as games and solvers allow."""
    _owner_only(request, "pause the local models")
    return await _router("/gpu/switch", {"to": req.to})


@app.patch("/api/submissions/{sub_id}")
async def api_update_submission(sub_id: str, req: FlagsRequest, request: Request):
    if req.export is not None:
        _owner_only(request, "say whether it is export controlled")
        if not set_export(sub_id, req.export):
            raise HTTPException(status_code=404, detail="Submission not found")
    if req.domain is not None and not set_topic(sub_id, _topic(req.domain), "you"):
        raise HTTPException(status_code=404, detail="Submission not found")
    if req.rating is not None:
        set_rating(sub_id, req.rating, "you")
    item = set_flags(sub_id, archived=req.archived, is_test=req.is_test, is_baseline=req.is_baseline, on_board=req.on_board)
    if not item:
        raise HTTPException(status_code=404, detail="Submission not found")
    return item


class AuditRequest(BaseModel):
    neon: bool = False  # the dearer model, for the entries that matter
    approve_usd: float = Field(0, ge=0, allow_inf_nan=False)  # the owner saw the most it can cost and said yes. Never more than the month's cap, see api_run_audit
    with_ids: List[str] = Field(default_factory=list, max_length=3)  # later entries that correct this one: the auditor reads them too


def _later(item: Dict[str, Any], ids: List[str]) -> List[Dict[str, Any]]:
    """The corrections that go along. Whatever may not be sent by itself may not go along either."""
    out = []
    for i in dict.fromkeys(ids):
        e = get_submission(i)
        if not e or e["deleted_at"]:
            raise HTTPException(status_code=404, detail=f"There is no entry {i[:32]} to hand along")
        if e["created_at"] <= item["created_at"]:
            raise HTTPException(status_code=409, detail=f"{i} isn't later than this entry, so it can't correct it")
        if e.get("export_state") in ("held", "controlled") or e["audit_route"] == "private":
            raise HTTPException(status_code=409, detail=f"{i} may not leave this PC, so it can't go along")
        out.append(e)
    return out


def _free_chain() -> List[quota.ModelChoice]:
    return quota.build_chain(auditor.GEMINI_MODEL, auditor.gemini_client is not None, auditor.LOCAL_VISION_MODEL)


def _paid_open(best: bool) -> str:
    """Why nothing can go out on the paid key right now. Empty when something can."""
    if auditor.paid_client is None:
        return f"Drone and engineering work only goes to the paid key, and {auditor.PAID_PROBLEM}."
    money = spend.spending.summary()
    if money["stopped"]:
        return f"The paid audits have used {spend.usd(money['spent_usd'] * 1e6)} of this month's {spend.usd(money['cap_usd'] * 1e6)}, so they are stopped until next month."
    chain = quota.paid_chain(best)
    return "" if quota.budget.usable(chain) else quota.budget.why_not(chain)


@app.post("/api/submissions/{sub_id}/audit", status_code=202)
async def api_run_audit(sub_id: str, request: Request, req: Optional[AuditRequest] = None):
    """Explicit, per-submission audit. This is the only path that bypasses the test/duplicate/pause gates. The daily caps and the month's money hold here too."""
    req = req or AuditRequest()
    if (req.neon or req.approve_usd) and (request.headers.get("origin") or "").lower() not in ALLOWED_ORIGINS:
        raise HTTPException(status_code=403, detail="Only the hall or the dashboard may choose Neon or approve a cost")
    if req.approve_usd and req.approve_usd * 1e6 > (cap := spend.limits()["cap"]):  # the owner's own, from the router; the low one when it can't say
        raise HTTPException(status_code=422, detail=f"One audit can't be approved for more than the month's {spend.usd(cap)}")
    item = get_submission(sub_id)
    if not item:
        raise HTTPException(status_code=404, detail="Submission not found")
    if item["deleted_at"]:
        raise HTTPException(status_code=409, detail="It is in the trash. Restore it first")
    if sub_id in auditor.IN_FLIGHT:
        raise HTTPException(status_code=409, detail="An audit is already running for this submission")
    route, chain, limits = item["audit_route"], _free_chain(), ""
    if item.get("export_state") in ("held", "controlled"):
        raise HTTPException(status_code=409, detail="It is export controlled, so it stays on this PC and no cloud model sees it" if item["export_state"] == "controlled" else "First say whether it is export controlled")
    if route == "private":
        raise HTTPException(status_code=409, detail="This is about your own finances, so it is never sent to Gemini")
    later = _later(item, req.with_ids)
    if req.neon and route != "drone":
        raise HTTPException(status_code=409, detail="Neon is only for drone and engineering work")
    try:
        closed = _paid_open(req.neon)
        if route == "drone":  # the entry keeps what it says now
            if closed:
                again = quota.next_daily_reset() if auditor.paid_client is not None and "safety limit is reached" in closed else None
                raise HTTPException(status_code=429 if again else 409, detail={"message": closed, "again_at": again.isoformat()} if again else closed.rstrip("."))
        else:  # the local model may still find that it is drone work; then the paid key decides
            usable, limits = quota.budget.usable(chain), quota.budget.limits(chain)
            if not usable and closed and not await merlin_router.plan_ready(auditor.PLAN):
                wait = quota.budget.next_available_in(chain)
                again = datetime.now(timezone.utc) + timedelta(seconds=wait)  # after the wait is known, so never a moment too early
                raise HTTPException(status_code=429, detail={"message": quota.budget.why_not(chain), "again_at": again.isoformat()})
            limits = f"{limits} This audit uses {usable[0].name}." if limits and usable else ""
    except quota.QuotaDeferred as exc:
        raise HTTPException(status_code=503, detail=f"The audit did not start: {exc.reason}")
    except spend.Stopped as exc:
        raise HTTPException(status_code=503, detail=f"The audit did not start: {exc}")
    auditor.IN_FLIGHT.add(sub_id)
    asyncio.create_task(auditor.audit_stored(item, broadcast_event, best=req.neon, approved=round(req.approve_usd * 1e6), later=later))
    return {"status": "audit_started", "submission_id": sub_id, "notice": limits, "resets_at": quota.next_daily_reset().isoformat()}


class OpinionRequest(BaseModel):
    by: Literal["claude", "codex", "gemini", "grok"]


OPINIONS: Set[Tuple[str, str]] = set()  # what is being asked now


class ResearchRequest(BaseModel):
    question: str = Field(..., min_length=8, max_length=600)


RESEARCHING: Set[str] = set()  # the question Grok is at work on: one at a time


@app.post("/api/research")
async def api_research(request: Request, req: ResearchRequest):
    """Grok looks something up on the web, and its answer becomes an entry. Gemini does when Grok's free week is full, and then `notice` says so. Only the owner's own page can ask. The entry is made even when the page has gone."""
    if (request.headers.get("origin") or "").lower() not in ALLOWED_ORIGINS:
        raise HTTPException(status_code=403, detail="Only the hall or the dashboard may ask Grok")
    if RESEARCHING:
        raise HTTPException(status_code=409, detail="Grok is still busy with your last question")
    question = " ".join(req.question.split())

    async def go() -> Dict[str, Any]:
        try:
            got = await merlin_router.research(question)
            if not got["ok"]:
                return got
            title, summary, extra = research.entry(question, got)
            return {"ok": True, "notice": got.get("note") or "", "id": await trigger_ingest(research.finder(got)[0], title, summary, "RESEARCH", [], [], extra=extra)}
        finally:
            RESEARCHING.discard(question)

    RESEARCHING.add(question)
    got = await asyncio.shield(asyncio.create_task(go()))
    if not got["ok"]:
        raise HTTPException(status_code=409, detail=got["why"].rstrip(".") + ".")
    return {"submission_id": got["id"], "notice": got["notice"]}


@app.post("/api/submissions/{sub_id}/opinion")
async def api_second_opinion(sub_id: str, request: Request, req: OpinionRequest):
    """A second opinion from one of the owner's own plans. Only their button starts it: no agent and no loop can. Answers once it is there; it is kept even when the page has gone."""
    if (request.headers.get("origin") or "").lower() not in ALLOWED_ORIGINS:
        raise HTTPException(status_code=403, detail="Only the hall or the dashboard may ask for a second opinion")
    item = get_submission(sub_id)
    if not item or item["deleted_at"]:
        raise HTTPException(status_code=404, detail="Submission not found")
    if (sub_id, req.by) in OPINIONS:
        raise HTTPException(status_code=409, detail="It is already being asked")

    async def go() -> Dict[str, Any]:
        try:
            return await auditor.second_opinion(item, req.by)
        finally:
            OPINIONS.discard((sub_id, req.by))

    OPINIONS.add((sub_id, req.by))
    got = await asyncio.shield(asyncio.create_task(go()))
    if not got["ok"]:
        raise HTTPException(status_code=409, detail=got["why"])
    entry = get_submission(sub_id)
    await auditor._emit(broadcast_event, sub_id, req.by.upper(), entry["domain"], "SECOND_OPINION", f"A second opinion on '{entry['title']}' is in.", entry)
    return entry


@app.post("/api/submissions/many")
async def api_change_many(req: ManyRequest):
    """Archives, restores or puts in the trash several entries at once. For the dashboard only: no agent tool can reach it."""
    ids = change_many(req.ids, req.action)
    return {"action": req.action, "count": len(ids), "ids": ids}


@app.post("/api/submissions/trash-tests")
async def api_trash_tests():
    """Puts every test entry in the trash, where it can be restored for 30 days."""
    ids = trash_tests()
    return {"action": "trash", "count": len(ids), "ids": ids}


@app.post("/api/submissions/bulk-archive")
async def api_bulk_archive(req: BulkArchiveRequest):
    """Quarantine many rows at once: kind 'quota_errors' (stored 429/5xx text) or 'tests'. Archived rows can be restored."""
    try:
        ids = archive_bulk(req.kind)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return {"status": "archived", "kind": req.kind, "count": len(ids), "ids": ids}


@app.post("/api/handoffs", status_code=201)
async def api_create_handoff(req: HandoffCreateRequest, x_merlin_secret: Optional[str] = Header(default=None)):
    """Registers a hand-off (metadata and hashes only). Requires X-Merlin-Secret; not reachable through the public MCP URL."""
    _require_secret(x_merlin_secret)
    return create_handoff(
        {
            **req.model_dump(),
            "division": _topic(req.division),
            "id": uuid.uuid4().hex[:8],
            "commit_sha": req.commit_sha.lower(),
            "manifest_sha256": req.manifest_sha256.lower(),
        }
    )


@app.post("/api/handoffs/publish", status_code=201)
async def api_publish_handoff(req: HandoffPublishRequest, x_merlin_secret: Optional[str] = Header(default=None)):
    """Checks and hashes handoffs/<revision>/<run_id>/, writes its manifest.json and makes it the active hand-off."""
    _require_secret(x_merlin_secret)
    try:
        return await handoffs.publish(req.revision, req.run_id, register_handoff_submission)
    except handoffs.HandoffError as exc:
        raise HTTPException(status_code=409 if exc.conflict else 422, detail=str(exc))


@app.get("/api/handoffs")
async def api_list_handoffs(division: Optional[str] = None):
    """Every published iteration, newest first."""
    return list_handoffs(_topic(division) if division else None)


@app.get("/api/handoffs/{handoff_id}/verify")
async def api_verify_handoff(handoff_id: str):
    """Re-hashes the files on disk and compares them with the published hand-off."""
    row = get_handoff(handoff_id)
    if not row:
        raise HTTPException(status_code=404, detail="Hand-off not found")
    return await asyncio.to_thread(handoffs.verify, row)


@app.patch("/api/handoffs/{handoff_id}")
async def api_set_handoff_active(handoff_id: str, req: HandoffActiveRequest, x_merlin_secret: Optional[str] = Header(default=None)):
    """Goes back to an earlier hand-off, or withdraws the active one. The record and files are kept."""
    _require_secret(x_merlin_secret)
    row = set_handoff_active(handoff_id, req.is_active)
    if not row:
        raise HTTPException(status_code=404, detail="Hand-off not found")
    return row


class ExpertRequest(BaseModel):
    url: str = Field(..., max_length=2000)
    question: str = Field(..., max_length=300)

    model_config = {"extra": "forbid"}  # the address and the question; there is no field for anything else


@app.post("/api/expert")
async def api_expert(req: ExpertRequest, x_merlin_secret: Optional[str] = Header(default=None)):
    """One public article and one question for Gemini. Only the briefing on this computer asks this; the gateway doesn't forward it."""
    _require_secret(x_merlin_secret)
    try:
        return await expert.ask(req.url, req.question)
    except expert.Refused as e:
        raise HTTPException(status_code=e.code, detail=str(e))


@app.get("/api/usage")
async def api_usage():
    """What today has used of the owner's allowances, for the cards in the hall. Counts only. Empty while the router is away."""
    if not merlin_router.V2:
        return {}
    try:
        return await asyncio.to_thread(merlin_router.ask, "/usage", {"plans": True})
    except (merlin_router.Away, merlin_router.No):
        return {}


@app.get("/api/audit/running")
async def api_audits_running():
    """For a page that waits for an audit. It needs no router, so the wait ends too when the router stopped half-way."""
    return {"audits_in_flight": sorted(auditor.IN_FLIGHT)}


@app.get("/api/audit/status")
async def api_audit_status():
    """What auto-audit does, how many audits are left today on each key and what the paid key has cost this month. No keys."""
    free, paid = _free_chain(), [*quota.paid_chain(), *quota.paid_chain(best=True)] if auditor.paid_client is not None else []
    try:
        models = quota.budget.snapshot(free + paid)
        money = spend.spending.summary()
    except quota.QuotaDeferred as exc:
        raise HTTPException(status_code=503, detail=exc.reason)
    except spend.Stopped as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    kept = quota.budget.kept(free)
    left = lambda rows: 0 if kept and not all(m["paid"] for m in rows) else sum(max(0, m["daily_cap"] - m["calls_today"]) for m in rows if m["daily_cap"] is not None)  # noqa: E731
    one = spend.price(quota.PAID_MODEL, 5000, auditor.LONGEST_ANSWER)  # so many still fit in the month if each cost the most
    fit = 0 if money["stopped"] or not paid else int((money["cap_usd"] - money["spent_usd"]) * 1e6 // one)
    return {
        "auto_audit_enabled": quota.AUTO_AUDIT_ENABLED,
        "gemini_configured": not free[0].local,
        "paid": {"ready": bool(paid), "problem": auditor.PAID_PROBLEM, **money},
        "left_today": {"free": left([m for m in models if not m["paid"]]), "paid": min(fit, left([m for m in models if m["paid"] and m["model"] == quota.PAID_MODEL]))},
        "models": models,
        "resets_at": quota.next_daily_reset().isoformat(),
        "vision_models": [m.name for m in free if m.vision],
        "audits_in_flight": sorted(auditor.IN_FLIGHT),
    }


@app.delete("/api/submissions/{sub_id}")
async def api_delete_submission(sub_id: str):
    """Permanently removes a submission that is in the trash, and its uploaded files."""
    item = get_submission(sub_id)
    if not item:
        raise HTTPException(status_code=404, detail="Submission not found")
    if not item["deleted_at"]:
        raise HTTPException(status_code=409, detail="Put the submission in the trash before deleting it for good")
    _remove_for_good(item["id"])
    return {"status": "deleted", "submission_id": sub_id}


def _taken_in(sub_id: str, count: int, lacks: List[str], agent: str, here: bool = False) -> dict:
    return {"submission_id": sub_id, "status": "ingested", "file_count": count, "files_missing": lacks, "what_is_missing": missing.note(sub_id, lacks, agent, here)}


@app.post("/api/ingest")
async def ingest_multipart(
    source_agent: str = Form("USER"),
    title: str = Form("Deliverable"),
    summary: str = Form(""),
    domain: Optional[str] = Form(None),
    division: Optional[str] = Form(None),
    metrics_json: str = Form("[]"),
    details_json: str = Form("{}"),
    is_test: bool = Form(False),
    never_came_json: str = Form("[]"),
    files: Optional[List[UploadFile]] = File(default=None),
    x_merlin_secret: Optional[str] = Header(default=None),
):
    """
    Universal multipart ingest endpoint for Claude MCP, Codex CLI, local scripts, and the dashboard.
    Accepts ZIP archives (e.g. cfd_run_14.zip), CSVs, Markdown reports, and PNG/JPG images.
    """
    _require_secret(x_merlin_secret)
    raw_files: List[Tuple[str, bytes]] = []
    if files:
        for f in files:
            if f.filename:
                raw_files.append((f.filename, await f.read()))

    try:
        metrics = json.loads(metrics_json or "[]")
    except Exception:
        metrics = []
    extra = _details(details_json)

    sub_id = await trigger_ingest(
        source_agent=source_agent.upper(),
        title=title,
        summary=summary,
        domain=_sent_topic(division, domain, source_agent),
        raw_files=raw_files,
        metrics=metrics,
        is_test=is_test,
        extra=extra,
    )
    try:
        never_came = [os.path.basename(str(n).replace("\\", "/"))[:200] for n in json.loads(never_came_json)][:50]
    except (ValueError, TypeError):
        never_came = []
    agent = source_agent.upper()
    return _taken_in(sub_id, len(raw_files), await _lacks(sub_id, never_came), agent, here=True)


@app.post("/api/ingest/json")
async def ingest_json(
    req: JsonIngestRequest,
    x_merlin_secret: Optional[str] = Header(default=None),
):
    """
    Clean JSON push endpoint designed specifically for ChatGPT Custom GPT Actions (Web & Desktop).
    """
    _require_secret(x_merlin_secret)
    try:
        raw_files = _decode_inline(req.files)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    extra = _details({k: getattr(req, k) for k in details.FIELDS})
    sub_id = await trigger_ingest(
        source_agent=req.source_agent.upper(),
        title=req.title,
        summary=req.summary,
        domain=_sent_topic(req.division, req.domain, req.source_agent),
        raw_files=raw_files,
        metrics=req.metrics,
        is_test=req.is_test,
        extra=extra,
    )
    return _taken_in(sub_id, len(raw_files), await _lacks(sub_id), req.source_agent.upper())


@app.post("/api/webhooks/github")
async def github_webhook(request: Request):
    """Receives GitHub push webhooks. Set the webhook's secret on GitHub to MERLIN_INGEST_SECRET; the signature is checked."""
    raw = await request.body()
    signature = request.headers.get("x-hub-signature-256", "")
    expected = "sha256=" + hmac.new(INGEST_SECRET.encode(), raw, hashlib.sha256).hexdigest()
    if not INGEST_SECRET or not hmac.compare_digest(signature.encode(), expected.encode()):
        _require_secret(request.headers.get("x-merlin-secret"))
    try:
        body = json.loads(raw)
    except ValueError:
        raise HTTPException(status_code=400, detail="Body is not JSON")
    repo = body.get("repository", {}).get("full_name", "github-repo")
    commits = body.get("commits", [])
    if not commits:
        return {"status": "ignored"}

    latest = commits[-1]
    msg = latest.get("message", "GitHub push")
    author = latest.get("author", {}).get("name", "Contributor")
    added = latest.get("added", [])
    modified = latest.get("modified", [])
    report = f"Repository: {repo}\nAuthor: {author}\nCommit: {msg}\nAdded: {added}\nModified: {modified}"

    sub_id = await trigger_ingest(
        source_agent="GITHUB",
        title=f"[{repo}] {msg.splitlines()[0][:80]}",
        summary=f"GitHub push by {author}: {msg}",
        domain=None,
        raw_files=[("github_push.txt", report.encode("utf-8"))],
        metrics=[],
    )
    return {"submission_id": sub_id, "status": "ingested"}


# --- Streamable HTTP MCP endpoint (stateless, JSON responses only) ---

MCP_PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
MCP_ALLOWED_ORIGIN_HOSTS = {"localhost", "127.0.0.1", "chatgpt.com", "chat.openai.com"}


def _mcp_agent(request: Request) -> str:
    """Who is calling. The gateway stamps X-Merlin-Mcp-Agent from the token that was used, so an agent cannot claim another's work."""
    return agents.known(request.headers.get("x-merlin-mcp-agent", ""))


def _submit_tool_for(agent: str) -> dict:
    """An agent whose sources nobody has checked is told to say which claims come from them."""
    if agent == "CHATGPT":  # the only one that can hand over a file from its chat, see chatgpt_files.py
        schema = MCP_SUBMIT_TOOL["inputSchema"]
        return {
            **MCP_SUBMIT_TOOL,
            "description": MCP_SUBMIT_TOOL["description"].replace(BIG_FILES, "Put every other file, e.g. STEP, ZIP, PDF or an image, in 'attachments': it arrives whole and unchanged."),
            "inputSchema": {**schema, "properties": {**schema["properties"], "attachments": chatgpt_files.SCHEMA}},
            "_meta": {"openai/fileParams": ["attachments"]},
        }
    if not agents.notice(agent):
        return MCP_SUBMIT_TOOL
    extra = " Start every claim taken from a post on X with 'X (unverified):' and give the post's link. Entries sent here are marked as unverified."
    return {**MCP_SUBMIT_TOOL, "description": MCP_SUBMIT_TOOL["description"] + extra}


BIG_FILES = "STEP, Blender, ZIP and all other files that aren't short text do not fit here: submit the entry first, then call request_upload with its ID. It takes every file type."
MCP_SUBMIT_TOOL = {
    "name": "submit_to_merlin",
    "description": (
        "Push a finished engineering or business deliverable to M.E.R.L.I.N. "
        "for mathematical verification, consensus checking, trend tracking, and charting. "
        "Attach the raw scripts behind the work in 'files'; an entry without files stores text only. "
        f"{BIG_FILES} The user's other AIs can open every file stored here. "
        "Attach every file that you name: the answer says at once which ones are missing."
    ),
    "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False},
    "inputSchema": {
        "type": "object",
        "properties": {
            "files": {
                "type": "array",
                "maxItems": MAX_INLINE_FILES,
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "description": "File name, e.g. 'build_bracket.py'"},
                        "content": {"type": "string", "description": "The complete file, never shortened"},
                        "encoding": {"type": "string", "enum": ["utf-8", "base64"], "description": "Default utf-8"},
                    },
                    "required": ["name", "content"],
                },
                "description": "Raw scripts, logs and small text files. The whole request must stay under 1 MB.",
            },
            "title": {"type": "string", "description": "Short title, e.g. 'CFD Run 14 Results'"},
            "summary": {"type": "string", "description": "Concise summary of findings, changes, and assumptions"},
            "division": {
                "type": "string",
                "enum": list(topics.IDS),
                "description": "Optional topic. Leave it out unless you are sure: the hub sorts every entry itself",
            },
            "domain": {"type": "string", "enum": list(topics.IDS), "description": "Another name for division. Send one of the two; if both come, division counts"},
            "metrics": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "label": {"type": "string"},
                        "value": {"type": "number"},
                        "unit": {"type": "string"},
                    },
                    "required": ["label", "value"],
                },
                "description": "Key numeric claims for M.E.R.L.I.N. to verify",
            },
            "is_test": {
                "type": "boolean",
                "description": "Set true for test/smoke entries: they are stored but never sent to an LLM for audit",
            },
            **details.schema(),
        },
        "required": ["title", "summary"],
    },
}


def _mcp_result(msg_id, result: dict) -> JSONResponse:
    return JSONResponse({"jsonrpc": "2.0", "id": msg_id, "result": result})


def _mcp_error(msg_id, code: int, message: str, status_code: int = 200) -> JSONResponse:
    return JSONResponse(
        {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}},
        status_code=status_code,
    )


def _mcp_tool_text(msg_id, text: str, is_error: bool = False) -> JSONResponse:
    return _mcp_result(msg_id, {"content": [{"type": "text", "text": text}], "isError": is_error})


async def _mcp_submit(msg_id, args: dict, source_agent: str) -> JSONResponse:
    title = args.get("title")
    summary = args.get("summary")
    metrics = args.get("metrics") or []
    is_test = args.get("is_test", False)

    if not isinstance(is_test, bool):
        return _mcp_tool_text(msg_id, "'is_test' must be a boolean.", True)
    if not isinstance(title, str) or not title.strip() or not isinstance(summary, str) or not summary.strip():
        return _mcp_tool_text(msg_id, "'title' and 'summary' are required non-empty strings.", True)
    if not isinstance(metrics, list) or not all(
        isinstance(m, dict) and "label" in m and "value" in m for m in metrics
    ):
        return _mcp_tool_text(msg_id, "'metrics' must be a list of objects with 'label' and 'value'.", True)

    files = args.get("files") or []
    try:
        if not isinstance(files, list):
            raise ValueError("'files' must be a list.")
        raw_files = _decode_inline([InlineFile.model_validate(f) for f in files])
    except ValidationError:
        return _mcp_tool_text(msg_id, "Each item in 'files' needs 'name' and 'content' text; 'encoding' is utf-8 or base64.", True)
    except ValueError as exc:
        return _mcp_tool_text(msg_id, str(exc), True)

    try:
        extra = details.clean(args)
    except ValueError as exc:
        return _mcp_tool_text(msg_id, f"{exc}. This field is optional: correct it or leave it out.", True)

    given: List[dict] = []
    if source_agent == "CHATGPT" and args.get("attachments"):
        try:
            given = chatgpt_files.check(args["attachments"])
        except big_files.Refused as exc:
            return _mcp_tool_text(msg_id, f"Nothing was submitted. {exc}", True)
    topic = _sent_topic(args.get("division"), args.get("domain"), source_agent)
    arrived: List[dict] = []
    try:
        if given:
            sub_id = await _new_entry_for_files(source_agent, title, summary, is_test, raw_files=raw_files, domain=topic, metrics=metrics, extra=extra)
            arrived = await _attach(sub_id, source_agent, given)
        else:
            sub_id = await trigger_ingest(
                source_agent=source_agent, title=title, summary=summary, domain=topic, raw_files=raw_files, metrics=metrics, is_test=is_test, extra=extra
            )
    except Exception as exc:
        return _mcp_tool_text(msg_id, f"Ingest failed: {exc}", True)
    if is_test:
        note = "Tagged as a test entry; no LLM audit will run."
    elif quota.AUTO_AUDIT_ENABLED:
        note = "Audit is queued."
    else:
        note = "Auto-audit is paused; it is stored and waiting."
    lacks = missing.note(sub_id, await _lacks(sub_id, _not_arrived(arrived)), source_agent)
    return _mcp_tool_text(msg_id, f"Submitted to M.E.R.L.I.N. (ID: {sub_id}) from {source_agent} with {len(raw_files) + len(given)} file(s). {note}{_said_of(arrived)}{lacks and ' ' + lacks}")


def _not_arrived(files: List[dict]) -> List[str]:
    return [f["file_name"] for f in files if f["status"] == "failed"]


def _said_of(files: List[dict]) -> str:
    return " Attachments: " + json.dumps(files, ensure_ascii=False) if files else ""


async def _attach(sub_id: str, agent: str, given: List[dict]) -> List[dict]:
    return await chatgpt_files.attach(sub_id, agent, given, lambda done: _tell_about_file(sub_id, agent, done["file_name"]))


async def _mcp_attach(msg_id, args: dict, agent: str) -> JSONResponse:
    """ChatGPT adds files to an entry of its own."""
    try:
        given = chatgpt_files.check(args.get("attachments"))
        item = await asyncio.to_thread(get_submission, str(args.get("submission_id"))[:32])
        if not item or item["deleted_at"] or item["source_agent"] != agent or not given:
            raise big_files.Refused(404, "This needs the ID of an entry that you submitted, and at least one file.")
    except big_files.Refused as exc:
        return _mcp_tool_text(msg_id, str(exc), True)
    files = await _attach(item["id"], agent, given)
    lacks = await _lacks(item["id"], _not_arrived(files))
    return _mcp_tool_text(msg_id, json.dumps({"submission_id": item["id"], "files": files, "files_still_missing": lacks}, ensure_ascii=False), all(f["status"] == "failed" for f in files))


@app.post("/mcp")
async def mcp_endpoint(request: Request, x_merlin_secret: Optional[str] = Header(default=None)):
    _require_secret(x_merlin_secret)

    # Block browser pages on other sites (DNS rebinding); non-browser clients send no Origin.
    origin = request.headers.get("origin")
    if origin and urlparse(origin).hostname not in MCP_ALLOWED_ORIGIN_HOSTS:
        return _mcp_error(None, -32600, "Origin not allowed", 403)

    try:
        message = await request.json()
    except Exception:
        return _mcp_error(None, -32700, "Parse error", 400)
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return _mcp_error(None, -32600, "Invalid request", 400)

    method = message.get("method")
    # Notifications and client responses carry no reply.
    if "id" not in message or method is None:
        return Response(status_code=202)

    msg_id = message["id"]
    params = message.get("params") or {}
    if not isinstance(params, dict):
        return _mcp_error(msg_id, -32602, "Invalid params")

    if method == "initialize":
        requested = params.get("protocolVersion")
        return _mcp_result(
            msg_id,
            {
                "protocolVersion": requested if requested in MCP_PROTOCOL_VERSIONS else MCP_PROTOCOL_VERSIONS[0],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "merlin", "version": "1.2.0"},
                "instructions": mcp_tools.INSTRUCTIONS,
            },
        )
    if method == "ping":
        return _mcp_result(msg_id, {})
    agent = _mcp_agent(request)  # an agent missing from agents.json may neither read nor submit
    may_read, may_submit = agents.may(agent, "read"), agents.may(agent, "submit")
    print(f"[mcp] {agent} {method} {str(params.get('name', ''))[:40]!r}", flush=True)
    if method == "tools/list":
        tools = ([_submit_tool_for(agent)] if may_submit else []) + ([*mcp_tools.FILE_TOOLS, *mcp_tools.READ_TOOLS] if may_read else [])
        tools += [mcp_tools.ATTACH_TOOL if agent == "CHATGPT" else mcp_tools.UPLOAD_TOOL] if may_submit else []
        tools += list(mcp_tools.REPLY_TOOLS) if may_read or may_submit else []
        return _mcp_result(msg_id, {"tools": tools})
    if method == "tools/call":
        args = params.get("arguments") or {}
        name = params.get("name")
        if not isinstance(args, dict):
            return _mcp_error(msg_id, -32602, "Invalid arguments")
        mine = name in mcp_tools.REPLY_TOOL_NAMES and (may_read or may_submit)
        sends = name == "request_upload" and may_submit
        if mine or sends or (name in mcp_tools.READ_TOOL_NAMES and may_read):
            try:
                if sends:
                    data = await asyncio.to_thread(mcp_tools.call_upload_tool, args, agent, request.headers.get("x-merlin-public-host", ""))
                else:
                    data = await (_reply_tool(name, args, agent) if mine else asyncio.to_thread(mcp_tools.call_read_tool, name, args))
            except mcp_tools.ToolError as exc:
                return _mcp_tool_text(msg_id, str(exc), True)
            return _mcp_result(
                msg_id,
                {"content": [{"type": "text", "text": json.dumps(data, default=str)}], "structuredContent": data, "isError": False},
            )
        if name in mcp_tools.FILE_TOOL_NAMES and may_read:
            try:
                return _mcp_result(msg_id, await asyncio.to_thread(mcp_tools.call_file_tool, name, args, agent, request.headers.get("x-merlin-public-host", "")))
            except mcp_tools.ToolError as exc:
                return _mcp_tool_text(msg_id, str(exc), True)
        if name == "attach_files" and agent == "CHATGPT" and may_submit:
            return await _mcp_attach(msg_id, args, agent)
        if name == "submit_to_merlin" and may_submit:
            return await _mcp_submit(msg_id, args, agent)
        return _mcp_error(msg_id, -32602, "Unknown tool or invalid arguments")
    return _mcp_error(msg_id, -32601, f"Method not found: {method}")


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    ACTIVE_SOCKETS.add(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ACTIVE_SOCKETS.discard(websocket)
