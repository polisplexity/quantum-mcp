"""mapper_api.check_result: structural negatives and an independent coverage oracle (local only)."""

from copy import deepcopy
from itertools import combinations
import unittest

from quantum_mcp import mapper_api as api
from test_mapper import fixture


class MapperCheckResultTests(unittest.TestCase):
    def setUp(self):
        self.data = api.mapper_example()
        self.valid = fixture(self.data)

    def test_positive_matches_independent_union(self):
        data = {"schema_version": 1, "sites": ["P", "Q", "R", "S"],
                "origins": [["P"], ["P", "Q"], ["R"], ["R", "S"], ["S"], []]}
        out = api.check_result(data, fixture(data))
        # Oracle: rows reached by at least one of the two sites, by direct set union.
        expected = {}
        for a, b in combinations(data["sites"], 2):
            expected[(a, b)] = [i for i, row in enumerate(data["origins"]) if a in row or b in row]
        self.assertEqual({tuple(p["sites"]): p["covered_rows"] for p in out["pairs"]}, expected)
        best = max(len(v) for v in expected.values())
        self.assertEqual(out["optimum"], best)
        self.assertEqual(out["optimal_pairs"], [list(k) for k, v in expected.items() if len(v) == best])

    def test_structural_negatives_raise_runtime_error(self):
        cases = {"not a dict": [], "none": None, "missing energies": None, "extra key": None,
                 "kind": None, "versions list": None, "request changed": None}
        for name in cases:
            result = deepcopy(self.valid)
            if name == "not a dict":
                result = []
            elif name == "none":
                result = None
            elif name == "missing energies":
                del result["energies"]
            elif name == "extra key":
                result["extra"] = 1
            elif name == "kind":
                result["execution_kind"] = "remote"
            elif name == "versions list":
                result["versions"] = list(result["versions"].items())
            elif name == "request changed":
                result["origins"][0] = ["D"]
            with self.subTest(name=name), self.assertRaises(RuntimeError):
                api.check_result(self.data, result)

    def test_wrong_value_types_in_tables_raise_runtime_error(self):
        for path, value in [(("energies",), "x"), (("energies",), None), (("qubo",), []),
                            (("ising",), {"offset": 0, "terms": []}),
                            (("ising", "terms"), []), (("qubo", "linear"), [0, 0, 0, 0]),
                            (("energies", 5), 0.5)]:
            changed = deepcopy(self.valid)
            ref = changed
            for field in path[:-1]:
                ref = ref[field]
            ref[path[-1]] = value
            with self.subTest(path=path, value=value), self.assertRaises(RuntimeError):
                api.check_result(self.data, changed)

    def test_check_result_does_not_mutate_inputs(self):
        before_request, before_result = deepcopy(self.data), deepcopy(self.valid)
        api.check_result(self.data, self.valid)
        self.assertEqual(self.data, before_request)
        self.assertEqual(self.valid, before_result)


if __name__ == "__main__":
    unittest.main()
