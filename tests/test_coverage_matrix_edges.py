"""Bordes de CoverageProblem.from_matrix con oraculos a mano. Sintetico, local, sin proveedores."""
import unittest

from quantum_mcp.coverage import CoverageProblem


def row(name, distances, statuses=None):
    statuses = statuses or ["routed"] * len(distances)
    return {"id": name, "distances_m": distances, "status": statuses}


def matrix(schools, sites=("a", "b")):
    return {"sites": [{"id": s} for s in sites], "schools": schools}


class CoverageMatrixEdgeTests(unittest.TestCase):
    def test_non_dict_matrix_is_rejected(self):
        for bad in (None, [], "x", 3, ({"sites": []},)):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(ValueError, "distance matrix object"):
                    CoverageProblem.from_matrix(bad, 100)

    def test_missing_or_non_list_sites_and_schools_are_rejected(self):
        ok = [row("s1", [1, 2])]
        for bad in ({"schools": ok}, {"sites": "ab", "schools": ok},
                    {"sites": ({"id": "a"}, {"id": "b"}), "schools": ok}):
            with self.subTest(kind="sites", bad=bad):
                with self.assertRaisesRegex(ValueError, "2 to 8 sites"):
                    CoverageProblem.from_matrix(bad, 100)
        for bad in ({"sites": [{"id": "a"}, {"id": "b"}]},
                    {"sites": [{"id": "a"}, {"id": "b"}], "schools": ()},
                    {"sites": [{"id": "a"}, {"id": "b"}], "schools": []}):
            with self.subTest(kind="schools", bad=bad):
                with self.assertRaisesRegex(ValueError, "1 to 10000 schools"):
                    CoverageProblem.from_matrix(bad, 100)

    def test_non_dict_rows_are_rejected_as_invalid_identifier(self):
        for bad in (["s1"], [None], [[1, 2]], [row("s1", [1, 2]), 5]):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(ValueError, "Invalid identifier in schools"):
                    CoverageProblem.from_matrix(matrix(bad), 100)

    def test_identifier_with_surrounding_space_or_non_string_is_rejected(self):
        for bad in (" s1", "s1 ", "", "   ", 7, None):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(ValueError, "Invalid identifier in schools"):
                    CoverageProblem.from_matrix(matrix([row(bad, [1, 2])]), 100)

    def test_school_count_boundary_10000_accepted_10001_rejected(self):
        # Oraculo: cada colegio esta a 0 m del sitio a y a 500 m del sitio b; umbral 100 -> a cubre todos, b ninguno.
        def build(n):
            return matrix([row(f"s{i}", [0, 500]) for i in range(n)])
        problem = CoverageProblem.from_matrix(build(10000), 100)
        self.assertEqual(len(problem.origins), 10000)
        self.assertEqual(len(problem.reach[0]), 10000)
        self.assertEqual(problem.reach[1], frozenset())
        with self.assertRaisesRegex(ValueError, "1 to 10000 schools"):
            CoverageProblem.from_matrix(build(10001), 100)

    def test_site_count_boundary_8_accepted_9_rejected(self):
        names = [f"p{i}" for i in range(9)]
        eight = CoverageProblem.from_matrix(matrix([row("s", [1] * 8)], names[:8]), 5)
        self.assertEqual(len(eight.sites), 8)
        with self.assertRaisesRegex(ValueError, "2 to 8 sites"):
            CoverageProblem.from_matrix(matrix([row("s", [1] * 9)], names), 5)

    def test_unreachable_and_snap_rejected_need_null_distance_and_do_not_cover(self):
        m = matrix([row("s1", [None, 10], ["snap_rejected", "routed"]),
                    row("s2", [None, None], ["unreachable", "unreachable"])])
        problem = CoverageProblem.from_matrix(m, 10)
        self.assertEqual(problem.reach, (frozenset(), frozenset({"s1"})))
        for status in ("unreachable", "snap_rejected"):
            with self.subTest(status=status):
                with self.assertRaisesRegex(ValueError, "Inconsistent route for s1 at a"):
                    CoverageProblem.from_matrix(matrix([row("s1", [5, 5], [status, "routed"])]), 10)

    def test_routed_with_null_and_unknown_status_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Expected a finite"):
            CoverageProblem.from_matrix(matrix([row("s1", [None, 5])]), 10)
        with self.assertRaisesRegex(ValueError, "Inconsistent route for s1 at b"):
            CoverageProblem.from_matrix(matrix([row("s1", [5, None], ["routed", "pending"])]), 10)

    def test_bool_and_non_numeric_distances_and_thresholds_are_rejected(self):
        for bad in (True, "5", float("nan"), float("inf"), -1):
            with self.subTest(distance=bad):
                with self.assertRaises(ValueError):
                    CoverageProblem.from_matrix(matrix([row("s1", [bad, 5])]), 10)
            with self.subTest(threshold=bad):
                with self.assertRaises(ValueError):
                    CoverageProblem.from_matrix(matrix([row("s1", [5, 5])]), bad)

    def test_threshold_zero_covers_only_exact_zero_distance(self):
        problem = CoverageProblem.from_matrix(matrix([row("s1", [0, 0.5]), row("s2", [0.0, 3])]), 0)
        self.assertEqual(problem.reach, (frozenset({"s1", "s2"}), frozenset()))

    def test_covered_returns_union_for_list_and_tuple_pairs(self):
        problem = CoverageProblem.from_matrix(matrix([row("s1", [1, 99]), row("s2", [99, 1]),
                                                      row("s3", [99, 99])]), 5)
        self.assertEqual(problem.covered((0, 1)), {"s1", "s2"})
        self.assertEqual(problem.covered([1, 0]), {"s1", "s2"})


if __name__ == "__main__":
    unittest.main()
