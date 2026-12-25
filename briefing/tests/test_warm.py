"""Staying loaded: what is loaded, what sends it away, and when it comes back. No model, no card and no router are touched."""
import io
import json
import unittest
from unittest import mock

from briefing import brain, warm

CFG = {"brain": {"gemma": {"url": "http://127.0.0.1:1", "model": "g:small", "free_gb": 4, "graphics_gb": 5}, "smart": {"model": "g:big", "free_gb": 5, "graphics_gb": 6}}}


class Ollama:
    """Behaves like it: one model at a time, loaded anew for another name or context."""
    def __init__(self, there=""):
        self.there, self.context, self.loads, self.stays = there, 8192 if there else 0, 0, []

    def __call__(self, req, timeout=0):
        if isinstance(req, str):
            return io.BytesIO(json.dumps({"models": [{"name": self.there}] if self.there else []}).encode())
        b = json.loads(req.data)
        if b.get("keep_alive") == 0:
            self.there = ""
        elif (self.there, self.context) != (b["model"], b["options"]["num_ctx"]):
            self.there, self.context, self.loads = b["model"], b["options"]["num_ctx"], self.loads + 1
        self.stays.append(b.get("keep_alive"))
        return io.BytesIO(json.dumps({"message": {"content": "ready"}}).encode())


class Staying(unittest.TestCase):
    def setUp(self):
        self.ollama, self.free, self.card, self.now = Ollama(), 12.0, "", 1000.0
        for p in (mock.patch("urllib.request.urlopen", lambda *a, **k: self.ollama(*a, **k)), mock.patch.object(brain, "memory", lambda: {"free": self.free}), mock.patch.object(warm, "memory", lambda: {"free": self.free}),
                  mock.patch.object(warm, "card", lambda: self.card), mock.patch.object(brain, "card_taken", lambda: self.card), mock.patch.object(brain.machine, "simulation", lambda: "")):
            p.start()
            self.addCleanup(p.stop)
        self.graphics = 3.0
        p = mock.patch.object(warm.machine, "graphics_free", lambda: self.graphics)
        p.start()
        self.addCleanup(p.stop)
        self.warm = warm.Warm(CFG, brain.Gemma(CFG), clock=lambda: self.now)
        self.warm.speak()

    def looks(self, n=1, seconds=5):
        for _ in range(n):
            self.warm.look()
            self.now += seconds

    def test_the_better_one_is_loaded_once_and_stays(self):
        self.assertFalse(self.warm.state()["ready"])
        self.looks(500)
        self.assertEqual((self.ollama.there, self.ollama.loads, self.warm.state()), ("g:big", 1, {"ready": True, "model": True, "why": ""}))
        self.assertGreater(len(self.ollama.stays), 3)  # told again before Ollama lets it go
        self.assertLess(warm.RENEW, 30 * 60 / 2)

    def test_everything_uses_the_one_that_is_loaded(self):
        self.looks()
        for g in (brain.Gemma(CFG), brain.Gemma(CFG, smart=True), brain.smart(CFG, brain.Gemma(CFG)), brain.quick(CFG, brain.Gemma(CFG))):
            g.ask("s", "t")
        self.assertEqual((self.ollama.loads, self.ollama.there, set(self.ollama.stays)), (1, "g:big", {"30m"}))  # also after a use that would let it go

    def test_a_solver_or_a_game_gets_the_card_and_it_comes_back(self):
        self.looks()
        for who in ("Fluent is using the graphics card", "demo.exe is using the graphics card"):
            self.card = who
            self.looks(3)
            self.assertEqual((self.ollama.there, self.warm.state()), ("", {"ready": True, "model": False, "why": who}))
            self.card = ""
            self.looks()
            self.assertEqual((self.ollama.there, self.warm.state()["model"]), ("g:big", True))
        self.assertEqual(self.ollama.loads, 3)

    def test_the_large_ears_come_last_and_leave_first(self):
        did = []
        ears = mock.Mock(here=True, card=None)
        ears.lift.side_effect = lambda free: (did.append("up"), setattr(ears, "card", True))
        ears.drop.side_effect = lambda: (did.append("down"), setattr(ears, "card", None))
        self.warm.ears = ears
        self.looks()
        self.assertEqual((did, self.ollama.there), ([], "g:big"))  # the language model first
        self.looks(3)
        self.assertEqual(did, ["up"])
        self.card = "demo.exe is using the graphics card"
        self.looks(3)
        self.assertEqual(did, ["up", "down"])
        self.card = ""
        self.now += 200
        self.looks(3)
        self.assertEqual((did, self.ollama.there), (["up", "down", "up"], "g:big"))
        self.ollama.there = ""  # it was sent away: it needs more room than is left beside the ears
        self.looks()
        self.now += 700
        self.looks()
        self.assertEqual((did[-1], self.ollama.there), ("down", "g:big"))

    def test_the_large_ears_come_first_when_both_fit(self):
        """Until they are there the smaller ones listen, and they make more mistakes."""
        did = []
        ears = mock.Mock(here=True, card=None)
        ears.lift.side_effect = lambda free: (did.append(self.ollama.there), setattr(ears, "card", True))
        self.warm.ears, self.graphics = ears, 7.6
        self.warm.speak()
        self.assertEqual(did, [""])  # before the language model
        self.graphics = 6.6
        self.looks(3)
        self.assertEqual((self.ollama.there, ears.drop.called), ("g:big", False))
        ears.card, self.graphics, ears.lift.side_effect = None, 1.4, lambda free: did.append(free)
        self.looks(12)
        self.assertEqual(did[1:], [1.4] * 3)  # no room: asked again every twenty seconds
        self.card, self.graphics = "demo.exe is using the graphics card", 7.6
        self.warm.speak()
        self.assertEqual(len(did), 4)  # a game goes first

    def test_little_memory_sends_it_away_and_it_does_not_come_and_go(self):
        self.looks()
        self.free = 1.0
        self.looks()
        self.assertTrue(self.ollama.there)  # one short dip is nothing
        self.looks()
        self.assertEqual((self.ollama.there, self.warm.state()["why"]), ("", "memory is short"))
        self.free = 5.0  # what it left behind itself
        self.looks(300)
        self.assertEqual(self.ollama.there, "")
        self.free = 9.0
        self.looks()
        self.assertEqual((self.ollama.there, self.ollama.loads), ("g:big", 2))

    def test_a_brain_elsewhere_and_broken_ears_do_not_stop_it(self):
        ears = mock.Mock(here=True)
        ears.hear.side_effect = OSError
        w = warm.Warm(CFG, None, ears, lines=mock.Mock(side_effect=ValueError))
        w.speak()
        w.look()
        self.assertTrue(w.state()["ready"])
