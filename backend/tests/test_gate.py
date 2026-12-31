"""What the hub does with the router: the check before anything leaves, export control, the one ledger and the graphics card. Made-up entries, nothing is sent."""
import os
import sys
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi import HTTPException  # noqa: E402

import auditor  # noqa: E402
import db  # noqa: E402
import main  # noqa: E402
import mcp_tools  # noqa: E402
import merlin_router  # noqa: E402
import spend  # noqa: E402
import usage  # noqa: E402
from test_audit_gating import GOOD_REPLY, counts, run  # noqa: E402
from test_routing import DRONE, SHOP, Base  # noqa: E402

HERE = SimpleNamespace(headers={"origin": "http://localhost:3100"})
ELSEWHERE = SimpleNamespace(headers={})


class Gate(Base):
    def setUp(self):
        super().setUp()
        self.addCleanup(db._export_topics.clear)
        hold = mock.patch.object(db, "_hold", True)
        hold.start()
        self.addCleanup(hold.stop)

    def audit(self, sub_id="e1", **given):
        item = self.add(sub_id, **given) if given else db.get_submission(sub_id)
        return run(auditor.audit_stored(item))

    def nothing_sent(self):
        self.assertEqual((self.free.calls, self.paid.calls), ([], []))

    def test_what_is_sent_was_checked(self):
        self.paid.script = [GOOD_REPLY]
        self.audit(**DRONE)
        asked, sent = self.router.dlp()[-1], self.paid.calls[0]["messages"][1]["content"]
        sent = sent if isinstance(sent, str) else sent[0]["text"]
        self.assertEqual((asked["destination"], asked["engineering"]), (merlin_router.PAID, True))
        self.assertIn(sent.strip(), asked["text"])

    def test_a_key_or_money_in_it_stops_it(self):
        for n, (kind, status) in enumerate((("secret", "AUDIT_DEFERRED"), ("scanner", "AUDIT_DEFERRED"), ("finance", "AUDIT_SKIPPED"))):
            self.router.kinds = [kind]
            for what, work in (("d", DRONE), ("s", SHOP)):
                got = self.audit(f"{what}{n}", **work)
                self.assertEqual((got["audit_status"], got["discrepancies"]), (status, []))
        self.nothing_sent()

    def test_no_router_nothing_leaves(self):
        self.router.away = True
        for sub_id, work in (("d", DRONE), ("s", SHOP)):
            got = self.audit(sub_id, **work)
            self.assertEqual(got["audit_status"], "AUDIT_DEFERRED")
            self.assertIn("router on this PC isn't running", got["executive_summary"])
        self.nothing_sent()

    def test_waiting_for_an_audit_ends_without_the_router(self):
        self.router.away = True
        with mock.patch.object(spend, "spending", spend.RouterSpending(spend.spending._engine)), self.assertRaises(HTTPException) as no:
            run(main.api_audit_status())
        self.assertEqual(no.exception.status_code, 503)
        self.assertEqual(run(main.api_audits_running()), {"audits_in_flight": []})

    def test_a_part_number_makes_it_engineering_work(self):
        self.router.kinds, self.paid.script = ["cad"], [GOOD_REPLY]
        self.audit(**SHOP)
        self.assertEqual((len(self.free.calls), len(self.paid.calls)), (0, 1))

    def test_a_failed_paid_audit_is_put_off_and_nothing_else_is_tried(self):
        self.router.kinds = []
        with mock.patch.object(auditor, "paid_client", None), mock.patch.object(auditor, "PAID_PROBLEM", "it isn't switched on yet"):
            self.assertEqual(self.audit(**DRONE)["audit_status"], "AUDIT_DEFERRED")
        self.nothing_sent()

    # --- export control
    def test_words_make_it_wait_for_the_owner(self):
        for n, words in enumerate(("Falls under ITAR.", "The part is EAR99.", "Needs an export license.", "For a military customer.", "A DoD program.")):
            got = self.add(f"h{n}", **{**SHOP, "summary": words}, rating="noise")
            self.assertEqual((got["export_state"], got["rating"], got["asks"]), ("held", "needs_you", "Say whether it is export controlled"), words)
            self.assertEqual(self.audit(f"h{n}")["export_state"], "held")
        for n, words in enumerate(("I hear it with one ear, early this year.", "A clear export of the CSV file.", "The armyworm is a pest.", "Wear and tear.")):
            self.assertEqual(self.add(f"c{n}", **{**SHOP, "summary": words})["export_state"], "", words)
        self.nothing_sent()

    def test_nothing_waits_unless_the_owner_wants_it(self):
        with self.assertRaises(HTTPException):
            run(main.api_set_export_hold(main.ExportHoldRequest(on=False), ELSEWHERE))
        run(main.api_set_export_hold(main.ExportHoldRequest(on=False), HERE))
        self.router.kinds, self.paid.script = ["export"], [GOOD_REPLY]
        self.assertEqual(self.add(**{**DRONE, "summary": "For a military use. 20 runs of 6 minutes each, so 120 minutes."})["export_state"], "")
        self.audit()
        self.assertEqual((len(self.paid.calls), db.get_submission("e1")["export_state"]), (1, ""))
        run(main.api_set_export_hold(main.ExportHoldRequest(on=True), HERE))
        db._hold = False
        db.read_export_topics()  # after a restart
        self.assertEqual(run(main.api_export_topics()), {"topics": [], "hold": True})
        self.assertEqual(self.add("e2", **{**SHOP, "summary": "For the army."})["export_state"], "held")

    def test_the_owner_answers(self):
        self.add(**{**DRONE, "summary": "For a military use. 20 runs of 6 minutes each, so 120 minutes."})
        with self.assertRaises(HTTPException) as no:
            run(main.api_run_audit("e1", HERE))
        self.assertEqual(no.exception.status_code, 409)
        with self.assertRaises(HTTPException) as no:  # an agent can't answer for the owner
            run(main.api_update_submission("e1", main.FlagsRequest(export="cleared"), ELSEWHERE))
        self.assertEqual(no.exception.status_code, 403)
        run(main.api_update_submission("e1", main.FlagsRequest(export="cleared"), HERE))
        self.paid.script = [GOOD_REPLY]
        self.audit()
        self.assertEqual(len(self.paid.calls), 1)
        self.assertTrue(self.router.dlp()[-1]["cleared"])
        run(main.api_update_submission("e1", main.FlagsRequest(export="controlled"), HERE))
        self.audit()
        self.assertEqual(len(self.paid.calls), 1)  # the earlier audit stays, and nothing new was sent
        self.assertIn("export controlled", db.get_submission("e1")["audit_note"])

    def test_a_whole_project(self):
        self.add(**DRONE)
        with self.assertRaises(HTTPException):
            run(main.api_set_export_topic(main.ExportTopicRequest(topic="ENGINEERING", on=True), ELSEWHERE))
        self.assertEqual(run(main.api_set_export_topic(main.ExportTopicRequest(topic="ENGINEERING", on=True), HERE)), {"topics": ["ENGINEERING"]})
        self.assertEqual(self.audit()["export_state"], "controlled")
        self.nothing_sent()
        db._export_topics.clear()
        db.read_export_topics()  # after a restart
        self.assertEqual(db.export_topics(), ["ENGINEERING"])
        run(main.api_set_export_topic(main.ExportTopicRequest(topic="ENGINEERING", on=False), HERE))
        self.assertEqual(db.get_submission("e1")["export_state"], "")

    def test_cloud_agents_do_not_see_it(self):
        self.add("open", **SHOP)
        self.add("held", **{**SHOP, "summary": "For the army."})
        self.add("mine", **SHOP)
        db.set_export("mine", "controlled")
        self.add("wing", **DRONE)
        db.set_export_topic("ENGINEERING", True)
        listed = mcp_tools.call_read_tool("list_submissions", {})
        self.assertEqual([s["id"] for s in listed["submissions"]], ["open"])
        for sub_id in ("held", "mine", "wing"):
            with self.assertRaises(mcp_tools.ToolError):
                mcp_tools.call_read_tool("get_submission", {"submission_id": sub_id})
            db.add_reply(sub_id, "Go on.")
        self.assertEqual(db.pending_replies("CLAUDE"), [])
        self.assertEqual(len(db.list_submissions()), 4)  # the owner's own pages show everything

    def test_auto_audit_leaves_it_alone(self):
        self.add(**{**SHOP, "summary": "For the army."}, auto_state="waiting")
        self.assertEqual(db.list_auto(datetime.now(timezone.utc)), [])

    # --- the graphics card
    def test_an_audit_waits_until_the_game_is_over(self):
        self.router.card, self.free.script = "A game is using the graphics card", [GOOD_REPLY]
        self.slept.side_effect = lambda s: setattr(self.router, "card", "") if self.slept.await_count > 3 else None
        self.audit(**{**SHOP, "summary": "Something without a clear sign: 20 of 6 is 120."})
        self.assertGreaterEqual(self.slept.await_count, 4)
        self.assertEqual([c.args for c in self.slept.await_args_list[:4]], [(auditor.CARD_SECONDS,)] * 4)
        self.assertTrue(self.gemma.calls)

    def test_other_work_is_tried_again_later(self):
        self.router.card = "You paused the local models"
        self.assertFalse(run(auditor.sort_entry(self.add(**SHOP))))
        self.assertEqual(self.gemma.calls, [])


