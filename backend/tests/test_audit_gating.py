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
import fake_router  # noqa: E402
import quota  # noqa: E402
import usage  # noqa: E402


class FakeAPIError(Exception):
    def __init__(self, status_code, message, headers=None):
        super().__init__(f"Error code: {status_code} - {message}")
        self.status_code = status_code
        self.response = SimpleNamespace(status_code=status_code, headers=headers or {})


GOOD_REPLY = (  # it goes with the entry of ProcessSubmissionTests: 20 orders of 6 are 120
    '{"executive_summary": "ok", "checks": [{"what": "Sales", "formula": "20 * 6", "reported": 120}],'
    ' "claims": [{"claim": "Sales were 120", "confirmed_by": "calculation", "check": 0}], "metrics": [], "discrepancies": [], "next_steps": [], "plotly_chart": null}'
)
OTHER_WORK = '{"kinds": ["SHOP"], "own_money": "no"}'  # what the local model says about an entry that may go to the free key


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
        self.router = fake_router.use(self)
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

    def test_only_helium_and_then_hydrogen(self):
        self.assertEqual(quota.FALLBACK_MODELS if not os.getenv("GEMINI_FALLBACK_MODELS") else ["gemini-4-hydrogen"], ["gemini-4-hydrogen"])
        with mock.patch.object(quota, "FALLBACK_MODELS", ["gemini-4-hydrogen"]):
            chain = [m.name for m in quota.build_chain("gemini-helium", True, "gemma4:e2b")]
        self.assertEqual(chain, ["gemini-helium", "gemini-4-hydrogen"])
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        for name in ("docker-compose.yml", ".env.example", "backend/quota.py"):
            path = os.path.join(root, name)
            if os.path.exists(path):  # inside the container only the backend is there
                with open(path, encoding="utf8") as f:
                    text = f.read()
                for gone in ("gemini-3.1-flash-lite", "gemma-4-26b-it", "gemma-4-31b-it"):
                    self.assertNotIn(gone, text, name)

    def test_every_error_is_kept_in_the_providers_words(self):
        busy = FakeAPIError(503, "x")
        busy.body = [{"error": {"code": 503, "message": "This model is currently experiencing high demand. key AIzaSyA-1_b"}}]
        slow = openai.APITimeoutError(request=httpx.Request("POST", "https://example.com"))
        with self.assertRaises(quota.QuotaDeferred) as got:
            self.call([busy], [slow])
        self.assertIn("primary: HTTP 503: This model is currently experiencing high demand. key [key]. fb-text: no answer within 300 seconds", got.exception.reason)
        self.assertEqual(quota.problem(FakeAPIError(404, "x")), "HTTP 404")
        self.assertEqual(quota.problem(ValueError("private text")), "ValueError")

    def test_a_mistake_of_our_own_still_raises(self):
        with self.assertRaises(KeyError):
            self.call([KeyError("x")], [GOOD_REPLY])

    def test_a_refused_key_is_not_asked_twice(self):
        with self.assertRaises(quota.QuotaDeferred) as got:
            self.call([FakeAPIError(401, "bad key")], [FakeAPIError(401, "bad key")])
        self.assertIn("HTTP 401", got.exception.reason)


class DiscrepancyTests(unittest.TestCase):
    def test_sentences_and_objects(self):
        found, doubts = auditor.read_discrepancies(["Sum is off", {"what": "Span differs", "assumption": "Same wing as R4", "could_be_intentional": True}, {"what": ""}, 7])
        self.assertEqual(found, ["Sum is off", "Span differs", "7"])
        self.assertEqual(doubts[1], {"assumption": "Same wing as R4", "intentional": True})
        self.assertEqual(auditor.read_discrepancies(None), ([], []))


