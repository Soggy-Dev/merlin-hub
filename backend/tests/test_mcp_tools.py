import hashlib
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import mcp_tools  # noqa: E402


class ArtifactTests(unittest.TestCase):
    def test_returns_hash_size_uri_never_bytes(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "abc"))
            data = b"STEP-DATA" * 1000
            with open(os.path.join(root, "abc", "part.step"), "wb") as f:
                f.write(data)
            with mock.patch.object(mcp_tools, "UPLOAD_ROOT", os.path.abspath(root)):
                info = mcp_tools.artifact_info("part.step", "/uploads/abc/part.step")
                self.assertEqual(info["sha256"], hashlib.sha256(data).hexdigest())
                self.assertEqual(info["size_bytes"], len(data))
                self.assertEqual(set(info), {"name", "uri", "size_bytes", "sha256"})
                escaped = mcp_tools.artifact_info("x", "/uploads/../../etc/passwd")
                self.assertIsNone(escaped["sha256"])  # path traversal is not followed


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
