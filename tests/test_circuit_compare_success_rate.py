"""Comparison of success rates of two measured histograms (no circuit run)."""

import asyncio
import json
import unittest
from pathlib import Path

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

ROOT = Path(__file__).resolve().parents[1]
EXP = ["00", "11"]
A = {"00": 40, "11": 40, "01": 20}
B = {"00": 90, "11": 90, "01": 20}
C = {"00": 400, "11": 400, "01": 200}
D = {"00": 900, "11": 900, "01": 200}


class CompareSuccessRateTests(unittest.TestCase):
    def test_oracle_by_hand(self):
        r = api.circuit_compare_success_rate(A, B, EXP)
        self.assertEqual((r["first_success_probability"], r["second_success_probability"]),
                         (0.8, 0.9))
        self.assertAlmostEqual(r["delta_success_probability"], 0.1)
        self.assertEqual((r["first_total"], r["second_total"]), (100, 200))
        self.assertNotIn("verdict", r)

    def test_verdict_overlap_and_disjoint(self):
        near = api.circuit_compare_success_rate(A, B, EXP, "0.95")
        self.assertEqual(near["verdict"], "inconclusive")
        far = api.circuit_compare_success_rate(C, D, EXP, "0.95")
        self.assertEqual(far["verdict"], "second_higher")
        back = api.circuit_compare_success_rate(D, C, EXP, "0.95")
        self.assertEqual(back["verdict"], "first_higher")
        same = api.circuit_compare_success_rate(A, {"00": 80, "11": 80, "01": 40}, EXP)
        self.assertEqual(same["delta_success_probability"], 0.0)

    def test_negatives_and_capabilities(self):
        for first, second, exp, level in (
                (A, {"000": 1}, EXP, None), ({}, B, EXP, None), (A, {"00": -1}, EXP, None),
                (A, {"00": True}, EXP, None), (A, B, ["000"], None), (A, B, [], None),
                (A, B, ["00", "00"], None), (A, B, EXP, "0.5")):
            with self.subTest(second=second, exp=exp, level=level), \
                    self.assertRaises(ValueError):
                api.circuit_compare_success_rate(first, second, exp, level)
        self.assertIn("circuit_compare_success_rate", api.circuit_capabilities()["operations"])


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CompareSuccessRateMcpTests(unittest.TestCase):
    def test_por_mcp_uso_comparar_exito_lecturas(self):
        tools, err, text = asyncio.run(_call(
            "circuit_compare_success_rate",
            {"first": C, "second": D, "expected": EXP, "level": "0.95"}))
        self.assertIn("circuit_compare_success_rate", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["verdict"], "second_higher")
        self.assertAlmostEqual(out["delta_success_probability"], 0.1)
        for bad in ({"first": C, "second": {"00": "5"}, "expected": EXP},
                    {"first": C, "second": {"00": 5.0}, "expected": EXP},
                    {"first": C, "second": {"000": 1}, "expected": EXP}):
            with self.subTest(args=bad):
                _, err, text = asyncio.run(_call("circuit_compare_success_rate", bad))
                self.assertTrue(err)
                self.assertNotIn(str(ROOT), text)


class CompareSuccessRateCliTests(unittest.TestCase):
    def _cli(self, payload):
        import subprocess
        import sys
        return subprocess.run([sys.executable, "-B", "-m", "quantum_mcp",
                               "circuit-compare-success-rate"],
                              input=json.dumps(payload).encode(), capture_output=True,
                              cwd=ROOT, timeout=60)

    def test_cli_oracle_and_negative(self):
        done = self._cli({"first": A, "second": B, "expected": EXP})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertAlmostEqual(json.loads(done.stdout)["delta_success_probability"], 0.1)
        for bad in ({"first": A, "second": B}, {"first": A, "second": {"0": 5}, "expected": EXP},
                    {"first": A, "second": B, "expected": EXP, "extra": 1}):
            r = self._cli(bad)
            self.assertEqual(r.returncode, 2, bad)
            self.assertNotIn(b"Traceback", r.stderr)


if __name__ == "__main__":
    unittest.main()
