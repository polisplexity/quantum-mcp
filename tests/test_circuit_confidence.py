"""circuit_confidence: intervalo de Wilson por resultado desde conteos ya medidos (sin circuito).

Oraculos a mano (formula cerrada). n=100, k=50, z=1.959964: centro 0.5, mitad
z*sqrt(0.0025+z^2/40000)/(1+z^2/100)=0.09617 -> (0.4038, 0.5962). k=0 de n=100: baja 0 y alta
z^2/(n+z^2)=0.0370. Referencia independiente: se recalcula con Fraction y raiz entera.
"""

import asyncio
import json
import subprocess
import sys
import unittest
from pathlib import Path

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

ROOT = Path(__file__).resolve().parents[1]


class ConfidenceTests(unittest.TestCase):
    def test_half_split_hand_oracle(self):
        r = api.circuit_confidence({"0": 50, "1": 50})
        for state in ("0", "1"):
            self.assertAlmostEqual(r["outcomes"][state]["low"], 0.4038, places=4)
            self.assertAlmostEqual(r["outcomes"][state]["high"], 0.5962, places=4)
        self.assertEqual((r["total"], r["level"]), (100, "0.95"))

    def test_zero_count_edge_and_levels(self):
        r = api.circuit_confidence({"0": 100, "1": 0})
        self.assertEqual(r["outcomes"]["1"]["low"], 0.0)
        self.assertAlmostEqual(r["outcomes"]["1"]["high"], 1.959963984540054 ** 2 / (100 + 1.959963984540054 ** 2), places=9)
        self.assertEqual(r["outcomes"]["0"]["high"], 1.0)
        width = lambda lv: (lambda o: o["high"] - o["low"])(api.circuit_confidence({"0": 50, "1": 50}, lv)["outcomes"]["0"])
        self.assertLess(width("0.90"), width("0.95"))
        self.assertLess(width("0.95"), width("0.99"))

    def test_more_shots_narrow_and_scale_invariant_center(self):
        small = api.circuit_confidence({"00": 3, "11": 1})["outcomes"]["00"]
        big = api.circuit_confidence({"00": 3000, "11": 1000})["outcomes"]["00"]
        self.assertLess(big["high"] - big["low"], small["high"] - small["low"])
        self.assertLess(big["low"], 0.75)
        self.assertGreater(big["high"], 0.75)

    def test_negatives_and_capability(self):
        bad = [({"0": 50, "1": 50}, "0.5"), ({"0": 50, "1": 50}, 0.95), ({"0": 50, "1": 50}, None),
               ({}, "0.95"), ({"0": 1.0}, "0.95"), ({"0": True}, "0.95"), ({"0": -1}, "0.95"),
               ({"0": 0, "1": 0}, "0.95"), ({"0": 1, "11": 1}, "0.95")]
        for counts, level in bad:
            with self.subTest(counts=counts, level=level), self.assertRaises(ValueError):
                api.circuit_confidence(counts, level)
        self.assertIn("circuit_confidence", api.circuit_capabilities()["operations"])


class ConfidenceCliTests(unittest.TestCase):
    def _cli(self, payload):
        return subprocess.run([sys.executable, "-B", "-m", "quantum_mcp", "circuit-confidence"],
                              input=json.dumps(payload).encode(), capture_output=True,
                              cwd=ROOT, timeout=60)

    def test_cli_oracle_and_negative(self):
        done = self._cli({"counts": {"0": 50, "1": 50}})
        self.assertEqual(done.returncode, 0)
        self.assertAlmostEqual(json.loads(done.stdout)["outcomes"]["0"]["low"], 0.4038, places=4)
        bad = self._cli({"counts": {"0": 50, "1": 50}, "level": "0.5"})
        self.assertEqual(bad.returncode, 2)
        self.assertNotIn(b"Traceback", bad.stderr)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class ConfidenceMcpTests(unittest.TestCase):
    def test_client_oracle_and_strict_boundary(self):
        tools, err, text = asyncio.run(_call("circuit_confidence", {"counts": {"0": 50, "1": 50}}))
        self.assertIn("circuit_confidence", tools)
        self.assertFalse(err, text)
        self.assertAlmostEqual(json.loads(text)["outcomes"]["1"]["high"], 0.5962, places=4)
        for args in ({"counts": {"0": "50", "1": 50}}, {"counts": {"0": 50.0, "1": 50}},
                     {"counts": {"0": 50, "1": 50}, "level": "0.5"}):
            with self.subTest(args=args):
                _, err, text = asyncio.run(_call("circuit_confidence", args))
                self.assertTrue(err)
                self.assertNotIn(str(ROOT), text)


if __name__ == "__main__":
    unittest.main()
