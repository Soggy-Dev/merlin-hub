"""The router beyond Gate 0: the ledger, the plans' limits, the gate's kinds, the graphics card, the executors and the service."""
import json
import re
import subprocess
import threading
import tomllib
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path

import pytest

from router import cli, config, db, dlp_gate, fsm, gpu, lightcheck, service, spend, throttle
from router.executors import base
from router.executors.codex_cli import again
from router.executors.local_gpu import Local

ROOT = Path(__file__).resolve().parent.parent


# --- settings
@pytest.mark.parametrize("change", [
    lambda c: c["accounts"].update(claude=2), lambda c: c["accounts"].update(max_accounts_per_provider=2), lambda c: c["api_cap"].update(fallback_audit_order=["gemini_free_flash"]),
    lambda c: c["dlp"].update(fail_closed=False), lambda c: c["service"].update(host="0.0.0.0"), lambda c: c["mode"].update(background_allowed_tiers=["CLAUDE"]),
    lambda c: c["local_gpu"]["server_args"].__setitem__(c["local_gpu"]["server_args"].index("-ctv") + 1, "f16"), lambda c: c["local_gpu"].update(primary_model="gemma-4-E4B-it-Q4"), lambda c: c["executors"]["codex_cli"].update(account="claude")])
def test_settings_that_break_a_rule_are_refused(cfg, change):
    config.check(cfg)
    change(cfg)
    with pytest.raises(config.Wrong):
        config.check(cfg)


def test_a_script_is_never_started(tmp_path):
    for name in ("codex.cmd", "gemini.ps1", "claude.bat"):
        (tmp_path / name).write_text("")
        with pytest.raises(config.Wrong):
            config.program(str(tmp_path / name))
    with pytest.raises(FileNotFoundError):
        config.program("no-such-program-anywhere")


def test_no_model_name_path_or_address_in_an_executor():
    for file in (ROOT / "router" / "executors").glob("*.py"):
        code = re.sub(r'"""[\s\S]*?"""', "", file.read_text(encoding="utf-8"))
        assert not re.search(r"https?://|gemini-\d|gemini-helium|claude-(?:opus|sonnet)|gpt-|[Qq]wen_|C:/|shell=True", code), file.name


def test_the_hub_and_the_router_mean_the_same_money():
    """The old routing keeps its own numbers, so that it can be switched back on. They must not drift apart."""
    cfg, old = config.load(), (ROOT / "backend" / "spend.py").read_text(encoding="utf-8")
    number = lambda name: int(re.search(rf"^{name}\b[^=]*= ([\d_]+)", old, re.M)[1])  # noqa: E731
    assert number("CAP") == round(cfg["api_cap"]["monthly_hard_cap_usd"] * 1e6) == 5_000_000
    assert number("STOP") == number("CAP") * cfg["api_cap"]["kill_switch_pct"] // 100 == 4_500_000
    assert number("ASK") == round(cfg["api_cap"]["ask_above_usd"] * 1e6)
    for model, (a, b) in cfg["prices"].items():
        assert re.search(rf'"{re.escape(model)}": \({a:.2f}, {b:.2f}\)', old), model


