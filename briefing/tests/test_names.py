"""Names that were nearly understood are set right, and ordinary words are left alone. All names here are made up."""
import unittest

from briefing import names

try:
    import wordfreq  # noqa: F401
except ImportError:
    raise unittest.SkipTest("wordfreq is not installed")

MINE = ["Merlin", "UMOK", "ZQI", "Quadhopper", "Brightwinds", "Vertex", "Fluent"]


class Mending(unittest.TestCase):
    def test_close_mistakes_are_set_right(self):
        for heard, meant in {"How likely is it U-Mok rebounds?": "How likely is it UMOK rebounds?", "is it eumok's rebound": "is it UMOK's rebound", "How did Z.Q.I. do": "How did ZQI do", "how did Z Q I do?": "how did ZQI do?",
                             "due from bright winds.": "due from Brightwinds.", "the quad hopper test": "the Quadhopper test", "what needs me in M.E.R.L.I.N. today": "what needs me in Merlin today"}.items():
            self.assertEqual(names.mend(heard, MINE), (meant, ""), heard)

    def test_ordinary_words_are_never_changed(self):
        for t in ("I would like to hear from you", "the latest vortex entry", "a fluid simulation", "you make me happy", "a bright wind today", "should you make a list", "the vertex of the fluent curve", "due from fair ones."):
            self.assertEqual(names.mend(t, MINE), (t, ""))

    def test_if_ordinary_words_sound_like_a_name_he_asks(self):
        self.assertEqual(names.mend("How likely is it you mock rebounds?", MINE), ("How likely is it you mock rebounds?", "How likely is it UMOK rebounds?"))

    def test_what_counts_as_a_name(self):
        self.assertEqual(names.unusual("The Quadhopper wing test 2 with Zqifoil"), ["Quadhopper", "Zqifoil"])


if __name__ == "__main__":
    unittest.main()
