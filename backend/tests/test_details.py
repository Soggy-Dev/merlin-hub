"""The optional parts of an entry. Run with the other tests: docker compose exec backend python -m unittest discover -s tests -v"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import details  # noqa: E402

COPY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "mcp_server", "details.schema.json")


class DetailsTests(unittest.TestCase):
    def test_everything_is_optional(self):
        self.assertEqual(details.clean({}), {})
        self.assertEqual(details.clean({"title": "x", "series": [], "cfd": None}), {})
        self.assertEqual(details.worked_out({}), {})

    def test_what_is_wrong_is_said(self):
        for bad, words in (
            ({"confidence": "sure"}, "confidence"),
            ({"series": [{"name": "a", "x": [1, 2], "y": [1]}]}, "same number"),
            ({"series": [{"name": "a", "x": [1], "y": [float("nan")]}]}, "series"),
            ({"cfd": {"yplus": 1}}, "yplus"),
            ({"assumptions": ["x" * 401]}, "400"),
            ({"next_steps": "one string"}, "next_steps"),
        ):
            with self.assertRaises(ValueError) as caught:
                details.clean(bad)
            self.assertIn(words, str(caught.exception))

    def test_best_fit(self):
        fit = details.line_of_best_fit([0, 1, 2, 3], [1, 3, 5, 7])
        self.assertAlmostEqual(fit["slope"], 2)
        self.assertAlmostEqual(fit["start"], 1)
        self.assertAlmostEqual(fit["r2"], 1)
        self.assertIsNone(details.line_of_best_fit([1, 2], [1, 2]))  # two points always fit
        self.assertIsNone(details.line_of_best_fit([1, 1, 1], [1, 2, 3]))

    def test_equations_are_arithmetic_only(self):
        self.assertAlmostEqual(details.evaluate("L = 0.5 * rho * V^2 * S * Cl", {"rho": 1.225, "V": 20, "S": 0.5, "Cl": 0.8}), 98.0)
        self.assertAlmostEqual(details.evaluate("sqrt(a² + b²)", {"a": 3, "b": 4}), 5)
        for bad in ("__import__('os').system('x')", "x = a.b", "9^9^9^9", "1/0", "unknown * 2", "[1,2][0]", "(lambda: 1)()", "", "'a' * 9"):
            self.assertIsNone(details.evaluate(bad, {"a": 1}), bad)

    def test_stated_results_are_checked(self):
        got = details.worked_out({"equations": [{"formula": "F = m * a", "inputs": {"m": 2, "a": 3}, "result": 6.01}, {"formula": "F = m * a", "inputs": {"m": 2, "a": 3}, "result": 7}, {"formula": "F = m * a", "result": 7}]})
        self.assertEqual([e["agrees"] for e in got["equations"]], [True, False, None])

    def test_cfd_is_unvalidated_without_a_test(self):
        cfd = {"meshes": [{"cells": 2_000_000, "value": 0.50}, {"cells": 1_000_000, "value": 0.40}], "mass_in": 2.0, "mass_out": -1.99, "hand_calculation": 0.4}
        got = details.worked_out(details.clean({"cfd": cfd}))["cfd"]
        self.assertFalse(got["validated"])
        self.assertAlmostEqual(got["mesh_change_percent"], 25)
        self.assertAlmostEqual(got["mass_imbalance_percent"], 0.5)
        self.assertAlmostEqual(got["from_hand_percent"], 25)
        self.assertIsNone(got["from_test_percent"])
        self.assertTrue(details.worked_out({"cfd": {**cfd, "test_value": 0.52}})["cfd"]["validated"])

    @unittest.skipUnless(os.path.isfile(COPY), "needs the repository, not just the image")
    def test_the_local_tool_offers_the_same_fields(self):
        with open(COPY, encoding="utf-8") as f:
            self.assertEqual(json.load(f), details.schema())


if __name__ == "__main__":
    unittest.main()
