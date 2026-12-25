"""The daily count of Gemini requests: stored, reset with Google, never passed. No network: the model is a fake."""
import os
import sys
import threading
import unittest
from datetime import datetime, timezone
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi import HTTPException  # noqa: E402
from sqlalchemy.exc import OperationalError  # noqa: E402

import auditor  # noqa: E402
import main  # noqa: E402
import quota  # noqa: E402
from test_audit_gating import GOOD_REPLY, FakeAPIError, counts, fake_client, run  # noqa: E402

URL = os.getenv("MERLIN_TEST_DATABASE_URL", "")
utc = lambda *a: datetime(*a, tzinfo=timezone.utc)  # noqa: E731
LATER = FakeAPIError(429, "quota", {"retry-after": "600"})
SOON = FakeAPIError(429, "quota", {"retry-after": "3"})


class DayTests(unittest.TestCase):
    def test_the_day_turns_at_pacific_midnight_all_year(self):
        for before, after in ((utc(2026, 12, 22, 7, 59), utc(2026, 12, 22, 8)), (utc(2026, 7, 1, 6, 59), utc(2026, 7, 1, 7))):
            self.assertNotEqual(quota._pacific_day(before), quota._pacific_day(after))
            self.assertEqual(quota.next_daily_reset(before), after)
            self.assertEqual(quota.seconds_until_daily_reset(before), 60)

    def test_days_with_a_clock_change(self):
        self.assertEqual(quota.seconds_until_daily_reset(utc(2026, 3, 8, 8)), 23 * 3600)
        self.assertEqual(quota.seconds_until_daily_reset(utc(2026, 11, 1, 7)), 25 * 3600)


