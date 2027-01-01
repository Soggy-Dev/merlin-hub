"""Files that an entry names but doesn't have, and entries with numbers that are no JSON.
The part with a database is skipped unless MERLIN_TEST_DATABASE_URL and DATABASE_URL both name the same throwaway Postgres; its tables are emptied."""
import asyncio
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import auditor  # noqa: E402
import big_files  # noqa: E402
import db  # noqa: E402
import main  # noqa: E402
import missing  # noqa: E402

URL = os.getenv("MERLIN_TEST_DATABASE_URL", "")


class NameTests(unittest.TestCase):
    def test_names(self):
        for text, names in (
            ("CAD: vertex/hub/Hub_V6.step. See C:\\cad\\wing.STL", ["Hub_V6.step", "wing.STL"]),
            ("Files: /mnt/data/kit.zip, `Pitch hub v3.blend` and a.step/b.step", ["kit.zip", "Pitch hub v3.blend", "a.step", "b.step"]),
            ("kit.zip/cad/wing.3mf", ["kit.zip", "wing.3mf"]),
            ("Built with Three.js and Node.js at 3 p.m., 5 a.m. on example.com", []),
            ("All *.py files, a .blend, .glb/.step, https://x.example/a/b.pdf, v1.2.3, e.g. this", []),
            ("hub.step twice: HUB.step", ["hub.step"]),
        ):
            self.assertEqual(missing.names_in(text), names, text)

    def test_types_without_a_name(self):
        for text, kinds in (
            ("Finished Blender, two STEP models, mounting DXF and PDF.", ["STEP file", "Blender file", "DXF file", "PDF file"]),
            ("Realistic Blender model of a sensor.", ["Blender file"]),
            ("Five ZIP archives, STL kits.", ["STL file", "ZIP file"]),
            ("Checked against the maker's own STEP. The next step files a claim.", []),
            ("Render in Blender took 4 min. No STEP file was made.", []),
            ("The STEP files are attached there.", []),
            ("STEP files were read back: one solid each.", []),
        ):
            self.assertEqual(missing.kinds_in(text), kinds, text)

    def compare(self, summary, files=(), topic="ENGINEERING", **more):
        return missing.compare("T", summary, (), topic, [(f, "") for f in files], **more)

    def test_what_is_there_isn_t_missing(self):
        self.assertEqual(self.compare("Pitch hub v3.step and wing.stl", ["pitch_hub_v3.step"]), ["wing.stl"])
        self.assertEqual(self.compare("Finished STEP model and Blender file.", ["x.stp"]), ["Blender file"])
        self.assertEqual(self.compare("The STEP file is hub.step."), ["hub.step"])  # named once, said once
        self.assertEqual(self.compare("hub.step", elsewhere=lambda: {"hubstep"}), [])
        self.assertEqual(self.compare("Changed backend/main.py and kit.zip", topic="SOFTWARE"), ["kit.zip"])
        self.assertEqual(self.compare("Done.", ["a.step"], never_came=["a.step", "b.step"]), ["b.step"])

    def test_every_sender_hears_how_to_add_them(self):
        self.assertEqual(missing.note("e1", [], "CLAUDE"), "")
        for agent, here, way in (("CLAUDE", False, "request_upload"), ("CHATGPT", False, "'attachments'"), ("CODEX", True, "file_paths")):
            said = missing.note("e1", ["a.step", "Blender file"], agent, here)
            for part in (way, "e1", "a.step, a Blender file", "is saved", ".blend"):
                self.assertIn(part, said)

    def test_the_upload_tool_names_no_limit(self):
        said = main.mcp_tools.UPLOAD_TOOL["description"]
        self.assertIn("Every file type works", said)
        self.assertNotIn("Allowed", said)
        for ext in (".blend", ".step", ".stl", ".zip"):
            self.assertIn(ext, said)
        self.assertEqual(big_files.clean_name("a.never-heard-of"), "a.never-heard-of")


