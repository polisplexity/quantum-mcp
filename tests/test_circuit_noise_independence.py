"""Independencia de una pareja de qubits ideal frente a ruidosa en circuit_compare_noise."""

import unittest
from unittest.mock import patch

from quantum_mcp import circuit_api as api

IDEAL = {"00": 50, "11": 50}
NOISY = {"00": 40, "01": 10, "10": 10, "11": 40}
UNIFORM = {"00": 25, "01": 25, "10": 25, "11": 25}


def _fake(ideal, noisy):
    return lambda req: {"counts": ideal if req["readout_error"] == 0 else noisy}


class NoiseIndependenceTests(unittest.TestCase):
    def test_independencia_ideal_vs_ruido_uso_independencia_ruido(self):
        # a mano: tabla 50,0,0,50 -> chi2 = N = 100 (dependiente);
        # ruidosa 40,10,10,40 -> 100*(1600-100)^2/50^4 = 36; uniforme -> 0 (independiente).
        with patch.object(api, "circuit_simulate", side_effect=_fake(IDEAL, NOISY)):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25,
                                          independence_qubits=[0, 1])
        i = r["independence"]
        self.assertAlmostEqual(i["first_statistic"], 100.0, places=9)
        self.assertAlmostEqual(i["second_statistic"], 36.0, places=9)
        self.assertAlmostEqual(i["delta_statistic"], -64.0, places=9)
        self.assertFalse(i["verdict_changed"])
        self.assertEqual(i["level"], "0.95")
        with patch.object(api, "circuit_simulate", side_effect=_fake(IDEAL, UNIFORM)):
            u = api.circuit_compare_noise(api.circuit_example(), 0.25,
                                          independence_qubits=[1, 0],
                                          independence_level="0.99")
        j = u["independence"]
        self.assertAlmostEqual(j["delta_statistic"], -100.0, places=9)
        self.assertTrue(j["verdict_changed"])
        self.assertFalse(j["first_independent"])
        self.assertTrue(j["second_independent"])
        self.assertEqual(j["level"], "0.99")
        self.assertEqual(j, api.circuit_compare_independence(
            u["ideal"]["counts"], u["noisy"]["counts"], 1, 0, "0.99"))

    def test_sin_parametro_el_informe_no_cambia(self):
        with patch.object(api, "circuit_simulate", side_effect=_fake(IDEAL, NOISY)):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25)
        self.assertNotIn("independence", r)

    def test_entrada_invalida_se_rechaza_antes_de_simular(self):
        with patch.object(api, "circuit_simulate") as sim:
            for kw in ({"independence_level": "0.95"},
                       {"independence_qubits": [0]},
                       {"independence_qubits": [0, 1, 1]},
                       {"independence_qubits": [0, 0]},
                       {"independence_qubits": [0, 2]},
                       {"independence_qubits": [-1, 1]},
                       {"independence_qubits": "01"},
                       {"independence_qubits": [True, 1]},
                       {"independence_qubits": [0, 1], "independence_level": "0.5"}):
                with self.subTest(kw=kw), self.assertRaises(ValueError):
                    api.circuit_compare_noise(api.circuit_example(), 0.25, **kw)
            sim.assert_not_called()


if __name__ == "__main__":
    unittest.main()
