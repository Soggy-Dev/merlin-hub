"""Runs the router's command line from any folder, which is how the desktop icon starts its service. Same words after it as for `merlin`."""
import sys
from pathlib import Path

sys.path[0] = str(Path(__file__).resolve().parent.parent)
from router.cli import main  # noqa: E402

sys.exit(main(sys.argv[1:]))
