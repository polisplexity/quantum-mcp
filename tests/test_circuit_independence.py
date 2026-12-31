"""Chi-square independence of two qubits in a measured histogram (no circuit run)."""

import asyncio
import json
import unittest
from pathlib import Path

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

ROOT = Path(__file__).resolve().parents[1]


class IndependenceTests(unittest.TestCase):
    def test_hand_oracles(self):
        # 40/10/10/40: row and column totals 50, expected 25 each, 4 * 15^2 / 25 = 36, df 1
        r = api.circuit_independence({"00": 40, "01": 10, "10": 10, "11": 40}, 0, 1)
        self.assertAlmostEqual(r["statistic"], 36.0)
        self.assertEqual((r["degrees_of_freedom"], r["independent"]), (1, False))
        self.assertLess(r["p_value"], 1e-8)
        self.assertEqual(r["joint_counts"], {"00": 40, "01": 10, "10": 10, "11": 40})
        # Bell-like sample: expected 25, 4 * 25^2 / 25 = 100
        r = api.circuit_independence({"00": 50, "11": 50}, 1, 0)
        self.assertAlmostEqual(r["statistic"], 100.0)
        # product sample 25/25/25/25 is independent with statistic 0 and p 1
        r = api.circuit_independence({"00": 25, "01": 25, "10": 25, "11": 25}, 0, 1)
        self.assertEqual((r["statistic"], r["p_value"], r["independent"]), (0.0, 1.0, True))
        self.assertIn("circuit_independence", api.circuit_capabilities()["operations"])

    def test_symmetric_and_wider_register(self):
        c = {"000": 30, "011": 10, "101": 5, "110": 25}
        a = api.circuit_independence(c, 0, 2)
        b = api.circuit_independence(c, 2, 0)
        self.assertAlmostEqual(a["statistic"], b["statistic"])
        # qubits 0 and 2 of 3: joint (q2 q0): 000->00, 011->01, 101->11, 110->10
        self.assertEqual(a["joint_counts"], {"00": 30, "01": 10, "10": 25, "11": 5})
        # agrees with the covariance tool: zero covariance <=> zero statistic
        prod = {"00": 12, "01": 18, "10": 8, "11": 12}
        self.assertEqual(api.circuit_correlation(prod, 0, 1)["covariance"], 0.0)
        self.assertEqual(api.circuit_independence(prod, 0, 1)["statistic"], 0.0)

    def test_constant_qubit_and_reliability(self):
        r = api.circuit_independence({"00": 10, "01": 10}, 0, 1)
        self.assertEqual((r["degrees_of_freedom"], r["independent"], r["p_value"]), (0, True, 1.0))
        r = api.circuit_independence({"00": 1, "11": 1, "01": 1}, 0, 1)
        self.assertFalse(r["approximation_reliable"])

    def test_negatives(self):
        ok = {"00": 1, "11": 1}
        for counts, a, b in [(ok, 0, 0), (ok, 0, 2), (ok, -1, 1), (ok, 0, "1"), (ok, True, 1),
                             (ok, 0, 1.0), ({}, 0, 1), ({"00": "3"}, 0, 1),
                             ({"00": 1.0}, 0, 1), ({"00": -1}, 0, 1), ({"0": 1}, 0, 1),
                             ({"00": 2**31}, 0, 1), ("x", 0, 1)]:
            with self.subTest(counts=counts, a=a, b=b), self.assertRaises(ValueError):
                api.circuit_independence(counts, a, b)
        with self.assertRaises(ValueError):
            api.circuit_independence(ok, 0, 1, level="0.5")


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class IndependenceMcpTests(unittest.TestCase):
    def test_por_mcp_uso_independencia_qubits(self):
        tools, err, text = asyncio.run(_call(
            "circuit_independence", {"counts": {"00": 40, "01": 10, "10": 10, "11": 40},
                                     "qubit_a": 0, "qubit_b": 1}))
        self.assertIn("circuit_independence", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual((out["independent"], out["degrees_of_freedom"]), (False, 1))
        self.assertAlmostEqual(out["statistic"], 36.0)
        for bad in ({"counts": {"00": 1}, "qubit_a": 0, "qubit_b": 0},
                    {"counts": {"00": "3"}, "qubit_a": 0, "qubit_b": 1},
                    {"counts": {"00": 1}, "qubit_a": 0, "qubit_b": 5},
                    {"counts": {"00": 1}, "qubit_a": 0.0, "qubit_b": 1},
                    {"counts": {"00": 1}, "qubit_a": True, "qubit_b": 1}):
            with self.subTest(args=bad):
                _, err, text = asyncio.run(_call("circuit_independence", bad))
                self.assertTrue(err)
                self.assertNotIn(str(ROOT), text)


if __name__ == "__main__":
    unittest.main()
