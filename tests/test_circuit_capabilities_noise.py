"""circuit_capabilities declara el ruido de lectura asimetrico que el simulador ya acepta."""

import unittest

from quantum_mcp import circuit_api, circuits


class CapabilitiesNoiseTests(unittest.TestCase):
    def test_uso_capacidades_ruido_asimetrico(self):
        caps = circuit_api.circuit_capabilities()
        self.assertEqual(caps["limits"]["readout_error_one"], [0.0, 0.5])
        self.assertIn("asymmetric", caps["noise"])
        self.assertNotIn("symmetric bit flips at readout", caps["noise"].replace("(asymmetric)", ""))
        # lo declarado es real: la validacion acepta readout_error_one en los limites anunciados
        lo, hi = caps["limits"]["readout_error_one"]
        base = {"schema_version": 1, "qubits": 1, "gates": [], "shots": 10, "seed": 1,
                "readout_error": 0.1}
        self.assertEqual(circuits.prepare({**base, "readout_error_one": lo})["readout_error_one"], lo)
        self.assertEqual(circuits.prepare({**base, "readout_error_one": hi})["readout_error_one"], hi)

    def test_declared_upper_limit_is_inclusive_and_beyond_is_rejected(self):
        base = {"schema_version": 1, "qubits": 1, "gates": [], "shots": 10, "seed": 1,
                "readout_error": 0.1}
        with self.assertRaises(ValueError):
            circuits.prepare({**base, "readout_error_one": 0.51})

    def test_symmetric_limits_unchanged(self):
        caps = circuit_api.circuit_capabilities()
        self.assertEqual(caps["limits"]["readout_error"], [0.0, 0.5])
        self.assertIn("circuit_readout_calibrate_correct", caps["operations"])


if __name__ == "__main__":
    unittest.main()
