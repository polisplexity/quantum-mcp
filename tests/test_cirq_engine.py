"""Checks for the optional CPU Cirq simulator and its shared input contract."""

from copy import deepcopy
from importlib.metadata import PackageNotFoundError
import json
from math import fsum
import unittest
from unittest.mock import patch

from quantum_mcp import circuits, cirq_engine


def gate(name, *wires):
    return {"gate": name, "qubits": list(wires)}


def request(**changes):
    return {"schema_version": 1, "qubits": 2, "gates": [gate("h", 0), gate("cx", 0, 1)],
            "shots": 1024, "seed": 8142, "readout_error": 0.0, **changes}


class CirqContractTests(unittest.TestCase):
    def test_prepare_uses_the_same_request_identity_without_aer_settings(self):
        data = request()
        original = deepcopy(data)
        expected = circuits.prepare(data)
        del expected["max_parallel_threads"]
        expected.update(backend="cirq.Simulator", measurement_key="meas")
        self.assertEqual(cirq_engine.prepare(data), expected)
        self.assertEqual(data, original)

    def test_invalid_requests_fail_before_loading_cirq(self):
        cases = [request(readout_error=0.001), request(readout_error=0.5),
                 request(readout_error=False), request(qubits=9), request(shots=0),
                 request(seed=2**32), request(gates=[gate("cx", 1, 1)]),
                 request(gates=[gate("measure", 0)]), request(backend="other")]
        with patch.object(cirq_engine, "require_sdk") as load:
            for case in cases:
                for operation in (cirq_engine.prepare, cirq_engine.simulate):
                    with self.subTest(case=case, operation=operation), self.assertRaises(ValueError):
                        operation(case)
            load.assert_not_called()

    def test_missing_or_wrong_sdk_is_not_silently_replaced(self):
        with patch.object(cirq_engine, "version", side_effect=PackageNotFoundError):
            self.assertIsNone(cirq_engine._installed())
            with self.assertRaisesRegex(RuntimeError, "cirq-core"):
                cirq_engine.simulate(request())
        with patch.object(cirq_engine, "version", return_value="0.0.0"):
            with self.assertRaisesRegex(RuntimeError, "cirq-core"):
                cirq_engine.simulate(request())


@unittest.skipUnless(cirq_engine._installed() == cirq_engine.SDK, "Optional pinned Cirq SDK absent")
class CirqSimulationTests(unittest.TestCase):
    def check_reference(self, data):
        original = deepcopy(data)
        result = cirq_engine.simulate(data)
        expected = circuits.simulate(data)["ideal_probabilities"]
        actual = result["ideal_probabilities"]
        self.assertEqual(actual.keys(), expected.keys())
        for bits, probability in expected.items():
            self.assertAlmostEqual(actual[bits], probability, delta=1e-10, msg=bits)
        self.assertAlmostEqual(fsum(actual.values()), 1.0, delta=1e-10)
        self.assertEqual(result["expected_probabilities"], actual)
        self.assertEqual(result["versions"], {"cirq_core": "1.6.1"})
        self.assertEqual(result["execution_kind"], "ideal-simulation")
        self.assertEqual(sum(result["counts"].values()), data["shots"])
        self.assertTrue(result["counts"].keys() <= actual.keys())
        self.assertTrue(all(result[k] == v for k, v in cirq_engine.prepare(data).items()))
        self.assertEqual(result, json.loads(json.dumps(result, allow_nan=False)))
        self.assertEqual(data, original)
        return result

    def test_native_cirq_seed_and_measurement_order(self):
        import cirq
        import numpy as np

        # The allowed states are deliberately asymmetric under bit reversal.
        data = request(qubits=3, seed=0, gates=[gate("h", 0), gate("cx", 0, 1)])
        q0, q1, q2 = cirq.LineQubit.range(3)
        native = cirq.Circuit(cirq.H(q0), cirq.CNOT(q0, q1), cirq.measure(q2, q1, q0, key="meas"))
        simulator = cirq.Simulator(dtype=np.complex128, seed=0)
        sample = simulator.run(native, repetitions=data["shots"])
        expected = {format(k, "03b"): n for k, n in sample.histogram(key="meas").items()}
        result = self.check_reference(data)
        self.assertEqual(result["counts"], expected)
        self.assertEqual(set(result["counts"]), {"000", "011"})
        self.assertEqual(result, cirq_engine.simulate(data))

    def test_empty_register_operations_and_idle_wires(self):
        cases = [(1, [], "0"), (8, [], "00000000"), (4, [gate("x", 0)], "0001"),
                 (4, [gate("y", 3)], "1000"), (4, [gate("x", 2), gate("swap", 2, 0)], "0001"),
                 (4, [gate("x", 0), gate("x", 3), gate("ccx", 3, 0, 1)], "1011")]
        for width, gates, word in cases:
            with self.subTest(width=width, gates=gates):
                result = self.check_reference(request(qubits=width, gates=gates, shots=16))
                self.assertEqual(result["counts"], {word: 16})
                self.assertEqual(len(result["ideal_probabilities"]), 2**width)

    def test_nontrivial_phase_interference(self):
        for phase in (["s", "tdg"], ["sdg", "t"], ["z", "t"], ["t", "s"], ["tdg", "sdg"]):
            with self.subTest(phase=phase):
                gates = [gate("x", 2), gate("h", 1), gate("cz", 2, 1),
                         *(gate(name, 1) for name in phase), gate("h", 1)]
                self.check_reference(request(qubits=3, gates=gates))

    def test_upper_bounds(self):
        data = request(qubits=8, shots=4096, seed=2**32 - 1, gates=[gate("x", 6)] * 128)
        self.assertEqual(self.check_reference(data)["counts"], {"00000000": 4096})
