"""Which files an entry speaks of but doesn't have: names such as "wing_v4.step", and plain words such as "a Blender file".

Worked out from the entry's words each time it is shown, so the remark goes away by itself once the files are there. A file that another
entry holds isn't missing. Of a ZIP only its list of names is read, nothing in it is unpacked. Code and notes don't count for software
entries: those name the files of a project, not something that was made to be handed on.
"""
import json
import os
import re
import zipfile
from functools import lru_cache
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

import big_files
import db
from artifacts import CAD_EXTS, path_for
from db import SubmissionRow, UploadRow
from stored import MIMES, TEXTS

PACKED = (".7z", ".rar", ".tar", ".gz", ".tgz")
PLAIN = frozenset(TEXTS) - {".csv", ".tsv", ".svg"}  # code and notes
ENDINGS = {*MIMES, *TEXTS, *CAD_EXTS, *PACKED, ".f3z", ".3dm", ".gcode", ".exr", ".hdr", ".psd", ".mov", ".webm", ".wav", ".mp3", ".ipynb", ".cas", ".msh", ".inp", ".vtk", ".bat", ".mat", ".parquet"}
LIBRARIES = frozenset("chart.js d3.js express.js next.js node.js nuxt.js react.js three.js vue.js".split())  # products, not files
_END = "|".join(sorted((re.escape(e[1:]) for e in ENDINGS), key=len, reverse=True))
_URL = re.compile(r"\b[a-z][a-z0-9+.-]*://\S+", re.I)
_QUOTED = re.compile(rf"[`\"“‘]([^`\"“”‘’\n]{{1,160}}\.(?:{_END}))[`\"”’]", re.I)
_BARE = re.compile(rf"(?<![\w.@%*])[\w*][\w()+\-./\\*]*\.(?:{_END})(?!\w)", re.I)

# What people call a type, and the endings that settle it.
KINDS: Dict[str, Tuple["re.Pattern[str]", Tuple[str, ...]]] = {
    "STEP file": (re.compile(r"\bSTEP\b|(?<!\w)\.ste?p\b"), (".step", ".stp")),
    "STL file": (re.compile(r"\bSTLs?\b|(?<!\w)\.stl\b"), (".stl",)),
    "Blender file": (re.compile(r"\bBlender\b(?! ?\d+\.\d+ (?!file|project|scene|model))|(?<!\w)\.blend\b"), (".blend",)),
    "ZIP file": (re.compile(r"\bZIPs?\b|(?<!\w)\.zip\b|\bzip(?= (?:file|archive|package|bundle))"), (".zip",)),
    "DXF file": (re.compile(r"\bDXFs?\b"), (".dxf",)),
    "GLB file": (re.compile(r"\bGLBs?\b"), (".glb", ".gltf")),
    "3MF file": (re.compile(r"\b3MFs?\b"), (".3mf",)),
    "PDF file": (re.compile(r"\bPDFs?\b"), (".pdf",)),
}
_THING = re.compile(r"^[\s,]*(?:[\d.]+ )?(?:files?|models?|assembl(?:y|ies)|scenes?|projects?|variants?|exports?|archives?|bundles?|packages?|kits?)\b", re.I)
_MADE = re.compile(r"\b(?:attach\w*|includ\w*|finished|completed|deliver(?:ed|s|ables?)|export(?:ed|s)|comes? with|contains?|saved|packaged)\b", re.I)
_OTHERS = re.compile(r"\b(?:no|not|without|source|original|official|manufacturers?|suppliers?|vendors?|own|reference|uploaded|against|from|current|aircraft|existing|an already)\b", re.I)
_ELSEWHERE = re.compile(r"\b(?:unavailable|not (?:attached|included|available)|remains?|there|referenced|were read back|was read back|reimport\w*|built (?:on|from))\b|#?\b(?=[a-f]*\d)[0-9a-f]{8}\b", re.I)


