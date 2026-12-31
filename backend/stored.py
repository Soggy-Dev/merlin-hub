"""Every file the hub keeps, whichever way it came: found by name, type or entry, and handed to another agent unchanged.

Two places hold them: an entry's own list (what came along with it, also what a ZIP held) and the table `uploads` (what came later or
was big, see big_files.py). Here they are one list with one kind of ID. Before a file is handed out its size and SHA-256 are compared
with what was noted when it arrived. Nothing is ever opened or run.

A download link holds a signed note of the file, the agent and the hour it ends. It is not stored, and the gateway passes it on in a
header, so that it is in no log.
"""
import base64
import hashlib
import hmac
import json
import mimetypes
import os
import re
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

import db
from artifacts import CAD_EXTS, SCRIPT_EXTS, path_for, sha256_file
from db import SubmissionRow, UploadRow

LINK_SECONDS = int(float(os.getenv("MERLIN_DOWNLOAD_LINK_MINUTES") or 60) * 60)
# The owner's own assistants. They share files without the question about export control; an entry or a topic that the owner has
# switched to "Export controlled" stays on this PC for them too.
OWN = frozenset({"CLAUDE", "CLAUDE_CODE", "CHATGPT", "CODEX"})
IMAGES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}
TEXTS = (
    ".txt", ".md", ".csv", ".tsv", ".json", ".jsonl", ".log", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".xml", ".svg", ".html", ".css", ".tsx", ".jsx",
    ".mjs", ".cjs", ".sql", ".diff", ".patch", ".tex", ".h", ".hpp", ".rs", ".go", ".java", ".liquid", *(e for e in SCRIPT_EXTS if e != ".wbjn"),
)
MIMES = {
    ".step": "model/step", ".stp": "model/step", ".stl": "model/stl", ".glb": "model/gltf-binary", ".gltf": "model/gltf+json", ".obj": "model/obj", ".3mf": "model/3mf",
    ".iges": "model/iges", ".igs": "model/iges", ".dxf": "image/vnd.dxf", ".blend": "application/x-blender", ".7z": "application/x-7z-compressed", ".md": "text/markdown",
    ".csv": "text/csv", ".zip": "application/zip", ".pdf": "application/pdf", ".mp4": "video/mp4", ".svg": "image/svg+xml",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", **IMAGES,
}
# What people call a type. Anything else is taken as the ending itself.
TYPES: Dict[str, Tuple[str, ...]] = {
    **dict.fromkeys(("step", "stp"), (".step", ".stp")), **dict.fromkeys(("iges", "igs"), (".iges", ".igs")), **dict.fromkeys(("blender", "blend"), (".blend",)),
    **dict.fromkeys(("image", "picture", "photo", "screenshot"), (*IMAGES, ".svg")), **dict.fromkeys(("jpg", "jpeg"), (".jpg", ".jpeg")), "gltf": (".gltf", ".glb"),
    "solidworks": (".sldprt", ".sldasm"), "cad": CAD_EXTS, "archive": (".zip", ".7z"), "video": (".mp4", ".mov", ".webm"), "script": SCRIPT_EXTS, "markdown": (".md",),
    **dict.fromkeys(("excel", "spreadsheet"), (".xlsx", ".csv")), "word": (".docx",), **dict.fromkeys(("powerpoint", "slides"), (".pptx",)),
}
PLAIN_TYPES = {e[1:] for e in MIMES} | {"fbx", "f3d", "sldprt", "sldasm", "txt", "json", "py"}  # endings that also count as a type inside a search
FILLER = frozenset("a an and any by can do entry fetch file files find for from get give in is it last latest me merlin most my new newest of on open please recent show that the this to version with you".split())

_FILE_ID = re.compile(r"^([A-Za-z0-9_-]{1,32})-([0-9a-f]{10})$")
_KEY = hashlib.sha256(b"merlin download link\0" + os.getenv("MERLIN_INGEST_SECRET", "").strip().encode()).digest()


class Missing(Exception):
    """Why a file can't be handed out, in words for whoever asked."""


def _ext(name: str) -> str:
    return os.path.splitext(name.lower())[1]


def mime_of(name: str) -> str:
    return MIMES.get(_ext(name)) or mimetypes.guess_type(name)[0] or "application/octet-stream"


