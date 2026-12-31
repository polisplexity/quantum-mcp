"""circuit_exact_marginal: distribucion ideal exacta de un subconjunto de qubits."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


BELL_REQ = _req(("h", [0]), ("cx", [0, 1]))


class ExactMarginalApiTests(unittest.TestCase):
    def test_bell_un_qubit_y_dos(self):
        out = api.circuit_exact_marginal(BELL_REQ, [1])
        self.assertEqual(out["marginal"], {"0": 0.5, "1": 0.5})
        self.assertAlmostEqual(out["parity_expectation"], 0.0, places=9)
        both = api.circuit_exact_marginal(BELL_REQ, [0, 1])
        self.assertEqual(both["marginal"], {"00": 0.5, "11": 0.5})
        self.assertAlmostEqual(both["parity_expectation"], 1.0, places=9)

    def test_orden_descendente_y_q0_a_la_derecha(self):
        req = _req(("x", [0]), qubits=3)
        out = api.circuit_exact_marginal(req, [0, 2])
        self.assertEqual(out["qubits"], [2, 0])
        self.assertEqual(out["marginal"], {"01": 1.0})
        self.assertAlmostEqual(out["parity_expectation"], -1.0, places=9)

    def test_invalidos(self):
        for bad in ([], [0, 0], [2], [-1], [True], [0.0], "0", [0, 1, 1]):
            with self.assertRaises(ValueError):
                api.circuit_exact_marginal(BELL_REQ, bad)

    def test_anunciada(self):
        self.assertIn("circuit_exact_marginal", json.dumps(api.circuit_capabilities()))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class ExactMarginalMcpTests(unittest.TestCase):
    def test_uso_marginal_exacta(self):
        tools, err, text = asyncio.run(_call("circuit_exact_marginal", {
            "request": BELL_REQ, "qubits": [1]}))
        self.assertFalse(err, text)
        self.assertIn("circuit_exact_marginal", tools)
        out = json.loads(text)
        self.assertEqual(out["marginal"], {"0": 0.5, "1": 0.5})
        _, err, _ = asyncio.run(_call("circuit_exact_marginal", {
            "request": BELL_REQ, "qubits": [5]}))
        self.assertTrue(err)
        _, err, _ = asyncio.run(_call("circuit_exact_marginal", {
            "request": BELL_REQ, "qubits": ["1"]}))
        self.assertTrue(err)
