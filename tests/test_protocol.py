"""The locked comparison can be verified without Aer, private data or a QPU."""
from dataclasses import FrozenInstanceError
import json
from math import inf, nan, pi
import unittest
from unittest.mock import patch

from quantum_mcp.coverage import exact, greedy
from quantum_mcp.protocol import (
    load_protocol, protocol_bytes, select_indices, validate_budget, verification_record,
)


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.raw = protocol_bytes()
        self.data = json.loads(self.raw)

    def test_training_scope_and_grid(self):
        recipe = load_protocol()
        self.assertEqual([case.name for case in recipe.development],
                         ["greedy-trap", "tied-pairs", "overlap-eight"])
        self.assertEqual(recipe.holdout.name, "reserved-six")
        self.assertNotIn(recipe.holdout.problem, [x.problem for x in recipe.development])
        grid = tuple(recipe.angles())
        self.assertEqual(len(set(grid)), 256)
        self.assertEqual(grid[0], (0, 0))
        self.assertEqual(grid[1], (0, pi / 16))
        self.assertEqual(grid[16], (pi / 32, 0))
        self.assertEqual(grid[-1], (15 * pi / 32, 15 * pi / 16))
        with self.assertRaises(FrozenInstanceError):
            recipe.shots = 4096

    def test_adversarial_and_tied_cases(self):
        trap, tied, large = [x.problem for x in load_protocol().development]
        self.assertEqual((greedy(trap), exact(trap)), ((0, 1), ((1, 2),)))
        self.assertEqual((len(trap.covered(greedy(trap))), len(trap.covered((1, 2)))), (5, 6))
        self.assertEqual(exact(tied), ((0, 2), (1, 2)))
        self.assertEqual(len(large.sites), 8)

    def test_no_holdout_scoring_in_receipt(self):
        held = load_protocol().holdout.problem
        for method, baseline in (("exact", exact), ("greedy", greedy)):
            with patch("quantum_mcp.protocol." + method, wraps=baseline) as calls:
                report = verification_record()
                self.assertEqual(calls.call_count, 3)
                self.assertTrue(all(call.args[0] != held for call in calls.call_args_list))
        self.assertEqual(report["budget"]["training_expectations"], 768)
        self.assertEqual(report["budget"]["planned_shots"], 30720)
        self.assertEqual(report["budget"]["sampling_runs"], 30)
        self.assertEqual(report["executed_shots"], 0)
        self.assertNotIn("exact", report["holdout"])
        self.assertEqual(report, verification_record())

    def test_rejects_bad_budgets(self):
        for field, values in {
            "shots": [0, -1, True, 1024.0, 4097],
            "seeds": [[], [0, 0], [False], [-1], [2**32], list(range(9)), "17"],
            "compiler_seed": [True, 1.1, -1, 2**32],
            "grid_size": [0, 1, 17, False, 16.0],
        }.items():
            for value in values:
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    validate_budget({**self.data["budget"], field: value})
        for invalid in (None, {}, {**self.data["budget"], "extra": 1},
                        {**self.data["budget"], "shots": 4096, "seeds": [1, 2, 3, 4, 5]}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                validate_budget(invalid)

    def test_training_selection_is_normalized(self):
        # Synthetic expectations only. The tests do not evaluate any circuits.
        recipe = load_protocol()
        raw = {case.name: [0.0] * 256 for case in recipe.development}
        # In raw units 5 > 3, but 5/11 < 3/4. All other contributions cancel.
        raw["overlap-eight"][0] = 5
        raw["tied-pairs"][1] = 3
        self.assertEqual(select_indices(recipe, raw), (0, 1))

    def test_tie_breaks_against_global_max(self):
        recipe = load_protocol()
        raw = {case.name: [0.0] * 256 for case in recipe.development}
        for case in recipe.development:
            scale = len(case.problem.origins) + 1
            for idx, delta in ((0, 1.6e-12), (17, 8e-13), (19, 0)):
                raw[case.name][idx] = scale * (0.25 - delta)
        self.assertEqual(select_indices(recipe, raw), (1, 1))

    def test_selection_rejects_holdout_leakage_or_incomplete_scores(self):
        recipe = load_protocol()
        raw = {case.name: [0.0] * 256 for case in recipe.development}
        for scores in ({}, {**raw, recipe.holdout.name: [0.0] * 256},
                       {**raw, "helsinki": [0.0] * 256},
                       *({**raw, "greedy-trap": row} for row in
                         ([0] * 255, [0] * 257, [nan] * 256, [inf] * 256,
                          [True] * 256, [10**400] * 256))):
            with self.assertRaises(ValueError):
                select_indices(recipe, scores)

    def test_rejects_malformed_or_changed_inputs(self):
        for raw in (b"{}", b"{", self.raw + b" ", self.raw.replace(b"1024", b"1023"),
                    self.raw.replace(b"reserved-six", b"greedy-trap"),
                    self.raw.replace(b'"routed"', b'"unreachable"', 1)):
            with self.subTest(prefix=raw[:30]), self.assertRaises(ValueError):
                load_protocol(raw)

    def test_synthetic_only_does_not_call_classical_solver_on_load(self):
        with patch("quantum_mcp.protocol.exact", side_effect=AssertionError), \
             patch("quantum_mcp.protocol.greedy", side_effect=AssertionError):
            recipe = load_protocol()
        self.assertEqual(recipe.seeds, (8142, 8143, 8144))
        self.assertEqual(recipe.shots, 1024)
        self.assertEqual(recipe.compiler_seed, 8142)
