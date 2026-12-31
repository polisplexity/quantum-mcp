"""Mutual information of two qubits from a measured histogram (no circuit run)."""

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
UNIFORM = {"00": 25, "01": 25, "10": 25, "11": 25}


class MutualInformationTests(unittest.TestCase):
    def test_hand_oracles(self):
        self.assertEqual(api.circuit_mutual_information(BELL, 0, 1)["mutual_information_bits"], 1.0)
        self.assertEqual(api.circuit_mutual_information({"01": 50, "10": 50}, 0, 1)
                         ["mutual_information_bits"], 1.0)  # anti-correlated
        r = api.circuit_mutual_information(UNIFORM, 0, 1)
        self.assertEqual(r["mutual_information_bits"], 0.0)
        self.assertEqual(math.copysign(1, r["mutual_information_bits"]), 1.0)
        self.assertEqual(api.circuit_mutual_information({"00": 100}, 0, 1)["mutual_information_bits"], 0.0)
        # product of biases 3/4 and 1/4 is independent: exactly zero
        indep = {"00": 9, "01": 3, "10": 3, "11": 1}
        self.assertEqual(api.circuit_mutual_information(indep, 0, 1)["mutual_information_bits"], 0.0)
        # 0.5 correlated: p00=p11=0.375, p01=p10=0.125 -> 1 - H(0.25)
        h = {"00": 3, "11": 3, "01": 1, "10": 1}
        want = 1 - (0.25 * math.log2(4) + 0.75 * math.log2(4 / 3))
        self.assertAlmostEqual(api.circuit_mutual_information(h, 0, 1)["mutual_information_bits"], want, places=12)

    def test_symmetric_and_picks_qubits_in_wider_histogram(self):
        h = {"000": 25, "011": 25, "100": 25, "111": 25}  # q2 independent, q0==q1
        self.assertEqual(api.circuit_mutual_information(h, 0, 1)["mutual_information_bits"], 1.0)
        self.assertEqual(api.circuit_mutual_information(h, 1, 0)["mutual_information_bits"], 1.0)
        self.assertEqual(api.circuit_mutual_information(h, 0, 2)["mutual_information_bits"], 0.0)

    def test_negatives_and_capability(self):
        bad = [(BELL, 0, 0), (BELL, 0, 2), (BELL, -1, 0), (BELL, True, 1), (BELL, 0.0, 1),
               ({"00": 1.0}, 0, 1), ({"00": "5"}, 0, 1), ({"00": 0, "11": 0}, 0, 1),
               ({}, 0, 1), ({"00": 1, "1": 1}, 0, 1)]
        for counts, a, b in bad:
            with self.subTest(counts=counts, a=a, b=b), self.assertRaises(ValueError):
                api.circuit_mutual_information(counts, a, b)
        self.assertIn("circuit_mutual_information", api.circuit_capabilities()["operations"])


class MutualInformationCliTests(unittest.TestCase):
    def _cli(self, payload):
        return subprocess.run([sys.executable, "-B", "-m", "quantum_mcp", "circuit-mutual-information"],
                              input=json.dumps(payload).encode(), capture_output=True,
                              cwd=ROOT, timeout=60)

    def test_cli_oracle_and_negative(self):
        done = self._cli({"counts": BELL, "qubit_a": 0, "qubit_b": 1})
        self.assertEqual(done.returncode, 0)
        self.assertEqual(json.loads(done.stdout)["mutual_information_bits"], 1.0)
        bad = self._cli({"counts": BELL, "qubit_a": 0})
        self.assertEqual(bad.returncode, 2)
        self.assertNotIn(b"Traceback", bad.stderr)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class MutualInformationMcpTests(unittest.TestCase):
    def test_client_oracle_and_strict_boundary(self):
        args = {"counts": BELL, "qubit_a": 0, "qubit_b": 1}
        tools, err, text = asyncio.run(_call("circuit_mutual_information", args))
        self.assertIn("circuit_mutual_information", tools)
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["mutual_information_bits"], 1.0)
        for bad in ({**args, "counts": {"00": "50", "11": 50}}, {**args, "counts": {"00": 50.0, "11": 50}},
                    {**args, "qubit_b": 2}, {**args, "qubit_a": True}, {**args, "qubit_b": 0}):
            with self.subTest(args=bad):
                _, err, text = asyncio.run(_call("circuit_mutual_information", bad))
                self.assertTrue(err)
                self.assertNotIn(str(ROOT), text)


if __name__ == "__main__":
    unittest.main()
