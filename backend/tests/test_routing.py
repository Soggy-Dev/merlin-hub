"""Which key an entry goes to, what that may cost, what auto-audit picks and what counts as confirmed. Made-up entries and fake answers only: nothing is sent and no real entry is read."""
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import openai  # noqa: E402
import httpx  # noqa: E402
from fastapi import HTTPException  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import auditor  # noqa: E402
import checks  # noqa: E402
import db  # noqa: E402
import main  # noqa: E402
import quota  # noqa: E402
import routing  # noqa: E402
import spend  # noqa: E402
import fake_router  # noqa: E402
import merlin_router  # noqa: E402
from test_audit_gating import GOOD_REPLY, OTHER_WORK, FakeAPIError, counts, run  # noqa: E402

BUSY = FakeAPIError(503, "high demand")
SLOW = openai.APITimeoutError(request=httpx.Request("POST", "https://example.com"))
DRONE = dict(title="Wing R9", summary="20 runs of 6 minutes each, so 120 minutes.", domain="ENGINEERING")
SHOP = dict(title="Shop week 14", summary="20 orders of 6 each, so sales were 120.", domain="BUSINESS")


class Api:
    """Answers in turn and remembers what was asked. Each answer comes with a count of tokens: 2,000 in, 1,000 written, 3,000 thought."""

    def __init__(self, *script):
        self.script, self.calls = list(script), []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    async def create(self, **asked):
        self.calls.append(asked)
        outcome = self.script.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=outcome))], usage=SimpleNamespace(prompt_tokens=2000, completion_tokens=1000, total_tokens=6000))

    models = property(lambda self: [c["model"] for c in self.calls])


class Base(unittest.TestCase):
    """A hub with an empty database in memory."""

    def setUp(self):
        engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
        db.Base.metadata.create_all(engine)
        self.free, self.paid, self.gemma, self.events = Api(), Api(), Api(*[OTHER_WORK] * 50), []
        self.slept, self.router = mock.AsyncMock(), fake_router.use(self)
        for what, name, new in (
            (db, "SessionLocal", sessionmaker(autocommit=False, autoflush=False, bind=engine)), (quota, "budget", quota.ModelBudget(counts())), (spend, "spending", spend.Spending(engine)),
            (auditor, "gemini_client", self.free), (auditor, "paid_client", self.paid), (auditor, "PAID_PROBLEM", ""), (auditor, "ollama_client", self.gemma), (auditor, "GEMINI_MODEL", "gemini-helium"),
            (quota, "FALLBACK_MODELS", ["gemini-4-hydrogen"]), (quota, "DAILY_CAPS", {}), (auditor.asyncio, "sleep", self.slept), (auditor, "_rate_new", mock.AsyncMock()), (auditor, "IN_FLIGHT", set()),
        ):
            p = mock.patch.object(what, name, new)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.dict(os.environ, {"MERLIN_PRIVATE_WORDS": "Testbank, Demo Broker"})
        p.start()
        self.addCleanup(p.stop)

    def add(self, sub_id="e1", days_old=0, rating="result", **given):
        db.save_submission({"id": sub_id, "source_agent": "CLAUDE", "audit_status": "AUDIT_DEFERRED", "context": {}, **given})
        with db.SessionLocal() as s:
            s.query(db.SubmissionRow).filter_by(id=sub_id).update({"rating": rating, "rated_by": "gemma", "created_at": datetime.now(timezone.utc) - timedelta(days=days_old)})
            s.commit()
        return db.get_submission(sub_id)

    async def told(self, event):
        self.events.append(event)

    def audit(self, item, **kw):
        return run(auditor.audit_stored(item, self.told, **kw))


