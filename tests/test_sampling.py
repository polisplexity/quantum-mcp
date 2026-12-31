"""Synthetic samples for the direct register decoder and per-run diagnostic."""

import math
import unittest

import numpy as np

from quantum_mcp.coverage import CoverageProblem
from quantum_mcp.sampling import sampling_diagnostic, summarize_counts


def example(n=4):
    # A reaches a, B reaches b, C reaches b and c. Further sites reach nobody.
    return CoverageProblem.from_matrix({
        "sites": [{"id": chr(65 + i)} for i in range(n)],
        "schools": [
            {"id": name, "distances_m": [0 if i in members else 5 for i in range(n)],
             "status": ["routed"] * n}
            for name, members in (("a", {0}), ("b", {1, 2}), ("c", {2}))
        ],
    }, 1)


class CountSummaryTests(unittest.TestCase):
    def test_raw_ties_valid_ties_and_best_differ(self):
        counts = {"1111": 4, "1001": 3, "0000": 4, "0101": 1, "0011": 3, "0110": 0}
        result = summarize_counts(example(), counts, 15)
        self.assertEqual(result, {
            "shots": 15, "valid": 7, "invalid": 8, "valid_rate": 7 / 15,
            "raw_mode_indices": [0, 15],
            "valid_modes": [
                {"sites": ["A", "B"], "count": 3, "coverage": 2, "rate": 3 / 15},
                {"sites": ["A", "D"], "count": 3, "coverage": 1, "rate": 3 / 15},
            ],
            "best_valid_score": 3, "mean_valid_score": 12 / 7,
        })

    def test_later_peak_replaces_ties_and_counts_each_origin_once(self):
        result = summarize_counts(example(), {"0011": 1, "0101": 1, "0110": 3}, 5)
        self.assertEqual(result["raw_mode_indices"], [6])
        self.assertEqual(result["valid_modes"], [
            {"sites": ["B", "C"], "count": 3, "coverage": 2, "rate": 3 / 5},
        ])
        self.assertEqual(result["mean_valid_score"], 11 / 5)

    def test_no_decision_when_none_feasible(self):
        result = summarize_counts(example(), {"0000": 1, "0010": 2, "1101": 1, "0110": 0}, 4)
        self.assertEqual(result["valid"], 0)
        self.assertEqual(result["invalid"], 4)
        self.assertEqual(result["valid_rate"], 0)
        self.assertEqual(result["valid_modes"], [])
        self.assertIsNone(result["best_valid_score"])
        self.assertIsNone(result["mean_valid_score"])

    def test_register_limits_and_feasible_zero_coverage(self):
        self.assertEqual(summarize_counts(example(2), {"11": 1}, 1)["valid_rate"], 1)
        result = summarize_counts(example(8), {"11000000": 16384}, 16384)
        self.assertEqual(result["raw_mode_indices"], [192])
        self.assertEqual(result["valid_modes"][0]["sites"], ["G", "H"])
        self.assertEqual(result["best_valid_score"], 0)
        self.assertEqual(result["mean_valid_score"], 0)
        with self.assertRaises(ValueError):
            summarize_counts(example(4), {"11": 1}, 1)

    def test_malformed_samples(self):
        for counts, shots in [
            ({}, 1), (None, 1), ([], 1), ({3: 1}, 1), ({"0": 1}, 1),
            ({"0" * 9: 1}, 1), ({"00": 1, "001": 1}, 2), ({"00": 1, 1: 1}, 2),
            ({"02": 1}, 1), ({"0 ": 1}, 1), ({"11": True}, 1), ({"11": 1.0}, 1),
            ({"11": -1, "10": 2}, 1), ({"11": 1}, 2), ({"11": 0}, 0),
            ({"11": 1}, True), ({"11": 1}, 1.0), ({"11": 16385}, 16385),
        ]:
            with self.subTest(counts=counts, shots=shots):
                with self.assertRaises(ValueError):
                    summarize_counts(example(2), counts, shots)
                with self.assertRaises(ValueError):
                    sampling_diagnostic(counts, shots, [0.25] * 4)


class SamplingDiagnosticTests(unittest.TestCase):
    def test_unobserved_invalid_state_has_the_largest_error(self):
        # The missing 00 state has error 0.12. All observed errors are below the limit.
        result = sampling_diagnostic({"01": 300, "10": 300, "11": 400}, 1000,
                                     np.array([0.12, 0.26, 0.26, 0.36]))
        self.assertAlmostEqual(result["max_abs_error"], 0.12)
        self.assertAlmostEqual(result["limit"], math.sqrt(math.log(800) / 2000))
        self.assertIs(result["warning"], True)

    def test_exact_match_and_normalization_tolerance(self):
        result = sampling_diagnostic({"000": 256, "101": 768}, 1024,
                                     [0.25, 0, 0, 0, 0, 0.75, 0, 0])
        self.assertEqual(result["max_abs_error"], 0)
        self.assertIs(result["warning"], False)
        near = sampling_diagnostic({"11": 100}, 100, (0, 0, 0, 1 - 5e-11))
        self.assertIs(near["warning"], False)

    def test_bad_probabilities(self):
        for vector in [
            None, 1, "0001", {0: 0, 1: 0, 2: 0, 3: 1}, [1], [0.2] * 5,
            [0, 0, 0, True], [0, 0, 0, "1"], [0, 0, 0, math.nan], [0, 0, 0, math.inf],
            [-0.25, 0.25, 0.5, 0.5], [0, 0, 0, 1 + 1e-12], [0, 0, 0, 1 - 2e-10],
            [[0], [0], [0], [1]], np.array(1), np.zeros((4, 1)), np.zeros(4, dtype=complex),
        ]:
            with self.subTest(vector=vector), self.assertRaises(ValueError):
                sampling_diagnostic({"11": 1}, 1, vector)


if __name__ == "__main__":
    unittest.main()
