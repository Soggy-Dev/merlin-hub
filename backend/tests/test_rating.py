"""Ratings, titles and previews. Run with the other tests: docker compose exec backend python -m unittest discover -s tests -v"""
import asyncio
import json
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DATABASE_URL", "postgresql://unused:unused@localhost:5432/unused")

import auditor  # noqa: E402
import rating  # noqa: E402

ENTRY = {"id": "e1", "source_agent": "CLAUDE", "title": "Wing fillet run (2026-12-21)", "summary": "Lift rose by 4%. Drag did not change.", "audit_status": "AUDIT_DEFERRED", "domain": "ENGINEERING", "executive_summary": "", "created_at": "2026-12-21T10:00:00+00:00"}
PAY = {**ENTRY, "title": "Printer order", "summary": "The printer order is ready. Supplier payment remains manual."}
ASK = {"type": "result", "open": "money", "quote": "Supplier payment remains manual", "do": "Pay the supplier"}


class RuleTests(unittest.TestCase):
    def test_sure_cases(self):
        self.assertEqual(rating.by_rule({"is_test": True, "audit_status": "DISCREPANCY_FOUND"}), "noise")
        self.assertEqual(rating.by_rule({"audit_status": "MISMATCH_DETECTED"}), "")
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

    def test_a_preview_is_whole_sentences_or_nothing(self):
        self.assertEqual(rating.plain_lines("", ENTRY["summary"]), "Lift rose by 4%. Drag did not change.")
        self.assertEqual(rating.plain_lines("It works", ""), "It works.")
        self.assertEqual(rating.plain_lines("Short one. " + "Word " * 60, ""), "Short one.")
        self.assertEqual(rating.plain_lines("word " * 60, "word " * 60), "")

    def test_needs_you_has_to_be_earned(self):
        self.assertEqual(rating.read(ASK, PAY)[0], "needs_you")
        self.assertEqual(rating.read(ASK, PAY)[3:], ("Pay the supplier.", "Something has to be paid, ordered or signed: “Supplier payment remains manual”"))
        for change in ({"open": "nothing"}, {"open": "urgent"}, {"do": ""}, {"quote": ""}, {"quote": "You must sign the lease today"}, {"open": "choice", "do": "Verify the supplier"}, {"open": "account"}, {"open": "fault"}, {"do": "Export the wing tables"}):
            value, _, _, asks, why = rating.read({**ASK, **change}, PAY)
            self.assertEqual((value, asks), ("result", ""), change)
            self.assertTrue(why)
        self.assertEqual(rating.read({**ASK, "type": "noise"}, PAY)[0], "noise")
        self.assertIsNone(rating.read({"type": "urgent"}, PAY)[0])

    def test_an_old_question_lapses_when_the_work_goes_on(self):
        later = [{**ENTRY, "id": str(i)} for i in range(rating.WENT_ON)]
        self.assertIn("went on", rating.went_on(ENTRY, rating.OPEN["approval"], later))
        self.assertEqual(rating.went_on(ENTRY, rating.OPEN["approval"], later[1:]), "")
        self.assertEqual(rating.went_on(ENTRY, rating.OPEN["money"], later), "")
        self.assertEqual(rating.went_on({**ENTRY, "source_agent": "CHATGPT"}, rating.OPEN["approval"], later), "")

    def test_related_entries_share_rare_words(self):
        later = [{**ENTRY, "title": "Music", "summary": "The harp plays."}, {**ENTRY, "title": "Paid the supplier", "summary": "The printer is paid."}]
        self.assertEqual(rating.related(PAY, later)[0]["title"], "Paid the supplier")


