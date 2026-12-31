"""Verify the complete operator, including basis ordering and global phase."""

from cmath import exp
from math import inf, nan
import unittest

import numpy as np
from qiskit.quantum_info import Operator

from quantum_mcp.coverage import CoverageProblem, qubo
from quantum_mcp.direct_phase import cost_layer


class CostLayerTests(unittest.TestCase):
    def setUp(self):
        self.model = qubo(CoverageProblem.from_matrix({
            "sites": [{"id": name} for name in "ABCD"],
            "schools": [
                {"id": str(i), "distances_m": row, "status": ["routed"] * 4}
                for i, row in enumerate([[1, 2, 5, 1], [4, 1, 7, 1], [6, 4, 9, 0]])
            ],
        }, 2))

    def test_operator(self):
        for gamma in (0, -0.187, 0.731):
            with self.subTest(gamma=gamma):
                layer = cost_layer(self.model, gamma)
                self.assertEqual(layer.num_qubits, 4)
                self.assertEqual(dict(layer.count_ops()), {"p": 4, "cp": 6})
                expected = [exp(-1j * gamma * self.model.value(i)) for i in range(16)]
                np.testing.assert_allclose(Operator(layer).data, np.diag(expected), atol=1e-11, rtol=0)

    def test_invalid_angles(self):
        for gamma in (True, "0", inf, nan, None):
            with self.subTest(gamma=gamma), self.assertRaises(ValueError):
                cost_layer(self.model, gamma)