def plain(name: str) -> str:
    """A name without its folders and without what changes on the way: capitals, spaces, dashes."""
    return re.sub(r"[\W_]+", "", name.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].lower())


def _ext(name: str) -> str:
    return os.path.splitext(name.lower())[1]


def names_in(text: str) -> List[str]:
    """The file names in a text, in order, without folders. Patterns like "*.py" and web addresses are none."""
    text = _URL.sub(" ", text or "")
    found = [(m.start(1), m[1]) for m in _QUOTED.finditer(text)]
    found += [(m.start(), m[0]) for m in _BARE.finditer(_QUOTED.sub(lambda m: " " * len(m[0]), text))]
    out: Dict[str, str] = {}
    for _, whole in sorted(found):
        parts = re.split(r"[\\/]+", whole)
        for part in [p for p in parts[:-1] if _ext(p) in ENDINGS] + parts[-1:]:  # "a.step/b.step", "kit.zip/wing.stl"
            part = part.strip()
            stem, ext = os.path.splitext(part)
            if "*" not in part and ext and stem.strip("._- ") and part.lower() not in LIBRARIES and not (ext == ".m" and len(stem) < 2):  # "3 p.m."
                out.setdefault(plain(part), part)
    return list(out.values())


def kinds_in(text: str) -> List[str]:
    """Types that a text says it comes with, without a name: "Finished Blender file and two STEP models". Somebody else's files don't count."""
    out = []
    for sentence in re.split(r"(?<=[.;!?])\s+|\n+", _URL.sub(" ", text or "")):
        if _ELSEWHERE.search(sentence):
            continue
        made = _MADE.search(sentence)
        for kind, (word, _) in KINDS.items():
            for m in word.finditer(sentence):
                before = " ".join(sentence[: m.start()].split()[-4:])
                if (made or _THING.match(sentence[m.end():])) and not _OTHERS.search(before) and kind not in out:
                    out.append(kind)
    return out


@lru_cache(maxsize=512)
def _names_of_zip(path: str, size: int) -> Optional[Tuple[str, ...]]:
    """The list of names at the end of a ZIP. None when it can't be read, or is so long that reading it isn't worth it."""
    try:
        with open(path, "rb") as f:
            f.seek(max(0, size - 65_600))
            tail = f.read()
        at = tail.rfind(b"PK\x05\x06")
        if at < 0 or b"PK\x06\x07" in tail or int.from_bytes(tail[at + 12 : at + 16], "little") > 4 * big_files.MB:
            return None
        with zipfile.ZipFile(path) as z:
            return tuple(z.namelist())
    except Exception:
        return None


def _held(files: Iterable[Tuple[str, str]]) -> Tuple[Set[str], bool]:
    """All names that come with these files (name, uri), plain; and whether one of them is a package nobody can look into."""
    names, closed = set(), False
    for name, uri in files:
        names.add(plain(name))
        if _ext(name) in PACKED:
            closed = True
        elif _ext(name) == ".zip":
            path = path_for(uri) if uri else None
            inside = _names_of_zip(path, os.path.getsize(path)) if path else None
            closed = closed or inside is None
            names.update(plain(n) for n in inside or ())
    return names - {""}, closed


def _has(names: Set[str], name: str, text: str = "") -> bool:
    """Something may stand in front of a stored name. And a name with spaces is read from its last word on: "Pitch hub v3.step" as "v3.step"."""
    want = plain(name)
    return want in names or any(n.endswith(want) and (len(want) >= 8 or n in text) for n in names)


