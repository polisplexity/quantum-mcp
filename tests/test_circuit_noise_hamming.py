"""Peso de Hamming ideal frente a ruidoso en circuit_compare_noise, simulación local."""

import unittest
from unittest.mock import patch

from quantum_mcp import circuit_api as api


def _fake(ideal, noisy):
    return lambda req: {"counts": ideal if req["readout_error"] == 0 else noisy}


class NoiseHammingTests(unittest.TestCase):
    def test_uso_peso_hamming_ruido(self):
        # a mano: ideal pesos 0:.5, 1:0, 2:.5 (media 1); ruidoso .4/.2/.4 (media 1)
        # TVD = (0.1 + 0.2 + 0.1) / 2 = 0.2; el peso medio no cambia
        fake = _fake({"00": 50, "11": 50}, {"00": 40, "01": 10, "10": 10, "11": 40})
        with patch.object(api, "circuit_simulate", side_effect=fake):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25)
        h = r["hamming_weight"]
        self.assertAlmostEqual(h["total_variation_distance"], 0.2, places=12)
        self.assertEqual(h["delta_mean_weight"], 0.0)
        self.assertEqual([round(w["delta_probability"], 12) for w in h["weights"]],
                         [-0.1, 0.2, -0.1])
        self.assertEqual(h, api.circuit_compare_hamming_weight(
            r["ideal"]["counts"], r["noisy"]["counts"]))

    def test_mean_weight_shift_is_reported(self):
        fake = _fake({"00": 100}, {"00": 80, "01": 20})
        with patch.object(api, "circuit_simulate", side_effect=fake):
            h = api.circuit_compare_noise(api.circuit_example(), 0.25)["hamming_weight"]
        self.assertAlmostEqual(h["delta_mean_weight"], 0.2, places=12)
        self.assertAlmostEqual(h["total_variation_distance"], 0.2, places=12)

    def test_identical_samples_give_zero_distance(self):
        same = {"00": 50, "11": 50}
        with patch.object(api, "circuit_simulate", side_effect=_fake(same, same)):
            h = api.circuit_compare_noise(api.circuit_example(), 0.25)["hamming_weight"]
        self.assertEqual((h["total_variation_distance"], h["delta_mean_weight"]), (0.0, 0.0))

    def test_invalid_readout_error_still_rejected(self):
        with self.assertRaises(ValueError):
            api.circuit_compare_noise(api.circuit_example(), 0)


if __name__ == "__main__":
    unittest.main()
