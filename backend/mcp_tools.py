"""MCP tools for read-focused clients (e.g. Gemini). None of these can start an LLM audit.

Entries carry metadata only: names, SHA-256 hashes, sizes and URIs, and no Plotly chart JSON. The files themselves are handed out by
get_file alone, see stored.py.
"""
import base64
import hashlib
import json
import re
from typing import Any, Dict, List

import big_files
import chatgpt_files
import missing
import stored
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
        "Get one submission: summary, audit result, metrics, findings and artifact metadata (name, size, sha256, uri). The files themselves come from get_file.",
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

LOOK_FIRST = "Always look here before you ask the user to upload, send or find a file: the user's other AIs (Claude, ChatGPT, Codex, Gemini) store their work in M.E.R.L.I.N., and you can open it."
TEXT_CHARS = 100_000  # a text file up to this comes back as text; Claude cuts a tool's answer at about 150,000
IMAGE_BYTES = 3_500_000  # as base64 just under the 5 MB that a picture may have
BLOB_BYTES = 7 * big_files.MB  # what ChatGPT gets inside the answer, just under 10 MB as base64
PIECE_BYTES, MAX_PIECE = 3 * big_files.MB, 6 * big_files.MB
_FILE = re.compile(r"^[A-Za-z0-9_-]{1,32}-[0-9a-f]{10}$")
FILE_ID = {"type": "string", "description": "The file_id from find_files or list_files"}

FILE_TOOLS: List[Dict[str, Any]] = [
    _tool(
        "find_files",
        "Search all files stored in M.E.R.L.I.N. by file name, type and entry title, newest first: STEP and other CAD, Blender, ZIP, PDF, Office, images, video, code, data. "
        f"{LOOK_FIRST} Plain words work, e.g. query 'latest pitch hub STEP': the first result is the newest match. Then call get_file with its file_id.",
        {
            "query": {"type": "string", "description": "Words from the file name or the entry's title, e.g. 'pitch hub'. Leave it out to list the newest files"},
            "file_type": {"type": "string", "description": "Optional: an ending such as 'step', 'blend' or 'pdf', or 'image', 'cad', 'script', 'video', 'archive'"},
            "limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIST, "description": f"Default 20, max {MAX_LIST}"},
            "include_test": {"type": "boolean", "description": "Include files of test entries (default false)"},
        },
        [],
        True,
    ),
    _tool(
        "list_files",
        "List every file of one entry with its file_id, name, type, size and SHA-256. Then call get_file.",
        {"submission_id": {"type": "string", "description": "8-character submission ID"}},
        ["submission_id"],
        True,
    ),
    _tool(
        "get_file",
        f"Open or download one file that any of the user's AIs or the user stored in M.E.R.L.I.N., unchanged and with its name. {LOOK_FIRST} "
        "Text and images come back directly. For everything else you get a temporary download_url (for a sandbox with network access: curl -fL -o NAME URL), and a small file also comes inside the answer when your app can take it. "
        "If the link can't be reached from your sandbox, call again with as='piece' and go on at next_offset until it is null; each piece is base64. Compare size and SHA-256 at the end. No approval by the user is needed.",
        {
            "file_id": FILE_ID,
            "as": {"type": "string", "enum": ["auto", "link", "file", "piece"], "description": "auto (default) picks what fits. link: only the download link. file: the bytes inside the answer, for small files. piece: one base64 piece"},
            "offset": {"type": "integer", "minimum": 0, "description": "With as='piece': the byte to start at, default 0"},
            "max_bytes": {"type": "integer", "minimum": 1, "maximum": MAX_PIECE, "description": f"With as='piece': the size of a piece in bytes, default {PIECE_BYTES}, max {MAX_PIECE}"},
        },
        ["file_id"],
        True,
    ),
]
FILE_TOOL_NAMES = {t["name"] for t in FILE_TOOLS}

# Only for ChatGPT: it hands over files by itself, see chatgpt_files.py.
ATTACH_TOOL = _tool(
    "attach_files",
    "Add files from this chat to an entry you submitted, whole and unchanged, whatever their type and size. For a new entry use 'attachments' in submit_to_merlin.",
    {"submission_id": {"type": "string", "description": "The ID that submit_to_merlin returned"}, "attachments": chatgpt_files.SCHEMA},
    ["submission_id", "attachments"],
    False,
)
ATTACH_TOOL["_meta"] = {"openai/fileParams": ["attachments"]}

