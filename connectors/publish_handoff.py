#!/usr/bin/env python3
"""
Publishes one iteration (STEP files + raw scripts + reports) as the active MERLIN hand-off. Standard library only.

  # a folder or ZIP exported by ChatGPT:
  python connectors/publish_handoff.py --source C:\\path\\to\\exports\\bracket_rev_a.zip --revision REV-A --run run-01 \\
      --division ENGINEERING --title "Bracket Rev A" --summary "Three hole patterns"

  # files already in handoffs/REV-A/run-01/ :
  python connectors/publish_handoff.py --revision REV-A --run run-01 --division ENGINEERING --title "Bracket Rev A"

An existing run folder is never written over: use a new --run for each iteration.
The commit defaults to HEAD of the repository given by --repo (this repository if omitted).
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
import uuid

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(REPO, "backend"))
from artifacts import extract_zip  # noqa: E402  (standard library only)

SLUG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
OWN = {"handoff.json", "manifest.json", "_status.json"}


def skipped(rel: str) -> bool:
    parts = rel.split("/")
    return any(p in ("__pycache__", ".git", "node_modules") for p in parts) or parts[-1].startswith(".env")


def sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_commit(repo: str) -> str:
    try:
        out = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"], capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        sys.exit(f"No git commit found in {repo}. Pass --commit or --repo.")
    dirty = subprocess.run(["git", "-C", repo, "status", "--porcelain"], capture_output=True, text=True).stdout.strip()
    if dirty:
        print(f"Note: {repo} has uncommitted changes, which the recorded commit does not cover.", file=sys.stderr)
    return out.stdout.strip()


def secret() -> str:
    if os.getenv("MERLIN_INGEST_SECRET"):
        return os.environ["MERLIN_INGEST_SECRET"].strip()
    try:
        with open(os.path.join(REPO, ".env"), encoding="utf-8-sig") as f:
            for line in f:
                if line.startswith("MERLIN_INGEST_SECRET="):
                    return line.split("=", 1)[1].strip().strip("\"'")
    except OSError:
        pass
    sys.exit("MERLIN_INGEST_SECRET is not set in the environment or .env.")


def walk(folder: str) -> dict:
    out = {}
    for base, _, names in os.walk(folder):
        for name in names:
            path = os.path.join(base, name)
            rel = os.path.relpath(path, folder).replace("\\", "/")
            if skipped(rel):
                print(f"Skipped: {rel}", file=sys.stderr)
            else:
                out[rel] = path
    return out


def main():
    p = argparse.ArgumentParser(description="Publish a release bundle as the active MERLIN hand-off")
    p.add_argument("--source", help="Folder or ZIP to copy in. Omit if the files are already in handoffs/<revision>/<run>/")
    p.add_argument("--revision", required=True)
    p.add_argument("--run", required=True, help="Run ID, one per iteration")
    p.add_argument("--division", help="a topic from frontend/public/topics.json, e.g. ENGINEERING")
    p.add_argument("--title")
    p.add_argument("--summary")
    p.add_argument("--agent", help="Who made it, e.g. CHATGPT (UNKNOWN if omitted)")
    p.add_argument("--iteration", help="Iteration ID (default <revision>/<run>)")
    p.add_argument("--submission", help="Link an existing Round Table entry instead of adding one")
    p.add_argument("--commit", help="Git commit the bundle was built from")
    p.add_argument("--repo", default=REPO, help="Repository to read the commit from")
    p.add_argument("--script", action="append", default=[], metavar="FILE=SCRIPT", help="Raw script behind a file, e.g. bracket.step=scripts/bracket.py")
    p.add_argument("--test", action="store_true", help="Mark as a test hand-off")
    p.add_argument("--root", default=os.path.join(REPO, "handoffs"), help="Drop zone folder")
    p.add_argument("--url", default=os.getenv("MERLIN_API", "http://localhost:8000"))
    args = p.parse_args()

    for label, value in (("--revision", args.revision), ("--run", args.run)):
        if not SLUG.match(value):
            sys.exit(f"{label} must be 1-64 letters, digits, '.', '_' or '-'.")
    key = secret()
    rev_dir = os.path.join(args.root, args.revision)
    target = os.path.join(rev_dir, args.run)
    work = target

    if args.source:
        if os.path.exists(target):
            sys.exit(f"{target} already exists. Use a new --run for a new iteration.")
        if not os.path.exists(args.source):
            sys.exit(f"Not found: {args.source}")
        work = os.path.join(rev_dir, f".incoming-{uuid.uuid4().hex[:6]}")  # the watcher ignores this name
        os.makedirs(work)
        try:
            if os.path.isdir(args.source):
                for rel, path in walk(args.source).items():
                    dest = os.path.join(work, *rel.split("/"))
                    os.makedirs(os.path.dirname(dest), exist_ok=True)
                    shutil.copy2(path, dest)
                    if sha256(path) != sha256(dest):
                        raise OSError(f"{rel} did not copy correctly")
            elif args.source.lower().endswith(".zip"):
                extract_zip(args.source, work)
                entries = os.listdir(work)
                if len(entries) == 1 and os.path.isdir(os.path.join(work, entries[0])):  # one wrapping folder
                    inner = work + "-inner"
                    os.rename(os.path.join(work, entries[0]), inner)
                    os.rmdir(work)
                    os.rename(inner, work)
            else:
                shutil.copy2(args.source, work)
        except Exception as exc:
            shutil.rmtree(work, ignore_errors=True)
            sys.exit(f"Copy failed, nothing published: {exc}")
    elif not os.path.isdir(target):
        sys.exit(f"{target} does not exist. Pass --source or copy the files there first.")

    # handoff.json: keep what the exporting agent wrote, let the command line win.
    meta_path = os.path.join(work, "handoff.json")
    meta = {}
    if os.path.isfile(meta_path):
        with open(meta_path, encoding="utf-8-sig") as f:
            meta = json.load(f)
    for name, value in (
        ("division", args.division), ("title", args.title), ("summary", args.summary), ("source_agent", args.agent),
        ("iteration_id", args.iteration), ("submission_id", args.submission), ("commit_sha", args.commit),
    ):
        if value:
            meta[name] = value
    if args.test:
        meta["is_test"] = True
    if not meta.get("commit_sha"):
        meta["commit_sha"] = git_commit(args.repo)

    declared = {}
    for item in meta.get("files", []):
        entry = {"filename": item} if isinstance(item, str) else dict(item)
        declared[entry["filename"].replace("\\", "/")] = entry
    for rel, path in walk(work).items():
        if rel not in OWN:  # hashes are recorded here and checked again by the server; an agent's own claims are left as they are
            entry = declared.setdefault(rel, {"filename": rel})
            entry.setdefault("sha256", sha256(path))
            entry.setdefault("size_bytes", os.path.getsize(path))
    for pair in args.script:
        name, _, script = pair.partition("=")
        if name not in declared or not script:
            sys.exit(f"--script {pair}: expected FILE=SCRIPT with a FILE from the bundle")
        declared[name]["raw_script_path"] = script
    meta["files"] = list(declared.values())
    with open(meta_path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)
    os.replace(meta_path + ".tmp", meta_path)
    if work != target:
        os.rename(work, target)

    req = urllib.request.Request(
        f"{args.url}/api/handoffs/publish",
        data=json.dumps({"revision": args.revision, "run_id": args.run}).encode(),
        headers={"Content-Type": "application/json", "X-Merlin-Secret": key},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=600) as resp:
            row = json.load(resp)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        try:
            body = json.loads(body)["detail"]
        except (ValueError, KeyError):
            pass
        sys.exit(f"Not published ({exc.code}): {body}")
    except OSError as exc:
        sys.exit(f"MERLIN is not reachable at {args.url} ({exc}). The files are in {target} and publish when it is back.")

    print(json.dumps({k: row[k] for k in ("id", "division", "title", "commit_sha", "manifest_sha256", "submission_id", "is_active", "is_test", "already_published")}, indent=2))
    for a in row["artifacts"]:
        print(f"  {a['size_bytes']:>12,}  {a['sha256'][:12]}  {a['name']}")
    orphans = [a["name"] for a in row["artifacts"] if a["kind"] == "cad" and not a["raw_script_path"]]
    if orphans:
        print(f"No raw script recorded for: {', '.join(orphans)}. Name it with --script FILE=SCRIPT next time.", file=sys.stderr)


if __name__ == "__main__":
    main()