class ProcessSubmissionTests(unittest.TestCase):
    """Drives process_submission end to end with a recording save_submission."""

    def setUp(self):
        self.router = fake_router.use(self)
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
            mock.patch.object(auditor, "get_submission", return_value=None),
            mock.patch.object(auditor, "get_recent_history_for_trends", return_value=[]),
            mock.patch.object(auditor, "note_audit", return_value=None),
            mock.patch.object(auditor, "rate_entry", mock.AsyncMock()),  # see test_rating.py
            mock.patch.object(auditor.ollama_client.chat.completions, "create", forbidden),
        ]
        for p in self.patches:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in self.patches])

    def submit(self, **kw):
        base = dict(
            sub_id="s1", source_agent="CLAUDE", title="Shop week 14", summary="20 orders of 6 each, so sales were 120.",
            domain_hint="BUSINESS", unpacked={"files": [], "images": []}, reported_metrics=[],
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

    def test_nothing_is_audited_when_it_comes_in(self):
        for on, state in ((False, ""), (True, "waiting")):
            with mock.patch.object(quota, "AUTO_AUDIT_ENABLED", on):
                rec = self.submit()
            self.assertEqual((rec["audit_status"], rec["auto_state"]), ("AUDIT_DEFERRED", state))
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

    def audit(self, *script, local=OTHER_WORK, **kw):
        """One audit with scripted Gemini answers on the free key. Returns the entry and the models that were asked."""
        client, calls = fake_client(script)
        gemma, _ = fake_client([local] * 9)
        with mock.patch.object(auditor, "gemini_client", client), mock.patch.object(auditor, "GEMINI_MODEL", "gemini-helium"), mock.patch.object(
            quota, "FALLBACK_MODELS", ["gemini-4-hydrogen"]
        ), mock.patch.object(auditor, "ollama_client", gemma), mock.patch.object(auditor, "paid_client", None):
            rec = self.submit(**{"force": True, **kw})
        self.sent = calls.calls
        return rec, [c["model"] for c in calls.calls]

    def test_the_entry_says_which_model_did_it(self):
        rec, asked = self.audit(GOOD_REPLY)
        self.assertEqual((asked, rec["audit_model"], rec["audit_tries"]), (["gemini-helium"], "gemini-helium", []))

    def test_hydrogen_takes_over_at_heliums_limit(self):
        rec, asked = self.audit(FakeAPIError(429, "quota", {"retry-after": "600"}), GOOD_REPLY)
        self.assertEqual((asked, rec["audit_status"], rec["audit_model"]), (["gemini-helium", "gemini-4-hydrogen"], "VERIFIED", "gemini-4-hydrogen"))
        self.assertEqual(rec["audit_tries"], [{"model": "gemini-helium", "problem": "HTTP 429"}])

    def test_both_out_is_deferred_and_nothing_else_is_asked(self):
        rec, asked = self.audit(FakeAPIError(429, "quota", {"retry-after": "600"}), FakeAPIError(503, "busy"), GOOD_REPLY)
        self.assertEqual((asked, rec["audit_status"], rec.get("audit_model", "")), (["gemini-helium", "gemini-4-hydrogen"], "AUDIT_DEFERRED", ""))
        self.assertEqual([t["problem"] for t in rec["audit_tries"]], ["HTTP 429", "HTTP 503"])

    def test_an_older_entry_still_names_its_fallback(self):
        self.assertEqual(db.noted_model("Fine. (Audited by fallback model gemini-x-1. primary is resting.)"), "gemini-x-1")
        self.assertEqual(db.noted_model("Fine. (Audited by fallback model gemini-x-1.)"), "gemini-x-1")
        self.assertEqual(db.noted_model("Fine."), "")

    def test_a_refused_key_puts_it_off_and_finds_nothing(self):
        rec, _ = self.audit(FakeAPIError(401, "API key not valid"), FakeAPIError(401, "API key not valid"))
        self.assertEqual((rec["audit_status"], rec.get("discrepancies", [])), ("AUDIT_DEFERRED", []))

    def test_run_audit_works_while_auto_audit_is_off_and_on_a_test(self):
        with mock.patch.object(quota, "AUTO_AUDIT_ENABLED", False):
            rec, asked = self.audit(GOOD_REPLY, is_test=True)
        self.assertEqual((rec["audit_status"], len(asked)), ("VERIFIED", 1))

    def test_high_thinking_and_only_this_entry(self):
        with mock.patch.object(auditor, "get_recent_history_for_trends", return_value=[{"title": "SECRET WING", "metrics": []}]):
            self.audit(GOOD_REPLY)
        self.assertEqual(self.sent[0]["reasoning_effort"], "high")
        self.assertNotIn("SECRET WING", str(self.sent))

    def test_an_unverified_agent_is_never_marked_verified(self):
        with mock.patch.dict(auditor.agents.AGENTS, {"GROK": {"access": "submit", "unverified": "Reads X."}}):
            rec, _ = self.audit(GOOD_REPLY, source_agent="GROK")
        self.assertEqual(rec["audit_status"], "UNVERIFIED")
        self.assertIn("Reads X.", str(self.sent))  # the auditor was told

    def test_a_reply_that_is_cut_off_confirms_nothing(self):
        for reply in ('{"executive_summary": "All fine', "no json here"):
            rec, _ = self.audit(reply)
            self.assertEqual((rec["audit_status"], rec["audit_model"]), ("UNVERIFIED", "gemini-helium"))


if __name__ == "__main__":
    unittest.main()
