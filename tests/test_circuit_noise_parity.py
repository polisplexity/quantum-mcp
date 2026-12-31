"""Paridad Z ideal frente a ruidosa en circuit_compare_noise, simulación local."""

import unittest
from unittest.mock import patch

from quantum_mcp import circuit_api as api

IDEAL = {"00": 50, "11": 50}
NOISY = {"00": 40, "01": 10, "10": 10, "11": 40}


def _fake(ideal, noisy):
    return lambda req: {"counts": ideal if req["readout_error"] == 0 else noisy}


class NoiseParityTests(unittest.TestCase):
    def test_paridad_ideal_vs_ruido_uso_paridad_ruido(self):
        # a mano, qubits [0, 1]: ideal 100 pares de 100 -> +1; ruidoso 80 pares y 20 impares
        # -> (80 - 20) / 100 = 0.6; delta -0.4; error tipico ruidoso sqrt(0.64 / 100) = 0.08,
        # mitad del intervalo 1.96 * 0.08 = 0.1568, alto -0.2432 < 0 -> "differs".
        with patch.object(api, "circuit_simulate", side_effect=_fake(IDEAL, NOISY)):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25,
                                          parity_qubits=[0, 1], parity_level="0.95")
        p = r["parity"]
        self.assertEqual((p["first_expectation"], p["second_expectation"]), (1.0, 0.6))
        self.assertAlmostEqual(p["delta_expectation"], -0.4, places=12)
        self.assertAlmostEqual(p["delta_interval"]["high"], -0.4 + 1.96 * 0.08, places=3)
        self.assertEqual(p["verdict"], "differs")
        self.assertEqual(p, api.circuit_compare_parity(
            r["ideal"]["counts"], r["noisy"]["counts"], [0, 1], "0.95"))

    def test_un_qubit_sin_cambio(self):
        # <Z0> vale 0 en ambos lados (mitad 0, mitad 1), delta 0
        with patch.object(api, "circuit_simulate", side_effect=_fake(IDEAL, NOISY)):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25, parity_qubits=[0])
        self.assertEqual(r["parity"]["delta_expectation"], 0.0)
        self.assertNotIn("verdict", r["parity"])

    def test_sin_parity_el_informe_no_cambia(self):
        with patch.object(api, "circuit_simulate", side_effect=_fake(IDEAL, NOISY)):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25)
        self.assertNotIn("parity", r)

    def test_parity_invalida_se_rechaza_antes_de_simular(self):
        with patch.object(api, "circuit_simulate") as sim:
            for kw in ({"parity_qubits": [2]}, {"parity_qubits": []}, {"parity_qubits": [0, 0]},
                       {"parity_qubits": "0"}, {"parity_level": "0.95"},
                       {"parity_qubits": [0], "parity_level": "0.5"}):
                with self.subTest(kw=kw), self.assertRaises(ValueError):
                    api.circuit_compare_noise(api.circuit_example(), 0.25, **kw)
            sim.assert_not_called()


if __name__ == "__main__":
    unittest.main()
