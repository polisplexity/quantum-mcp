"""circuit_state_overlap: solapamiento exacto entre los estados de salida de dos circuitos."""

import json
import unittest

from quantum_mcp import circuit_api as api


def _req(*gates, qubits=2, **extra):
    return {**api.circuit_example(), "qubits": qubits, **extra,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class StateOverlapTests(unittest.TestCase):
    def test_estados_iguales_y_ortogonales_uso_state_overlap(self):
        bell = _req(("h", [0]), ("cx", [0, 1]), readout_error=0.3, shots=5)
        same = api.circuit_state_overlap(bell, _req(("h", [0]), ("cx", [0, 1])))
        self.assertAlmostEqual(same["overlap"], 1.0)
        self.assertTrue(same["same_state"])
        # |00> frente a |11>: ortogonales
        out = api.circuit_state_overlap(_req(qubits=2), _req(("x", [0]), ("x", [1])))
        self.assertAlmostEqual(out["overlap"], 0.0)
        self.assertFalse(out["same_state"])
        # |0> frente a |+>: 1/2
        half = api.circuit_state_overlap(_req(qubits=1), _req(("h", [0]), qubits=1))
        self.assertAlmostEqual(half["overlap"], 0.5)

    def test_fase_global_no_cuenta(self):
        # Z sobre |0> solo cambia la fase global del estado; X,Z,X,Z da -1 sobre |0>
        a = _req(("x", [0]), ("z", [0]), ("x", [0]), ("z", [0]), qubits=1)
        self.assertAlmostEqual(api.circuit_state_overlap(a, _req(qubits=1))["overlap"], 1.0)

    def test_distingue_de_equivalencia_unitaria(self):
        # el cx con control en |0> no hace nada sobre ese estado, pero no es la identidad
        first, second = _req(("cx", [0, 1])), _req()
        self.assertTrue(api.circuit_state_overlap(first, second)["same_state"])
        self.assertFalse(api.circuit_equivalent(first, second)["equivalent"])

    def test_entradas_invalidas_se_rechazan(self):
        with self.assertRaises(ValueError):
            api.circuit_state_overlap(_req(qubits=1), _req(qubits=2))
        with self.assertRaises(ValueError):
            api.circuit_state_overlap(_req(("foo", [0])), _req())

    def test_se_anuncia_en_capabilities(self):
        self.assertIn("circuit_state_overlap", json.dumps(api.circuit_capabilities()))


if __name__ == "__main__":
    unittest.main()
