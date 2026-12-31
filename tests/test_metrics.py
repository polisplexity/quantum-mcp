"""Synthetic tests of direct selection metrics and uniform reference distributions."""

import unittest

from quantum_mcp.coverage import CoverageProblem
from quantum_mcp.metrics import measure, uniform_references


class MetricsTests(unittest.TestCase):
    def setUp(self):
        # AC and BC cover all three origins. AB, AD, BD cover one, CD covers two.
        self.problem = CoverageProblem(("A", "B", "C", "D"), ("x", "y", "z"),
                                       tuple(map(frozenset, ("x", "x", "yz", ""))))

    def test_tied_best_pairs_are_distinct_from_tied_modes(self):
        counts = {"1111": 9, "1100": 4, "0110": 2, "0011": 4, "0101": 1}
        result = measure(self.problem, counts, 20, 3)
        self.assertEqual(result["raw_mode_indices"], [15])
        self.assertEqual(result["valid_modes"], [
            dict(sites=["A", "B"], count=4, rate=4 / 20, coverage=1, gap=2),
            dict(sites=["C", "D"], count=4, rate=4 / 20, coverage=2, gap=1),
        ])
        self.assertEqual(result["best_pairs"], [["A", "C"], ["B", "C"]])
        self.assertEqual(result["best_gap"], 0)
        self.assertEqual(result["valid_rate"], 11 / 20)
        self.assertEqual(result["mean_valid_score"], 21 / 11)
        self.assertEqual(result["optimal_hits"], 3)
        self.assertEqual(result["optimal_rate"], 3 / 20)

    def test_unobserved_optimum_and_best_suboptimal_ties(self):
        result = measure(self.problem, {"1010": 3, "0011": 1, "0101": 0}, 4, 3)
        self.assertEqual(result["best_pairs"], [["A", "B"], ["B", "D"]])
        self.assertEqual(result["best_gap"], 2)
        self.assertEqual(result["optimal_hits"], 0)
        self.assertEqual(result["valid_ci95"][1], 1.0)
        self.assertEqual(result["optimal_ci95"][0], 0.0)

    def test_wilson_intervals_use_every_shot(self):
        result = measure(self.problem, {"0000": 5, "0101": 5}, 10, 3)
        for key in ("valid_ci95", "optimal_ci95"):
            low, high = result[key]
            self.assertAlmostEqual(low, 0.2365930905)
            self.assertAlmostEqual(high, 0.7634069095)
        result = measure(self.problem, {"0110": 10}, 10, 3)
        self.assertAlmostEqual(result["optimal_ci95"][0], 0.7224672001)
        self.assertEqual(result["optimal_ci95"][1], 1.0)

    def test_no_valid_observations(self):
        result = measure(self.problem, {"0001": 10, "0110": 0}, 10, 3)
        for key in ("best_gap", "best_valid_score", "mean_valid_score"):
            self.assertIsNone(result[key])
        self.assertEqual(result["best_pairs"], [])
        self.assertEqual(result["valid_modes"], [])
        self.assertEqual(result["optimal_rate"], 0)
        self.assertEqual(result["valid_ci95"], result["optimal_ci95"])
        self.assertEqual(result["valid_ci95"][0], 0.0)
        self.assertAlmostEqual(result["valid_ci95"][1], 0.2775327999)

    def test_zero_coverage_is_a_valid_optimum(self):
        empty = CoverageProblem(("A", "B"), ("x",), (frozenset(), frozenset()))
        result = measure(empty, {"00": 3, "11": 1}, 4, 0)
        self.assertEqual(result["best_pairs"], [["A", "B"]])
        self.assertEqual(result["best_gap"], 0)
        self.assertEqual(result["optimal_rate"], 0.25)
        self.assertEqual(uniform_references(empty, 0)["uniform_bitstrings"]["optimal_rate"], 0.25)

    def test_uniform_draws_count_all_optima_and_condition_means_on_validity(self):
        references = uniform_references(self.problem, 3)
        for name, states in (("uniform_pairs", 6), ("uniform_bitstrings", 16)):
            ref = references[name]
            self.assertEqual(ref["states"], states)
            self.assertEqual(ref["valid_rate"], 6 / states)
            self.assertEqual(ref["optimal_rate"], 2 / states)
            self.assertEqual(ref["mean_valid_score"], 11 / 6)
            self.assertAlmostEqual(ref["mean_valid_gap"], 7 / 6)

    def test_invalid_counts_and_inconsistent_optimum(self):
        with self.assertRaises(ValueError):
            measure(self.problem, {"1100": 1}, 2, 3)
        for bad in (True, 3.0, -1, 2, 4):
            with self.subTest(optimum=bad):
                with self.assertRaises(ValueError):
                    measure(self.problem, {"0101": 1}, 1, bad)
                with self.assertRaises(ValueError):
                    uniform_references(self.problem, bad)


if __name__ == "__main__":
    unittest.main()
