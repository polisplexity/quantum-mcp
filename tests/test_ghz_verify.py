"""ghz_verify, _verified and the SDK guard of compute, without any worker (local, no providers)."""

from copy import deepcopy
import unittest
from unittest import mock

from quantum_mcp import ghz_api as api
from test_ghz_api import envelope


class VerifiedTests(unittest.TestCase):
    def test_matching_fresh_calculation_is_marked_verified(self):
        receipt = api._receipt(envelope())  # recovered record, without the clock
        fresh = dict(receipt, wall_ns=999)  # a different clock must not matter
        out = api._verified(receipt, fresh)
        self.assertIs(out["verified"], True)
        self.assertEqual(out["wall_ns"], 999)
        self.assertNotIn("verified", fresh)  # the input is not mutated

    def test_any_difference_from_fresh_calculation_is_rejected(self):
        receipt = api._receipt(envelope())
        for key, value in (("max_abs_error", 0.5), ("device", "GPU"), ("within_bound", 0),
                           ("aer", [1.0, 0.0, 0.0, 0.0])):
            fresh = dict(receipt, **{key: value})
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "differs"):
                api._verified(receipt, fresh)
        extra = dict(receipt, surprise=1)
        with self.assertRaises(ValueError):
            api._verified(receipt, extra)


class VerifyTests(unittest.TestCase):
    def test_verify_replays_the_request_and_returns_verified(self):
        env = envelope()
        expected = api._receipt(env)
        with mock.patch.object(api, "ghz_compare", return_value=dict(expected, wall_ns=5)) as m:
            out = api.ghz_verify(env)
        m.assert_called_once_with({"schema_version": 1, "width": 2})
        self.assertIs(out["verified"], True)

    def test_verify_rejects_a_fresh_result_that_disagrees(self):
        env = envelope()
        forged = dict(api._receipt(env), max_deviation=0.0)
        with mock.patch.object(api, "ghz_compare", return_value=forged):
            with self.assertRaisesRegex(ValueError, "differs"):
                api.ghz_verify(env)

    def test_verify_does_not_run_a_calculation_for_a_bad_receipt(self):
        bad = deepcopy(envelope())
        bad["receipt"]["device"] = "GPU"
        with mock.patch.object(api, "ghz_compare") as m:
            with self.assertRaises(ValueError):
                api.ghz_verify(bad)
        m.assert_not_called()

    def test_compare_delegates_to_the_runtime(self):
        with mock.patch.object(api.runtime, "execute_sync", return_value={"ok": 1}) as m:
            self.assertEqual(api.ghz_compare({"schema_version": 1, "width": 3}), {"ok": 1})
        m.assert_called_once_with("ghz_compare", {"schema_version": 1, "width": 3})


class ComputeGuardTests(unittest.TestCase):
    def test_wrong_sdk_versions_stop_before_importing_qiskit(self):
        with mock.patch.object(api.accelerator_api, "_installed",
                               return_value={"qiskit": "9.9.9", "qiskit-aer": "0.18.4"}):
            with self.assertRaisesRegex(RuntimeError, "Qiskit 2.6.2"):
                api.compute({"schema_version": 1, "width": 2})

    def test_dataset_integrity_failure_is_reported(self):
        with mock.patch.object(api, "DATA_SHA256", "0" * 64):
            with self.assertRaisesRegex(RuntimeError, "integrity"):
                api._dataset()


if __name__ == "__main__":
    unittest.main()