# --- the ledger
def test_the_cap_holds_when_many_ask_at_once(cfg):
    """Ten requests of 90 cents at the same moment: five fit under $4.50, and the sum never passes $5."""
    ledger, got, gate = spend.Ledger(cfg, db.Database(cfg["paths"]["database"])), [], threading.Barrier(10)

    def ask():
        gate.wait()
        try:
            got.append(ledger.reserve("x", "gemini-helium", 900_000))
        except spend.Stopped:
            pass
    ts = [threading.Thread(target=ask) for _ in range(10)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(got) == 5 and ledger.spent() == 4_500_000 and ledger.stopped()


def test_stops_at_4_50_and_never_passes_5(cfg):
    ledger = spend.Ledger(cfg, db.Database(cfg["paths"]["database"]))
    ledger.before(4_499_999)
    with pytest.raises(spend.Stopped, match="left"):
        ledger.reserve("x", "gemini-helium", 500_002)
    row = ledger.reserve("x", "gemini-helium", 1)
    assert ledger.spent() == 4_500_000
    with pytest.raises(spend.Stopped, match="stopped"):
        ledger.reserve("x", "gemini-helium", 1)
    ledger.release(row)
    ledger.before(4_600_000)  # the hub's older table is replaced, not added again
    assert ledger.spent() == 4_600_000


def test_what_an_answer_costs(cfg):
    ledger = spend.Ledger(cfg, db.Database(cfg["paths"]["database"]))
    row = ledger.reserve("x", "gemini-helium", 200_000)
    assert ledger.settle(row, "gemini-helium", 10_000, 1_000, 14_000) == 10_000 * 1.5 + 4_000 * 7.5  # thinking is billed as an answer
    assert ledger.settle(row, "gemini-helium", 1, 1) == 45_000  # told twice, counted once
    lost = ledger.reserve("x", "gemini-4-neon", 200_000)
    assert ledger.settle(lost, "gemini-4-neon", 0, 0) == 200_000  # no count came back: the reserve stays
    assert ledger.summary()["spent_micros"] == 245_000
    for wrong in (lambda: ledger.reserve("x", "gemini-unknown", 5), lambda: ledger.reserve("x", "gemini-helium", 0)):
        with pytest.raises(spend.Stopped):
            wrong()


def test_a_new_month_starts_at_googles_midnight(cfg):
    at = [datetime(2027, 1, 1, 7, 59, tzinfo=timezone.utc)]
    ledger = spend.Ledger(cfg, db.Database(cfg["paths"]["database"]), lambda: at[0])
    ledger.reserve("x", "gemini-helium", 4_600_000)
    assert ledger.month() == "2026-12" and ledger.stopped()
    at[0] += timedelta(minutes=2)
    assert ledger.month() == "2027-01" and not ledger.stopped()


# --- the paid key
def run_one(b, prompt="Say hello.", provider="metered_api", mode="API_BG", **more):
    rid = b.router.start_round(mode)
    tid = b.router.enqueue(rid, prompt, provider, **more)
    b.router.step("me", rid)
    return b.router.task(tid)


def test_paid_request_is_counted(bench, quick_gate):
    b = bench()
    t = run_one(b)
    assert t["status"] == "DONE" and t["cost_usd"] == pytest.approx((1000 * 1.5 + 500 * 7.5) / 1e6)
    url, headers, body = b.api.calls[0]
    assert headers["Authorization"] == "Bearer made-up-paid-key" and b"made-up" not in body
    assert "made-up" not in json.dumps(b.events()) + open(t["output_path"], encoding="utf-8").read()


@pytest.mark.parametrize("wrong,status,left", [(urllib.error.HTTPError("u", 429, "slow", {}, BytesIO(b"quota")), "WAITING_QUOTA", 0), (urllib.error.HTTPError("u", 400, "bad", {}, BytesIO(b"no")), "FAILED", 0), (TimeoutError(), "FAILED", 1)])
def test_paid_request_that_fails(bench, quick_gate, wrong, status, left):
    from conftest import Api
    b = bench(api=Api(wrong=wrong))
    t = run_one(b, "Check it.", kind="audit", engineering=True)
    assert t["status"] == status and bool(b.router.ledger.spent()) == bool(left)
    assert not b.qwen.bodies and not b.spawn.calls  # engineering work never tries another way


@pytest.mark.parametrize("paid,why", [("", "no paid Gemini key"), ("made-up-free-key", "same as the free one")])
def test_the_free_key_never_stands_in(bench, quick_gate, monkeypatch, paid, why):
    monkeypatch.setenv("GEMINI_PAID_API_KEY", paid or " ")
    b = bench()
    t = run_one(b)
    assert t["status"] == "WAITING_QUOTA" and why in t["note"] and not b.api.calls


# --- what may leave
@pytest.mark.parametrize("text,kind,paid_audit", [
    ("My checking account at Bank of Nowhere.", "finance", False), ("Please look at Bank of Nowhere.", "finance", False), ("This part is under ITAR.", "export", False), ("The parts are EAR99.", "export", False),
    ("Bracket AMS-WG-10442-B.", "cad", True), ("ISO-10303-21; HEADER;", "cad", True), ("The year is over, I hear with my ear.", "", True), ("The armyworm ate my clearance rack.", "", True)])
def test_kinds(cfg, text, kind, paid_audit):
    gate = dlp_gate.Gate(cfg)
    assert gate.check(text, dlp_gate.FREE).kinds == ([kind] if kind else [])
    assert gate.check(text, dlp_gate.PAID, audit=True).ok is paid_audit
    assert gate.check(text, dlp_gate.LOCAL).ok


def test_the_owners_answer_opens_only_export_words(cfg):
    gate = dlp_gate.Gate(cfg)
    assert gate.check("Drone for a military use.", dlp_gate.PAID, audit=True, cleared=True).ok
    assert gate.check("The army closed the border.", dlp_gate.FREE, public=True).ok
    money = "Your bank statement: checking account balance, credit card payment and routing number."
    assert "finance" in gate.check(money, dlp_gate.FREE).kinds
    assert gate.check(money, dlp_gate.FREE, public=True).ok  # a published article about banks
    assert not gate.check("Military use, and my savings account.", dlp_gate.PAID, audit=True, cleared=True).ok


@pytest.mark.parametrize("out,code", [(b"", 0), (b"nonsense", 0), (b'{"scan":{"state":"partial","num_findings":0,"bytes_scanned":5}}', 0), (b'{"scan":{"state":"complete","num_findings":0,"bytes_scanned":5}}', 1),
                                      (b'{"scan":{"state":"complete","num_findings":0,"bytes_scanned":5}}', 42), (b'{"scan":{"state":"complete","num_findings":0,"bytes_scanned":0}}', 0)])
def test_a_scanner_that_is_not_sure_blocks(cfg, out, code):
    gate = dlp_gate.Gate(cfg, run=lambda *a, **k: subprocess.CompletedProcess(a, code, out, b""))
    assert gate.check("Say hello.", dlp_gate.FREE).kinds == ["scanner"]


def test_a_slow_scanner_blocks_and_it_never_calls_out(cfg, monkeypatch):
    seen = {}

    def run(argv, **k):
        seen.update(argv=argv, **k)
        raise subprocess.TimeoutExpired(argv, 1)
    monkeypatch.setenv("BETTERLEAKS_VALIDATE", "true")
    assert dlp_gate.Gate(cfg, run=run).check("Say hello.", dlp_gate.PAID).kinds == ["scanner"]
    assert not any("validat" in a or "analy" in a for a in seen["argv"]) and not [k for k in seen["env"] if "BETTERLEAKS" in k or "API_KEY" in k] and seen["shell"] is False


def test_private_rules_are_used(cfg, tmp_path):
    Path(cfg["dlp"]["private_rules"]).write_text('title = "mine"\n[[rules]]\nid = "mine"\ndescription = "mine"\nregex = \'\'\'ZQ-\\d{4}\'\'\'\ntags = ["cad"]\n', encoding="utf-8")
    assert dlp_gate.Gate(cfg).check("The ZQ-1234 plate.", dlp_gate.FREE).kinds == ["cad"]


@pytest.mark.parametrize("more", [{"tier": 0}, {"export_controlled": True}])
def test_protected_work_stays_here(bench, more):
    b = bench()
    b.cfg["local_gpu"]["approved_for"] = ["tier0"]
    t = run_one(b, "Say hello.", "claude_cli", "HUMAN_ROUND", **more)
    assert (t["status"], t["executed_by"]) == ("DONE", "local_gpu") and not b.spawn.calls and not b.api.calls


def test_what_builds_on_protected_work_is_protected(bench):
    b = bench()
    rid = b.router.start_round("HUMAN_ROUND")
    first = b.router.enqueue(rid, "Say hello.", "local_gpu", tier=0)
    second = b.router.enqueue(rid, "Go on.", "claude_cli", needs=(first,))
    b.router.finish(rid)
    assert b.router.task(second)["tos_class"] == "LOCAL_ONLY" and not b.spawn.calls


def test_the_estimate_is_marked_and_counted_once(cfg, tmp_path):
    ledger = spend.Ledger(cfg, db.Database(str(tmp_path / "e.db")))
    for _ in range(3):
        ledger.before(80_000, 80_000)
    s = ledger.summary()
    assert (s["spent_micros"], s["requests"]) == (80_000, 0) and "8.0 cents of it is an ESTIMATE" in s["older"]
    ledger.before(80_000)
    assert "ESTIMATE" not in ledger.summary()["older"]


def test_qwen_is_off_in_the_settings_that_ship():
    """It changed facts in its test. Until the owner says otherwise nothing goes to it by itself: at the cap, audits wait."""
    assert config.load()["local_gpu"]["approved_for"] == []


def test_qwen_gets_nothing_by_itself_before_its_test(bench, quick_gate):
    b = bench()
    b.cfg["local_gpu"]["approved_for"] = []
    b.spend(4.8)
    t = run_one(b, kind="audit")
    assert t["status"] == "WAITING_QUOTA" and "hasn't passed its test" in t["note"] and not b.qwen.bodies
    assert run_one(b, "Said for the local model itself.", "local_gpu")["status"] == "DONE"  # asked for by name


# --- the CLIs
CLAUDE = b"\n".join([
    b'{"type":"system","subtype":"init","model":"some-model"}',
    b'{"type":"rate_limit_event","rate_limit_info":{"status":"allowed","unifiedWindows":{"five_hour":{"utilization":0.33,"resetsAt":%d},"seven_day":{"utilization":0.06,"resetsAt":%d}}}}' % (1796940000, 1797400000),
    b'{"type":"result","is_error":false,"num_turns":2,"result":"ready","usage":{"input_tokens":2,"cache_creation_input_tokens":2730,"cache_read_input_tokens":649,"output_tokens":4}}'])


def test_claude(bench, quick_gate):
    from conftest import Spawner
    b = bench(spawn=Spawner(CLAUDE))
    prompt = 'Say "hello" & del *.* | $(whoami) %PATH%'
    t = run_one(b, prompt, "claude_cli", "HUMAN_ROUND")
    argv, stdin = b.spawn.calls[0]
    assert t["status"] == "DONE" and stdin.decode() == prompt and not any("hello" in a for a in argv)
    assert argv[argv.index("--max-turns") + 1] == "8" and argv[argv.index("--tools") + 1] == ""
    rows = {r["window_type"]: r for r in b.router.throttle.overview() if r["provider"] == "claude_cli"}
    assert rows["5HR"]["est_pct"] == 33.0 and rows["WEEKLY"]["est_pct"] == 6.0 and rows["DAILY"]["est_tokens"] == 3385


def test_codex_at_its_limit_rests_until_it_says(bench, quick_gate):
    from conftest import Spawner
    b = bench(spawn=Spawner('{"type":"turn.failed","error":{"message":"You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro) or try again at Dec 26th, 2026 5:46 PM."}}'.encode(), 1))
    t = run_one(b, "Say hello.", "codex_cli", "HUMAN_ROUND")
    assert t["status"] == "WAITING_QUOTA" and db.when(t["not_before"]) == again("try again at Dec 26th, 2026 5:46 PM").astimezone(timezone.utc)


def test_codex_answer_and_form(bench, quick_gate, tmp_path):
    from conftest import Spawner
    form = tmp_path / "form.json"
    form.write_text('{"type":"object","properties":{"answer":{"type":"string"}},"required":["answer"],"additionalProperties":false}')

    def out(text):
        def write(argv, cwd):
            Path(argv[argv.index("-o") + 1]).write_text(text)
            return b'{"type":"turn.completed","usage":{"input_tokens":10,"output_tokens":5}}'
        return write
    good, bad = bench(spawn=Spawner(out('{"answer":"yes"}'))), bench(spawn=Spawner(out('{"reply":"yes"}')))
    assert run_one(good, "One.", "codex_cli", "HUMAN_ROUND", schema=str(form))["status"] == "DONE"
    argv = good.spawn.calls[0][0]
    assert argv[-1] == "-" and argv[argv.index("--sandbox") + 1] == "read-only"
    with bad.db.open() as c:
        bad.router.end_round(c.execute("SELECT round_id FROM rounds").fetchone()[0])
    bad.clock.at += timedelta(minutes=5)
    t = run_one(bad, "Two.", "codex_cli", "HUMAN_ROUND", schema=str(form))
    assert t["status"] == "FAILED" and "lacks answer" in t["note"]


def test_the_started_program_gets_no_keys_and_no_shell(tmp_path):
    import sys
    code = "import os,sys;print([k for k in os.environ if 'KEY' in k or 'SECRET' in k], sys.stdin.read())"
    done = base.spawn([sys.executable, "-c", code], b"%PATH% & echo x", 20, str(tmp_path))
    assert done.stdout.decode().split() == ["[]", "%PATH%", "&", "echo", "x"]
    with pytest.raises(subprocess.TimeoutExpired):
        base.spawn([sys.executable, "-c", "import time;time.sleep(30)"], b"", 0.5, str(tmp_path))


# --- the plans' limits
def test_soft_hard_and_back(cfg):
    from conftest import Clock
    clock = Clock()
    t = throttle.Throttle(cfg, db.Database(cfg["paths"]["database"]), clock, lambda a, b: a)
    most = cfg["windows"]["claude_cli"]["5HR"]["tokens"]
    t.used("claude_cli", int(most * 0.72))
    assert t.look("claude_cli")[0] == throttle.PACING
    clock.at += timedelta(seconds=46)
    assert t.look("claude_cli")[0] == throttle.SOFT
    clock.at += timedelta(hours=1)
    t.used("claude_cli", int(most * 0.15))
    clock.at += timedelta(minutes=5)
    assert t.look("claude_cli")[0] == throttle.HARD and t.look("codex_cli")[0] == throttle.OPEN
    clock.at += timedelta(hours=4)  # the first call is out of the window: 15 percent
    assert t.look("claude_cli")[0] == throttle.OPEN


def test_the_breaker(cfg):
    from conftest import Clock
    clock = Clock()
    t = throttle.Throttle(cfg, db.Database(cfg["paths"]["database"]), clock)
    assert t.refused("codex_cli") - clock.at == timedelta(seconds=60)
    assert t.refused("codex_cli") - clock.at == timedelta(seconds=900)
    assert t.look("codex_cli")[0] == throttle.RESTING
    clock.at += timedelta(seconds=901)
    assert t.look("codex_cli")[0] == throttle.OPEN
    t.used("codex_cli", 1)
    assert t.refused("codex_cli") - clock.at == timedelta(seconds=60)


def test_two_clouds_at_most_and_one_each(bench, quick_gate):
    b = bench()
    rid = b.router.start_round("HUMAN_ROUND")
    for p in ("claude_cli", "codex_cli"):
        t = b.router.claim_task(p, rid) if b.router.enqueue(rid, f"hello {p}", p) else None
        b.router._set(t, "RUNNING", executed_by=p)
    assert {b.router.throttle.look(p)[0] for p in ("claude_cli", "codex_cli", "gemini_cli")} == {throttle.FULL}


# --- rounds
def test_a_program_cannot_start_a_round(tmp_path, capsys):
    (tmp_path / "t.toml").write_text('[[task]]\nprompt = "Say hello."\n')
    assert cli.main(["round", "start", str(tmp_path / "t.toml")]) == 2
    assert "started by you" in capsys.readouterr().err


def test_a_round_ends_at_its_turns_and_the_background_leaves_it_alone(bench, quick_gate):
    from conftest import Spawner
    b = bench(spawn=Spawner(CLAUDE))
    rid = b.router.start_round("HUMAN_ROUND", turns=2)
    one, two = b.router.enqueue(rid, "one", "claude_cli"), b.router.enqueue(rid, "two", "claude_cli")
    assert not b.router.step("background")
    b.router.finish(rid)
    assert (b.router.task(one)["status"], b.router.task(two)["status"]) == ("DONE", "QUEUED") and len(b.spawn.calls) == 1
    with pytest.raises(fsm.Refused):
        b.router.start_round("HUMAN_ROUND")
        b.router.start_round("HUMAN_ROUND")


def test_cut_off_work(bench):
    """In the cloud it may have been sent already, so it isn't sent twice; on this PC it runs again."""
    b = bench()
    rid = b.router.start_round("API_BG")
    for p, end in (("metered_api", "FAILED"), ("local_gpu", "LEASED")):
        tid = b.router.enqueue(rid, f"hello {p}", p)
        b.router._set(b.router.claim_task("gone"), "RUNNING", executed_by=p, lease_until=db.stamp(b.clock() + timedelta(seconds=9)))
        b.clock.at += timedelta(seconds=10)
        b.router.claim_task("next")
        assert b.router.task(tid)["status"] == end


def test_the_log_shows_a_change(bench):
    b = bench()
    run_one(b, "Say hello.", "local_gpu")
    assert b.db.chain_ok()
    with b.db.change() as c:
        c.execute("UPDATE audit_events SET payload_json = '{}' WHERE event_id = 2")
    assert not b.db.chain_ok()


# --- the graphics card
def test_a_game_takes_the_card_and_work_goes_on_two_minutes_after(bench):
    b = bench()
    rid = b.router.start_round("LOCAL_BG")
    tid = b.router.enqueue(rid, "Say hello.")
    b.busy = ("game", "Some Game.exe")
    b.router.step()
    assert b.router.task(tid)["status"] == "QUEUED" and "Some Game.exe" in b.router.task(tid)["note"] and b.unloaded == ["qwen", "gemma"] and not b.qwen.bodies
    b.busy, closed = ("", ""), b.clock.at + timedelta(seconds=15)
    b.clock.at = closed
    while b.router.task(tid)["status"] != "DONE":
        b.router.step() or b.clock.sleep(5)
    assert timedelta(seconds=120) <= b.clock.at - closed <= timedelta(seconds=140)


def test_the_manual_switch(bench):
    b = bench()
    assert b.router.lease.switch("paused")["why"] == "You paused the local models" and b.unloaded == ["qwen", "gemma"]
    assert run_one(b, "Say hello.", "local_gpu")["status"] == "QUEUED" and b.router.lease.for_gemma()
    b.router.lease.switch("auto")
    assert run_one(b, "Say hello again.", "local_gpu")["status"] == "DONE" and not b.router.lease.for_gemma()


def test_a_solver_sends_qwen_away_but_lets_the_small_model_decide(bench):
    b = bench()
    b.busy = ("solver", "A simulation")
    b.router.lease.tick()
    assert b.unloaded == ["qwen"] and not b.router.lease.state()["free"] and b.router.lease.for_gemma() == ""


def test_what_counts_as_a_game(cfg):
    class Screen:
        windows, front, alive = {}, (0, ""), {}
        with_windows = lambda self: self.windows  # noqa: E731
        full_screen = lambda self: self.front  # noqa: E731
        path = lambda self, pid: self.alive.get(pid, "")  # noqa: E731
    s = Screen()
    find = gpu.Finder(cfg, s, card=lambda: [7, 8], solver=lambda: "")
    assert find() == ("", "")
    s.windows = {5: r"C:\Program Files (x86)\Steam\steamapps\common\Some Game\game.exe"}
    assert find() == ("game", "game.exe")
    s.windows, s.front = {}, (7, r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")  # the hall itself
    assert find() == ("", "")
    s.front = (9, r"C:\Tools\slides.exe")  # full screen, but not on the card
    assert find() == ("", "")
    s.front, s.alive = (8, r"D:\Portable\shooter.exe"), {8: r"D:\Portable\shooter.exe"}
    assert find() == ("game", "shooter.exe")
    s.front = (0, "")  # behind another window, but still open
    assert find() == ("game", "shooter.exe")
    s.alive = {}
    assert find() == ("", "")


# --- the local model
def test_thinking_and_a_form_never_go_together(cfg):
    with pytest.raises(ValueError):
        Local(cfg, lease=None).ask([], think=True, schema={})


def test_a_light_check_never_says_verified(cfg):
    from conftest import Qwen
    good = Qwen('{"executive_summary":"All fits.","checks":[{"what":"sum","formula":"40 * 25","reported":1000}],"claims":[{"claim":"It is 1000","confirmed_by":"calculation","check":0,"quote":""},{"claim":"Customers were happy","confirmed_by":"nothing","check":0,"quote":""}],"discrepancies":[],"next_steps":[]}')
    got = lightcheck.look(Local(cfg, lease=None, send=good), "40 shirts at 25 dollars make 1000 dollars.")
    assert got["status"] == "UNVERIFIED" and got["label"] == "Local light check" and "Customers were happy" in got["not_confirmed"] and "PASS" in got["calculations"]


# --- the service
@pytest.fixture
def web(cfg):
    lease = gpu.Lease(cfg, db.Database(cfg["paths"]["database"]), find=lambda: ("", ""))
    lease.unload_qwen = lease.unload_gemma = lambda: None
    s = service.server(service.Service(cfg, lease=lease), "made-up-secret", 0)
    threading.Thread(target=s.serve_forever, daemon=True).start()

    def ask(path, body=None, **headers):
        head = {"X-Merlin-Secret": "made-up-secret", "Content-Type": "application/json", **{k.replace("_", "-"): v for k, v in headers.items()}}
        try:
            with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{s.server_port}{path}", json.dumps(body or {}).encode(), head), timeout=20) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())
    yield ask
    s.shutdown()
    s.server_close()


def test_the_service_answers_only_the_hub(web):
    assert web("/health")[0] == 200
    assert web("/health", X_Merlin_Secret="wrong")[0] == 401
    assert web("/health", Origin="http://127.0.0.1:3000")[0] == web("/health", Host="evil.example")[0] == 403
    assert web("/nothing")[0] == 404 and web("/spend/settle", {"row": 1})[0] == 400


def test_the_service(web, monkeypatch):
    assert web("/dlp", {"text": "Bracket AMS-WG-10442-B.", "destination": "metered_api"})[1]["ok"]
    assert web("/dlp", {"text": "Bracket AMS-WG-10442-B.", "destination": "gemini_free"})[1]["kinds"] == ["cad"]
    assert web("/dlp", {"text": "x", "destination": "local"})[0] == 400  # nobody may ask for a free pass
    code, got = web("/spend/reserve", {"ref": "a", "model": "gemini-helium", "worst": 100_000, "before": 1_000_000})
    assert code == 200 and web("/spend", {"before": 1_000_000})[1]["spent_micros"] == 1_100_000
    assert web("/spend/settle", {"row": got["row"], "model": "gemini-helium", "tokens_in": 1000, "tokens_out": 100})[1]["micros"] == 2250
    assert web("/spend/reserve", {"ref": "a", "model": "gemini-helium", "worst": 5_000_000})[0] == 409
    assert [web("/calls/take", {"day": "2026-12-10", "model": "m", "cap": 3, "at_least": 1})[1]["ok"] for _ in range(3)] == [True, True, False]
    assert web("/calls/on", {"day": "2026-12-10"})[1] == {"m": [3, 0]} and web("/gpu/switch", {"to": "paused"})[1]["manual"] == "paused" and web("/gpu/gemma")[1]["why"]
    monkeypatch.setenv("GEMINI_PAID_API_KEY", "made-up-free-key")
    assert web("/spend/reserve", {"ref": "a", "model": "gemini-helium", "worst": 1})[0] == 409


def test_the_public_rules_hold_no_real_part_numbers():
    rules = tomllib.loads((ROOT / "config" / "dlp_patterns.toml").read_text(encoding="utf-8"))
    assert rules["extend"]["useDefault"] is True and all(r["id"].startswith("merlin-") for r in rules["rules"])


def test_a_port_where_nothing_listens_costs_no_time(cfg, bench):
    """Windows takes two seconds to refuse, and this is asked before each of Gemma's answers."""
    import time
    cfg["local_gpu"]["endpoint"] = "http://127.0.0.1:9/v1"
    lease = gpu.Lease(cfg, bench().db, lambda: ("", ""))
    began = time.monotonic()
    lease.unload_qwen()
    assert time.monotonic() - began < 0.6
