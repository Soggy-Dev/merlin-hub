#!/usr/bin/env python3
"""
M.E.R.L.I.N. Local MCP Server (Zero-Dependency Python Stdlib)
Connects Claude Desktop, Claude Code, and Codex CLI directly to M.E.R.L.I.N..

Exposes `submit_to_merlin`, so finished CFD ZIPs, reports, wing-section updates, and metrics push automatically to http://localhost:8000,
`get_pending_replies` and `ack_reply` for what the owner answers, `attach_files` for files that an entry still lacks, and `find_files`, `list_files` and `get_file` for what any of the
owner's AIs has stored: get_file saves the file on this computer, under its own name, and checks that it arrived unchanged.
"""
import hashlib
import json
import mimetypes
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid

MERLIN_URL = os.getenv("MERLIN_URL", "http://localhost:8000/api/ingest")
AGENTS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "frontend", "public", "agents.json")


def agent_list() -> list:
    try:
        with open(AGENTS_FILE, encoding="utf-8") as f:
            return json.load(f)["agents"]
    except (OSError, ValueError, KeyError):
        return []


def agent_for(client: str) -> str:
    """Who is submitting: MERLIN_AGENT if set, else the app that started this server, by the name it introduces itself with."""
    if os.getenv("MERLIN_AGENT"):
        return os.environ["MERLIN_AGENT"].strip().upper()
    return next((a["id"] for a in agent_list() if client.lower() in a.get("clients", [])), "UNKNOWN")


def _secret() -> str:
    """From the environment, or from .env next to this repository, so no client config has to hold it."""
    if os.getenv("MERLIN_INGEST_SECRET"):
        return os.environ["MERLIN_INGEST_SECRET"].strip()
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"), encoding="utf-8-sig") as f:
            for line in f:
                if line.startswith("MERLIN_INGEST_SECRET="):
                    return line.split("=", 1)[1].strip().strip("\"'")
    except OSError:
        pass
    raise RuntimeError("Nothing was submitted. MERLIN_INGEST_SECRET is not set in the environment or in MERLIN's .env.")


def _post_multipart(fields: dict, file_paths: list) -> dict:
    boundary = f"----MerlinMCP{uuid.uuid4().hex}"
    body = bytearray()

    for key, val in fields.items():
        if val is None:
            continue
        body.extend(f"--{boundary}\r\n".encode())
        body.extend(f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode())
        body.extend(f"{val}\r\n".encode("utf-8"))

    for path in file_paths or []:
        fname = os.path.basename(path)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        with open(path, "rb") as f:
            file_bytes = f.read()
        body.extend(f"--{boundary}\r\n".encode())
        body.extend(f'Content-Disposition: form-data; name="files"; filename="{fname}"\r\n'.encode())
        body.extend(f"Content-Type: {mime}\r\n\r\n".encode())
        body.extend(file_bytes)
        body.extend(b"\r\n")

    body.extend(f"--{boundary}--\r\n".encode())

    headers = {"Content-Type": f"multipart/form-data; boundary={boundary}", "X-Merlin-Secret": _secret()}

    req = urllib.request.Request(MERLIN_URL, data=bytes(body), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=300) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _reply_tool(name: str, agent: str, args: dict) -> dict:
    data = json.dumps({"agent": agent, "reply_id": args.get("reply_id")}).encode()
    url = f"{MERLIN_URL.split('/api/')[0]}/api/replies/{name}"
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", "X-Merlin-Secret": _secret()}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _split(paths: list) -> tuple:
    """Those that are there, and those that aren't."""
    there = [p for p in paths if isinstance(p, str) and os.path.isfile(p)]
    return there, [str(p) for p in paths if p not in there]


