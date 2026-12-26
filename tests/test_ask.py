"""One question to one of the owner's plans: who may see what, what is said when it can't, and that no key and no tool goes along. No CLI is started."""
import json
import random
import string
import subprocess
from datetime import timedelta

import pytest

from conftest import Plans, agy_usage, grok_usage
from router import ask, config, db, dlp_gate, own_design, quick, service, throttle

SCAN = dlp_gate.Gate.scan
DAY = "The shop sold 20 hoodies at 6 dollars, so sales were 120 dollars."
WING = "The wing spar bends 4 mm at the tip."
AGY = b'{"event":"init","model":"gemini-helium-high"}\n{"event":"result","status":"SUCCESS","response":"Looks right.","num_turns":1,"usage":{"input_tokens":900,"output_tokens":40}}\n'
SAYS = "A motor costs 300 dollars. https://shop.example/u8\n- Somebody says it is sold out. https://x.com/a/status/1\n- Made up. https://nowhere.example/z"
GROK = "\n".join(json.dumps(r) for r in (
    {"type": "system", "subtype": "init", "model": "grok-4.7", "tools": ["web_search"]},
    {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "content": json.dumps({"type": "WebSearch", "content": "Links:\n1. [U8](https://shop.example/u8)\n2. [post](https://x.com/a/status/1)"})}]}},
    {"type": "result", "is_error": False, "result": SAYS, "stop_reason": "end_turn", "num_turns": 3, "usage": {"input_tokens": 700, "output_tokens": 30}, "modelUsage": {"grok-4.7": {}}})).encode()
OWN = [{"id": "d1", "source_agent": "CLAUDE_CODE", "domain": "ENGINEERING", "audit_route": "drone", "title": "Falcon wing R9 mesh study", "short_title": "Wing mesh", "summary": "V999 carries 13.37 kg on a 2.4 m span, and the neutral point sits 654 mm behind the nose of the boat.", "metrics": [{"label": "Mass", "value": 13.37, "unit": "kg"}, {"label": "Chord", "value": 318, "unit": "mm"}, {"label": "Mach", "value": 0.1}]},
       {"id": "c1", "source_agent": "CLAUDE", "domain": "SOFTWARE", "audit_route": "", "title": "Hub page", "summary": "The page reads the list again when a letter comes in.", "metrics": []},
       {"id": "s1", "source_agent": "USER", "domain": "BUSINESS", "audit_route": "", "title": "Hoodie orders", "summary": "Which hoodie colours sell best to students in winter is still open.", "metrics": []},
       {"id": "g1", "source_agent": "GROK", "domain": "RESEARCH", "audit_route": "drone", "title": "What drone news from the past week matters?", "summary": "Question: What drone news from the past week matters?", "metrics": []}]
CLAUDE = b'{"type":"system","model":"claude-x"}\n{"type":"result","result":"Looks right.","num_turns":1,"usage":{"input_tokens":5,"output_tokens":7}}\n'


def nobody(*_):
    raise AssertionError("the free key must not be asked here")
    yield


class Start:
    def __init__(self, out=AGY, code=0, err=b"", signed_in=True):
        self.calls, self.out, self.code, self.err, self.signed_in, self.plans = [], out, code, err, signed_in, Plans()

    def __call__(self, argv, stdin, timeout, cwd, extra=None):
        if "--status" in argv:
            return subprocess.CompletedProcess(argv, 0 if self.signed_in else 1, b"", b"")
        if "usage" in argv:
            return self.plans(argv)
        self.calls.append((argv, stdin.decode(), timeout, cwd, extra))
        return subprocess.CompletedProcess(argv, self.code, self.out, self.err)


@pytest.fixture
def make(cfg, quick_gate, bench):
    def one(**more):
        b, start = bench(), Start(**more)
        return ask.Asker(cfg, b.db, dlp_gate.Gate(cfg), start, b.clock, b.clock.sleep, lambda: OWN, quick.Free(cfg, b.db, b.clock, nobody, lambda *_: None)), start, b
    return one


