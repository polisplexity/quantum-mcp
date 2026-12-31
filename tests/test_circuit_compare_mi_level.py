"""circuit_compare_mutual_information con level: intervalo del delta y veredicto."""
import asyncio
import json
import unittest
from math import log, log2, sqrt

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

A = {"00": 40, "01": 10, "10": 10, "11": 40}   # I = 0.2781 bits, 100 disparos
B = {"00": 50, "11": 50}                      # I = 1 bit
FLAT = {"00": 25, "01": 25, "10": 25, "11": 25}
NEAR = {"00": 26, "01": 24, "10": 24, "11": 26}


class CompareMutualInformationLevelTests(unittest.TestCase):
    def test_oraculo_negativos_y_regresion(self):
        out = api.circuit_compare_mutual_information(A, B, 0, 1, "0.95")
        # oraculo a mano: t = log2(p / 0.25); var1 = (0.8 t1^2 + 0.2 t2^2 - I^2) / n
        t1, t2 = log2(1.6), log2(0.4)
        i1 = 0.8 * t1 + 0.2 * t2
        se1 = sqrt((0.8 * t1 ** 2 + 0.2 * t2 ** 2 - i1 ** 2) / 100)
        se2 = 1 / (sqrt(2) * 100 * log(2))   # suelo: la segunda muestra tiene varianza 0
        half = 1.959963984540054 * sqrt(se1 ** 2 + se2 ** 2)
        self.assertAlmostEqual(out["delta_mutual_information_bits"], 1 - i1)
        self.assertAlmostEqual(out["delta_interval"]["low"], 1 - i1 - half)
        self.assertAlmostEqual(out["delta_interval"]["high"], 1 - i1 + half)
        self.assertEqual(out["verdict"], "differs")
        same = api.circuit_compare_mutual_information(A, {k: v * 10 for k, v in A.items()},
                                                      0, 1, "0.99")
        self.assertEqual(same["verdict"], "inconclusive")
        near = api.circuit_compare_mutual_information(FLAT, NEAR, 0, 1, "0.95")
        self.assertEqual(near["verdict"], "inconclusive")
        plain = api.circuit_compare_mutual_information(A, B, 0, 1)
        self.assertNotIn("verdict", plain)
        self.assertEqual({k: v for k, v in out.items()
                          if k not in ("delta_interval", "verdict")}, plain)
        for bad in ("0.5", 0.95, "", 1):
            with self.subTest(level=bad), self.assertRaises(ValueError):
                api.circuit_compare_mutual_information(A, B, 0, 1, bad)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CompareMutualInformationLevelMcpTests(unittest.TestCase):
    def test_por_mcp_uso_veredicto_informacion_mutua(self):
        args = {"first": A, "second": B, "qubit_a": 0, "qubit_b": 1, "level": "0.95"}
        _, err, text = asyncio.run(_call("circuit_compare_mutual_information", args))
        self.assertFalse(err, text)
        data = json.loads(text)
        self.assertEqual(data["verdict"], "differs")
        self.assertGreater(data["delta_interval"]["low"], 0)
        _, err, _ = asyncio.run(_call("circuit_compare_mutual_information",
                                      {**args, "level": "0.5"}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
