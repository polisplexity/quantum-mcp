"""Chi-square homogeneity of repeated measured runs (no circuit run)."""

import asyncio
import json
import unittest
from pathlib import Path

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

ROOT = Path(__file__).resolve().parents[1]


class HomogeneityTests(unittest.TestCase):
    def test_hand_oracles(self):
        # 90/10 vs 10/90: pooled 100/100, expected 50 each, 4 * 40^2 / 50 = 128, df 1
        r = api.circuit_homogeneity([{"00": 90, "11": 10}, {"00": 10, "11": 90}])
        self.assertAlmostEqual(r["statistic"], 128.0)
        self.assertEqual((r["degrees_of_freedom"], r["homogeneous"]), (1, False))
        self.assertLess(r["p_value"], 1e-20)
        self.assertEqual(r["run_contributions"], [64.0, 64.0])
        # identical runs, three of them: statistic 0, p 1
        r = api.circuit_homogeneity([{"00": 50, "11": 50}] * 3)
        self.assertEqual((r["statistic"], r["p_value"], r["homogeneous"]), (0.0, 1.0, True))
        self.assertEqual(r["degrees_of_freedom"], 2)
        # proportional runs of different size are homogeneous
        r = api.circuit_homogeneity([{"00": 50, "11": 50}, {"00": 150, "11": 150}])
        self.assertEqual(r["homogeneous"], True)
        # one odd run among three: it carries the largest contribution
        r = api.circuit_homogeneity([{"00": 500, "11": 500}, {"00": 505, "11": 495},
                                     {"00": 800, "11": 200}])
        self.assertFalse(r["homogeneous"])
        self.assertEqual(r["run_contributions"].index(max(r["run_contributions"])), 2)
        self.assertIn("circuit_homogeneity", api.circuit_capabilities()["operations"])

    def test_two_runs_agree_with_significance(self):
        a, b = {"00": 60, "01": 15, "11": 25}, {"00": 45, "01": 30, "11": 25}
        h = api.circuit_homogeneity([a, b])
        s = api.circuit_significance(a, b)
        self.assertAlmostEqual(h["statistic"], s["statistic"])
        self.assertAlmostEqual(h["p_value"], s["p_value"])
        self.assertEqual(h["degrees_of_freedom"], s["degrees_of_freedom"])

    def test_single_state_and_reliability(self):
        r = api.circuit_homogeneity([{"00": 5}, {"00": 7}])
        self.assertEqual((r["degrees_of_freedom"], r["homogeneous"], r["p_value"]), (0, True, 1.0))
        r = api.circuit_homogeneity([{"00": 1, "11": 1}, {"00": 2, "11": 0}])
        self.assertFalse(r["approximation_reliable"])

    def test_negatives(self):
        ok = {"00": 1}
        for arg in [[ok], [ok] * 17, [], "x", None, [ok, {"000": 1}], [ok, {"00": "3"}],
                    [ok, {"00": True}], [ok, {"00": 1.0}], [ok, {"00": -1}], [ok, {}], [ok, 5],
                    [{"00": 2**31 - 1}, {"00": 1}]]:
            with self.subTest(arg=arg), self.assertRaises(ValueError):
                api.circuit_homogeneity(arg)
        with self.assertRaises(ValueError):
            api.circuit_homogeneity([ok, ok], level="0.5")


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class HomogeneityMcpTests(unittest.TestCase):
    def test_por_mcp_uso_homogeneidad_corridas(self):
        tools, err, text = asyncio.run(_call(
            "circuit_homogeneity", {"histograms": [{"00": 90, "11": 10}, {"00": 10, "11": 90}]}))
        self.assertIn("circuit_homogeneity", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual((out["homogeneous"], out["degrees_of_freedom"]), (False, 1))
        self.assertAlmostEqual(out["statistic"], 128.0)
        for bad in ({"histograms": [{"00": 1}]}, {"histograms": [{"00": "3"}, {"00": 1}]},
                    {"histograms": [{"00": 1}, {"000": 1}]}, {"histograms": [{"00": 1.0}, {"00": 1}]}):
            with self.subTest(args=bad):
                _, err, text = asyncio.run(_call("circuit_homogeneity", bad))
                self.assertTrue(err)
                self.assertNotIn(str(ROOT), text)


if __name__ == "__main__":
    unittest.main()
