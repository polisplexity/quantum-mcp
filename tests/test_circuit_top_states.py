"""Ranked most frequent outcomes of a measured histogram (no circuit run)."""

import asyncio
import json
import subprocess
import sys
import unittest
from pathlib import Path

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = {"00": 20, "01": 40, "10": 40, "11": 0}


class TopStatesTests(unittest.TestCase):
    def test_hand_oracle_ties_and_other_mass(self):
        r = api.circuit_top_states(SAMPLE, 2)
        self.assertEqual([s["state"] for s in r["states"]], ["01", "10"])  # tie: text ascending
        self.assertEqual(r["states"][0]["probability"], 0.4)
        self.assertEqual(r["other_probability"], 0.2)
        self.assertEqual((r["margin"], r["observed_states"], r["total"]), (0.0, 3, 100))
        full = api.circuit_top_states(SAMPLE)  # zero counts are never listed
        self.assertEqual(len(full["states"]), 3)
        self.assertEqual(full["other_probability"], 0.0)
        one = api.circuit_top_states({"1": 7})
        self.assertEqual((one["margin"], one["states"][0]["probability"]), (1.0, 1.0))

    def test_negatives_and_capability(self):
        for counts, top in [(SAMPLE, 0), (SAMPLE, 17), (SAMPLE, True), (SAMPLE, 2.0),
                            (SAMPLE, "2"), ({"00": 1.0}, 1), ({"00": "5"}, 1), ({}, 1),
                            ({"00": 0}, 1), ({"00": -1, "01": 3}, 1), ({"00": 1, "1": 1}, 1)]:
            with self.subTest(counts=counts, top=top), self.assertRaises(ValueError):
                api.circuit_top_states(counts, top)
        self.assertIn("circuit_top_states", api.circuit_capabilities()["operations"])


class TopStatesCliTests(unittest.TestCase):
    def _cli(self, payload):
        return subprocess.run([sys.executable, "-B", "-m", "quantum_mcp", "circuit-top-states"],
                              input=json.dumps(payload).encode(), capture_output=True,
                              cwd=ROOT, timeout=60)

    def test_cli_oracle_and_negative(self):
        done = self._cli({"counts": SAMPLE, "top": 1})
        self.assertEqual(done.returncode, 0)
        self.assertEqual(json.loads(done.stdout)["states"][0]["state"], "01")
        bad = self._cli({"counts": SAMPLE, "top": 99})
        self.assertEqual(bad.returncode, 2)
        self.assertNotIn(b"Traceback", bad.stderr)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class TopStatesMcpTests(unittest.TestCase):
    def test_por_mcp_uso_top_states(self):
        tools, err, text = asyncio.run(_call("circuit_top_states", {"counts": SAMPLE, "top": 2}))
        self.assertIn("circuit_top_states", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual([s["state"] for s in out["states"]], ["01", "10"])
        self.assertEqual(out["other_probability"], 0.2)
        for bad in ({"counts": {"00": "50"}}, {"counts": {"00": 50.0}},
                    {"counts": SAMPLE, "top": 0}, {"counts": SAMPLE, "top": True}):
            with self.subTest(args=bad):
                _, err, text = asyncio.run(_call("circuit_top_states", bad))
                self.assertTrue(err)
                self.assertNotIn(str(ROOT), text)


if __name__ == "__main__":
    unittest.main()
