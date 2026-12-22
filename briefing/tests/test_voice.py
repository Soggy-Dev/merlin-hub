"""How text is turned into speech, and when nothing may be said. The model itself is only asked if it is on this computer."""
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

try:
    import cryptography  # noqa: F401
except ImportError:
    raise unittest.SkipTest("cryptography is not installed")

from briefing import voice
from briefing.private import Private, Refusal


class Words(unittest.TestCase):
    def test_marks_are_not_read_out(self):
        self.assertEqual(voice.spoken("## Title\n- One [link](https://a.b/c) & **more**\n\n| a | b |\n|---|---|"), "Title. One link and more. a b.")
        self.assertEqual(voice.spoken("See https://example.com/x?y. It is 41°F."), "See example.com. It is 41 degrees.")
        self.assertNotIn("print", voice.spoken("Run:\n```\nprint(1)\n```\nDone."))

    def test_pieces_are_short_and_lose_nothing(self):
        text = " ".join(f"Sentence number {n} is here." for n in range(60)) + " " + "word " * 600
        parts = voice.pieces(text)
        self.assertTrue(all(0 < len(p) <= voice.LONGEST for p in parts))
        self.assertEqual("".join(" ".join(parts).split()), "".join(voice.spoken(text).split()))
        self.assertEqual(voice.pieces("  \n --- \n"), [])


class Manner(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.me = Private({"vault": str(Path(folder.name) / "v"), "port": 1, "hall": [], "data_path": folder.name}, lambda w, b: {}, lambda w, p, q: {})
        self.addCleanup(lambda: self.me.vault._hold and self.me.vault._hold.close())

    def at(self, clock):
        with mock.patch("briefing.private.time.strftime", return_value=clock):
            return self.me.how()["hush"]

    def test_quiet_hours_pass_midnight(self):
        self.assertEqual([self.at(c) for c in ("21:59", "22:00", "03:00", "06:59", "07:00", "12:00")], [False, True, True, True, False, False])
        self.me.tune({"from": "13:00", "to": "14:00"})
        self.assertEqual([self.at(c) for c in ("12:59", "13:30", "14:00", "23:00")], [False, True, False, False])
        self.me.tune({"quiet": False})
        self.assertFalse(self.at("13:30"))

    def test_only_known_settings(self):
        for bad in ({"voice": "x"}, {"volume": 101}, {"volume": True}, {"muted": 1}, {"from": "25:00"}, {"hush": True}):
            with self.assertRaises(Refusal):
                self.me.tune(bad)
        self.assertEqual(self.me.tune({"voice": "george", "volume": 40})["voice"], "george")

    def test_without_the_model_it_says_so(self):
        self.assertFalse(self.me.how()["here"])
        with self.assertRaises(Refusal):
            self.me.say({"text": "Hello."})


if __name__ == "__main__":
    unittest.main()