def _attach(agent: str, args: dict) -> dict:
    """Adds files to an entry that is already there, one request each, straight from the disk."""
    there, gone = _split(args.get("file_paths") or [])
    if not args.get("submission_id") or not there + gone:
        raise RuntimeError("attach_files needs 'submission_id' and at least one path in 'file_paths'.")
    done, failed, left = [], [{"path": p, "why": "There is no file at this path."} for p in gone], None
    for path in there:
        query = urllib.parse.urlencode({"name": os.path.basename(path), "submission_id": args["submission_id"], "agent": agent})
        try:
            with open(path, "rb") as f:
                headers = {"X-Merlin-Secret": _secret(), "Content-Type": "application/octet-stream", "Content-Length": str(os.path.getsize(path))}
                req = urllib.request.Request(f"{MERLIN_URL.split('/api/')[0]}/api/entry-files?{query}", data=f, headers=headers, method="POST")
                with urllib.request.urlopen(req, timeout=600) as resp:
                    got = json.loads(resp.read().decode("utf-8"))
            left = got.get("files_still_missing")
            done.append({k: got.get(k) for k in ("file_name", "size_bytes", "sha256")})
        except urllib.error.HTTPError as exc:
            failed.append({"path": path, "why": _why(exc)})
        except OSError as exc:
            failed.append({"path": path, "why": f"{type(exc).__name__}: {exc}"})
    out = {"submission_id": args["submission_id"], "attached": done, "failed": failed}
    return out if left is None else {**out, "files_still_missing": left}


def _why(exc: urllib.error.HTTPError) -> str:
    """What the hub says is wrong."""
    try:
        return str(json.loads(exc.read().decode("utf-8")).get("detail", ""))
    except (ValueError, AttributeError):
        return f"the hub answered {exc.code}"


FOLDER = os.path.join(os.path.expanduser("~"), "Downloads", "MERLIN")


def _file_tool(name: str, agent: str, args: dict) -> dict:
    base = MERLIN_URL.split("/api/")[0]
    data = json.dumps({"agent": agent, "arguments": {k: v for k, v in args.items() if k != "folder"}}).encode()
    req = urllib.request.Request(f"{base}/api/file-tools/{name}", data=data, headers={"Content-Type": "application/json", "X-Merlin-Secret": _secret()}, method="POST")
    with urllib.request.urlopen(req, timeout=120) as resp:
        found = json.loads(resp.read().decode("utf-8"))
    if name != "get_file":
        return found
    note = found.pop("download")
    folder = os.path.abspath(os.path.expanduser(args.get("folder") or os.path.join(FOLDER, found["submission_id"])))
    os.makedirs(folder, exist_ok=True)
    return {**found, "saved_to": _save(f"{base}/download", note, folder, found), "unchanged": True}


def _sha256(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else hashlib.sha256(f.read()).hexdigest()


def _save(url: str, note: str, folder: str, found: dict) -> str:
    """Saves the file under its own name. A different file of that name is never replaced; the same one isn't fetched twice."""
    stem, ext = os.path.splitext(os.path.basename(found["name"]))
    path, n = os.path.join(folder, stem + ext), 2
    while os.path.exists(path):
        if os.path.isfile(path) and os.path.getsize(path) == found["size_bytes"] and _sha256(path) == found["sha256"]:
            return path
        path, n = os.path.join(folder, f"{stem} ({n}){ext}"), n + 1
    part = os.path.join(folder, f".{uuid.uuid4().hex}.part")
    try:
        req = urllib.request.Request(url, headers={"X-Merlin-Secret": _secret(), "X-Merlin-Download": note})
        with urllib.request.urlopen(req, timeout=300) as resp, open(part, "wb") as f:
            while piece := resp.read(1 << 20):
                f.write(piece)
        if _sha256(part) != found["sha256"]:
            raise RuntimeError("The file did not arrive unchanged, so it was not kept. Try again.")
        os.rename(part, path)
    finally:
        if os.path.exists(part):
            os.remove(part)
    return path


# The optional parts of an entry, written by the backend's details.py; backend/tests/test_details.py compares the two.
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "details.schema.json"), encoding="utf-8") as _f:
    DETAILS = json.load(_f)

