"""Local Azure Quantum job contract, decimal histograms and client states."""

from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from quantum_mcp import azure_api as api
from quantum_mcp.circuit_checks import digest


class AzureTests(TestCase):
    def setUp(self):
        self.data = api.azure_example()
        self.raw = self.record(self.data, [.5, 0., 0., .5], {"00": .5, "01": 0., "10": 0., "11": .5})

    def record(self, request, vector, probabilities):
        meta = api._validate(request)
        return {**meta, "execution_kind": "local-azure-fixture", "versions": api.SDK.copy(),
                "job": api.job_for(meta["input_sha256"]), "sampling": False, "physical_device": False,
                "program": api.program_for(request), "statuses": deepcopy(api.STATUSES),
                "artifact": {"histogram": {str(i): p for i, p in enumerate(vector)}},
                "probabilities": probabilities}

    def receipt(self):
        return {**api.check_result(api._validate(self.data), self.raw), "wall_ns": 112}

    def trace(self, tail, receipt=None):
        return api.azure_reconcile({"schema_version": 1, "receipt": receipt,
                                    "events": ["queued", "running", *tail.split()]})

    def test_qis_encoding(self):
        self.assertEqual(self.receipt()["program"], {"gateset": "qis", "qubits": 2, "circuit": [
            {"gate": "h", "targets": [0]}, {"gate": "x", "targets": [1], "controls": [0]}]})
        self.assertTrue(self.receipt()["offline_fixture"])
        self.assertIsNone(self.receipt()["workspace"])

    def test_reordered_wires(self):
        for order, word in (([0, 1], "01"), ([1, 0], "10"), ([0], "1"), ([1], "0")):
            gates = [dict(type="x", target=0), dict(type="z", target=1)]
            data = dict(self.data, gates=gates, readout=order)
            labels = (format(i, f"0{len(order)}b") for i in range(2**len(order)))
            raw = self.record(data, [0., 1., 0., 0.], {k: float(k == word) for k in labels})
            verified = api.check_result(api._validate(data), raw)
            self.assertEqual(verified["reference"][word], 1.)

    def test_marginal_requires_full_vector(self):
        data = dict(self.data, readout=[0])
        raw = self.record(data, [.5, 0., 0., .5], {"0": .5, "1": .5})
        self.assertEqual(api.check_result(api._validate(data), raw)["max_abs_error"], 0.)
        raw["artifact"]["histogram"].update({"0": 0., "2": .5})
        self.assertRaises(RuntimeError, api.check_result, api._validate(data), raw)

    def test_no_workspace_or_service_options(self):
        for key in ("workspace", "target", "account", "uri", "provider", "shots", "token", "seed"):
            self.assertRaises(ValueError, api.prepare, {**self.data, key: "unused"})

    def test_readout_and_width(self):
        for order in (None, [], [0, 0], [1, 2], [False], [0.], "0", [0, 1, 2], [[1]], [-1]):
            self.assertRaises(ValueError, api.prepare, {**self.data, "readout": order})
        for change in ({"qubits": True}, {"qubits": 3}, {"qubits": 4},
                       {"gates": [dict(type="cnot", control=1, target=1)]}, {"schema_version": True}):
            self.assertRaises(ValueError, api.prepare, {**self.data, **change})

    def test_missing_extra(self):
        with patch.object(api, "_installed", return_value={}):
            self.assertFalse(api.azure_capabilities()["sdk_ready"])
            self.assertRaises(RuntimeError, api.prepare, self.data)

    def test_job_mismatch(self):
        for key in ("id", "target", "status", "providerId", "inputDataFormat", "outputDataFormat",
                    "containerUri", "outputDataUri"):
            bad = deepcopy(self.raw)
            bad["job"][key] = "other"
            self.assertRaises(RuntimeError, api.check_result, api._validate(self.data), bad)

    def test_bad_sdk_classification(self):
        self.raw["statuses"]["Cancelled"]["succeeded"] = True
        self.assertRaises(RuntimeError, self.receipt)

    def test_probabilities(self):
        for item in (False, -.1, float("nan"), float("inf"), 0., 1.):
            self.raw["probabilities"]["00"] = item
            self.assertRaises(RuntimeError, self.receipt)

    def test_collection_and_retry(self):
        receipt = self.receipt()
        result = self.trace("interrupted running completed collect collect", receipt)
        self.assertEqual((result["sdk_status"], result["deliveries"], result["duplicates"]),
                         ("Succeeded", 1, 1))
        self.assertEqual(result["task_id"], receipt["job"]["id"])
        self.assertEqual(result["artifact_sha256"], digest(receipt["artifact"]))
        self.assertFalse(result["persistent"])
        self.assertEqual(self.trace("completed", receipt)["deliveries"], 0)

    def test_client_and_job_states(self):
        for state, sdk in (("failed", "Failed"), ("cancelled", "Cancelled"),
                           ("expired", None), ("interrupted", None)):
            result = self.trace(state + " collect")
            self.assertEqual((result["sdk_status"], result["unavailable"]), (sdk, 1))
            self.assertIsNone(result["artifact_sha256"])
            self.assertRaises(ValueError, self.trace, state, self.receipt())

    def test_illegal_histories(self):
        for tail in ("completed", "expired running", "cancelled running", "failed completed",
                     "interrupted completed", "collect running", "failed collect collect collect"):
            self.assertRaises(ValueError, self.trace, tail)

    def test_tampered_receipts(self):
        receipt = self.receipt()
        for k, v in (("physical_device", True), ("engine", "hosted"), ("workspace", "remote"),
                     ("wall_ns", True), ("sampling", 0), ("program_sha256", "bad")):
            self.assertRaises(ValueError, self.trace, "completed collect", {**receipt, k: v})
        receipt["artifact"]["histogram"].update({"0": 0., "2": .5})
        receipt["artifact_sha256"] = digest(receipt["artifact"])
        self.assertRaises(ValueError, self.trace, "completed collect", receipt)
