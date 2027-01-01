"""A sender may call the topic `division` or `domain`, whichever way the entry comes in. Division counts if both came, and one that isn't a topic is logged and sorted as usual."""
import contextlib
import io
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi.testclient import TestClient  # noqa: E402

import agents  # noqa: E402
import main  # noqa: E402
import topics  # noqa: E402

SECRET = "test-secret-for-this-file-only"
SENDER = {"id": "SENDER", "name": "Sender", "color": "#112233", "model": "guest", "access": "submit"}
CASES = (  # what is sent, the topic that is passed on, and what the log says
    ({"domain": "SOFTWARE"}, "SOFTWARE", None),
    ({"division": "SOFTWARE"}, "SOFTWARE", None),
    ({"domain": "life"}, "LIFE", None),
    ({"division": "BUSINESS", "domain": "LIFE"}, "BUSINESS", None),
    ({"division": "", "domain": "LIFE"}, "LIFE", None),
    ({"domain": "AEROSPACE"}, "AEROSPACE", None),  # an older name stays a hint, see topics.py
    ({}, None, None),
    ({"domain": "MARS"}, None, "domain='MARS'"),
    ({"division": "MARS"}, None, "division='MARS'"),
    ({"division": "MARS", "domain": "LIFE"}, None, "division='MARS'"),
    ({"division": "LIFE", "domain": "MARS"}, "LIFE", None),
)


class SentTopic(unittest.TestCase):
    def setUp(self):
        self.passed = []

        async def ingest(**kw):
            self.passed.append(kw["domain"])
            return "abc12345"

        for patch in (mock.patch.object(main, "INGEST_SECRET", SECRET), mock.patch.object(main, "trigger_ingest", ingest), mock.patch.object(main, "_on_record", mock.AsyncMock(return_value=False)),  # nothing is stored here
                      mock.patch.dict(agents.AGENTS, {"SENDER": SENDER}, clear=True)):
            patch.start()
            self.addCleanup(patch.stop)
        self.client = TestClient(main.app, base_url="http://localhost:8000")

    def by_app(self, sent):
        r = self.client.post("/mcp", headers={"X-Merlin-Secret": SECRET, "X-Merlin-Mcp-Agent": "SENDER"}, json={
            "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "submit_to_merlin", "arguments": {"title": "t", "summary": "s", **sent}}})
        self.assertFalse(r.json()["result"]["isError"], sent)

    def by_local_server(self, sent):  # it sends a form, see mcp_server/merlin_mcp.py and tests/test_local_server.py
        r = self.client.post("/api/ingest", headers={"X-Merlin-Secret": SECRET}, data={"source_agent": "SENDER", "title": "t", **sent})
        self.assertEqual(r.status_code, 200, sent)

    def by_json(self, sent):
        r = self.client.post("/api/ingest/json", headers={"X-Merlin-Secret": SECRET}, json={"source_agent": "SENDER", "title": "t", "summary": "s", **sent})
        self.assertEqual(r.status_code, 200, sent)

    def check(self, send, cases=CASES):
        for sent, topic, said in cases:
            log = io.StringIO()
            with contextlib.redirect_stdout(log):
                send(sent)
            with self.subTest(sent=sent):
                self.assertEqual(self.passed[-1], topic)
                warned = [x for x in log.getvalue().splitlines() if "WARNING" in x]
                self.assertEqual(len(warned), 1 if said else 0)
                if said:
                    self.assertIn(said, warned[0])
                    self.assertIn("SENDER", warned[0])

    def test_connected_apps(self):
        self.check(self.by_app, CASES + (({"domain": 5}, None, "domain='5'"), ({"division": ["LIFE"]}, None, "division=")))

    def test_the_local_server(self):
        self.check(self.by_local_server)

    def test_the_json_way(self):
        self.check(self.by_json, CASES + (({"domain": 5}, None, "domain='5'"),))

    def test_a_long_or_crooked_name_stays_one_short_line_in_the_log(self):
        log = io.StringIO()
        with contextlib.redirect_stdout(log):
            main._sent_topic(None, "X\nWARNING: forged " + "y" * 500, "SENDER")
        self.assertEqual(len(log.getvalue().splitlines()), 1)
        self.assertLess(len(log.getvalue()), 200)

    def test_both_names_are_in_the_tool(self):
        fields = main.MCP_SUBMIT_TOOL["inputSchema"]["properties"]
        self.assertEqual((fields["domain"]["enum"], fields["division"]["enum"]), (list(topics.IDS), list(topics.IDS)))


if __name__ == "__main__":
    unittest.main()
