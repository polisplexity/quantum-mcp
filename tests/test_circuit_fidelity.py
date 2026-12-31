"""Classical fidelity of two measured histograms (no circuit run)."""

import asyncio
import json
import subprocess
import sys
import unittest
from math import sqrt
from pathlib import Path

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

ROOT = Path(__file__).resolve().parents[1]
A = {"00": 50, "11": 50}
B = {"00": 150, "11": 50}
BC = sqrt(0.5 * 0.75) + sqrt(0.5 * 0.25)  # hand oracle: p=(.5,.5), q=(.75,.25)


class FidelityTests(unittest.TestCase):
    def test_hand_oracle_and_extremes(self):
        r = api.circuit_fidelity(A, B)
        self.assertAlmostEqual(r["bhattacharyya_coefficient"], BC, places=12)
        self.assertAlmostEqual(r["fidelity"], BC ** 2, places=12)
        self.assertAlmostEqual(r["hellinger_distance"], sqrt(1 - BC), places=12)
        same = api.circuit_fidelity(A, {"00": 5, "11": 5})
        self.assertEqual((same["fidelity"], same["hellinger_distance"]), (1.0, 0.0))
        apart = api.circuit_fidelity({"00": 3}, {"11": 9})
        self.assertEqual((apart["fidelity"], apart["hellinger_distance"], apart["shared_states"]),
                         (0.0, 1.0, 0))

    def test_negatives_and_capability(self):
        bad = [(A, {"0": 1}), (A, {"00": 1.0}), (A, {"00": "5"}), (A, {"00": True}),
               (A, {}), (A, {"00": -1}), ({}, A), (A, {"00": 0})]
        for first, second in bad:
            with self.subTest(second=str(second)), self.assertRaises(ValueError):
                api.circuit_fidelity(first, second)
        self.assertIn("circuit_fidelity", api.circuit_capabilities()["operations"])


class FidelityCliTests(unittest.TestCase):
    @staticmethod
    def _cli(payload):
        raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        done = subprocess.run([sys.executable, "-B", "-m", "quantum_mcp", "circuit-fidelity"],
                              input=raw, capture_output=True, cwd=ROOT, timeout=60)
        return done.returncode, done.stdout.decode(), done.stderr.decode()

    def test_uso_comparar_fidelidad_cli(self):
        code, out, _ = self._cli({"first": A, "second": B})
        self.assertEqual(code, 0)
        r = json.loads(out)
        self.assertAlmostEqual(r["fidelity"], BC ** 2, places=12)
        self.assertAlmostEqual(r["hellinger_distance"], sqrt(1 - BC), places=12)
        code, out, _ = self._cli({"first": A, "second": {"00": 5, "11": 5}})
        self.assertEqual((code, json.loads(out)["fidelity"]), (0, 1.0))

    def test_cli_negatives_exit_2_without_result(self):
        bad = [{"first": A, "second": {"00": "50"}}, {"first": A, "second": {"00": 50.0}},
               {"first": {"00": True}, "second": A}, {"first": A, "second": {"0": 5}},
               {"first": A, "second": {"00": 0}}, {"first": A}, {"first": A, "second": B, "x": 1}]
        for payload in bad:
            with self.subTest(payload=str(payload)):
                code, out, err = self._cli(payload)
                self.assertEqual(code, 2)
                self.assertEqual(out, "")
                self.assertIn("error", json.loads(err))
                self.assertNotIn("Traceback", err)
                self.assertNotIn(str(ROOT), err)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class FidelityMcpTests(unittest.TestCase):
    def test_uso_comparar_fidelidad(self):
        tools, err, text = asyncio.run(_call("circuit_fidelity", {"first": A, "second": B}))
        self.assertIn("circuit_fidelity", tools)
        self.assertFalse(err, text)
        self.assertAlmostEqual(json.loads(text)["fidelity"], BC ** 2, places=12)
        for bad in ({"first": A, "second": {"00": "50"}}, {"first": A, "second": {"00": 50.0}},
                    {"first": A, "second": {"0": 5}}, {"first": {"00": True}, "second": A}):
            with self.subTest(args=str(bad)):
                _, err, text = asyncio.run(_call("circuit_fidelity", bad))
                self.assertTrue(err)
                self.assertNotIn(str(ROOT), text)


if __name__ == "__main__":
    unittest.main()
