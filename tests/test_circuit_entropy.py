"""circuit_entropy: entropia de Shannon (bits) de un histograma medido, sin ejecutar circuito.

Oraculos a mano: 00:50,11:50 -> 1 bit sobre 2 qubits (normalizada 0.5) y 1 bit sobre [0];
00:100 -> 0; 4 estados iguales -> 2 bits; 00:75,11:25 -> 0.75*log2(4/3)+0.25*2 = 0.811278...
"""

import asyncio
import json
import math
import subprocess
import sys
import unittest
from pathlib import Path

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

ROOT = Path(__file__).resolve().parents[1]
BELL = {"00": 50, "11": 50}


class EntropyTests(unittest.TestCase):
    def test_hand_oracles(self):
        r = api.circuit_entropy(BELL)
        self.assertEqual((r["entropy_bits"], r["max_entropy_bits"], r["normalized"]), (1.0, 2.0, 0.5))
        self.assertEqual(r["distinct_outcomes"], 2)
        sub = api.circuit_entropy(BELL, [0])
        self.assertEqual((sub["entropy_bits"], sub["normalized"], sub["qubits"]), (1.0, 1.0, [0]))
        point = api.circuit_entropy({"00": 100})
        self.assertEqual((point["entropy_bits"], point["normalized"]), (0.0, 0.0))
        self.assertEqual(math.copysign(1, point["entropy_bits"]), 1.0)
        uniform = api.circuit_entropy({"00": 5, "01": 5, "10": 5, "11": 5})
        self.assertEqual((uniform["entropy_bits"], uniform["normalized"]), (2.0, 1.0))
        skew = api.circuit_entropy({"00": 75, "11": 25})
        self.assertAlmostEqual(skew["entropy_bits"], 0.75 * math.log2(4 / 3) + 0.25 * 2, places=12)

    def test_marginal_of_correlated_pair_is_independent_of_order(self):
        h = {"000": 25, "011": 25, "100": 25, "111": 25}
        self.assertEqual(api.circuit_entropy(h, [0, 1])["entropy_bits"],
                         api.circuit_entropy(h, [1, 0])["entropy_bits"])
        self.assertEqual(api.circuit_entropy(h, [2])["entropy_bits"], 1.0)

    def test_negatives_and_capability(self):
        bad = [(BELL, []), (BELL, [2]), (BELL, [-1]), (BELL, [0, 0]), (BELL, [True]),
               (BELL, [1.0]), (BELL, "0"), ({"00": 1.0}, None), ({"00": "5"}, None),
               ({"00": 0, "11": 0}, None), ({}, None), ({"00": 1, "1": 1}, None)]
        for counts, qubits in bad:
            with self.subTest(counts=counts, qubits=qubits), self.assertRaises(ValueError):
                api.circuit_entropy(counts, qubits)
        self.assertIn("circuit_entropy", api.circuit_capabilities()["operations"])


class EntropyCliTests(unittest.TestCase):
    def _cli(self, payload):
        return subprocess.run([sys.executable, "-B", "-m", "quantum_mcp", "circuit-entropy"],
                              input=json.dumps(payload).encode(), capture_output=True,
                              cwd=ROOT, timeout=60)

    def test_cli_oracle_default_and_negative(self):
        done = self._cli({"counts": BELL})
        self.assertEqual(done.returncode, 0)
        self.assertEqual(json.loads(done.stdout)["normalized"], 0.5)
        sub = self._cli({"counts": BELL, "qubits": [1]})
        self.assertEqual(json.loads(sub.stdout)["normalized"], 1.0)
        bad = self._cli({"counts": {"00": "50", "11": 50}})
        self.assertEqual(bad.returncode, 2)
        self.assertNotIn(b"Traceback", bad.stderr)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class EntropyMcpTests(unittest.TestCase):
    def test_client_oracle_and_strict_boundary(self):
        tools, err, text = asyncio.run(_call("circuit_entropy", {"counts": BELL, "qubits": [0, 1]}))
        self.assertIn("circuit_entropy", tools)
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["entropy_bits"], 1.0)
        for args in ({"counts": {"00": "50", "11": 50}}, {"counts": {"00": 50.0, "11": 50}},
                     {"counts": BELL, "qubits": [2]}, {"counts": BELL, "qubits": [True]}):
            with self.subTest(args=args):
                _, err, text = asyncio.run(_call("circuit_entropy", args))
                self.assertTrue(err)
                self.assertNotIn(str(ROOT), text)