LOOK_FIRST = "Always look here before you ask the user to upload, send or find a file: the user's other AIs (Claude, ChatGPT, Codex, Gemini) store their work in M.E.R.L.I.N., and you can open it."
TOOLS = [
    {
        "name": "submit_to_merlin",
        "description": (
            "Automatically pushes a finished engineering or business deliverable (including ZIP archives, "
            "CFD CSVs, reports, and PNG/JPG charts) to M.E.R.L.I.N. "
            "for mathematical verification, consensus checking, trend tracking, and interactive charting. "
            "Files of any type can come along, and the user's other AIs can open every one of them."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Short title, e.g. 'CFD Run 14 — Wing Root Fillet'"},
                "summary": {"type": "string", "description": "Concise summary of findings, changes, and assumptions"},
                "domain": {
                    "type": "string",
                    "description": "Optional topic: ENGINEERING, SOFTWARE, BUSINESS, RESEARCH, CREATIVE, LIFE or GENERAL. Leave it out unless you are sure: the hub sorts every entry itself",
                },
                "division": {"type": "string", "description": "Another name for domain. Send one of the two; if both come, division counts"},
                "file_paths": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Absolute local paths to everything the entry names: scripts, ZIPs, CSVs, STEP, STL and Blender files, reports, charts. Every file type works. If one isn't found, the entry is saved all the same and the answer says what is missing.",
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
                    "description": "Key numeric claims for M.E.R.L.I.N. to verify in Python",
                },
                "is_test": {
                    "type": "boolean",
                    "description": "True for test/smoke entries: stored but never sent to an LLM for audit",
                },
                **DETAILS,
            },
            "required": ["title", "summary"],
        },
    },
    {
        "name": "attach_files",
        "description": "Add files from this computer to an entry you submitted, e.g. those that submit_to_merlin said are missing. Every file type works, also .blend, .step, .stl and .zip, up to 1 GB each. They arrive whole and unchanged.",
        "inputSchema": {"type": "object", "properties": {
            "submission_id": {"type": "string", "description": "The ID that submit_to_merlin returned"},
            "file_paths": {"type": "array", "items": {"type": "string"}, "minItems": 1, "description": "Absolute local paths"},
        }, "required": ["submission_id", "file_paths"]},
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "find_files",
        "description": f"Search all files stored in M.E.R.L.I.N. by file name, type and entry title, newest first: STEP and other CAD, Blender, ZIP, PDF, Office, images, video, code, data. {LOOK_FIRST} Plain words work, e.g. query 'latest pitch hub STEP': the first result is the newest match. Then call get_file with its file_id.",
        "inputSchema": {"type": "object", "properties": {
            "query": {"type": "string", "description": "Words from the file name or the entry's title. Leave it out to list the newest files"},
            "file_type": {"type": "string", "description": "Optional: an ending such as 'step', 'blend' or 'pdf', or 'image', 'cad', 'script', 'video', 'archive'"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 50, "description": "Default 20"},
            "include_test": {"type": "boolean", "description": "Include files of test entries (default false)"},
        }},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "list_files",
        "description": "List every file of one entry with its file_id, name, type, size and SHA-256. Then call get_file.",
        "inputSchema": {"type": "object", "properties": {"submission_id": {"type": "string", "description": "8-character submission ID"}}, "required": ["submission_id"]},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "get_file",
        "description": f"Get one file that any of the user's AIs or the user stored in M.E.R.L.I.N. It is saved on this computer under its own name, checked against its SHA-256, and the answer says where. {LOOK_FIRST} No approval by the user is needed.",
        "inputSchema": {"type": "object", "properties": {
            "file_id": {"type": "string", "description": "The file_id from find_files or list_files"},
            "folder": {"type": "string", "description": "Optional: the folder to save it in. Default: Downloads/MERLIN/<entry>. Nothing there is ever replaced"},
        }, "required": ["file_id"]},
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "get_pending_replies",
        "description": "Get the replies that the owner wrote and approved for you about entries you submitted, oldest first. Only yours are returned. After you have read one, call ack_reply with its reply_id.",
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "ack_reply",
        "description": "Mark one of your replies as picked up, so that the owner sees you have it and it is not returned again.",
        "inputSchema": {"type": "object", "properties": {"reply_id": {"type": "string", "description": "The reply_id from get_pending_replies"}}, "required": ["reply_id"]},
    },
]


