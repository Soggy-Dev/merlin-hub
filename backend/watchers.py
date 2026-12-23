import asyncio
import os
import shutil
import uuid
from typing import Awaitable, Callable, Dict, List, Optional, Tuple

import httpx

import room

INBOX_ROOT = os.path.abspath(os.getenv("INBOX_ROOT", "/app/inbox"))
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "").strip()
GITHUB_REPOS = [r.strip() for r in os.getenv("GITHUB_REPOS", "").split(",") if r.strip()]
GITHUB_POLL_SECONDS = int(os.getenv("GITHUB_POLL_SECONDS", "60"))

IngestCallback = Callable[[str, str, str, Optional[str], List[Tuple[str, bytes]], List[dict]], Awaitable[None]]


async def watch_inbox_loop(ingest_cb: IngestCallback):
    """
    Watches /app/inbox for any ZIP, CSV, report, or image saved by desktop tools/scripts.
    Automatically ingests new files into M.E.R.L.I.N. and moves them into inbox/.processed/.
    """
    os.makedirs(INBOX_ROOT, exist_ok=True)
    processed_dir = os.path.join(INBOX_ROOT, ".processed")
    os.makedirs(processed_dir, exist_ok=True)

    waiting = set()
    while True:
        try:
            entries = [
                f
                for f in os.listdir(INBOX_ROOT)
                if not f.startswith(".") and os.path.isfile(os.path.join(INBOX_ROOT, f))
            ]
            for fname in entries:
                fpath = os.path.join(INBOX_ROOT, fname)
                try:
                    room.check(os.path.getsize(fpath))
                except room.NoRoom as exc:  # it stays in the inbox until there is room
                    if fname not in waiting:
                        print(f"[inbox] a file has to wait: {exc}", flush=True)
                    waiting.add(fname)
                    continue
                waiting.discard(fname)
                with open(fpath, "rb") as f:
                    data = f.read()
                dest = os.path.join(processed_dir, f"{uuid.uuid4().hex[:6]}_{fname}")
                shutil.move(fpath, dest)
                await ingest_cb(
                    "INBOX",
                    f"Inbox Drop: {fname}",
                    f"Automatically ingested '{fname}' from the local M.E.R.L.I.N. inbox folder.",
                    None,
                    [(fname, data)],
                    [],
                )
        except Exception:
            pass
        await asyncio.sleep(4)


async def poll_github_repos_loop(ingest_cb: IngestCallback):
    """
    Optional background poller for GitHub repositories listed in GITHUB_REPOS.
    Detects new commits pushed by Claude Code, Codex CLI, ChatGPT, or open-source contributors
    and automatically sends the commit summary & file diffs to M.E.R.L.I.N. for auditing.
    """
    if not GITHUB_REPOS:
        return

    seen_shas: Dict[str, str] = {}
    headers = {"Accept": "application/vnd.github+json"}
    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"

    async with httpx.AsyncClient(timeout=20) as client:
        while True:
            for repo in GITHUB_REPOS:
                try:
                    resp = await client.get(f"https://api.github.com/repos/{repo}/commits?per_page=1", headers=headers)
                    if resp.status_code != 200:
                        continue
                    commits = resp.json()
                    if not commits:
                        continue
                    latest_sha = commits[0]["sha"]
                    if repo not in seen_shas:
                        seen_shas[repo] = latest_sha
                        continue
                    if seen_shas[repo] != latest_sha:
                        seen_shas[repo] = latest_sha
                        detail = await client.get(f"https://api.github.com/repos/{repo}/commits/{latest_sha}", headers=headers)
                        if detail.status_code != 200:
                            continue
                        c = detail.json()
                        msg = c.get("commit", {}).get("message", "New commit")
                        author = c.get("commit", {}).get("author", {}).get("name", "GitHub")
                        changed = [
                            f"{f.get('filename')} (+{f.get('additions', 0)}/-{f.get('deletions', 0)})"
                            for f in c.get("files", [])[:25]
                        ]
                        diff_text = f"Repo: {repo}\nCommit: {latest_sha[:7]}\nAuthor: {author}\nMessage: {msg}\n\nChanged files:\n" + "\n".join(changed)
                        await ingest_cb(
                            "GITHUB",
                            f"[{repo}] {msg.splitlines()[0][:80]}",
                            f"GitHub commit {latest_sha[:7]} by {author} touching {len(changed)} file(s).",
                            None,
                            [(f"commit_{latest_sha[:7]}.txt", diff_text.encode("utf-8"))],
                            [],
                        )
                except Exception:
                    continue
            await asyncio.sleep(GITHUB_POLL_SECONDS)
