"""Hamming-weight distribution of a measured histogram (no circuit run)."""

import asyncio
import json
import unittest
from pathlib import Path

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

ROOT = Path(__file__).resolve().parents[1]
W3 = {"001": 30, "010": 40, "100": 30}


class HammingWeightTests(unittest.TestCase):
    def test_oracle_w_state_and_ghz(self):
        r = api.circuit_hamming_weight(W3)
        self.assertEqual([w["count"] for w in r["weights"]], [0, 100, 0, 0])
        self.assertEqual(r["mean_weight"], 1.0)
        self.assertEqual(r["variance"], 0.0)
        g = api.circuit_hamming_weight({"000": 50, "111": 50})
        self.assertEqual([w["count"] for w in g["weights"]], [50, 0, 0, 50])
        self.assertEqual(g["mean_weight"], 1.5)
        self.assertEqual(g["variance"], 2.25)

    def test_mixed_independent_reference(self):
        counts = {"00": 1, "01": 2, "10": 3, "11": 4}
        r = api.circuit_hamming_weight(counts)
        self.assertEqual([w["count"] for w in r["weights"]], [1, 5, 4])
        self.assertAlmostEqual(r["mean_weight"], (5 + 8) / 10)
        self.assertAlmostEqual(r["variance"], (5 + 16) / 10 - 1.3 ** 2)
        self.assertAlmostEqual(sum(w["probability"] for w in r["weights"]), 1.0)

    def test_negatives_and_capabilities(self):
        for bad in ({}, {"0": 1, "11": 1}, {"00": -1}, {"00": True}, {"0a": 1}, {"00": 0}):
            with self.subTest(counts=bad), self.assertRaises(ValueError):
                api.circuit_hamming_weight(bad)
        self.assertIn("circuit_hamming_weight", api.circuit_capabilities()["operations"])


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class HammingWeightMcpTests(unittest.TestCase):
    def test_por_mcp_uso_distribucion_peso_hamming(self):
        tools, err, text = asyncio.run(_call("circuit_hamming_weight", {"counts": W3}))
        self.assertIn("circuit_hamming_weight", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual([w["count"] for w in out["weights"]], [0, 100, 0, 0])
        self.assertEqual(out["mean_weight"], 1.0)
        for bad in ({"00": "5"}, {"00": 5.0}, {"00": True}, {"0": 1, "11": 1}):
            with self.subTest(counts=bad):
                _, err, text = asyncio.run(_call("circuit_hamming_weight", {"counts": bad}))
                self.assertTrue(err)
                self.assertNotIn(str(ROOT), text)


if __name__ == "__main__":
    unittest.main()