class WhichKey(Base):
    def test_drone_work_goes_to_the_paid_key_only(self):
        self.paid.script = [GOOD_REPLY]
        rec = self.audit(self.add(**DRONE))
        self.assertEqual((self.paid.models, self.free.models, self.gemma.models), (["gemini-helium"], [], []))
        self.assertEqual((rec["audit_status"], rec["audit_model"], rec["audit_route"]), ("VERIFIED", "gemini-helium", "drone"))

    def test_it_never_falls_back_to_the_free_key(self):
        for script in ([BUSY, BUSY], [SLOW], [FakeAPIError(429, "x", {"retry-after": "900"})], [FakeAPIError(400, "API key not valid")]):
            quota.budget = auditor.quota.budget = quota.ModelBudget(counts())
            self.paid.script = list(script)
            rec = self.audit(self.add(**DRONE))
            self.assertEqual((rec["audit_status"], self.free.models), ("AUDIT_DEFERRED", []), script)

    def test_without_a_paid_key_drone_work_waits(self):
        with mock.patch.object(auditor, "paid_client", None), mock.patch.object(auditor, "PAID_PROBLEM", "there is no paid Gemini key yet"):
            rec = self.audit(self.add(**DRONE))
        self.assertEqual((rec["audit_status"], self.free.models, self.paid.models), ("AUDIT_DEFERRED", [], []))
        self.assertIn("there is no paid Gemini key yet", rec["executive_summary"])

    def test_the_words_are_enough_whatever_the_topic_says(self):
        for topic, words in (("SOFTWARE", "Fluent mesh script"), ("BUSINESS", "Price of the propellers"), ("SOFTWARE", "web page about the bracket"), ("GENERAL", "spare parts for it"), ("GENERAL", "notes for the UAV"), ("RESEARCH", "L/D rose")):
            self.assertEqual(routing.by_code(topic, words), "drone", words)
        for words in ("Drag and drop for the menu", "New hoodie prices", "Hover colour of the button"):
            self.assertEqual(routing.by_code("BUSINESS", words), "", words)

    def test_a_figure_with_a_unit_doesnt_make_it_engineering(self):
        """The shop, school and everyday life weigh and measure things too. The local model still has to agree."""
        weight = [{"label": "Weight per hoodie", "value": 350, "unit": "g"}, {"label": "Parcel", "value": 2, "unit": "kg"}, {"label": "Sold", "value": 40, "unit": "units"}]
        for n, given in enumerate((
            dict(title="Hoodie restock", summary="40 units sold. The parcel weighs 2 kg and the print is 30 cm wide.", domain="BUSINESS", metrics=weight),
            dict(title="Biology exam plan", summary="Homework: plant cells, yield of 5 kg per plot, and stress before the exam.", domain="GENERAL", metrics=[{"label": "Study time", "value": 6, "unit": "h"}]),
            dict(title="Physics homework", summary="A ball rolls at 3 m/s for 12 m.", domain="GENERAL", metrics=[{"label": "Speed", "value": 3, "unit": "m/s"}]),
            dict(title="Birthday dinner", summary="A recipe for 8: 2 kg of potatoes at 200 °C.", domain="GENERAL", metrics=[{"label": "Potatoes", "value": 2, "unit": "kg"}]),
            dict(title="Hub page is faster", summary="The dashboard opens sooner.", domain="SOFTWARE", metrics=[{"label": "Opens in", "value": 1.2, "unit": "s"}]),
        )):
            self.free.script, self.free.calls = [GOOD_REPLY], []
            rec = self.audit(self.add(f"s{n}", **given))
            self.assertEqual((self.free.models, self.paid.models, rec["audit_route"]), (["gemini-helium"], [], "general"), given["title"])

    def test_drone_work_under_a_wrong_topic_never_sees_the_free_key(self):
        """Also when it talks about the shop or school as well, and the local model calls it harmless."""
        for n, given in enumerate((
            dict(title="Shop week 20", summary="12 hoodie orders. The propellers for the quadcopter came too.", domain="BUSINESS"),
            dict(title="Homework week", summary="Essay done. The wing spar bends 4 mm at the tip.", domain="GENERAL"),
            dict(title="Website update", summary="New product page. CFD run 7 settled.", domain="SOFTWARE"),
            dict(title="Newsletter", summary="Sent to 200 people. The bracket needs a bigger fillet.", domain="CREATIVE"),
            dict(title="Hoodie prices", summary="New prices are in the file.", domain="BUSINESS", files=["bracket_v3.step"]),
            dict(title="Poster colours", summary="Two versions.", domain="CREATIVE", metrics=[{"label": "Thrust per motor", "value": 9, "unit": "N"}]),
            dict(title="Hoodie orders", summary="20 orders for the Heron Demo.", domain="BUSINESS"),
        )):
            self.paid.script, self.paid.calls = [GOOD_REPLY], []
            with mock.patch.dict(os.environ, {"MERLIN_DRONE_WORDS": "Heron Demo"}):
                rec = self.audit(self.add(f"d{n}", **given))
            self.assertEqual((self.free.calls, self.paid.models, rec["audit_route"]), ([], ["gemini-helium"], "drone"), given["title"])

    def test_unclear_goes_to_the_paid_key(self):
        for n, given in enumerate((
            dict(title="It carries 2 kg", summary="Better than last week.", domain="GENERAL"),
            dict(title="Dashboard shows the numbers", summary="40 km at 2 kg now.", domain="SOFTWARE"),
            dict(title="API gives the result", summary="It is in the repo.", domain="SOFTWARE", metrics=[{"label": "Level", "value": 52, "unit": "N"}]),
            dict(title="Orders came in", summary="12 units, sizing is next.", domain="BUSINESS"),
        )):
            self.paid.script, self.paid.calls = [GOOD_REPLY], []
            self.audit(self.add(f"u{n}", **given))
            self.assertEqual((self.free.calls, len(self.paid.calls)), ([], 1), given["title"])

    def test_money_goes_nowhere_and_the_check_comes_first(self):
        for n, given in enumerate((dict(title="Hoodie week", summary="Paid from my savings account.", domain="BUSINESS"), dict(title="Wing R9", summary="The motor went on my credit card balance.", domain="ENGINEERING"))):
            rec = self.audit(self.add(f"m{n}", **given))
            self.assertEqual((self.free.calls, self.paid.calls, rec["audit_status"], rec["audit_route"]), ([], [], "AUDIT_SKIPPED", "private"), given["title"])
        for key, api, given in (("free", self.free, SHOP), ("paid", self.paid, DRONE)):  # what the check stops isn't sent, on neither key
            with mock.patch.object(merlin_router, "dlp", mock.AsyncMock(return_value={"ok": False, "kinds": ["secret"], "reasons": ["It holds a key"]})) as check:
                rec = self.audit(self.add(f"k{key}", **given))
            self.assertEqual((api.calls, rec["audit_status"], check.await_count > 0), ([], "AUDIT_DEFERRED", True), key)

    def test_in_doubt_it_is_drone_work(self):
        for said in ('{"kinds": ["SHOP", "MACHINE"], "own_money": "no"}', '{"kinds": [], "own_money": "no"}', '{"kinds": ["CAR"], "own_money": "no"}', '{"own_money": "no"}', "hm", Exception("no ollama")):
            self.gemma.script, self.paid.script = [said] * 2, [GOOD_REPLY]
            self.paid.calls.clear()
            self.audit(self.add(**SHOP))
            self.assertEqual((self.free.models, len(self.paid.models)), ([], 1), said)

    def test_the_local_model_alone_cant_open_the_free_key(self):
        self.paid.script = [GOOD_REPLY]  # it says the entry is harmless, but no word of it shows another subject
        self.audit(self.add(title="Week 14", summary="20 pieces of 6 each, so 120.", domain="GENERAL"))
        self.assertEqual((self.free.models, len(self.paid.models)), ([], 1))
        for words in ("Vendor quote: 6 units", "Claude wrote the article", "Trim is stable now"):
            self.assertFalse(routing.other(words), words)

    def test_every_part_of_a_long_entry_must_be_clear(self):
        self.gemma.script, self.paid.script = [OTHER_WORK] * 2 + ['{"kinds": ["MACHINE"], "own_money": "no"}'] * 2, [GOOD_REPLY]
        self.audit(self.add(**{**SHOP, "summary": SHOP["summary"] + " more" * 2000}))
        self.assertEqual((self.free.models, len(self.paid.models)), ([], 1))
        self.assertEqual(routing.pieces("x" * 40_000), [])  # too long to be sure
        self.assertEqual(routing.by_answers([]), "drone")

    def test_a_picture_nobody_described_counts_as_drone_work_and_stays_here(self):
        item = {**self.add(**SHOP), "images": [{"filename": "a.png", "url": "/uploads/a.png"}]}
        self.gemma.script, self.paid.script = [Exception("no ollama")], [GOOD_REPLY]
        with mock.patch.object(auditor, "path_for", return_value=__file__):
            rec = self.audit(item)
        self.assertEqual((self.free.models, len(self.paid.models)), ([], 1))
        self.assertNotIn("image_url", str(self.paid.calls))
        self.assertIn("could not describe", rec["triage_warning"])

    def test_other_work_goes_to_the_free_key_helium_then_hydrogen(self):
        self.free.script = [FakeAPIError(429, "x", {"retry-after": "900"}), GOOD_REPLY]
        rec = self.audit(self.add(**SHOP))
        self.assertEqual((self.free.models, self.paid.models), (["gemini-helium", "gemini-4-hydrogen"], []))
        self.assertEqual((rec["audit_model"], rec["audit_route"], rec["audit_cost_usd"]), ("gemini-4-hydrogen", "general", 0))

    def test_finances_go_nowhere(self):
        for words in ("Net worth rose", "Testbank export", "demo broker trades", "Credit card statement for May"):
            rec = self.audit(self.add(**{**DRONE, "summary": words}))
            self.assertEqual((rec["audit_status"], rec["audit_route"]), ("AUDIT_SKIPPED", "private"), words)
        self.gemma.script = ['{"kinds": ["LIFE"], "own_money": "yes"}'] * 2
        self.assertEqual(self.audit(self.add(**SHOP))["audit_route"], "private")
        self.assertEqual((self.free.calls, self.paid.calls), ([], []))

    def test_the_words_of_the_files_count_too(self):
        item = self.add(**{**SHOP, "context": {"text_excerpts": [{"file": "a.txt", "text": "the airfoil"}]}})
        self.assertEqual(item["audit_route"], "drone")

    def test_neon_only_when_asked_and_never_swapped(self):
        self.paid.script = [BUSY, BUSY]
        rec = self.audit(self.add(**DRONE), best=True, approved=1_000_000)
        self.assertEqual((self.paid.models, rec["audit_status"]), (["gemini-4-neon"] * 2, "AUDIT_DEFERRED"))

    def test_an_earlier_audit_survives_one_that_is_put_off(self):
        self.paid.script = [GOOD_REPLY, SLOW]
        item = self.add(**DRONE)
        self.audit(item)
        rec = self.audit(item)
        self.assertEqual((rec["audit_status"], rec["audit_model"]), ("VERIFIED", "gemini-helium"))
        self.assertIn("no answer within", rec["audit_note"])


