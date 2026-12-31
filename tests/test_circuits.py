"""Standalone, offline references for the v1 local gate simulator."""

from copy import deepcopy
from hashlib import sha256
import json
from math import fsum
import unittest

from quantum_mcp.circuits import prepare, simulate


def gate(name, *wires):
    return {"gate": name, "qubits": list(wires)}


def bell(**changes):
    return {"schema_version": 1, "qubits": 2, "gates": [gate("h", 0), gate("cx", 0, 1)],
            "shots": 1024, "seed": 8142, "readout_error": 0.0, **changes}


class CircuitTests(unittest.TestCase):
    def test_complete_canonical_digest_and_identity(self):
        data = bell()
        original = deepcopy(data)
        metadata = prepare(data)
        payload = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("ascii")
        self.assertEqual(metadata["input_sha256"], sha256(payload).hexdigest())
        self.assertEqual(metadata["gate_count"], 2)
        self.assertEqual(metadata["max_parallel_threads"], 1)
        self.assertEqual(metadata["device"], "CPU")
        self.assertEqual(metadata, prepare(dict(reversed(data.items()))))
        self.assertEqual(json.loads(json.dumps(metadata, allow_nan=False)), metadata)
        for changed in (bell(seed=1), bell(shots=1), bell(readout_error=0.1),
                        bell(qubits=3), bell(gates=data["gates"][::-1])):
            self.assertNotEqual(metadata["input_sha256"], prepare(changed)["input_sha256"])
        self.assertEqual(data, original)

    def test_ideal_bell_and_noisy_native_parity(self):
        from qiskit import QuantumCircuit
        from qiskit_aer import AerSimulator
        from qiskit_aer.noise import NoiseModel, ReadoutError

        native = QuantumCircuit(2, 2)
        native.h(0)
        native.cx(0, 1)
        native.measure([0, 1], [0, 1])
        for error, kind in ((0, "ideal-simulation"), (0.1, "noisy-simulation")):
            data = bell(readout_error=error)
            original = deepcopy(data)
            result = simulate(data)
            model = None
            if error:
                model = NoiseModel()
                model.add_all_qubit_readout_error(ReadoutError([[0.9, 0.1], [0.1, 0.9]]))
            backend = AerSimulator(method="statevector", device="CPU", max_parallel_threads=1,
                                   noise_model=model)
            counts = backend.run(native, seed_simulator=8142, shots=1024).result().get_counts()
            self.assertEqual(result["counts"], counts)
            self.assertEqual(result["execution_kind"], kind)
            self.assertEqual(result["ideal_probabilities"], {"00": 0.5, "01": 0, "10": 0, "11": 0.5})
            for key, value in result["expected_probabilities"].items():
                odd = error * (1 - error)
                self.assertAlmostEqual(value, odd if key in ("01", "10") else 0.5 - odd)
            self.assertEqual(result, simulate(data))
            self.assertEqual(data, original)
            self.assertEqual(result, json.loads(json.dumps(result, allow_nan=False)))
            self.assertTrue(all(result[k] == v for k, v in prepare(data).items()))
            self.assertEqual(set(result["versions"]), {"qiskit", "qiskit_aer"})

    def test_bit_order_and_reversible_gates(self):
        options = [
            ([], "000"),
            ([gate("x", 0)], "001"),
            ([gate("y", 2)], "100"),
            ([gate("x", 1), gate("cx", 1, 0)], "011"),
            ([gate("x", 2), gate("swap", 1, 2)], "010"),
            ([gate("x", 0), gate("x", 2), gate("ccx", 2, 0, 1)], "111"),
            ([gate("x", 2), gate("h", 1), gate("cz", 2, 1), gate("h", 1)], "110"),
        ]
        for gates, expected in options:
            with self.subTest(gates=gates):
                result = simulate(bell(qubits=3, gates=gates, shots=32))
                self.assertEqual(result["counts"], {expected: 32})
                self.assertAlmostEqual(result["ideal_probabilities"][expected], 1)

    def test_phase_interference(self):
        for sequence in (["z"], ["s", "s"], ["sdg", "sdg"], ["t"] * 4, ["tdg"] * 4):
            gates = [gate(name, 0) for name in ["h", *sequence, "h"]]
            result = simulate(bell(qubits=1, gates=gates, shots=16))
            self.assertEqual(result["counts"], {"1": 16})
            self.assertAlmostEqual(result["ideal_probabilities"]["1"], 1)

    def test_analytic_readout_via_hamming_distances(self):
        # A GHZ state has only two ideal components. Check every noisy output
        # against their equal mixture of independent bit-flip probabilities.
        n, p = 8, 0.2
        gates = [gate("h", 0), *(gate("cx", i - 1, i) for i in range(1, n))]
        result = simulate(bell(qubits=n, gates=gates, readout_error=p, shots=4096))
        measured = result["expected_probabilities"]
        self.assertEqual(len(measured), 256)
        self.assertEqual(sum(result["counts"].values()), 4096)
        self.assertAlmostEqual(fsum(measured.values()), 1)
        for word, probability in measured.items():
            d = word.count("1")
            self.assertAlmostEqual(probability, 0.5 * (
                p**d * (1 - p)**(n - d) + p**(n - d) * (1 - p)**d))

    def test_allowed_boundaries(self):
        first = simulate(bell(qubits=1, gates=[], seed=0, shots=1))
        self.assertEqual(first["counts"], {"0": 1})
        last = simulate(bell(qubits=8, gates=[gate("x", 7)] * 128,
                             seed=2**32 - 1, shots=4096, readout_error=0.5))
        self.assertEqual(set(last["expected_probabilities"].values()), {1 / 256})
        self.assertEqual(last["ideal_probabilities"]["00000000"], 1)
        self.assertEqual(sum(last["counts"].values()), 4096)

    def test_reject_invalid_fields_and_bounds(self):
        for bad in (None, [], {}, "qasm", bell(provider="remote"), bell(gate="x")):
            with self.assertRaises(ValueError):
                prepare(bad)
        for key in bell():
            data = bell()
            del data[key]
            with self.assertRaises(ValueError):
                prepare(data)
        for key, values in {
            "schema_version": [True, 1.0, "1", 2],
            "qubits": [0, True, 9, "3", 2.0],
            "shots": [0, False, 4097, "10", 1.0],
            "seed": [-1, 2**32, None, False, 1.0],
            "readout_error": [-0.0001, 0.5001, float("nan"), float("inf"), True, "0", None],
            "gates": [None, (), "h", {}, [gate("x", 0)] * 129],
        }.items():
            for bad in values:
                with self.subTest(field=key, value=bad), self.assertRaises(ValueError):
                    prepare(bell(**{key: bad}))

    def test_reject_unlisted_instructions_and_bad_wiring(self):
        for bad in (None, "x", {}, {"gate": "x"}, {"qubits": [0]},
                    {"gate": "x", "qubits": [0], "angle": 2},
                    {"gate": "x", "qubits": (0,)}, gate([], 0), gate("measure", 0),
                    gate("__init__", 0), gate("reset", 0), gate("X", 1), gate("x"),
                    gate("cx", 1), gate("x", 0, 1), gate("x", -1), gate("x", 2),
                    gate("x", False), gate("x", 0.0), gate("x", [0]), gate("cx", 1, 1),
                    gate("ccx", 1, 0, 1), gate("h", "0")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                simulate(bell(gates=[bad]))
