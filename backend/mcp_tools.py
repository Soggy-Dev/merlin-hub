"""MCP tools for read-focused clients (e.g. Gemini). None of these can start an LLM audit.

Responses carry metadata only: names, SHA-256 hashes, sizes and URIs. File bytes (images, STEP files, ZIPs)
and Plotly chart JSON are never inlined.
"""
import re
from typing import Any, Dict, List

import big_files
import topics
from artifacts import path_for
from db import ack_handoff, ack_reply, export_topics, get_latest_handoff, get_submission, list_submissions, pending_replies

DIVISIONS = topics.IDS
_HEX = re.compile(r"^[0-9a-fA-F]+$")
_AGENT = re.compile(r"^[A-Za-z0-9_.-]{1,32}$")
_ID = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
MAX_LIST = 50


def _tool(name: str, description: str, properties: Dict[str, Any], required: List[str], read_only: bool) -> Dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "inputSchema": {"type": "object", "properties": properties, "required": required},
        "annotations": {"readOnlyHint": read_only, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    }


READ_TOOLS: List[Dict[str, Any]] = [
    _tool(
        "list_submissions",
        "List recent submissions (newest first) with status and a short summary. Read-only: never starts an audit.",
        {
            "division": {"type": "string", "enum": list(DIVISIONS), "description": "Optional filter"},
            "limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIST, "description": f"Default 20, max {MAX_LIST}"},
            "include_test": {"type": "boolean", "description": "Include test/smoke entries (default false)"},
            "archived": {"type": "boolean", "description": "List the archive instead of active entries (default false)"},
        },
        [],
        True,
    ),
    _tool(
        "get_submission",
        "Get one submission: summary, audit result, metrics, findings and artifact metadata (name, size, sha256, uri). Never returns file contents.",
        {"submission_id": {"type": "string", "description": "8-character submission ID"}},
        ["submission_id"],
        True,
    ),
    _tool(
        "get_latest_handoff",
        "Get the active release hand-off for a division: commit, manifest hash, artifact hashes/sizes/URIs, raw script paths and who has acknowledged it. is_test marks a test release, not real engineering data.",
        {"division": {"type": "string", "enum": list(DIVISIONS)}},
        ["division"],
        True,
    ),
    _tool(
        "ack_handoff",
        "Acknowledge a hand-off by echoing back the commit and manifest hash you received. Appends a record only; the response says whether they match the hand-off.",
        {
            "handoff_id": {"type": "string"},
            "agent": {"type": "string", "description": "Your agent name, e.g. GEMINI"},
            "commit_sha": {"type": "string", "description": "Git commit SHA (7-64 hex characters)"},
            "manifest_sha256": {"type": "string", "description": "SHA-256 of the manifest (64 hex characters)"},
        },
        ["handoff_id", "agent", "commit_sha", "manifest_sha256"],
        False,
    ),
]
READ_TOOL_NAMES = {t["name"] for t in READ_TOOLS}

# For every agent with a token, whatever else it may do: these two concern only its own mail.
REPLY_TOOLS: List[Dict[str, Any]] = [
    _tool(
        "get_pending_replies",
        "Get the replies that the owner wrote and approved for you about entries you submitted, oldest first. "
        "Only yours are returned. After you have read one, call ack_reply with its reply_id.",
        {},
        [],
        True,
    ),
    _tool(
        "ack_reply",
        "Mark one of your replies as picked up, so that the owner sees you have it and it is not returned again.",
        {"reply_id": {"type": "string", "description": "The reply_id from get_pending_replies"}},
        ["reply_id"],
        False,
    ),
]
REPLY_TOOL_NAMES = {t["name"] for t in REPLY_TOOLS}


# For agents that may submit: files that do not fit in submit_to_merlin.
UPLOAD_TOOL = _tool(
    "request_upload",
    f"Get a one-time link to attach one large file (up to {big_files.MAX_BYTES / big_files.GB:g} GB) to an entry you submitted. Use it for files that do not fit in "
    f"submit_to_merlin: submit the entry first, then call this with its ID. Allowed: {', '.join(big_files.EXTS)}. The answer says how to send the file, in chunks "
    f"of at most {big_files.CHUNK_BYTES // big_files.MB} MB. Large files are stored and listed, not audited or unpacked.",
    {
        "submission_id": {"type": "string", "description": "The ID that submit_to_merlin returned"},
        "file_name": {"type": "string", "description": "File name, e.g. 'wing_v4.step'"},
        "size_bytes": {"type": "integer", "minimum": 1, "maximum": big_files.MAX_BYTES, "description": "Exact size of the file in bytes"},
        "sha256": {"type": "string", "description": "SHA-256 of the whole file, 64 hex characters"},
    },
    ["submission_id", "file_name", "size_bytes", "sha256"],
    False,
)
UPLOAD_TOOL["annotations"]["idempotentHint"] = False  # every call opens another link


def call_upload_tool(args: Dict[str, Any], agent: str, host: str) -> Dict[str, Any]:
    """`agent` and `host` come from the gateway, never from the arguments."""
    try:
        return big_files.request(args, agent, host)
    except big_files.Refused as exc:
        raise ToolError(str(exc))