class Money(Base):
    def spent(self):
        return spend.spending.spent()

    def test_thinking_is_paid_for(self):
        self.paid.script = [GOOD_REPLY]
        rec = self.audit(self.add(**DRONE))  # 2,000 in at $1.50 and 4,000 out at $7.50 a million
        self.assertEqual((self.spent(), rec["audit_cost_usd"]), (33_000, 0.033))

    def test_one_retry_and_it_is_counted(self):
        self.paid.script = [BUSY, GOOD_REPLY]
        self.audit(self.add(**DRONE))
        self.assertEqual((len(self.paid.calls), self.spent(), quota.budget.snapshot(quota.paid_chain())[0]["calls_today"]), (2, 33_000, 2))
        self.paid.script = [BUSY, BUSY, GOOD_REPLY]
        self.audit(self.add("e2", **DRONE))
        self.assertEqual((len(self.paid.calls), self.spent()), (4, 33_000))  # never a third time, and what Google refused costs nothing

    def test_a_request_without_an_answer_counts_in_full_and_is_not_sent_again(self):
        self.paid.script = [SLOW]
        self.audit(self.add(**DRONE))
        self.assertEqual(len(self.paid.calls), 1)
        self.assertGreater(self.spent(), auditor.LONGEST_ANSWER * 7.5)

    def fill(self, micros):
        row = spend.spending.reserve("x", "gemini-helium", micros)
        spend.spending.keep(row)

    def test_it_stops_at_the_kill_switch_and_says_so(self):
        self.fill(2_980_000)
        self.paid.script = [GOOD_REPLY]
        self.audit(self.add(**DRONE))
        self.assertEqual((self.spent(), [e["stage"] for e in self.events if e["stage"] == "SPEND_STOPPED"]), (3_013_000, ["SPEND_STOPPED"]))
        rec = self.audit(self.add("e2", **DRONE))
        self.assertEqual((len(self.paid.calls), rec["audit_status"], self.free.calls), (1, "AUDIT_DEFERRED", []))
        self.assertIn("I've stopped them", rec["executive_summary"])

    def test_the_cap_is_never_passed(self):
        self.fill(2_900_000)
        spend.spending.reserve("y", "gemini-helium", 90_000)
        with self.assertRaises(spend.Stopped):
            spend.spending.reserve("z", "gemini-helium", 1_011_000)
        self.fill(1_010_000)
        self.assertEqual(self.spent(), fake_router.CAP)

    def test_an_estimate_counts_once_and_is_shown_as_one(self):
        """What was spent before anything was counted. It isn't a request, and the line that is kept for the old routing doesn't count it again."""
        spend.spending.estimate(80_000, "calls before the count began")
        self.fill(20_000)
        for _ in range(2):
            s = spend.spending.summary()
            self.assertEqual((s["spent_usd"], s["estimated_usd"], s["requests"]), (0.1, 0.08, 1))
        kept = spend.RouterSpending(spend.spending._engine)
        for _ in range(2):
            s = kept.summary()
            self.assertEqual((s["spent_usd"], s["estimated_usd"]), (0.1, 0.08))
        self.assertEqual(self.router.asked[-1][1]["estimated"], 80_000)

    def test_the_owners_limits_come_from_the_router_and_without_it_they_are_low(self):
        low = {"cap": spend.CAP, "stop": spend.STOP, "ask": spend.ASK}
        self.assertTrue(all(low[k] < v for k, v in self.router.limits.items()))
        self.router.away = True
        self.assertEqual(spend.limits(), low)
        with self.assertRaises(spend.Stopped):
            spend.spending.reserve("x", "gemini-helium", low["cap"] + 1)
        self.router.away = False
        self.assertEqual(spend.limits(), self.router.limits)
        self.router.away = True  # what it said last still counts
        self.assertEqual(spend.limits(), {"cap": fake_router.CAP, "stop": fake_router.STOP, "ask": fake_router.ASK})

    def test_a_new_month_starts_at_nothing(self):
        self.fill(3_600_000)
        with mock.patch.object(spend, "month", return_value="2099-01"):
            self.assertEqual(self.spent(), 0)
        self.assertEqual(spend.month(datetime(2027, 1, 1, 7, tzinfo=timezone.utc)), "2026-12")  # still December in California

    def test_nothing_is_sent_when_the_count_is_unreachable(self):
        with mock.patch.object(spend.spending, "_do", side_effect=spend.Stopped("could not be read")):
            rec = self.audit(self.add(**DRONE))
        self.assertEqual((self.paid.calls, rec["audit_status"]), ([], "AUDIT_DEFERRED"))

    def test_above_the_limit_it_asks_first(self):
        item = self.add(**DRONE)
        rec = self.audit(item, best=True)
        self.assertEqual((self.paid.calls, self.spent()), ([], 0))
        self.assertGreater(rec["audit_ask_usd"], fake_router.ASK / 1e6)
        self.assertTrue(rec["audit_ask_neon"])
        self.paid.script = [GOOD_REPLY]
        rec = self.audit(item, best=True, approved=round(rec["audit_ask_usd"] * 1e6))
        self.assertEqual((self.paid.models, rec["audit_status"], rec["audit_ask_usd"]), (["gemini-4-neon"], "VERIFIED", 0))
        self.assertEqual(rec["audit_cost_usd"], 0.066)

    def test_an_ordinary_audit_on_helium_doesnt_ask(self):
        self.assertLess(spend.most("gemini-helium", "word 123 " * 2500, 4, auditor.LONGEST_ANSWER), fake_router.ASK)

    def test_a_model_without_a_known_price_is_never_used(self):
        with self.assertRaises(spend.Stopped):
            spend.price("gemini-new", 1, 1)


