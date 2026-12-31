"""Native CP-SAT independent set checks without files or published answers."""

from importlib.metadata import PackageNotFoundError, version
from itertools import combinations
import unittest
from unittest.mock import patch

from quantum_mcp.qoblib_engine import compute


try:
    PINNED = version("ortools") == "9.15.6755"
except PackageNotFoundError:
    PINNED = False


@unittest.skipUnless(PINNED, "Requires the pinned OR-Tools SDK")
class QoblibEngineTests(unittest.TestCase):
    def test_all_four_vertex_graphs_against_exhaustive_search(self):
        vertices = range(1, 5)
        pairs = list(combinations(vertices, 2))
        for mask in range(1 << len(pairs)):
            edges = [(b, a) for i, (a, b) in enumerate(pairs) if mask & (1 << i)]
            legal = [group for k in range(5) for group in combinations(vertices, k)
                     if not any(a in group and b in group for a, b in edges)]
            optimum = max(map(len, legal))
            with self.subTest(mask=mask):
                result = compute(4, edges)
                self.assertIn(tuple(result["selected"]), legal)
                self.assertEqual(len(result["selected"]), optimum)
                self.assertEqual(result["objective"], optimum)
                self.assertEqual(result["upper_bound"], optimum)

    def test_one_based_star_with_isolated_vertices(self):
        result = compute(70, [(1, 70), (1, 3), (2, 1)])
        self.assertGreaterEqual(result.pop("solver_seconds"), 0.0)
        self.assertEqual(result, {
            "versions": {"ortools": "9.15.6755"}, "status": "OPTIMAL",
            "selected": list(range(2, 71)), "objective": 69, "upper_bound": 69,
            "seed": 8142, "workers": 1, "limit_seconds": 5,
        })

    def test_reject_invalid_graphs(self):
        for n, edges in ((True, []), (0, []), (71, []), (3, None), (3, [(0, 1)]),
                         (3, [(1, 4)]), (3, [(1, 1)]), (3, [(True, 2)]), (3, [(1, 2.0)]),
                         (3, [(1, 2, 3)]), (3, [(1, 2), (2, 1)])):
            with self.subTest(n=n, edges=edges), self.assertRaises(ValueError):
                compute(n, edges)

    def test_unproved_status_never_returns_a_selection(self):
        from ortools.sat.python import cp_model

        for status in (cp_model.FEASIBLE, cp_model.UNKNOWN, cp_model.INFEASIBLE, cp_model.MODEL_INVALID):
            with self.subTest(status=status), patch.object(cp_model.CpSolver, "solve", return_value=status):
                with self.assertRaisesRegex(RuntimeError, "did not prove"):
                    compute(2, [(1, 2)])

    def test_reject_invalid_assignment_and_conflicting_vertices(self):
        from ortools.sat.python import cp_model

        for values in ([1, 1], [0, 0], [1, -1], [0, 2], [0, 0.5], [True, 0]):
            with self.subTest(values=values), patch.object(cp_model.CpSolver, "value", side_effect=values):
                with self.assertRaises(RuntimeError):
                    compute(2, [(1, 2)])

    def test_reject_wrong_objective_bound_or_duration(self):
        from ortools.sat.python import cp_model

        for key, value in (("objective_value", 1.5), ("best_objective_bound", 2.0),
                           ("best_objective_bound", float("inf")), ("wall_time", float("nan")),
                           ("wall_time", -1.0)):
            with self.subTest(key=key, value=value), patch.object(cp_model.CpSolver, key, value):
                with self.assertRaisesRegex(RuntimeError, "Inconsistent"):
                    compute(2, [(1, 2)])
