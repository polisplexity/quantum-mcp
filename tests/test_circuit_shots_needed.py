"""Shots needed for a target margin on an outcome probability (planning aid, no circuit run)."""

import asyncio
import json
import subprocess
import sys
import unittest
from pathlib import Path

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

ROOT = Path(__file__).resolve().parents[1]


class ShotsNeededTests(unittest.TestCase):
    def test_hand_oracle_and_regression(self):
        # 1.96^2 * 0.25 / 0.05^2 = 384.16 -> 385 ; margin 0.1 -> 96.04 -> 97
        self.assertEqual(api.circuit_shots_needed(0.05)["shots_needed"], 385)
        self.assertEqual(api.circuit_shots_needed(0.1)["shots_needed"], 97)
        # p = 0.1: 1.96^2 * 0.09 / 0.01 = 34.57 -> 35 ; not worst case
        r = api.circuit_shots_needed(0.1, "0.95", 0.1)
        self.assertEqual((r["shots_needed"], r["worst_case"]), (35, False))
        self.assertTrue(r["within_local_limit"])
        # 0.99 at margin 0.01: far beyond the local limit, flagged, never clipped
        big = api.circuit_shots_needed(0.01, "0.99")
        self.assertGreater(big["shots_needed"], 4096)
        self.assertFalse(big["within_local_limit"])
        self.assertEqual(api.circuit_shots_needed(0.5, "0.90")["shots_needed"], 3)  # 1.645^2 * 0.25 / 0.25 = 2.71
        self.assertIn("circuit_shots_needed", api.circuit_capabilities()["operations"])

    def test_negatives(self):
        for args in [(0,), (-0.1,), (0.6,), (True,), ("0.1",), (float("nan"),), (float("inf"),),
                     (0.1, "0.5"), (0.1, "0.95", 1.5), (0.1, "0.95", -0.1), (0.1, "0.95", True),
                     (0.1, "0.95", "0.5")]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                api.circuit_shots_needed(*args)


class ShotsNeededCliTests(unittest.TestCase):
    def test_cli_oracle_and_negative(self):
        run = lambda p: subprocess.run([sys.executable, "-B", "-m", "quantum_mcp",
                                        "circuit-shots-needed"], input=json.dumps(p).encode(),
                                       capture_output=True, cwd=ROOT, timeout=60)
        done = run({"margin": 0.05})
        self.assertEqual(done.returncode, 0)
        self.assertEqual(json.loads(done.stdout)["shots_needed"], 385)
        bad = run({"margin": 0})
        self.assertEqual(bad.returncode, 2)
        self.assertNotIn(b"Traceback", bad.stderr)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class ShotsNeededMcpTests(unittest.TestCase):
    def test_por_mcp_uso_shots_needed(self):
        tools, err, text = asyncio.run(_call("circuit_shots_needed", {"margin": 0.05}))
        self.assertIn("circuit_shots_needed", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual((out["shots_needed"], out["within_local_limit"]), (385, True))
        for bad in ({"margin": 0}, {"margin": True}, {"margin": 0.1, "level": "0.5"},
                    {"margin": 0.1, "probability": 2}):
            with self.subTest(args=bad):
                _, err, text = asyncio.run(_call("circuit_shots_needed", bad))
                self.assertTrue(err)
                self.assertNotIn(str(ROOT), text)


if __name__ == "__main__":
    unittest.main()
