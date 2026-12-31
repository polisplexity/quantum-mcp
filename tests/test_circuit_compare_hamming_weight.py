"""Comparison of Hamming-weight distributions of two measured histograms (no circuit run)."""

import asyncio
import json
import unittest
from pathlib import Path

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

ROOT = Path(__file__).resolve().parents[1]
A = {"00": 50, "11": 50}
B = {"00": 150, "11": 50}


class CompareHammingWeightTests(unittest.TestCase):
    def test_oracle_by_hand(self):
        r = api.circuit_compare_hamming_weight(A, B)
        self.assertEqual([w["first_probability"] for w in r["weights"]], [0.5, 0.0, 0.5])
        self.assertEqual([w["second_probability"] for w in r["weights"]], [0.75, 0.0, 0.25])
        self.assertEqual([w["delta_probability"] for w in r["weights"]], [0.25, 0.0, -0.25])
        self.assertEqual(r["delta_mean_weight"], -0.5)
        self.assertEqual(r["total_variation_distance"], 0.25)
        self.assertEqual((r["first_total"], r["second_total"]), (100, 200))

    def test_proportional_samples_and_disjoint(self):
        r = api.circuit_compare_hamming_weight({"01": 1, "10": 1}, {"01": 500, "10": 500})
        self.assertEqual(r["total_variation_distance"], 0.0)
        self.assertEqual(r["delta_mean_weight"], 0.0)
        d = api.circuit_compare_hamming_weight({"00": 3}, {"11": 7})
        self.assertEqual(d["total_variation_distance"], 1.0)
        self.assertEqual(d["delta_mean_weight"], 2.0)

    def test_negatives_and_capabilities(self):
        for first, second in (({"00": 1}, {"000": 1}), ({}, A), (A, {"00": -1}),
                              (A, {"00": True}), (A, {"0a": 1})):
            with self.subTest(first=first, second=second), self.assertRaises(ValueError):
                api.circuit_compare_hamming_weight(first, second)
        self.assertIn("circuit_compare_hamming_weight",
                      api.circuit_capabilities()["operations"])


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CompareHammingWeightMcpTests(unittest.TestCase):
    def test_por_mcp_uso_comparar_peso_hamming(self):
        tools, err, text = asyncio.run(
            _call("circuit_compare_hamming_weight", {"first": A, "second": B}))
        self.assertIn("circuit_compare_hamming_weight", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["total_variation_distance"], 0.25)
        self.assertEqual(out["delta_mean_weight"], -0.5)
        for bad in ({"first": A, "second": {"00": "5"}}, {"first": A, "second": {"00": 5.0}},
                    {"first": A, "second": {"000": 1}}):
            with self.subTest(args=bad):
                _, err, text = asyncio.run(_call("circuit_compare_hamming_weight", bad))
                self.assertTrue(err)
                self.assertNotIn(str(ROOT), text)


class HammingWeightCliTests(unittest.TestCase):
    def _cli(self, action, payload):
        import subprocess
        import sys
        return subprocess.run([sys.executable, "-B", "-m", "quantum_mcp", action],
                              input=json.dumps(payload).encode(), capture_output=True,
                              cwd=ROOT, timeout=60)

    def test_cli_hamming_weight_oracle_and_negative(self):
        done = self._cli("circuit-hamming-weight", {"counts": A})
        self.assertEqual(done.returncode, 0, done.stderr)
        out = json.loads(done.stdout)
        self.assertEqual([w["probability"] for w in out["weights"]], [0.5, 0.0, 0.5])
        bad = self._cli("circuit-hamming-weight", {"counts": {"00": "50"}})
        self.assertEqual(bad.returncode, 2)
        self.assertNotIn(b"Traceback", bad.stderr)

    def test_cli_compare_hamming_weight_oracle_and_negative(self):
        done = self._cli("circuit-compare-hamming-weight", {"first": A, "second": B})
        self.assertEqual(done.returncode, 0, done.stderr)
        out = json.loads(done.stdout)
        self.assertEqual(out["total_variation_distance"], 0.25)
        self.assertEqual(out["delta_mean_weight"], -0.5)
        for bad_payload in ({"first": A}, {"first": A, "second": {"0": 5}},
                            {"first": A, "second": B, "extra": 1}):
            bad = self._cli("circuit-compare-hamming-weight", bad_payload)
            self.assertEqual(bad.returncode, 2, bad_payload)
            self.assertNotIn(b"Traceback", bad.stderr)


if __name__ == "__main__":
    unittest.main()
