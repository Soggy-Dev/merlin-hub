#!/usr/bin/env python3
"""
M.E.R.L.I.N. Local MCP Server (Zero-Dependency Python Stdlib)
Connects Claude Desktop, Claude Code, and Codex CLI directly to M.E.R.L.I.N..

Exposes `submit_to_merlin`, so finished CFD ZIPs, reports, wing-section updates, and metrics push automatically to http://localhost:8000,
and `get_pending_replies` and `ack_reply` for what the owner answers.
"""
import json
import mimetypes
import os
import sys
import urllib.error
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
    missing = [p for p in file_paths or [] if not p or not os.path.isfile(p)]
    if missing:  # sending the entry without them would store file_count 0 and look like success
        raise FileNotFoundError(f"Nothing was submitted. Not found: {', '.join(map(str, missing))}")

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


# The optional parts of an entry, written by the backend's details.py; backend/tests/test_details.py compares the two.
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "details.schema.json"), encoding="utf-8") as _f:
    DETAILS = json.load(_f)

TOOLS = [
    {
        "name": "submit_to_merlin",
        "description": (
            "Automatically pushes a finished engineering or business deliverable (including ZIP archives, "
            "CFD CSVs, reports, and PNG/JPG charts) to M.E.R.L.I.N. "
            "for mathematical verification, consensus checking, trend tracking, and interactive charting."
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
                    "description": "Absolute local paths to the raw scripts, ZIPs, CSVs, STEP files, reports or charts. Every path must exist.",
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
                    "serverInfo": {"name": "merlin-mcp", "version": "1.0.0"},
                },
            )
        elif method == "notifications/initialized":
            continue
        elif method == "tools/list":
            _reply(msg_id, {"tools": TOOLS})
        elif method == "tools/call":
            tool_name = params.get("name")
            args = params.get("arguments", {}) or {}
            if tool_name in ("get_pending_replies", "ack_reply"):
                try:
                    _reply(msg_id, {"content": [{"type": "text", "text": json.dumps(_reply_tool(tool_name, agent, args), ensure_ascii=False)}]})
                except urllib.error.HTTPError as exc:
                    _reply(msg_id, {"isError": True, "content": [{"type": "text", "text": f"M.E.R.L.I.N. answered {exc.code}: {exc.read().decode('utf-8', 'replace')[:300]}"}]})
                except Exception as exc:
                    _reply(msg_id, {"isError": True, "content": [{"type": "text", "text": f"Failed to reach M.E.R.L.I.N.: {exc}"}]})
                continue
            if tool_name != "submit_to_merlin":
                _reply(msg_id, error={"code": -32601, "message": f"Unknown tool: {tool_name}"})
                continue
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
                    },
                    file_paths=args.get("file_paths", []),
                )
                _reply(
                    msg_id,
                    {
                        "content": [
                            {
                                "type": "text",
                                "text": f"Submitted to M.E.R.L.I.N. (ID: {res.get('submission_id')}) from {agent} with {res.get('file_count', 0)} file(s). It is stored; the Chief Auditor runs it unless it is a test entry or auto-audit is paused.",
                            }
                        ]
                    },
                )
            except urllib.error.HTTPError as exc:  # the hub says what is wrong with the entry
                try:
                    why = json.loads(exc.read().decode("utf-8")).get("detail", "")
                except ValueError:
                    why = ""
                _reply(msg_id, {"isError": True, "content": [{"type": "text", "text": f"M.E.R.L.I.N. refused the entry ({exc.code}): {why}"}]})
            except Exception as exc:
                _reply(
                    msg_id,
                    {
                        "isError": True,
                        "content": [{"type": "text", "text": str(exc) if isinstance(exc, (FileNotFoundError, RuntimeError)) else f"Failed to reach M.E.R.L.I.N. at {MERLIN_URL}: {exc}"}],
                    },
                )
        elif msg_id is not None:
            _reply(msg_id, error={"code": -32601, "message": f"Method not supported: {method}"})


if __name__ == "__main__":
    main()
