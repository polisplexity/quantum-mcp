"""Local hard constraints, identity, objective, failure handling and receipt integrity."""

from copy import deepcopy
from unittest import TestCase, skipUnless
from unittest.mock import patch

from quantum_mcp import dimod_api as api, dimod_engine


class DimodValidationTests(TestCase):
    def test_missing_and_wrong_versions_are_rejected(self):
        for version in (None, "0.0.0"):
            with patch.object(api, "_installed", return_value={"dimod": version}):
                self.assertFalse(api.dimod_capabilities()["sdk_ready"])
                with self.assertRaises(RuntimeError):
                    api.prepare(api.dimod_example())

    def test_reject_invalid_pairs_and_reversed_duplicates(self):
        for conflicts in (None, True, ["AB"], [[]], [["B", "A", "C"]], [["A", "A"]],
                          [["A", "D"], ["D", "A"]], [["Z", "B"]], [["A", {}]]):
            with self.subTest(conflicts=conflicts), self.assertRaises(ValueError):
                api.prepare({**api.dimod_example(), "conflicts": conflicts})

    def test_reject_unknown_fields_and_oversize_models(self):
        for key, value in (("sites", list("ABCDEFGHIJK")), ("origins", [[]] * 65),
                           ("conflicts", [["A", "B"]] * 7), ("penalty", 1), ("solver", "custom")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                api.prepare({**api.dimod_example(), key: value})


@skipUnless(api.dimod_capabilities()["sdk_ready"], "requires dimod-local")
class DimodNativeTests(TestCase):
    def run_case(self, data):
        meta = api.prepare(data)
        raw = {**meta, **dimod_engine.compute(meta["request"]), "execution_kind": "local-dimod-cqm",
               "sampling": False, "physical_device": False}
        return meta, raw, api.check_result(meta, raw)

    def test_distinct_ties_and_unreachable_origin(self):
        data = api.dimod_example()
        before = deepcopy(data)
        _, _, result = self.run_case(data)
        self.assertEqual(data, before)
        self.assertEqual(result["optimal_pairs"], [["A", "D"], ["B", "C"], ["B", "D"], ["C", "D"]])
        self.assertEqual(result["optimum"], 3)
        self.assertEqual(result["assignments"], 16)
        self.assertEqual(len({tuple(r["covered"]) for r in result["feasible_pairs"]}), 4)
        self.assertTrue(all(5 not in r["covered"] for r in result["feasible_pairs"]))

    def test_conflict_reduces_score_preserving_input_order(self):
        data = dict(schema_version=1, sites=["Z", "A", "C"], origins=[["Z"], ["A"], ["Z", "A", "C"]],
                    conflicts=[])
        self.assertEqual(self.run_case(data)[2]["optimum"], 3)
        _, _, other = self.run_case({**data, "conflicts": [["A", "Z"]]})
        self.assertEqual(other["optimal_pairs"], [["Z", "C"], ["A", "C"]])
        self.assertEqual(other["optimum"], 2)

    def test_zero_differs_from_no_solution(self):
        data = dict(schema_version=1, sites=["W", "A"], origins=[[]], conflicts=[])
        _, _, zero = self.run_case(data)
        self.assertEqual((zero["status"], zero["optimum"]), ("OPTIMAL", 0))
        _, _, impossible = self.run_case({**data, "conflicts": [["W", "A"]]})
        self.assertEqual((impossible["status"], impossible["optimum"]), ("INFEASIBLE", None))
        self.assertEqual(impossible["optimal_pairs"], [])
        self.assertEqual(impossible["feasible_pairs"], [])

    def test_reject_tampered_valid_and_invalid_masks(self):
        meta, raw, _ = self.run_case(api.dimod_example())
        for index, field, value in ((0, 0, 1), (3, 1, -4), (3, 2, 0), (3, 3, True),
                                    (6, 1, -2), (6, 3, 1), (15, 2, 1)):
            modified = deepcopy(raw)
            modified["states"][index][field] = value
            with self.subTest(mask=index, field=field), self.assertRaises(RuntimeError):
                api.check_result(meta, modified)
        for key, value in (("states", raw["states"][1:]), ("sampling", 0),
                           ("physical_device", True), ("versions", {}), ("input_sha256", "")):
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                api.check_result(meta, {**raw, key: value})