def file_id(sub_id: str, uri: str) -> str:
    return f"{sub_id}-{hashlib.sha256(uri.encode()).hexdigest()[:10]}"


def _view(e: Any, name: str, size: int, sha: str, uri: str, kind: str, by: str, at: Optional[datetime]) -> Dict[str, Any]:
    return {
        "file_id": file_id(e.id, uri), "name": name.replace("\\", "/").rsplit("/", 1)[-1] or name, "path_in_entry": name if "/" in name else "", "type": _ext(name)[1:] or "none",
        "mime_type": mime_of(name), "kind": kind, "size_bytes": size, "sha256": sha, "added_at": at.astimezone(timezone.utc).isoformat() if at else None, "sent_by": by,
        "submission_id": e.id, "entry_title": e.title, "available": path_for(uri) is not None, "is_test": e.is_test, "archived": e.archived,
        "_uri": uri, "_export": db.export_of(e.domain, e.export_state), "_words": f"{e.title} {e.short_title or ''}",
    }


def _read(sub_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """All files of entries that aren't in the trash, newest first; or those of one entry."""
    s = db.SessionLocal()
    try:
        q = s.query(*(getattr(SubmissionRow, c) for c in ("id", "title", "short_title", "created_at", "source_agent", "domain", "export_state", "is_test", "archived", "artifacts_json"))).filter(SubmissionRow.deleted_at.is_(None))
        entries = {e.id: e for e in (q.filter(SubmissionRow.id == sub_id) if sub_id else q).all()}
        done = s.query(UploadRow).filter(UploadRow.status == "done")
        out = [_view(entries[u.submission_id], u.name, u.size_bytes, u.sha256, u.uri, "", u.agent, u.last_at) for u in (done.filter(UploadRow.submission_id == sub_id) if sub_id else done).all() if u.submission_id in entries]
        for e in entries.values():
            out += [_view(e, a["name"], a["size_bytes"], a["sha256"], a["uri"], a.get("kind", ""), e.source_agent, e.created_at) for a in json.loads(e.artifacts_json or "[]")]
        return sorted(out, key=lambda f: f["added_at"] or "", reverse=True)
    finally:
        s.close()


def public(f: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in f.items() if not k.startswith("_") and v != ""}


def closed_to(agent: str, export: str) -> bool:
    """Whether the files of an entry stay on this PC. Its sender's sign-in is enough, except where the owner has switched it off."""
    return export == "controlled" or (export == "held" and agent not in OWN)


def why_closed(f: Dict[str, Any]) -> str:
    if f["_export"] == "held":
        return "This entry waits for the owner's answer about export control, so its files stay on their PC for now."
    return "The owner has switched this entry or its whole topic to 'Export controlled', so its files stay on their PC. Only they can change that, with the switch on the entry in the hall."


def _exists(sub_id: str) -> bool:
    e = db.get_submission(sub_id)
    return bool(e and not e["deleted_at"])


def of_entry(sub_id: str, agent: str) -> List[Dict[str, Any]]:
    found = _read(sub_id)
    if not found and not _exists(sub_id):
        raise Missing(f"No submission with ID {sub_id}.")
    if found and closed_to(agent, found[0]["_export"]):
        raise Missing(why_closed(found[0]))
    return found


def for_pages(sub_ids: List[str]) -> Dict[str, List[Dict[str, Any]]]:
    """The files of each of these entries, for the owner's own pages, in the trash too."""
    s, wanted = db.SessionLocal(), set(sub_ids)
    try:
        out: Dict[str, List[Dict[str, Any]]] = {}
        rows = [(u.submission_id, u.name, u.size_bytes, u.uri) for u in s.query(UploadRow).filter(UploadRow.submission_id.in_(wanted), UploadRow.status == "done").order_by(UploadRow.last_at.desc()).all()]
        for e in s.query(SubmissionRow.id, SubmissionRow.artifacts_json).filter(SubmissionRow.id.in_(wanted)).all():
            rows += [(e.id, a["name"], a["size_bytes"], a["uri"]) for a in json.loads(e.artifacts_json or "[]")]
        for sub_id, name, size, uri in rows:
            out.setdefault(sub_id, []).append({"id": file_id(sub_id, uri), "name": name, "size_bytes": size, "here": path_for(uri) is not None})
        return out
    finally:
        s.close()


def _words(text: str) -> List[str]:
    return re.findall(r"[^\W_]+", text.lower())


def _endings(kind: str) -> Tuple[str, ...]:
    kind = kind.strip().lower().lstrip(".")
    return TYPES.get(kind) or TYPES.get(kind.removesuffix("s")) or (f".{kind}",)


def find(query: str = "", file_type: str = "", agent: str = "", limit: int = 20, include_test: bool = False) -> Dict[str, Any]:
    """Newest first. "the latest pitch hub STEP" works as it stands: filler is left out and a type inside the words counts as one."""
    everything = _read()
    words = [w for w in _words(query) if w not in FILLER]
    kinds = [w for w in words if w in TYPES or w.removesuffix("s") in TYPES or w in PLAIN_TYPES] if not file_type else []
    wanted = _endings(file_type) if file_type else tuple(e for w in kinds for e in _endings(w))

    def search(words: List[str], wanted: Tuple[str, ...]) -> Tuple[List[Dict[str, Any]], bool]:
        scored = []
        for f in everything:
            if wanted and not f["name"].lower().endswith(wanted):
                continue
            text = " ".join(_words(f"{f['path_in_entry'] or f['name']} {f['_words']} {f['submission_id']} {f['sent_by']}"))
            hits = sum(w in text or (len(w) > 3 and w.removesuffix("s") in text) for w in words)
            if hits or not words:
                scored.append((hits, f))
        best = max((h for h, _ in scored), default=0)
        return [f for h, f in scored if h == best], best == len(words)

    found, whole = search([w for w in words if w not in kinds], wanted)
    if kinds and not (found and whole):  # perhaps the word was part of a name after all
        again, sure = search(words, ())
        found, whole = (again, sure) if sure and again else (found, whole)
    tests = 0 if include_test else sum(f["is_test"] for f in found)
    found = [f for f in found if include_test or not f["is_test"]]
    shut = [f for f in found if closed_to(agent, f["_export"])]
    found = [f for f in found if not closed_to(agent, f["_export"])]
    out: Dict[str, Any] = {"count": len(found), "files": [public(f) for f in found[:limit]]}
    if found and not whole:
        out["note"] = "No file matches all the words. These match most of them."
    if shut:
        out["kept_back"] = f"{len(shut)} more matching file(s) stay on the owner's PC. " + why_closed(shut[0])
    if tests:
        out["tests_left_out"] = tests
    return out


def one(fid: str, agent: Optional[str]) -> Dict[str, Any]:
    """One file, ready to be handed out: it is there, it is unchanged, and this agent may have it. agent=None is the owner's own page."""
    m = _FILE_ID.match(fid or "")
    f = next((f for f in _read(m[1]) if f["file_id"] == fid), None) if m else None
    if not f:
        raise Missing("There is no file with this ID. Use find_files or list_files to get it.")
    if agent is not None and closed_to(agent, f["_export"]):
        raise Missing(why_closed(f))
    path = path_for(f["_uri"])
    if not path:
        raise Missing(f"{f['name']} is listed, but it isn't kept on the hub's disk.")
    if os.path.getsize(path) != f["size_bytes"] or sha256_file(path) != f["sha256"]:
        raise Missing(f"{f['name']} is no longer what arrived: its SHA-256 has changed on the hub's disk, so it isn't handed out.")
    return {**f, "_path": path}


def _sign(note: str) -> str:
    return base64.urlsafe_b64encode(hmac.new(_KEY, note.encode(), hashlib.sha256).digest()).decode().rstrip("=")


def link(f: Dict[str, Any], agent: str, host: str) -> str:
    note = f"{f['file_id']}.{int(time.time()) + LINK_SECONDS}.{agent}"
    return f"https://{host}/download/{note}.{_sign(note)}/{quote(f['name'])}"


def behind(token: str) -> Dict[str, Any]:
    """The file a link stands for. What the owner has changed since then counts."""
    note, _, sign = (token or "").rpartition(".")
    parts = note.split(".")
    if len(parts) != 3 or not hmac.compare_digest(sign.encode(), _sign(note).encode()):
        raise Missing("This download link does not exist.")
    if int(parts[1]) < time.time():
        raise Missing("This download link has expired. Call get_file again for a new one.")
    return one(parts[0], parts[2])