def test_an_everyday_audit_through_agy(make):
    a, start, b = make()
    got = a.ask("gemini_cli", "Check it.", DAY, "audit")
    assert got["ok"] and got["text"] == "Looks right." and got["model"] == "gemini-helium-high"
    argv, said, seconds, folder, _ = start.calls[0]
    assert DAY in json.loads(said)["message"]["content"] and not any(DAY in x for x in argv)  # the text goes in through stdin, never on the command line
    deny = json.loads(argv[argv.index("--settings") + 1])
    assert {"command(*)", "read_file(*)", "write_file(*)", "mcp(*)"} <= set(deny["permissions"]["deny"]) and deny["useG1Credits"] is False
    assert argv[argv.index("--mode") + 1] == "plan" and seconds <= 400 and str(config.ROOT) not in folder


@pytest.mark.parametrize("name,text,flag,ok", [
    ("gemini_cli", WING, False, True), ("gemini_cli", DAY, True, True), ("gemini_cli", DAY, False, True),  # the owner turned data collection off in agy
    ("grok_cli", WING, False, False), ("grok_cli", DAY, True, False), ("grok_cli", "Look at `router/fsm.py` first.", False, False), ("grok_cli", "It says\ndef go(x):\n    return x", False, False), ("grok_cli", DAY, False, True),
    ("grok_cli", "My account balance at Bank of Nowhere.", False, False), ("claude_cli", "My account balance at Bank of Nowhere.", False, False), ("gemini_cli", "My account balance at Bank of Nowhere.", False, False),
    ("claude_cli", WING, False, True), ("claude_cli", "This falls under ITAR.", False, False)])
def test_who_may_see_what(make, name, text, flag, ok):
    a, start, _ = make(out={"gemini_cli": AGY, "grok_cli": GROK, "claude_cli": CLAUDE}[name])
    got = a.ask(name, "", text, "opinion", engineering=flag)
    assert (got["ok"], len(start.calls)) == (ok, int(ok)), got["why"]


@pytest.mark.parametrize("text,flag", [(WING, False), (DAY, True)])
def test_with_data_collection_on_agy_gets_no_drone_work(make, cfg, text, flag):
    cfg["executors"]["gemini_cli"]["sees_engineering"] = False
    a, start, _ = make()
    assert not a.ask("gemini_cli", "", text, "opinion", engineering=flag)["ok"] and not start.calls


def test_everyday_words_are_not_code():
    for text in (DAY, "Import duties rose. Let me know. The class starts at 9.", "Select a colour from the list, e.g. blue.", "We function as a team; const. pressure."):
        assert not dlp_gate.CODE.search(text), text


@pytest.mark.parametrize("how", ["opinion", "research"])
def test_grok_has_only_its_search_an_empty_folder_and_a_time_limit(make, how):
    a, start, _ = make(out=GROK)
    got = a.ask("grok_cli", "", DAY) if how == "opinion" else a.research("What does a U8 motor cost today?")
    assert got["ok"] and got["model"] == "grok-4.7"
    argv, said, seconds, folder, extra = start.calls[0]
    denied = {argv[i + 1] for i, x in enumerate(argv) if x == "--deny"}
    assert argv[argv.index("--tools") + 1] == "web_search" and argv.count("--tools") == 1 and {"Bash", "Edit", "Write", "Read", "Grep", "WebFetch", "MCPTool"} <= denied
    assert not {"--always-approve", "--yolo", "--add-dir", "--continue", "--resume"} & set(argv) and "bypassPermissions" not in argv and "--no-memory" in argv and argv[argv.index("--permission-mode") + 1] == "dontAsk"
    assert seconds <= 300 and str(config.ROOT) not in folder and "merlin-" in folder
    assert extra["GROK_TELEMETRY_ENABLED"] == "false" and extra["GROK_MEMORY"] == "0" and all(extra[f"GROK_CLAUDE_{x}_ENABLED"] == "0" for x in ("AGENTS", "RULES", "SKILLS", "MCPS", "HOOKS"))  # none of the owner's own files goes along
    assert not any(DAY in x or "U8 motor" in x for x in argv) and ("U8 motor" in said) == (how == "research")


def test_research_brings_its_links_and_says_which_it_never_saw(make):
    a, start, _ = make(out=GROK)
    assert a.research("What does a U8 motor cost today?")["links"] == [{"url": "https://shop.example/u8", "seen": True}, {"url": "https://x.com/a/status/1", "seen": True}, {"url": "https://nowhere.example/z", "seen": False}]


