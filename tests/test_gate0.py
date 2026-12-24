"""Gate 0, from Section 6.6 of the brief. Betterleaks is the real one here; the CLIs, the paid key and the local model are stand-ins.
The last test is separate: it uses the real llama-server, with `pytest -m integration`."""
import json
import threading

import pytest

from router import config, fsm, gpu, lightcheck
from router.db import Database

CLOUD = ("CLOUD_CALL",)


def test_gate0_lease_race(bench):
    """Two threads want the one task there is. One gets it, the other gets nothing, and SQLite never complains."""
    b = bench()
    for turn in range(25):
        tid = b.router.enqueue(b.router.start_round("LOCAL_BG"), f"task {turn}")
        start, got, wrong = threading.Barrier(2), [], []

        def claim(name):
            try:
                start.wait()
                got.append(b.router.claim_task(name))
            except Exception as exc:
                wrong.append(exc)
        threads = [threading.Thread(target=claim, args=(n,)) for n in ("one", "two")]
        [t.start() for t in threads]
        [t.join() for t in threads]
        assert not wrong
        won = [g for g in got if g]
        assert len(got) == 2 and len(won) == 1 and won[0]["task_id"] == tid
        row = b.router.task(tid)
        assert (row["status"], row["owner_worker"], row["etag_version"]) == ("LEASED", won[0]["owner_worker"], 2)
    assert b.db.chain_ok()


def test_gate0_dlp_fail_closed(bench, cfg):
    """A key, a part number and a broken scanner: each stops the task before anything is started."""
    key = "AKIA" + "Z7QWERTYPLKJ" + "2345"  # made up, and in pieces so that this file itself is clean
    b = bench()
    rid = b.router.start_round("HUMAN_ROUND")
    one = b.router.enqueue(rid, f"Why does this fail? aws_access_key_id = {key}", "claude_cli")
    two = b.router.enqueue(rid, "Write a note for the bracket AMS-WG-10442-B.", "codex_cli")
    b.router.finish(rid)
    cfg["dlp"]["scanner_bin"] = "C:/nowhere/betterleaks.exe"
    broken = bench()
    rid = broken.router.start_round("HUMAN_ROUND")
    three = broken.router.enqueue(rid, "Say hello.", "claude_cli")
    broken.router.finish(rid)
    for x, tid in ((b, one), (b, two), (broken, three)):
        assert x.router.task(tid)["status"] == "BLOCKED_DLP", tid
        assert len(x.spawn.calls) == 0 and not x.api.calls and not x.qwen.bodies
    assert not b.events(*CLOUD)
    assert key not in json.dumps(b.events()) and "10442" not in json.dumps(b.events())


def test_gate0_human_round_vs_bg_guard(bench, cfg):
    """A CLI whose terms weren't read, and a CLI asked for in the background: neither is started, both go to the capped API, and at the cap to the local model."""
    cfg["executors"]["grok_cli"]["tos_class"] = "GRAY"  # the owner approved Grok; the rule is for the next one that comes
    def go(b, kind="generate"):
        human, back = b.router.start_round("HUMAN_ROUND"), b.router.start_round("API_BG")
        gray, bg = b.router.enqueue(human, "Say hello.", "grok_cli", kind), b.router.enqueue(back, "Say hello.", "claude_cli", kind)
        assert b.router.step("me", human) and b.router.step("bg")
        return [b.router.task(t) for t in (gray, bg)]
    b = bench()
    assert [(t["status"], t["executed_by"]) for t in go(b)] == [("DONE", "metered_api")] * 2
    assert len(b.spawn.calls) == 0 and len(b.api.calls) == 2 and len(b.events("REROUTED")) == 2
    cfg["paths"]["database"] += ".2"
    full = bench()
    full.spend(4.80)
    assert [(t["status"], t["executed_by"]) for t in go(full, "audit")] == [("DONE", "local_gpu")] * 2
    assert len(full.spawn.calls) == 0 and not full.api.calls


def test_gate0_idle_soak(bench):
    """Thirty minutes with nothing to do, on a clock that runs fast: it looks less and less often and asks nobody anything."""
    b = bench()
    start = b.clock()
    b.router.start_round("API_BG")
    b.router.daemon(go_on=lambda: (b.clock() - start).total_seconds() < 1800)
    assert b.clock.waits[:4] == [5, 15, 60, 300] and set(b.clock.waits[3:]) == {300}
    assert not b.events(*CLOUD, "LOCAL_CALL") and not b.spawn.calls and not b.api.calls and not b.qwen.bodies


def test_gate0_hard_cap_free_fallback(bench):
    """The month's money is at 96 percent: an audit goes to Qwen for nothing, other work waits, and engineering work waits too."""
    b = bench()
    b.spend(0.96 * b.cfg["api_cap"]["monthly_hard_cap_usd"])
    rid = b.router.start_round("API_BG")
    audit, text, engineering = b.router.enqueue(rid, "The shop sold 0.82 tonnes in 0.05 years, which is a ratio of 18.2.", "metered_api", "audit"), b.router.enqueue(rid, "Write a welcome text.", "metered_api"), b.router.enqueue(rid, "Check the wing spar.", "metered_api", "audit", engineering=True)
    while b.router.step():
        pass
    done = b.router.task(audit)
    assert (done["status"], done["executed_by"], done["cost_usd"], done["label"]) == ("DONE", "local_gpu", 0.0, "Local light check")
    said = json.loads(open(done["output_path"], encoding="utf-8").read())["output"]
    assert "16.4, not 18.2" in said and "Not confirmed" in said and "VERIFIED" not in said.upper().replace("UNVERIFIED", "")
    assert not [x for x in b.qwen.bodies if x["chat_template_kwargs"]["enable_thinking"] and "response_format" in x]
    assert b.router.task(text)["status"] == b.router.task(engineering)["status"] == "WAITING_QUOTA"
    assert not b.api.calls and not b.spawn.calls


@pytest.mark.integration
def test_integration_local_light_check(tmp_path):
    """The real llama-server and the real Qwen: an audit at the cap, with one sum that is wrong. Skipped while a game or solver has the graphics card."""
    cfg = config.load()
    cfg["paths"] = {"database": str(tmp_path / "merlin.db"), "artifacts": str(tmp_path / "handoffs")}
    cfg["local_gpu"]["approved_for"] = ["audit"]
    cfg["api_cap"]["monthly_hard_cap_usd"] = 0.0  # nothing can be spent
    router = fsm.Router(cfg, Database(cfg["paths"]["database"]))
    state = router.lease.tick()
    if not state["free"]:
        pytest.skip(state["why"])
    try:
        config.program(cfg["local_gpu"]["server_bin"])
    except FileNotFoundError as exc:
        pytest.skip(str(exc))
    tid = router.enqueue(router.start_round("API_BG"), "A shop sold 40 shirts at 25 dollars each. The report says the revenue was 1200 dollars.", "metered_api", "audit")
    assert router.step()
    t = router.task(tid)
    assert (t["status"], t["executed_by"], t["cost_usd"], t["label"]) == ("DONE", "local_gpu", 0.0, lightcheck.LABEL), t["note"]
    said = json.loads(open(t["output_path"], encoding="utf-8").read())["output"]
    assert "1000" in said.replace(",", "")
    assert isinstance(router.lease, gpu.Lease) and router.db.chain_ok()
