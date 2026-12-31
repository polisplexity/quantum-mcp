"""Jensen-Shannon divergence of two measured histograms (no circuit run)."""

import asyncio
import json
import unittest
from math import log2, sqrt
from pathlib import Path

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

ROOT = Path(__file__).resolve().parents[1]
A = {"00": 50, "11": 50}
B = {"00": 150, "11": 50}
# hand oracle: p=(.5,.5), q=(.75,.25), m=(.625,.375)
JS = 0.5 * (0.5 * log2(0.5 / 0.625) + 0.5 * log2(0.5 / 0.375)) \
    + 0.5 * (0.75 * log2(0.75 / 0.625) + 0.25 * log2(0.25 / 0.375))


class DivergenceTests(unittest.TestCase):
    def test_hand_oracle_and_extremes(self):
        r = api.circuit_divergence(A, B)
        self.assertAlmostEqual(r["js_divergence_bits"], JS, places=12)
        self.assertAlmostEqual(r["js_distance"], sqrt(JS), places=12)
        self.assertEqual(r["totals"], {"first": 100, "second": 200})
        same = api.circuit_divergence(A, {"00": 5, "11": 5})
        self.assertEqual((same["js_divergence_bits"], same["js_distance"]), (0.0, 0.0))
        apart = api.circuit_divergence({"00": 3}, {"11": 9})
        self.assertEqual((apart["js_divergence_bits"], apart["shared_states"]), (1.0, 0))
        swapped = api.circuit_divergence(B, A)
        self.assertAlmostEqual(swapped["js_divergence_bits"], JS, places=12)

    def test_negatives_and_capability(self):
        bad = [(A, {"0": 1}), (A, {"00": 1.0}), (A, {"00": "5"}), (A, {"00": True}),
               (A, {}), (A, {"00": -1}), ({}, A), (A, {"00": 0})]
        for first, second in bad:
            with self.subTest(second=str(second)), self.assertRaises(ValueError):
                api.circuit_divergence(first, second)
        self.assertIn("circuit_divergence", api.circuit_capabilities()["operations"])


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class DivergenceMcpTests(unittest.TestCase):
    def test_uso_divergencia_histogramas(self):
        tools, err, text = asyncio.run(_call("circuit_divergence", {"first": A, "second": B}))
        self.assertIn("circuit_divergence", tools)
        self.assertFalse(err, text)
        self.assertAlmostEqual(json.loads(text)["js_divergence_bits"], JS, places=12)
        for bad in ({"first": A, "second": {"00": "50"}}, {"first": A, "second": {"00": 50.0}},
                    {"first": A, "second": {"0": 5}}, {"first": {"00": True}, "second": A}):
            with self.subTest(args=str(bad)):
                _, err, text = asyncio.run(_call("circuit_divergence", bad))
                self.assertTrue(err)
                self.assertNotIn(str(ROOT), text)


if __name__ == "__main__":
    unittest.main()
