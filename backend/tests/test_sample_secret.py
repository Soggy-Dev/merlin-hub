"""The backend must not start with the secret that is published in .env.example."""
import os
import sys
import unittest
from unittest import mock

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)

import main  # noqa: E402

EXAMPLE = os.path.join(os.path.dirname(BACKEND), ".env.example")


class SampleSecretTests(unittest.TestCase):
    def test_sample_is_refused_and_others_are_not(self):
        with mock.patch.object(main, "INGEST_SECRET", main.SAMPLE_INGEST_SECRET):
            with self.assertRaises(RuntimeError) as caught:
                main._refuse_sample_secret()
        self.assertNotIn(main.SAMPLE_INGEST_SECRET, str(caught.exception))
        for value in ("", "a-real-random-value"):
            with mock.patch.object(main, "INGEST_SECRET", value):
                main._refuse_sample_secret()

    @unittest.skipUnless(os.path.isfile(EXAMPLE), "needs the repository, not just the image")
    def test_it_matches_the_example_file(self):
        with open(EXAMPLE, encoding="utf-8") as f:
            values = [line.split("=", 1)[1].strip() for line in f if line.startswith("MERLIN_INGEST_SECRET=")]
        self.assertEqual(values, [main.SAMPLE_INGEST_SECRET])


if __name__ == "__main__":
    unittest.main()
