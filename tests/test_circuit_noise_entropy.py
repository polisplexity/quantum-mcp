"""Entropía de Shannon ideal frente a ruidosa en circuit_compare_noise, simulación local."""

import unittest
from math import log2
from unittest.mock import patch

from quantum_mcp import circuit_api as api

IDEAL = {"00": 50, "11": 50}
NOISY = {"00": 40, "01": 10, "10": 10, "11": 40}


def _fake(ideal, noisy):
    return lambda req: {"counts": ideal if req["readout_error"] == 0 else noisy}


class NoiseEntropyTests(unittest.TestCase):
    def test_entropia_ideal_vs_ruido_uso_entropia_ruido(self):
        # a mano, qubits [0, 1]: ideal 2 salidas al 50 % -> 1 bit; ruidoso (.4,.1,.1,.4)
        # -> 2 * .4 * log2(2.5) + 2 * .1 * log2(10) = 1.7219 bits; delta +0.7219.
        esperado = 0.8 * log2(2.5) + 0.2 * log2(10)
        with patch.object(api, "circuit_simulate", side_effect=_fake(IDEAL, NOISY)):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25,
                                          entropy_qubits=[0, 1], entropy_level="0.95")
        e = r["entropy"]
        self.assertAlmostEqual(e["first_entropy_bits"], 1.0, places=12)
        self.assertAlmostEqual(e["second_entropy_bits"], esperado, places=12)
        self.assertAlmostEqual(e["delta_entropy_bits"], esperado - 1.0, places=12)
        self.assertEqual(e["verdict"], "differs")
        self.assertEqual(e, api.circuit_compare_entropy(
            r["ideal"]["counts"], r["noisy"]["counts"], [0, 1], "0.95"))

    def test_un_qubit_sin_cambio(self):
        # el qubit 0 es 50/50 en ambos lados: 1 bit y delta 0
        with patch.object(api, "circuit_simulate", side_effect=_fake(IDEAL, NOISY)):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25, entropy_qubits=[0])
        self.assertEqual(r["entropy"]["delta_entropy_bits"], 0.0)
        self.assertNotIn("verdict", r["entropy"])

    def test_sin_entropy_el_informe_no_cambia(self):
        with patch.object(api, "circuit_simulate", side_effect=_fake(IDEAL, NOISY)):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25)
        self.assertNotIn("entropy", r)

    def test_entropy_invalida_se_rechaza_antes_de_simular(self):
        with patch.object(api, "circuit_simulate") as sim:
            for kw in ({"entropy_qubits": [2]}, {"entropy_qubits": []},
                       {"entropy_qubits": [0, 0]}, {"entropy_qubits": "0"},
                       {"entropy_level": "0.95"},
                       {"entropy_qubits": [0], "entropy_level": "0.5"}):
                with self.subTest(kw=kw), self.assertRaises(ValueError):
                    api.circuit_compare_noise(api.circuit_example(), 0.25, **kw)
            sim.assert_not_called()


if __name__ == "__main__":
    unittest.main()
