"""The public settings with the owner's own limits over them. The numbers here are made up."""
import re
import subprocess
import tomllib
from pathlib import Path

import pytest

from router import config, gpu, service, settings

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = tomllib.loads(config.FILE.read_text(encoding="utf-8"))


@pytest.fixture
def own(tmp_path, monkeypatch):
    monkeypatch.delenv("MERLIN_CONFIG", raising=False)
    settings._said.clear()

    def write(text=None):
        file = tmp_path / "merlin.toml"
        if text is not None:
            file.write_bytes(text if isinstance(text, bytes) else text.encode())
        return config.load(own=file)
    return write


def test_the_owners_limits_count_and_everything_else_stays(own):
    cfg = own('[api_cap]\nmonthly_hard_cap_usd = 7\n[windows.claude_cli]\n"5HR" = { tokens = 123_000 }\n[gpu_lease]\ngame_folders = ["\\\\Toys\\\\"]\n')
    assert cfg["api_cap"] == {**PUBLIC["api_cap"], "monthly_hard_cap_usd": 7}
    assert cfg["windows"]["claude_cli"]["5HR"] == {**PUBLIC["windows"]["claude_cli"]["5HR"], "tokens": 123_000}
    assert cfg["gpu_lease"]["game_folders"] == ["\\Toys\\"] and cfg["executors"] == PUBLIC["executors"]


@pytest.mark.parametrize("text, said", [(None, "isn't there"), ("[api_cap\n", "can't be read"), (b"\xff\xfe\x00", "can't be read")])
def test_without_a_private_file_the_low_limits_count_and_it_is_said_once(own, capsys, text, said):
    assert own(text) == PUBLIC and own() == PUBLIC
    out = capsys.readouterr().out
    assert out.count(said) == 1 and "low example limits" in out


def test_a_typing_error_never_lifts_a_limit(own, capsys):
    assert own('[api_cap]\nmonthly_cap = 99\nkill_switch_pct = "all"\n[api_cpa]\nmonthly_hard_cap_usd = 99\n[free_key]\nper_day = true\n') == PUBLIC
    out = capsys.readouterr().out
    assert all(x in out for x in ("api_cap.monthly_cap", "api_cap.kill_switch_pct", "api_cpa", "free_key.per_day")) and "99" not in out


def test_the_private_file_cant_break_a_rule(own):
    for text in ("[api_cap]\nmonthly_hard_cap_usd = 500\n", "[dlp]\nfail_closed = false\n", "[tests]\nmost_pct = 90\n"):
        with pytest.raises(config.Wrong):
            own(text)


def test_the_public_examples_are_low_and_catch_every_game():
    """They count when the private file is missing, so they must stay on the safe side."""
    cap = PUBLIC["api_cap"]
    assert cap["monthly_hard_cap_usd"] <= 1 and cap["kill_switch_pct"] <= 50 and cap["ask_above_usd"] <= 0.10 and PUBLIC["metered_api"]["daily_requests"] <= 5
    assert PUBLIC["quick"]["per_day"] <= 20 and PUBLIC["free_key"]["per_day"] <= 40
    assert all(w[kind]["tokens"] <= most for w in PUBLIC["windows"].values() for kind, most in (("5HR", 100_000), ("DAILY", 200_000), ("WEEKLY", 1_000_000)) if kind in w)
    assert "gemini_cli" not in PUBLIC["windows"] and PUBLIC["plan_meter"]["gemini_least_left_pct"] >= 20 and PUBLIC["plan_meter"]["grok_most_used_pct"] <= 60

    class Screen:
        with_windows = lambda self: {1: self.path_}  # noqa: E731
        full_screen = lambda self: (0, "")  # noqa: E731
    s = Screen()
    find = gpu.Finder(PUBLIC, s, card=lambda: [], solver=lambda: "")
    for path, yes in ((r"D:\Some Shop\steamapps\common\Toy\toy.exe", True), (r"D:\Any Games\Toy\toy.exe", True), (r"C:\Program Files\Common Files\tool.exe", False), (r"C:\Windows\notepad.exe", False)):
        s.path_ = path
        assert bool(find()[0]) is yes, path


def test_the_private_file_stays_out_of_git():
    assert subprocess.run(["git", "check-ignore", "-q", "local/settings/merlin.toml"], cwd=ROOT).returncode == 0
    assert "local/" not in (ROOT / "docker-compose.yml").read_text(encoding="utf-8")  # no container sees it: the hub asks the router


def test_the_router_tells_the_hub_the_money_limits(cfg, bench):
    b = bench()
    s = service.Service(cfg, b.db, b.router.gate, b.router.lease, None)
    assert s.ways["/limits"]({}) == {"cap": 4_000_000, "stop": 3_000_000, "ask": 300_000}


def test_the_hub_falls_back_to_the_same_low_money():
    """The numbers in backend/spend.py only count when config/merlin.toml can't be read at all."""
    code = (ROOT / "backend" / "spend.py").read_text(encoding="utf-8")
    number = lambda name: int(re.search(rf"^{name}\b[^=]*= ([\d_]+)", code, re.M)[1])  # noqa: E731
    cap = PUBLIC["api_cap"]
    assert number("CAP") == round(cap["monthly_hard_cap_usd"] * 1e6) and number("STOP") == number("CAP") * cap["kill_switch_pct"] // 100 and number("ASK") == round(cap["ask_above_usd"] * 1e6)
    for model, (a, b) in PUBLIC["prices"].items():
        assert re.search(rf'"{re.escape(model)}": \({a:.2f}, {b:.2f}\)', code), model
