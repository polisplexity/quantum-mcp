"""End-to-end arithmetic for the comparison, with synthetic histograms."""
from copy import deepcopy
import unittest

from quantum_mcp.comparison import compare_case
from quantum_mcp.protocol import RECIPE_SHA256, load_protocol
from quantum_mcp.sampling import sampling_diagnostic, summarize_counts


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        recipe = load_protocol()
        self.case = recipe.development[0]
        self.fit_hash = "b" * 64
        self.record = {
            "case": self.case.name, "input_sha256": self.case.input_sha256,
            "execution_kind": "local-ideal-aer-statevector",
            "fit_sha256": self.fit_hash, "recipe_sha256": RECIPE_SHA256,
            "sites_by_bit": list(self.case.problem.sites), "qubits": 3,
            "compiler_seed": recipe.compiler_seed, "indices": [0, 0],
            "gamma": 0.0, "beta": 0.0, "ideal_probabilities": [1/8] * 8,
            "max_state_error": 0.0, "compiled_state_error": 0.0, "samples": [],
        }
        for seed, counts in zip(recipe.seeds, (
                {"111": 1024}, {"110": 600, "011": 424}, {"011": 176, "001": 848})):
            self.record["samples"].append({
                "counts": counts, "seed": seed, "sampling_s": 0.01,
                "diagnostic": sampling_diagnostic(counts, 1024, [1/8] * 8),
                **summarize_counts(self.case.problem, counts, 1024),
            })

    def compare(self):
        return compare_case(self.case, self.record, self.fit_hash, (0, 0))

    def test_pool_counts_before_deciding(self):
        before = deepcopy(self.record)
        report = self.compare()
        self.assertEqual(before, self.record)
        self.assertEqual(report["exact"], [["B", "C"]])
        self.assertEqual(report["greedy"]["gap"], 1)
        self.assertEqual(report["uniform_pairs"]["optimal_rate"], 1/3)
        self.assertEqual(report["uniform_bitstrings"]["optimal_rate"], 1/8)
        pooled = report["pooled"]
        self.assertEqual(pooled["valid"], 1200)
        self.assertEqual(pooled["optimal_rate"], 600 / 3072)
        self.assertEqual(sorted(m["gap"] for m in pooled["valid_modes"]), [0, 1])
        self.assertEqual(pooled["raw_mode_indices"], [7])
        sample = report["simulation"]["samples"][0]
        self.assertIsNone(sample["best_gap"])
        self.assertEqual(sample["valid_modes"], [])
        self.assertTrue(sample["diagnostic"]["warning"])

    def test_rejects_incompatible_simulation(self):
        for field, value in (("fit_sha256", "bad"), ("recipe_sha256", "bad"),
                             ("sites_by_bit", ["C", "B", "A"]), ("indices", [0, 1]),
                             ("input_sha256", "bad"), ("compiled_state_error", 0.01),
                             ("execution_kind", "hardware"), ("gamma", 0.123)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                compare_case(self.case, {**self.record, field: value}, self.fit_hash, (0, 0))

    def test_rejects_repeated_seeds_and_changed_counters(self):
        for field, value in (("seed", 8143), ("valid", 1), ("shots", 512),
                             ("counts", {"000": 1023}), ("diagnostic", {})):
            changed = deepcopy(self.record)
            changed["samples"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                compare_case(self.case, changed, self.fit_hash, (0, 0))
