"""Share of a measured histogram on the expected states (no circuit run)."""

import asyncio
import json
import subprocess
import sys
import unittest
from pathlib import Path

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

ROOT = Path(__file__).resolve().parents[1]
COUNTS = {"00": 450, "11": 430, "01": 70, "10": 50}
EXPECTED = ["00", "11"]


class SuccessRateTests(unittest.TestCase):
    def test_hand_oracle(self):
        r = api.circuit_success_rate(COUNTS, EXPECTED)
        self.assertEqual((r["expected_shots"], r["unexpected_shots"], r["total"]), (880, 120, 1000))
        self.assertEqual((r["success_probability"], r["unexpected_probability"]), (0.88, 0.12))
        self.assertEqual(r["per_expected"], {"00": 450, "11": 430})
        self.assertEqual(r["top_unexpected"], {"state": "01", "count": 70})
        self.assertIn("circuit_success_rate", api.circuit_capabilities()["operations"])

    def test_perfect_absent_and_tie(self):
        r = api.circuit_success_rate({"00": 5, "11": 5}, ["11", "00"])
        self.assertEqual((r["success_probability"], r["top_unexpected"]), (1.0, None))
        r = api.circuit_success_rate({"00": 4, "01": 3, "10": 3}, ["11"])
        self.assertEqual((r["success_probability"], r["per_expected"]), (0.0, {"11": 0}))
        self.assertEqual(r["top_unexpected"], {"state": "00", "count": 4})
        r = api.circuit_success_rate({"00": 4, "01": 3, "10": 3}, ["00"])
        self.assertEqual(r["top_unexpected"], {"state": "01", "count": 3})  # tie: smallest

    def test_negatives(self):
        ok = {"00": 1}
        for counts, exp in [(ok, []), (ok, "00"), (ok, None), (ok, ["0"]), (ok, ["000"]),
                            (ok, ["0a"]), (ok, [1]), (ok, ["00", "00"]), (ok, ["00"] * 257),
                            ({}, ["00"]), ({"00": "3"}, ["00"]), ({"00": 1.0}, ["00"]),
                            ({"00": -1}, ["00"]), ({"0": 1, "00": 1}, ["00"])]:
            with self.subTest(counts=counts, exp=exp), self.assertRaises(ValueError):
                api.circuit_success_rate(counts, exp)


class SuccessRateCliTests(unittest.TestCase):
    def _run(self, payload):
        return subprocess.run([sys.executable, "-B", "-m", "quantum_mcp", "circuit-success-rate"],
                              input=payload, capture_output=True, text=True, cwd=ROOT, timeout=60)

    def test_cli_uso_success_rate(self):
        p = self._run(json.dumps({"counts": COUNTS, "expected": EXPECTED}))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["success_probability"], 0.88)

    def test_cli_interval_and_regression(self):
        p = self._run(json.dumps({"counts": COUNTS, "expected": EXPECTED, "level": "0.99"}))
        self.assertEqual(p.returncode, 0, p.stderr)
        out = json.loads(p.stdout)
        self.assertLess(out["success_interval"]["low"], 0.88)
        self.assertGreater(out["success_interval"]["high"], 0.88)
        self.assertNotIn("success_interval", json.loads(
            self._run(json.dumps({"counts": COUNTS, "expected": EXPECTED})).stdout))
        self.assertNotEqual(self._run(json.dumps(
            {"counts": COUNTS, "expected": EXPECTED, "level": "0.5"})).returncode, 0)

    def test_cli_negative(self):
        p = self._run(json.dumps({"counts": COUNTS, "expected": ["0"]}))
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn("Traceback", p.stderr)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class SuccessRateMcpTests(unittest.TestCase):
    def test_por_mcp_uso_success_rate(self):
        tools, err, text = asyncio.run(_call(
            "circuit_success_rate", {"counts": COUNTS, "expected": EXPECTED}))
        self.assertIn("circuit_success_rate", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual((out["expected_shots"], out["success_probability"]), (880, 0.88))

    def test_por_mcp_uso_success_interval(self):
        tools, err, text = asyncio.run(_call(
            "circuit_success_rate", {"counts": COUNTS, "expected": EXPECTED, "level": "0.95"}))
        self.assertFalse(err, text)
        interval = json.loads(text)["success_interval"]
        # hand oracle: Wilson 95 % for 880 of 1000 is about [0.8584, 0.8987]
        self.assertAlmostEqual(interval["low"], 0.8584, places=3)
        self.assertAlmostEqual(interval["high"], 0.8987, places=3)
        _, err2, _ = asyncio.run(_call(
            "circuit_success_rate", {"counts": COUNTS, "expected": EXPECTED, "level": "0.5"}))
        self.assertTrue(err2)

    def test_por_mcp_uso_success_threshold(self):
        # hand oracle: Wilson 95 % interval of 880/1000 is [0.858, 0.899]
        verdicts = {}
        for thr in (0.8, 0.88, 0.95):
            _, err, text = asyncio.run(_call(
                "circuit_success_rate",
                {"counts": COUNTS, "expected": EXPECTED, "threshold": thr}))
            self.assertFalse(err, text)
            out = json.loads(text)
            verdicts[thr] = out["threshold_check"]["verdict"]
            self.assertEqual(out["success_interval"]["level"], "0.95")
        self.assertEqual(verdicts, {0.8: "above", 0.88: "inconclusive", 0.95: "below"})
        # regression: no threshold, no check
        _, _, text = asyncio.run(_call(
            "circuit_success_rate", {"counts": COUNTS, "expected": EXPECTED}))
        self.assertNotIn("threshold_check", json.loads(text))
        # negatives
        for bad in (1.5, -0.1, True, "0.5"):
            _, err, _ = asyncio.run(_call(
                "circuit_success_rate",
                {"counts": COUNTS, "expected": EXPECTED, "threshold": bad}))
            self.assertTrue(err, bad)

    def test_por_mcp_uso_success_shots_to_decide(self):
        def call(thr):
            _, err, text = asyncio.run(_call(
                "circuit_success_rate",
                {"counts": COUNTS, "expected": EXPECTED, "threshold": thr}))
            self.assertFalse(err, text)
            return json.loads(text)["threshold_check"]

        def clears(n, thr, p=0.88, z=1.959963984540054):
            # independent oracle: Wilson interval for rate p at n shots excludes thr
            d = 1 + z * z / n
            c = (p + z * z / (2 * n)) / d
            h = z * (p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5 / d
            return c - h > thr or c + h < thr

        check = call(0.895)  # 880/1000 interval [0.858, 0.899] straddles 0.895
        self.assertEqual(check["verdict"], "inconclusive")
        n = check["shots_to_decide"]
        self.assertGreater(n, 1000)
        self.assertTrue(clears(n, 0.895))
        self.assertFalse(clears(n - 1, 0.895))
        # exactly the observed rate can never be decided; decided verdicts carry no estimate
        self.assertIsNone(call(0.88)["shots_to_decide"])
        self.assertNotIn("shots_to_decide", call(0.8))
        self.assertNotIn("shots_to_decide", call(0.95))

    def test_por_mcp_rechaza_conteo_cadena(self):
        _, err, _ = asyncio.run(_call(
            "circuit_success_rate", {"counts": {"00": "3"}, "expected": ["00"]}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
