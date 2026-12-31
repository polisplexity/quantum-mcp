"""circuit_significance: contraste chi-cuadrado de homogeneidad entre dos histogramas medidos.

Oraculos independientes de la implementacion de la cola: con 1 grado de libertad
p = erfc(sqrt(x/2)); con 2, p = exp(-x/2); con 4, p = exp(-x/2)(1 + x/2). Caso principal:
00:50,11:50 frente a 00:150,11:50 da x = 18.75 (esperados 66.7/33.3 y 133.3/66.7).
"""

import asyncio
import json
import math
import subprocess
import sys
import unittest
from pathlib import Path

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

ROOT = Path(__file__).resolve().parents[1]


class SignificanceTests(unittest.TestCase):
    def test_df1_hand_oracle_significant(self):
        r = api.circuit_significance({"00": 50, "11": 50}, {"00": 150, "11": 50})
        self.assertAlmostEqual(r["statistic"], 18.75, places=9)
        self.assertEqual(r["degrees_of_freedom"], 1)
        self.assertAlmostEqual(r["p_value"], math.erfc(math.sqrt(18.75 / 2)), places=12)
        self.assertTrue(r["significant"])
        self.assertTrue(r["approximation_reliable"])

    def test_same_proportions_not_significant(self):
        r = api.circuit_significance({"00": 50, "11": 50}, {"00": 150, "11": 150})
        self.assertAlmostEqual(r["statistic"], 0.0, places=12)
        self.assertAlmostEqual(r["p_value"], 1.0, places=12)
        self.assertFalse(r["significant"])

    def test_df2_and_df4_closed_forms(self):
        r = api.circuit_significance({"00": 30, "01": 40, "10": 30}, {"00": 50, "01": 20, "10": 30})
        self.assertEqual(r["degrees_of_freedom"], 2)
        self.assertAlmostEqual(r["p_value"], math.exp(-r["statistic"] / 2), places=12)
        a = {"000": 20, "001": 30, "010": 10, "011": 40, "100": 25}
        b = {"000": 30, "001": 20, "010": 25, "011": 20, "100": 30}
        r = api.circuit_significance(a, b)
        x = r["statistic"]
        self.assertEqual(r["degrees_of_freedom"], 4)
        self.assertAlmostEqual(r["p_value"], math.exp(-x / 2) * (1 + x / 2), places=12)

    def test_large_df_stays_a_probability_and_levels_change_verdict(self):
        a = {format(i, "05b"): 40 + i for i in range(32)}
        b = {format(i, "05b"): 40 + (i * 7) % 11 for i in range(32)}
        r = api.circuit_significance(a, b)
        self.assertEqual(r["degrees_of_freedom"], 31)
        self.assertTrue(0.0 <= r["p_value"] <= 1.0)
        # mismo p con distinto nivel: solo cambia alpha
        near = api.circuit_significance({"0": 50, "1": 50}, {"0": 62, "1": 38}, "0.90")
        loose = api.circuit_significance({"0": 50, "1": 50}, {"0": 62, "1": 38}, "0.99")
        self.assertEqual(near["p_value"], loose["p_value"])
        self.assertTrue(near["significant"])
        self.assertFalse(loose["significant"])

    def test_ignores_empty_states_and_flags_small_samples(self):
        r = api.circuit_significance({"00": 3, "11": 1, "01": 0}, {"00": 1, "11": 3, "10": 0})
        self.assertEqual(r["degrees_of_freedom"], 1)
        self.assertFalse(r["approximation_reliable"])
        single = api.circuit_significance({"0": 5}, {"0": 9})
        self.assertEqual((single["degrees_of_freedom"], single["p_value"], single["significant"]),
                         (0, 1.0, False))

    def test_negatives_and_capability(self):
        ok = {"0": 5, "1": 5}
        bad = [(ok, {"0": 5, "1": 5}, "0.5"), (ok, ok, 0.95), (ok, {}, "0.95"),
               (ok, {"0": 1.0}, "0.95"), (ok, {"0": True}, "0.95"), (ok, {"0": -1}, "0.95"),
               (ok, {"00": 1}, "0.95"), ({"0": 0, "1": 0}, ok, "0.95")]
        for first, second, level in bad:
            with self.subTest(second=second, level=level), self.assertRaises(ValueError):
                api.circuit_significance(first, second, level)
        self.assertIn("circuit_significance", api.circuit_capabilities()["operations"])


class SignificanceCliTests(unittest.TestCase):
    def _cli(self, payload):
        return subprocess.run([sys.executable, "-B", "-m", "quantum_mcp", "circuit-significance"],
                              input=json.dumps(payload).encode(), capture_output=True,
                              cwd=ROOT, timeout=60)

    def test_cli_oracle_and_negative(self):
        done = self._cli({"first": {"00": 50, "11": 50}, "second": {"00": 150, "11": 50}})
        self.assertEqual(done.returncode, 0)
        self.assertTrue(json.loads(done.stdout)["significant"])
        bad = self._cli({"first": {"00": 50, "11": 50}, "second": {"00": "150", "11": 50}})
        self.assertEqual(bad.returncode, 2)
        self.assertNotIn(b"Traceback", bad.stderr)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class SignificanceMcpTests(unittest.TestCase):
    def test_client_oracle_and_strict_boundary(self):
        tools, err, text = asyncio.run(_call(
            "circuit_significance", {"first": {"00": 50, "11": 50}, "second": {"00": 150, "11": 50}}))
        self.assertIn("circuit_significance", tools)
        self.assertFalse(err, text)
        self.assertAlmostEqual(json.loads(text)["statistic"], 18.75, places=9)
        for args in ({"first": {"00": "50", "11": 50}, "second": {"00": 1, "11": 1}},
                     {"first": {"00": 50.0, "11": 50}, "second": {"00": 1, "11": 1}},
                     {"first": {"00": 5}, "second": {"0": 1}}):
            with self.subTest(args=args):
                _, err, text = asyncio.run(_call("circuit_significance", args))
                self.assertTrue(err)
                self.assertNotIn(str(ROOT), text)


if __name__ == "__main__":
    unittest.main()
