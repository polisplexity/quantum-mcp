"""Marginal de qubits ideal frente a ruidosa en circuit_compare_noise, simulación local."""

import unittest
from unittest.mock import patch

from quantum_mcp import circuit_api as api

IDEAL = {"00": 50, "11": 50}
NOISY = {"00": 40, "01": 10, "10": 10, "11": 40}


def _fake(ideal, noisy):
    return lambda req: {"counts": ideal if req["readout_error"] == 0 else noisy}


class NoiseMarginalTests(unittest.TestCase):
    def test_marginal_ideal_vs_ruido_uso_marginal_ruido(self):
        # a mano, qubit 0: ideal P(0)=.5, P(1)=.5; ruidoso P(0)=(40+10)/100=.5 -> sin cambio.
        # qubits [0,1]: ideal 00=.5, 11=.5; ruidoso 00=.4, 01=.1, 10=.1, 11=.4;
        # deltas 00 -.1, 01 +.1, 10 +.1, 11 -.1; distancia de variacion total .2.
        with patch.object(api, "circuit_simulate", side_effect=_fake(IDEAL, NOISY)):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25,
                                          marginal_qubits=[0, 1], marginal_level="0.95")
            solo0 = api.circuit_compare_noise(api.circuit_example(), 0.25,
                                              marginal_qubits=[0])
        m = r["marginal"]
        delta = {c["state"]: c["delta"] for c in m["changes"]}
        self.assertEqual(sorted(delta), ["00", "01", "10", "11"])
        for estado, esperado in (("00", -0.1), ("01", 0.1), ("10", 0.1), ("11", -0.1)):
            self.assertAlmostEqual(delta[estado], esperado, places=12)
        self.assertAlmostEqual(m["total_variation_distance"], 0.2, places=12)
        self.assertTrue(all("verdict" in c for c in m["changes"]))
        self.assertEqual(m, api.circuit_compare_marginal(
            r["ideal"]["counts"], r["noisy"]["counts"], [0, 1], "0.95"))
        self.assertAlmostEqual(solo0["marginal"]["total_variation_distance"], 0.0, places=12)
        self.assertNotIn("verdict", solo0["marginal"]["changes"][0])

    def test_sin_parametro_el_informe_no_cambia(self):
        with patch.object(api, "circuit_simulate", side_effect=_fake(IDEAL, NOISY)):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25)
        self.assertNotIn("marginal", r)

    def test_entrada_invalida_se_rechaza_antes_de_simular(self):
        with patch.object(api, "circuit_simulate") as sim:
            for kw in ({"marginal_qubits": []},
                       {"marginal_qubits": [0, 0]},
                       {"marginal_qubits": [2]},
                       {"marginal_qubits": [-1]},
                       {"marginal_qubits": "01"},
                       {"marginal_level": "0.95"},
                       {"marginal_qubits": [0], "marginal_level": "0.5"}):
                with self.subTest(kw=kw), self.assertRaises(ValueError):
                    api.circuit_compare_noise(api.circuit_example(), 0.25, **kw)
            sim.assert_not_called()


if __name__ == "__main__":
    unittest.main()
