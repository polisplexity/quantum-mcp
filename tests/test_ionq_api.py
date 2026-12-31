"""Native IonQ matrix conventions and local collection boundaries."""

from copy import deepcopy
from math import sqrt
from unittest import TestCase
from unittest.mock import patch

from quantum_mcp import ionq_api as api
from quantum_mcp.circuit_checks import digest


class IonQTests(TestCase):
    def setUp(self):
        self.example = api.ionq_example()
        self.ms = self.example["gates"][0]
        self.meta = api._validate(self.example)
        self.raw = {**self.meta, "versions": api.SDK.copy(), "execution_kind": "local-ionq-native",
                    "sampling": False, "physical_device": False, "statuses": api.STATUSES.copy(),
                    "program": api.program_for(self.example),
                    "amplitudes": {"00": [sqrt(.5), 0.], "01": [0., 0.],
                                   "10": [0., 0.], "11": [0., -sqrt(.5)]},
                    "probabilities": {"00": .5, "01": 0., "10": 0., "11": .5}}

    def receipt(self):
        return {**api.check_result(self.meta, self.raw), "wall_ns": 123}

    def replay(self, tail, receipt=None):
        return api.ionq_reconcile({"schema_version": 1, "events": ["queued", "running", *tail.split()],
                                   "receipt": receipt})

    def test_ms_probability(self):
        self.assertEqual(self.receipt()["units"], "turns")
        for angle, expected in ((0, 0.), (.125, (2 - sqrt(2)) / 4), (.25, .5)):
            data = dict(self.example, gates=[dict(self.ms, angle=angle)])
            value = api.reference(api._validate(data)["request"])["11"]
            self.assertAlmostEqual(value.real, 0.)
            self.assertAlmostEqual(value.imag, -sqrt(expected))

    def test_target_order(self):
        x = {"gate": "gpi", "target": 0, "phase": 0.}
        for wires, sign in (([0, 1], -1), ([1, 0], 1)):
            gate = dict(self.ms, targets=wires, phases=[.125, -.125])
            state = api.reference(dict(self.example, gates=[x, gate]))
            self.assertAlmostEqual(state["10"].real, sign * sqrt(.5))
            self.assertAlmostEqual(state["01"].real, sqrt(.5))

    def test_gpi2_phase_and_zz(self):
        half = dict(gate="gpi2", target=0, phase=0.)
        for phase, expected in ((0., 0.), (.5, 1.)):
            data = dict(self.example, qubits=1, gates=[half, dict(half, phase=phase)])
            self.assertAlmostEqual(abs(api.reference(data)["0"])**2, expected)
        zz = dict(gate="zz", targets=[0, 1], angle=.25)
        state = api.reference(dict(self.example, gates=[half, zz, half]))
        self.assertAlmostEqual(abs(state["00"])**2, .5)
        self.assertAlmostEqual(abs(state["01"])**2, .5)

    def test_no_mixed_entanglers(self):
        zz = dict(gate="zz", targets=[0, 1], angle=.125)
        for gates in ([self.ms, zz], [zz, self.ms]):
            self.assertRaises(ValueError, api.prepare, dict(self.example, gates=gates))

    def test_bounds_and_operands(self):
        for val in (True, -1, float("inf"), float("nan"), "0.2", .2500001):
            self.assertRaises(ValueError, api.prepare, dict(self.example, gates=[dict(self.ms, angle=val)]))
        for change in ({"phases": [0, 1.01]}, {"phases": [True, 0]}, {"phases": [0]},
                       {"targets": [1, 1]}, {"targets": [0, 2]}, {"targets": [0, 1.]},
                       {"targets": [[], 1]}, {"gate": "MS"}, {"phase": 0}):
            self.assertRaises(ValueError, api.prepare, dict(self.example, gates=[{**self.ms, **change}]))

    def test_request_boundary(self):
        for change in ({"gates": []}, {"qubits": 3}, {"schema_version": True}, {"qubits": 2.},
                       {"shots": 0}, {"url": "unused"}, {"gates": [self.ms] * 17}):
            self.assertRaises(ValueError, api.prepare, {**self.example, **change})

    def test_input_copy_and_integer_phases(self):
        sample = dict(self.example, gates=[dict(self.ms, phases=[-1, 1], angle=0)])
        meta = api._validate(sample)
        sample["gates"][0]["targets"].reverse()
        program = api.program_for(meta["request"])
        self.assertEqual(program["circuit"][0]["targets"], [0, 1])
        self.assertIs(type(program["circuit"][0]["angle"]), float)
        self.assertIs(type(program["circuit"][0]["phases"][0]), float)
        self.assertEqual(meta["input_sha256"], digest(meta["request"]))

    def test_missing_dependency(self):
        with patch.object(api, "_installed", return_value={}):
            self.assertFalse(api.ionq_capabilities()["sdk_ready"])
            self.assertRaises(RuntimeError, api.prepare, self.example)

    def test_altered_relative_phase(self):
        self.raw["amplitudes"]["11"][1] *= -1
        self.assertRaises(RuntimeError, self.receipt)

    def test_malformed_amplitudes(self):
        for pair in ([0., float("nan")], [0., float("inf")], [False, -sqrt(.5)], [0.], {}, None):
            self.raw["amplitudes"]["11"] = pair
            self.assertRaises(RuntimeError, self.receipt)

    def test_probabilities(self):
        for value in (True, float("nan"), -1., .499, .9):
            self.raw["probabilities"]["00"] = value
            self.assertRaises(RuntimeError, self.receipt)
        self.raw["probabilities"] = {"00": .5, "11": .5}
        self.assertRaises(RuntimeError, self.receipt)

    def test_worker_claims(self):
        for key, val in (("physical_device", True), ("versions", {}), ("statuses", {}),
                         ("sampling", 0), ("program", {}), ("execution_kind", "hosted")):
            self.assertRaises(RuntimeError, api.check_result, self.meta, {**self.raw, key: val})

    def test_client_events(self):
        for state, local, sdk in (("cancelled", "canceled", "CANCELLED"), ("failed", "failed", "ERROR"),
                                  ("interrupted", None, None), ("expired", None, None)):
            trace = self.replay(state + " collect")
            self.assertEqual((trace["api_status"], trace["sdk_status"]), (local, sdk))
            self.assertEqual((trace["unavailable"], trace["deliveries"]), (1, 0))
            self.assertIsNone(trace["program_sha256"])
            self.assertRaises(ValueError, self.replay, state, self.receipt())

    def test_recovered_collection(self):
        result = self.replay("interrupted running completed collect collect", self.receipt())
        self.assertEqual((result["deliveries"], result["duplicates"]), (1, 1))
        self.assertEqual(result["program_sha256"], digest(self.raw["program"]))
        self.assertFalse(result["persistent"])

    def test_tampering(self):
        receipt = deepcopy(self.receipt())
        receipt["program"]["circuit"][0]["angle"] = .125
        receipt["program_sha256"] = digest(receipt["program"])
        self.assertRaises(ValueError, self.replay, "completed collect", receipt)
        for key, value in (("units", "radians"), ("wall_ns", False), ("reference", {})):
            self.assertRaises(ValueError, self.replay, "completed collect", {**self.receipt(), key: value})
