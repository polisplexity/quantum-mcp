"""circuit_readout_estimate_mixed: readout flip rates from one mixed calibration (local)."""

import asyncio
import json
import unittest
from pathlib import Path

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

ROOT = Path(__file__).resolve().parents[1]
# Prepared "10" (qubit 1 = 1, qubit 0 = 0), 100 shots, hand counted.
COUNTS = {"10": 70, "11": 12, "00": 15, "01": 3}
# Qubit 0 (prepared 0) reads 1 in 11 and 01: 12 + 3 = 15/100 -> p = 0.15
# Qubit 1 (prepared 1) reads 0 in 00 and 01: 15 + 3 = 18/100 -> q = 0.18


class ReadoutMixedTests(unittest.TestCase):
    def test_hand_oracle(self):
        r = api.circuit_readout_estimate_mixed(COUNTS, "10")
        self.assertAlmostEqual(r["readout_error"], 0.15)
        self.assertAlmostEqual(r["readout_error_one"], 0.18)
        self.assertEqual((r["qubits_prepared_zero"], r["qubits_prepared_one"]), (1, 1))
        self.assertLess(r["readout_error_interval"][0], 0.15)
        self.assertGreater(r["readout_error_interval"][1], 0.15)
        self.assertEqual(r["correct_with"], {"readout_error": 0.15, "readout_error_one": 0.18})

    def test_pools_qubits_prepared_in_the_same_state(self):
        # Prepared "100": qubits 0 and 1 are zeros, qubit 2 is one. 10 shots.
        counts = {"100": 5, "101": 1, "110": 1, "000": 2, "011": 1}
        r = api.circuit_readout_estimate_mixed(counts, "100")
        # zeros: qubit0 reads 1 in 101, 011 -> 2; qubit1 reads 1 in 110, 011 -> 2; 4 of 20
        self.assertAlmostEqual(r["readout_error"], 4 / 20)
        # one: qubit 2 reads 0 in 000, 011 -> 3 of 10
        self.assertAlmostEqual(r["readout_error_one"], 3 / 10)

    def test_perfect_zero_rate_has_zero_lower_bound(self):
        r = api.circuit_readout_estimate_mixed({"10": 80, "00": 20}, "10")
        self.assertEqual((r["readout_error"], r["readout_error_one"]), (0.0, 0.2))
        self.assertEqual(r["readout_error_interval"][0], 0.0)

    def test_unusable_rate_gives_no_correction(self):
        r = api.circuit_readout_estimate_mixed({"00": 10}, "10")
        self.assertAlmostEqual(r["readout_error_one"], 1.0)
        self.assertIsNone(r["correct_with"])

    def test_negatives(self):
        for args in (({"10": 1}, "1"), ({"10": 1}, "11"), ({"10": 1}, "00"),
                     ({"10": 1}, "1x"), ({"10": 1}, 10), ({"10": 1.0}, "10"),
                     ({"10": True}, "10"), ({}, "10"), ({"10": 1}, "10", "0.5")):
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    api.circuit_readout_estimate_mixed(*args)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este intérprete")
class ReadoutMixedMcpTests(unittest.TestCase):
    def test_por_mcp_uso_estimar_lectura_mixta(self):
        request = {"schema_version": 1, "qubits": 2,
                   "gates": [{"gate": "x", "qubits": [1]}], "shots": 4096, "seed": 5,
                   "readout_error": 0.1, "readout_error_one": 0.2}
        _, err, text = asyncio.run(_call("circuit_simulate", {"request": request}))
        self.assertFalse(err, text)
        counts = json.loads(text)["counts"]
        tools, err, text = asyncio.run(
            _call("circuit_readout_estimate_mixed", {"counts": counts, "prepared": "10"}))
        self.assertIn("circuit_readout_estimate_mixed", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertTrue(out["readout_error_interval"][0] <= 0.1 <= out["readout_error_interval"][1])
        self.assertTrue(out["readout_error_one_interval"][0] <= 0.2
                        <= out["readout_error_one_interval"][1])
        for bad in ({"counts": {"10": "5"}, "prepared": "10"},
                    {"counts": {"10": 5.0}, "prepared": "10"},
                    {"counts": counts, "prepared": "11"}, {"counts": counts, "prepared": "1"},
                    {"counts": counts, "prepared": "10", "level": "x"}):
            with self.subTest(args=list(bad)):
                _, err, text = asyncio.run(_call("circuit_readout_estimate_mixed", bad))
                self.assertTrue(err)
                self.assertNotIn(str(ROOT), text)


if __name__ == "__main__":
    unittest.main()
