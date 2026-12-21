"""MCP tools for read-focused clients (e.g. Gemini). None of these can start an LLM audit.

Responses carry metadata only: names, SHA-256 hashes, sizes and URIs. File bytes (images, STEP files, ZIPs)
and Plotly chart JSON are never inlined.
"""
import hashlib
import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from db import HandoffRow, ack_handoff, get_latest_handoff, get_submission, list_submissions
from unpacker import UPLOAD_ROOT

DIVISIONS = ("AEROSPACE", "APPAREL")
_HEX = re.compile(r"^[0-9a-fA-F]+$")
_AGENT = re.compile(r"^[A-Za-z0-9_.-]{1,32}$")
_ID = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
MAX_LIST = 50
_hash_cache: Dict[Tuple[str, float, int], str] = {}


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
        "List recent Round Table submissions (newest first) with status and a short summary. Read-only: never starts an audit.",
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
        "Get the most recent release hand-off for a division: commit, manifest hash, artifact hashes/sizes/URIs and who has acknowledged it.",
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


def artifact_info(name: str, uri: str) -> Dict[str, Any]:
    """Name, size and SHA-256 of a stored upload. The file itself is never read into the response."""
    info: Dict[str, Any] = {"name": name, "uri": uri, "size_bytes": None, "sha256": None}
    rel = str(uri).removeprefix("/uploads/")
    path = os.path.abspath(os.path.join(UPLOAD_ROOT, rel))
    if not path.startswith(UPLOAD_ROOT + os.sep) or not os.path.isfile(path):
        return info
    stat = os.stat(path)
    key = (path, stat.st_mtime, stat.st_size)
    if key not in _hash_cache:
        digest = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                digest.update(chunk)
        _hash_cache[key] = digest.hexdigest()
    info.update(size_bytes=stat.st_size, sha256=_hash_cache[key])
    return info


def _brief(item: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": item["id"],
        "created_at": item["created_at"],
        "title": item["title"],
        "division": item["domain"],
        "source_agent": item["source_agent"],
        "audit_status": item["audit_status"],
        "is_test": item["is_test"],
        "archived": item["archived"],
        "is_baseline": item["is_baseline"],
        "file_count": len(item["files"]),
        "executive_summary": (item["executive_summary"] or "")[:300],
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
        artifacts=[artifact_info(img.get("filename", ""), img.get("url", "")) for img in item["images"]],
    )
    return out


def _handoff_view(row: Dict[str, Any]) -> Dict[str, Any]:
    return row  # already metadata-only: hashes, sizes, URIs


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
        if division is not None and division not in DIVISIONS:
            raise ToolError(f"'division' must be one of {', '.join(DIVISIONS)}.")
        limit = args.get("limit", 20)
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MAX_LIST:
            raise ToolError(f"'limit' must be an integer from 1 to {MAX_LIST}.")
        rows = list_submissions(
            domain=division,
            limit=limit,
            archived=bool(args.get("archived", False)),
            include_test=bool(args.get("include_test", False)),
        )
        return {"count": len(rows), "submissions": [_brief(r) for r in rows]}

    if name == "get_submission":
        sub_id = _require_str(args, "submission_id", _ID, "a submission ID")
        item = get_submission(sub_id)
        if not item:
            raise ToolError(f"No submission with ID {sub_id}.")
        return _detail(item)

    if name == "get_latest_handoff":
        division = args.get("division")
        if division not in DIVISIONS:
            raise ToolError(f"'division' must be one of {', '.join(DIVISIONS)}.")
        handoff = get_latest_handoff(division)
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
