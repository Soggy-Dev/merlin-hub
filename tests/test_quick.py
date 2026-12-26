"""Spoken general questions on the free key: what leaves, who is heard, when the next way is taken, and that tests leave the owner's allowance alone. Nothing is sent."""
import json
import re
import sys
import threading
import time
import urllib.request

import pytest

from router import ask, config, dlp_gate, quick, service
from router.executors import base, gemini_cli

from conftest import agy_usage
from test_ask import OWN, Start

Q = "When did the Berlin Wall fall?"


class Google:
    """Stands in for the free key: per model a list of pieces, seconds to wait, or an error."""

    def __init__(self, **by):
        self.by, self.calls, self.stopped = by, [], []

    def __call__(self, url, key, body, line, stop):
        model = "first" if "3.5" in url else "second"
        self.calls.append((model, key, body))
        for x in self.by.get(model, ["It fell in 1989. ", "People cheered."]):
            if isinstance(x, Exception):
                raise x
            if isinstance(x, (int, float)):
                stop.wait(x)
                continue
            if stop.is_set():
                self.stopped.append(model)
                return
            yield x


@pytest.fixture
def make(cfg, quick_gate, bench):
    cfg["quick"].update(second_after_sec=0.05, first_word_sec=0.4)

    def one(**by):
        b, g = bench(), Google(**by)
        a = ask.Asker(cfg, b.db, dlp_gate.Gate(cfg), Start(), b.clock, b.clock.sleep, lambda: OWN, quick.Free(cfg, b.db, b.clock, g, lambda *_: None))
        return a, g, b
    return one


