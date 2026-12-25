"""What every executor gives back, and the one place where a program is started."""
import json
import os
import re
import subprocess
import tempfile
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .. import config

QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)
LIMIT = re.compile(r"\b429\b|RESOURCE_EXHAUSTED|rate.?limit|usage limit|quota exceeded|too many requests|limit reached", re.I)


@dataclass
class Result:
    ok: bool
    text: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    turns: int = 1
    cost_usd: float = 0.0
    model: str = ""
    limited: bool = False  # the provider said that it is enough for now
    until: Optional[datetime] = None  # until when, if it said so
    told: Dict[str, Tuple[float, datetime]] = field(default_factory=dict)  # how full its windows are, in percent
    seen: List[str] = field(default_factory=list)  # the web addresses its search gave it
    searched: bool = False  # it really looked on the web, so its answer isn't from memory
    problem: str = ""  # in plain words, without keys
    wait: str = ""  # it can't run now, and this is why; it is tried again
    tokens_cached: int = 0  # how many of tokens_in it had read before, where the program says so


Spawn = Callable[..., "subprocess.CompletedProcess[bytes]"]


LEAVE = 0.7  # seconds a program may take to end by itself after its last word


def spawn(argv: List[str], stdin: bytes, timeout: float, cwd: str, extra: Optional[Dict[str, str]] = None, last: Optional[Callable[[bytes], bool]] = None) -> "subprocess.CompletedProcess[bytes]":
    """Starts a program with a list of arguments and without a shell. When it takes too long, it and everything it started are ended.
    It gets no keys: with an API key in its environment a CLI would bill that instead of using the plan. `last`: knows the line that ends the answer. After it a program that lingers is ended too:
    agy waited five seconds for its own statistics once the answer was there."""
    env = {k: v for k, v in os.environ.items() if not re.search(r"KEY|SECRET|TOKEN|PASSWORD|^CLAUDE_CODE|^CLAUDECODE$|_BASE_URL$", k, re.I)}
    env.update(extra or {})
    p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd, env=env, shell=False, creationflags=QUIET)

    def end() -> None:
        if os.name == "nt":
            subprocess.run([os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "taskkill.exe"), "/PID", str(p.pid), "/T", "/F"], capture_output=True, creationflags=QUIET)
        p.kill()

    if last:
        return _until(p, argv, stdin, timeout, last, end)
    try:
        out, err = p.communicate(stdin, timeout=timeout)
    except BaseException:
        end()
        p.communicate()
        raise
    return subprocess.CompletedProcess(argv, p.returncode, out, err)


def _until(p: "subprocess.Popen[bytes]", argv: List[str], stdin: bytes, timeout: float, last: Callable[[bytes], bool], end: Callable[[], None]) -> "subprocess.CompletedProcess[bytes]":
    """The same, line by line, and no longer than until its last word."""
    lines: List[bytes] = []
    errors: List[bytes] = []
    over = threading.Event()

    def read() -> None:
        for line in p.stdout:
            lines.append(line)
            if last(line):
                break
        over.set()
        for line in p.stdout:  # so that it never waits for somebody to read
            pass
    threads = [threading.Thread(target=read, daemon=True), threading.Thread(target=lambda: errors.append(p.stderr.read()), daemon=True)]
    for t in threads:
        t.start()
    try:
        try:
            p.stdin.write(stdin)
            p.stdin.close()
        except OSError:
            pass  # it ended early, and says why itself
        if not over.wait(timeout):
            raise subprocess.TimeoutExpired(argv, timeout)
        said = bool(lines) and last(lines[-1])
        try:
            code = p.wait(LEAVE if said else 10)
        except subprocess.TimeoutExpired:
            end()
            code = 0 if said else p.wait()
    except BaseException:
        end()
        raise
    finally:
        p.wait()
        for t in threads:
            t.join(2)
        p.stdout.close(), p.stderr.close()
    return subprocess.CompletedProcess(argv, code, b"".join(lines), b"".join(errors))


def events(raw: bytes) -> List[Dict[str, Any]]:
    """The JSON lines of an output; other lines are passed over."""
    out = []
    for line in raw.decode("utf-8", errors="replace").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            out.append(row)
    return out


def short(text: str) -> str:
    return " ".join(config.hide(text).split())[:300]


def links(text: str) -> List[str]:
    """The web addresses in a text, each once, without what only ends the sentence."""
    return list(dict.fromkeys(u.rstrip(".,;:!?)]}>*'\"") for u in re.findall(r"https?://[^\s<>\"|]+", text)))


class Cli:
    """An official CLI on the plan of your own account. Started once per task, in an empty folder, without tools of its own."""
    name = ""

    def __init__(self, cfg: Dict[str, Any], start: Spawn = spawn):
        self.cfg, self.own, self.start = cfg, cfg["executors"][self.name], start

    def argv(self, folder: str, schema: Optional[str], turns: int) -> List[str]:
        args = [config.program(self.own["program"]), *self.own["args"]]
        return args + (["--model", self.own["model"]] if self.own["model"] else [])

    def feed(self, prompt: str) -> bytes:
        return prompt.encode("utf-8")

    def signed_in(self) -> bool:
        """Only for a CLI that would wait for a browser instead of saying that nobody is signed in. Its sign-in itself is never read."""
        if not (asks := self.own.get("status_args")):
            return True
        with tempfile.TemporaryDirectory(prefix="merlin-", ignore_cleanup_errors=True) as folder:
            try:
                return self.start([config.program(self.own["program"]), *asks], b"", 30, folder, self.own.get("env")).returncode == 0
            except (OSError, config.Wrong, subprocess.SubprocessError):
                return False

    def read(self, done: "subprocess.CompletedProcess[bytes]", folder: str) -> Result:
        raise NotImplementedError

    def run(self, prompt: str, schema: Optional[str] = None, turns: int = 8, seconds: float = 0) -> Result:
        with tempfile.TemporaryDirectory(prefix="merlin-", ignore_cleanup_errors=True) as folder:
            try:
                if config.ROOT in Path(folder).resolve().parents:  # a program that looks for a project from there would take this one's files along
                    return Result(False, problem="its folder would lie inside M.E.R.L.I.N.'s own, so it wasn't started")
                argv = self.argv(folder, schema, turns)
                done = self.start(argv, self.feed(prompt), min(self.own["timeout_sec"], seconds or 1e9), folder, self.own.get("env"))
            except FileNotFoundError as exc:
                return Result(False, problem=str(exc))
            except config.Wrong as exc:
                return Result(False, problem=str(exc))
            except subprocess.TimeoutExpired:
                return Result(False, problem="it took too long and was stopped")
            got = self.read(done, folder)
        said = done.stderr.decode("utf-8", errors="replace")
        if not got.ok and not got.limited and LIMIT.search(f"{got.problem} {said}"):
            got.limited = True
        if not got.ok and not got.problem:
            got.problem = short(said) or f"it ended with code {done.returncode}"
        got.problem = short(got.problem)
        return got


def until_epoch(seconds: Any) -> Optional[datetime]:
    try:
        return datetime.fromtimestamp(float(seconds), timezone.utc)
    except (TypeError, ValueError, OSError, OverflowError):
        return None
