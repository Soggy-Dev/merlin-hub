"""The trash and ratings in a real database. Skipped unless MERLIN_TEST_DATABASE_URL and DATABASE_URL both name the same throwaway Postgres; its tables are emptied."""
import os
import sys
import unittest
from datetime import timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
URL = os.getenv("MERLIN_TEST_DATABASE_URL", "")


@unittest.skipUnless(URL and URL == os.getenv("DATABASE_URL"), "needs a throwaway database")
class TrashTests(unittest.TestCase):
    def setUp(self):
        import db

        self.db = db
        db.init_db()
        db.init_db()  # a second start changes nothing
        with db.engine.begin() as conn:
            conn.execute(db.text("TRUNCATE submissions, handoffs"))

    def add(self, sub_id, **more):
        return self.db.save_submission({"id": sub_id, "source_agent": "CLAUDE", "domain": "ENGINEERING", "title": f"Entry {sub_id}", "audit_status": "VERIFIED", "content_hash": sub_id, **more})

    def ids(self, **how):
        return sorted(e["id"] for e in self.db.list_submissions(**how))

    def test_trash_and_restore(self):
        for i in ("a", "b", "c"):
            self.add(i)
        self.db.set_flags("a", is_baseline=True)
        self.assertEqual(sorted(self.db.change_many(["a", "b", "nope"], "trash")), ["a", "b"])
        self.assertEqual((self.ids(), self.ids(trashed=True)), (["c"], ["a", "b"]))
        self.assertEqual([h["id"] for h in self.db.get_recent_history_for_trends("ENGINEERING", "x", 5)], ["c"])  # out of every trend
        self.assertIsNone(self.db.find_duplicate("a", "x"))
        self.assertEqual(self.db.change_many(["a"], "archive"), [])  # nothing else happens to an entry in the trash
        self.assertEqual(self.db.change_many(["a"], "restore"), ["a"])
        self.assertEqual(self.ids(), ["a", "c"])
        self.assertFalse(self.db.get_submission("a")["is_baseline"])
        with self.assertRaises(ValueError):
            self.db.change_many(["a"], "delete")

    def test_only_old_trash_is_removed(self):
        self.add("old"), self.add("new")
        self.db.change_many(["old", "new"], "trash")
        with self.db.engine.begin() as conn:
            conn.execute(self.db.text("UPDATE submissions SET deleted_at = now() - :age WHERE id = 'old'"), {"age": timedelta(days=self.db.TRASH_DAYS, hours=1)})
        self.assertEqual(self.db.past_trash_time(), ["old"])

    def test_clear_tests(self):
        self.add("t1", is_test=True), self.add("t2", title="[TEST] x", archived=True), self.add("real")
        self.assertEqual(len(self.db.trash_tests()), 2)
        self.assertEqual((self.ids(), self.ids(trashed=True)), (["real"], ["t1", "t2"]))

    def test_the_owners_rating_is_final(self):
        self.assertEqual(self.add("t", is_test=True)["rating"], "noise")
        self.assertEqual(self.add("p", audit_status="DISCREPANCY_FOUND")["rating"], "")  # a remark by the auditor alone does not call the owner
        self.db.set_rating("p", "needs_you", "gemma", asks="Pay the printer.", why="Because")
        self.assertEqual([e["id"] for e in self.db.list_waiting()], ["p"])
        self.assertEqual(self.add("p", audit_status="VERIFIED")["rating"], "")  # a new audit found nothing: rate it again
        self.assertEqual([e["id"] for e in self.db.list_unrated()], ["p", "t"])
        self.db.set_rating("p", "noise", "you")
        self.assertEqual(self.db.set_rating("p", "result", "gemma", "Short", "Line.")["rating"], "noise")
        self.assertEqual(self.add("p", audit_status="DISCREPANCY_FOUND")["rating"], "noise")
        self.assertEqual(self.db.list_corrections(), [{"title": "Entry p", "rating": "noise"}])

    def test_moving_to_the_board(self):
        self.add("b")
        self.assertTrue(self.db.set_flags("b", on_board=True)["on_board"])
        self.assertTrue(self.add("b")["on_board"])  # an audit leaves it there

    def test_details_outlive_a_new_audit(self):
        self.add("d", details={"confidence": "high"})
        self.assertEqual(self.add("d")["details"], {"confidence": "high"})


if __name__ == "__main__":
    unittest.main()