class ByItself(Base):
    def once(self):
        return run(auditor.auto_audit_once(self.told))

    def state(self, sub_id="e1"):
        return db.get_submission(sub_id)["auto_state"]

    def test_only_new_results(self):
        self.add("result", auto_state="waiting", **SHOP)
        self.add("older", **SHOP)  # from before auto-audit was on
        self.add("ancient", days_old=9, auto_state="waiting", **SHOP)
        self.add("noise", rating="noise", auto_state="waiting", **SHOP)
        self.add("needs", rating="needs_you", auto_state="waiting", **SHOP)
        self.add("unrated", rating="", auto_state="waiting", **SHOP)
        self.add("test", is_test=True, auto_state="waiting", **SHOP)
        self.add("copy", archived=True, auto_state="waiting", **SHOP)
        self.add("skipped", auto_state="waiting", **{**SHOP, "audit_status": "AUDIT_SKIPPED"})
        self.free.script = [GOOD_REPLY] * 9
        self.assertEqual((self.once(), len(self.free.calls)), (1, 1))
        self.assertEqual((self.state("result"), self.once()), ("done", 0))

    def test_put_off_gets_one_more_try_after_the_reset(self):
        self.add(auto_state="waiting", **DRONE)
        self.paid.script = [SLOW, SLOW, GOOD_REPLY]
        self.assertEqual((self.once(), self.state(), self.once()), (1, "retry", 0))  # not before the reset
        later = quota.next_daily_reset() + timedelta(minutes=6)
        quota.budget._cooldown_until.clear()
        self.assertEqual([r["id"] for r in db.list_auto(later)], ["e1"])
        with mock.patch.object(auditor, "list_auto", side_effect=lambda now: db.list_auto(later)):
            self.assertEqual((self.once(), self.state(), self.once()), (1, "done", 0))
        self.assertEqual(len(self.paid.calls), 2)

    def test_one_that_needs_an_ok_waits_for_the_owner(self):
        self.add(auto_state="waiting", **DRONE)
        self.router.limits["ask"] = 1000
        self.assertEqual(self.once(), 1)
        self.assertEqual((self.state(), self.paid.calls), ("done", []))
        self.assertGreater(db.get_submission("e1")["audit_ask_usd"], 0)

    def test_the_loop_ends_at_once_while_it_is_off(self):
        with mock.patch.object(quota, "AUTO_AUDIT_ENABLED", False):
            run(auditor.auto_audit_loop())
        self.slept.assert_not_called()