class OneByOneTests(unittest.TestCase):
    def setUp(self):
        auditor._missed.clear()
        self.addCleanup(auditor._missed.clear)

    def go(self, ids, bad=(), away=()):
        seen = []

        async def work(r):
            seen.append(r["id"])
            if r["id"] in bad:
                raise ValueError("odd entry")
            return r["id"] not in away

        done = asyncio.run(auditor._one_by_one([{"id": i} for i in ids], work, "sorting"))
        return done, "".join(seen)

    def test_a_bad_entry_stops_nobody_else(self):
        self.assertEqual(self.go("abcdef", bad="ad"), (4, "abcdef"))

    def test_when_the_model_is_away_it_stops_and_the_same_few_never_block_the_rest(self):
        self.assertEqual(self.go("abcdef", bad="abc"), (0, "abc"))
        self.assertEqual(self.go("abcdef", bad="abc"), (3, "defabc"))

    def test_trouble_with_sorting_does_not_stop_rating(self):
        rated = []

        async def rate(r):
            rated.append(r["id"])
            return True

        def broken():
            raise RuntimeError("x")

        with mock.patch.object(auditor, "list_unsorted", broken), mock.patch.object(auditor, "list_unrated", lambda: [{"id": "a"}]), mock.patch.object(auditor, "rate_entry", rate):
            asyncio.run(auditor.sort_later_once())
        self.assertEqual(rated, ["a"])


class NumberTests(unittest.TestCase):
    def test_what_is_no_json_becomes_empty(self):
        self.assertEqual(json.loads(db._json({"a": [float("nan"), 1.5, {"b": (float("inf"), "NaN")}]})), {"a": [None, 1.5, {"b": [None, "NaN"]}]})


@unittest.skipUnless(URL and URL == os.getenv("DATABASE_URL"), "needs a throwaway database")
class StoredNumberTests(unittest.TestCase):
    def setUp(self):
        db.init_db()
        self.sql("TRUNCATE submissions, handoffs, replies, uploads, export_topics")
        for i in "abc":
            db.save_submission({"id": i, "source_agent": "CLAUDE", "domain": "GENERAL", "title": i, "content_hash": i, "context": {"division_by": "keywords"}})

    def sql(self, text, **values):
        with db.engine.begin() as conn:
            out = conn.execute(db.text(text), values)
            return out.all() if out.returns_rows else None

    def test_an_entry_with_invalid_numbers_is_sorted_with_the_rest(self):
        self.sql("UPDATE submissions SET context_json = :c WHERE id = 'b'", c='{"n": NaN, "text": "says NaN", "division_by": "keywords"}')
        self.assertEqual({r["id"] for r in db.list_unsorted()}, set("abc"))
        db.init_db()  # the next start mends it
        self.assertEqual(self.sql("SELECT context_json::jsonb ->> 'text', context_json::jsonb -> 'n' FROM submissions WHERE id = 'b'"), [("says NaN", None)])
        db.set_topic("b", "SOFTWARE", "local model")
        self.assertEqual({r["id"] for r in db.list_unsorted()}, set("ac"))

    def test_an_entry_that_can_t_be_read_is_left_out_alone(self):
        self.sql("UPDATE submissions SET context_json = '{broken', metrics_json = '[broken' WHERE id = 'b'")
        db.init_db()
        self.assertEqual({r["id"] for r in db.list_submissions()}, set("ac"))
        self.assertEqual({r["id"] for r in db.list_unsorted()}, set("ac"))

    def test_numbers_are_mended_on_the_way_in(self):
        db.save_submission({"id": "d", "source_agent": "CLAUDE", "title": "d", "content_hash": "d", "metrics": [{"label": "x", "value": float("nan")}], "context": {"head": [{"y": float("inf")}]}})
        self.assertEqual(self.sql("SELECT metrics_json::jsonb -> 0 ->> 'value', context_json::jsonb #>> '{head,0,y}' FROM submissions WHERE id = 'd'"), [(None, None)])


if __name__ == "__main__":
    unittest.main()
