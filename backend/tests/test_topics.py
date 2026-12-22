"""The topic list itself. Run with the other tests: docker compose exec backend python -m unittest discover -s tests -v"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import topics  # noqa: E402


class TopicTests(unittest.TestCase):
    def test_names_of_today_and_older_ones(self):
        self.assertEqual((topics.exact("software"), topics.exact("AEROSPACE"), topics.exact(None)), ("SOFTWARE", None, None))
        self.assertEqual((topics.resolve("AEROSPACE"), topics.resolve("apparel"), topics.resolve("MARS")), ("ENGINEERING", "BUSINESS", None))

    def test_words_are_whole_words_and_nothing_found_is_the_last_topic(self):
        self.assertEqual(topics.by_words("Docker deploy fails", "the backend", []), "SOFTWARE")
        self.assertEqual(topics.by_words("Border story", "", []), "CREATIVE")  # not the 'order' in 'border'
        self.assertEqual(topics.by_words("Hello", "", []), topics.DEFAULT)

    def test_a_broken_list_is_refused(self):
        good = {"id": "A", "name": "A", "covers": "a"}
        for bad in ({"topics": []}, {"topics": [good, good]}, {"topics": [{"id": "a b", "name": "A", "covers": "a"}]}, {"topics": [good], "older_names": {"B": "C"}}):
            with tempfile.TemporaryDirectory() as d:
                path = os.path.join(d, "t.json")
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(bad, f)
                with self.assertRaises(RuntimeError):
                    topics.load(path)


if __name__ == "__main__":
    unittest.main()
