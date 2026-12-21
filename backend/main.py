import asyncio
import hmac
import json
import os
import shutil
import uuid
from contextlib import asynccontextmanager
from typing import Dict, List, Optional, Set, Tuple
from urllib.parse import urlparse

from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import mcp_tools
import quota
from auditor import deferred_retry_loop, process_submission, rebuild_unpacked
from db import archive_bulk, create_handoff, delete_submission, get_submission, init_db, list_submissions, set_flags
from unpacker import UPLOAD_ROOT, unpack_submission_files
from watchers import poll_github_repos_loop, watch_inbox_loop

INGEST_SECRET = os.getenv("MERLIN_INGEST_SECRET", "").strip()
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
) -> str:
    sub_id = uuid.uuid4().hex[:8]
    unpacked = unpack_submission_files(sub_id, source_agent, raw_files)

    await broadcast_event(
        {
            "submission_id": sub_id,
            "agent": source_agent,
            "domain": domain or "ALL",
            "stage": "INGESTED",
            "message": f"The Round Table received '{title}' from {source_agent} ({len(unpacked['files'])} file(s), {len(unpacked['images'])} image(s)).",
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
    return sub_id


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    inbox_task = asyncio.create_task(watch_inbox_loop(trigger_ingest))
    github_task = asyncio.create_task(poll_github_repos_loop(trigger_ingest))
    retry_task = asyncio.create_task(deferred_retry_loop(broadcast_event))  # no-op unless MERLIN_AUTO_AUDIT is on
    yield
    inbox_task.cancel()
    github_task.cancel()
    retry_task.cancel()


app = FastAPI(
    title="M.E.R.L.I.N. — Multi-agent Executive Reasoning, Logistics & Intelligence Network",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

os.makedirs(UPLOAD_ROOT, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=UPLOAD_ROOT), name="uploads")


class JsonIngestRequest(BaseModel):
    source_agent: str = Field(default="CHATGPT", description="CLAUDE, CHATGPT, CODEX, GITHUB, or USER")
    title: str = Field(..., description="Short title e.g. 'CFD Run 14 Results' or 'Weekly Apparel Orders + Wing Section B'")
    summary: str = Field(..., description="Finished deliverable summary, findings, and assumptions")
    domain: Optional[str] = Field(default=None, description="Optional: AEROSPACE or APPAREL (auto-classified if omitted)")
    metrics: List[Dict] = Field(default_factory=list, description="List of {label, value, unit} numeric claims")
    is_test: bool = Field(default=False, description="Tag as a test/smoke entry: stored, but never sent to an LLM for audit")


def _verify_optional_secret(x_merlin_secret: Optional[str]):
    if INGEST_SECRET and x_merlin_secret and x_merlin_secret != INGEST_SECRET:
        raise HTTPException(status_code=401, detail="Invalid X-Merlin-Secret header")


def _require_strict_secret(x_merlin_secret: Optional[str]):
    """For writes that are not part of normal ingest: the secret is mandatory, not optional."""
    if not INGEST_SECRET:
        raise HTTPException(status_code=503, detail="Set MERLIN_INGEST_SECRET to enable this endpoint")
    if not x_merlin_secret or not hmac.compare_digest(x_merlin_secret, INGEST_SECRET):
        raise HTTPException(status_code=401, detail="Invalid or missing X-Merlin-Secret header")


class HandoffArtifact(BaseModel):
    name: str = Field(..., max_length=256)
    sha256: str = Field(..., pattern=r"^[0-9a-fA-F]{64}$")
    size_bytes: int = Field(..., ge=0)
    uri: str = Field(..., max_length=1024)


class HandoffCreateRequest(BaseModel):
    division: str = Field(..., pattern="^(AEROSPACE|APPAREL)$")
    title: str = Field(..., max_length=256)
    summary: str = ""
    commit_sha: str = Field(..., pattern=r"^[0-9a-fA-F]{7,64}$")
    manifest_sha256: str = Field(..., pattern=r"^[0-9a-fA-F]{64}$")
    artifacts: List[HandoffArtifact] = Field(default_factory=list, max_length=200)


class FlagsRequest(BaseModel):
    archived: Optional[bool] = None
    is_test: Optional[bool] = None
    is_baseline: Optional[bool] = None


class BulkArchiveRequest(BaseModel):
    kind: str = Field(..., description="quota_errors or tests")


LOCAL_HOSTS = {"localhost", "127.0.0.1"}


def _require_local_origin(request: Request):
    """CORS is open, so stop pages on other sites from changing or deleting records."""
    origin = request.headers.get("origin")
    if origin and urlparse(origin).hostname not in LOCAL_HOSTS:
        raise HTTPException(status_code=403, detail="Origin not allowed")


@app.get("/api/health")
async def health():
    return {"status": "online", "network": "M.E.R.L.I.N.", "environment": "The Round Table"}


@app.get("/api/submissions")
async def api_list_submissions(
    domain: Optional[str] = None, archived: bool = False, include_test: bool = True, only_test: bool = False
):
    return list_submissions(domain=domain, archived=archived, include_test=include_test, only_test=only_test)


@app.get("/api/submissions/{sub_id}")
async def api_get_submission(sub_id: str):
    item = get_submission(sub_id)
    if not item:
        raise HTTPException(status_code=404, detail="Submission not found")
    return item


@app.patch("/api/submissions/{sub_id}")
async def api_update_submission(sub_id: str, req: FlagsRequest, request: Request):
    _require_local_origin(request)
    item = set_flags(sub_id, archived=req.archived, is_test=req.is_test, is_baseline=req.is_baseline)
    if not item:
        raise HTTPException(status_code=404, detail="Submission not found")
    return item


AUDITS_IN_FLIGHT: Set[str] = set()


async def _run_manual_audit(item: dict):
    try:
        await process_submission(
            sub_id=item["id"],
            source_agent=item["source_agent"],
            title=item["title"],
            summary=item["summary"],
            domain_hint=item["domain"],
            unpacked=rebuild_unpacked(item),
            reported_metrics=item["metrics"],
            event_cb=broadcast_event,
            is_test=item["is_test"],
            force=True,
        )
    finally:
        AUDITS_IN_FLIGHT.discard(item["id"])


@app.post("/api/submissions/{sub_id}/audit", status_code=202)
async def api_run_audit(sub_id: str, request: Request):
    """Explicit, per-submission audit. This is the only path that bypasses the test/duplicate/pause gates."""
    _require_local_origin(request)
    item = get_submission(sub_id)
    if not item:
        raise HTTPException(status_code=404, detail="Submission not found")
    if sub_id in AUDITS_IN_FLIGHT:
        raise HTTPException(status_code=409, detail="An audit is already running for this submission")
    AUDITS_IN_FLIGHT.add(sub_id)
    asyncio.create_task(_run_manual_audit(item))
    return {"status": "audit_started", "submission_id": sub_id}


@app.post("/api/submissions/bulk-archive")
async def api_bulk_archive(req: BulkArchiveRequest, request: Request):
    """Quarantine many rows at once: kind 'quota_errors' (stored 429/5xx text) or 'tests'. Archived rows can be restored."""
    _require_local_origin(request)
    try:
        count = archive_bulk(req.kind)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return {"status": "archived", "kind": req.kind, "count": count}


@app.post("/api/handoffs", status_code=201)
async def api_create_handoff(req: HandoffCreateRequest, x_merlin_secret: Optional[str] = Header(default=None)):
    """Registers a hand-off (metadata and hashes only). Requires X-Merlin-Secret; not reachable through the public MCP URL."""
    _require_strict_secret(x_merlin_secret)
    return create_handoff(
        {
            **req.model_dump(),
            "id": uuid.uuid4().hex[:8],
            "commit_sha": req.commit_sha.lower(),
            "manifest_sha256": req.manifest_sha256.lower(),
        }
    )


@app.get("/api/audit/status")
async def api_audit_status():
    """Current audit gating and per-model quota usage (no secrets)."""
    from auditor import GEMINI_MODEL, LOCAL_VISION_MODEL, gemini_client

    chain = quota.build_chain(GEMINI_MODEL, gemini_client is not None, LOCAL_VISION_MODEL)
    return {
        "auto_audit_enabled": quota.AUTO_AUDIT_ENABLED,
        "gemini_configured": gemini_client is not None,
        "models": quota.budget.snapshot([m.name for m in chain]),
        "vision_models": [m.name for m in chain if m.vision],
        "audits_in_flight": sorted(AUDITS_IN_FLIGHT),
    }


@app.delete("/api/submissions/{sub_id}")
async def api_delete_submission(sub_id: str, request: Request):
    """Permanently removes an archived submission and its uploaded files."""
    _require_local_origin(request)
    item = get_submission(sub_id)
    if not item:
        raise HTTPException(status_code=404, detail="Submission not found")
    if not item["archived"]:
        raise HTTPException(status_code=409, detail="Archive the submission before deleting it")
    delete_submission(sub_id)
    shutil.rmtree(os.path.join(UPLOAD_ROOT, item["id"]), ignore_errors=True)
    return {"status": "deleted", "submission_id": sub_id}


@app.post("/api/ingest")
async def ingest_multipart(
    source_agent: str = Form("USER"),
    title: str = Form("Round Table Deliverable"),
    summary: str = Form(""),
    domain: Optional[str] = Form(None),
    metrics_json: str = Form("[]"),
    is_test: bool = Form(False),
    files: Optional[List[UploadFile]] = File(default=None),
    x_merlin_secret: Optional[str] = Header(default=None),
):
    """
    Universal multipart ingest endpoint for Claude MCP, Codex CLI, local scripts, and The Round Table HUD.
    Accepts ZIP archives (e.g. cfd_run_14.zip), CSVs, Markdown reports, and PNG/JPG images.
    """
    _verify_optional_secret(x_merlin_secret)
    raw_files: List[Tuple[str, bytes]] = []
    if files:
        for f in files:
            if f.filename:
                raw_files.append((f.filename, await f.read()))

    try:
        metrics = json.loads(metrics_json or "[]")
    except Exception:
        metrics = []

    sub_id = await trigger_ingest(
        source_agent=source_agent.upper(),
        title=title,
        summary=summary,
        domain=domain.upper() if domain else None,
        raw_files=raw_files,
        metrics=metrics,
        is_test=is_test,
    )
    return {"submission_id": sub_id, "status": "ingested", "file_count": len(raw_files)}


@app.post("/api/ingest/json")
async def ingest_json(
    req: JsonIngestRequest,
    x_merlin_secret: Optional[str] = Header(default=None),
):
    """
    Clean JSON push endpoint designed specifically for ChatGPT Custom GPT Actions (Web & Desktop).
    """
    _verify_optional_secret(x_merlin_secret)
    sub_id = await trigger_ingest(
        source_agent=req.source_agent.upper(),
        title=req.title,
        summary=req.summary,
        domain=req.domain.upper() if req.domain else None,
        raw_files=[],
        metrics=req.metrics,
        is_test=req.is_test,
    )
    return {"submission_id": sub_id, "status": "ingested"}


@app.post("/api/webhooks/github")
async def github_webhook(request: Request):
    """Receives GitHub push webhooks and automatically feeds commit summaries into M.E.R.L.I.N."""
    body = await request.json()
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
MCP_DIVISIONS = ("AEROSPACE", "APPAREL")

MCP_SUBMIT_TOOL = {
    "name": "submit_to_merlin",
    "description": (
        "Push a finished engineering or business deliverable to The Round Table inside M.E.R.L.I.N. "
        "for mathematical verification, consensus checking, trend tracking, and charting."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "title": {"type": "string", "description": "Short title, e.g. 'CFD Run 14 Results'"},
            "summary": {"type": "string", "description": "Concise summary of findings, changes, and assumptions"},
            "division": {
                "type": "string",
                "enum": list(MCP_DIVISIONS),
                "description": "Optional division (auto-classified if omitted)",
            },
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


async def _mcp_submit(msg_id, args: dict) -> JSONResponse:
    title = args.get("title")
    summary = args.get("summary")
    division = args.get("division")
    metrics = args.get("metrics") or []
    is_test = args.get("is_test", False)

    if not isinstance(is_test, bool):
        return _mcp_tool_text(msg_id, "'is_test' must be a boolean.", True)
    if not isinstance(title, str) or not title.strip() or not isinstance(summary, str) or not summary.strip():
        return _mcp_tool_text(msg_id, "'title' and 'summary' are required non-empty strings.", True)
    if division:
        division = str(division).upper()
        if division not in MCP_DIVISIONS:
            return _mcp_tool_text(msg_id, f"'division' must be one of {', '.join(MCP_DIVISIONS)}.", True)
    if not isinstance(metrics, list) or not all(
        isinstance(m, dict) and "label" in m and "value" in m for m in metrics
    ):
        return _mcp_tool_text(msg_id, "'metrics' must be a list of objects with 'label' and 'value'.", True)

    try:
        sub_id = await trigger_ingest(
            source_agent="CHATGPT",
            title=title,
            summary=summary,
            domain=division or None,
            raw_files=[],
            metrics=metrics,
            is_test=is_test,
        )
    except Exception as exc:
        return _mcp_tool_text(msg_id, f"Ingest failed: {exc}", True)
    if is_test:
        note = "Tagged as a test entry; no LLM audit will run."
    elif quota.AUTO_AUDIT_ENABLED:
        note = "Audit is queued."
    else:
        note = "Auto-audit is paused; it is stored and waiting."
    return _mcp_tool_text(msg_id, f"Submitted to The Round Table in M.E.R.L.I.N. (ID: {sub_id}). {note}")


@app.post("/mcp")
async def mcp_endpoint(request: Request, x_merlin_secret: Optional[str] = Header(default=None)):
    _verify_optional_secret(x_merlin_secret)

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
                "serverInfo": {"name": "merlin-round-table", "version": "1.0.0"},
            },
        )
    if method == "ping":
        return _mcp_result(msg_id, {})
    # The gateway stamps this header from the token that was used; a client cannot widen its own access with it.
    readonly = request.headers.get("x-merlin-mcp-profile") == "readonly"
    if method == "tools/list":
        tools = list(mcp_tools.READ_TOOLS) if readonly else [MCP_SUBMIT_TOOL, *mcp_tools.READ_TOOLS]
        return _mcp_result(msg_id, {"tools": tools})
    if method == "tools/call":
        args = params.get("arguments") or {}
        name = params.get("name")
        if not isinstance(args, dict):
            return _mcp_error(msg_id, -32602, "Invalid arguments")
        if name in mcp_tools.READ_TOOL_NAMES:
            try:
                data = await asyncio.to_thread(mcp_tools.call_read_tool, name, args)
            except mcp_tools.ToolError as exc:
                return _mcp_tool_text(msg_id, str(exc), True)
            return _mcp_result(
                msg_id,
                {"content": [{"type": "text", "text": json.dumps(data, default=str)}], "structuredContent": data, "isError": False},
            )
        if name == "submit_to_merlin" and not readonly:
            return await _mcp_submit(msg_id, args)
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
