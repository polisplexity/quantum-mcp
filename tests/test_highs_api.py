"""HiGHS proof checks and tie interpretation without a solver installation."""

from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from quantum_mcp import highs_api as api, mapper_api


class HighsApiTests(TestCase):
    def setUp(self):
        sdk = patch.object(api, "_installed", return_value=api.SDK)
        sdk.start()
        self.addCleanup(sdk.stop)
        self.request = api.highs_example()
        self.meta = api.prepare(self.request)
        self.result = {**deepcopy(self.meta), "execution_kind": "local-highs-mip",
                       "physical_device": False, "sampling": False, "versions": dict(api.SDK),
                       "options": dict(api.OPTIONS), "status": "OPTIMAL", "selected": ["A", "C"],
                       "site_values": [1.0, 0.0, 1.0, 0.0], "origin_values": [1.0, 1.0, 1.0, 0.0, 0.0],
                       "objective": 3.0, "upper_bound": 3.0, "coverage": 3, "relative_gap": 0.0,
                       "max_integrality_error": 0.0, "solver_seconds": 0.01}

    def test_different_winners_can_cover_different_rows(self):
        first = api.check_result(self.meta, self.result)
        other = api.check_result(self.meta, {**self.result, "selected": ["A", "D"],
                                  "site_values": [1.0, 0.0, 0.0, 1.0],
                                  "origin_values": [1.0, 1.0, 0.0, 1.0, 0.0]})
        self.assertEqual(first["tie_analysis"], other["tie_analysis"])
        self.assertEqual(len(first["reference"]["optimal_pairs"]), 6)
        self.assertEqual(first["tie_analysis"], {"always": [], "sometimes": [1, 2, 3, 4],
                         "never": [5], "pairs_per_origin": [5, 5, 5, 3, 0], "distinct_coverage_sets": 4})

    def test_repeated_origins_keep_their_own_positions(self):
        meta = api.prepare({**self.request, "origins": [["A"], [], ["B"], ["A"]]})
        outcome = api.check_result(meta, {**self.result, **meta, "selected": ["A", "B"],
                                   "site_values": [1.0, 1.0, 0.0, 0.0],
                                   "origin_values": [1.0, 0.0, 1.0, 1.0]})
        self.assertEqual(outcome["tie_analysis"], {"always": [1, 3, 4], "sometimes": [],
                         "never": [2], "pairs_per_origin": [1, 0, 1, 1], "distinct_coverage_sets": 1})

    def test_reject_suboptimal_consistent_incumbent(self):
        meta = api.prepare({**self.request, "origins": [["A"], ["B"], ["A"], ["B"]]})
        wrong = {**self.result, **meta, "origin_values": [1.0, 0.0, 1.0, 0.0],
                 "coverage": 2, "objective": 2.0, "upper_bound": 2.0}
        with self.assertRaisesRegex(RuntimeError, "exhaustive"):
            api.check_result(meta, wrong)

    def test_reject_wrong_bound_metadata_or_binary_assignment(self):
        for delta in ({"upper_bound": 3.0001}, {"objective": 2.9999}, {"relative_gap": 1e-12},
                      {"coverage": 3.0}, {"solver_seconds": -1.0}, {"status": "FEASIBLE"},
                      {"site_values": [True, 0.0, 1.0, 0.0]}, {"selected": ["C", "A"]},
                      {"origin_values": [0.0, 1.0, 1.0, 1.0, 0.0]}, {"origin_values": []},
                      {"site_values": [1.0, 0.0, 1.0, float("nan")]},
                      {"options": {**api.OPTIONS, "threads": True}}, {"input_sha256": "0" * 64},
                      {"versions": {}}, {"physical_device": 0}, {"reference": {}}, {"tie_analysis": {}}):
            with self.subTest(delta=delta), self.assertRaises(RuntimeError):
                api.check_result(self.meta, {**self.result, **delta})

    def test_tolerance_preserves_raw_values_and_requires_accurate_residual(self):
        for residual in (1e-7, 1.0001e-7):
            values = [1.0, residual, 1.0, 0.0]
            altered = {**self.result, "site_values": values}
            with self.assertRaises(RuntimeError):
                api.check_result(self.meta, altered)
            altered["max_integrality_error"] = residual
            if residual == 1e-7:
                self.assertEqual(api.check_result(self.meta, altered)["site_values"], values)
            else:
                with self.assertRaises(RuntimeError):
                    api.check_result(self.meta, altered)

    def test_contract_rejects_knobs_and_retains_smaller_mapper_limit(self):
        for change in ({"mode": "first"}, {"threads": 3}, {"options": {}},
                       {"sites": ["A", "A"]}, {"origins": [["A", "A"]]}, {"origins": [[]] * 257}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                api.prepare({**self.request, **change})
        wide = {"schema_version": 1, "sites": [f"S{i}" for i in range(64)], "origins": [[]] * 256}
        self.assertEqual(api.prepare(wide)["request"], wide)
        with self.assertRaises(ValueError):
            mapper_api.prepare(wide)

    def test_missing_optional_package(self):
        with patch.object(api, "_installed", return_value={"highspy": None}):
            self.assertFalse(api.highs_capabilities()["sdk_ready"])
            with self.assertRaisesRegex(RuntimeError, "highs-local"):
                api.prepare(self.request)