def compare(title: str, summary: str, more: Iterable[str], topic: str, files: Iterable[Tuple[str, str]], never_came: Iterable[str] = (), elsewhere: Any = set) -> List[str]:
    """What is missing, by name first. `more`: other sentences of the sender, searched for names only. `elsewhere()` gives the names that other entries hold."""
    have, closed = _held(files)
    if closed:
        return []
    text = f"{title}\n{summary}"
    named = [n for n in names_in("\n".join([text, *more])) if topic != "SOFTWARE" or _ext(n) not in PLAIN]
    lost = list({plain(n): n for n in never_came if not _has(have, n)}.values())
    run = re.sub(r"[\W_]+", "", text.lower())
    left = [n for n in named if not _has(have, n, run) and not _has({plain(x) for x in lost}, n)]
    if left:
        others = elsewhere()
        left = [n for n in left if not _has(others, n)]
    settled = have | {plain(n) for n in [*named, *lost]}  # a name says more than its type does
    return lost + left + [k for k in kinds_in(text) if not any(n.endswith(tuple(plain(e) for e in KINDS[k][1])) for n in settled)]


def of_entries(ids: Iterable[str]) -> Dict[str, List[str]]:
    """What each of these entries lacks. Entries that lack nothing aren't in it. What is on its way right now isn't missing."""
    s, wanted = db.SessionLocal(), list(ids)
    try:
        rows = s.query(*(getattr(SubmissionRow, c) for c in ("id", "title", "summary", "details_json", "domain", "source_agent", "never_came_json"))).filter(SubmissionRow.id.in_(wanted)).all()
        files: Dict[str, List[Tuple[str, str]]] = {}
        for i, kept in s.query(SubmissionRow.id, SubmissionRow.artifacts_json).filter(SubmissionRow.deleted_at.is_(None) | SubmissionRow.id.in_(wanted)).all():
            try:
                files[i] = [(a["name"], a.get("uri") or "") for a in json.loads(kept or "[]")]
            except (ValueError, KeyError, TypeError):
                files[i] = []
        coming = (UploadRow.status == "open") & (UploadRow.last_at > big_files._now() - big_files.SILENCE)
        for u in s.query(UploadRow.submission_id, UploadRow.name, UploadRow.uri).filter((UploadRow.status == "done") | coming).all():
            if u.submission_id in files:
                files[u.submission_id].append((u.name, u.uri or ""))
    finally:
        s.close()
    everywhere: Set[str] = set()

    def elsewhere() -> Set[str]:
        if not everywhere:
            everywhere.update(plain(n) for some in files.values() for n, _ in some)
        return everywhere

    out = {}
    for r in rows:
        if r.source_agent == "GITHUB":  # it lists what changed in a project
            continue
        try:
            given = json.loads(r.details_json or "{}")
            more = [t for k in ("assumptions", "next_steps") for t in given.get(k) or [] if isinstance(t, str)]
            lacks = compare(r.title, r.summary or "", more, r.domain, files.get(r.id, []), json.loads(r.never_came_json or "[]"), elsewhere)
        except Exception as exc:  # one odd entry must not take the whole list with it
            print(f"[files] {r.id}: not looked at for missing files: {type(exc).__name__}: {exc}", flush=True)
            continue
        if lacks:
            out[r.id] = lacks
    return out


ANY_TYPE = "Every file type works, also .blend, .step, .stl and .zip."


def note(sub_id: str, lacks: List[str], agent: str, here: bool = False) -> str:
    """What the sender is told right away, and how it adds the files. `here`: it uses the connector on this computer."""
    if not lacks:
        return ""
    said = ", ".join(f"a {n}" if n in KINDS else n for n in lacks[:12]) + (f" and {len(lacks) - 12} more" if len(lacks) > 12 else "")
    if here:
        how = f"call attach_files with submission_id '{sub_id}' and the full paths in file_paths."
    elif agent == "CHATGPT":
        how = f"call attach_files with submission_id '{sub_id}' and the files from this chat in 'attachments'. If you have no attach_files, ask the user to refresh the M.E.R.L.I.N. connector or to drag the files onto the entry in the hall."
    else:
        how = f"for each file call request_upload with submission_id '{sub_id}', file_name, size_bytes and sha256, then send it to the link you get."
    return f"FILES MISSING: the entry is saved, but it mentions {said}, and that isn't attached. Add it now: {how} {ANY_TYPE} Don't submit the entry again. If a file was only mentioned and isn't meant to be here, nothing is left to do."
