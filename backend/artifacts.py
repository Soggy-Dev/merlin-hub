"""Artifact metadata shared by submissions and hand-offs: name, size, SHA-256 and URI. Never file contents.

Two storage roots, each served read-only by the API:
  /uploads/...   files that arrived with a submission (every upload gets its own unique name)
  /handoffs/...  release bundles, handoffs/<revision>/<run_id>/...
"""
import hashlib
import os
import re
import zipfile
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote, unquote

UPLOAD_ROOT = os.path.abspath(os.getenv("UPLOAD_ROOT", "/app/uploads"))
HANDOFF_ROOT = os.path.abspath(os.getenv("HANDOFF_ROOT", "/app/handoffs"))

SCRIPT_EXTS = (".py", ".ipynb", ".m", ".jl", ".sh", ".ps1", ".bat", ".js", ".ts", ".scad", ".fcmacro", ".jou", ".scm", ".wbjn", ".c", ".cpp")
CAD_EXTS = (".step", ".stp", ".iges", ".igs", ".stl", ".x_t", ".x_b", ".sldprt", ".sldasm", ".3mf", ".obj", ".brep", ".f3d", ".blend", ".glb", ".gltf", ".fbx", ".dxf")

LARGE = "large"  # the folder inside an entry's own that holds what came in chunks, see big_files.py
MAX_ZIP_MEMBERS = 5000
MAX_ZIP_BYTES = 8 * 1024**3

import room  # noqa: E402  (it needs the two roots above)

_hash_cache: Dict[Tuple[str, int, int], str] = {}


def sha256_file(path: str) -> str:
    """Streamed, so a 100 MB STEP file never sits in memory. Cached until the file's size or mtime changes."""
    stat = os.stat(path)
    key = (path, stat.st_mtime_ns, stat.st_size)
    if key not in _hash_cache:
        digest = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                digest.update(chunk)
        _hash_cache[key] = digest.hexdigest()
    return _hash_cache[key]


def kind_of(name: str) -> str:
    lower = name.lower()
    if lower.endswith(SCRIPT_EXTS):
        return "script"
    if lower.endswith(CAD_EXTS):
        return "cad"
    return "file"


def uri_for(path: str) -> str:
    path = os.path.abspath(path)
    for prefix, root in (("/uploads/", UPLOAD_ROOT), ("/handoffs/", HANDOFF_ROOT)):
        if path.startswith(root + os.sep):
            return prefix + quote(os.path.relpath(path, root).replace("\\", "/"))
    raise ValueError(f"Not inside an artifact folder: {path}")


def path_for(uri: str) -> Optional[str]:
    """Local path behind a stored URI, or None if it is external, missing, or points outside the storage roots."""
    for prefix, root in (("/uploads/", UPLOAD_ROOT), ("/handoffs/", HANDOFF_ROOT)):
        if str(uri).startswith(prefix):
            path = os.path.abspath(os.path.join(root, unquote(str(uri)[len(prefix):])))
            inside = os.path.realpath(path).startswith(os.path.realpath(root) + os.sep)
            return path if inside and os.path.isfile(path) else None
    return None


def describe(name: str, path: str) -> Dict[str, Any]:
    return {
        "name": name,
        "size_bytes": os.path.getsize(path),
        "sha256": sha256_file(path),
        "uri": uri_for(path),
        "kind": kind_of(name),
    }


def scan_upload_folder(sub_id: str) -> List[Dict[str, Any]]:
    """Artifact list for entries stored before artifacts were recorded."""
    root = os.path.join(UPLOAD_ROOT, sub_id)
    out = []
    for folder, _, names in os.walk(root):
        if folder == os.path.join(root, LARGE):  # listed on their own
            continue
        for stored in sorted(names):
            path = os.path.join(folder, stored)
            # top-level uploads are stored as <6 hex>_<original name>
            name = re.sub(r"^[0-9a-f]{6}_", "", stored) if folder == root else stored
            out.append(describe(name, path))
    return out


def _safe_part(part: str) -> str:
    return re.sub(r"[^\w.() +-]", "_", part).strip(" ") or "_"


def extract_zip(zip_path: str, dest: str) -> List[Tuple[str, str]]:
    """Extracts keeping the folder layout, so scripts/a/run.py and scripts/b/run.py both survive.
    Returns [(name inside the zip, path on disk)]. Raises before writing anything if the archive is unsafe."""
    out: List[Tuple[str, str]] = []
    with zipfile.ZipFile(zip_path) as zf:
        members = [m for m in zf.infolist() if not m.is_dir() and "__MACOSX" not in m.filename]
        if len(members) > MAX_ZIP_MEMBERS or sum(m.file_size for m in members) > MAX_ZIP_BYTES:
            raise ValueError("ZIP is too large to unpack")
        for m in members:
            parts = m.filename.replace("\\", "/").split("/")
            if ".." in parts or parts[0] == "" or ":" in parts[0]:
                raise ValueError(f"ZIP contains an unsafe path: {m.filename}")
        room.check(sum(m.file_size for m in members))
        used = set()
        for m in members:
            parts = [_safe_part(p) for p in m.filename.replace("\\", "/").split("/") if p not in ("", ".")]
            path = os.path.join(dest, *parts)
            stem, ext = os.path.splitext(path)
            n = 1
            while path.lower() in used or os.path.exists(path):  # never write over another member
                path = f"{stem}~{n}{ext}"
                n += 1
            used.add(path.lower())
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with zf.open(m) as src, open(path, "wb") as dst:
                for chunk in iter(lambda: src.read(1 << 20), b""):
                    dst.write(chunk)
            out.append((m.filename, path))
    return out
