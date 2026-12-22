"""Replies to the sender of an entry: nothing is stored before the owner approves, and each agent gets only its own.
The part with a database is skipped unless MERLIN_TEST_DATABASE_URL and DATABASE_URL both name the same throwaway Postgres; its tables are emptied."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402

import agents  # noqa: E402
import main  # noqa: E402

URL = os.getenv("MERLIN_TEST_DATABASE_URL", "")
SECRET = "test-secret-for-this-file-only"
HALL = {"Origin": "http://localhost:3100"}


@unittest.skipUnless(URL and URL == os.getenv("DATABASE_URL"), "needs a throwaway database")
class ReplyTests(unittest.TestCase):
    def setUp(self):
        import db

        self.db, self.events = db, []
        db.init_db()
        db.init_db()  # a second start changes nothing
        with db.engine.begin() as conn:
            conn.execute(db.text("TRUNCATE submissions, handoffs, replies"))

        async def tell(event):
            self.events.append(event)

        for patch in (mock.patch.object(main, "INGEST_SECRET", SECRET), mock.patch.object(main, "broadcast_event", tell)):
            patch.start()
            self.addCleanup(patch.stop)
        self.client = TestClient(main.app, base_url="http://localhost:8000")
        for sub_id, who in (("gpt1", "CHATGPT"), ("grok1", "GROK"), ("code1", "CLAUDE_CODE"), ("git1", "GITHUB")):
            db.save_submission({"id": sub_id, "source_agent": who, "domain": "GENERAL", "title": f"Entry {sub_id}", "content_hash": sub_id})

    def approve(self, sub_id, text="Go on.", headers=HALL):
        return self.client.post(f"/api/submissions/{sub_id}/reply", json={"text": text}, headers=headers)

    def tool(self, who, name, **args):
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}
        out = self.client.post("/mcp", headers={"X-Merlin-Secret": SECRET, "X-Merlin-Mcp-Agent": who}, json=body).json()
        return out.get("result", out)

    def texts(self, who, **args):
        return [r["text"] for r in self.tool(who, "get_pending_replies", **args)["structuredContent"]["replies"]]

    def shown(self, sub_id):
        return self.client.get(f"/api/submissions/{sub_id}").json()["reply"]

    def test_from_approval_to_picked_up(self):
        self.assertIsNone(self.shown("gpt1"))
        done = self.approve("gpt1", "  Fix the listing.  ")
        self.assertEqual((done.status_code, done.json()["status"], done.json()["text"]), (201, "approved", "Fix the listing."))
        self.assertEqual(self.shown("gpt1")["status"], "approved")
        self.assertEqual(self.texts("CHATGPT"), ["Fix the listing."])
        self.assertEqual(self.texts("CHATGPT"), ["Fix the listing."])  # reading alone does not mark it
        got = self.tool("CHATGPT", "ack_reply", reply_id=done.json()["id"])["structuredContent"]
        self.assertEqual((got["status"], got["submission_id"]), ("picked_up", "gpt1"))
        self.assertEqual((self.texts("CHATGPT"), self.shown("gpt1")["status"]), ([], "picked_up"))
        again = self.tool("CHATGPT", "ack_reply", reply_id=done.json()["id"])["structuredContent"]
        self.assertEqual(again["picked_up_at"], got["picked_up_at"])
        self.assertEqual([e["stage"] for e in self.events], ["REPLY_APPROVED", "REPLY_PICKED_UP", "REPLY_PICKED_UP"])
        self.assertNotIn("Fix the listing", str(self.events))

    def test_each_agent_gets_only_its_own(self):
        mine = self.approve("gpt1", "for ChatGPT").json()["id"]
        self.approve("grok1", "for Grok")
        self.assertEqual((self.texts("CHATGPT"), self.texts("GROK"), self.texts("CLAUDE")), (["for ChatGPT"], ["for Grok"], []))
        self.assertEqual(self.texts("GROK", agent="CHATGPT"), ["for Grok"])  # what a caller says about itself is ignored
        self.assertTrue(self.tool("GROK", "ack_reply", reply_id=mine)["isError"])
        self.assertEqual(self.shown("gpt1")["status"], "approved")
        for nobody in ("CODEX", "SOMEONE", "GITHUB"):  # no token of their own
            self.assertIn("error", self.tool(nobody, "get_pending_replies"))
        for other in ("CLAUDE", "GEMINI"):  # they may read entries, but not the mail of others
            self.assertNotIn("for ChatGPT", str(self.tool(other, "get_submission", submission_id="gpt1")))
            self.assertNotIn("for ChatGPT", str(self.tool(other, "list_submissions")))

    def test_only_the_owners_pages_can_approve(self):
        for headers in ({}, {"X-Merlin-Secret": SECRET}, {"Origin": "https://evil.example"}):
            self.assertEqual(self.approve("gpt1", headers=headers).status_code, 403)
        self.assertEqual(self.approve("gpt1", "   ").status_code, 422)
        self.assertEqual(self.approve("gpt1", "x" * 8001).status_code, 422)
        self.assertEqual(self.approve("nope").status_code, 404)
        self.assertEqual(self.approve("git1").status_code, 409)  # nobody there to answer
        self.assertEqual((self.texts("CHATGPT"), self.events), ([], []))

    def test_the_connector_on_this_computer(self):
        done = self.approve("code1", "for Claude Code").json()
        ask = lambda name, secret=SECRET, **body: self.client.post(f"/api/replies/{name}", json=body, headers={"X-Merlin-Secret": secret})  # noqa: E731
        self.assertEqual(ask("get_pending_replies", secret="wrong", agent="CLAUDE_CODE").status_code, 401)
        self.assertEqual(ask("get_pending_replies", agent="CODEX").json()["replies"], [])
        self.assertEqual([r["text"] for r in ask("get_pending_replies", agent="CLAUDE_CODE").json()["replies"]], ["for Claude Code"])
        self.assertEqual(ask("ack_reply", agent="CODEX", reply_id=done["id"]).status_code, 404)
        self.assertEqual(ask("ack_reply", agent="CLAUDE_CODE", reply_id=done["id"]).json()["status"], "picked_up")
        self.assertEqual(ask("anything", agent="CLAUDE_CODE").status_code, 404)

    def test_trash_holds_it_back_and_deleting_removes_it(self):
        self.approve("gpt1", "one"), self.approve("gpt1", "two")
        self.assertEqual((self.texts("CHATGPT"), self.shown("gpt1")["text"]), (["one", "two"], "two"))
        self.db.change_many(["gpt1"], "trash")
        self.assertEqual((self.texts("CHATGPT"), self.approve("gpt1").status_code), ([], 404))
        self.db.change_many(["gpt1"], "restore")
        self.assertEqual(self.texts("CHATGPT"), ["one", "two"])
        self.db.delete_submission("gpt1")
        self.assertEqual((self.texts("CHATGPT"), self.db.newest_replies(["gpt1"])), ([], {}))


class ListTests(unittest.TestCase):
    def test_who_can_be_answered(self):
        self.assertEqual({a for a in agents.AGENTS if agents.answers(a)}, {"CHATGPT", "CODEX", "CLAUDE", "CLAUDE_CODE", "GEMINI", "GROK"})


if __name__ == "__main__":
    unittest.main()
