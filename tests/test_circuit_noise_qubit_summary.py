"""Resumen por qubit ideal frente a ruidosa en circuit_compare_noise."""

import unittest
from unittest.mock import patch

from quantum_mcp import circuit_api as api

IDEAL = {"00": 50, "11": 50}
NOISY = {"00": 40, "01": 10, "10": 10, "11": 40}


def _fake(ideal, noisy):
    return lambda req: {"counts": ideal if req["readout_error"] == 0 else noisy}


class NoiseQubitSummaryTests(unittest.TestCase):
    def test_resumen_por_qubit_uso_resumen_qubits_ruido(self):
        # a mano: ideal P(1)=0.5 en ambos qubits; ruidosa q0: (10+40)/100=0.5, q1 igual.
        # Con ruidosa 70/30 en q0: 00:60, 01:10, 10:20, 11:10 -> q0 ones=20 -> 0.2, q1 ones=30.
        skew = {"00": 60, "01": 10, "10": 20, "11": 10}
        with patch.object(api, "circuit_simulate", side_effect=_fake(IDEAL, skew)):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25, qubit_summary=True,
                                          qubit_summary_level="0.95")
        rows = r["qubit_summary"]["qubits"]
        self.assertEqual([row["qubit"] for row in rows], [0, 1])
        self.assertAlmostEqual(rows[0]["first_p_one"], 0.5)
        self.assertAlmostEqual(rows[0]["second_p_one"], 0.2)
        self.assertAlmostEqual(rows[0]["delta_p_one"], -0.3)
        self.assertAlmostEqual(rows[1]["second_p_one"], 0.3)
        self.assertEqual(r["qubit_summary"], api.circuit_compare_qubit_summary(
            r["ideal"]["counts"], r["noisy"]["counts"], "0.95"))
        self.assertIn("verdict", rows[0])

    def test_sin_parametro_el_informe_no_cambia(self):
        with patch.object(api, "circuit_simulate", side_effect=_fake(IDEAL, NOISY)):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25)
            s = api.circuit_compare_noise(api.circuit_example(), 0.25, qubit_summary=False)
        self.assertNotIn("qubit_summary", r)
        self.assertNotIn("qubit_summary", s)

    def test_entrada_invalida_se_rechaza_antes_de_simular(self):
        with patch.object(api, "circuit_simulate") as sim:
            for kw in ({"qubit_summary_level": "0.95"},
                       {"qubit_summary": 1},
                       {"qubit_summary": "true"},
                       {"qubit_summary": True, "qubit_summary_level": "0.5"},
                       {"qubit_summary": True, "qubit_summary_level": 0.95}):
                with self.subTest(kw=kw), self.assertRaises(ValueError):
                    api.circuit_compare_noise(api.circuit_example(), 0.25, **kw)
            sim.assert_not_called()


if __name__ == "__main__":
    unittest.main()
