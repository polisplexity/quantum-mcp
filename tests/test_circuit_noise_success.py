"""Tasa de éxito ideal frente a ruidosa en circuit_compare_noise, simulación local."""

import unittest
from unittest.mock import patch

from quantum_mcp import circuit_api as api

IDEAL = {"00": 50, "11": 50}
NOISY = {"00": 40, "01": 10, "10": 10, "11": 40}


def _fake(ideal, noisy):
    return lambda req: {"counts": ideal if req["readout_error"] == 0 else noisy}


class NoiseSuccessTests(unittest.TestCase):
    def test_ideal_vs_ruido_uso_exito_ruido(self):
        # a mano: ideal 100/100 sobre {00,11}; ruidoso 80/100; delta -0.2
        with patch.object(api, "circuit_simulate", side_effect=_fake(IDEAL, NOISY)):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25,
                                          expected=["00", "11"], expected_level="0.95")
        s = r["success_rate"]
        self.assertEqual((s["first_success_probability"], s["second_success_probability"]),
                         (1.0, 0.8))
        self.assertAlmostEqual(s["delta_success_probability"], -0.2, places=12)
        self.assertEqual(s["verdict"], "first_higher")
        self.assertEqual(s, api.circuit_compare_success_rate(
            r["ideal"]["counts"], r["noisy"]["counts"], ["00", "11"], "0.95"))

    def test_without_expected_report_is_unchanged(self):
        with patch.object(api, "circuit_simulate", side_effect=_fake(IDEAL, NOISY)):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25)
        self.assertNotIn("success_rate", r)

    def test_invalid_expected_rejected_before_simulating(self):
        with patch.object(api, "circuit_simulate") as sim:
            for kw in ({"expected": ["000"]}, {"expected": []}, {"expected": ["00", "00"]},
                       {"expected": "00"}, {"expected_level": "0.95"},
                       {"expected": ["00"], "expected_level": "0.5"}):
                with self.subTest(kw=kw), self.assertRaises(ValueError):
                    api.circuit_compare_noise(api.circuit_example(), 0.25, **kw)
            sim.assert_not_called()


if __name__ == "__main__":
    unittest.main()
