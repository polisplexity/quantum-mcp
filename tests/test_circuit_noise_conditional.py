"""Condicional de qubits ideal frente a ruidosa en circuit_compare_noise, simulación local."""

import unittest
from unittest.mock import patch

from quantum_mcp import circuit_api as api

IDEAL = {"00": 50, "11": 50}
NOISY = {"00": 40, "01": 10, "10": 10, "11": 40}


def _fake(ideal, noisy):
    return lambda req: {"counts": ideal if req["readout_error"] == 0 else noisy}


class NoiseConditionalTests(unittest.TestCase):
    def test_condicional_ideal_vs_ruido_uso_condicional_ruido(self):
        # a mano, dado qubit 0 = 1: ideal solo 11 (50) -> qubit 1 vale 1 con prob 1;
        # ruidoso 01 (10) y 11 (40), quedan 50 -> qubit 1: "0" .2, "1" .8.
        # deltas "0" +.2, "1" -.2; distancia de variacion total .2.
        with patch.object(api, "circuit_simulate", side_effect=_fake(IDEAL, NOISY)):
            r = api.circuit_compare_noise(
                api.circuit_example(), 0.25, conditional_given_qubit=0,
                conditional_given_value=1, conditional_qubits=[1], conditional_level="0.95")
            sin_nivel = api.circuit_compare_noise(
                api.circuit_example(), 0.25, conditional_given_qubit=0,
                conditional_given_value=1, conditional_qubits=[1])
        c = r["conditional"]
        self.assertEqual((c["first_remaining"], c["second_remaining"]), (50, 50))
        delta = {x["state"]: x["delta"] for x in c["changes"]}
        self.assertEqual(sorted(delta), ["0", "1"])
        self.assertAlmostEqual(delta["0"], 0.2, places=12)
        self.assertAlmostEqual(delta["1"], -0.2, places=12)
        self.assertAlmostEqual(c["total_variation_distance"], 0.2, places=12)
        self.assertTrue(all("verdict" in x for x in c["changes"]))
        self.assertEqual(c, api.circuit_compare_conditional(
            r["ideal"]["counts"], r["noisy"]["counts"], 0, 1, [1], "0.95"))
        self.assertNotIn("verdict", sin_nivel["conditional"]["changes"][0])

    def test_sin_parametro_el_informe_no_cambia(self):
        with patch.object(api, "circuit_simulate", side_effect=_fake(IDEAL, NOISY)):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25)
        self.assertNotIn("conditional", r)

    def test_evento_vacio_se_rechaza(self):
        # el ideal nunca lee qubit 0 = 1 -> condicional indefinido
        with patch.object(api, "circuit_simulate", side_effect=_fake({"00": 100}, NOISY)):
            with self.assertRaises(ValueError):
                api.circuit_compare_noise(
                    api.circuit_example(), 0.25, conditional_given_qubit=0,
                    conditional_given_value=1, conditional_qubits=[1])

    def test_entrada_invalida_se_rechaza_antes_de_simular(self):
        base = {"conditional_given_qubit": 0, "conditional_given_value": 1,
                "conditional_qubits": [1]}
        with patch.object(api, "circuit_simulate") as sim:
            for kw in ({"conditional_given_qubit": 0},
                       {"conditional_qubits": [1]},
                       {"conditional_level": "0.95"},
                       {**base, "conditional_given_value": 2},
                       {**base, "conditional_given_value": True},
                       {**base, "conditional_given_qubit": 2},
                       {**base, "conditional_given_qubit": -1},
                       {**base, "conditional_qubits": [0]},
                       {**base, "conditional_qubits": []},
                       {**base, "conditional_qubits": [1, 1]},
                       {**base, "conditional_qubits": "1"},
                       {**base, "conditional_level": "0.5"}):
                with self.subTest(kw=kw), self.assertRaises(ValueError):
                    api.circuit_compare_noise(api.circuit_example(), 0.25, **kw)
            sim.assert_not_called()


if __name__ == "__main__":
    unittest.main()
