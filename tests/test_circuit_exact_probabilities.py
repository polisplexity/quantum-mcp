"""circuit_exact_probabilities: distribucion ideal exacta, local."""

import json
import unittest

from quantum_mcp import circuit_api as api


def _req(*gates, qubits=2, **extra):
    return {**api.circuit_example(), "qubits": qubits, **extra,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


BELL = (("h", [0]), ("cx", [0, 1]))


class ExactUnitTests(unittest.TestCase):
    def test_uso_exact_probabilities_bell_ignora_ruido(self):
        out = api.circuit_exact_probabilities(_req(*BELL, readout_error=0.2, shots=7))
        self.assertEqual(set(out["probabilities"]), {"00", "11"})
        self.assertAlmostEqual(out["probabilities"]["00"], 0.5)
        self.assertAlmostEqual(out["total"], 1.0)

    def test_x1_da_10_con_probabilidad_uno(self):
        out = api.circuit_exact_probabilities(_req(("x", [1])))
        self.assertEqual(out["probabilities"], {"10": 1.0})

    def test_sin_puertas_es_todo_ceros(self):
        self.assertEqual(api.circuit_exact_probabilities(_req())["probabilities"], {"00": 1.0})

    def test_h_en_tres_qubits_es_uniforme(self):
        out = api.circuit_exact_probabilities(
            _req(("h", [0]), ("h", [1]), ("h", [2]), qubits=3))
        self.assertEqual(len(out["probabilities"]), 8)
        self.assertAlmostEqual(out["probabilities"]["101"], 0.125)

    def test_circuito_invalido_se_rechaza(self):
        with self.assertRaises(ValueError):
            api.circuit_exact_probabilities(_req(("cx", [0, 0])))

    def test_se_anuncia_en_capabilities(self):
        self.assertIn("circuit_exact_probabilities", json.dumps(api.circuit_capabilities()))


if __name__ == "__main__":
    unittest.main()
