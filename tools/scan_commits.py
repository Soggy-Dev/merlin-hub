"""Looks for keys, private part numbers and other things that don't belong in Git, before they get there.

  python tools/scan_commits.py               what the next commit would add
  python tools/scan_commits.py main..phase0  what every commit on a branch adds, also what a later one took out again

The same rules as the DLP gate, the owner's private ones included. Only the rule and the file are said, never what was found.
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from router import config, dlp_gate  # noqa: E402

# The public rules only know made-up examples, and these files have to hold them. A key, or one of the owner's own rules, counts here like anywhere else.
EXAMPLES, HOLD_THEM = {"merlin-cad-part-number", "merlin-step-file", "merlin-usml-marking"}, ("config/dlp_patterns.toml", "tests/test_gate0.py", "tests/test_router.py")


def git(*args: str) -> str:
    return subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=config.ROOT, capture_output=True, check=True, shell=False).stdout.decode("utf-8", "replace")


def added(patch: str) -> dict[str, str]:
    """{file: the lines it gains}"""
    out: dict[str, list[str]] = {}
    name, inside = "", False
    for line in patch.splitlines():
        if line.startswith("diff --git "):
            inside = False
        elif not inside and line.startswith("+++ "):
            name = line[6:]
        elif line.startswith("@@"):
            inside = True
        elif inside and line.startswith("+"):
            out.setdefault(name, []).append(line[1:])
    return {k: "\n".join(v) for k, v in out.items()}


def main(what: str = "") -> int:
    gate = dlp_gate.Gate(config.load())
    parts = [(c, added(git("show", "--format=", "--text", c))) for c in git("rev-list", what).split()] if what else [("staged", added(git("diff", "--cached", "--text")))]
    found = size = made_up = 0
    for commit, files in parts:
        whole = "\n".join(files.values())
        size += len(whole)
        for name, words in files.items() if whole and gate.scan(whole) else []:
            for kind, rule in gate.scan(words):
                if rule in EXAMPLES and name in HOLD_THEM:
                    made_up += 1
                    continue
                found += 1
                print(f"{commit[:9]} {name}: {rule} ({kind})")
    print(f"{found} found in {len(parts)} {'commit' if len(parts) == 1 else 'commits'}, {size:,} characters added. Not counted: {made_up} made-up examples in the DLP rules and their tests.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:2]))
