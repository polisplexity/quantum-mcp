"""Resource estimation contract and provenance checks."""

from copy import deepcopy
import unittest
from unittest.mock import patch

from quantum_mcp import estimator_api as api
from quantum_mcp.circuit_checks import digest


class EstimateTests(unittest.TestCase):
    def setUp(self):
        sdk = patch.object(api, "_installed", return_value=dict(api.REQUIRED))
        sdk.start()
        self.addCleanup(sdk.stop)
        self.data = api.estimator_example()
        self.meta = api.prepare(self.data)
        points = [dict(qubits=q, runtime_ns=t, error=.005) for q, t in api.REFERENCE[8]]
        self.raw = dict(**self.meta, versions=dict(api.SDK), program=api.program_for(self.data),
                        model=api.model_for(self.data), points=points, execution_kind="local-resource-estimate",
                        physical_device=False, sampling=False)

    def receipt(self):
        return dict(api.check_result(self.meta, deepcopy(self.raw)), wall_ns=10)

    def test_example_and_capabilities(self):
        self.assertEqual(self.data, {"schema_version": 1, "repetitions": 8, "measurement_ns": 500})
        caps = api.estimator_capabilities()
        self.assertTrue(caps["sdk_ready"])
        self.assertFalse(caps["physical_device"])
        self.assertFalse(caps["sampling"])
        self.assertEqual(caps["limits"]["measurement_ns"], [500, 1000])

    def test_sdk_missing_or_mismatched(self):
        for sdk in ({}, dict(api.REQUIRED, qdk="0.0.1"), dict(api.REQUIRED, pandas=None)):
            with patch.object(api, "_installed", return_value=sdk):
                self.assertFalse(api.estimator_capabilities()["sdk_ready"])
                with self.assertRaises(RuntimeError):
                    api.prepare(self.data)

    def test_integer_choices_only(self):
        for field, values in (("schema_version", [True, "1", 1., 2]),
                              ("repetitions", [True, 8., "8", 0, 4, 10**18]),
                              ("measurement_ns", [500., "500", -1, 501, 2000, {}])):
            for value in values:
                with self.assertRaises(ValueError):
                    api.prepare({**self.data, field: value})

    def test_reject_unknown_input(self):
        for data in (None, [], {}, dict(self.data, program=""), dict(self.data, shots=100),
                     dict(self.data, error_rate=.1), dict(self.data, backend="test")):
            with self.assertRaises(ValueError):
                api.prepare(data)

    def test_model_and_source_have_separate_provenance(self):
        alt = dict(self.data, measurement_ns=1000)
        other = dict(self.data, repetitions=1)
        self.assertEqual(api.program_for(alt), api.program_for(self.data))
        self.assertNotEqual(api.program_for(other), api.program_for(self.data))
        self.assertEqual(api.model_for(other), api.model_for(self.data))
        self.assertEqual(api.model_for(alt), dict(api.model_for(self.data), measurement_ns=1000))
        self.assertEqual(self.receipt()["model_sha256"], digest(self.raw["model"]))

    def test_estimated_duration_must_match_model(self):
        changed = api.prepare(dict(self.data, measurement_ns=1000))
        raw = dict(self.raw, **changed, model=api.model_for(changed["request"]))
        with self.assertRaises(RuntimeError):
            api.check_result(changed, raw)
        raw["points"] = [dict(p, runtime_ns=p["runtime_ns"]*3//2) for p in self.raw["points"]]
        self.assertEqual(api.check_result(changed, raw)["points"][-1]["runtime_ns"], 3_450_000)

    def test_complete_ordered_frontier(self):
        points = self.raw["points"]
        for bad in (None, {}, [], points[:-1], points[::-1], [points[0]]*6, points+[points[0]]):
            with self.assertRaises(RuntimeError):
                api.check_result(self.meta, dict(self.raw, points=bad))

    def test_invalid_points(self):
        for key, value in (("qubits", 8967.), ("qubits", 8968), ("runtime_ns", True),
                           ("runtime_ns", 9200000.), ("runtime_ns", 0), ("error", -.1),
                           ("error", float("nan")), ("error", float("inf")), ("error", .01001),
                           ("error", False), ("extra", 1)):
            raw = deepcopy(self.raw)
            raw["points"][0][key] = value
            with self.assertRaises(RuntimeError):
                api.check_result(self.meta, raw)

    def test_window_includes_budget(self):
        self.raw["points"][0]["error"] = .01
        self.assertEqual(self.receipt()["points"][0]["error"], .01)

    def test_unexpected_worker_claims(self):
        for key, value in (("sampling", True), ("physical_device", True), ("versions", {}),
                           ("input_sha256", "0"*64), ("execution_kind", "hardware"),
                           ("program", "other"), ("model", {}), ("price", 0)):
            with self.assertRaises(RuntimeError):
                api.check_result(self.meta, {**self.raw, key: value})

    def test_receipt_requires_full_result(self):
        for key in self.receipt():
            receipt = self.receipt()
            del receipt[key]
            with self.assertRaises(ValueError):
                api._receipt(dict(schema_version=1, receipt=receipt))

    def test_positive_elapsed_time_only(self):
        for elapsed in (0, -1, 1., True, None):
            with self.assertRaises(ValueError):
                api._receipt(dict(schema_version=1, receipt=dict(self.receipt(), wall_ns=elapsed)))

    def test_model_rehash_does_not_authorize_changes(self):
        receipt = self.receipt()
        receipt["model"]["gate_ns"] = 200
        receipt["model_sha256"] = digest(receipt["model"])
        with self.assertRaises(ValueError):
            api._receipt(dict(schema_version=1, receipt=receipt))

    def test_recompute_detects_plausible_error_change(self):
        receipt = self.receipt()
        receipt["points"][1]["error"] = .004
        with patch.object(api, "estimator_run", return_value=self.receipt()):
            with self.assertRaises(ValueError):
                api.estimator_verify(dict(schema_version=1, receipt=receipt))

    def test_verify_uses_only_request(self):
        with patch.object(api.runtime, "execute_sync", return_value=dict(self.receipt(), wall_ns=20)) as run:
            checked = api.estimator_verify(dict(schema_version=1, receipt=self.receipt()))
            self.assertTrue(checked["verified"])
            self.assertEqual(checked["wall_ns"], 20)
            run.assert_called_once_with("estimator_run", self.data)


@unittest.skipUnless(api._installed() == api.REQUIRED, "Requires estimator-local")
class NativeEstimatorTests(unittest.TestCase):
    def test_one_addition(self):
        record = api.estimator_run(dict(schema_version=1, repetitions=1, measurement_ns=500))
        self.assertEqual(len(record["points"]), 7)
        self.assertEqual(record["points"][0]["qubits"], 4447)
        self.assertEqual(record["points"][-1]["runtime_ns"], 141000)
        self.assertLessEqual(max(row["error"] for row in record["points"]), .01)