class Plans(Base):
    """The owner's own plans: agy before the free key, and second opinions behind a button."""

    def setUp(self):
        super().setUp()
        p = mock.patch.dict(merlin_router.SETTINGS, {"executors": {n: {"for": ["audit", "opinion"] if n == "gemini_cli" else ["opinion"], "timeout_sec": 5, "sees_engineering": n in ("claude_cli", "codex_cli")} for n in ("claude_cli", "codex_cli", "gemini_cli", "grok_cli")}})
        p.start()
        self.addCleanup(p.stop)

    def test_an_everyday_audit_goes_to_agy_and_the_free_key_rests(self):
        self.router.plans["gemini_cli"] = GOOD_REPLY
        rec = self.audit(self.add(**SHOP))
        self.assertEqual((self.free.models, self.paid.models, rec["audit_status"], rec["audit_model"], rec["audit_cost_usd"]), ([], [], "VERIFIED", "gemini_cli-model on your plan", 0))

    def test_when_agy_cant_the_free_key_does_it_and_the_paid_one_never(self):
        for answer in (None, "I can't say.", '{"other": 1}'):
            self.router.plans, self.free.script, self.free.calls = {"gemini_cli": answer} if answer else {}, [GOOD_REPLY], []
            rec = self.audit(self.add(**SHOP))
            self.assertEqual((self.free.models, self.paid.models, rec["audit_status"]), (["gemini-helium"], [], "VERIFIED"), answer)
            self.assertEqual(rec["audit_tries"][0]["model"], "Gemini on your plan")

    def test_drone_work_stays_on_the_paid_key_until_the_owner_says_otherwise(self):
        self.router.plans["gemini_cli"], self.paid.script = GOOD_REPLY, [GOOD_REPLY]
        self.audit(self.add(**DRONE))
        self.assertEqual((self.router.told(), self.paid.models), ([], ["gemini-helium"]))
        merlin_router.SETTINGS["executors"]["gemini_cli"]["sees_engineering"] = True
        self.paid.calls = []
        rec = self.audit(self.add("e2", **DRONE))
        self.assertEqual((len(self.router.told()), self.paid.models, rec["audit_cost_usd"]), (1, [], 0))

    def ask(self, item, by):
        return run(auditor.second_opinion(item, by))

    def test_a_second_opinion_is_kept_and_changes_nothing_else(self):
        item = self.add(**DRONE)
        self.router.plans.update(claude_cli="I trust it.", codex_cli="Not yet.")
        self.assertTrue(self.ask(item, "claude")["ok"] and self.ask(item, "codex")["ok"] and self.ask(item, "claude")["ok"])
        now = db.get_submission("e1")
        self.assertEqual([(o["by"], o["text"], o["seconds"]) for o in now["opinions"]], [("claude", "I trust it.", 2.5), ("codex", "Not yet.", 2.5)])
        self.assertEqual({k: v for k, v in now.items() if k != "opinions"}, {k: v for k, v in item.items() if k != "opinions"})
        self.assertTrue(all(b["engineering"] and b["kind"] == "opinion" for b in self.router.told()))

    def test_who_is_never_asked(self):
        hold = mock.patch("db._hold", True)
        hold.start()
        self.addCleanup(hold.stop)
        self.router.plans.update({n: "Fine." for n in ("claude_cli", "codex_cli", "gemini_cli", "grok_cli")})
        shop, drone = self.add("s1", **SHOP), self.add("d1", **DRONE)
        code, bank = self.add("c1", title="Hub page", summary="A new page.", domain="SOFTWARE"), self.add("b1", title="Testbank", summary="My balance at Testbank.", domain="GENERAL")
        arms = self.add("x1", title="Letter", summary="It mentions ITAR.", domain="GENERAL")
        for item, by, ok in ((shop, "grok", True), (drone, "grok", False), (code, "grok", False), (bank, "claude", False), (bank, "grok", False), (arms, "claude", False)):
            self.router.asked = []
            self.assertEqual((self.ask(item, by)["ok"], len(self.router.told())), (ok, int(ok)), (item["id"], by))

    def test_grok_looks_something_up_and_it_becomes_an_entry(self):
        self.router.found = {"ok": True, "model": "grok-4.7", "seconds": 52.2, "why": "", "links": [{"url": "https://news.example/a", "seen": True}, {"url": "https://x.com/a/status/1", "seen": True}, {"url": "https://nowhere.example", "seen": False}],
                             "text": "Two things.\n- A rule passed. https://news.example/a\n- Somebody crashed. https://x.com/a/status/1\n- X (unverified): sold out. https://x.com/b/status/2"}
        ours, asked, made = SimpleNamespace(headers={"origin": "http://localhost:3100"}), main.ResearchRequest(question="What  drone news matters?"), []

        async def keep(*a, **k):
            made.append((a, k))
            return "g1"
        with mock.patch.object(main, "trigger_ingest", keep):
            with self.assertRaises(HTTPException) as no:
                run(main.api_research(SimpleNamespace(headers={}), asked))
            self.assertEqual((no.exception.status_code, made), (403, []))
            self.assertEqual(run(main.api_research(ours, asked)), {"submission_id": "g1", "notice": ""})
            (agent, title, summary, topic, *_), more = made[0]
            self.assertEqual((agent, title, topic, main.RESEARCHING), ("GROK", "What drone news matters?", "RESEARCH", set()))
            for line in ("- A rule passed. https://news.example/a", "- X (unverified): Somebody crashed.", "- X (unverified): sold out.", "2. https://x.com/a/status/1 (on X, unverified)", "3. https://nowhere.example (not among its search results, check it)", "grok-4.7 in 52 seconds"):
                self.assertIn(line, summary)
            self.assertIn("unverified", " ".join(more["extra"]["assumptions"]))
            main.details.clean(more["extra"])
            self.router.found = {"ok": True, "model": "gemini-helium", "seconds": 20, "why": "", "by": "gemini_cli", "note": "Grok's free limit is reached. So Gemini looked it up.", "text": "One thing. https://news.example/a", "links": [{"url": "https://news.example/a", "seen": None}]}
            self.assertEqual(run(main.api_research(ours, asked))["notice"], self.router.found["note"])
            (agent, _, summary, *_), more = made.pop()
            self.assertEqual((agent, more["extra"]["assumptions"][0]), ("GEMINI", "This is what Gemini found on the web. Nobody has checked it."))
            self.assertIn("Grok's free limit is reached", summary)
            self.assertIn("1. https://news.example/a (check it)", summary)
            self.router.found = {}
            with self.assertRaises(HTTPException) as no:
                run(main.api_research(ours, asked))
            self.assertEqual((no.exception.status_code, len(made), main.RESEARCHING), (409, 1, set()))
            main.RESEARCHING.add("another")
            self.addCleanup(main.RESEARCHING.clear)
            with self.assertRaises(HTTPException) as no:
                run(main.api_research(ours, asked))
            self.assertIn("busy", no.exception.detail)

    def test_only_the_owners_page_can_press_it(self):
        self.add(**SHOP)
        self.router.plans["claude_cli"] = "Fine."
        with self.assertRaises(HTTPException) as no:
            run(main.api_second_opinion("e1", SimpleNamespace(headers={}), main.OpinionRequest(by="claude")))
        self.assertEqual((no.exception.status_code, self.router.told()), (403, []))
        got = run(main.api_second_opinion("e1", SimpleNamespace(headers={"origin": "http://localhost:3100"}), main.OpinionRequest(by="claude")))
        self.assertEqual((got["opinions"][0]["text"], main.OPINIONS), ("Fine.", set()))