@pytest.mark.parametrize("question", [
    "What drone news from the past week matters to a small delivery company?", "best motors for a 25 kg VTOL", "Which hoodie colours sell best to students in winter?", "What does a T-Motor U8 Lite KV150 motor cost today?",
    "What drone news from the past week matters?", "Which suppliers sell carbon tubes of 20 mm?", "How does a neutral point move with the tail size?"])
def test_a_general_question_may_go_to_grok(make, question):
    a, start, _ = make(out=GROK)
    got = a.research(question)
    assert got["ok"] and question in start.calls[0][1], got["why"]


@pytest.mark.parametrize("question", [
    "Best motors for a VTOL of 13.37 kg?", "Best motors for a VTOL of 13.37kg?", "Which airfoil suits a 318 mm chord?", "Motors for a 13 kg drone where the neutral point sits 654 mm back",  # an exact figure of the design
    "Which props suit V999 best?", "What do people think of the Falcon wing R9 mesh study?",  # its name
    "Is it good when the neutral point sits 654 millimetres behind the nose of the boat?", "Why does it say the page reads the list again when a letter comes in?",  # words of an entry, a design or code
    "What is my account balance at Bank of Nowhere?", "Should this be sold: my portfolio of index funds?", "Is ITAR a problem for this part?",
    "What does this do?\ndef go(x):\n    return x", "Why does `router/fsm.py` wait so long?", r"What is in C:\merlin-hub\local today?", "Who is somebody@example.com really?", "too short", "why " * 200])
def test_what_is_the_owners_own_never_reaches_grok(make, question):
    a, start, _ = make(out=GROK)
    got = a.research(question)
    assert not got["ok"] and got["why"] and not start.calls


def test_a_key_in_a_question_stays_here(make, monkeypatch):
    a, start, _ = make(out=GROK)
    monkeypatch.setattr(dlp_gate.Gate, "scan", SCAN)  # the real Betterleaks
    key = "ghp_" + "".join(random.Random(5).choices(string.ascii_letters + string.digits, k=36))
    assert "key or a password" in a.research(f"Why does the key {key} not work?")["why"] and not start.calls
    assert a.research("best motors for a 25 kg VTOL")["ok"]


def test_a_project_name_from_env_stays_here(make, monkeypatch):
    monkeypatch.setattr(config, "secret", lambda name: "Bluebird, Osprey Two" if name == "MERLIN_DRONE_WORDS" else "")
    a, start, _ = make(out=GROK)
    assert not a.research("Which motors would suit the osprey two best?")["ok"] and not start.calls


@pytest.mark.parametrize("read", [lambda: 1 / 0, lambda: [None]])
def test_when_the_entries_cant_be_read_nothing_is_sent(make, read):
    a, start, _ = make(out=GROK)
    a.entries = read
    assert "stays here" in a.research("best motors for a 25 kg VTOL")["why"] and not start.calls


def test_a_list_that_is_cut_off_counts_as_unread(monkeypatch):
    class Reply:
        def __init__(self, rows): self.rows = rows
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def read(self): return json.dumps(self.rows).encode()
    for rows in ([], [{"id": "x"}] * own_design.MOST):
        monkeypatch.setattr(own_design.urllib.request, "urlopen", lambda *_, **__: Reply(rows))
        with pytest.raises(ValueError):
            own_design.entries()