class RateEntryTests(unittest.TestCase):
    def rate(self, reply, entry=ENTRY, corrections=(), later=(), second=None):
        stored, asked = [], []

        async def create(**kwargs):
            asked.append(kwargs)
            if isinstance(reply, Exception):
                raise reply
            return types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(content=second if len(asked) > 1 else reply))])

        client = types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))
        save = lambda sub_id, value, by, title, line, asks, why: stored.append((value, by, title, line)) or {**entry, "rating": value}  # noqa: E731
        with mock.patch.object(auditor, "ollama_client", client), mock.patch.object(auditor, "set_rating", save), mock.patch.object(auditor, "list_corrections", lambda: list(corrections)), mock.patch.object(auditor, "list_later", lambda entry: list(later)):
            done = asyncio.run(auditor.rate_entry(entry))
        return done, stored, asked

    def test_the_model_rates(self):
        done, stored, _ = self.rate('{"open": "nothing", "type": "noise", "title": "Wing fillet run", "line": "Lift rose by 4%."}')
        self.assertTrue(done)
        self.assertEqual(stored, [("noise", "gemma", "Wing fillet run", "Lift rose by 4%.")])

    def test_a_wrong_claim_gets_one_second_try(self):
        for second, want in ((json.dumps(ASK), "needs_you"), (json.dumps({**ASK, "open": "nothing"}), "result"), (json.dumps({**ASK, "open": "account"}), "result"), ("no idea", "result")):
            _, stored, asked = self.rate(json.dumps({**ASK, "open": "account"}), PAY, second=second)
            self.assertEqual((stored[0][0], len(asked)), (want, 2), second)
            self.assertIn("That is not right", asked[1]["messages"][1]["content"])

    def test_a_fault_in_the_shop_is_asked_by_itself(self):
        shop = {**ENTRY, "title": "Catalog", "summary": "The live listing displays a blank colour."}
        seen = {"seen": True, "quote": "The live listing displays a blank colour", "do": "Fix the blank colour"}
        for second, want in ((seen, "needs_you"), ({**seen, "seen": False}, "result"), ({**seen, "quote": "The price is wrong"}, "result")):
            _, stored, asked = self.rate('{"type": "result", "open": "nothing"}', shop, second=json.dumps(second))
            self.assertEqual((stored[0][0], len(asked)), (want, 2), second)
        self.assertEqual(len(self.rate('{"type": "result", "open": "nothing"}')[2]), 1)

    def test_a_problem_is_never_hidden(self):
        _, stored, _ = self.rate('{"type": "noise", "title": "a b", "line": ""}', {**ENTRY, "audit_status": "DISCREPANCY_FOUND"})
        self.assertEqual(stored[0][:2], ("result", "gemma"))

    def test_a_later_entry_settles_a_request(self):
        later = [{**ENTRY, "id": "e2", "title": "Paid the supplier", "summary": "The printer order is paid.", "short_title": "Supplier paid", "created_at": "2026-12-22T10:00:00+00:00"}]
        for second, want in (('{"by": 1, "still_open": false}', "result"), ('{"by": 0, "still_open": true}', "needs_you"), ('{"by": 7, "still_open": false}', "needs_you"), ("no idea", "needs_you")):
            self.assertEqual(self.rate(json.dumps(ASK), PAY, later=later, second=second)[1][0][0], want, second)

    def test_a_test_is_not_sent_to_the_model(self):
        _, stored, asked = self.rate("{}", {**ENTRY, "is_test": True})
        self.assertEqual((stored[0][0], asked), ("noise", []))

    def test_without_the_model_it_stays_unrated(self):
        self.assertEqual(self.rate(ConnectionError("away"))[:2], (False, []))

    def test_an_unreadable_answer_is_a_result(self):
        self.assertEqual(self.rate("I think it is fine")[1][0], ("result", "gemma", "Wing fillet run", "Lift rose by 4%. Drag did not change."))

    def test_corrections_reach_the_model(self):
        _, _, asked = self.rate('{"type": "result"}', corrections=[{"title": 'Daily "status"', "rating": "noise"}])
        self.assertIn('"Daily \\"status\\"": noise', asked[0]["messages"][0]["content"])


if __name__ == "__main__":
    unittest.main()