class CapTests(unittest.TestCase):
    def setUp(self):
        self.counts = counts()
        self.restart()
        self.chain = [quota.ModelChoice("primary", vision=True), quota.ModelChoice("second", vision=False)]
        caps = mock.patch.dict(quota.DAILY_CAPS, {"primary": 3, "second": 2}, clear=True)
        caps.start()
        self.addCleanup(caps.stop)

    def restart(self):
        quota.budget = quota.ModelBudget(self.counts)  # what a new process starts with: only the database is left

    def audit(self, *script):
        client, calls = fake_client(script)
        try:
            with mock.patch.object(auditor, "gemini_client", client), mock.patch.object(auditor.asyncio, "sleep", mock.AsyncMock()):
                run(auditor._call_audit_chain(self.chain, "sys", "{}", [], "t"))
        except quota.QuotaDeferred as exc:
            self.reason = exc.reason
        return [c["model"] for c in calls.calls]

    def used(self):
        return {m["model"]: (m["calls_today"], m["failed_today"]) for m in quota.budget.snapshot(self.chain)}

    def test_a_restart_keeps_the_count(self):
        sent = []
        for _ in range(8):
            sent += self.audit(GOOD_REPLY)
            self.restart()
        self.assertEqual(sent, ["primary"] * 3 + ["second"] * 2)
        self.assertIn("The hub's safety limit is reached for primary: 3 requests a day, until midnight in California. The hub's safety limit is reached for second: 2 requests a day", self.reason)

    def test_failures_and_retries_count(self):
        self.assertEqual(self.audit(SOON, SOON, GOOD_REPLY), ["primary", "primary", "second"])
        self.assertEqual(self.used(), {"primary": (2, 2), "second": (1, 0)})
        self.restart()
        self.assertEqual(self.audit(FakeAPIError(401, "bad key"), GOOD_REPLY), ["primary", "second"])
        self.assertEqual(self.used()["primary"], (3, 3))

    def test_a_retry_never_passes_the_cap(self):
        self.audit(GOOD_REPLY), self.audit(GOOD_REPLY)
        self.assertEqual(self.audit(SOON, GOOD_REPLY), ["primary", "second"])  # the third request failed; a retry would be the fourth
        self.assertEqual(self.used()["primary"], (3, 1))

    def test_a_new_day_starts_at_zero(self):
        with mock.patch.object(quota, "_pacific_day", return_value="2026-12-21"):
            [self.audit(GOOD_REPLY) for _ in range(5)]
            self.assertEqual(quota.budget.usable(self.chain), [])
        with mock.patch.object(quota, "_pacific_day", return_value="2026-12-22"):
            self.assertEqual((self.used()["primary"], self.audit(GOOD_REPLY)), ((0, 0), ["primary"]))

    def test_every_gemini_model_has_a_cap(self):
        self.assertEqual(quota.cap_of(quota.ModelChoice("brand-new", vision=False)), quota.DEFAULT_DAILY_CAP)
        self.assertIsNone(quota.cap_of(quota.ModelChoice("gemma4:e2b", vision=True, local=True)))
        with mock.patch.dict(quota.DAILY_CAPS, {"primary": 0}):
            self.assertEqual(self.audit(GOOD_REPLY), ["second"])

    def test_an_audit_waits_when_the_rest_is_for_spoken_questions(self):
        with mock.patch.object(self.counts, "left_for_audits", return_value=0):
            self.assertEqual(self.audit(GOOD_REPLY), [])
            self.assertIn("kept for your spoken questions", self.reason)
            self.assertGreater(quota.budget.next_available_in(self.chain), 0)
            aloud = [quota.replace(m, spoken=True) for m in self.chain]
            paid = [quota.ModelChoice("primary", vision=True, paid=True)]
            self.assertEqual((quota.budget.usable(aloud), quota.budget.usable(paid)), (aloud, paid))

    def test_nothing_is_sent_when_the_count_is_unreachable(self):
        for broken in ("on", "take"):
            with mock.patch.object(self.counts, broken, side_effect=OperationalError("x", {}, Exception("down"))):
                self.assertEqual(self.audit(GOOD_REPLY), [])
            self.assertIn("nothing was sent", self.reason)

    def press(self):
        entry = {"id": "e1", "deleted_at": None, "audit_route": ""}
        with mock.patch.object(main, "get_submission", return_value=entry), mock.patch.object(main, "_free_chain", return_value=self.chain), mock.patch.object(
            auditor, "audit_stored", mock.AsyncMock()
        ) as started, mock.patch.object(auditor, "paid_client", None):
            try:
                return run(main.api_run_audit("e1", None)), started.call_count
            except HTTPException as exc:
                return exc, started.call_count
            finally:
                auditor.IN_FLIGHT.clear()

    def test_the_button_says_which_cap_is_reached(self):
        self.assertEqual(self.press()[0]["notice"], "")
        [self.audit(GOOD_REPLY) for _ in range(3)]
        answer, started = self.press()
        self.assertEqual((answer["notice"], started), ("The hub's safety limit is reached for primary: 3 requests a day, until midnight in California. This audit uses second.", 1))
        [self.audit(GOOD_REPLY) for _ in range(2)]
        refused, started = self.press()
        self.assertEqual((refused.status_code, started), (429, 0))  # and the entry is left as it was
        self.assertIn("The hub's safety limit is reached for second: 2 requests a day", refused.detail["message"])
        late = (datetime.fromisoformat(refused.detail["again_at"]) - quota.next_daily_reset()).total_seconds()
        self.assertTrue(0 <= late < 5, late)

    def test_the_button_starts_nothing_without_the_count(self):
        with mock.patch.object(self.counts, "on", side_effect=OperationalError("x", {}, Exception("down"))):
            refused, started = self.press()
        self.assertEqual((refused.status_code, started), (503, 0))


@unittest.skipUnless(URL and URL == os.getenv("DATABASE_URL"), "needs a throwaway database")
class PostgresTests(unittest.TestCase):
    def test_audits_at_the_same_time_share_one_cap(self):
        import db
        import usage

        db.init_db()
        with db.engine.begin() as conn:
            conn.execute(db.text("TRUNCATE model_calls"))
        got, c = [], usage.Counts()
        crowd = [threading.Thread(target=lambda: got.append(c.take("2026-12-22", "m", 20))) for _ in range(60)]
        [t.start() for t in crowd], [t.join() for t in crowd]
        self.assertEqual((got.count(True), c.on("2026-12-22")), (20, {"m": (20, 0)}))


if __name__ == "__main__":
    unittest.main()
