"""How full Gemini's and Grok's plans are, from their own programs: what is read, what stops a question, what is said then, and how little Grok is asked. Nothing is started."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from conftest import agy_usage, grok_usage
from router import ask, db, meter, service, throttle
from test_ask import AGY, DAY, GROK, LIVE, SEARCHED, make, sent, word  # noqa: F401

NOW = datetime(2026, 12, 10, 18, 0, tzinfo=timezone.utc)
RACE = "Who won the race on Sunday?"
grok_runs = lambda start: [c for c in start.calls if "--max-turns" in c[0]]  # noqa: E731


def test_what_agy_says():
    five, week = meter.google(agy_usage(five=62.5, week=98).decode(), NOW)
    assert (five.kind, five.used, five.left, five.resets) == ("5HR", 37.5, 62.5, datetime(2026, 12, 10, 21, tzinfo=timezone.utc)) and (week.kind, week.used) == ("WEEKLY", 2.0)
    assert meter.google(agy_usage(five=None).decode(), NOW)[0].used == 100  # a nought is left out of the list, but not out of the text
    for wrong in ("", "{}", "not signed in", agy_usage(week=140).decode(), agy_usage().decode().replace('"5h"', '"new"')):
        with pytest.raises(Exception):
            meter.google(wrong, NOW)


def test_what_grok_says():
    (w,) = meter.grok(grok_usage(52, "December 14, 19:57").decode(), NOW)
    here = w.resets.astimezone()
    assert (w.used, w.guess, here.year, here.month, here.day, here.hour, here.minute) == (52, False, 2026, 12, 14, 19, 57)
    (w,) = meter.grok(grok_usage(3, "January 2, 08:00").decode(), datetime(2026, 12, 29, tzinfo=timezone.utc))
    assert w.resets.astimezone().year == 2027
    assert meter.grok(b"Plan: Free\nWeekly limit: 7%\n".decode(), NOW)[0].resets is None
    with pytest.raises(Exception):
        meter.grok("Plan: Free\n", NOW)


def test_the_hubs_own_count_of_gemini_stops_nothing(make):
    a, start, b = make()
    a.throttle.used("gemini_cli", 50_000_000)
    b.clock.at += timedelta(minutes=5)
    assert a.ask("gemini_cli", "", DAY, "audit")["ok"] and a.general("Why is the sky blue?")["ok"]
    row = {r["window_type"]: r for r in a.throttle.overview() if r["provider"] == "gemini_cli"}
    assert set(row) == {"5HR", "WEEKLY"} and row["WEEKLY"]["est_pct"] == 2.0 and not row["5HR"]["halted"]


@pytest.mark.parametrize("five,week,ok", [(21, 98, True), (19, 98, False), (100, 19, False), (0, 98, False), (100, 20, True)])
def test_gemini_stops_only_when_google_says_that_little_is_left(make, five, week, ok):
    a, start, _ = make()
    start.plans.agy = agy_usage(five, week)
    got = a.ask("gemini_cli", "", DAY, "opinion")
    assert got["ok"] is ok and len(start.calls) == int(ok)


def test_which_limit_it_is_and_until_when(make):
    a, start, b = make()
    start.plans.agy = agy_usage(five=0)
    got = a.general("Why is the sky blue?")
    assert got["limits"][0]["what"] == "google" and got["limits"][0]["until"].startswith("2026-12-10T21:00") and got["why"].startswith("Google's limit is reached. It starts again at ")
    start.plans.agy = agy_usage(week=12)
    a.meters.look("gemini_cli", 0)
    got = a.general("Why is the sky blue?")
    assert got["limits"][0]["what"] == "hub" and got["limits"][0]["until"].startswith("2026-12-14T22:03") and "The hub's safety limit is reached: 12% of your Google plan's week is left" in got["why"]
    assert not a.state()["gemini_cli"]["ready"] and "safety limit" in a.state()["gemini_cli"]["why"]


def test_after_the_reset_it_goes_on_at_once(make):
    a, start, b = make()
    start.plans.agy = agy_usage(five=0)
    assert not a.ask("gemini_cli", "", DAY, "opinion")["ok"]
    b.clock.at = datetime(2026, 12, 10, 21, 1, tzinfo=timezone.utc)
    start.plans.agy = agy_usage(resets=("2026-12-11T02:00:00Z", "2026-12-14T22:03:22Z"))
    assert a.ask("gemini_cli", "", DAY, "opinion")["ok"]


def test_unknown_is_said_and_gemini_is_asked_all_the_same(make, cfg):
    a, start, b = make()
    start.plans.agy = None
    assert a.ask("gemini_cli", "", DAY, "opinion")["ok"] and a.general("Why is the sky blue?")["ok"]
    s = service.Service(cfg, b.db, a.gate, b.router.lease, a)
    a.meters.look("gemini_cli", 0)
    assert s.usage({"plans": True})["google_plan"] == {"state": "unknown", "read_at": "", "stopped": "", "windows": []}


def test_a_refusal_with_room_left_isnt_called_a_limit(make):
    a, start, b = make(out=b"", code=1, err=b"429 usage limit reached")
    got = a.general("Why is the sky blue?")
    assert got["limits"][0]["what"] == "busy" and "98% of your plan is left" in got["why"]
    b.clock.at += timedelta(hours=1)
    start.plans.agy = agy_usage(five=0)
    a.meters.look("gemini_cli", 0)
    assert a.general("Why is the sky blue?")["limits"][0]["what"] == "google"


def test_an_old_reading_with_much_left_doesnt_hold_a_question_up(make):
    a, start, b = make()
    a.meters.look("gemini_cli")
    b.clock.at += timedelta(hours=1)
    asked = []
    a.meters.fetch = lambda name: asked.append(name)
    a.meters.before("gemini_cli", 5)
    assert asked == ["gemini_cli"]  # it is read again meanwhile, and nobody waited for the answer


def test_nothing_of_the_account_is_kept_or_printed(make, capsys):
    a, start, b = make()
    start.plans.agy = agy_usage(email="very.private@example.com")
    r = a.meters.look("gemini_cli")
    start.plans.agy = b"very.private@example.com is signed out"
    assert a.meters.look("gemini_cli", 0) is None
    out = capsys.readouterr().out
    assert "can't be read" in out and "very.private" not in out + repr(r) + repr(a.meters.read)


# --- Grok
def test_gemini_first_and_grok_only_when_it_cant(make):
    a, start, _ = make(out=LIVE)
    assert a.general(RACE, live=True)["said"] and not grok_runs(start)
    a, start, _ = make(out=SEARCHED + word(b"UNSURE"))
    got = a.general(RACE, live=True)
    assert len(grok_runs(start)) == 1 and got["word"] == "UNSURE"
    a, start, _ = make(out=GROK)
    start.plans.agy = agy_usage(five=0)
    got = a.general("Who won the race on Saturday?", live=True)
    assert got["ok"] and got["model"] == "grok-4.7" and got["limits"][0]["what"] == "google" and len(start.calls) == 1  # it is said why Grok was asked
    a, start, _ = make(out=GROK)
    start.plans.agy = agy_usage(five=0)
    assert not a.general("Why is the sky blue?")["ok"] and not start.calls  # nothing recent, so his week isn't used for it


def test_grok_gets_the_question_and_little_else(make, cfg):
    a, start, _ = make(out=GROK)
    a.general(RACE, live=True)
    argv, said, _, folder, _ = grok_runs(start)[0]
    assert RACE in said and len(said) < 700 and int(argv[argv.index("--max-turns") + 1]) == cfg["executors"]["grok_cli"]["max_steps"] == 4
    a, start, _ = make(out=GROK)
    a.research("best motors for a 25 kg VTOL")
    assert len(start.calls[0][1]) < 700


@pytest.mark.parametrize("used,what", [(69, ""), (70, "hub"), (100, "grok")])
def test_grok_is_skipped_when_his_free_week_is_nearly_full(make, used, what):
    a, start, _ = make(out=AGY)  # Gemini answers from memory, so that counts for nothing
    start.plans.grok = grok_usage(used)
    got = a.general(RACE, live=True)
    assert len(grok_runs(start)) == int(not what) and [x["what"] for x in got["limits"]] == ([what] if what else [])
    if what:
        assert ("70% of Grok's free week is used" if what == "hub" else "Grok's free limit is reached") in got["limits"][0]["why"] and got["limits"][0]["until"].startswith("2026-12-1")


def test_when_his_week_cant_be_read_there_is_an_estimate_and_it_says_so(make, cfg):
    a, start, b = make(out=GROK)
    start.plans.grok = None
    s = service.Service(cfg, b.db, a.gate, b.router.lease, a)
    a.throttle.spent("grok_cli", 50_000)
    a.meters.look("grok_cli", 0)
    g = s.usage({"plans": True})["grok"]
    assert g["state"] == "estimate" and g["windows"] == [{"kind": "WEEKLY", "used": 25.0, "left": 75.0, "resets_at": ""}] and not g["stopped"]
    a.throttle.spent("grok_cli", 100_000)
    got = a.general(RACE, live=True)
    assert not grok_runs(start) and got["limits"][0]["guess"] and "by an estimate" in got["limits"][0]["why"]


def test_the_cards_get_what_is_used_left_and_the_date(make, cfg):
    a, start, b = make()
    s = service.Service(cfg, b.db, a.gate, b.router.lease, a)
    [a.meters.look(n) for n in meter.KINDS]
    u = s.usage({"plans": True})
    assert u["grok"]["state"] == "known" and u["grok"]["windows"][0] == {"kind": "WEEKLY", "used": 20.0, "left": 80.0, "resets_at": db.stamp(a.meters.last("grok_cli").windows[0].resets)}
    assert [(w["kind"], w["left"]) for w in u["google_plan"]["windows"]] == [("5HR", 100.0), ("WEEKLY", 98.0)] and "google_plan" not in s.usage({})


def test_an_answer_from_before_is_used_again_also_after_a_restart(make, cfg):
    a, start, b = make(out=GROK)
    a.research("best motors for a 25 kg VTOL")
    a.general("Who won the race?", live=True)
    n = len(grok_runs(start))
    a = ask.Asker(cfg, b.db, a.gate, start, b.clock, b.clock.sleep, a.entries, a.free)  # the router was started again
    assert "among your entries" in a.research("Best motors for a 25 kg VTOL?")["why"]
    b.clock.sleep(3600)
    assert a.general("who won the race", live=True)["ok"] and len(grok_runs(start)) == n
    b.clock.sleep(6 * 3600)
    assert a.general("Who won the race?", live=True)["ok"] and len(grok_runs(start)) == n + 1
    with b.db.open() as c:  # the question itself isn't written down
        assert "race" not in str([r["asked"] for r in c.execute("SELECT asked FROM grok_answers")])


def test_who_asks_for_the_latest_gets_it_anew(make):
    a, start, b = make(out=GROK)
    for wait, runs in ((0, 1), (60, 1), (120, 2)):
        b.clock.sleep(wait)
        a.research("What is the latest on the demo race?")
        assert len(grok_runs(start)) == runs


def test_grok_is_never_used_for_a_test_or_in_the_background(make):
    a, start, _ = make(out=AGY)
    assert not a.general(RACE, live=True, test=True)["ok"] and not grok_runs(start)
    assert "never used for tests" in a.kept("grok_cli") and not a.ask("grok_cli", "", DAY, "opinion", test=True)["ok"] and not a.ask("grok_cli", "", DAY, "audit")["ok"] and not grok_runs(start)


def test_asked_by_name_with_a_full_week_gemini_looks_it_up(make):
    a, start, _ = make(out=LIVE)
    start.plans.grok = grok_usage(100)
    got = a.research("best motors for a 25 kg VTOL")
    assert got["ok"] and got["by"] == "gemini_cli" and got["note"].startswith("Grok's free limit is reached. It starts again") and not grok_runs(start) and got["links"][0]["seen"] is None
    start.plans.agy = agy_usage(five=0)
    a.meters.look("gemini_cli", 0)
    got = a.research("best motors for a 26 kg VTOL")
    assert not got["ok"] and "Grok's free limit is reached" in got["why"] and "Google's limit is reached" in got["why"]
    n = len(start.calls)
    assert not a.research("Best motors for a VTOL of 13.37 kg?")["ok"] and len(start.calls) == n  # what is the owner's own goes to neither


def test_a_program_never_starts_inside_the_hubs_own_folder(make, monkeypatch):
    from router import config
    from router.executors import base
    a, start, _ = make()
    here = config.ROOT / "data"

    class Inside:
        def __init__(self, **_): pass
        def __enter__(self): return str(here)
        def __exit__(self, *_): pass
    monkeypatch.setattr(base.tempfile, "TemporaryDirectory", Inside)
    assert not a.clis["grok_cli"].run("hello").ok and not start.calls
