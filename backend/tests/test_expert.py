"""Expert: one public article and one question, five times a day. No network: the article and the model are stand-ins."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi import HTTPException  # noqa: E402
from pydantic import ValidationError  # noqa: E402

import auditor  # noqa: E402
import expert  # noqa: E402
import fake_router  # noqa: E402
import main  # noqa: E402
import public_page  # noqa: E402
import quota  # noqa: E402
from test_audit_gating import counts, fake_client, run  # noqa: E402

STORY = {"title": "Demo drone", "site": "Demo Wire", "day": "2026-12-22", "text": "The drone flew 48 miles. " * 30, "url": "https://wire.example/2", "why": ""}


class ExpertTests(unittest.TestCase):
    def setUp(self):
        self.router = fake_router.use(self)
        self.client, self.sent = fake_client(['{"answer": "It flew 48 miles."}'] * 9)
        for what, name, new in ((auditor, "gemini_client", self.client), (quota, "budget", quota.ModelBudget(counts())), (main, "INGEST_SECRET", "s" * 40)):
            p = mock.patch.object(what, name, new)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(public_page, "article", return_value=dict(STORY))
        self.page = p.start()
        self.addCleanup(p.stop)

    def ask(self, question="What happened?", secret="s" * 40, **more):
        return run(main.api_expert(main.ExpertRequest(url="https://wire.example/2", question=question, **more), secret))

    def test_the_article_and_the_question_and_nothing_else(self):
        self.assertEqual(self.ask()["answer"], "It flew 48 miles.")
        sent = str(self.sent.calls)
        self.assertIn("What happened?", sent)
        self.assertIn("48 miles", sent)
        for field in ({"entry": "x"}, {"notes": "x"}, {"history": ["x"]}):
            with self.assertRaises(ValidationError):
                main.ExpertRequest(url="https://a.example", question="ok then", **field)

    def test_five_a_day(self):
        for _ in range(expert.PER_DAY):
            self.ask()
        with self.assertRaises(HTTPException) as e:
            self.ask()
        self.assertEqual(e.exception.status_code, 429)
        self.assertEqual(len(self.sent.calls), expert.PER_DAY)

    def test_nothing_is_sent_or_counted_when_the_article_does_not_load(self):
        self.page.side_effect = public_page.NotRead("it’s behind a paywall")
        with self.assertRaises(HTTPException) as e:
            self.ask()
        self.assertEqual(e.exception.status_code, 422)
        self.assertIn("paywall", e.exception.detail)
        self.assertEqual(self.sent.calls, [])
        self.page.side_effect = None
        for _ in range(expert.PER_DAY):
            self.ask()

    def test_the_models_own_cap_holds(self):
        with mock.patch.dict(quota.DAILY_CAPS, {auditor.GEMINI_MODEL: 1}), mock.patch.object(quota, "FALLBACK_MODELS", []):
            self.ask()
            with self.assertRaises(HTTPException) as e:
                self.ask()
        self.assertEqual(e.exception.status_code, 429)
        self.assertEqual(len(self.sent.calls), 1)

    def test_only_with_the_secret(self):
        for wrong in (None, "", "x" * 40):
            with self.assertRaises(HTTPException) as e:
                self.ask(secret=wrong)
            self.assertIn(e.exception.status_code, (401, 403))
        self.assertEqual(self.sent.calls, [])

    def test_the_gateway_does_not_know_it(self):
        file = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "gateway", "templates", "default.conf.template")
        if not os.path.exists(file):
            self.skipTest("the gateway's file isn't in this container")
        self.assertNotIn("expert", open(file, encoding="utf-8").read())


class GeneralTests(ExpertTests):
    """A general question to Merlin on the free key."""

    def ask(self, question="Why is the sky blue?", secret="s" * 40, **more):
        return run(main.api_general(main.GeneralRequest(question=question, **more), secret))

    def refused(self, code, **more):
        with self.assertRaises(HTTPException) as e:
            self.ask(**more)
        self.assertEqual(e.exception.status_code, code)

    def test_the_article_and_the_question_and_nothing_else(self):
        self.assertEqual(self.ask()["said"], "It flew 48 miles.")
        self.assertIn("Why is the sky blue?", str(self.sent.calls))
        self.assertEqual(self.router.dlp()[0]["destination"], "gemini_free")
        self.assertEqual(self.router.dlp()[0]["text"], "Why is the sky blue?")
        for field in ({"entry": "x"}, {"notes": "x"}, {"before": ["x"]}):
            with self.assertRaises(ValidationError):
                main.GeneralRequest(question="ok then", **field)

    def test_five_a_day(self):
        with mock.patch.object(expert, "GENERAL_PER_DAY", 2):
            self.ask(), self.ask()
            self.refused(429)
        self.assertEqual(len(self.sent.calls), 2)

    def test_nothing_is_sent_or_counted_when_the_article_does_not_load(self):
        """What DLP holds back is neither sent nor counted, and without the router nothing goes."""
        for kind in ("secret", "finance", "export", "cad"):
            self.router.kinds = [kind]
            self.refused(422)
        self.router.kinds, self.router.away = [], True
        self.refused(422)
        self.assertEqual(self.sent.calls, [])

    def test_the_models_own_cap_holds(self):
        with mock.patch.dict(quota.DAILY_CAPS, {auditor.GEMINI_MODEL: 1}), mock.patch.object(quota, "FALLBACK_MODELS", []):
            self.ask()
            self.refused(429)
        self.assertEqual(len(self.sent.calls), 1)

    def test_never_the_paid_key(self):
        paid, spent = fake_client(['{"answer": "x"}'])
        with mock.patch.object(auditor, "paid_client", paid), mock.patch.object(auditor, "gemini_client", None):
            self.refused(503)
        self.assertEqual(spent.calls, [])

    def test_the_gateway_does_not_know_it(self):
        file = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "gateway", "templates", "default.conf.template")
        if not os.path.exists(file):
            self.skipTest("the gateway's file isn't in this container")
        self.assertNotIn("general", open(file, encoding="utf-8").read())


if __name__ == "__main__":
    unittest.main()
