"""Correlación Z ideal frente a ruidosa en circuit_compare_noise, simulación local."""

import unittest
from unittest.mock import patch

from quantum_mcp import circuit_api as api

IDEAL = {"00": 50, "11": 50}
NOISY = {"00": 40, "01": 10, "10": 10, "11": 40}


def _fake(ideal, noisy):
    return lambda req: {"counts": ideal if req["readout_error"] == 0 else noisy}


class NoiseCorrelationTests(unittest.TestCase):
    def test_pareja_ideal_vs_ruido_uso_correlacion_ruido(self):
        # a mano: marginales Z nulas en ambos lados. Ideal: ZZ = 1 -> cov 1.
        # Ruidoso (.4,.1,.1,.4): ZZ = .8 - .2 = .6 -> cov .6; delta -.4.
        with patch.object(api, "circuit_simulate", side_effect=_fake(IDEAL, NOISY)):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25,
                                          correlation_qubits=[0, 1], correlation_level="0.95")
        c = r["correlation"]
        self.assertAlmostEqual(c["first_expectation_product"], 1.0, places=12)
        self.assertAlmostEqual(c["second_expectation_product"], 0.6, places=12)
        self.assertAlmostEqual(c["delta_expectation_product"], -0.4, places=12)
        self.assertAlmostEqual(c["delta_covariance"], -0.4, places=12)
        self.assertEqual(c["verdict"], "differs")
        self.assertEqual(c, api.circuit_compare_correlation(
            r["ideal"]["counts"], r["noisy"]["counts"], 0, 1, "0.95"))

    def test_sin_parametro_el_informe_no_cambia(self):
        with patch.object(api, "circuit_simulate", side_effect=_fake(IDEAL, NOISY)):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25)
        self.assertNotIn("correlation", r)

    def test_entrada_invalida_se_rechaza_antes_de_simular(self):
        with patch.object(api, "circuit_simulate") as sim:
            for kw in ({"correlation_qubits": [0]},
                       {"correlation_qubits": [0, 1, 1]},
                       {"correlation_qubits": [0, 0]},
                       {"correlation_qubits": [0, 2]},
                       {"correlation_qubits": "01"},
                       {"correlation_level": "0.95"},
                       {"correlation_qubits": [0, 1], "correlation_level": "0.5"}):
                with self.subTest(kw=kw), self.assertRaises(ValueError):
                    api.circuit_compare_noise(api.circuit_example(), 0.25, **kw)
            sim.assert_not_called()


if __name__ == "__main__":
    unittest.main()