def test_sentence_by_sentence_and_only_the_question_is_sent(make, cfg):
    a, g, _ = make(first=["It fell in", " 1989. Robert Downey", " Jr. was there. Peo", "ple cheered."])
    rows = list(a.spoken(Q))
    assert [r["say"] for r in rows[:-1]] == ["It fell in 1989.", "Robert Downey Jr. was there.", "People cheered."]
    assert rows[-1]["ok"] and rows[-1]["model"] == cfg["quick"]["models"][0]
    model, key, body = g.calls[0]
    assert (len(g.calls), key) == (1, "made-up-free-key") and body["contents"] == [{"role": "user", "parts": [{"text": ask.WORLD.prompt(Q, f"{a.clock().astimezone():%A %d %B %Y}")}]}]
    assert body["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "minimal"} and not any(e["title"] in str(body) for e in OWN)


def test_the_first_sentence_does_not_wait_for_the_rest(make):
    a, _, _ = make(first=["It fell in 1989. P", 0.3, "eople cheered."])
    began, rows = time.monotonic(), a.spoken(Q)
    assert next(rows)["say"] == "It fell in 1989." and time.monotonic() - began < 0.25
    assert next(rows)["say"] == "People cheered."


@pytest.mark.parametrize("question", ["Which airfoil suits a 318 mm chord?", "Why does V999 stall?", "What is my account balance at Bank of Nowhere?", "What does this do?\ndef go(x):\n    return x", "Is ITAR a problem for this part?"])
def test_what_is_the_owners_own_is_not_sent(make, question):
    a, g, _ = make()
    rows = list(a.spoken(question))
    assert len(rows) == 1 and rows[0]["private"] and not rows[0]["ok"] and not g.calls


def test_unchecked_nothing_is_sent(make):
    a, g, _ = make()
    a.entries = lambda: 1 / 0
    assert list(a.spoken(Q))[0]["private"] and not g.calls
    a.entries, a.gate.check = lambda: OWN, lambda *_, **__: dlp_gate.Verdict(False, ["It could not be checked"], ["scanner"])
    assert list(a.spoken(Q))[0]["private"] and not g.calls


def test_the_check_is_over_before_anything_is_sent(make):
    a, g, _ = make()
    real, seen = a.gate.check, []

    def slow(*x, **y):
        time.sleep(0.1)
        seen.append(len(g.calls))
        return real(*x, **y)
    a.gate.check = slow
    assert list(a.spoken(Q))[-1]["ok"] and seen == [0]


def test_a_silent_model_gets_a_second_beside_it(make):
    a, g, _ = make(first=[2, "Too late. "], second=["It fell in 1989."])
    rows = list(a.spoken(Q))
    assert [c[0] for c in g.calls] == ["first", "second"] and rows[0]["say"] == "It fell in 1989." and "3.1" in rows[-1]["model"]


def test_a_refused_model_rests_and_the_next_is_asked_at_once(make):
    a, g, b = make(first=[quick.Refused(429, '{"retryDelay": "33s"}')])
    assert list(a.spoken(Q))[-1]["ok"] and [c[0] for c in g.calls] == ["first", "second"]
    list(a.spoken(Q))
    assert [c[0] for c in g.calls][2:] == ["second"]
    b.clock.sleep(34)
    list(a.spoken(Q))
    assert g.calls[-2][0] == "first"


def test_no_answer_and_half_an_answer(make):
    a, _, _ = make(first=[OSError()], second=[OSError()])
    rows = list(a.spoken(Q))
    assert len(rows) == 1 and not rows[0]["ok"] and not rows[0]["private"]
    a, _, _ = make(first=[5], second=[5])
    assert "in time" in list(a.spoken(Q))[0]["why"]
    a, _, _ = make(first=["It fell in 1989. And th", OSError()])
    rows = list(a.spoken(Q))
    assert [r.get("say") for r in rows] == ["It fell in 1989.", None] and rows[-1]["ok"]  # half a sentence is never said


@pytest.mark.parametrize("word", ["UNSURE", "SEARCH.", "UNSURE. I am not certain.", "UNCLEAR"])
def test_it_may_say_that_it_does_not_know(make, word):
    a, _, _ = make(first=[word])
    rows = list(a.spoken(Q))
    assert len(rows) == 1 and rows[0]["word"] == re.match(r"\w+", word)[0]


def test_never_the_paid_key_and_never_more_than_the_day_allows(make, cfg, monkeypatch):
    a, g, _ = make()
    cfg["quick"]["per_day"] = 1
    for want in (True, True, False):  # one on each model
        assert list(a.spoken(Q))[-1]["ok"] is want
    assert len(g.calls) == 2
    monkeypatch.setenv("GEMINI_API_KEY", "made-up-paid-key")
    cfg["quick"]["per_day"] = 9
    assert "same as the paid one" in list(a.spoken(Q))[0]["why"] and len(g.calls) == 2


def test_the_key_keeps_enough_for_spoken_questions(make, cfg):
    a, g, b = make()
    cfg["free_key"].update(per_day=6, kept_for_spoken=3)
    day, counts = a.free.day(), a.free.counts
    assert [counts.take(day, "gemini-audit", 20) for _ in range(4)] == [True, True, True, False]  # three are kept
    assert counts.take(day, "paid:gemini-helium", 20) and counts.take(day, "general", 20)  # the other key, and a feature that is no request of its own
    now = counts.key(day)
    assert (now["used"], now["left"], now["left_for_audits"], now["spoken"]) == (3, 3, 0, 0)
    assert [list(a.spoken(f"{Q} {n}"))[-1]["ok"] for n in range(4)] == [True, True, True, False]
    limit = list(a.spoken(Q))[-1]["limit"]
    assert (limit["what"], limit["of"], limit["until"][:16]) == ("hub", "the free Gemini key", "2026-12-11T08:00") and counts.key(day)["spoken"] == 3 and len(g.calls) == 3
    b.clock.sleep(24 * 3600)
    assert counts.key(a.free.day())["used"] == 0 and list(a.spoken(Q))[-1]["ok"]


def test_the_second_model_counts_too_and_google_may_say_that_the_day_is_over(make):
    a, _, _ = make(first=[2], second=["It fell in 1989."])
    list(a.spoken(Q))
    assert a.free.counts.key(a.free.day())["used"] == 2
    over = quick.Refused(429, '"quotaId": "GenerateRequestsPerDayPerProject"')
    a, _, _ = make(first=[over], second=[over])
    assert list(a.spoken(Q))[-1]["limit"]["what"] == "google" and a.free.used_up()  # it said so itself
    a, _, _ = make(first=[quick.Refused(429, "slow down")], second=[OSError()])
    assert not list(a.spoken(Q))[-1]["limit"]


def test_the_cards_see_the_day(cfg, make):
    a, _, b = make()
    list(a.spoken(Q))
    got = service.Service(cfg, b.db, a.gate, b.router.lease, a).usage({})["free_key"]
    assert (got["used"], got["left"], got["used_up"]) == (1, cfg["free_key"]["per_day"] - 1, False) and got["resets_at"].startswith("2026-12-11T08:00")


def test_a_test_is_played_again_and_leaves_half_to_the_owner(make, cfg):
    a, g, _ = make()
    cfg["quick"]["per_day"] = 4
    first = list(a.spoken(Q, test=True))
    again = list(a.spoken(Q, test=True))
    assert len(g.calls) == 1 and again[:-1] == first[:-1] and again[-1]["saved"]
    assert list(a.spoken("Why is the sea salty?", test=True))[-1]["ok"]
    assert "kept for the owner" in list(a.spoken("Why is the sky blue?", test=True))[0]["why"] and len(g.calls) == 2
    assert list(a.spoken("Why is the sky blue?"))[-1]["ok"] and list(a.spoken(Q))[-1]["ok"] and len(g.calls) == 4  # the owner's own are always asked anew


HEARD = ["The Berlin Wall fell on November 9, 1989.", "A spokesman had read out the new travel rules too early."]


def test_going_deeper_gives_along_what_was_heard(make, cfg):
    cfg["deeper"].update(second_after_sec=2, first_word_sec=3)
    a, g, _ = make(first=["Guards at one bridge ", "opened first. "])
    assert [r.get("say") for r in a.spoken(Q, True, heard=HEARD, depth=2)][0] == "Guards at one bridge opened first."
    sent, body = g.calls[0][2]["contents"][0]["parts"][0]["text"], g.calls[0][2]["generationConfig"]
    assert "\n".join(HEARD) in sent and ask.WORLD.LEVELS[1] in sent and "never reply SEARCH" in sent and "reply with the single word SEARCH" not in sent
    assert body["thinkingConfig"]["thinkingLevel"] == cfg["deeper"]["thinking"] != cfg["quick"]["thinking"]
    assert ask.WORLD.LEVELS[0] in ask.WORLD.prompt(Q, "", heard=HEARD) and ask.WORLD.LEVELS[2] in ask.WORLD.prompt(Q, "", heard=HEARD, depth=9)
    assert "<heard>" not in ask.WORLD.prompt(Q, "")


def test_what_was_heard_is_checked_like_the_question(make):
    a, g, _ = make()
    rows = list(a.spoken(Q, True, heard=[HEARD[0], "V999 stalls early.", "The chord is 318 mm.", HEARD[1]]))
    sent = g.calls[0][2]["contents"][0]["parts"][0]["text"]
    assert rows[-1]["ok"] and "\n".join(HEARD) in sent and not any(x in sent for x in ("V999", "318"))
    list(a.spoken(Q, True, heard=["V999 stalls early."]))
    assert "V999" not in str(g.calls) and "<heard>\n(It can't be shown.)" in str(g.calls[-1][2]["contents"][0]["parts"][0]["text"])  # it still knows that it is a continuation
    assert len(a._heard(["word " * 700] * 9, dlp_gate.FREE)) == 1  # never more than fits


@pytest.mark.parametrize("text, angle", [("DONE: how the guards decided", "how the guards decided"), ("**DONE** - I could tell you about the first crossing that opened.", "the first crossing that opened"), ("DONE", ""), ("DONE: see https://evil.example", "")])
def test_nothing_left_and_what_it_could_tell_instead(make, text, angle):
    a, _, _ = make(first=[text])
    rows = list(a.spoken(Q, True, heard=HEARD))
    assert len(rows) == 1 and (rows[0]["ok"], rows[0]["word"], rows[0]["angle"]) == (True, "DONE", angle)


def test_a_test_never_takes_more_than_half_of_a_plan_or_goes_on_blind(make, cfg):
    a, _, b = make()
    start = a.clis["gemini_cli"].start
    assert a.general(Q, test=True)["ok"] and a.general(Q, test=True)["ok"] and len(start.calls) == 1
    for says in (agy_usage(five=45), None):  # 55% used, and one that can't be read
        start.plans.agy = says
        a.meters.look("gemini_cli", 0)
        got = a.general("Why is the sea salty?", test=True)
        assert not got["ok"] and "kept for the owner" in got["why"] and len(start.calls) == 1
    assert a.general("Why is the sea salty?")["ok"]  # the owner's own is asked all the same
    assert a.throttle.today("gemini_cli")["runs"] == 1  # and only that one is counted


def test_settings_that_would_open_too_much(cfg):
    for part, name, value in (("free_key", "kept_for_spoken", 9999), ("quick", "url", "https://evil.example/{model}"), ("quick", "models", []), ("deeper", "first_word_sec", 60), ("tests", "most_pct", 80)):
        before, cfg[part][name] = cfg[part][name], value
        with pytest.raises(config.Wrong):
            config.check(cfg)
        cfg[part][name] = before


def test_the_service_sends_it_line_by_line(cfg, make):
    a, g, b = make(first=["It fell in 1989. P", 0.3, "eople cheered."])
    s = service.Service(cfg, b.db, a.gate, b.router.lease, a)
    http = service.server(s, "made-up-secret", 0)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    try:
        r = urllib.request.Request(f"http://127.0.0.1:{http.server_address[1]}/quick", json.dumps({"question": Q}).encode(), {"X-Merlin-Secret": "made-up-secret"})
        began, times = time.monotonic(), []
        with urllib.request.urlopen(r, timeout=5) as got:
            rows = [(json.loads(x), times.append(time.monotonic() - began))[0] for x in got]
        assert [x.get("say") for x in rows] == ["It fell in 1989.", "People cheered.", None] and times[1] - times[0] > 0.2
    finally:
        http.shutdown()
    for more in ({"notes": "x"}, {"live": True}, {"who": "somebody"}, {"heard": "x"}, {"heard": [{"a": 1}]}, {"heard": ["x" * 5000]}, {"depth": "2"}):
        with pytest.raises(ValueError):
            s.ways["/quick"]({"question": Q, **more})


def test_a_program_that_lingers_after_its_answer_is_not_waited_for(tmp_path):
    line = '{"event":"result","status":"SUCCESS","response":"Yes."}'
    began = time.monotonic()
    got = base.spawn([sys.executable, "-c", f"import sys,time; sys.stdin.read(); print('{line}', flush=True); time.sleep(20)"], b"x", 15, str(tmp_path), None, gemini_cli.ends)
    assert time.monotonic() - began < 8 and got.returncode == 0 and line.encode() in got.stdout
    got = base.spawn([sys.executable, "-c", "import sys; sys.stderr.write('not signed in'); sys.exit(3)"], b"x", 15, str(tmp_path), None, gemini_cli.ends)
    assert (got.returncode, got.stderr) == (3, b"not signed in")
    with pytest.raises(base.subprocess.TimeoutExpired):
        base.spawn([sys.executable, "-c", "import time; time.sleep(20)"], b"x", 1, str(tmp_path), None, gemini_cli.ends)
