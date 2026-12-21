"""Hand-off publishing rules, on a temporary folder with the DB layer replaced by a dict (no network, no database)."""
import asyncio
import hashlib
import json
import os
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import artifacts  # noqa: E402
import auditor  # noqa: E402
import handoffs  # noqa: E402

META = {"division": "AEROSPACE", "title": "[TEST] REV-A", "commit_sha": "abcdef1234", "is_test": True}



def read(folder, name):
    with open(os.path.join(folder, name), "rb") as f:
        return f.read()


class HandoffTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = os.path.abspath(tmp.name)
        self.rows = {}
        self.registered = []

        def create(data):
            self.rows[(data["revision"], data["run_id"])] = dict(data)
            return dict(data)

        for target, name, value in (
            (artifacts, "HANDOFF_ROOT", self.root),
            (handoffs, "HANDOFF_ROOT", self.root),
            (handoffs.db, "find_handoff", lambda r, i: self.rows.get((r, i))),
            (handoffs.db, "create_handoff", create),
            (handoffs.db, "get_submission", lambda i: None),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def bundle(self, run="run-01", files=None, meta=None):
        folder = os.path.join(self.root, "REV-A", run)
        for name, data in (files or {"bracket.step": b"STEP", "scripts/bracket.py": b"print(1)"}).items():
            path = os.path.join(folder, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
        with open(os.path.join(folder, "handoff.json"), "w") as f:
            json.dump({**META, **(meta or {})}, f)
        return folder

    def publish(self, run="run-01"):
        async def register(data, files, records):
            self.registered.append((data["submission_id"], [r["name"] for r in records]))
            return data["submission_id"]

        return asyncio.run(handoffs.publish("REV-A", run, register))

    def test_manifest_has_every_field_and_matching_hash(self):
        folder = self.bundle()
        row = self.publish()
        raw = read(folder, "manifest.json")
        self.assertEqual(row["manifest_sha256"], hashlib.sha256(raw).hexdigest())
        step = next(f for f in json.loads(raw)["files"] if f["filename"] == "bracket.step")
        self.assertEqual(step["sha256"], hashlib.sha256(b"STEP").hexdigest())
        self.assertEqual((step["size"], step["uri"]), (4, "/handoffs/REV-A/run-01/bracket.step"))
        self.assertEqual((step["iteration_id"], step["raw_script_path"]), ("REV-A/run-01", "scripts/bracket.py"))
        self.assertEqual(self.registered[0][1], ["bracket.step", "scripts/bracket.py"])

    def test_missing_empty_or_wrong_files_block_publishing(self):
        cases = [
            ({}, {"files": ["bracket.step", "gone.step"]}, "gone.step: missing"),
            ({"bracket.step": b""}, {}, "bracket.step: empty"),
            ({}, {"files": [{"filename": "bracket.step", "sha256": "0" * 64}]}, "SHA-256 differs"),
            ({}, {"files": [{"filename": "bracket.step", "raw_script_path": "nope.py"}]}, "nope.py is missing"),
            ({}, {"files": [{"filename": "far.step", "uri": "https://example.com/far.step"}]}, "far.step: missing"),
            ({"bracket.step.crdownload": b"x"}, {}, "Still being written"),
            ({}, {"commit_sha": None}, "commit_sha"),
        ]
        for i, (files, meta, expected) in enumerate(cases):
            with self.subTest(expected):
                self.bundle(f"bad-{i}", {"bracket.step": b"STEP", "scripts/bracket.py": b"x", **files}, meta)
                with self.assertRaisesRegex(handoffs.HandoffError, expected):
                    self.publish(f"bad-{i}")
        self.assertEqual((self.rows, self.registered), ({}, []))

    def test_republish_is_a_noop_and_changed_content_is_refused(self):
        folder = self.bundle(meta={"files": [{"filename": "bracket.step", "size_bytes": 4}]})
        first = self.publish()
        again = self.publish()
        self.assertTrue(again["already_published"])
        self.assertEqual((again["id"], len(self.registered)), (first["id"], 1))
        before = read(folder, "manifest.json")
        with open(os.path.join(folder, "bracket.step"), "wb") as f:
            f.write(b"NEW GEOMETRY")
        with self.assertRaises(handoffs.HandoffError) as caught:
            self.publish()
        self.assertTrue(caught.exception.conflict)
        self.assertEqual(read(folder, "manifest.json"), before)
        self.assertFalse(handoffs.verify(self.rows[("REV-A", "run-01")])["intact"])

    def test_release_file_and_agents_own_manifest_are_kept(self):
        self.bundle(
            files={"bracket.step": b"STEP", "bracket.py": b"x", "manifest.json": b'{"made_by": "chatgpt"}'},
            meta={"files": [{"filename": "big.step", "uri": "https://example.com/big.step", "sha256": "a" * 64, "size_bytes": 9}]},
        )
        row = self.publish()
        by_name = {a["name"]: a for a in row["artifacts"]}
        self.assertEqual(by_name["big.step"]["storage"], "external")
        self.assertIn("source_manifest.json", by_name)
        self.assertEqual(handoffs.verify(row)["external_not_checked"], 1)

    def test_drop_zone_waits_for_a_quiet_folder_and_unpacks_zips(self):
        seen, tried = {}, {}
        folder = self.bundle()
        self.assertEqual(handoffs.scan_once(seen, tried), [])  # first sighting: may still be copying
        with open(os.path.join(folder, "more.txt"), "w") as f:
            f.write("late file")
        self.assertEqual(handoffs.scan_once(seen, tried), [])
        self.assertEqual(handoffs.scan_once(seen, tried), [("REV-A", "run-01")])
        self.assertEqual(handoffs.scan_once(seen, tried), [])

        with zipfile.ZipFile(os.path.join(self.root, "REV-A", "run-02.zip"), "w") as z:
            z.writestr("export/handoff.json", json.dumps(META))
            z.writestr("export/bracket.step", "STEP2")
        found = [r for _ in range(5) for r in handoffs.scan_once(seen, tried)]
        self.assertEqual(found, [("REV-A", "run-02")])
        self.assertEqual({a["name"] for a in self.publish("run-02")["artifacts"]}, {"bracket.step", "run-02.zip"})

    def test_folder_names_cannot_escape(self):
        for bad in ("..", "../x", "a/b", "", ".hidden"):
            with self.assertRaises(handoffs.HandoffError):
                handoffs.run_dir(bad, "run")

    def test_new_files_under_the_same_text_are_not_a_duplicate(self):
        one = auditor.compute_content_hash("t", "s", [], {"files": ["a.step"], "artifacts": [{"sha256": "1"}]})
        two = auditor.compute_content_hash("t", "s", [], {"files": ["a.step"], "artifacts": [{"sha256": "2"}]})
        self.assertNotEqual(one, two)


if __name__ == "__main__":
    unittest.main()