class Corrections(Base):
    """A later entry that corrects this one goes along when the owner names it."""

    def pair(self, **later):
        old = self.add("e1", days_old=3, **DRONE)
        new = self.add("e2", days_old=1, **{**dict(title="Wing R9 again", summary="The margin is 31.5 mm now, not 16.7.", domain="ENGINEERING", metrics=[{"label": "Margin", "value": 31.5, "unit": "mm"}]), **later})
        return old, new

    def test_the_auditor_reads_it_and_the_entry_stays_as_it_was(self):
        old, new = self.pair()
        self.paid.script = [GOOD_REPLY]
        rec = self.audit(old, later=[new])
        said = str(self.paid.calls[0]["messages"])
        self.assertIn("later_entries", said)
        self.assertIn("not 16.7", said)
        self.assertIn("not 16.7", self.router.dlp()[0]["text"])  # the check sees everything that leaves
        self.assertEqual((rec["title"], rec["summary"], rec["metrics"]), (old["title"], old["summary"], old["metrics"]))
        self.assertIn("#e2", rec["audit_note"])

    def test_nothing_goes_along_unasked(self):
        old, _ = self.pair()
        self.paid.script = [GOOD_REPLY]
        self.audit(old)
        self.assertNotIn("not 16.7", str(self.paid.calls[0]["messages"]))

    def test_a_drone_correction_takes_an_everyday_entry_to_the_paid_key(self):
        old, new = self.add("s1", days_old=3, **SHOP), self.add("s2", summary="The wing spar bends 4 mm.", title="Correction", domain="GENERAL")
        self.paid.script = [GOOD_REPLY]
        self.audit(old, later=[new])
        self.assertEqual((self.free.models, self.paid.models), ([], ["gemini-helium"]))

    def test_what_may_not_leave_may_not_go_along(self):
        old, new = self.pair()
        self.assertEqual([e["id"] for e in main._later(old, ["e2", "e2"])], ["e2"])
        for ids, item in ((["e1"], new), (["e1"], old), (["nope"], old)):  # earlier, itself, not there
            with self.assertRaises(HTTPException):
                main._later(item, ids)
        for change in (dict(export_state="held"), dict(export_state="controlled"), dict(title="Testbank statement", summary="My balance at Testbank.", domain="GENERAL"), dict(deleted_at=datetime.now(timezone.utc))):
            with db.SessionLocal() as s:
                s.query(db.SubmissionRow).filter_by(id="e2").update({**dict(export_state="", audit_route="", deleted_at=None), **change})
                s.commit()
            with self.assertRaises(HTTPException, msg=str(change)):
                main._later(old, ["e2"])


