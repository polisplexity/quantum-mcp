"""Offline contract and numerical checks for the optional qsim CPU profiler."""

from copy import deepcopy
from importlib.metadata import PackageNotFoundError
import json
from math import fsum
import unittest
from unittest.mock import patch

from quantum_mcp import cirq_engine, qsim_engine


def gate(name, *wires):
    return {"gate": name, "qubits": list(wires)}


def request(**changes):
    return {"schema_version": 1, "qubits": 3, "gates": [gate("h", 0), gate("cx", 0, 1)],
            "shots": 1024, "seed": 0, "readout_error": 0.0, **changes}


class QsimContractTests(unittest.TestCase):
    def test_prepare_preserves_identity_and_pins_cpu_options(self):
        data = request()
        expected = {**cirq_engine.prepare(data), "backend": "qsimcirq.QSimSimulator",
                    "max_parallel_threads": 1, "precision": "complex64", "use_gpu": False,
                    "max_fused_gate_size": 2}
        self.assertEqual(qsim_engine.prepare(data), expected)

    def test_reject_noise_and_option_overrides_before_loading_sdk(self):
        invalid = [request(readout_error=0.01), request(readout_error=False), request(use_gpu=True),
                   request(cpu_threads=2), request(seed=-1), request(qubits=9), request(shots=0),
                   request(gates=[gate("measure", 0)]), request(gates=[gate("cx", 0, 0)])]
        with patch.object(qsim_engine, "require_sdk") as load:
            for data in invalid:
                with self.subTest(data=data), self.assertRaises(ValueError):
                    qsim_engine.profile(data)
            load.assert_not_called()

    def test_missing_or_mismatched_sdk(self):
        with patch.object(qsim_engine, "version", side_effect=PackageNotFoundError):
            self.assertIsNone(qsim_engine._installed())
            with self.assertRaisesRegex(RuntimeError, "qsimcirq"):
                qsim_engine.profile(request())
        with patch.object(qsim_engine, "version", return_value="0.0.0"):
            with self.assertRaisesRegex(RuntimeError, "qsimcirq"):
                qsim_engine.require_sdk()
        with patch.object(qsim_engine, "version", return_value=qsim_engine.SDK), \
                patch.object(cirq_engine, "_installed", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "cirq-core"):
                qsim_engine.require_sdk()

    def test_reject_bad_norm_before_normalizing(self):
        import numpy as np

        near = np.array([1.000002, 0], dtype=np.complex64)
        self.assertEqual(qsim_engine._probabilities(near, 1), {"0": 1, "1": 0})
        for row in ([0, 0], [1.00001, 0], [float("nan"), 0], [float("inf"), 0], [1]):
            with self.subTest(row=row), self.assertRaises(RuntimeError):
                qsim_engine._probabilities(np.asarray(row, dtype=np.complex64), 1)
        with self.assertRaises(RuntimeError):
            qsim_engine._probabilities(np.array([1, 0], dtype=np.complex128), 1)


@unittest.skipUnless(qsim_engine._installed() == qsim_engine.SDK
                     and cirq_engine._installed() == cirq_engine.SDK, "Pinned qsim and Cirq required")
class QsimProfileTests(unittest.TestCase):
    def check_reference(self, data):
        original = deepcopy(data)
        result = qsim_engine.profile(data)
        reference = cirq_engine.simulate(data)["ideal_probabilities"]
        actual = result["ideal_probabilities"]
        self.assertEqual(reference.keys(), actual.keys())
        for bits, probability in reference.items():
            self.assertAlmostEqual(actual[bits], probability, delta=1e-5, msg=bits)
        self.assertAlmostEqual(fsum(actual.values()), 1.0, delta=1e-12)
        self.assertEqual(result["expected_probabilities"], actual)
        self.assertEqual(result["execution_kind"], "ideal-simulation")
        self.assertEqual(result["versions"], {"cirq_core": "1.6.1", "qsimcirq": "0.22.1"})
        self.assertIsInstance(result["profile"], dict)
        self.assertTrue(result["profile"])
        self.assertTrue(all(result[k] == v for k, v in qsim_engine.prepare(data).items()))
        self.assertEqual(sum(result["counts"].values()), data["shots"])
        self.assertTrue(result["counts"].keys() <= actual.keys())
        self.assertEqual(result, json.loads(json.dumps(result, allow_nan=False)))
        self.assertEqual(data, original)
        return result

    def test_fresh_native_sample_seed_zero_and_reversed_order(self):
        import cirq
        import qsimcirq

        q0, q1, q2 = cirq.LineQubit.range(3)
        circuit = cirq.Circuit(cirq.H(q0), cirq.CNOT(q0, q1),
                               cirq.Moment(cirq.I(q) for q in (q2, q1, q0)),
                               cirq.measure(q2, q1, q0, key="meas"))
        options = qsimcirq.QSimOptions(cpu_threads=1, use_gpu=False, max_fused_gate_size=2)
        sampler = qsimcirq.QSimSimulator(qsim_options=options, seed=0)
        sample = sampler.run(circuit, repetitions=1024)
        expected = {format(i, "03b"): n for i, n in sample.histogram(key="meas").items()}
        result = self.check_reference(request())
        self.assertEqual(result["counts"], expected)
        self.assertEqual(set(expected), {"000", "011"})
        self.assertEqual(qsim_engine.profile(request())["counts"], expected)

    def test_idle_and_reversible_wires(self):
        cases = [(1, [], "0"), (8, [], "00000000"), (4, [gate("x", 0)], "0001"),
                 (4, [gate("y", 3)], "1000"), (4, [gate("x", 2), gate("swap", 2, 0)], "0001"),
                 (4, [gate("x", 0), gate("x", 3), gate("ccx", 3, 0, 1)], "1011")]
        for width, gates, word in cases:
            with self.subTest(width=width, gates=gates):
                result = self.check_reference(request(qubits=width, gates=gates, shots=32))
                self.assertEqual(result["counts"], {word: 32})
                self.assertEqual(len(result["ideal_probabilities"]), 2**width)

    def test_phase_interference(self):
        for phase in (["s", "tdg"], ["sdg", "t"], ["z", "t"], ["t", "s"], ["tdg", "sdg"]):
            with self.subTest(phase=phase):
                gates = [gate("x", 2), gate("h", 1), gate("cz", 2, 1),
                         *(gate(name, 1) for name in phase), gate("h", 1)]
                self.check_reference(request(gates=gates, seed=8142))

    def test_upper_bounds(self):
        data = request(qubits=8, shots=4096, seed=2**32 - 1, gates=[gate("x", 7)] * 128)
        self.assertEqual(self.check_reference(data)["counts"], {"00000000": 4096})
