"""Marginal y paridad Z de un histograma ya medido (circuit_marginal), sin ejecutar circuitos.

Oráculos a mano: Bell 00:50,11:50 -> qubit 0 da 0:.5,1:.5 (esperanza 0) y la paridad de ambos
qubits es +1. 001:3,110:1 con qubits [2,0] (cadena = bit2 bit0): 001->"01", 110->"10".
"""

import asyncio
import importlib.util
import json
import sys
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client, ROOT


class MarginalTests(unittest.TestCase):
    def test_bell_oracle(self):
        bell = {"00": 50, "11": 50}
        one = api.circuit_marginal(bell, [0])
        self.assertEqual(one["marginal"], {"0": 0.5, "1": 0.5})
        self.assertEqual(one["parity_expectation"], 0.0)
        both = api.circuit_marginal(bell, [1, 0])
        self.assertEqual(both["marginal"], {"00": 0.5, "11": 0.5})
        self.assertEqual(both["parity_expectation"], 1.0)
        self.assertEqual(both["total"], 100)

    def test_bit_order_qubit_zero_right(self):
        r = api.circuit_marginal({"001": 3, "110": 1}, [0, 2])
        self.assertEqual(r["qubits"], [2, 0])
        self.assertEqual(r["marginal"], {"01": 0.75, "10": 0.25})
        self.assertEqual(r["parity_expectation"], -1.0)
        self.assertEqual(api.circuit_marginal({"001": 3, "110": 1}, [0])["marginal"],
                         {"0": 0.25, "1": 0.75})

    def test_odd_parity_state(self):
        # X(0) solo: estado 01 siempre -> Z0 = -1, Z1 = +1, Z1Z0 = -1
        h = {"01": 10}
        self.assertEqual(api.circuit_marginal(h, [0])["parity_expectation"], -1.0)
        self.assertEqual(api.circuit_marginal(h, [1])["parity_expectation"], 1.0)
        self.assertEqual(api.circuit_marginal(h, [0, 1])["parity_expectation"], -1.0)

    def test_invalid_inputs(self):
        h = {"00": 1, "11": 1}
        for qubits in ([], [2], [-1], [0, 0], [0, 1, 0], [True], [0.0], "0", (0,), None):
            with self.subTest(qubits=qubits), self.assertRaises(ValueError):
                api.circuit_marginal(h, qubits)
        for bad in ({}, {"00": 0}, {"0a": 1}, {"00": 1.0}, {"00": 1, "0": 1}, [("00", 1)]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                api.circuit_marginal(bad, [0])

    def test_input_not_mutated_and_announced(self):
        h = {"10": 2, "01": 1}
        api.circuit_marginal(h, [1])
        self.assertEqual(h, {"10": 2, "01": 1})
        self.assertIn("circuit_marginal", api.circuit_capabilities()["operations"])


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio (pywin32) en este intérprete")
class MarginalMcpTests(unittest.TestCase):
    def test_client_gets_oracle_and_listing(self):
        tools, err, text = asyncio.run(_call("circuit_marginal", {
            "counts": {"00": 50, "11": 50}, "qubits": [1, 0]}))
        self.assertIn("circuit_marginal", tools)
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["parity_expectation"], 1.0)

    def test_client_invalid_rejected_without_paths(self):
        _, err, text = asyncio.run(_call("circuit_marginal", {
            "counts": {"00": 1}, "qubits": [5]}))
        self.assertTrue(err)
        self.assertNotIn(ROOT, text)


if __name__ == "__main__":
    unittest.main()
