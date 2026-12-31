"""Z-parity expectation over chosen qubits of a measured histogram (no circuit run)."""

import asyncio
import json
import subprocess
import sys
import unittest
from pathlib import Path

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

ROOT = Path(__file__).resolve().parents[1]
BELL = {"00": 50, "11": 50}


class ParityTests(unittest.TestCase):
    def test_hand_oracles(self):
        both = api.circuit_parity(BELL, [0, 1])
        self.assertEqual((both["expectation"], both["even"], both["odd"]), (1.0, 100, 0))
        self.assertEqual(both["standard_error"], 0.0)
        self.assertEqual(api.circuit_parity(BELL, [0])["expectation"], 0.0)
        self.assertEqual(api.circuit_parity({"01": 50, "10": 50}, [1, 0])["expectation"], -1.0)
        # <Z0> of 3 zeros and 1 one on qubit 0: (3 - 1) / 4
        r = api.circuit_parity({"00": 3, "01": 1}, [0])
        self.assertEqual(r["expectation"], 0.5)
        self.assertAlmostEqual(r["standard_error"], (0.75 / 4) ** 0.5, places=12)
        # three qubits: parity of q0,q2 only; 101 is even, 001 is odd
        r = api.circuit_parity({"101": 30, "001": 10, "010": 60}, [2, 0])
        self.assertEqual((r["even"], r["odd"], r["qubits"]), (90, 10, [0, 2]))
        self.assertEqual(r["expectation"], 0.8)
        # all-qubit parity of 111 (odd) and 000 (even)
        self.assertEqual(api.circuit_parity({"111": 1, "000": 3}, [0, 1, 2])["expectation"], 0.5)

    def test_negatives_and_capability(self):
        bad = [(BELL, []), (BELL, [0, 0]), (BELL, [2]), (BELL, [-1]), (BELL, [True]),
               (BELL, [0.0]), (BELL, "0"), (BELL, [0, 1, 0]), ({"00": 1.0}, [0]),
               ({"00": "5"}, [0]), ({"00": 0}, [0]), ({}, [0]), ({"00": 1, "1": 1}, [0])]
        for counts, qubits in bad:
            with self.subTest(counts=counts, qubits=qubits), self.assertRaises(ValueError):
                api.circuit_parity(counts, qubits)
        self.assertIn("circuit_parity", api.circuit_capabilities()["operations"])


class ParityCliTests(unittest.TestCase):
    def _cli(self, payload):
        return subprocess.run([sys.executable, "-B", "-m", "quantum_mcp", "circuit-parity"],
                              input=json.dumps(payload).encode(), capture_output=True,
                              cwd=ROOT, timeout=60)

    def test_cli_oracle_and_negative(self):
        done = self._cli({"counts": BELL, "qubits": [0, 1]})
        self.assertEqual(done.returncode, 0)
        self.assertEqual(json.loads(done.stdout)["expectation"], 1.0)
        bad = self._cli({"counts": BELL})
        self.assertEqual(bad.returncode, 2)
        self.assertNotIn(b"Traceback", bad.stderr)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class ParityMcpTests(unittest.TestCase):
    def test_client_oracle_and_strict_boundary(self):
        args = {"counts": BELL, "qubits": [0, 1]}
        tools, err, text = asyncio.run(_call("circuit_parity", args))
        self.assertIn("circuit_parity", tools)
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["expectation"], 1.0)
        for bad in ({**args, "counts": {"00": "50", "11": 50}}, {**args, "counts": {"00": 50.0, "11": 50}},
                    {**args, "qubits": [2]}, {**args, "qubits": [True]}, {**args, "qubits": [0, 0]},
                    {**args, "qubits": []}):
            with self.subTest(args=bad):
                _, err, text = asyncio.run(_call("circuit_parity", bad))
                self.assertTrue(err)
                self.assertNotIn(str(ROOT), text)


if __name__ == "__main__":
    unittest.main()
