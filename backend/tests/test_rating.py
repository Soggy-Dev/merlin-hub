"""Ratings, titles and previews. Run with the other tests: docker compose exec backend python -m unittest discover -s tests -v"""
import asyncio
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DATABASE_URL", "postgresql://unused:unused@localhost:5432/unused")

import auditor  # noqa: E402
import rating  # noqa: E402

ENTRY = {"id": "e1", "source_agent": "CLAUDE", "title": "Wing fillet run (2026-12-21)", "summary": "Lift rose by 4%. Drag did not change.", "audit_status": "AUDIT_DEFERRED", "domain": "ENGINEERING", "executive_summary": ""}


class RuleTests(unittest.TestCase):
    def test_sure_cases(self):
        self.assertEqual(rating.by_rule({"is_test": True, "audit_status": "DISCREPANCY_FOUND"}), "noise")
        self.assertEqual(rating.by_rule({"audit_status": "MISMATCH_DETECTED"}), "needs_you")
        self.assertEqual(rating.by_rule({"audit_status": "AUDIT_SKIPPED", "executive_summary": "duplicate of #1: archived"}), "noise")
        self.assertEqual(rating.by_rule({"audit_status": "VERIFIED"}), "")

    def test_titles_are_short_and_whole(self):
        for text, fallback, want in (
            ("Vertex R4 CFD Results", "x", "Vertex R4 CFD Results"),
            ("", "Private designs removed from public branch; old commits still open (20261221-CLEAN1)", "Private designs removed from public branch"),
            ("Launcher and startup animation finished and working today", "x", "Launcher and startup animation finished"),
            ("", "Vertex_R5B: twelve things that were changed today", "Vertex R5B"),
            ("", "", "Untitled"),
        ):
            got = rating.short_title(text, fallback)
            self.assertEqual(got, want)
            self.assertLessEqual(len(got.split()), rating.TITLE_WORDS)

    def test_a_preview_is_a_whole_sentence_or_nothing(self):
        self.assertEqual(rating.one_sentence("", ENTRY["summary"]), "Lift rose by 4%.")
        self.assertEqual(rating.one_sentence("It works", ""), "It works.")
        self.assertEqual(rating.one_sentence("word " * 60, "word " * 60), "")

    def test_needs_you_must_say_what_is_open(self):
        self.assertEqual(rating.read({"rating": "needs you", "open": ""}, ENTRY)[0], "result")
        self.assertEqual(rating.read({"rating": "needs you", "open": "Approve the mesh"}, ENTRY)[0], "needs_you")
        self.assertIsNone(rating.read({"rating": "urgent"}, ENTRY)[0])

    def test_unfinished_work_does_not_wait_for_the_owner(self):
        entry = {"title": "Globe", "summary": ""}
        for text, want in (("The globe is not yet built", "result"), ("Commit awaits approval", "needs_you"), ("Decide which wing to print", "needs_you"), ("Supplier payment remains manual", "needs_you")):
            self.assertEqual(rating.read({"rating": "needs_you", "open": text}, entry)[0], want)
        self.assertEqual(rating.read({"rating": "needs_you", "open": "Commit awaits  approval"}, entry)[3], "Commit awaits approval")
        self.assertEqual(rating.read({"rating": "noise", "open": "Commit awaits approval"}, entry)[3], "")


class RateEntryTests(unittest.TestCase):
    def rate(self, reply, entry=ENTRY, corrections=()):
        stored, asked = [], []

        async def create(**kwargs):
            asked.append(kwargs)
            if isinstance(reply, Exception):
                raise reply
            return types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(content=reply))])

        client = types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))
        save = lambda sub_id, value, by, title, line, asks: stored.append((value, by, title, line)) or {**entry, "rating": value}  # noqa: E731
        with mock.patch.object(auditor, "ollama_client", client), mock.patch.object(auditor, "set_rating", save), mock.patch.object(auditor, "list_corrections", lambda: list(corrections)):
            done = asyncio.run(auditor.rate_entry(entry))
        return done, stored, asked

    def test_the_model_rates(self):
        done, stored, _ = self.rate('{"open": "", "rating": "noise", "title": "Wing fillet run", "line": "Lift rose by 4%."}')
        self.assertTrue(done)
        self.assertEqual(stored, [("noise", "gemma", "Wing fillet run", "Lift rose by 4%.")])

    def test_a_problem_is_never_hidden(self):
        _, stored, _ = self.rate('{"rating": "noise", "title": "a b", "line": ""}', {**ENTRY, "audit_status": "DISCREPANCY_FOUND"})
        self.assertEqual(stored[0][:2], ("needs_you", "rule"))

    def test_a_test_is_not_sent_to_the_model(self):
        _, stored, asked = self.rate("{}", {**ENTRY, "is_test": True})
        self.assertEqual((stored[0][0], asked), ("noise", []))

    def test_without_the_model_it_stays_unrated(self):
        self.assertEqual(self.rate(ConnectionError("away"))[:2], (False, []))

    def test_an_unreadable_answer_is_a_result(self):
        self.assertEqual(self.rate("I think it is fine")[1][0], ("result", "gemma", "Wing fillet run", "Lift rose by 4%."))

    def test_corrections_reach_the_model(self):
        _, _, asked = self.rate('{"rating": "result"}', corrections=[{"title": 'Daily "status"', "rating": "noise"}])
        self.assertIn('"Daily \\"status\\"": noise', asked[0]["messages"][0]["content"])


if __name__ == "__main__":
    unittest.main()
