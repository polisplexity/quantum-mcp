"""Placement, branch support and synthetic IQM collection invariants."""

from itertools import permutations
import os
from unittest import TestCase
from unittest.mock import patch

from quantum_mcp import iqm_api as api


class IQMTests(TestCase):
    def setUp(self):
        self.data = api.iqm_example()
        self.meta = api._validate(self.data)
        self.raw = {**api._fixed(self.meta), "probabilities": {"00": .5, "01": 0., "10": 0., "11": .5},
                    "counts": {"00": 1045, "01": 0, "10": 0, "11": 1003}}

    def replay(self, events, receipt=None):
        return api.iqm_reconcile({"schema_version": 1, "events": ["queued", "running", *events.split()],
                                  "receipt": receipt})

    def receipt(self):
        return dict(api.check_result(self.meta, self.raw), wall_ns=123)

    def test_no_environment(self):
        with patch.dict(os.environ, {api.ENV: ""}):
            self.assertFalse(api.iqm_capabilities()["sdk_ready"])
            with self.assertRaises(RuntimeError):
                api.prepare(self.data)

    def test_version_mismatch(self):
        with patch.object(api, "_environment", return_value=("site", dict(api.SDK, numpy="1.0"))):
            with self.assertRaises(RuntimeError):
                api.require_native_site()

    def test_schema(self):
        for key, value in [("seed", True), ("seed", 65536), ("angle_eighths", 1.), ("angle_eighths", 5),
                           ("shots", 2047), ("gate", "swap"), ("url", "invalid"), ("schema_version", False)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                api._validate(dict(self.data, **{key: value}))

    def test_malformed_layout(self):
        for layout in [[], ["QB1"]*2, ["QB2", "QB4"], "QB1", ["QB1", {}]]:
            with self.assertRaises(ValueError):
                api._validate(dict(self.data, layout=layout))

    def test_symmetry(self):
        for a, b in permutations(api.QUBITS, 2):
            fixed = api._fixed(api._validate(dict(self.data, layout=[a, b])))
            self.assertEqual(fixed["sampling"], abs(int(a[-1])-int(b[-1])) == 1)
            self.assertEqual(fixed["mapping"], {"a": a, "b": b})

    def test_mapping_bound_to_input(self):
        other = api._validate(dict(self.data, layout=["QB2", "QB1"]))
        self.assertNotEqual(other["input_sha256"], self.meta["input_sha256"])
        self.assertEqual(api.expected_circuit(other["request"]), self.raw["circuit"])
        with self.assertRaises(RuntimeError):
            api.check_result(other, self.raw)

    def test_no_sample_on_rejection(self):
        for change in ({"layout": ["QB3", "QB1"]}, {"gate": "move"}):
            meta = api._validate(dict(self.data, **change))
            raw = dict(api._fixed(meta), counts=None, probabilities=None)
            rejected = api.check_result(meta, raw)
            self.assertEqual(rejected["shots"], 0)
            with self.assertRaises(RuntimeError):
                api.check_result(meta, dict(raw, counts=self.raw["counts"]))
            with self.assertRaises(ValueError):
                self.replay("completed", dict(rejected, wall_ns=1))

    def test_inconsistent_metadata(self):
        for key, value in [("status", "unsupported_gate"), ("device", "real"), ("physical_device", True),
                           ("shots", 0), ("sampling", 1), ("calibration_set_id", "test"), ("versions", {})]:
            with self.assertRaises(RuntimeError):
                api.check_result(self.meta, dict(self.raw, **{key: value}))

    def test_instruction_order(self):
        self.raw["circuit"]["instructions"].reverse()
        with self.assertRaises(RuntimeError):
            api.check_result(self.meta, self.raw)

    def test_reject_impossible_and_biased(self):
        for counts in ([1023, 1, 0, 1024], [0, 0, 0, 2048], [1024, 0, 0, 1025], [1024, False, 0, 1024]):
            with self.assertRaises(RuntimeError):
                api.check_result(self.meta, dict(self.raw, counts=dict(zip(self.raw["counts"], counts))))

    def test_probability_integrity(self):
        for p in (float("nan"), float("inf"), 0., .49):
            with self.assertRaises(RuntimeError):
                api.check_result(self.meta, dict(self.raw, probabilities={**self.raw["probabilities"], "00": p}))

    def test_recovery(self):
        answer = self.replay("interrupted running completed collect collect", self.receipt())
        self.assertEqual((answer["deliveries"], answer["duplicates"]), (1, 1))
        self.assertEqual(self.replay("expired collect")["unavailable"], 1)

    def test_altered_receipt(self):
        for key, value in [("wall_ns", True), ("max_abs_error", 0), ("circuit_sha256", "bad"), ("seed", 1)]:
            with self.assertRaises(ValueError):
                self.replay("completed collect", dict(self.receipt(), **{key: value}))

    def test_incomplete_history(self):
        with self.assertRaises(ValueError):
            self.replay("cancelled collect", self.receipt())
        with self.assertRaises(ValueError):
            self.replay("completed collect")
