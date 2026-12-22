"""Publishes release bundles as hand-offs.

A bundle is a folder, handoffs/<revision>/<run_id>/, holding the STEP files, raw scripts and reports of ONE iteration
plus a handoff.json describing it:

  {
    "division": "ENGINEERING",          required, a topic from topics.json
    "title": "Bracket Rev A",           required
    "commit_sha": "<git commit>",       required (connectors/publish_handoff.py fills it in from git)
    "summary": "...", "source_agent": "CHATGPT", "iteration_id": "...", "is_test": false,
    "submission_id": "1a2b3c4d",        optional: link an existing entry instead of creating one
    "files": ["a.step", {"filename": "b.step", "sha256": "...", "size_bytes": 1, "raw_script_path": "scripts/b.py"},
              {"filename": "huge.step", "uri": "https://.../releases/...", "sha256": "...", "size_bytes": 1}]
  }

Publishing checks every declared file, hashes the folder, writes manifest.json and makes the hand-off the active one
for its division. A published run is final: changed files need a new run_id.
"""
import asyncio
import json
import os
import re
import threading
import uuid
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

import db
import topics
from artifacts import HANDOFF_ROOT, describe, extract_zip, kind_of, path_for, sha256_file, uri_for

SCHEMA = "merlin.handoff/1"
SLUG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
HEX64 = re.compile(r"^[0-9a-fA-F]{64}$")
COMMIT = re.compile(r"^[0-9a-fA-F]{7,64}$")
META, MANIFEST, STATUS = "handoff.json", "manifest.json", "_status.json"
OWN_FILES = {META, MANIFEST, STATUS, STATUS + ".tmp", MANIFEST + ".tmp"}
JUNK = {"desktop.ini", "thumbs.db", ".ds_store"}
PARTIAL_EXTS = (".tmp", ".part", ".partial", ".crdownload", ".download")

RegisterCallback = Callable[[Dict[str, Any], List[Tuple[str, str]], List[Dict[str, Any]]], Awaitable[str]]
_publish_lock = threading.Lock()


class HandoffError(Exception):
    """The bundle cannot be published. conflict=True: that run is already published with other content."""

    def __init__(self, message: str, conflict: bool = False):
        super().__init__(message)
        self.conflict = conflict


def run_dir(revision: str, run_id: str) -> str:
    for label, value in (("revision", revision), ("run_id", run_id)):
        if not isinstance(value, str) or not SLUG.match(value):
            raise HandoffError(f"'{label}' must be 1-64 letters, digits, '.', '_' or '-', starting with a letter or digit.")
    return os.path.join(HANDOFF_ROOT, revision, run_id)


def bundle_files(folder: str) -> List[Tuple[str, str]]:
    """[(relative name, path)] of everything in the bundle except the files MERLIN itself reads or writes."""
    out = []
    for base, dirs, names in os.walk(folder):
        for d in dirs:
            if os.path.islink(os.path.join(base, d)):
                raise HandoffError(f"Links are not allowed in a bundle: {d}")
        for name in names:
            path = os.path.join(base, name)
            rel = os.path.relpath(path, folder).replace("\\", "/")
            if rel in OWN_FILES or name.lower() in JUNK:
                continue
            if os.path.islink(path):
                raise HandoffError(f"Links are not allowed in a bundle: {rel}")
            if name.lower().endswith(PARTIAL_EXTS) or name.startswith("~$"):
                raise HandoffError(f"Still being written: {rel}")
            out.append((rel, path))
    return sorted(out)


def read_meta(folder: str) -> Dict[str, Any]:
    path = os.path.join(folder, META)
    if not os.path.isfile(path):
        raise HandoffError(f"{META} is missing. Add it last, after the other files have finished copying.")
    try:
        with open(path, encoding="utf-8-sig") as f:
            meta = json.load(f)
    except (ValueError, OSError) as exc:
        raise HandoffError(f"{META} is not readable JSON: {exc}")
    if not isinstance(meta, dict):
        raise HandoffError(f"{META} must be a JSON object.")
    topic = topics.resolve(meta["division"]) if isinstance(meta.get("division"), str) else None
    if not topic:
        raise HandoffError(f"{META}: 'division' must be one of {', '.join(topics.IDS)}.")
    meta["division"] = topic
    if not isinstance(meta.get("title"), str) or not 0 < len(meta["title"].strip()) <= 256:
        raise HandoffError(f"{META}: 'title' is required (max 256 characters).")
    if not isinstance(meta.get("commit_sha"), str) or not COMMIT.match(meta["commit_sha"]):
        raise HandoffError(f"{META}: 'commit_sha' is required (7-64 hex). connectors/publish_handoff.py fills it in from git.")
    if not isinstance(meta.get("is_test", False), bool):
        raise HandoffError(f"{META}: 'is_test' must be true or false.")
    for key in ("summary", "source_agent", "iteration_id", "submission_id"):
        if meta.get(key) is not None and not isinstance(meta[key], str):
            raise HandoffError(f"{META}: '{key}' must be text.")
    if not isinstance(meta.get("files", []), list):
        raise HandoffError(f"{META}: 'files' must be a list.")
    return meta


