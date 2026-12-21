import hashlib
import os
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import artifacts  # noqa: E402
import mcp_tools  # noqa: E402


class ArtifactTests(unittest.TestCase):
    def test_returns_hash_size_uri_never_bytes(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "abc"))
            data = b"STEP-DATA" * 1000
            path = os.path.join(root, "abc", "pod v2.step")
            with open(path, "wb") as f:
                f.write(data)
            with mock.patch.object(artifacts, "UPLOAD_ROOT", os.path.abspath(root)):
                info = artifacts.describe("pod v2.step", path)
                self.assertEqual(info["sha256"], hashlib.sha256(data).hexdigest())
                self.assertEqual(info["size_bytes"], len(data))
                self.assertEqual(set(info), {"name", "uri", "size_bytes", "sha256", "kind"})
                self.assertEqual(info["uri"], "/uploads/abc/pod%20v2.step")
                self.assertEqual(artifacts.path_for(info["uri"]), path)
                self.assertIsNone(artifacts.path_for("/uploads/../../etc/passwd"))  # path traversal is not followed
                self.assertIsNone(artifacts.path_for("/uploads/%2e%2e/%2e%2e/etc/passwd"))

    def test_zip_keeps_same_named_scripts_and_refuses_escapes(self):
        with tempfile.TemporaryDirectory() as root:
            good, bad = os.path.join(root, "good.zip"), os.path.join(root, "bad.zip")
            with zipfile.ZipFile(good, "w") as z:
                z.writestr("a/run.py", "one")
                z.writestr("b/run.py", "two")
            out = artifacts.extract_zip(good, os.path.join(root, "out"))
            self.assertEqual(sorted(open(p).read() for _, p in out), ["one", "two"])
            with zipfile.ZipFile(bad, "w") as z:
                z.writestr("ok.txt", "x")
                z.writestr("../evil.txt", "x")
            with self.assertRaises(ValueError):
                artifacts.extract_zip(bad, os.path.join(root, "out2"))
            self.assertFalse(os.path.exists(os.path.join(root, "out2")))


class ValidationTests(unittest.TestCase):
    def test_rejects_bad_input(self):
        bad = [
            ("get_submission", {"submission_id": "../etc"}),
            ("get_latest_handoff", {"division": "MARS"}),
            ("list_submissions", {"limit": 500}),
            ("list_submissions", {"limit": True}),
            ("ack_handoff", {"handoff_id": "h1", "agent": "g", "commit_sha": "zz", "manifest_sha256": "a" * 64}),
            ("ack_handoff", {"handoff_id": "h1", "agent": "g", "commit_sha": "abcdef1", "manifest_sha256": "short"}),
        ]
        for name, args in bad:
            with self.assertRaises(mcp_tools.ToolError, msg=f"{name} {args}"):
                mcp_tools.call_read_tool(name, args)

    def test_read_tools_are_declared_read_only_except_ack(self):
        flags = {t["name"]: t["annotations"]["readOnlyHint"] for t in mcp_tools.READ_TOOLS}
        self.assertEqual(flags, {"list_submissions": True, "get_submission": True, "get_latest_handoff": True, "ack_handoff": False})


if __name__ == "__main__":
    unittest.main()
