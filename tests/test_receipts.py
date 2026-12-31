"""Synthetic v1 receipt round trips, independent pins and replay integrity."""

from copy import deepcopy
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from quantum_mcp import api, receipts


def digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(raw.encode()).hexdigest()


class ReceiptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.request = {
            "schema_version": 1, "name": "synthetic_s", "threshold_m": 10,
            "matrix": {
                "sites": [{"id": "Á_s"}, {"id": "B"}, {"id": "C"}],
                "schools": [
                    {"id": "r1", "distances_m": [1, 10, None],
                     "status": ["routed", "routed", "unreachable"]},
                    {"id": "r2", "distances_m": [None, None, 10],
                     "status": ["unreachable", "unreachable", "routed"]},
                ],
            },
        }
        cls.solved = api.solve(cls.request)
        cls.compared = api.compare(cls.request)

    def test_detached_snapshot_without_execution_and_canonical_hashes(self):
        request, result = deepcopy(self.request), deepcopy(self.solved)
        with patch.object(api, "solve") as solve, patch.object(api, "compare") as compare:
            receipt = receipts.create(request, result)
            solve.assert_not_called()
            compare.assert_not_called()
        request["matrix"]["sites"][0]["id"] = "changed"
        result["exact"].clear()
        self.assertEqual(receipt["request"], self.request)
        self.assertEqual(receipt["result"], self.solved)
        self.assertEqual(receipt["request_sha256"], digest(self.request))
        self.assertEqual(receipt["result_sha256"], digest(self.solved))
        pin = digest({k: v for k, v in receipt.items() if k != "receipt_sha256"})
        self.assertEqual(receipt["receipt_sha256"], pin)
        self.assertEqual(receipt["operation"], "solve")
        restored = json.loads(json.dumps(receipt, ensure_ascii=False, sort_keys=True))
        self.assertEqual(receipts.verify(restored, pin), {"valid": True, "receipt_sha256": pin})

    def test_compare_replay_ignores_only_elapsed_times(self):
        result = deepcopy(self.compared)
        result["classical_s"]["exact"] = 100.0
        result["simulation"]["samples"][0]["sampling_s"] = 20.0
        result["simulation"]["sampling_s"] = 22.0
        result["simulation"]["total_s"] = 23.0
        receipt = receipts.create(self.request, result)
        self.assertEqual(receipt["operation"], "compare")
        self.assertEqual(receipt["configuration"]["experiment"], api.capabilities()["experiment"])
        self.assertEqual(receipt["result_sha256"], digest(result))
        pin = receipt["receipt_sha256"]
        self.assertTrue(receipts.verify(receipt, pin)["valid"])
        self.assertEqual(receipt["result"], result)

    def test_bad_pin_and_changed_timings_rejected_before_replay(self):
        receipt = receipts.create(self.request, self.compared)
        pin = receipt["receipt_sha256"]
        with patch.object(api, "compare") as compare:
            for bad in (None, "", 123, "0" * 64):
                with self.subTest(pin=bad), self.assertRaises(ValueError):
                    receipts.verify(receipt, bad)
            receipt["result"]["simulation"]["total_s"] += 1.0
            with self.assertRaises(ValueError):
                receipts.verify(receipt, pin)
            replaced = receipts.create(self.request, receipt["result"])
            with self.assertRaises(ValueError):
                receipts.verify(replaced, pin)
            compare.assert_not_called()

    def test_recomputed_pin_does_not_bypass_metadata_checks(self):
        receipt = receipts.create(self.request, self.solved)
        with patch.object(api, "solve") as solve, patch.object(api, "compare") as compare:
            for key, value in (("operation", "compare"), ("configuration", {}),
                               ("receipt_version", True), ("result_sha256", "0" * 64),
                               ("request_sha256", "0" * 64), ("extra_s", 1)):
                body = {k: v for k, v in receipt.items() if k != "receipt_sha256"}
                body[key] = value
                pin = digest(body)
                with self.subTest(key=key), self.assertRaises(ValueError):
                    receipts.verify({**body, "receipt_sha256": pin}, pin)
            solve.assert_not_called()
            compare.assert_not_called()

    def test_replay_detects_new_pins_on_wrong_results_and_unrelated_suffixes(self):
        with patch.object(api, "compare", return_value=self.compared):
            for key, value in (("optimum", 2.0), ("extra_s", 0), ("pooled", {})):
                changed = {**self.compared, key: value}
                receipt = receipts.create(self.request, changed)
                with self.subTest(key=key), self.assertRaises(ValueError):
                    receipts.verify(receipt, receipt["receipt_sha256"])

    def test_rejects_bad_duration_shape_and_values(self):
        for bad in (None, True, -1, float("nan"), float("inf"), "0", [], {}):
            result = deepcopy(self.compared)
            result["simulation"]["samples"][0]["sampling_s"] = bad
            with self.subTest(duration=bad), self.assertRaises(ValueError):
                receipts.create(self.request, result)
        for key in ("preparation_s", "sampling_s", "compilation_s", "total_s"):
            result = deepcopy(self.compared)
            del result["simulation"][key]
            with self.subTest(missing=key), self.assertRaises(ValueError):
                receipts.create(self.request, result)
        result = deepcopy(self.compared)
        result["classical_s"]["unexpected"] = 0
        with self.assertRaises(ValueError):
            receipts.create(self.request, result)

    def test_rejects_unrelated_request_and_unsupported_results(self):
        with self.assertRaises(ValueError):
            receipts.create({**self.request, "name": "other"}, self.solved)
        for bad in (None, {}, {"execution_kind": "unsupported"},
                    {**self.solved, "exact": ("A", "B")}, {**self.solved, "extra": {1: True}}):
            with self.subTest(result=bad), self.assertRaises(ValueError):
                receipts.create(self.request, bad)
