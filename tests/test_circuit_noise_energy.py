"""Energía Ising ideal frente a ruidosa en circuit_compare_noise (energy_terms), local."""

import unittest
from unittest.mock import patch

from quantum_mcp import circuit_api as api

ZZ = [{"qubits": [0, 1], "weight": 1}]


def fake(req):
    return {"counts": {"00": 50, "11": 50} if req["readout_error"] == 0
            else {"00": 40, "01": 10, "10": 10, "11": 40}}


class NoiseEnergyTests(unittest.TestCase):
    def test_hand_oracle(self):
        # ideal ZZ = +1; noisy (80 - 20)/100 = 0.6; difference -0.4
        with patch.object(api, "circuit_simulate", side_effect=fake):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25, energy_terms=ZZ)
        self.assertEqual(r["energy"]["ideal"]["mean_energy"], 1.0)
        self.assertAlmostEqual(r["energy"]["noisy"]["mean_energy"], 0.6, places=12)
        self.assertAlmostEqual(r["energy"]["difference"], -0.4, places=12)

    def test_without_terms_no_energy_key(self):
        with patch.object(api, "circuit_simulate", side_effect=fake):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25)
        self.assertNotIn("energy", r)

    def test_invalid_terms_never_simulate(self):
        with patch.object(api, "circuit_simulate") as run:
            for bad in ([], "x", [{"qubits": [5], "weight": 1}],
                        [{"qubits": [0], "weight": True}], [{"qubits": [0]}]):
                with self.subTest(terms=bad), self.assertRaises(ValueError):
                    api.circuit_compare_noise(api.circuit_example(), 0.25, energy_terms=bad)
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
