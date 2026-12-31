"""H2 artifact integrity, local emulation and offline state handling."""

from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from quantum_mcp import quantinuum_api as api
from quantum_mcp.circuit_checks import digest


class H2Tests(TestCase):
    def setUp(self):
        self.data = dict(schema_version=1, level=2, qubits=1, gates=[dict(type="z", target=0)])
        self.meta = api._validate(self.data)
        wire = ["q", [0]]
        self.compiled = dict(qubits=[wire], bits=[], created_qubits=[], discarded_qubits=[],
                             implicit_permutation=[[wire, wire]], phase="0.5",
                             commands=[dict(op=dict(type="Rz", params=["1.0"]), args=[wire])])
        self.raw = {**self.meta, "physical_device": False, "sampling": False, "versions": api.SDK,
                    "execution_kind": "local-quantinuum-h2", "compiled": self.compiled,
                    "valid": True, "unitary_error": 0., "probabilities": {"0": 1., "1": 0.}}

    def receipt(self):
        return {**api.check_result(self.meta, self.raw), "wall_ns": 1}

    def replay(self, tail, receipt=None):
        return api.quantinuum_reconcile(dict(schema_version=1, events=["queued", "running", *tail.split()],
                                             receipt=receipt))

    def test_gate_and_width(self):
        for key, value in (("qubits", 57), ("qubits", 2), ("level", 3), ("level", False),
                           ("gates", []), ("shots", 1), ("target", "other"), ("workspace", "other")):
            self.assertRaises(ValueError, api.prepare, {**self.data, key: value})

    def test_missing_extra(self):
        with patch.object(api, "_installed", return_value={}):
            self.assertFalse(api.quantinuum_capabilities()["sdk_ready"])
            self.assertRaises(RuntimeError, api.prepare, self.data)

    def test_global_phase(self):
        self.assertLess(self.receipt()["independent_error"], 1e-12)
        self.compiled["phase"] = "1.5"
        self.assertLess(self.receipt()["independent_error"], 1e-12)

    def test_wrong_other_column(self):
        self.compiled["commands"] = []
        self.assertRaises(RuntimeError, self.receipt)

    def test_bad_artifacts(self):
        for key, val in (("implicit_permutation", []), ("phase", "nan"), ("bits", ["c"]),
                         ("commands", [None]), ("qubits", [["q", [False]]]), ("unknown", 0)):
            bad = deepcopy(self.raw)
            bad["compiled"][key] = val
            self.assertRaises(RuntimeError, api.check_result, self.meta, bad)

    def test_bad_parameters(self):
        for value in ("x", "1e999", 1., True, None, "0.0 + 1.0", [], "0" * 50):
            self.compiled["commands"][0]["op"]["params"] = [value]
            self.assertRaises(RuntimeError, self.receipt)

    def test_wrong_basis(self):
        self.compiled["commands"][0]["op"]["type"] = "CX"
        self.assertRaises(RuntimeError, self.receipt)

    def test_emulation(self):
        meta = api._validate(api.quantinuum_example())
        counts = {"00": 2101, "01": 0, "10": 0, "11": 1995}
        sample = {**meta, "physical_device": False, "sampling": True, "versions": api.SDK,
                  "execution_kind": "local-quantinuum-pecos", "shots": 4096, "seed": 126,
                  "counts": counts, "engine": "PECOS"}
        self.assertAlmostEqual(api.check_emulation(meta, sample)["max_sample_error"], 53/4096)
        for change in ({"seed": 125}, {"shots": True}, {"counts": {}}, {"physical_device": True},
                       {"counts": dict(zip(counts, [2100, 1, 0, 1995]))},
                       {"counts": dict(zip(counts, [3000, 0, 0, 1096]))}):
            self.assertRaises(RuntimeError, api.check_emulation, meta, {**sample, **change})

    def test_collection(self):
        receipt = self.receipt()
        replay = self.replay("interrupted running completed collect collect", receipt)
        self.assertEqual((replay["deliveries"], replay["duplicates"]), (1, 1))
        self.assertEqual(replay["compiled_sha256"], digest(self.compiled))
        for terminal in ("expired", "failed", "cancelled"):
            self.assertEqual(self.replay(terminal + " collect")["deliveries"], 0)
            self.assertRaises(ValueError, self.replay, terminal, receipt)

    def test_rehashed_program(self):
        receipt = self.receipt()
        receipt["compiled"]["commands"] = []
        receipt["compiled_sha256"] = digest(receipt["compiled"])
        self.assertRaises(ValueError, self.replay, "completed collect", receipt)
