import copy
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from router import config, db, dlp_gate, fsm, gpu  # noqa: E402
from router.executors.local_gpu import Local  # noqa: E402

REAL = config.load(own=Path("no-such-file.toml"))  # the public settings: no test depends on the owner's own limits, or shows them
LIMITS = {"tokens": 300_000, "requests": 30}  # made up, like the money below


def agy_usage(five=100.0, week=98.0, resets=("2026-12-10T21:00:00Z", "2026-12-14T22:03:22Z"), email="somebody@example.com"):
    """What `agy usage --json` prints. Percentages are what is LEFT, as Google gives them. None: the number is left out of the list."""
    row = lambda name, window, left, at: {"id": f"gemini-{window}", "name": name, "window": window, **({} if left is None else {"remaining_fraction": left / 100}), "reset_time": at}  # noqa: E731
    text = "".join(f"Gemini Models\t{n}\t{x or 0:.0f}%\t{at}\n" for n, x, at in (("Weekly Limit Remaining", week, resets[1]), ("Five Hour Limit Remaining", five, resets[0])))
    return json.dumps({"account": email, "response": text, "command": {"data": {"groups": [
        {"name": "Gemini Models", "buckets": [row("Weekly Limit Remaining", "weekly", week, resets[1]), row("Five Hour Limit Remaining", "5h", five, resets[0])]},
        {"name": "Claude and GPT Models", "buckets": [row("Weekly Limit Remaining", "weekly", 0, resets[1])]}]}}}).encode()


def grok_usage(used=20, resets="December 14, 19:57"):
    return f"Plan: Free\nWeekly limit: {used}%\nNext reset: {resets}\n".encode()


class Plans:
    """What `usage` says for both, apart from the questions, and how often it was asked."""

    def __init__(self):
        self.agy, self.grok, self.asked = agy_usage(), grok_usage(), []

    def __call__(self, argv):
        name = "gemini_cli" if "--json" in argv else "grok_cli"
        self.asked.append(name)
        out = self.agy if name == "gemini_cli" else self.grok
        return subprocess.CompletedProcess(argv, 1 if out is None else 0, out or b"", b"")


class Clock:
    """Time that only passes when somebody waits."""

    def __init__(self):
        self.at, self.waits = datetime(2026, 12, 10, 18, 0, tzinfo=timezone.utc), []

    def __call__(self):
        return self.at

    def sleep(self, seconds):
        self.waits.append(seconds)
        self.at += timedelta(seconds=seconds)


class Spawner:
    """Stands in for the CLIs: nothing is started, and every call is counted."""

    def __init__(self, out=b"", code=0, err=b""):
        self.calls, self.out, self.code, self.err, self.plans = [], out, code, err, Plans()

    def __call__(self, argv, stdin, timeout, cwd, extra=None):
        if "usage" in argv:
            return self.plans(argv)
        self.calls.append((argv, stdin))
        out = self.out(argv, cwd) if callable(self.out) else self.out
        return subprocess.CompletedProcess(argv, self.code, out, self.err)


class Api:
    """Stands in for the paid key."""

    def __init__(self, text="paid answer", usage=(1000, 200, 1500), wrong=None):
        self.calls, self.text, self.usage, self.wrong = [], text, usage, wrong

    def __call__(self, url, headers, body, timeout):
        self.calls.append((url, headers, body))
        if self.wrong:
            raise self.wrong
        a, b, c = self.usage
        return {"model": "gemini-helium", "choices": [{"message": {"content": self.text}}], "usage": {"prompt_tokens": a, "completion_tokens": b, "total_tokens": c}}


class Qwen:
    """Stands in for llama-server: notes when it thinks, a form when it has one."""

    def __init__(self, form='{"executive_summary":"One sum is wrong.","checks":[{"what":"L/D","formula":"0.82 / 0.05","reported":18.2}],"claims":[{"claim":"Customers were happy","confirmed_by":"nothing","check":0,"quote":""}],"discrepancies":[],"next_steps":[]}'):
        self.bodies, self.form = [], form

    def __call__(self, url, body, timeout):
        self.bodies.append(body)
        text = self.form if "response_format" in body else "local answer"
        return {"choices": [{"message": {"content": text}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 50, "completion_tokens": 20}}


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    """The real settings, with made-up keys and nothing that points outside a temporary folder."""
    c = copy.deepcopy(REAL)
    c["paths"] = {"database": str(tmp_path / "merlin.db"), "artifacts": str(tmp_path / "handoffs")}
    c["tests"]["answers"] = str(tmp_path / "answers.json")
    c["dlp"]["private_rules"] = str(tmp_path / "none.toml")
    c["metered_api"]["enabled"] = True
    c["api_cap"].update(monthly_hard_cap_usd=4.0, kill_switch_pct=75, ask_above_usd=0.3)
    c["windows"] = {name: {"5HR": dict(LIMITS), "DAILY": {k: 3 * v for k, v in LIMITS.items()}, "WEEKLY": {k: 9 * v for k, v in LIMITS.items()}} for name in ("claude_cli", "codex_cli")}
    c["windows"]["grok_cli"] = {"WEEKLY": {"tokens": 200_000}}
    c["plan_meter"].update(gemini_least_left_pct=20, grok_most_used_pct=70)
    c["quick"]["per_day"], c["metered_api"]["daily_requests"] = 60, 30
    c["free_key"].update(per_day=150, kept_for_spoken=70)
    c["local_gpu"]["approved_for"] = ["audit"]
    for e in c["executors"].values():
        e["program"] = sys.executable  # a real program, so that finding it works; it is never started
    monkeypatch.setenv("GEMINI_PAID_API_KEY", "made-up-paid-key")
    monkeypatch.setenv("GEMINI_API_KEY", "made-up-free-key")
    monkeypatch.setenv("MERLIN_PRIVATE_WORDS", "Bank of Nowhere")
    return c


class Bench:
    def __init__(self, cfg, **more):
        self.cfg, self.clock, self.spawn, self.api, self.qwen = cfg, Clock(), more.pop("spawn", None) or Spawner(), more.pop("api", None) or Api(), more.pop("qwen", None) or Qwen()
        self.busy = ("", "")
        self.db = db.Database(cfg["paths"]["database"])
        lease = gpu.Lease(cfg, self.db, find=lambda: self.busy, clock=self.clock)
        self.unloaded = []
        lease.unload_qwen, lease.unload_gemma = lambda: self.unloaded.append("qwen"), lambda: self.unloaded.append("gemma")
        local = Local(cfg, lease, send=self.qwen)
        local.start = lambda: None
        self.router = fsm.Router(cfg, self.db, spawn=self.spawn, send=self.api, local=local, clock=self.clock, sleep=self.clock.sleep, dice=lambda a, b: a)

    def events(self, *kinds):
        with self.db.open() as c:
            return [dict(r) for r in c.execute("SELECT * FROM audit_events ORDER BY event_id") if not kinds or r["event_type"] in kinds]

    def spend(self, usd):
        with self.db.change() as c:
            c.execute("INSERT INTO api_spend_ledger (month_ym, provider, model, input_tokens, output_tokens, cost_usd, created_at, micros) VALUES (?,'gemini','gemini-helium',0,0,?,?,?)", (self.router.ledger.month(), usd, db.stamp(self.clock()), round(usd * 1e6)))


@pytest.fixture
def bench(cfg):
    return lambda **more: Bench(cfg, **more)


@pytest.fixture
def quick_gate(monkeypatch):
    """Betterleaks finds nothing: for tests that are about something else."""
    monkeypatch.setattr(dlp_gate.Gate, "scan", lambda self, text: [])