class Confirmed(unittest.TestCase):
    ENTRY = "Cl 0.82 and Cd 0.045, so L/D is 18.2. The span is 1,400 mm. Drag fell by 12%."

    def judge(self, said, files="", reported=()):
        return checks.judge(said, self.ENTRY + files, files, list(reported))

    def status(self, said, files="", reported=(), notice=False, opinion="VERIFIED"):
        return checks.verdict([], self.judge(said, files, reported), opinion, notice)

    def test_code_does_the_sum(self):
        right = {"checks": [{"what": "L/D", "formula": "0.82 / 0.045", "reported": 18.2}], "claims": [{"claim": "L/D is 18.2", "confirmed_by": "calculation", "check": 0}]}
        self.assertEqual(self.status(right), "VERIFIED")
        self.assertIn("PASS  L/D", self.judge(right)["log"])
        wrong = {"checks": [{"what": "L/D", "formula": "0.82 * 0.045", "reported": 18.2}]}
        self.assertEqual(self.status(wrong), "DISCREPANCY_FOUND")

    def test_the_models_word_is_not_enough(self):
        for claim in ({"claim": "It flies well", "confirmed_by": "nothing"}, {"claim": "x", "confirmed_by": "calculation", "check": 7}, {"claim": "x", "confirmed_by": "file", "quote": "made up quote"}):
            said = {"claims": [claim]}
            self.assertEqual((self.status(said), len(self.judge(said)["open"])), ("UNVERIFIED", 1), claim)
        self.assertEqual(self.status({}), "UNVERIFIED")

    def test_a_number_from_nowhere_confirms_nothing(self):
        j = self.judge({"checks": [{"what": "L/D", "formula": "777 / 42.7", "reported": 18.2}, {"what": "Range", "formula": "0.82 / 0.045", "reported": 99}]})
        self.assertEqual((len(j["open"]), j["confirmed"], j["wrong"]), (2, [], []))

    def test_a_quote_from_a_file_does(self):
        said = {"claims": [{"claim": "Span is 1400", "confirmed_by": "file", "quote": "span: 1400 mm"}]}
        self.assertEqual(self.status(said, files=" Span: 1400 mm, "), "VERIFIED")
        self.assertEqual(self.status(said, files=" Span: 1400 mm, ", notice=True), "UNVERIFIED")

    def test_a_figure_the_model_passed_over_stays_open(self):
        ok = {"claims": [{"claim": "Span", "confirmed_by": "file", "quote": "span: 1400 mm"}]}
        self.assertEqual(self.judge(ok, " Span: 1400 mm, ", [{"label": "Drag", "value": 12, "unit": "%"}])["open"], ["Drag: 12 %"])

    def test_only_plain_sums(self):
        for bad in ("__import__('os').system('x')", "().__class__", "9**9**9", "1/0", "'a'*9", "[1][0]", "x", "2 ** 400", "0.82 if 1 else 2"):
            with self.assertRaises(checks.Unclear, msg=bad):
                checks.work_out(bad, {9.0, 400.0, 0.82})
        self.assertAlmostEqual(checks.work_out("sqrt(1400 / pi) * (1 - 0.12)", {1400.0, 12.0}), 18.577, 2)

    def test_charts_figures_and_summary_keep_to_the_entry(self):
        had = checks.numbers(self.ENTRY)
        self.assertIsNone(checks.honest_chart({"data": [{"y": [18.2, 55.5]}]}, had))
        self.assertIsNotNone(checks.honest_chart({"data": [{"y": [18.2, 1400]}]}, had))
        self.assertEqual([m["label"] for m in checks.only_known([{"label": "a", "value": 18.2}, {"label": "b", "value": 55.5}], had)], ["a"])
        self.assertEqual(checks.stray("L/D is 18.2, about 1,402 mm and 55.5 more", had), ["55.5"])

    def test_the_comparison_with_the_baseline_is_made_here(self):
        rows = checks.compared([{"label": "L/D", "value": 18.2, "unit": ""}], [{"role": "baseline", "title": "R8", "metrics": [{"label": "l/d", "value": 14}]}])
        self.assertEqual(rows, ["L/D: 18.2, was 14 (+30.0%) in the baseline, R8."])


