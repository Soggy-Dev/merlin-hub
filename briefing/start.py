"""Runs the briefing from any folder, which is how the desktop icon starts it. Same words after it as for `python -m briefing`."""
import sys
from pathlib import Path

sys.path[0] = str(Path(__file__).resolve().parent.parent)
from briefing.__main__ import main  # noqa: E402

sys.exit(main(sys.argv[1:]))
