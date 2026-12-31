"""Independent, synthetic checks for the two-site coverage model."""

from itertools import combinations
import math
import unittest

from quantum_mcp.coverage import CoverageProblem, exact, greedy, qubo


def matrix_from_memberships(site_count, memberships):
    """Each set lists the sites that can reach one school at distance zero."""
    schools = []
    for index, members in enumerate(memberships):
        schools.append({
            "id": f"school-{index}",
            "distances_m": [0 if i in members else None for i in range(site_count)],
            "status": ["routed" if i in members else "unreachable" for i in range(site_count)],
        })
    return {"sites": [{"id": f"site-{i}"} for i in range(site_count)], "schools": schools}


class DirectCoverageTests(unittest.TestCase):
    def test_inclusive_threshold_overlap_and_all_tied_winners(self):
        matrix = matrix_from_memberships(4, [{0, 1}, {2}, set()])
        matrix["schools"][0].update(
            distances_m=[1200, 0.5, 1200.0001, None],
            status=["routed", "routed", "routed", "snap_rejected"],
        )
        problem = CoverageProblem.from_matrix(matrix, 1200)
        self.assertIsInstance(problem.covered((0, 1)), frozenset)
        self.assertEqual(problem.covered((0, 1)), frozenset({"school-0"}))
        self.assertEqual(problem.covered((2, 3)), frozenset({"school-1"}))
        self.assertEqual(problem.covered((0, 2)), frozenset({"school-0", "school-1"}))
        self.assertEqual(exact(problem), ((0, 2), (1, 2)))
        self.assertEqual(greedy(problem), (0, 2))

    def test_greedy_uses_marginal_gain_and_sorts_pair(self):
        # Site 2 covers four schools. Site 1 covers three already covered by 2.
        matrix = matrix_from_memberships(3, [{1, 2}, {1, 2}, {1, 2}, {2}, {0}, {0}])
        problem = CoverageProblem.from_matrix(matrix, 0)
        self.assertEqual(greedy(problem), (0, 2))
        self.assertEqual(exact(problem), ((0, 2),))

    def test_greedy_can_miss_the_optimum(self):
        # The largest singleton traps greedy. Both remaining gains equal one.
        matrix = matrix_from_memberships(3, [{0, 1}, {0, 1}, {0, 2}, {0, 2}, {1}, {2}])
        problem = CoverageProblem.from_matrix(matrix, 0)
        self.assertEqual(greedy(problem), (0, 1))
        self.assertEqual(len(problem.covered((0, 1))), 5)
        self.assertEqual(exact(problem), ((1, 2),))
        self.assertEqual(len(problem.covered((1, 2))), 6)

    def test_qubo_matches_independent_union_and_excludes_invalid_masks(self):
        # Include an unreachable school and overlaps involving more than two sites.
        memberships = [{0}, {1, 6}, {0, 1, 7}, {0, 2, 4, 6}, {7}, {3, 5}, set()]
        for n, rows in ((2, [set()]), (8, [set()]), (8, memberships)):
            with self.subTest(sites=n, memberships=rows):
                problem = CoverageProblem.from_matrix(matrix_from_memberships(n, rows), 0)
                model = qubo(problem)
                scores = {}
                for pair in combinations(range(n), 2):
                    expected = frozenset(
                        f"school-{i}" for i, row in enumerate(rows) if row.intersection(pair)
                    )
                    self.assertEqual(problem.covered(pair), expected)
                    scores[pair] = len(expected)
                best = max(scores.values())
                winners = tuple(pair for pair, score in scores.items() if score == best)
                self.assertEqual(exact(problem), winners)
                for mask in range(1 << n):
                    selected = tuple(i for i in range(n) if mask & (1 << i))
                    value = model.value(mask)
                    if len(selected) == 2:
                        self.assertEqual(value, scores[selected], f"mask={mask:b}")
                    else:
                        self.assertLess(value, best, f"infeasible mask={mask:b}")

    def test_rejects_invalid_thresholds_and_site_counts(self):
        for threshold in (True, False, -0.01, math.inf, -math.inf, math.nan, "0", None):
            with self.subTest(threshold=threshold), self.assertRaises(ValueError):
                CoverageProblem.from_matrix(matrix_from_memberships(2, [{0}]), threshold)
        for count in (0, 1, 9):
            with self.subTest(count=count), self.assertRaises(ValueError):
                CoverageProblem.from_matrix(matrix_from_memberships(count, [set()]), 0)

    def test_rejects_duplicate_or_empty_identifiers(self):
        for collection, duplicate in (("sites", "site-0"), ("schools", "school-0")):
            for bad_id in (duplicate, "", "  ", None, 1, False):
                matrix = matrix_from_memberships(2, [{0}, {1}])
                matrix[collection][1]["id"] = bad_id
                with self.subTest(collection=collection, bad_id=bad_id), self.assertRaises(ValueError):
                    CoverageProblem.from_matrix(matrix, 0)

    def test_rejects_invalid_distances_and_inconsistent_route_states(self):
        bad_routes = [(d, "routed") for d in (
            True, False, -1, math.inf, -math.inf, math.nan, "100", None,
        )]
        bad_routes.extend([(0, "unreachable"), (0, "snap_rejected"), (None, "unknown")])
        for distance, status in bad_routes:
            matrix = matrix_from_memberships(2, [{0}])
            matrix["schools"][0]["distances_m"][0] = distance
            matrix["schools"][0]["status"][0] = status
            with self.subTest(distance=distance, status=status), self.assertRaises(ValueError):
                CoverageProblem.from_matrix(matrix, 1200)

    def test_rejects_short_or_long_rows(self):
        for field, value in (("distances_m", 0), ("status", "routed")):
            for length in (1, 3):
                matrix = matrix_from_memberships(2, [{0, 1}])
                matrix["schools"][0][field] = [value] * length
                with self.subTest(field=field, length=length), self.assertRaises(ValueError):
                    CoverageProblem.from_matrix(matrix, 0)

    def test_rejects_invalid_pairs_and_masks(self):
        problem = CoverageProblem.from_matrix(matrix_from_memberships(3, [{1}]), 0)
        for pair in (None, (), (1, 1), (0, 2, 1), (0, True), (-1, 1), (0, 3)):
            with self.subTest(pair=pair), self.assertRaises(ValueError):
                problem.covered(pair)
        for mask in (False, -1, 8, 1.5):
            with self.subTest(mask=mask), self.assertRaises(ValueError):
                qubo(problem).value(mask)


if __name__ == "__main__":
    unittest.main()
