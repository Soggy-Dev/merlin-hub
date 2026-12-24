import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("sync_agents", Path(__file__).resolve().parent.parent / "tools" / "sync_agents.py")
agents = importlib.util.module_from_spec(spec)
spec.loader.exec_module(agents)


def test_copies_follow_and_a_hand_edit_is_kept(tmp_path):
    (tmp_path / "AGENTS.md").write_text("# Rules\nOne.\n", encoding="utf-8")
    assert agents.sync(tmp_path, True) == 1 and agents.sync(tmp_path) == 0 and agents.sync(tmp_path, True) == 0
    (tmp_path / "AGENTS.md").write_text("# Rules\nTwo.\n", encoding="utf-8")
    assert agents.sync(tmp_path, True) == 1 and agents.sync(tmp_path) == 0
    assert "Two." in (tmp_path / "CLAUDE.md").read_text(encoding="utf-8") and "Two." in (tmp_path / "GEMINI.md").read_text(encoding="utf-8")
    (tmp_path / "CLAUDE.md").write_text("# Rules\nMine.\n", encoding="utf-8")
    assert agents.sync(tmp_path) == 1 and "Mine." in (tmp_path / "CLAUDE.md").read_text(encoding="utf-8")