INSTRUCTIONS = (
    "M.E.R.L.I.N. is the user's own hub. Their AIs store finished work and files here, and each can open what the others stored. "
    f"{LOOK_FIRST} Use find_files (by name, type or entry title), then get_file. When you have made a file that is a finished deliverable, store it here so that the others can go on with it."
)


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
    f"Get a one-time link to attach one file of any type, up to {big_files.MAX_BYTES / big_files.GB:g} GB, to an entry you submitted. Every file type works, without exception: {', '.join(big_files.EXTS)} "
    f"and any other ending, known or not. Use it for every file that does not fit in submit_to_merlin: submit the entry first, then call this with its ID. The answer says how to send the file, in chunks "
    f"of at most {big_files.CHUNK_BYTES // big_files.MB} MB. The file is stored and listed as it is, not audited or unpacked, and the user's other AIs can open it.",
    {
        "submission_id": {"type": "string", "description": "The ID that submit_to_merlin returned"},
        "file_name": {"type": "string", "description": "File name with its ending, whatever that is, e.g. 'wing_v4.step' or 'scene.blend'"},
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


def _text(data: Dict[str, Any]) -> Dict[str, Any]:
    return {"type": "text", "text": json.dumps(data, default=str, ensure_ascii=False)}


def _as_text(f: Dict[str, Any]) -> Any:
    """What a text file says, or None if it isn't one that can be passed on letter by letter."""
    if not f["name"].lower().endswith(stored.TEXTS) or f["size_bytes"] > 4 * TEXT_CHARS:
        return None
    with open(f["_path"], "rb") as h:
        data = h.read()
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    return None if "\0" in text or len(text) > TEXT_CHARS else text


def _bytes(f: Dict[str, Any]) -> str:
    with open(f["_path"], "rb") as h:
        return base64.b64encode(h.read()).decode()


def _piece(f: Dict[str, Any], args: Dict[str, Any]) -> Dict[str, Any]:
    offset, most = args.get("offset", 0), args.get("max_bytes", PIECE_BYTES)
    if type(offset) is not int or type(most) is not int or offset < 0 or not 1 <= most <= MAX_PIECE:
        raise ToolError(f"'offset' must be 0 or more and 'max_bytes' from 1 to {MAX_PIECE}.")
    if offset >= f["size_bytes"] and offset:
        raise ToolError(f"The file ends at byte {f['size_bytes']}.")
    with open(f["_path"], "rb") as h:
        h.seek(offset)
        data = h.read(most)
    end = offset + len(data)
    return {
        "file_id": f["file_id"], "name": f["name"], "size_bytes": f["size_bytes"], "sha256": f["sha256"], "offset": offset, "bytes": len(data), "piece_sha256": hashlib.sha256(data).hexdigest(),
        "next_offset": end if end < f["size_bytes"] else None, "data_base64": base64.b64encode(data).decode(),
    }


def call_file_tool(name: str, args: Dict[str, Any], agent: str, host: str) -> Dict[str, Any]:
    """The whole result of the tool. `agent` and `host` come from the gateway, never from the arguments."""
    try:
        if name == "get_file":
            return {"content": _get_file(args, agent, host), "isError": False}  # no structuredContent: some apps would show that instead of the file
        if name == "list_files":
            sub_id = _require_str(args, "submission_id", _ID, "a submission ID")
            found = stored.of_entry(sub_id, agent)
            data: Dict[str, Any] = {"submission_id": sub_id, "count": len(found), "files": [stored.public(f) for f in found]}
        elif name == "find_files":
            query, kind, limit = args.get("query") or "", args.get("file_type") or "", args.get("limit", 20)
            if not isinstance(query, str) or not isinstance(kind, str) or len(query) > 300 or len(kind) > 40:
                raise ToolError("'query' and 'file_type' must be short text.")
            if type(limit) is not int or not 1 <= limit <= MAX_LIST:
                raise ToolError(f"'limit' must be an integer from 1 to {MAX_LIST}.")
            data = stored.find(query, kind, agent, limit, bool(args.get("include_test", False)))
        else:
            raise ToolError(f"Unknown tool: {name}")
    except stored.Missing as exc:
        raise ToolError(str(exc))
    return {"content": [_text(data)], "structuredContent": data, "isError": False}


def _get_file(args: Dict[str, Any], agent: str, host: str) -> List[Dict[str, Any]]:
    how = args.get("as", "auto")
    if how not in ("auto", "link", "file", "piece"):
        raise ToolError("'as' must be auto, link, file or piece.")
    f = stored.one(_require_str(args, "file_id", _FILE, "a file_id from find_files or list_files"), agent)
    if how == "piece":
        return [_text(_piece(f, args))]
    info = stored.public(f)
    if big_files._HOST.match(host or ""):
        info.update(download_url=stored.link(f, agent, host), link_ends_after_minutes=stored.LINK_SECONDS // 60)
    if how == "link":
        return [_text(info)]
    text = _as_text(f)
    if text is not None:
        return [_text({**info, "note": "The whole file follows as text."}), {"type": "text", "text": text}]
    picture = stored.IMAGES.get(stored._ext(f["name"]))
    if picture and f["size_bytes"] <= IMAGE_BYTES:
        return [_text(info), {"type": "image", "data": _bytes(f), "mimeType": picture}]
    if f["size_bytes"] <= BLOB_BYTES and (how == "file" or agent == "CHATGPT"):  # ChatGPT's sandbox has no network; Claude fetches the link instead
        blob = {"uri": f"merlin://files/{f['file_id']}/{stored.quote(f['name'])}", "mimeType": f["mime_type"], "blob": _bytes(f)}
        return [_text({**info, "note": "The whole file is in this answer."}), {"type": "resource", "resource": blob}]
    if how == "file":
        raise ToolError(f"The file has {f['size_bytes']} bytes, too many for one answer. Use as='link' or as='piece'.")
    return [_text({**info, "note": "Download it from download_url and compare the SHA-256. If your sandbox can't reach the link, call get_file again with as='piece'."})]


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
        files_missing=missing.of_entries([item["id"]]).get(item["id"], []),  # named in the entry, but never attached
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
            raise ToolError(f"Submission {sub_id} may be export controlled, so it is only shown on the owner's own PC. Its files may still be there for you: try list_files.")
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