def test_x_that_needs_a_paid_plan_is_no_failure(make):
    refused = json.dumps({"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "is_error": True, "content": "X search requires a paid plan."}]}}).encode()
    a, start, _ = make(out=refused + b"\n" + GROK)
    assert a.research("best motors for a 25 kg VTOL")["ok"] and a.state()["grok_cli"]["ready"]


def test_signed_out_is_skipped_until_later_but_a_button_tries_again(make):
    a, start, b = make(signed_in=False)
    assert "isn't signed in" in a.ask("gemini_cli", "", DAY, "audit")["why"] and not start.calls
    start.signed_in = True
    assert not a.ask("gemini_cli", "", DAY, "audit")["ok"] and not a.state()["gemini_cli"]["ready"]
    assert a.ask("gemini_cli", "", DAY, "opinion")["ok"] and a.state()["gemini_cli"]["ready"]


def test_a_plan_that_ended_or_is_full(make):
    a, start, b = make(out=b'{"type":"error","message":"No active subscription. Subscribe to continue."}', code=1)
    assert "doesn't cover this any more" in a.ask("grok_cli", "", DAY)["why"]
    a, start, b = make(out=b"", code=1, err=b"429 usage limit reached")
    why = a.ask("gemini_cli", "", DAY, "audit")["why"]
    assert "Google is refusing questions for the moment, though 98% of your plan is left" in why
    assert not a.ask("gemini_cli", "", DAY, "audit")["ok"] and len(start.calls) == 1  # it rests, and nothing is bought
    b.clock.at += timedelta(hours=1)
    start.out, start.code, start.err = AGY, 0, b""
    assert a.ask("gemini_cli", "", DAY, "audit")["ok"]


def test_not_installed_or_not_for_this(make, cfg):
    a, start, _ = make(out=CLAUDE)
    assert "isn't used for this" in a.ask("claude_cli", "", DAY, "audit")["why"]
    cfg["executors"]["grok_cli"]["program"] = "no-such-program-anywhere"
    assert "isn't installed" in a.ask("grok_cli", "", DAY)["why"] and not start.calls
    with pytest.raises(ValueError):
        a.ask("somebody", "", DAY)


@pytest.mark.parametrize("change", [lambda e: e["grok_cli"].update(sees_engineering=True), lambda e: e["grok_cli"].update(sees_code=True), lambda e: e["gemini_cli"]["args"].append("--dangerously-skip-permissions"), lambda e: e["grok_cli"]["args"].append("--yolo"),
                                    lambda e: e["grok_cli"]["for"].append("audit"), lambda e: e["grok_cli"]["args"].remove("--no-memory"), lambda e: e["grok_cli"]["env"].update(GROK_MAX_RETRIES="3"), lambda e: e["grok_cli"].update(max_steps=30), lambda e: e["grok_cli"]["args"].append("--continue"), lambda e: e["grok_cli"]["args"].extend(["-r", "x"]), lambda e: e["grok_cli"]["args"].append("--fork-session"), lambda e: e["grok_cli"]["args"].append("--cwd=C:/x"), lambda e: e["grok_cli"]["env"].pop("GROK_CLAUDE_AGENTS_ENABLED"),
                                    lambda e: e["grok_cli"]["args"].__setitem__(e["grok_cli"]["args"].index("--tools") + 1, "web_search,XSearch")])
def test_settings_that_would_open_too_much(cfg, change):
    change(cfg["executors"])
    with pytest.raises(config.Wrong):
        config.check(cfg)


SEARCHED = b'{"event":"step_update","step_update":{"step_type":"tool","tool_name":"search_web","state":"DONE"}}\n'
LIVE = SEARCHED + b'{"event":"result","status":"SUCCESS","response":"**Demo** won on Sunday [1].\\nSources: https://sport.example/r, https://sport.example/r","usage":{"input_tokens":9,"output_tokens":4}}\n'
word = lambda w: b'{"event":"result","status":"SUCCESS","response":"%s","usage":{}}\n' % w  # noqa: E731


def sent(call):
    return json.loads(call[1])["message"]["content"] if call[1].startswith("{") else call[1]


def test_a_general_question_goes_to_the_quick_model_with_nothing_but_the_question(make, cfg):
    a, start, _ = make()
    got = a.general("Explain Iron Man, the first movie.")
    assert got["ok"] and got["said"] == "Looks right." and not got["private"]
    argv, _, seconds, folder, _ = start.calls[0]
    assert argv[argv.index("--model") + 1] == cfg["executors"]["gemini_cli"]["quick_model"] and seconds == 45 and str(config.ROOT) not in folder and "--dangerously-skip-permissions" not in argv
    assert sent(start.calls[0]) == ask.WORLD.prompt("Explain Iron Man, the first movie.", f"{a.clock().astimezone():%A %d %B %Y}") and not any("Iron Man" in x for x in argv)
    assert "Search the web first" not in sent(start.calls[0]) and not any(x["title"] in sent(start.calls[0]) for x in OWN)


@pytest.mark.parametrize("live", [False, True])
@pytest.mark.parametrize("question", [
    "Which airfoil suits a 318 mm chord?", "Why does V999 stall?", "What do people think of the Falcon wing R9 mesh study?", "Why does it say the page reads the list again when a letter comes in?",
    "What is my account balance at Bank of Nowhere?", "What does this do?\ndef go(x):\n    return x", r"What is in C:\merlin-hub\local today?", "Is ITAR a problem for this part?"])
def test_what_is_the_owners_own_goes_to_nobody_as_a_general_question(make, question, live):
    a, start, _ = make(out=GROK)
    got = a.general(question, live)
    assert not got["ok"] and got["private"] and not start.calls  # and no second one is tried


def test_a_general_question_never_goes_out_unchecked(make):
    a, start, _ = make()
    a.entries = lambda: 1 / 0
    assert a.general("Why is the sky blue?")["private"] and not start.calls
    a.entries = lambda: OWN
    a.gate.check = lambda *_, **__: dlp_gate.Verdict(False, ["It could not be checked"], ["scanner"])
    assert a.general("Why is the sky blue?")["private"] and not start.calls


def test_grok_runs_once_per_question_with_few_steps_and_no_retries(make, cfg):
    a, start, b = make(out=GROK)
    assert a.research("What does a U8 motor cost today?")["ok"]
    again = a.research("what does a U8 motor cost today")
    assert not again["ok"] and "among your entries" in again["why"] and len(start.calls) == 1
    argv, _, _, _, env = start.calls[0]
    assert env["GROK_MAX_RETRIES"] == "0" and int(argv[argv.index("--max-turns") + 1]) == cfg["executors"]["grok_cli"]["max_steps"] <= 6
    b.clock.sleep(25 * 3600)
    assert a.research("What does a U8 motor cost today?")["ok"] and len(start.calls) == 2


def test_a_run_without_an_answer_counts_and_is_not_started_again(make, cfg):
    stopped = "\n".join(json.dumps(r) for r in ({"type": "assistant", "message": {"content": [], "usage": {"input_tokens": 500, "cache_read_input_tokens": 9000, "output_tokens": 20}}}, {"type": "max_turns_reached"})).encode()
    a, start, b = make(out=stopped, code=1)
    got = a.research("What does a U8 motor cost today?")
    assert "used up its 4 steps" in got["why"] and a.research("What does a U8 motor cost today?")["why"] == got["why"] and len(start.calls) == 1
    assert a.throttle.today("grok_cli") == {"runs": 1, "new": 520, "cached": 9000}
    assert service.Service(cfg, b.db, a.gate, b.router.lease, a).usage({})["grok"] == {"runs": 1, "new": 520, "cached": 9000, "max_steps": 4}


def test_the_same_recent_question_is_not_searched_twice_by_grok(make):
    a, start, _ = make(out=GROK)  # Gemini's plan can't read that, so Grok comes second
    first, n = a.general("Who won the last race in Demo Town?", live=True), len([c for c in start.calls if "--max-turns" in c[0]])
    assert first["ok"] and n == 1 and a.general("Who won the last race in Demo Town?", live=True)["ok"]
    assert len([c for c in start.calls if "--max-turns" in c[0]]) == 1


def test_something_recent_is_searched_and_grok_comes_second(make):
    a, start, _ = make(out=LIVE)
    got = a.general("Who won the race on Sunday?", live=True)
    assert got["said"] == "Demo won on Sunday." and got["links"] == ["https://sport.example/r"] and len(start.calls) == 1
    a, start, _ = make(out=AGY)  # it answered from memory, so that isn't taken for news
    assert not a.general("Who won the race on Sunday?", live=True)["ok"]
    assert ["--no-memory" in c[0] for c in start.calls] == [False, True] and start.calls[1][2] == 75
    a, start, _ = make(out=GROK)
    said = a.general("Who won the race on Saturday?", live=True)["said"]
    assert "motor costs 300" in said and "https" not in said


def test_it_may_say_that_it_does_not_know_or_must_search(make):
    a, start, _ = make(out=word(b"UNSURE"))
    assert (a.general("How many hairs has a cat?")["word"], len(start.calls)) == ("UNSURE", 1)
    a, start, _ = make(out=word(b"SEARCH."))
    got = a.general("How much torque do car lug nuts need?")
    assert (got["word"], len(start.calls)) == ("UNSURE", 1)  # how-to: no live search and no Grok
    prompts = [ask.WORLD.prompt(q, "today") for q in ("How much torque do car lug nuts need?", "How do I bleed brakes?", "Who won the last Formula One race?", "What does a torque wrench cost today?")]
    assert ["never reply SEARCH" in p for p in prompts] == [True, True, False, False] and "manual" in prompts[0]
    a, start, _ = make(out=word(b"SEARCH."))
    a.general("Who is the mayor of Demo Town?")
    assert "Search the web first" not in sent(start.calls[0]) and "web search" in sent(start.calls[1])


def test_the_owner_is_not_kept_waiting_between_two_questions(make):
    a, start, b = make()
    before = b.clock.at
    assert a.general("Why is the sky blue?")["ok"] and a.general("Why is the sea salty?")["ok"] and b.clock.at == before


def test_what_an_answer_looks_like():
    read = ask.WORLD.read
    assert read("**Tony** builds a suit. See [here](https://a.example/x), it says (https://b.example/z).\n- It flies [2].")["said"] == "Tony builds a suit. See here, it says. It flies."
    assert read("UNSURE")["word"] == "UNSURE" and read("I am unsure of that.")["word"] == "" and read("Search engines find pages.")["word"] == ""
    assert read("It won.\nSources: https://a.example/x, https://b.example/y, https://c.example/z")["links"] == ["https://a.example/x", "https://b.example/y"]


def test_audits_and_opinions_are_told_not_to_search(make):
    a, start, _ = make()
    a.ask("gemini_cli", "Check it.", WING, "opinion")
    assert "don't search the web" in sent(start.calls[0])


@pytest.mark.parametrize("name", ["claude_cli", "codex_cli"])
@pytest.mark.parametrize("kind", ["chat", "live"])
def test_claude_and_chatgpt_never_get_a_general_question(cfg, name, kind):
    cfg["executors"][name]["for"].append(kind)
    with pytest.raises(config.Wrong):
        config.check(cfg)
    assert not set(ask.WAYS["chat"] + ask.WAYS["live"]) & {"claude_cli", "codex_cli"}


def test_the_service_takes_only_a_question(cfg, make):
    a, start, b = make()
    s = service.Service(cfg, b.db, dlp_gate.Gate(cfg), b.router.lease, a)
    assert s.ways["/cli/general"]({"question": "Why is the sky blue?", "live": False, "long": True, "who": "banker"})["ok"]
    for more in ({"notes": "x"}, {"before": "x"}, {"who": "somebody"}):
        with pytest.raises(ValueError):
            s.ways["/cli/general"]({"question": "Why is the sky blue?", **more})


def test_the_plans_get_what_was_heard_too_and_grok_only_a_little(make, cfg):
    a, start, _ = make()
    assert a.general("Why is the sky blue?", long=True, heard=["Small bits of light scatter more."], depth=2)["ok"]
    assert "<heard>\nSmall bits of light scatter more.\n</heard>" in start.calls[0][1] or "Small bits of light scatter more." in str(start.calls[0])
    a, start, _ = make(out=GROK)  # Gemini gives nothing usable, so he is asked
    assert a.general("Who won the demo cup today?", live=True, long=True, heard=["A demo team led at half time. " * 40])["said"]
    grok = str(next(c for c in start.calls if "--no-memory" in c[0]))
    assert "Tell only what is new beside this" in grok and grok.count("A demo team led") < 10


def test_the_service_passes_it_on(cfg, make):
    a, start, b = make(out=CLAUDE)
    s = service.Service(cfg, b.db, dlp_gate.Gate(cfg), b.router.lease, a)
    assert s.ways["/cli/ask"]({"by": "claude_cli", "system": "x", "text": DAY, "kind": "opinion"})["ok"] and set(s.ways["/cli"]({})) == set(ask.CLIS)
    start.out = GROK
    assert s.ways["/cli/research"]({"question": "best motors for a 25 kg VTOL"})["ok"] and not s.ways["/cli/research"]({"question": "best motors for a VTOL of 13.37 kg"})["ok"]
    assert not s.ways["/cli/ask"]({"by": "grok_cli", "system": "x", "text": DAY, "kind": "audit"})["ok"] and not s.ways["/cli/ask"]({"by": "grok_cli", "system": "x", "text": WING, "kind": "opinion"})["ok"]
