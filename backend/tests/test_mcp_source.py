"""Remote submissions are credited to the agent whose gateway token was used, never to a default."""
import os
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import main  # noqa: E402


class SourceTests(unittest.TestCase):
    def test_agent_comes_from_the_gateway_header(self):
        for sent, expected in (("CLAUDE", "CLAUDE"), ("CHATGPT", "CHATGPT"), (None, "UNKNOWN"), ("SOMEONE", "UNKNOWN")):
            headers = {} if sent is None else {"x-merlin-mcp-agent": sent}
            self.assertEqual(main._mcp_agent(SimpleNamespace(headers=headers)), expected)


if __name__ == "__main__":
    unittest.main()
