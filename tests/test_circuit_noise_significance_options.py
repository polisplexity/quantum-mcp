"""Nivel y contribuciones de la prueba de homogeneidad en circuit_compare_noise."""

import inspect
import unittest
from unittest.mock import patch

from quantum_mcp import circuit_api as api

IDEAL = {"00": 50, "11": 50}
NOISY = {"00": 40, "01": 10, "10": 10, "11": 40}


def _fake(ideal, noisy):
    return lambda req: {"counts": ideal if req["readout_error"] == 0 else noisy}


class NoiseSignificanceOptionsTests(unittest.TestCase):
    def test_estados_que_explican_la_diferencia_uso_contribuciones_ruido(self):
        # a mano: esperados 45, 5, 5, 45; aportes 2*25/45, 2*25/5, 2*25/5, 2*25/45;
        # estadistico 22.222; 01 y 10 aportan 10 cada uno (empate: gana 01), cuota 0.45.
        with patch.object(api, "circuit_simulate", side_effect=_fake(IDEAL, NOISY)):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25, significance_level="0.99",
                                          significance_top=2)
        sig = r["significance"]
        self.assertEqual(sig["level"], "0.99")
        self.assertAlmostEqual(sig["statistic"], 22.2222222, places=5)
        rows = sig["largest_contributions"]
        self.assertEqual([row["state"] for row in rows], ["01", "10"])
        self.assertAlmostEqual(rows[0]["contribution"], 10.0)
        self.assertAlmostEqual(rows[0]["share"], 0.45)
        self.assertEqual(sig, api.circuit_significance(
            r["ideal"]["counts"], r["noisy"]["counts"], "0.99", None, 2))

    def test_sin_parametros_el_informe_no_cambia(self):
        with patch.object(api, "circuit_simulate", side_effect=_fake(IDEAL, NOISY)):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25)
        self.assertEqual(r["significance"]["level"], "0.95")
        self.assertNotIn("largest_contributions", r["significance"])
        self.assertEqual(r["significance"], api.circuit_significance(
            r["ideal"]["counts"], r["noisy"]["counts"]))

    def test_entrada_invalida_se_rechaza_antes_de_simular(self):
        with patch.object(api, "circuit_simulate") as sim:
            for kw in ({"significance_level": "0.5"}, {"significance_level": 0.95},
                       {"significance_top": 0}, {"significance_top": 257},
                       {"significance_top": True}, {"significance_top": "2"}):
                with self.subTest(kw=kw), self.assertRaises(ValueError):
                    api.circuit_compare_noise(api.circuit_example(), 0.25, **kw)
            sim.assert_not_called()

    def test_parametros_en_la_firma(self):
        params = inspect.signature(api.circuit_compare_noise).parameters
        self.assertIn("significance_level", params)
        self.assertIn("significance_top", params)


if __name__ == "__main__":
    unittest.main()
