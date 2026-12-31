"""circuit_correlation: correlacion Z de dos qubits desde conteos ya medidos (sin circuito).

Oraculos a mano. Bell 00:50,11:50 -> <ZaZb>=1, <Za>=<Zb>=0, cov=1. Independiente uniforme
(25 cada estado) -> cov=0. Tres qubits 000:10,011:30,101:20,110:40 con a=0, b=2 (q0 a la derecha):
estados "ba" 00:10, 01:30, 11:20, 10:40 -> <Za>=0, <Zb>=-0.2, <ZaZb>=-0.4, cov=-0.4.
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

from quantum_mcp import circuit_api as api

ROOT = Path(__file__).resolve().parents[1]
THREE = {"000": 10, "011": 30, "101": 20, "110": 40}


class CorrelationTests(unittest.TestCase):
    def test_bell_is_fully_correlated(self):
        r = api.circuit_correlation({"00": 50, "11": 50}, 0, 1)
        self.assertEqual((r["expectation_a"], r["expectation_b"]), (0.0, 0.0))
        self.assertEqual((r["expectation_product"], r["covariance"]), (1.0, 1.0))
        self.assertEqual(r["joint"], {"00": 0.5, "01": 0.0, "10": 0.0, "11": 0.5})

    def test_independent_sample_has_zero_covariance(self):
        r = api.circuit_correlation({"00": 25, "01": 25, "10": 25, "11": 25}, 0, 1)
        self.assertEqual((r["expectation_product"], r["covariance"]), (0.0, 0.0))

    def test_three_qubit_oracle_and_symmetry(self):
        r = api.circuit_correlation(THREE, 0, 2)
        self.assertEqual((r["expectation_a"], r["expectation_b"]), (0.0, -0.2))
        self.assertEqual((r["expectation_product"], r["covariance"]), (-0.4, -0.4))
        self.assertEqual(r["joint"], {"00": 0.1, "01": 0.3, "10": 0.4, "11": 0.2})
        s = api.circuit_correlation(THREE, 2, 0)  # intercambiar a y b: mismas cifras cruzadas
        self.assertEqual((s["expectation_a"], s["expectation_b"]), (-0.2, 0.0))
        self.assertEqual(s["covariance"], -0.4)

    def test_negatives(self):
        bell = {"00": 50, "11": 50}
        for a, b in ((0, 0), (0, 2), (-1, 1), (True, 1), (0, 1.0), (0, "1")):
            with self.assertRaises(ValueError, msg=(a, b)):
                api.circuit_correlation(bell, a, b)
        for bad in ({"00": "50"}, {"00": 1.0}, {"00": -1}, {}, {"0": 1, "11": 1}):
            with self.assertRaises(ValueError, msg=bad):
                api.circuit_correlation(bad, 0, 1)

    def test_advertised(self):
        self.assertIn("circuit_correlation", api.circuit_capabilities()["operations"])


class CorrelationCliTests(unittest.TestCase):
    def _cli(self, payload):
        return subprocess.run([sys.executable, "-B", "-m", "quantum_mcp", "circuit-correlation"],
                              input=json.dumps(payload).encode(), capture_output=True,
                              cwd=ROOT, timeout=60)

    def test_cli_oracle_and_negative(self):
        done = self._cli({"counts": {"00": 50, "11": 50}, "qubit_a": 0, "qubit_b": 1})
        self.assertEqual(done.returncode, 0)
        self.assertEqual(json.loads(done.stdout)["covariance"], 1.0)
        bad = self._cli({"counts": {"00": 50, "11": 50}, "qubit_a": 0, "qubit_b": 0})
        self.assertEqual((bad.returncode, bad.stdout), (2, b""))


if __name__ == "__main__":
    unittest.main()
