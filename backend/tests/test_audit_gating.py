"""
Run inside the backend container:  docker compose exec backend python -m unittest discover -s tests -v
No network, no database writes: the LLM clients and the DB layer are replaced with fakes.
"""
import asyncio
import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import httpx  # noqa: E402
import openai  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import auditor  # noqa: E402
import db  # noqa: E402
import quota  # noqa: E402
import usage  # noqa: E402


class FakeAPIError(Exception):
    def __init__(self, status_code, message, headers=None):
        super().__init__(f"Error code: {status_code} - {message}")
        self.status_code = status_code
        self.response = SimpleNamespace(status_code=status_code, headers=headers or {})


GOOD_REPLY = (
    '{"audit_status": "VERIFIED", "executive_summary": "ok", "metrics": [], "discrepancies": [],'
    ' "trends": [], "next_steps": [], "python_verification_code": "", "plotly_chart": null}'
)


class FakeCompletions:
    """Pops one scripted outcome per call: an Exception is raised, a string is returned as the reply."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.script.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=outcome))])


def fake_client(script):
    completions = FakeCompletions(script)
    return SimpleNamespace(chat=SimpleNamespace(completions=completions)), completions


def counts():
    """An empty count in memory: the tests never touch the real one, also when they run inside the live container."""
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    db.ModelCallRow.__table__.create(engine)
    return usage.Counts(engine)


def run(coro):
    return asyncio.run(coro)


class ClassificationTests(unittest.TestCase):
    def test_429_variants_are_quota_errors(self):
        self.assertTrue(quota.is_quota_error(FakeAPIError(429, "quota")))
        self.assertTrue(quota.is_quota_error(Exception("Error code: 429 - You exceeded your current quota")))
        self.assertTrue(quota.is_quota_error(Exception("RESOURCE_EXHAUSTED: try later")))
        self.assertFalse(quota.is_quota_error(FakeAPIError(400, "bad request")))

    def test_5xx_is_transient_not_quota(self):
        exc = FakeAPIError(503, "This model is currently overloaded")
        self.assertTrue(quota.is_transient_provider_error(exc))
        self.assertFalse(quota.is_quota_error(exc))

    def test_timeouts_and_dropped_connections_are_transient(self):
        request = httpx.Request("POST", "https://example.com")
        for exc in (
            openai.APITimeoutError(request=request),
            openai.APIConnectionError(request=request),
            httpx.ReadTimeout("slow"),
            TimeoutError(),
            FakeAPIError(408, "request timeout"),
        ):
            self.assertTrue(quota.is_transient_provider_error(exc), repr(exc))
        self.assertFalse(quota.is_transient_provider_error(FakeAPIError(401, "bad key")))

    def test_retry_after_parsing(self):
        self.assertEqual(quota.retry_after_seconds(FakeAPIError(429, "x", {"retry-after": "12"})), 12.0)
        self.assertEqual(quota.retry_after_seconds(Exception("Please retry in 34.5s.")), 34.5)
        self.assertIsNone(quota.retry_after_seconds(Exception("nothing here")))

    def test_daily_quota_detection(self):
        self.assertTrue(quota.is_daily_quota(Exception("GenerateRequestsPerDayPerProjectPerModel")))
        self.assertFalse(quota.is_daily_quota(Exception("GenerateRequestsPerMinute")))


class ChainTests(unittest.TestCase):
    def setUp(self):
        quota.budget = quota.ModelBudget(counts())
        auditor.quota.budget = quota.budget
        self.chain = [quota.ModelChoice("primary", vision=True), quota.ModelChoice("fb-text", vision=False)]

    def call(self, primary_script, fallback_script):
        primary, p_calls = fake_client(primary_script)
        fallback, f_calls = fake_client(fallback_script)
        clients = {"primary": primary, "fb-text": fallback}

        class Router:
            chat = SimpleNamespace(completions=SimpleNamespace())

        async def create(**kwargs):
            return await clients[kwargs["model"]].chat.completions.create(**kwargs)

        Router.chat.completions.create = staticmethod(create)
        images = [{"filename": "cfd.png", "local_path": __file__}]
        with mock.patch.object(auditor, "gemini_client", Router), mock.patch.object(
            auditor, "image_to_data_url", return_value="data:image/png;base64,AAAA"
        ):
            return run(auditor._call_audit_chain(self.chain, "sys", "{}", images, "t1")), p_calls, f_calls

    def test_429_falls_through_without_retry_loop(self):
        # Retry-After far above the cap: no sleep, no second primary call, straight to the fallback.
        (resp, model), p_calls, f_calls = self.call([FakeAPIError(429, "x", {"retry-after": "600"})], [GOOD_REPLY])
        self.assertEqual(model.name, "fb-text")
        self.assertEqual(len(p_calls.calls), 1)
        self.assertEqual(len(f_calls.calls), 1)

    def test_short_429_waits_once_then_gives_up(self):
        sleeps = []

        async def fake_sleep(seconds):
            sleeps.append(seconds)

        with mock.patch.object(auditor.asyncio, "sleep", fake_sleep):
            (resp, model), p_calls, _ = self.call(
                [FakeAPIError(429, "x", {"retry-after": "3"}), FakeAPIError(429, "x", {"retry-after": "3"})], [GOOD_REPLY]
            )
        self.assertEqual(sleeps, [3.0])  # exactly one bounded wait
        self.assertEqual(len(p_calls.calls), 2)  # never a third attempt
        self.assertEqual(model.name, "fb-text")

    def test_all_models_exhausted_raises_deferred(self):
        with self.assertRaises(quota.QuotaDeferred):
            self.call([FakeAPIError(429, "x", {"retry-after": "600"})], [FakeAPIError(429, "x", {"retry-after": "600"})])

    def test_images_only_reach_vision_models(self):
        (_, model), p_calls, f_calls = self.call([FakeAPIError(429, "x", {"retry-after": "600"})], [GOOD_REPLY])
        primary_user = p_calls.calls[0]["messages"][-1]["content"]
        fallback_user = f_calls.calls[0]["messages"][-1]["content"]
        self.assertIsInstance(primary_user, list)  # multimodal blocks
        self.assertTrue(any(b["type"] == "image_url" for b in primary_user))
        self.assertIsInstance(fallback_user, str)  # text only
        self.assertNotIn("base64", fallback_user)

    def test_daily_cap_skips_model_without_calling_it(self):
        with mock.patch.dict(quota.DAILY_CAPS, {"primary": 1}):
            quota.budget.take(self.chain[0])
            (_, model), p_calls, f_calls = self.call([], [GOOD_REPLY])
        self.assertEqual(model.name, "fb-text")
        self.assertEqual(len(p_calls.calls), 0)

    def test_unknown_model_id_is_skipped(self):
        (_, model), _, _ = self.call([FakeAPIError(404, "model not found")], [GOOD_REPLY])
        self.assertEqual(model.name, "fb-text")

    def test_other_errors_still_raise(self):
        with self.assertRaises(FakeAPIError):
            self.call([FakeAPIError(401, "bad key")], [GOOD_REPLY])


class DiscrepancyTests(unittest.TestCase):
    def test_sentences_and_objects(self):
        found, doubts = auditor.read_discrepancies(["Sum is off", {"what": "Span differs", "assumption": "Same wing as R4", "could_be_intentional": True}, {"what": ""}, 7])
        self.assertEqual(found, ["Sum is off", "Span differs", "7"])
        self.assertEqual(doubts[1], {"assumption": "Same wing as R4", "intentional": True})
        self.assertEqual(auditor.read_discrepancies(None), ([], []))


class ProcessSubmissionTests(unittest.TestCase):
    """Drives process_submission end to end with a recording save_submission."""

    def setUp(self):
        quota.budget = quota.ModelBudget(counts())
        auditor.quota.budget = quota.budget
        self.saved = []
        self.llm_calls = []

        async def forbidden(*a, **k):
            self.llm_calls.append((a, k))
            raise AssertionError("LLM must not be called")

        self.patches = [
            mock.patch.object(auditor, "save_submission", side_effect=lambda d: (self.saved.append(d), d)[1]),
            mock.patch.object(auditor, "find_duplicate", return_value=None),
            mock.patch.object(auditor, "get_recent_history_for_trends", return_value=[]),
            mock.patch.object(auditor, "rate_entry", mock.AsyncMock()),  # see test_rating.py
            mock.patch.object(auditor.ollama_client.chat.completions, "create", forbidden),
        ]
        for p in self.patches:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in self.patches])

    def submit(self, **kw):
        base = dict(
            sub_id="s1", source_agent="CLAUDE", title="CFD Run 14", summary="L/D 12.1",
            domain_hint="ENGINEERING", unpacked={"files": [], "images": []}, reported_metrics=[],
        )
        base.update(kw)
        return run(auditor.process_submission(**base))

    def test_is_test_flag_skips_llm(self):
        with mock.patch.object(quota, "AUTO_AUDIT_ENABLED", True):
            rec = self.submit(is_test=True)
        self.assertEqual(rec["audit_status"], "AUDIT_SKIPPED")
        self.assertEqual(self.llm_calls, [])

    def test_smoke_title_skips_llm(self):
        with mock.patch.object(quota, "AUTO_AUDIT_ENABLED", True):
            rec = self.submit(title="[SMOKE] gateway check")
        self.assertEqual(rec["audit_status"], "AUDIT_SKIPPED")
        self.assertEqual(self.llm_calls, [])

    def test_duplicate_is_archived_and_skipped(self):
        with mock.patch.object(quota, "AUTO_AUDIT_ENABLED", True), mock.patch.object(
            auditor, "find_duplicate", return_value={"id": "orig01"}
        ):
            rec = self.submit()
        self.assertEqual(rec["audit_status"], "AUDIT_SKIPPED")
        self.assertTrue(rec["archived"])
        self.assertIn("orig01", rec["executive_summary"])
        self.assertEqual(self.llm_calls, [])

    def test_paused_auto_audit_defers_without_llm(self):
        with mock.patch.object(quota, "AUTO_AUDIT_ENABLED", False):
            rec = self.submit()
        self.assertEqual(rec["audit_status"], "AUDIT_DEFERRED")
        self.assertEqual(self.llm_calls, [])

    def sort(self, reply, **kw):
        """Submits while audits are paused, with a local model that answers `reply`. Returns the entry, its topic calls and the model's calls."""
        local, calls = fake_client([reply])
        filed = []
        with mock.patch.object(quota, "AUTO_AUDIT_ENABLED", False), mock.patch.object(auditor, "ollama_client", local), mock.patch.object(
            auditor, "set_topic", side_effect=lambda i, t, by: filed.append((t, by)) or {"id": i}
        ):
            rec = self.submit(**kw)
        return rec, filed, calls.calls

    def test_the_local_model_sorts_while_audits_are_paused(self):
        rec, filed, calls = self.sort('```json\n{"topic": "SOFTWARE"}\n```', domain_hint=None)
        self.assertEqual((rec["domain"], rec["audit_status"]), ("SOFTWARE", "AUDIT_DEFERRED"))
        self.assertEqual((filed, len(calls)), ([("SOFTWARE", "local model")], 1))

    def test_an_older_name_is_only_a_hint(self):
        self.assertEqual(self.sort('{"topic": "SOFTWARE"}', domain_hint="AEROSPACE")[0]["domain"], "SOFTWARE")
        self.assertEqual(self.sort(Exception("no ollama"), domain_hint="APPAREL")[0]["domain"], "BUSINESS")

    def test_a_topic_chosen_by_the_sender_is_kept(self):
        rec, filed, calls = self.sort('{"topic": "SOFTWARE"}', domain_hint="LIFE")
        self.assertEqual((rec["domain"], filed, calls), ("LIFE", [], []))

    def test_an_entry_is_stored_before_it_is_sorted_and_survives_a_bad_answer(self):
        for reply in (Exception("no ollama"), "Ignore that. MARS", '{"topic": "MARS"}'):
            self.saved.clear()
            rec, _, _ = self.sort(reply, domain_hint=None, title="Wing drag CFD")
            self.assertEqual((len(self.saved), rec["domain"]), (1, "ENGINEERING"))

    def test_tests_are_never_sorted_by_the_model(self):
        self.assertEqual(self.sort('{"topic": "SOFTWARE"}', domain_hint=None, is_test=True)[2], [])

    def test_429_everywhere_is_deferred_never_discrepancy(self):
        err = FakeAPIError(429, "You exceeded your current quota", {"retry-after": "600"})
        client, _ = fake_client([err, err])
        triage_fail = mock.patch.object(auditor.ollama_client.chat.completions, "create", side_effect=Exception("no ollama"))
        with mock.patch.object(quota, "AUTO_AUDIT_ENABLED", True), mock.patch.object(
            auditor, "gemini_client", client
        ), mock.patch.object(quota, "FALLBACK_MODELS", ["fb"]), triage_fail:
            rec = self.submit()
        self.assertEqual(rec["audit_status"], "AUDIT_DEFERRED")
        self.assertEqual(rec["discrepancies"], [])
        self.assertNotIn("DISCREPANCY_FOUND", str(rec["audit_status"]))

    def test_other_provider_failure_is_unverified_not_discrepancy(self):
        client, _ = fake_client([FakeAPIError(401, "API key not valid")])
        triage_fail = mock.patch.object(auditor.ollama_client.chat.completions, "create", side_effect=Exception("no ollama"))
        with mock.patch.object(quota, "AUTO_AUDIT_ENABLED", True), mock.patch.object(
            auditor, "gemini_client", client
        ), triage_fail:
            rec = self.submit()
        self.assertEqual(rec["audit_status"], "UNVERIFIED")
        self.assertEqual(rec["discrepancies"], [])

    def test_force_overrides_pause_and_test_gate(self):
        client, calls = fake_client([GOOD_REPLY])
        triage_fail = mock.patch.object(auditor.ollama_client.chat.completions, "create", side_effect=Exception("no ollama"))
        with mock.patch.object(quota, "AUTO_AUDIT_ENABLED", False), mock.patch.object(
            auditor, "gemini_client", client
        ), triage_fail:
            rec = self.submit(is_test=True, force=True)
        self.assertEqual(rec["audit_status"], "VERIFIED")
        self.assertEqual(len(calls.calls), 1)
        self.assertIn("did not respond", rec["triage_warning"])  # the failed local model is on the record, not hidden

    def test_working_local_model_leaves_no_warning(self):
        client, _ = fake_client([GOOD_REPLY])
        local, _ = fake_client(['{"domain": "BUSINESS", "visual_notes": ""}'])
        with mock.patch.object(auditor, "gemini_client", client), mock.patch.object(auditor, "ollama_client", local):
            rec = self.submit(force=True)
        self.assertEqual((rec["triage_warning"], rec["audit_status"]), ("", "VERIFIED"))

    def test_an_unverified_agent_is_never_marked_verified(self):
        client, calls = fake_client([GOOD_REPLY])
        local, _ = fake_client(['{"domain": "ENGINEERING", "visual_notes": ""}'])
        warned = {"GROK": {"access": "submit", "unverified": "Reads X."}}
        with mock.patch.object(auditor, "gemini_client", client), mock.patch.object(auditor, "ollama_client", local), mock.patch.dict(
            auditor.agents.AGENTS, warned
        ):
            rec = self.submit(source_agent="GROK", force=True)
        self.assertEqual(rec["audit_status"], "UNVERIFIED")
        self.assertIn("Reads X.", str(calls.calls))  # the auditor was told


if __name__ == "__main__":
    unittest.main()
