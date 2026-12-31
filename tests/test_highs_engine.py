"""Native HiGHS coverage tests and failure states."""

from importlib.metadata import PackageNotFoundError, version
from itertools import combinations
from random import Random
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from quantum_mcp.highs_engine import compute


try:
    PINNED = version("highspy") == "1.13.1"
except PackageNotFoundError:
    PINNED = False


def request(sites, rows):
    return {"schema_version": 1, "sites": sites, "origins": rows}


@unittest.skipUnless(PINNED, "Requires the pinned HiGHS SDK")
class HighsEngineTests(unittest.TestCase):
    def test_overlapping_repeated_and_unreachable_rows(self):
        output = compute(request(["Z", "A", "B"], [["Z"], ["B"], ["Z", "B"], ["Z", "B"], []]))
        self.assertEqual(output["versions"], {"highspy": "1.13.1"})
        self.assertEqual(output["selected"], ["Z", "B"])
        self.assertEqual(output["site_values"], [1.0, 0.0, 1.0])
        self.assertEqual(output["origin_values"], [1.0, 1.0, 1.0, 1.0, 0.0])
        self.assertEqual(output["max_integrality_error"], 0.0)
        self.assertEqual(output["coverage"], 4)
        self.assertEqual(output["status"], "OPTIMAL")
        self.assertEqual(output["objective"], output["upper_bound"])
        self.assertEqual(output["relative_gap"], 0.0)
        self.assertGreaterEqual(output["solver_seconds"], 0.0)
        self.assertEqual(output["options"], {
            "threads": 1, "time_limit": 5.0, "random_seed": 8142,
            "mip_feasibility_tolerance": 1e-7, "mip_rel_gap": 0.0, "mip_abs_gap": 0.0})

    def test_zero_objective_still_selects_two_sites(self):
        result = compute(request(["Z", "B"], [[], []]))
        self.assertEqual(result["selected"], ["Z", "B"])
        self.assertEqual(result["coverage"], 0)
        self.assertEqual(result["upper_bound"], 0.0)
        self.assertEqual(result["relative_gap"], 0.0)

    def test_full_overlap_at_maximum_dimensions(self):
        sites = [f"S{i}" for i in range(64)]
        result = compute(request(sites, [sites] * 256))
        self.assertIn(tuple(result["selected"]), combinations(sites, 2))
        self.assertEqual(result["coverage"], 256)
        self.assertEqual(result["upper_bound"], 256)

    def test_optimum_against_all_496_pairs(self):
        rng = Random(8142)
        sites = [f"S{i:02d}" for i in range(32)]
        rows = [[s for s in sites if rng.randrange(5) == 0] for _ in range(128)]
        scores = {(a, b): sum(a in row or b in row for row in rows)
                  for a, b in combinations(sites, 2)}
        self.assertEqual(max(scores.values()), 63)
        winners = [pair for pair, score in scores.items() if score == 63]
        self.assertEqual(winners, [("S00", "S21")])
        output = compute(request(sites, rows))
        self.assertIn(tuple(output["selected"]), winners)
        self.assertEqual(output["coverage"], 63)
        self.assertEqual(output["upper_bound"], 63.0)

    def test_nonoptimal_status_cannot_promote_an_incumbent(self):
        import highspy

        for status in (highspy.HighsModelStatus.kTimeLimit, highspy.HighsModelStatus.kInfeasible):
            with self.subTest(status=status), patch.object(highspy.Highs, "getModelStatus", return_value=status):
                with self.assertRaisesRegex(RuntimeError, "did not prove optimality"):
                    compute(request(["A", "B"], [["A"]]))

    def test_nonbinary_site_or_origin_fails_before_rounding(self):
        import highspy

        for values in ([1.0, 0.99, 1.0], [1.0, 1.0, 1.001], [1.0, 1.0, float("nan")]):
            solution = SimpleNamespace(value_valid=True, col_value=values)
            with self.subTest(values=values), patch.object(highspy.Highs, "getSolution", return_value=solution):
                with self.assertRaisesRegex(RuntimeError, "nonbinary|Invalid HiGHS solution"):
                    compute(request(["A", "B"], [["A"]]))

    def test_tolerated_residuals_remain_visible(self):
        import highspy

        values = [1.0, 1.0, 1.0 - 5e-8]
        with patch.object(highspy.Highs, "getSolution",
                          return_value=SimpleNamespace(value_valid=True, col_value=values)):
            output = compute(request(["A", "B"], [["A"]]))
        self.assertEqual(output["origin_values"], values[2:])
        self.assertAlmostEqual(output["max_integrality_error"], 5e-8, places=14)
        self.assertEqual(output["coverage"], 1)

    def test_invalid_proof_metadata(self):
        import highspy

        for field, value in (("objective_function_value", 0.0), ("mip_dual_bound", float("nan")),
                             ("mip_gap", 0.01)):
            info = SimpleNamespace(valid=True, objective_function_value=1.0, mip_dual_bound=1.0, mip_gap=0.0)
            setattr(info, field, value)
            with self.subTest(field=field), patch.object(highspy.Highs, "getInfo", return_value=info):
                with self.assertRaisesRegex(RuntimeError, "Inconsistent HiGHS proof"):
                    compute(request(["A", "B"], [["A"]]))
