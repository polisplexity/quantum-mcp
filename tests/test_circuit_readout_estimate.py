"""circuit_readout_estimate: readout flip rates from calibration histograms (local)."""

import asyncio
import json
import unittest
from pathlib import Path

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

ROOT = Path(__file__).resolve().parents[1]
ZEROS = {"00": 80, "01": 10, "10": 6, "11": 4}   # qubit 0 reads 1: 14/100, qubit 1: 10/100
ONES = {"11": 70, "10": 15, "01": 9, "00": 6}    # qubit 0 reads 0: 21/100, qubit 1: 15/100


class ReadoutEstimateTests(unittest.TestCase):
    def test_hand_oracle(self):
        r = api.circuit_readout_estimate(ZEROS, ONES)
        self.assertAlmostEqual(r["readout_error"], 24 / 200)
        self.assertAlmostEqual(r["readout_error_one"], 36 / 200)
        self.assertAlmostEqual(r["per_qubit"]["0"]["readout_error"], 0.14)
        self.assertAlmostEqual(r["per_qubit"]["1"]["readout_error"], 0.10)
        self.assertAlmostEqual(r["per_qubit"]["0"]["readout_error_one"], 0.21)
        self.assertAlmostEqual(r["per_qubit"]["1"]["readout_error_one"], 0.15)
        self.assertAlmostEqual(r["max_qubit_spread"], 0.06)
        low, high = r["readout_error_interval"]
        self.assertLess(low, 0.12)
        self.assertGreater(high, 0.12)
        self.assertEqual(r["correct_with"], {"readout_error": 0.12, "readout_error_one": 0.18})

    def test_perfect_readout_and_unusable_rates(self):
        r = api.circuit_readout_estimate({"000": 10}, {"111": 10})
        self.assertEqual((r["readout_error"], r["readout_error_one"]), (0.0, 0.0))
        self.assertEqual(r["readout_error_interval"][0], 0.0)
        self.assertEqual(r["max_qubit_spread"], 0.0)
        bad = api.circuit_readout_estimate({"0": 4, "1": 6}, {"1": 10})
        self.assertAlmostEqual(bad["readout_error"], 0.6)
        self.assertIsNone(bad["correct_with"])

    def test_chain_into_readout_correct_recovers_known_distribution(self):
        # True state 11; p = 0.1, q = 0.2 applied exactly to the histogram of 1000 shots.
        zeros = {"00": 810, "01": 90, "10": 90, "11": 10}
        ones = {"11": 640, "10": 160, "01": 160, "00": 40}
        est = api.circuit_readout_estimate(zeros, ones)["correct_with"]
        self.assertAlmostEqual(est["readout_error"], 0.1)
        self.assertAlmostEqual(est["readout_error_one"], 0.2)
        fixed = api.circuit_readout_correct(ones, **est)["corrected"]
        self.assertAlmostEqual(fixed["11"], 1.0)

    def test_negatives(self):
        for args in (({"00": 1}, {"1": 1}), ({"00": 1}, {"11": 1}, "0.5"),
                     ({"00": 1.0}, {"11": 1}), ({"00": True}, {"11": 1}),
                     ({}, {"11": 1}), ({"00": -1}, {"11": 1})):
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    api.circuit_readout_estimate(*args)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este intérprete")
class ReadoutEstimateMcpTests(unittest.TestCase):
    def _counts(self, gates, p, q):
        request = {"schema_version": 1, "qubits": 2, "gates": gates, "shots": 4096,
                   "seed": 5, "readout_error": p, "readout_error_one": q}
        _, err, text = asyncio.run(_call("circuit_simulate", {"request": request}))
        self.assertFalse(err, text)
        return json.loads(text)["counts"]

    def test_por_mcp_uso_estimar_lectura(self):
        zeros = self._counts([], 0.1, 0.2)
        ones = self._counts([{"gate": "x", "qubits": [0]}, {"gate": "x", "qubits": [1]}], 0.1, 0.2)
        tools, err, text = asyncio.run(
            _call("circuit_readout_estimate", {"zeros": zeros, "ones": ones}))
        self.assertIn("circuit_readout_estimate", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        # Recovers the simulated rates within the 95% interval.
        self.assertTrue(out["readout_error_interval"][0] <= 0.1 <= out["readout_error_interval"][1])
        self.assertTrue(out["readout_error_one_interval"][0] <= 0.2
                        <= out["readout_error_one_interval"][1])
        self.assertLess(out["max_qubit_spread"], 0.05)
        # The estimate feeds the correction directly and recovers the all-ones state.
        _, err, text = asyncio.run(_call("circuit_readout_correct",
                                         {"counts": ones, **out["correct_with"]}))
        self.assertFalse(err, text)
        self.assertGreater(json.loads(text)["corrected"]["11"], 0.97)
        for bad in ({"zeros": {"00": "5"}, "ones": ones}, {"zeros": {"00": 5.0}, "ones": ones},
                    {"zeros": {"0": 5}, "ones": ones}, {"zeros": zeros, "ones": ones, "level": "x"}):
            with self.subTest(args=list(bad)):
                _, err, text = asyncio.run(_call("circuit_readout_estimate", bad))
                self.assertTrue(err)
                self.assertNotIn(str(ROOT), text)


if __name__ == "__main__":
    unittest.main()
