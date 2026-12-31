"""Exercise local gate ordering, task binding and stateless collection."""

from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from quantum_mcp import braket_api as api
from quantum_mcp.circuit_checks import digest


class BraketTests(TestCase):
    def setUp(self):
        self.data = api.braket_example()
        self.meta = api._validate(self.data)
        name = "braket.task_result."
        self.native = {
            "braketSchemaHeader": {"name": name + "gate_model_task_result", "version": "1"},
            "taskMetadata": {"braketSchemaHeader": {"name": name + "task_metadata", "version": "1"},
                             "id": "c93ec155-24a0-461c-b970-ef3268fd1439", "deviceId": "braket_sv",
                             "shots": 0, "createdAt": "2026-12-16T10:00:00.001Z",
                             "endedAt": "2026-12-16T10:00:00.003Z"},
            "additionalMetadata": {"action": {
                "braketSchemaHeader": {"name": "braket.ir.jaqcd.program", "version": "1"},
                "instructions": deepcopy(self.data["gates"]), "results": [{"type": "probability"}]}},
            "resultTypes": [{"type": {"type": "probability"}, "value": [0.5, 0.0, 0.0, 0.5]}],
            "measuredQubits": [0, 1], "measurements": [],
        }
        self.result = {**self.meta, "execution_kind": "local-braket-sv", "physical_device": False,
                       "sampling": False, "versions": api.SDK, "native": self.native}

    def receipt(self):
        return {**api.check_result(self.meta, self.result), "wall_ns": 500}

    def trace(self, tail, receipt=None):
        return api.braket_reconcile({"schema_version": 1, "receipt": receipt,
                                     "events": ["queued", "running", *tail.split()]})

    def test_integer_paths(self):
        self.assertEqual(self.receipt()["probabilities"], {"00": .5, "01": 0., "10": 0., "11": .5})
        for ops, key in (("hh", "0"), ("hzh", "1"), ("h" * 16, "0")):
            data = dict(self.data, qubits=1, gates=[dict(type=k, target=0) for k in ops])
            self.assertEqual(api.reference(api._validate(data)["request"])[key], 1.)

    def test_order_and_reverse_control(self):
        gates = [{"type": "x", "target": 2}, {"type": "cnot", "control": 2, "target": 0},
                 {"type": "z", "target": 1}, {"type": "x", "target": 2}]
        self.assertEqual(api.reference(dict(self.data, qubits=3, gates=gates))["100"], 1.)

    def test_invalid_requests(self):
        for change in ({"schema_version": True}, {"shots": False}, {"shots": 1}, {"qubits": 3},
                       {"gates": []}, {"gates": self.data["gates"] * 9}, {"device": "other"},
                       {"gates": [dict(type="cnot", target=0, control=0)]},
                       {"gates": [dict(type="cnot", target=1, control=False)]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                api.prepare({**self.data, **change})

    def test_missing_pins(self):
        with patch.object(api, "_installed", return_value={}):
            self.assertFalse(api.braket_capabilities()["sdk_ready"])
            self.assertRaises(RuntimeError, api.prepare, self.data)

    def test_metadata(self):
        for field, value in (("id", "unknown"), ("endedAt", "2025-12-16T10:00:00Z"),
                             ("createdAt", "unknown"), ("deviceId", "other"), ("shots", False)):
            bad = deepcopy(self.result)
            bad["native"]["taskMetadata"][field] = value
            self.assertRaises(RuntimeError, api.check_result, self.meta, bad)

    def test_program_and_layout(self):
        for key, value in (("measurements", [[0, 0]]), ("measuredQubits", [1, 0]),
                           ("additionalMetadata", {}), ("url", "unused")):
            bad = deepcopy(self.result)
            bad["native"][key] = value
            self.assertRaises(RuntimeError, api.check_result, self.meta, bad)
        self.native["additionalMetadata"]["action"]["instructions"][0]["type"] = "x"
        self.assertRaises(RuntimeError, self.receipt)

    def test_invalid_probabilities(self):
        for values in ([0.5, 0.5], [0.0, 0.5, 0.5, 0.0], [.5, False, 0., .5],
                       [0.5, 0., float("nan"), 0.5], [.5, 0., 0., .49], [.5, -.01, .01, .5]):
            self.native["resultTypes"][0]["value"] = values
            self.assertRaises(RuntimeError, self.receipt)

    def test_worker_claims(self):
        for key, value in (("input_sha256", "bad"), ("sampling", 0), ("versions", {}),
                           ("physical_device", True), ("execution_kind", "remote")):
            self.assertRaises(RuntimeError, api.check_result, self.meta, {**self.result, key: value})

    def test_resume_and_collect(self):
        receipt = self.receipt()
        trace = self.trace("interrupted running completed collect collect", receipt)
        self.assertEqual((trace["deliveries"], trace["duplicates"]), (1, 1))
        self.assertEqual(trace["artifact_sha256"], digest(self.native))
        self.assertFalse(trace["persistent"])
        self.assertEqual(self.trace("completed", receipt)["deliveries"], 0)

    def test_no_artifact(self):
        for state in ("interrupted", "expired", "failed"):
            trace = self.trace(state + " collect collect")
            self.assertIsNone(trace["task_id"])
            self.assertEqual((trace["unavailable"], trace["deliveries"], trace["duplicates"]), (2, 0, 0))
            self.assertRaises(ValueError, self.trace, state, self.receipt())

    def test_transitions(self):
        for tail in ("expired running", "failed completed", "interrupted completed", "completed",
                     "collect running", "failed collect collect collect", "interrupted running " * 6):
            self.assertRaises(ValueError, self.trace, tail)

    def test_rehashed_receipt(self):
        receipt = self.receipt()
        receipt["native"]["taskMetadata"]["deviceId"] = "other"
        receipt["artifact_sha256"] = digest(receipt["native"])
        self.assertRaises(ValueError, self.trace, "completed collect", receipt)
        self.assertRaises(ValueError, self.trace, "completed collect", {**receipt, "wall_ns": False})