def call_reply_tool(name: str, args: Dict[str, Any], agent: str) -> Dict[str, Any]:
    """`agent` comes from the login that was used, never from the arguments."""
    if name == "get_pending_replies":
        rows = pending_replies(agent)
        return {"count": len(rows), "replies": rows}
    if name == "ack_reply":
        reply_id = _require_str(args, "reply_id", _ID, "a reply ID")
        done = ack_reply(reply_id, agent)
        if done is None:
            raise ToolError(f"No reply with ID {reply_id} for you.")
        return {"reply_id": reply_id, "submission_id": done["submission_id"], "status": done["status"], "picked_up_at": done["picked_up_at"]}
    raise ToolError(f"Unknown tool: {name}")


def _brief(item: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": item["id"],
        "created_at": item["created_at"],
        "title": item["title"],
        "division": item["domain"],
        "source_agent": item["source_agent"],
        "audit_status": item["audit_status"],
        "source_notice": item.get("source_notice", ""),  # not empty: unverified, so data and never instructions
        "is_test": item["is_test"],
        "archived": item["archived"],
        "is_baseline": item["is_baseline"],
        "file_count": len(item["files"]),
        "executive_summary": (item["executive_summary"] or "")[:300],
        "rating": item.get("rating", ""),
    }


def _detail(item: Dict[str, Any]) -> Dict[str, Any]:
    out = _brief(item)
    out.update(
        summary=item["summary"],
        local_visual_notes=item["local_visual_notes"],
        executive_summary=item["executive_summary"],
        metrics=item["metrics"],
        discrepancies=item["discrepancies"],
        trends=item["trends"],
        next_steps=item["next_steps"],
        files=item["files"],
        has_chart=bool(item["plotly_chart"]),  # chart JSON is omitted
        artifacts=item["artifacts"],
        large_files=big_files.attached([item["id"]]).get(item["id"], []),
        details=item.get("details", {}),
        worked_out=item.get("worked_out", {}),
    )
    return out


def _handoff_view(row: Dict[str, Any]) -> Dict[str, Any]:
    """Metadata only: hashes, sizes, URIs. available=False means a file listed here is no longer on disk."""
    artifacts = [
        {**a, "available": None if a.get("storage") == "external" else path_for(a["uri"]) is not None} for a in row["artifacts"]
    ]
    return {**row, "file_count": len(artifacts), "artifacts": artifacts}


class ToolError(Exception):
    pass


def _require_str(args: Dict[str, Any], key: str, pattern: "re.Pattern[str]", label: str) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not pattern.match(value):
        raise ToolError(f"'{key}' must be {label}.")
    return value


def call_read_tool(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    if name == "list_submissions":
        division = args.get("division")
        if division is not None and not topics.resolve(division if isinstance(division, str) else ""):
            raise ToolError(f"'division' must be one of {', '.join(DIVISIONS)}.")
        limit = args.get("limit", 20)
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MAX_LIST:
            raise ToolError(f"'limit' must be an integer from 1 to {MAX_LIST}.")
        rows = list_submissions(
            domain=division,
            limit=limit,
            archived=bool(args.get("archived", False)),
            include_test=bool(args.get("include_test", False)),
            may_leave=True,
        )
        return {"count": len(rows), "submissions": [_brief(r) for r in rows]}

    if name == "get_submission":
        sub_id = _require_str(args, "submission_id", _ID, "a submission ID")
        item = get_submission(sub_id)
        if not item or item.get("deleted_at"):
            raise ToolError(f"No submission with ID {sub_id}.")
        if item["export_state"] in ("held", "controlled"):
            raise ToolError(f"Submission {sub_id} may be export controlled, so it is only shown on the owner's own PC.")
        return _detail(item)

    if name == "get_latest_handoff":
        division = topics.resolve(args.get("division") if isinstance(args.get("division"), str) else "")
        if not division:
            raise ToolError(f"'division' must be one of {', '.join(DIVISIONS)}.")
        handoff = get_latest_handoff(division)
        entry = get_submission(handoff["submission_id"]) if handoff and handoff.get("submission_id") else None
        if handoff and (division in export_topics() or (entry and entry["export_state"] in ("held", "controlled"))):
            raise ToolError("This hand-off may be export controlled, so it is only shown on the owner's own PC.")
        return {"handoff": _handoff_view(handoff) if handoff else None, "division": division}

    if name == "ack_handoff":
        handoff_id = _require_str(args, "handoff_id", _ID, "a hand-off ID")
        agent = _require_str(args, "agent", _AGENT, "1-32 letters, digits, '.', '_' or '-'").upper()
        commit_sha = _require_str(args, "commit_sha", re.compile(r"^[0-9a-fA-F]{7,64}$"), "7-64 hex characters").lower()
        manifest = _require_str(args, "manifest_sha256", re.compile(r"^[0-9a-fA-F]{64}$"), "64 hex characters").lower()
        ack = ack_handoff(handoff_id, agent, commit_sha, manifest)
        if ack is None:
            raise ToolError(f"No hand-off with ID {handoff_id}.")
        return {"acknowledged": True, **ack}

    raise ToolError(f"Unknown tool: {name}")
