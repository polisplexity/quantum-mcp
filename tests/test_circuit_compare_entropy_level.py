"""circuit_compare_entropy con level: intervalo del delta y veredicto."""
import asyncio
import json
import unittest
from math import log, sqrt

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

FLAT = {"00": 25, "01": 25, "10": 25, "11": 25}   # H = 2 bits, 100 disparos
BELL = {"00": 50, "11": 50}                       # H = 1 bit
NEAR = {"00": 26, "01": 24, "10": 24, "11": 26}


class CompareEntropyLevelTests(unittest.TestCase):
    def test_oraculo_negativos_y_regresion(self):
        out = api.circuit_compare_entropy(FLAT, BELL, None, "0.95")
        # oraculo a mano: ambas muestras tienen varianza 0, manda el suelo sqrt(k-1)/(sqrt2 n ln2)
        se1 = sqrt(3) / (sqrt(2) * 100 * log(2))
        se2 = 1 / (sqrt(2) * 100 * log(2))
        half = 1.959963984540054 * sqrt(se1 ** 2 + se2 ** 2)
        self.assertAlmostEqual(out["delta_entropy_bits"], -1.0)
        self.assertAlmostEqual(out["delta_interval"]["low"], -1.0 - half)
        self.assertAlmostEqual(out["delta_interval"]["high"], -1.0 + half)
        self.assertEqual(out["verdict"], "differs")
        # varianza no nula: 90/10 frente a 80/20, un qubit, oraculo con p log2 p
        a, b = {"0": 90, "1": 10}, {"0": 80, "1": 20}
        r = api.circuit_compare_entropy(a, b, [0], "0.90")
        def se(p, n=100):
            h = -(p * log(p, 2) + (1 - p) * log(1 - p, 2))
            m = p * log(p, 2) ** 2 + (1 - p) * log(1 - p, 2) ** 2
            return sqrt((m - h * h) / n)
        half2 = 1.6448536269514722 * sqrt(se(.9) ** 2 + se(.8) ** 2)
        self.assertAlmostEqual(r["delta_interval"]["high"] - r["delta_interval"]["low"],
                               2 * half2)
        same = api.circuit_compare_entropy(BELL, {k: v * 10 for k, v in BELL.items()},
                                           None, "0.99")
        self.assertEqual(same["verdict"], "inconclusive")
        near = api.circuit_compare_entropy(FLAT, NEAR, None, "0.95")
        self.assertEqual(near["verdict"], "inconclusive")
        plain = api.circuit_compare_entropy(FLAT, BELL)
        self.assertNotIn("verdict", plain)
        self.assertEqual({k: v for k, v in out.items()
                          if k not in ("delta_interval", "verdict")}, plain)
        for bad in ("0.5", 0.95, "", 1):
            with self.subTest(level=bad), self.assertRaises(ValueError):
                api.circuit_compare_entropy(FLAT, BELL, None, bad)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CompareEntropyLevelMcpTests(unittest.TestCase):
    def test_por_mcp_uso_veredicto_entropia(self):
        args = {"first": FLAT, "second": BELL, "level": "0.95"}
        _, err, text = asyncio.run(_call("circuit_compare_entropy", args))
        self.assertFalse(err, text)
        data = json.loads(text)
        self.assertEqual(data["verdict"], "differs")
        self.assertLess(data["delta_interval"]["high"], 0)
        _, err, _ = asyncio.run(_call("circuit_compare_entropy", {**args, "level": "0.5"}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
