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
from briefing.aloud import aloud
from briefing.private import Private, Refusal


class Words(unittest.TestCase):
    def test_marks_are_not_read_out(self):
        self.assertEqual(voice.spoken("## Title\n- One [link](https://a.b/c) & **more**\n\n| a | b |\n|---|---|"), "Title. One link and more. a b.")
        self.assertEqual(voice.spoken("See https://example.com/x?y. It is 41°F."), "See example.com. It is 41 degrees.")
        self.assertNotIn("print", voice.spoken("Run:\n```\nprint(1)\n```\nDone."))

    def test_said_as_a_person_says_it(self):
        for written, said in {
            "It’s Tuesday, December 22.": "It’s Tuesday, December the twenty-second.", "Dec. 1, 2026 and 3 March": "December the first, twenty twenty-six and March the third", "On 2026-01-30.": "On January the thirtieth, twenty twenty-six.",
            "at 9:30 AM": "at half past nine in the morning", "by 9 p.m. Then": "by nine at night. Then", "from 12:00 PM": "from noon", "at 4:05 PM": "at four oh five in the afternoon", "at 6:45 pm": "at quarter to seven in the evening", "at 17:35": "at seventeen thirty-five",
            "a 1986 death": "a nineteen eighty-six death", "in 2006, 2026": "in two thousand and six, twenty twenty-six", "the 1990s": "the nineteen nineties", "2000 people": "2000 people", "1,986 homes": "1,986 homes",
            "$1,234.56": "1,234 dollars and 56 cents", "$1": "1 dollar", "$0.05": "5 cents", "-$3.5B": "minus 3.5 billion dollars", "$40 million": "40 million dollars", "$5, then": "5 dollars, then", "up 6.8%": "up 6.8 percent",
            "May 22% rise": "May 22 percent rise", "won 3:2": "won 3:2", "I may 5 times": "I may 5 times"}.items():
            self.assertEqual(aloud(written), said)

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
        for bad in ({"voice": "x"}, {"volume": 101}, {"volume": True}, {"muted": 1}, {"from": "25:00"}, {"hush": True}, {"speed": 2}, {"speed": True}, {"banker_volume": -1}):
            with self.assertRaises(Refusal):
                self.me.tune(bad)
        self.assertEqual(self.me.tune({"voice": "george", "volume": 40})["voice"], "george")
        self.assertEqual(self.me.tune({"banker_speed": 0.9})["banker_speed"], 0.9)

    def test_an_old_level_is_forgotten(self):
        self.me.home.note("voice", {"voice": "fable", "level": "unfiltered", "banker_level": "casual"})
        how = self.me.how()
        self.assertEqual(how["voice"], "fable")
        self.assertFalse({"level", "banker_level", "levels"} & set(how))
        with self.assertRaises(Refusal):
            self.me.tune({"level": "unfiltered"})
        self.assertEqual(self.me.tune({"volume": 50})["voice"], "fable")

    def test_without_the_model_it_says_so(self):
        self.assertFalse(self.me.how()["here"])
        with self.assertRaises(Refusal):
            self.me.say({"text": "Hello."})


if __name__ == "__main__":
    unittest.main()
