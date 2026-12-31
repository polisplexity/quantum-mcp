"""Direct model checks against row-wise coverage, including native proof states."""

from importlib.metadata import PackageNotFoundError, version
from itertools import combinations
from random import Random
import unittest
from unittest.mock import patch

from quantum_mcp.cpsat_engine import compute


try:
    PINNED = version("ortools") == "9.15.6755"
except PackageNotFoundError:
    PINNED = False


def request(sites, origins, mode="prove"):
    return {"schema_version": 1, "sites": sites, "origins": origins, "mode": mode}


@unittest.skipUnless(PINNED, "Requires the pinned OR-Tools SDK")
class CPSATEngineTests(unittest.TestCase):
    def test_overlapping_repeated_and_unreachable_origins(self):
        rows = [["Z"], ["B"], ["Z", "B"], ["Z", "B"], [], []]
        result = compute(request(["Z", "A", "B"], rows))
        self.assertEqual(result["selected"], ["Z", "B"])
        self.assertEqual(result["coverage"], 4)
        self.assertEqual(result["upper_bound"], 4)
        self.assertEqual(result["gap"], 0)
        self.assertTrue(result["proven_optimal"])
        self.assertEqual(result["status"], "OPTIMAL")
        self.assertEqual(result["versions"], {"ortools": "9.15.6755"})
        self.assertEqual((result["seed"], result["workers"], result["limit_seconds"]), (8142, 1, 5))
        self.assertGreaterEqual(result["solver_seconds"], 0)

    def test_zero_coverage_is_a_solution_even_in_first_mode(self):
        result = compute(request(["B", "A"], [[]], "first"))
        self.assertEqual(result["selected"], ["B", "A"])
        self.assertEqual(result["coverage"], 0)
        self.assertEqual(result["status"], "OPTIMAL")
        self.assertTrue(result["proven_optimal"])

    def test_all_pairs_tie_at_maximum_dimensions(self):
        sites = [f"S{i}" for i in range(64)]
        result = compute(request(sites, [sites] * 256))
        self.assertIn(tuple(result["selected"]), combinations(sites, 2))
        self.assertEqual(result["coverage"], 256)
        self.assertEqual(result["upper_bound"], 256)
        self.assertTrue(result["proven_optimal"])

    def test_first_incumbent_and_proof_against_all_496_pairs(self):
        rng = Random(8142)
        sites = [f"S{i:02d}" for i in range(32)]
        rows = [[s for s in sites if rng.randrange(5) == 0] for _ in range(128)]
        scores = {(a, b): sum(a in row or b in row for row in rows)
                  for a, b in combinations(sites, 2)}
        optimum = max(scores.values())
        self.assertEqual(optimum, 63)
        first = compute(request(sites, rows, "first"))
        self.assertEqual(first["status"], "FEASIBLE")
        self.assertFalse(first["proven_optimal"])
        self.assertEqual(first["coverage"], scores[tuple(first["selected"])])
        self.assertLessEqual(first["coverage"], optimum)
        self.assertGreaterEqual(first["upper_bound"], optimum)
        self.assertEqual(first["gap"], first["upper_bound"] - first["coverage"])
        proof = compute(request(sites, rows))
        self.assertEqual(proof["status"], "OPTIMAL")
        self.assertEqual(proof["coverage"], scores[tuple(proof["selected"])])
        self.assertEqual(proof["coverage"], optimum)
        self.assertEqual(proof["upper_bound"], optimum)

    def test_unknown_does_not_read_solution_or_claim_a_bound(self):
        from ortools.sat.python import cp_model

        with patch.object(cp_model.CpSolver, "solve", return_value=cp_model.UNKNOWN), \
                patch.object(cp_model.CpSolver, "wall_time", 5.0):
            result = compute(request(["A", "B"], [["A"]]))
        self.assertFalse(result["proven_optimal"])
        self.assertEqual(result["status"], "UNKNOWN")
        for field in ("selected", "coverage", "upper_bound", "gap"):
            self.assertIsNone(result[field])

    def test_impossible_solver_status_is_an_error(self):
        from ortools.sat.python import cp_model

        for status in (cp_model.INFEASIBLE, cp_model.MODEL_INVALID):
            with self.subTest(status=status), patch.object(cp_model.CpSolver, "solve", return_value=status):
                with self.assertRaisesRegex(RuntimeError, "Unexpected CP-SAT status"):
                    compute(request(["A", "B"], [["A"]]))