class Button(Base):
    def press(self, origin="http://localhost:3000", **given):
        started = mock.AsyncMock()
        with mock.patch.object(auditor, "audit_stored", started), mock.patch.object(main, "get_submission", side_effect=db.get_submission), mock.patch.object(main, "ALLOWED_ORIGINS", {"http://localhost:3000"}):
            try:
                return run(main.api_run_audit("e1", SimpleNamespace(headers={"origin": origin} if origin else {}), main.AuditRequest(**given))), started
            except HTTPException as exc:
                return exc.status_code, started

    def test_neon_and_an_ok_only_from_our_own_pages(self):
        self.add(**DRONE)
        for given in ({"neon": True}, {"approve_usd": 0.4}):
            self.assertEqual(self.press(origin=None, **given)[0], 403)
        self.assertEqual(self.press(neon=True, approve_usd=0.4)[1].call_args.kwargs, {"best": True, "approved": 400_000, "later": []})

    def test_an_ok_is_never_for_more_than_the_months_cap(self):
        self.add(**DRONE)
        cap = fake_router.CAP / 1e6
        self.assertEqual(self.press(approve_usd=cap)[1].call_args.kwargs["approved"], fake_router.CAP)
        main.auditor.IN_FLIGHT.discard("e1")
        code, started = self.press(approve_usd=cap + 0.01)
        self.assertEqual((code, started.called), (422, False))
        self.assertEqual(self.press(origin=None, approve_usd=cap + 0.01)[0], 403)  # a stranger doesn't learn the limit
        for bad in (float("inf"), float("nan"), -1):
            with self.assertRaises(ValueError):
                main.AuditRequest(approve_usd=bad)

    def test_without_the_owners_limits_an_ok_goes_no_further_than_the_low_cap(self):
        self.add(**DRONE)
        self.router.away = True
        low = spend.CAP / 1e6
        self.assertLess(spend.CAP, fake_router.CAP)
        code, started = self.press(approve_usd=low + 0.01)
        self.assertEqual((code, started.called), (422, False))
        self.assertNotEqual(self.press(approve_usd=low)[0], 422)

    def test_neon_isnt_for_other_work_and_finances_never_start(self):
        self.add(**SHOP)
        self.assertEqual(self.press(neon=True)[0], 409)
        self.add(**{**DRONE, "summary": "my portfolio"})
        self.assertEqual(self.press()[0], 409)

    def test_status_shows_money_and_what_is_left_and_no_key(self):
        spend.spending.keep(spend.spending.reserve("x", "gemini-helium", 1_200_000))
        s = run(main.api_audit_status())
        self.assertEqual((s["paid"]["spent_usd"], s["paid"]["cap_usd"], s["paid"]["stopped"], s["left_today"]), (1.2, 4.0, False, {"free": 40, "paid": 14}))  # 14 of the dearest still fit under the made-up cap
        spend.spending.keep(spend.spending.reserve("x", "gemini-helium", 2_400_000))
        s = run(main.api_audit_status())
        self.assertEqual((s["paid"]["stopped"], s["left_today"]["paid"], self.press.__self__.add(**DRONE)["audit_route"]), (True, 0, "drone"))
        self.assertEqual(self.press()[0], 409)

    def test_a_light_check_is_marked_until_a_better_one_is_done(self):
        item = self.add(**{**DRONE, "audit_status": "VERIFIED", "executive_summary": "ok", "audit_model": "gemini-3.1-flash-lite"})
        self.assertTrue(item["audit_light"])
        self.paid.script = [GOOD_REPLY]
        self.assertFalse(self.audit(item)["audit_light"])


class Keys(unittest.TestCase):
    def test_no_key_reaches_a_message(self):
        with mock.patch.dict(os.environ, {"GEMINI_PAID_API_KEY": "zz-secret-123", "GEMINI_API_KEY": "yy-other-456"}):
            said = quota.hide_keys("bad key zz-secret-123, yy-other-456, AIzaSyAbc-1_d and AQ.Ab8-x_y.")
        self.assertEqual(said, "bad key [key], [key], [key] and [key].")

    def test_the_settings_template_has_none(self):
        path = os.path.join(os.path.dirname(__file__), "..", "..", ".env.example")
        if os.path.exists(path):
            with open(path, encoding="utf8") as f:
                rows = [r.strip() for r in f if r.startswith(("GEMINI_API_KEY", "GEMINI_PAID_API_KEY", "MERLIN_PRIVATE_WORDS"))]
            self.assertEqual(rows, ["GEMINI_API_KEY=", "GEMINI_PAID_API_KEY=", "MERLIN_PRIVATE_WORDS="])


if __name__ == "__main__":
    unittest.main()