def _declared(meta: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for item in meta.get("files", []):
        entry = {"filename": item} if isinstance(item, str) else item
        if not isinstance(entry, dict) or not isinstance(entry.get("filename"), str) or not entry["filename"]:
            raise HandoffError(f"{META}: every item in 'files' needs a 'filename'.")
        name = entry["filename"].replace("\\", "/")
        if name in out:
            raise HandoffError(f"{META}: {name} is listed twice.")
        out[name] = entry
    return out


def _script_for(name: str, declared: Dict[str, Any], scripts: List[str]) -> Optional[str]:
    """The raw script that produced a file: as declared, else the script with the same stem, else the bundle's only script."""
    if declared.get("raw_script_path"):
        return str(declared["raw_script_path"]).replace("\\", "/")
    if name in scripts:
        return name
    stem = os.path.splitext(os.path.basename(name))[0].lower()
    same = [s for s in scripts if os.path.splitext(os.path.basename(s))[0].lower() == stem]
    if len(same) == 1:
        return same[0]
    return scripts[0] if len(scripts) == 1 and kind_of(name) == "cad" else None


def build_records(folder: str, meta: Dict[str, Any], iteration_id: str) -> List[Dict[str, Any]]:
    """One manifest record per file. Raises with the full list of problems if anything is missing or does not match."""
    present = dict(bundle_files(folder))
    declared = _declared(meta)
    problems: List[str] = []
    records: List[Dict[str, Any]] = []
    scripts = [n for n in present if kind_of(n) == "script"]

    for name, path in present.items():
        before = os.stat(path)
        if before.st_size == 0:
            problems.append(f"{name}: empty file")
            continue
        info = describe(name, path)
        after = os.stat(path)
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            problems.append(f"{name}: changed while it was being read")
        want = declared.get(name, {})
        if want.get("sha256") and str(want["sha256"]).lower() != info["sha256"]:
            problems.append(f"{name}: SHA-256 differs from {META}")
        if want.get("size_bytes") is not None and want["size_bytes"] != info["size_bytes"]:
            problems.append(f"{name}: size is {info['size_bytes']} bytes, {META} says {want['size_bytes']}")
        records.append({**info, "storage": "local"})

    for name, want in declared.items():
        if name in present:
            continue
        uri, sha, size = want.get("uri"), want.get("sha256"), want.get("size_bytes")
        if isinstance(uri, str) and uri.startswith("https://") and HEX64.match(str(sha or "")) and type(size) is int and size > 0:
            # Lives in a GitHub release / LFS: recorded as claimed, not downloaded or checked here.
            records.append({"name": name, "size_bytes": size, "sha256": sha.lower(), "uri": uri, "kind": kind_of(name), "storage": "external"})
        else:
            problems.append(f"{name}: missing (external files need an https uri, sha256 and size_bytes)")

    known = {r["name"] for r in records}
    for r in records:
        script = _script_for(r["name"], declared.get(r["name"], {}), scripts)
        if script and script not in known:
            problems.append(f"{r['name']}: its raw script {script} is missing")
        r["raw_script_path"] = script
        r["iteration_id"] = iteration_id
    if not records and not problems:
        problems.append("the bundle has no files")
    if problems:
        raise HandoffError("Not published. " + "; ".join(problems))
    return sorted(records, key=lambda r: r["name"])


def _write_atomic(path: str, data: bytes) -> None:
    with open(path + ".tmp", "wb") as f:
        f.write(data)
    os.replace(path + ".tmp", path)


def _fingerprint(records: List[Dict[str, Any]]) -> List[Tuple[str, str]]:
    return sorted((r.get("name") or r.get("filename"), r["sha256"]) for r in records)


def _load_manifest(folder: str) -> Optional[Dict[str, Any]]:
    try:
        with open(os.path.join(folder, MANIFEST), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) and data.get("schema") == SCHEMA else None
    except (OSError, ValueError):
        return None


def prepare(revision: str, run_id: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Validates and hashes the bundle, then writes manifest.json. Returns (hand-off data, already-published row or {})."""
    folder = run_dir(revision, run_id)
    if not os.path.isdir(folder):
        raise HandoffError(f"No folder handoffs/{revision}/{run_id}.")
    meta = read_meta(folder)
    published = db.find_handoff(revision, run_id)
    manifest_path = os.path.join(folder, MANIFEST)
    ours = _load_manifest(folder)
    if os.path.isfile(manifest_path) and ours is None and not published:
        # A manifest the exporting agent wrote itself: keep it, under another name, as part of the bundle.
        kept = os.path.join(folder, "source_manifest.json")
        if os.path.exists(kept):
            raise HandoffError("Both manifest.json and source_manifest.json exist and neither was written by MERLIN.")
        os.rename(manifest_path, kept)

    iteration_id = (meta.get("iteration_id") or f"{revision}/{run_id}")[:128]
    commit = meta["commit_sha"].lower()
    if published:
        refusal = f"{revision}/{run_id} is already published as #{published['id']} with different content. Put the new iteration in a new run folder."
        try:
            records = build_records(folder, meta, iteration_id)
        except HandoffError as exc:
            raise HandoffError(f"{refusal} ({exc})", conflict=True)
        if _fingerprint(records) != _fingerprint(published["artifacts"]) or commit != published["commit_sha"]:
            raise HandoffError(refusal, conflict=True)
        return {}, published
    records = build_records(folder, meta, iteration_id)

    manifest = {
        "schema": SCHEMA,
        "division": meta["division"],
        "revision": revision,
        "run_id": run_id,
        "iteration_id": iteration_id,
        "title": meta["title"].strip(),
        "commit_sha": commit,
        "is_test": meta.get("is_test", False),
        "files": [
            {
                "filename": r["name"],
                "size": r["size_bytes"],
                "sha256": r["sha256"],
                "uri": r["uri"],
                "iteration_id": r["iteration_id"],
                "raw_script_path": r["raw_script_path"],
                "storage": r["storage"],
            }
            for r in records
        ],
    }
    # No timestamp inside, so the same bundle always gives the same manifest hash.
    _write_atomic(manifest_path, (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    return {
        "id": uuid.uuid4().hex[:8],
        "division": meta["division"],
        "title": manifest["title"],
        "summary": meta.get("summary") or "",
        "commit_sha": commit,
        "manifest_sha256": sha256_file(manifest_path),
        "manifest_uri": uri_for(manifest_path),
        "artifacts": records,
        "revision": revision,
        "run_id": run_id,
        "iteration_id": iteration_id,
        "is_test": manifest["is_test"],
        "source_agent": (meta.get("source_agent") or "UNKNOWN").upper()[:32],
        "submission_id": meta.get("submission_id"),
    }, {}


def _prepare_and_store(revision: str, run_id: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    with _publish_lock:  # the watcher and the API may both reach the same folder
        data, existing = prepare(revision, run_id)
        if existing:
            return {}, {**existing, "already_published": True}
        if data["submission_id"]:
            if not db.get_submission(data["submission_id"]):
                raise HandoffError(f"No submission with ID {data['submission_id']} to link.")
        else:
            data["submission_id"] = uuid.uuid4().hex[:8]
            data["new_submission"] = True
        return data, {**db.create_handoff(data), "already_published": False}


async def publish(revision: str, run_id: str, register: RegisterCallback) -> Dict[str, Any]:
    """Publishes one run folder and adds the matching Round Table entry. Publishing the same content again is a no-op."""
    data, row = await asyncio.to_thread(_prepare_and_store, revision, run_id)
    if data.get("new_submission"):
        await register(data, bundle_files(run_dir(revision, run_id)), data["artifacts"])
    await asyncio.to_thread(_set_status, run_dir(revision, run_id), "published", f"Hand-off #{row['id']}", row["id"])
    return row


def verify(row: Dict[str, Any]) -> Dict[str, Any]:
    """Re-hashes a published hand-off's files and manifest against what was recorded."""
    problems, checked, external = [], 0, 0
    for a in row["artifacts"]:
        if a.get("storage") == "external":
            external += 1
            continue
        path = path_for(a["uri"])
        checked += 1
        if not path:
            problems.append(f"{a['name']}: missing")
        elif sha256_file(path) != a["sha256"]:
            problems.append(f"{a['name']}: changed since it was published")
    if row.get("manifest_uri"):
        path = path_for(row["manifest_uri"])
        if not path or sha256_file(path) != row["manifest_sha256"]:
            problems.append("manifest.json: missing or changed")
    return {"handoff_id": row["id"], "intact": not problems, "checked": checked, "external_not_checked": external, "problems": problems}


# --- drop zone -------------------------------------------------------------------------------------------------------

def _set_status(folder: str, state: str, message: str, handoff_id: Optional[str] = None) -> None:
    """Leaves a note in the run folder, so whoever dropped the files can see what happened."""
    data = json.dumps({"state": state, "message": message, "handoff_id": handoff_id}, indent=2).encode("utf-8")
    path = os.path.join(folder, STATUS)
    try:
        if os.path.isfile(path):
            with open(path, "rb") as f:
                if f.read() == data:
                    return
        _write_atomic(path, data)
    except OSError as exc:
        print(f"[handoffs] could not write {path}: {exc}", flush=True)


def _snapshot(folder: str) -> Tuple:
    out = []
    for base, _, names in os.walk(folder):
        for name in names:
            if name in (STATUS, STATUS + ".tmp", MANIFEST, MANIFEST + ".tmp"):
                continue
            stat = os.stat(os.path.join(base, name))
            out.append((os.path.relpath(os.path.join(base, name), folder), stat.st_size, stat.st_mtime_ns))
    return tuple(sorted(out))


def _unpack_run_zip(zip_path: str) -> None:
    """handoffs/<revision>/<run_id>.zip -> handoffs/<revision>/<run_id>/. The ZIP itself is kept inside the bundle."""
    folder = zip_path[:-4]
    staging = os.path.join(os.path.dirname(zip_path), f".unpack-{uuid.uuid4().hex[:6]}")
    os.makedirs(staging)
    extract_zip(zip_path, staging)
    root = staging
    entries = os.listdir(staging)
    if not os.path.isfile(os.path.join(staging, META)) and len(entries) == 1 and os.path.isdir(os.path.join(staging, entries[0])):
        root = os.path.join(staging, entries[0])  # exported with one wrapping folder
    os.rename(root, folder)
    if root != staging:
        os.rmdir(staging)
    os.rename(zip_path, os.path.join(folder, os.path.basename(zip_path)))


def scan_once(seen: Dict[str, Tuple], tried: Dict[str, Tuple]) -> List[Tuple[str, str]]:
    """Run folders whose content is new and has not changed since the previous scan (i.e. finished copying or syncing)."""
    ready = []
    for revision in sorted(os.listdir(HANDOFF_ROOT)):
        rev_dir = os.path.join(HANDOFF_ROOT, revision)
        if not SLUG.match(revision) or not os.path.isdir(rev_dir) or os.path.islink(rev_dir):
            continue
        for entry in sorted(os.listdir(rev_dir)):
            path = os.path.join(rev_dir, entry)
            try:
                if entry.lower().endswith(".zip") and os.path.isfile(path) and SLUG.match(entry[:-4]):
                    stat = os.stat(path)
                    snap = (stat.st_size, stat.st_mtime_ns)
                    if tried.get(path) == snap:
                        continue
                    if seen.get(path) == snap:
                        tried[path] = snap
                        if os.path.exists(path[:-4]):
                            print(f"[handoffs] {revision}/{entry}: a folder with that run ID already exists, not unpacked", flush=True)
                        else:
                            _unpack_run_zip(path)
                    seen[path] = snap
                elif SLUG.match(entry) and os.path.isdir(path) and not os.path.islink(path):
                    snap = _snapshot(path)
                    if snap and seen.get(path) == snap and tried.get(path) != snap:
                        tried[path] = snap
                        ready.append((revision, entry))
                    seen[path] = snap
            except Exception as exc:
                print(f"[handoffs] {revision}/{entry}: {exc}", flush=True)
    return ready


async def watch_handoffs_loop(register: RegisterCallback, interval: float = 5.0):
    os.makedirs(HANDOFF_ROOT, exist_ok=True)
    seen: Dict[str, Tuple] = {}
    tried: Dict[str, Tuple] = {}
    while True:
        try:
            for revision, run_id in await asyncio.to_thread(scan_once, seen, tried):
                folder = run_dir(revision, run_id)
                try:
                    row = await publish(revision, run_id, register)
                    if not row["already_published"]:
                        print(f"[handoffs] published {revision}/{run_id} as #{row['id']} ({row['division']})", flush=True)
                except HandoffError as exc:
                    await asyncio.to_thread(_set_status, folder, "conflict" if exc.conflict else "waiting", str(exc))
                    print(f"[handoffs] {revision}/{run_id}: {exc}", flush=True)
        except Exception as exc:
            print(f"[handoffs] scan failed: {type(exc).__name__}: {exc}", flush=True)
        await asyncio.sleep(interval)
