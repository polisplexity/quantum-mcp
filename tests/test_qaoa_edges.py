"""Direct QAOA edges: circuit guards, training record and artifact round trip.

Synthetic protocol data, local ideal simulation only; no providers or hardware.
"""

from hashlib import sha256
import json
from math import inf, nan
import unittest

import numpy as np
from qiskit.quantum_info import Statevector

from quantum_mcp.coverage import CoverageProblem, qubo
from quantum_mcp.protocol import RECIPE_SHA256, load_protocol
from quantum_mcp.qaoa import build_circuit, checked_fit, expectation, train


def _model(n):
    sites = [{"id": f"S{i}"} for i in range(n)]
    schools = [{"id": "O1", "distances_m": [0] + [100] * (n - 1), "status": ["routed"] * n}]
    return qubo(CoverageProblem.from_matrix({"sites": sites, "schools": schools}, 50))


class BuildCircuitGuards(unittest.TestCase):
    def test_site_count_limits_are_inclusive(self):
        for n in (2, 8):
            with self.subTest(n=n):
                self.assertEqual(build_circuit(_model(n), 0.1, 0.2).num_qubits, n)

    def test_rejects_bad_mixer_angle(self):
        model = _model(3)
        for beta in (nan, inf, -inf, True, "0.1", None, 1j):
            with self.subTest(beta=beta), self.assertRaises(ValueError):
                build_circuit(model, 0.1, beta)

    def test_zero_angles_give_uniform_state(self):
        # H on every qubit, no phase and RX(0): the oracle is 1/sqrt(2^n).
        state = Statevector.from_instruction(build_circuit(_model(4), 0.0, 0.0)).data
        np.testing.assert_allclose(state, [0.25] * 16, atol=1e-12, rtol=0)


class ExpectationOracle(unittest.TestCase):
    def test_point_mass_returns_that_mask_value(self):
        model = _model(3)
        for mask in range(8):
            probs = np.zeros(8)
            probs[mask] = 1.0
            with self.subTest(mask=mask):
                self.assertAlmostEqual(expectation(model, probs), model.value(mask))

    def test_uniform_equals_plain_mean(self):
        model = _model(4)
        mean = sum(model.value(m) for m in range(16)) / 16
        self.assertAlmostEqual(expectation(model, np.full(16, 1 / 16)), mean)


class TrainRecord(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.protocol = load_protocol()
        cls.record = train()

    def test_shape_and_origin_oracle(self):
        p, r = self.protocol, self.record
        self.assertEqual(r["execution_kind"], "local-ideal-statevector-training")
        self.assertEqual(r["recipe_sha256"], RECIPE_SHA256)
        self.assertEqual(set(r["expectations"]), {c.name for c in p.development})
        for case in p.development:
            scores = r["expectations"][case.name]
            self.assertEqual(len(scores), p.grid_size ** 2)
            model = qubo(case.problem)
            n = len(model.linear)
            # Grid point (0, 0) is alpha = beta = 0: the uniform distribution.
            mean = sum(model.value(m) for m in range(1 << n)) / (1 << n)
            self.assertAlmostEqual(scores[0], mean, places=9)
        self.assertLess(r["max_state_error"], p.statevector_atol)
        self.assertIsInstance(r["grid_boundary"], bool)

    def test_record_round_trips_through_checked_fit(self):
        raw = json.dumps(self.record, allow_nan=False).encode()
        fit = checked_fit(raw, sha256(raw).hexdigest())
        self.assertEqual(list(fit.indices), self.record["indices"])
        tampered = dict(self.record, indices=[self.record["indices"][1],
                                              self.record["indices"][0] ^ 1])
        raw2 = json.dumps(tampered, allow_nan=False).encode()
        with self.assertRaises(ValueError):
            checked_fit(raw2, sha256(raw2).hexdigest())


class CheckedFitMalformed(unittest.TestCase):
    def test_non_object_or_non_json_payloads_are_rejected(self):
        for raw in (b"[]", b"null", b"3", b"{", b""):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                checked_fit(raw, sha256(raw).hexdigest())


if __name__ == "__main__":
    unittest.main()
