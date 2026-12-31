"""Pool several measured histograms into one (no circuit run)."""

import asyncio
import json
import unittest
from pathlib import Path

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

ROOT = Path(__file__).resolve().parents[1]


class MergeCountsTests(unittest.TestCase):
    def test_hand_oracle_and_regression(self):
        r = api.circuit_merge_counts([{"00": 50, "11": 50}, {"00": 30, "01": 20}, {"11": 5, "00": 1}])
        self.assertEqual(r["counts"], {"00": 81, "01": 20, "11": 55})
        self.assertEqual((r["total"], r["totals"], r["inputs"], r["qubits"]), (156, [100, 50, 6], 3, 2))
        # pooled counts feed another tool: 81/156 for 00
        top = api.circuit_top_states(r["counts"], 1)
        self.assertEqual(top["states"][0]["count"], 81)
        self.assertIn("circuit_merge_counts", api.circuit_capabilities()["operations"])

    def test_negatives(self):
        ok = {"00": 1}
        for arg in [[ok], [ok] * 17, [], "x", None, {"00": 1}, [ok, {"000": 1}], [ok, {"00": "3"}],
                    [ok, {"00": True}], [ok, {"00": 1.0}], [ok, {"00": -1}], [ok, {}], [ok, 5],
                    [ok, {"0a": 1}], [{"00": 2**31 - 1}, {"00": 1}]]:
            with self.subTest(arg=arg), self.assertRaises(ValueError):
                api.circuit_merge_counts(arg)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class MergeCountsMcpTests(unittest.TestCase):
    def test_por_mcp_uso_merge_counts(self):
        tools, err, text = asyncio.run(_call(
            "circuit_merge_counts", {"histograms": [{"00": 50, "11": 50}, {"00": 150, "11": 50}]}))
        self.assertIn("circuit_merge_counts", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual((out["counts"], out["total"]), ({"00": 200, "11": 100}, 300))
        for bad in ({"histograms": [{"00": 1}]}, {"histograms": [{"00": "3"}, {"00": 1}]},
                    {"histograms": [{"00": 1}, {"000": 1}]}, {"histograms": [{"00": 1.0}, {"00": 1}]}):
            with self.subTest(args=bad):
                _, err, text = asyncio.run(_call("circuit_merge_counts", bad))
                self.assertTrue(err)
                self.assertNotIn(str(ROOT), text)


if __name__ == "__main__":
    unittest.main()
