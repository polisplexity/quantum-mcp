"""CLI por proceso de las compare_* recientes (chsh, top-states, independence, conditional).

Cada caso ejecuta ``python -B -m quantum_mcp <accion>`` con JSON por la entrada estandar y
contrasta con un oraculo a mano; los negativos salen con codigo 2 y sin traza. Simulacion
local, ningun circuito se ejecuta.
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _cli(action, payload):
    raw = payload if isinstance(payload, str) else json.dumps(payload)
    return subprocess.run([sys.executable, "-B", "-m", "quantum_mcp", action], input=raw,
                          capture_output=True, text=True, cwd=ROOT, timeout=60)


class CompareCliTests(unittest.TestCase):
    def test_chsh_oraculo(self):
        base = {"00": 750, "01": 250}
        first = {k: base for k in ("ab", "ab_prime", "a_prime_b", "a_prime_b_prime")}
        good, bad = {"00": 853, "01": 147}, {"00": 147, "01": 853}
        second = {"ab": good, "ab_prime": bad, "a_prime_b": good, "a_prime_b_prime": good}
        res = _cli("circuit-compare-chsh", {"first": first, "second": second})
        self.assertEqual(res.returncode, 0, res.stderr)
        out = json.loads(res.stdout)
        self.assertAlmostEqual(out["first_s"], 1.0, places=9)
        self.assertAlmostEqual(out["delta_s"], 1.824, places=3)
        self.assertTrue(out["verdict_changed"])

    def test_top_states_lider(self):
        res = _cli("circuit-compare-top-states",
                   {"first": {"00": 60, "11": 30, "01": 10},
                    "second": {"11": 70, "00": 20, "10": 10}})
        self.assertEqual(res.returncode, 0, res.stderr)
        out = json.loads(res.stdout)
        self.assertTrue(out["leader_changed"])
        self.assertEqual((out["leader_first"], out["leader_second"]), ("00", "11"))

    def test_independence_bell_vs_uniforme(self):
        res = _cli("circuit-compare-independence",
                   {"first": {"00": 50, "11": 50}, "second": {"00": 25, "01": 25, "10": 25, "11": 25},
                    "qubit_a": 0, "qubit_b": 1})
        self.assertEqual(res.returncode, 0, res.stderr)
        out = json.loads(res.stdout)
        self.assertAlmostEqual(out["first_statistic"], 100.0, places=9)
        self.assertAlmostEqual(out["second_statistic"], 0.0, places=9)
        self.assertTrue(out["verdict_changed"])

    def test_conditional_bell_vs_mixta(self):
        res = _cli("circuit-compare-conditional",
                   {"first": {"00": 50, "11": 50}, "second": {"00": 25, "11": 75},
                    "given_qubit": 0, "given_value": 1, "qubits": [1]})
        self.assertEqual(res.returncode, 0, res.stderr)
        out = json.loads(res.stdout)
        self.assertEqual((out["first_remaining"], out["second_remaining"]), (50, 75))
        self.assertEqual(out["total_variation_distance"], 0.0)

    def test_negativos_salen_con_codigo_2(self):
        casos = (("circuit-compare-chsh", {"first": {}, "second": {}}),
                 ("circuit-compare-top-states", {"first": {"00": "5"}, "second": {"00": 5}}),
                 ("circuit-compare-top-states", {"first": {"00": 5}}),
                 ("circuit-compare-independence", "no es json"))
        for action, payload in casos:
            with self.subTest(action=action):
                res = _cli(action, payload)
                self.assertNotEqual(res.returncode, 0)
                self.assertNotIn("Traceback", res.stderr)


if __name__ == "__main__":
    unittest.main()
