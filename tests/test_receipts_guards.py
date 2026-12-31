"""Receipt guards without worker processes: hand-built results, patched replay.

Synthetic data only. Digests are recomputed here with hashlib, independent of
receipts._digest, so a regression in the module cannot hide itself.
"""

from copy import deepcopy
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from quantum_mcp import api, receipts

REQUEST = {
    "schema_version": 1, "name": "synthetic_s", "threshold_m": 10,
    "matrix": {
        "sites": [{"id": "A"}, {"id": "B"}, {"id": "C"}],
        "schools": [
            {"id": "r1", "distances_m": [1, 10, None],
             "status": ["routed", "routed", "unreachable"]},
            {"id": "r2", "distances_m": [None, None, 10],
             "status": ["unreachable", "unreachable", "routed"]},
        ],
    },
}


def digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False,
                     ensure_ascii=True)
    return sha256(raw.encode("ascii")).hexdigest()


def solved():
    meta = api.validate(REQUEST)
    meta.pop("valid")
    return {**meta, "execution_kind": "classical-exact", "exact": [["A", "C"]]}


def compared(sim_versions=None):
    result = solved()
    result["execution_kind"] = "local-comparison"
    result["classical_s"] = {"exact": 0.5, "greedy": 0.25, "uniform_references": 0.125}
    result["simulation"] = {
        "preparation_s": 1.0, "compilation_s": 2.0, "sampling_s": 3.0, "total_s": 6.0,
        "samples": [{"sampling_s": 1.5}, {"sampling_s": 1.5}],
    }
    if sim_versions is not None:
        result["simulation"]["versions"] = sim_versions
    return result


class ReceiptGuardTests(unittest.TestCase):
    def test_create_matches_independent_digests_and_does_not_mutate(self):
        result = solved()
        before = deepcopy(result)
        receipt = receipts.create(REQUEST, result)
        self.assertEqual(result, before)
        self.assertEqual(receipt["operation"], "solve")
        self.assertEqual(receipt["request_sha256"], api.validate(REQUEST)["input_sha256"])
        self.assertEqual(receipt["result_sha256"], digest(result))
        body = {k: v for k, v in receipt.items() if k != "receipt_sha256"}
        self.assertEqual(receipt["receipt_sha256"], digest(body))
        receipt["result"]["exact"].append(["X"])  # a detached copy
        self.assertEqual(result, before)

    def test_verify_replays_once_and_accepts_equal_result(self):
        receipt = receipts.create(REQUEST, solved())
        with patch.object(api, "solve", return_value=solved()) as replay:
            out = receipts.verify(receipt, receipt["receipt_sha256"])
        self.assertEqual(out, {"valid": True, "receipt_sha256": receipt["receipt_sha256"]})
        replay.assert_called_once_with(REQUEST)

    def test_verify_rejects_a_different_replay(self):
        receipt = receipts.create(REQUEST, solved())
        other = solved()
        other["exact"] = [["B", "C"]]
        with patch.object(api, "solve", return_value=other):
            with self.assertRaisesRegex(ValueError, "differs from local replay"):
                receipts.verify(receipt, receipt["receipt_sha256"])

    def test_verify_rejects_bad_pins_before_any_replay(self):
        receipt = receipts.create(REQUEST, solved())
        good = receipt["receipt_sha256"]
        with patch.object(api, "solve") as replay:
            for bad_receipt, pin in ((None, good), ([], good), (receipt, None),
                                     (receipt, good[:-1]), (receipt, "0" * 64),
                                     (receipt, good.upper())):
                with self.subTest(pin=pin), self.assertRaisesRegex(ValueError, "external receipt"):
                    receipts.verify(bad_receipt, pin)
            replay.assert_not_called()

    def test_verify_rejects_a_tampered_body_even_with_a_matching_pin_field(self):
        receipt = receipts.create(REQUEST, solved())
        pin = receipt["receipt_sha256"]
        receipt["result"]["exact"] = [["B", "C"]]
        with patch.object(api, "solve") as replay:
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                receipts.verify(receipt, pin)
            replay.assert_not_called()

    def test_metadata_must_agree_with_the_request(self):
        for key, value in (("input_sha256", "0" * 64), ("threshold_m", 11),
                           ("name", "other"), ("sites", ["A", "B"])):
            result = solved()
            result[key] = value
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "disagrees"):
                receipts.create(REQUEST, result)

    def test_compare_needs_simulator_versions(self):
        for versions in (None, "aer 1", ["aer"]):
            with self.subTest(versions=versions), self.assertRaisesRegex(
                    ValueError, "simulator versions"):
                receipts.create(REQUEST, compared(versions))
        receipt = receipts.create(REQUEST, compared({"qiskit-aer": "0.0"}))
        self.assertEqual(receipt["operation"], "compare")
        self.assertEqual(receipt["versions"]["simulation"], {"qiskit-aer": "0.0"})
        self.assertIn("experiment", receipt["configuration"])

    def test_compare_replay_ignores_only_elapsed_times(self):
        result = compared({"qiskit-aer": "0.0"})
        receipt = receipts.create(REQUEST, result)
        replay = deepcopy(result)
        replay["classical_s"]["exact"] = 9.0
        replay["simulation"]["sampling_s"] = 9.0
        replay["simulation"]["samples"][1]["sampling_s"] = 9.0
        with patch.object(api, "compare", return_value=replay):
            self.assertTrue(receipts.verify(receipt, receipt["receipt_sha256"])["valid"])
        replay["exact"] = [["B", "C"]]
        with patch.object(api, "compare", return_value=replay):
            with self.assertRaisesRegex(ValueError, "differs from local replay"):
                receipts.verify(receipt, receipt["receipt_sha256"])

    def test_non_json_values_are_rejected_not_converted(self):
        for extra in ({1: "a"}, {"t": (1, 2)}, {"n": float("nan")}, {"s": {"x"}},
                      {"b": b"x"}, {"inf": float("inf")}):
            result = solved()
            result["extra"] = extra
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                receipts.create(REQUEST, result)
        deep = current = []
        for _ in range(5000):
            nxt = []
            current.append(nxt)
            current = nxt
        result = solved()
        result["extra"] = deep
        with self.assertRaises(ValueError):
            receipts.create(REQUEST, result)


if __name__ == "__main__":
    unittest.main()