class OneLedger(Base):
    def setUp(self):
        super().setUp()
        self.new, self.old = spend.RouterSpending(spend.spending._engine), spend.Spending(spend.spending._engine)

    def used(self, a, b, c):
        return SimpleNamespace(prompt_tokens=a, completion_tokens=b, total_tokens=c)

    def test_switching_back_and_forth_loses_nothing(self):
        self.old.keep(self.old.reserve("x", "gemini-helium", 1_000_000))
        row = self.new.reserve("y", "gemini-helium", 500_000)
        self.assertEqual((self.new.spent(), self.old.spent()), (1_500_000, 1_500_000))
        self.assertEqual(self.new.settle(row, "gemini-helium", self.used(2000, 1000, 6000)), 33_000)
        self.assertEqual((self.new.spent(), self.old.spent()), (1_033_000, 1_033_000))
        self.old.keep(self.old.reserve("z", "gemini-helium", 100_000))  # back on v1 for a while
        self.assertEqual((self.new.spent(), self.old.spent()), (1_133_000, 1_133_000))
        self.assertEqual(self.new.summary()["requests"], 3)

    def test_away_or_full_means_no(self):
        self.old.keep(self.old.reserve("x", "gemini-helium", 2_900_000))
        with self.assertRaises(spend.Stopped):
            self.new.reserve("y", "gemini-helium", 1_200_000)
        self.router.away = True
        for what in (self.new.spent, lambda: self.new.reserve("y", "gemini-helium", 1)):
            with self.assertRaises(spend.Stopped):
                what()

    def test_the_day_is_counted_in_both(self):
        engine = counts()._engine
        there = {}

        def ask(path, body=None, seconds=6):
            if path == "/calls/on":
                return {"m": [there.get("m", 0), 0]}
            now = max(there.get("m", 0), body["at_least"])
            if now >= body["cap"]:
                return {"ok": False}
            there["m"] = now + 1
            return {"ok": True}
        with mock.patch.object(merlin_router, "ask", ask):
            both = usage.RouterCounts(engine)
            self.assertTrue(both.take("2026-12-10", "m", 3))
            there["m"] = 2  # a task of the router itself used the key
            self.assertTrue(both.take("2026-12-10", "m", 3))
            self.assertFalse(both.take("2026-12-10", "m", 3))
            self.assertEqual((both.on("2026-12-10"), usage.Counts(engine).on("2026-12-10")), ({"m": (3, 0)}, {"m": (2, 0)}))
            self.assertTrue(both.take("2026-12-10", "gemma", None))  # the local model has no cap and needs no router


class OldRouting(Base):
    def test_v1_asks_the_router_nothing_but_export_control_holds(self):
        self.free.script = [GOOD_REPLY]
        with mock.patch.object(merlin_router, "V2", False), mock.patch.object(db, "_hold", True):
            run(auditor.audit_stored(self.add(**SHOP)))
            got = run(auditor.audit_stored(self.add("e2", **{**SHOP, "summary": "For the army."})))
        self.assertEqual((len(self.free.calls), self.router.asked, got["export_state"]), (1, [], "held"))


if __name__ == "__main__":
    unittest.main()
