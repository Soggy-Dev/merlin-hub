"""Asks Grok one question for live research, through the router's own checks, and shows the model, the time and the answer.

    python tools/ask_grok.py "What does a T-Motor U8 Lite KV150 motor cost today?"
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from router import ask, config, db, dlp_gate  # noqa: E402

if __name__ == "__main__":
    cfg = config.load()
    got = ask.Asker(cfg, db.Database(config.path(cfg["paths"]["database"])), dlp_gate.Gate(cfg)).research(" ".join(sys.argv[1:]))
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"model: {got['model'] or '-'}\ntime:  {got['seconds']} s\n\n{got['text'] or got['why']}")
