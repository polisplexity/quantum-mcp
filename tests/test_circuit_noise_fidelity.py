"""Fidelidad clásica ideal frente a ruidosa en circuit_compare_noise, simulación local."""

import unittest
from math import sqrt
from unittest.mock import patch

from quantum_mcp import circuit_api as api


def fake(req):
    return {"counts": {"00": 50, "11": 50} if req["readout_error"] == 0
            else {"00": 40, "01": 10, "10": 10, "11": 40}}


class NoiseFidelityTests(unittest.TestCase):
    def test_uso_comparar_fidelidad_ruido(self):
        # a mano: BC = 2*sqrt(.5*.4); fidelidad BC^2 = 0.8; Hellinger sqrt(1-BC)
        with patch.object(api, "circuit_simulate", side_effect=fake):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25)
        bc = 2 * sqrt(0.5 * 0.4)
        self.assertAlmostEqual(r["fidelity"]["fidelity"], 0.8, places=12)
        self.assertAlmostEqual(r["fidelity"]["hellinger_distance"], sqrt(1 - bc), places=12)
        self.assertEqual(r["fidelity"], api.circuit_fidelity(r["ideal"]["counts"],
                                                            r["noisy"]["counts"]))

    def test_identical_distributions_give_one(self):
        same = lambda req: {"counts": {"00": 50, "11": 50}}
        with patch.object(api, "circuit_simulate", side_effect=same):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25)
        self.assertEqual(r["fidelity"]["fidelity"], 1.0)
        self.assertEqual(r["fidelity"]["hellinger_distance"], 0.0)

    def test_invalid_readout_error_still_rejected_without_report(self):
        with self.assertRaises(ValueError):
            api.circuit_compare_noise(api.circuit_example(), 0)


if __name__ == "__main__":
    unittest.main()
