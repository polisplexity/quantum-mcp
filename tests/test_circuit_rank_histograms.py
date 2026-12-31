"""Rank measured histograms by distance to a reference (no circuit run)."""

import asyncio
import json
import subprocess
import sys
import unittest
from pathlib import Path

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

ROOT = Path(__file__).resolve().parents[1]
REF = {"00": 50, "11": 50}
CANDS = [{"00": 150, "11": 50}, {"00": 50, "11": 50}, {"00": 100, "11": 100}, {"01": 100}]


class RankHistogramsTests(unittest.TestCase):
    def test_hand_oracle_and_ties(self):
        r = api.circuit_rank_histograms(REF, CANDS)
        # TV: cand0 0.25, cand1 0, cand2 0 (proportional), cand3 1.0; ties keep lowest index
        self.assertEqual([(x["rank"], x["index"]) for x in r["ranking"]],
                         [(1, 1), (2, 2), (3, 0), (4, 3)])
        self.assertEqual([x["total_variation_distance"] for x in r["ranking"]], [0.0, 0.0, 0.25, 1.0])
        self.assertEqual((r["closest_index"], r["qubits"], r["reference_total"]), (1, 2, 100))
        self.assertEqual(r["ranking"][1]["total"], 200)
        self.assertIn("circuit_rank_histograms", api.circuit_capabilities()["operations"])

    def test_consistent_with_compare_histograms(self):
        r = api.circuit_rank_histograms(REF, [CANDS[0]])
        c = api.circuit_compare_histograms(REF, CANDS[0])
        self.assertEqual(r["ranking"][0]["total_variation_distance"], c["total_variation_distance"])

    def test_negatives(self):
        ok = {"00": 1}
        for ref, cands in [(ok, []), (ok, [ok] * 17), (ok, "x"), (ok, None), (ok, [{"000": 1}]),
                           (ok, [{"00": "3"}]), (ok, [{"00": 1.0}]), (ok, [{"00": True}]),
                           (ok, [{"00": -1}]), (ok, [{}]), ({}, [ok]), ({"0": 1}, [ok]),
                           (ok, [ok, 5])]:
            with self.subTest(ref=ref, cands=cands), self.assertRaises(ValueError):
                api.circuit_rank_histograms(ref, cands)


class RankHistogramsCliTests(unittest.TestCase):
    def _run(self, payload):
        return subprocess.run([sys.executable, "-B", "-m", "quantum_mcp", "circuit-rank-histograms"],
                              input=payload, capture_output=True, text=True, cwd=ROOT, timeout=60)

    def test_cli_uso_rank_histograms(self):
        p = self._run(json.dumps({"reference": REF, "candidates": CANDS}))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["closest_index"], 1)

    def test_cli_negative(self):
        p = self._run(json.dumps({"reference": REF, "candidates": []}))
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn("Traceback", p.stderr)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class RankHistogramsMcpTests(unittest.TestCase):
    def test_por_mcp_uso_rank_histograms(self):
        tools, err, text = asyncio.run(_call(
            "circuit_rank_histograms", {"reference": REF, "candidates": CANDS}))
        self.assertIn("circuit_rank_histograms", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual([x["index"] for x in out["ranking"]], [1, 2, 0, 3])

    def test_por_mcp_rechaza_conteo_cadena(self):
        _, err, _ = asyncio.run(_call(
            "circuit_rank_histograms", {"reference": REF, "candidates": [{"00": "3"}]}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
