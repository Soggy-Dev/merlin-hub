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

from briefing import spoken, voice
from briefing.aloud import aloud
from briefing.private import Private, Refusal


class Words(unittest.TestCase):
    def test_marks_are_not_read_out(self):
        self.assertEqual(voice.spoken("## Title\n- One [link](https://a.b/c) & **more**\n\n| a | b |\n|---|---|"), "Title. One link and more. A b.")
        self.assertEqual(voice.spoken("See https://example.com/x?y. It is 41°F."), "See example.com. It is forty-one degrees.")
        self.assertNotIn("print", voice.spoken("Run:\n```\nprint(1)\n```\nDone."))

    def test_said_as_a_person_says_it(self):
        for written, said in {
            "It’s Tuesday, December 22.": "It’s Tuesday, December the twenty-second.", "Dec. 1, 2026 and 3 March": "December the first, twenty twenty-six and March the third", "On 2026-01-30.": "On January the thirtieth, twenty twenty-six.",
            "at 9:30 AM": "at half past nine in the morning", "by 9 p.m. Then": "by nine at night. Then", "from 12:00 PM": "from noon", "at 4:05 PM": "at four oh five in the afternoon", "at 6:45 pm": "at quarter to seven in the evening", "at 17:35": "at seventeen thirty-five",
            "a 1986 death": "a nineteen eighty-six death", "in 2006, 2026": "in two thousand and six, twenty twenty-six", "the 1990s": "the nineteen nineties", "2000 people": "two thousand people", "1,986 homes": "one thousand nine hundred and eighty-six homes",
            "$1,234.56": "about one thousand two hundred and thirty-five dollars", "$12.50": "twelve dollars and fifty cents", "$1": "one dollar", "$0.05": "five cents", "-$3.5B": "minus three point five billion dollars", "$40 million": "forty million dollars", "$5, then": "five dollars, then", "up 6.8%": "up six point eight percent",
            "May 22% rise": "May twenty-two percent rise", "won 3:2": "won three to two", "I may 5 times": "I may five times"}.items():
            self.assertEqual(aloud(written), said)

    def test_units_and_what_they_stand_for(self):
        for written, said in {
            "It gives 60 Nm.": "It gives sixty newton meters.", "It weighs 12.76 kg.": "It weighs about twelve point eight kilos.", "The motor gives 60 nm.": "The motor gives sixty newton meters.", "Blue light has 450 nm.": "Blue light has four hundred and fifty nanometers.",
            "a chip on a 3 nm process": "a chip on a three nanometer process", "The ship has a range of 50 nm.": "The ship has a range of fifty nautical miles.", "4.70 Nm/kg": "four point seven newton meters per kilo", "1 kg, 1.0 m": "one kilo, one meter", "exactly 12.76 kg": "exactly twelve point seven six kilos",
            "roughly 12.76 kg": "roughly twelve point eight kilos", "a 12.76 kg wing": "a twelve point eight kilo wing", "9.81 m/s²": "nine point eight one meters per second squared", "1.2 kg/m³": "one point two kilos per cubic meter", "12-20 mm": "twelve to twenty millimeters", "-5 °C": "minus five degrees Celsius",
            "48,750 rpm": "about forty-eight thousand eight hundred revolutions per minute", "Dec 28 in 2026": "December the twenty-eighth in twenty twenty-six", "10 in wide": "ten inches wide", "5 min. Then": "five minutes. Then", "10 km/h": "ten kilometers an hour", "4 GB": "four gigabytes", "12.76%": "about twelve point eight percent"}.items():
            self.assertEqual(aloud(written), said)
        for name in ("R9", "V999", "2.0.25", "M4", "2 A students"):
            self.assertIn(name.split()[-1], voice.spoken(f"It is {name} here."))

    def test_a_list_and_signs_become_sentences(self):
        self.assertEqual(voice.spoken("- Drag: 41.23 N\n- L/D: ~7.5"), "Drag is about forty-one point two newtons. Lift to drag ratio is about seven point five.")
        self.assertEqual(voice.spoken("It is light (about 3 kg) — and cheap, e.g. $5."), "It is light, about three kilos, and cheap, for example five dollars.")
        for text in ("60 Nm, 12.76 kg and 3:2 on Dec 28 at 5:30 PM for $1,234.56", "- Drag: 41.23 N\n- L/D: 7.52"):
            once = voice.spoken(text)
            self.assertEqual(voice.spoken(once), once)  # the pieces go through it a second time
            self.assertNotRegex(once, r"[\d$%/]")

    def test_he_only_stops_where_a_person_would(self):
        for text in ("Iron Man is a 2008 superhero film about an industrialist who builds a mechanized suit. It began a long series.", "Rayleigh scattering causes the sky to appear blue. Gas molecules scatter blue light more.",
                     "A jet engine draws in air, compresses it, and ignites it with fuel. The exhaust pushes the aircraft forward, which is why it must be hot and fast, and also why it is so loud on the ground."):
            for p in voice.pieces(text):
                self.assertRegex(p, r"[.!?,;:]$")
        self.assertEqual(voice.pieces("The model sees what nobody else has noticed so far because it reads every single one of these long reports from the first page to the last page.")[0], "The model sees what nobody else has noticed so far")

    def test_pieces_are_short_and_lose_nothing(self):
        text = " ".join(f"Sentence number {n} is here." for n in range(60)) + " " + "word " * 600
        parts = voice.pieces(text)
        self.assertTrue(all(0 < len(p) <= voice.LONGEST for p in parts))
        self.assertEqual("".join(" ".join(parts).split()), "".join(voice.spoken(text).split()))
        self.assertEqual(voice.pieces("  \n --- \n"), [])

    def test_the_first_piece_is_short_so_that_he_is_heard_soon(self):
        for text, first in {"One moment, Sir.": "One moment, Sir.", "You are up 2% over the last month, Sir, while the S&P managed three, and nothing else asks for you.": "You are up two percent over the last month, Sir,",
                            "Three things are waiting for you, Sir. I would start with the hinge test.": "Three things are waiting for you, Sir."}.items():
            self.assertEqual(voice.pieces(text)[0], first)
        self.assertFalse(any(p.endswith("1,") for p in voice.pieces("It cost 1,234 dollars and 1,500 more at the very first and only shop in town.")))  # never inside a number

    def test_a_long_name_does_not_hold_him_up(self):
        self.assertEqual(spoken.plain_name("Demo Index Funds - Demo Total Market Index Fund ETF Shares"), "Demo Total Market")
        self.assertEqual(spoken.plain_name("Demo Motors, Inc. Common Stock"), "Demo Motors")
        self.assertLess(len(voice.pieces("The Greater Sampleville Public Works Improvement Society is up 3 percent over the last month and nobody knows quite why that is.")[0]), 100)

    def test_he_listens_by_himself_and_captions_are_off(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            me = Private({"vault": str(Path(d) / "v"), "port": 1, "hall": [], "data_path": d}, lambda w, b: {}, lambda w, p, q: {})
            me.home.note("voice", {"wake": False, "volume": 60})  # what an older version kept
            how = me.how()
            self.assertEqual((how["listen"], how["captions"], how["volume"], me.deaf()), (True, False, 60, "locked" if how["locked"] else ""))
            me.playing = lambda: "demo.exe"
            me._game = (0.0, "")
            me.game()
            time.sleep(0.2)
            self.assertEqual((me.game(), me.open()), ("demo.exe", False))
            me.tune({"muted": True})
            self.assertEqual(me.deaf(), "muted")
            me.vault._hold and me.vault._hold.close()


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
