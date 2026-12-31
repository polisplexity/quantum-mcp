"""Independent checks of the direct experiment, excluding the held-out case."""
from hashlib import sha256
import json
from math import pi
import unittest

import numpy as np
from qiskit import QuantumCircuit, transpile
from qiskit.quantum_info import Statevector
from qiskit_aer import AerSimulator

from quantum_mcp.coverage import qubo
from quantum_mcp.protocol import load_protocol, RECIPE_SHA256
from quantum_mcp.qaoa import build_circuit, checked_fit, expectation
from quantum_mcp.sampling import summarize_counts


class DirectQAOATests(unittest.TestCase):
    def setUp(self):
        self.protocol = load_protocol()
        self.model = qubo(self.protocol.development[0].problem)

    def test_mixing_and_phase(self):
        # RX(pi) flips every site with a factor of -i, so the cost
        # phase in each output came from the complement of that mask.
        observed = Statevector.from_instruction(build_circuit(self.model, 0.31, pi / 2))
        expected = [(-1j)**3 * np.exp(-0.31j * self.model.value(7 - mask)) / np.sqrt(8)
                    for mask in range(8)]
        np.testing.assert_allclose(observed.data, expected, atol=1e-10, rtol=0)

    def test_expectation_includes_infeasible_states(self):
        probs = np.array([0.25, 0.05, 0.2, 0.04, 0.01, 0.1, 0.2, 0.15])
        expected = sum(p * self.model.value(i) for i, p in enumerate(probs))
        self.assertAlmostEqual(expectation(self.model, probs), expected)

    def test_measured_site_order_after_compilation(self):
        # One deterministic calibration shot, outside the comparison sample.
        problem = self.protocol.development[2].problem
        circuit = QuantumCircuit(len(problem.sites))
        circuit.x([0, 5])
        compiled = transpile(circuit, basis_gates=list(self.protocol.basis_gates),
                             seed_transpiler=self.protocol.compiler_seed, num_processes=1,
                             optimization_level=self.protocol.optimization_level)
        compiled.measure_all()
        aer = AerSimulator(method="statevector", device="CPU", max_parallel_threads=1)
        counts = aer.run(compiled, shots=1, seed_simulator=8142).result().get_counts()
        self.assertEqual(dict(counts), {"00100001": 1})
        summary = summarize_counts(problem, dict(counts), 1)
        self.assertEqual(summary["valid_modes"][0]["sites"], ["A", "F"])

    def test_artifact_binding(self):
        # Equal synthetic objectives give the first pair of indices.
        record = {
            "recipe_sha256": RECIPE_SHA256,
            "development_sha256": {c.name: c.input_sha256 for c in self.protocol.development},
            "expectations": {c.name: [0.0] * 256 for c in self.protocol.development},
            "indices": [0, 0],
        }
        raw = json.dumps(record).encode()
        self.assertEqual(checked_fit(raw, sha256(raw).hexdigest()).indices, (0, 0))
        with self.assertRaises(ValueError):
            checked_fit(raw + b" ", sha256(raw).hexdigest())
        for field, value in (("indices", [1, 0]), ("indices", [False, 0]), ("indices", None),
                             ("development_sha256", {}), ("recipe_sha256", "altered"),
                             ("expectations", {"reserved-six": []})):
            raw = json.dumps({**record, field: value}).encode()
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                checked_fit(raw, sha256(raw).hexdigest())

    def test_simulate_case_uniform_oracle(self):
        # Indices (0, 0) mean alpha = beta = 0: the circuit is H on every
        # qubit, so the independent oracle is the uniform distribution.
        from itertools import combinations
        from math import comb, sqrt
        from quantum_mcp.qaoa import Fit, simulate_case

        case = self.protocol.development[0]
        problem = case.problem
        n = len(problem.sites)
        result = simulate_case(case, Fit((0, 0), "f" * 64))
        self.assertEqual(result["execution_kind"], "local-ideal-aer-statevector")
        self.assertEqual((result["gamma"], result["beta"]), (0.0, 0.0))
        self.assertEqual(result["qubits"], n)
        self.assertEqual(result["sites_by_bit"], list(problem.sites))
        self.assertEqual(result["fit_sha256"], "f" * 64)
        np.testing.assert_allclose(result["ideal_probabilities"], [1 / 2**n] * 2**n,
                                   atol=1e-12, rtol=0)
        self.assertLess(result["max_state_error"], self.protocol.statevector_atol)
        self.assertLess(result["compiled_state_error"], self.protocol.statevector_atol)
        pairs = list(combinations(range(n), 2))
        mean_score = sum(len(problem.covered(p)) for p in pairs) / len(pairs)
        p_valid = comb(n, 2) / 2**n
        shots = self.protocol.shots
        self.assertEqual([s["seed"] for s in result["samples"]], list(self.protocol.seeds))
        for sample in result["samples"]:
            self.assertEqual(sum(sample["counts"].values()), shots)
            self.assertEqual(sample["valid"] + sample["invalid"], shots)
            sigma = sqrt(p_valid * (1 - p_valid) / shots)
            self.assertAlmostEqual(sample["valid_rate"], p_valid, delta=5 * sigma)
            self.assertLessEqual(sample["best_valid_score"],
                                 max(len(problem.covered(p)) for p in pairs))
            self.assertAlmostEqual(sample["mean_valid_score"], mean_score,
                                   delta=0.2 * mean_score)

    def test_simulate_case_rejects_bad_indices(self):
        from quantum_mcp.qaoa import Fit, simulate_case

        size = self.protocol.grid_size
        case = self.protocol.development[0]
        for indices in ((0,), (0, 0, 0), (size, 0), (0, -1), (True, 0), (0.0, 0)):
            with self.subTest(indices=indices), self.assertRaises(ValueError):
                simulate_case(case, Fit(indices, "f" * 64))
