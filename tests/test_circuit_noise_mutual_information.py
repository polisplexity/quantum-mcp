"""Información mutua ideal frente a ruidosa en circuit_compare_noise, simulación local."""

import unittest
from math import log2
from unittest.mock import patch

from quantum_mcp import circuit_api as api

IDEAL = {"00": 50, "11": 50}
NOISY = {"00": 40, "01": 10, "10": 10, "11": 40}


def _fake(ideal, noisy):
    return lambda req: {"counts": ideal if req["readout_error"] == 0 else noisy}


class NoiseMutualInformationTests(unittest.TestCase):
    def test_pareja_ideal_vs_ruido_uso_informacion_mutua_ruido(self):
        # a mano: marginales 50/50 en ambos lados (1 bit cada uno). Ideal: H conjunta 1 bit
        # -> I = 1. Ruidoso (.4,.1,.1,.4): H conjunta = 1.7219 -> I = 2 - 1.7219 = 0.2781.
        h_noisy = 0.8 * log2(2.5) + 0.2 * log2(10)
        with patch.object(api, "circuit_simulate", side_effect=_fake(IDEAL, NOISY)):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25,
                                          mutual_information_qubits=[0, 1],
                                          mutual_information_level="0.95")
        m = r["mutual_information"]
        self.assertAlmostEqual(m["first_mutual_information_bits"], 1.0, places=12)
        self.assertAlmostEqual(m["second_mutual_information_bits"], 2 - h_noisy, places=12)
        self.assertAlmostEqual(m["delta_mutual_information_bits"], (2 - h_noisy) - 1.0,
                               places=12)
        self.assertEqual(m["verdict"], "differs")
        self.assertEqual(m, api.circuit_compare_mutual_information(
            r["ideal"]["counts"], r["noisy"]["counts"], 0, 1, "0.95"))

    def test_sin_parametro_el_informe_no_cambia(self):
        with patch.object(api, "circuit_simulate", side_effect=_fake(IDEAL, NOISY)):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25)
        self.assertNotIn("mutual_information", r)

    def test_entrada_invalida_se_rechaza_antes_de_simular(self):
        with patch.object(api, "circuit_simulate") as sim:
            for kw in ({"mutual_information_qubits": [0]},
                       {"mutual_information_qubits": [0, 1, 1]},
                       {"mutual_information_qubits": [0, 0]},
                       {"mutual_information_qubits": [0, 2]},
                       {"mutual_information_qubits": "01"},
                       {"mutual_information_level": "0.95"},
                       {"mutual_information_qubits": [0, 1],
                        "mutual_information_level": "0.5"}):
                with self.subTest(kw=kw), self.assertRaises(ValueError):
                    api.circuit_compare_noise(api.circuit_example(), 0.25, **kw)
            sim.assert_not_called()


if __name__ == "__main__":
    unittest.main()
