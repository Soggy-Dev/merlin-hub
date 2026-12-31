"""Remote submissions are credited to the agent whose gateway token was used, and agents.json decides what that agent may do."""
import json
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402

import agents  # noqa: E402
import main  # noqa: E402

SECRET = "test-secret-for-this-file-only"
FULL = {"id": "FULLY", "name": "Full", "color": "#112233", "model": "guest", "access": "full"}
LIST = {
    "FULLY": FULL,
    "READER": {**FULL, "id": "READER", "access": "read"},
    "SENDER": {**FULL, "id": "SENDER", "access": "submit", "unverified": "Reads X."},
    "LOCAL": {**FULL, "id": "LOCAL", "access": "local"},
}


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.added = []

        async def ingest(**kw):
            self.added.append(kw["source_agent"])
            return "abc12345"

        for patch in (
            mock.patch.object(main, "INGEST_SECRET", SECRET),
            mock.patch.object(main, "trigger_ingest", ingest),
            mock.patch.object(main.mcp_tools, "list_submissions", lambda **kw: []),
            mock.patch.dict(agents.AGENTS, LIST, clear=True),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.client = TestClient(main.app, base_url="http://localhost:8000")

    def call(self, agent, method, **params):
        headers = {"X-Merlin-Secret": SECRET, **({"X-Merlin-Mcp-Agent": agent} if agent else {})}
        return self.client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).json()

    def submit(self, agent, **more):
        return self.call(agent, "tools/call", name="submit_to_merlin", arguments={"title": "t", "summary": "s", **more})

    def test_agent_comes_from_the_gateway_header(self):
        for sent, expected in (("FULLY", "FULLY"), ("fully", "FULLY"), (None, "UNKNOWN"), ("SOMEONE", "UNKNOWN")):
            headers = {} if sent is None else {"x-merlin-mcp-agent": sent}
            self.assertEqual(main._mcp_agent(SimpleNamespace(headers=headers)), expected)
        self.submit("FULLY", source_agent="READER")  # what the caller says about itself is ignored
        self.assertEqual(self.added, ["FULLY"])

    def test_tools_match_the_access_level(self):
        read = {t["name"] for t in [*main.mcp_tools.READ_TOOLS, *main.mcp_tools.FILE_TOOLS]}
        mail = {t["name"] for t in main.mcp_tools.REPLY_TOOLS}
        sends = {"submit_to_merlin", "request_upload"}
        for agent, expected in (("FULLY", read | mail | sends), ("READER", read | mail), ("SENDER", mail | sends), ("LOCAL", set()), ("SOMEONE", set()), (None, set())):
            tools = self.call(agent, "tools/list")["result"]["tools"]
            self.assertEqual({t["name"] for t in tools}, expected, agent)
            self.assertEqual("error" not in self.submit(agent), "submit_to_merlin" in expected, agent)
            listed = self.call(agent, "tools/call", name="list_submissions", arguments={})
            self.assertEqual("error" not in listed, "list_submissions" in expected, agent)
        self.assertEqual(self.added, ["FULLY", "SENDER"])

    def test_unverified_agents_are_told_to_say_so(self):
        text = {a: self.call(a, "tools/list")["result"]["tools"][0]["description"] for a in ("FULLY", "SENDER")}
        self.assertIn("X (unverified):", text["SENDER"])
        self.assertNotIn("X (unverified):", text["FULLY"])
        self.assertEqual((agents.notice("SENDER"), agents.notice("FULLY"), agents.notice("SOMEONE")), ("Reads X.", "", ""))


class ListTests(unittest.TestCase):
    def load(self, *rows):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "agents.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"agents": rows}, f)
            return agents.load(path)

    def test_the_real_list(self):
        listed = agents.load()
        self.assertEqual(listed["GROK"]["access"], "submit")
        self.assertTrue(listed["GROK"]["unverified"])
        self.assertEqual(listed["GEMINI"]["access"], "read")

    def test_a_new_agent_needs_only_name_color_and_model(self):
        self.assertIn("NEWBIE", self.load({"id": "NEWBIE", "name": "New", "color": "#abcdef", "model": "guest", "access": "submit"}))

    def test_mistakes_are_named(self):
        for change in ({"id": "bad id"}, {"id": "UNKNOWN"}, {"name": " "}, {"color": "red"}, {"model": "../x"}, {"access": "admin"}):
            with self.assertRaises(RuntimeError, msg=change):
                self.load({**FULL, **change})
        with self.assertRaises(RuntimeError):
            self.load(FULL, FULL)


if __name__ == "__main__":
    unittest.main()