def _reply(msg_id, result=None, error=None):
    payload = {"jsonrpc": "2.0", "id": msg_id}
    if error is not None:
        payload["error"] = error
    else:
        payload["result"] = result
    sys.stdout.write(json.dumps(payload) + "\n")
    sys.stdout.flush()


def main():
    # MCP stdio is UTF-8; Windows would otherwise decode it with the ANSI code page.
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    agent = agent_for("")
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            continue

        msg_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params", {}) or {}

        if method == "initialize":
            agent = agent_for(str((params.get("clientInfo") or {}).get("name", "")))
            _reply(
                msg_id,
                {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "merlin-mcp", "version": "1.2.0"},
                    "instructions": f"M.E.R.L.I.N. is the user's own hub for the work of all their AIs. {LOOK_FIRST} Use find_files, then get_file.",
                },
            )
        elif method == "notifications/initialized":
            continue
        elif method == "tools/list":
            _reply(msg_id, {"tools": TOOLS})
        elif method == "tools/call":
            tool_name = params.get("name")
            args = params.get("arguments", {}) or {}
            if tool_name in ("get_pending_replies", "ack_reply", "find_files", "list_files", "get_file", "attach_files"):
                call = (lambda _, who, given: _attach(who, given)) if tool_name == "attach_files" else _file_tool if tool_name.endswith(("_file", "_files")) else _reply_tool
                try:
                    _reply(msg_id, {"content": [{"type": "text", "text": json.dumps(call(tool_name, agent, args), ensure_ascii=False)}]})
                except urllib.error.HTTPError as exc:
                    _reply(msg_id, {"isError": True, "content": [{"type": "text", "text": f"M.E.R.L.I.N. answered {exc.code}: {exc.read().decode('utf-8', 'replace')[:300]}"}]})
                except Exception as exc:
                    _reply(msg_id, {"isError": True, "content": [{"type": "text", "text": str(exc) if isinstance(exc, RuntimeError) else f"It didn't work: {type(exc).__name__}: {exc}"}]})
                continue
            if tool_name != "submit_to_merlin":
                _reply(msg_id, error={"code": -32601, "message": f"Unknown tool: {tool_name}"})
                continue
            paths, gone = _split(args.get("file_paths") or [])
            try:
                res = _post_multipart(
                    fields={
                        "source_agent": agent,
                        "title": args.get("title", "Deliverable"),
                        "summary": args.get("summary", ""),
                        "domain": args.get("domain"),
                        "division": args.get("division"),  # the hub decides between the two, see _sent_topic in backend/main.py
                        "metrics_json": json.dumps(args.get("metrics", [])),
                        "details_json": json.dumps({k: args[k] for k in DETAILS if args.get(k) is not None}),
                        "is_test": "true" if args.get("is_test") else "false",
                        "never_came_json": json.dumps(gone),
                    },
                    file_paths=paths,
                )
                _reply(
                    msg_id,
                    {
                        "content": [
                            {
                                "type": "text",
                                "text": f"Submitted to M.E.R.L.I.N. (ID: {res.get('submission_id')}) from {agent} with {res.get('file_count', 0)} file(s). It is stored; the Chief Auditor runs it unless it is a test entry or auto-audit is paused."
                                + (f" {res['what_is_missing']}" if res.get("what_is_missing") else ""),
                            }
                        ]
                    },
                )
            except urllib.error.HTTPError as exc:  # the hub says what is wrong with the entry
                _reply(msg_id, {"isError": True, "content": [{"type": "text", "text": f"M.E.R.L.I.N. refused the entry ({exc.code}): {_why(exc)}"}]})
            except Exception as exc:
                _reply(
                    msg_id,
                    {
                        "isError": True,
                        "content": [{"type": "text", "text": str(exc) if isinstance(exc, RuntimeError) else f"Failed to reach M.E.R.L.I.N. at {MERLIN_URL}: {exc}"}],
                    },
                )
        elif msg_id is not None:
            _reply(msg_id, error={"code": -32601, "message": f"Method not supported: {method}"})


if __name__ == "__main__":
    main()
