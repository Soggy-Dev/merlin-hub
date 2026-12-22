"""Only MERLIN's own pages may call the API from a browser, and nothing is added without the secret."""
import hashlib
import hmac
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402
from starlette.websockets import WebSocketDisconnect  # noqa: E402

import auditor  # noqa: E402
import main  # noqa: E402

SECRET = "test-secret-for-this-file-only"
HALL = "http://localhost:3100"
EVIL = "https://evil.example"


class AccessTests(unittest.TestCase):
    def setUp(self):
        self.added = []

        async def ingest(**kw):
            self.added.append(kw)
            return "abc12345"

        for patch in (mock.patch.object(main, "INGEST_SECRET", SECRET), mock.patch.object(main, "trigger_ingest", ingest)):
            patch.start()
            self.addCleanup(patch.stop)
        self.client = TestClient(main.app, base_url="http://localhost:8000")  # no "with": startup must not run

    def test_only_our_pages_are_accepted(self):
        for origin in ("http://localhost:3000", "http://127.0.0.1:3000", HALL, "http://127.0.0.1:3100"):
            r = self.client.get("/api/health", headers={"Origin": origin})
            self.assertEqual((r.status_code, r.headers.get("access-control-allow-origin")), (200, origin))
        for origin in (EVIL, "null", "http://localhost:4173", "http://localhost:3000.evil.example", "https://localhost:3000"):
            r = self.client.get("/api/health", headers={"Origin": origin})
            self.assertEqual(r.status_code, 403, origin)
            self.assertNotIn("access-control-allow-origin", r.headers)
        self.assertEqual(self.client.get("/api/health").status_code, 200)  # not a browser

    def test_preflight(self):
        ask = {"Access-Control-Request-Method": "PATCH", "Access-Control-Request-Headers": "content-type"}
        self.assertEqual(self.client.options("/api/submissions/x", headers={"Origin": HALL, **ask}).status_code, 200)
        self.assertEqual(self.client.options("/api/submissions/x", headers={"Origin": EVIL, **ask}).status_code, 403)

    def test_dns_rebinding_and_embedding(self):
        self.assertEqual(self.client.get("/api/health", headers={"Host": "evil.example:8000"}).status_code, 403)
        for host in ("127.0.0.1:8000", "[::1]:8000", "backend:8000"):
            self.assertEqual(self.client.get("/api/health", headers={"Host": host}).status_code, 200, host)
        img = {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "no-cors"}
        self.assertEqual(self.client.get("/api/health", headers={**img, "Referer": EVIL + "/"}).status_code, 403)
        self.assertEqual(self.client.get("/api/health", headers={**img, "Referer": HALL + "/"}).status_code, 200)

    def test_websocket(self):
        with self.client.websocket_connect("ws://localhost:8000/ws", headers={"Origin": HALL}):
            pass
        with self.assertRaises(WebSocketDisconnect):
            with self.client.websocket_connect("ws://localhost:8000/ws", headers={"Origin": EVIL}):
                pass

    def test_adding_needs_the_secret(self):
        call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "submit_to_merlin", "arguments": {"title": "t", "summary": "s"}}}
        push = {"repository": {"full_name": "a/b"}, "commits": [{"message": "m"}]}
        for path, body in (
            ("/api/ingest", {"data": {"title": "t"}}),
            ("/api/ingest/json", {"json": {"title": "t", "summary": "s"}}),
            ("/api/webhooks/github", {"json": push}),
            ("/mcp", {"json": call}),
        ):
            for headers in ({}, {"X-Merlin-Secret": "wrong"}, {"Origin": HALL}):
                self.assertEqual(self.client.post(path, headers=headers, **body).status_code, 401, (path, headers))
            self.assertEqual(self.added, [])
            self.assertEqual(self.client.post(path, headers={"X-Merlin-Secret": SECRET, "X-Merlin-Mcp-Agent": "CLAUDE"}, **body).status_code, 200, path)
            self.assertEqual(len(self.added), 1, path)
            self.added.clear()

    def test_github_signature_replaces_the_header(self):
        raw = json.dumps({"repository": {"full_name": "a/b"}, "commits": [{"message": "m"}]}).encode()
        good = "sha256=" + hmac.new(SECRET.encode(), raw, hashlib.sha256).hexdigest()
        self.assertEqual(self.client.post("/api/webhooks/github", content=raw, headers={"X-Hub-Signature-256": good}).status_code, 200)
        self.assertEqual(self.client.post("/api/webhooks/github", content=raw + b" ", headers={"X-Hub-Signature-256": good}).status_code, 401)

    def test_no_secret_configured_means_nothing_can_be_added(self):
        with mock.patch.object(main, "INGEST_SECRET", ""):
            self.assertEqual(self.client.post("/api/ingest", data={"title": "t"}).status_code, 503)

    def test_warning_text(self):
        text = auditor.triage_warning("did not respond", "keywords", 2)
        self.assertIn("chosen by keywords", text)
        self.assertIn("2 images were not described", text)
        self.assertNotIn("keywords", auditor.triage_warning("did not respond", "sender", 0))


if __name__ == "__main__":
    unittest.main()
