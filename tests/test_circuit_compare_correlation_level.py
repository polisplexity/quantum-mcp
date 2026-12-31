"""circuit_compare_correlation con level: intervalo del delta de <ZZ> y veredicto."""
import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

A = {"00": 75, "01": 25}   # <ZZ> 0.5, error sqrt(0.75/100)
B = {"00": 25, "01": 75}   # <ZZ> -0.5
C = {"00": 60, "01": 40}   # 0.2
D = {"00": 55, "01": 45}   # 0.1


class CompareCorrelationLevelTests(unittest.TestCase):
    def test_oraculo_negativos_y_regresion(self):
        out = api.circuit_compare_correlation(A, B, 0, 1, "0.95")
        half = 1.959963984540054 * (2 * 0.0075) ** 0.5   # oraculo a mano
        self.assertAlmostEqual(out["delta_expectation_product"], -1.0)
        self.assertAlmostEqual(out["delta_interval"]["low"], -1.0 - half)
        self.assertAlmostEqual(out["delta_interval"]["high"], -1.0 + half)
        self.assertEqual(out["verdict"], "differs")
        self.assertEqual(api.circuit_compare_correlation(C, D, 0, 1, "0.95")["verdict"],
                         "inconclusive")
        same = api.circuit_compare_correlation(A, {"00": 750, "01": 250}, 0, 1, "0.99")
        self.assertEqual(same["verdict"], "inconclusive")
        plain = api.circuit_compare_correlation(A, B, 0, 1)
        self.assertNotIn("verdict", plain)
        self.assertEqual({k: v for k, v in out.items()
                          if k not in ("delta_interval", "verdict")}, plain)
        for bad in ("0.5", 0.95, "", 1):
            with self.subTest(level=bad), self.assertRaises(ValueError):
                api.circuit_compare_correlation(A, B, 0, 1, bad)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CompareCorrelationLevelMcpTests(unittest.TestCase):
    def test_por_mcp_uso_veredicto_correlacion(self):
        args = {"first": A, "second": B, "qubit_a": 0, "qubit_b": 1, "level": "0.95"}
        _, err, text = asyncio.run(_call("circuit_compare_correlation", args))
        self.assertFalse(err, text)
        data = json.loads(text)
        self.assertEqual(data["verdict"], "differs")
        self.assertLess(data["delta_interval"]["high"], 0)
        _, err, _ = asyncio.run(_call("circuit_compare_correlation", {**args, "level": "0.5"}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
