"""circuit_deterministic_qubits: que qubits terminan siempre con el mismo valor."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class DeterministicQubitsApiTests(unittest.TestCase):
    def test_h_en_0_y_x_en_1(self):
        out = api.circuit_deterministic_qubits(_req(("h", [0]), ("x", [1])))
        self.assertEqual(out["known_bits"], "1?")  # qubit 0 a la derecha
        self.assertEqual(out["deterministic"], [1])
        self.assertEqual(out["random"], [0])
        self.assertEqual(out["per_qubit"][0]["probability_one"], 0.5)
        self.assertIsNone(out["per_qubit"][0]["value"])
        self.assertEqual(out["per_qubit"][1]["value"], 1)

    def test_bell_todo_aleatorio(self):
        out = api.circuit_deterministic_qubits(_req(("h", [0]), ("cx", [0, 1])))
        self.assertEqual(out["known_bits"], "??")
        self.assertEqual(out["deterministic"], [])

    def test_resultado_conocido_tres_qubits(self):
        out = api.circuit_deterministic_qubits(_req(("x", [0]), ("x", [2]), qubits=3))
        self.assertEqual(out["known_bits"], "101")
        self.assertEqual(out["random"], [])

    def test_h_dos_veces_vuelve_a_cero(self):
        out = api.circuit_deterministic_qubits(_req(("h", [0]), ("h", [0]), ("x", [1])))
        self.assertEqual(out["known_bits"], "10")  # H H = I, ruido numerico no engana

    def test_circuito_invalido_rechazado(self):
        with self.assertRaises(ValueError):
            api.circuit_deterministic_qubits(_req(("h", [5])))

    def test_anunciada(self):
        self.assertIn("circuit_deterministic_qubits", json.dumps(api.circuit_capabilities()))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class DeterministicQubitsMcpTests(unittest.TestCase):
    def test_uso_qubits_deterministas(self):
        _, err, text = asyncio.run(_call("circuit_deterministic_qubits", {
            "request": _req(("h", [0]), ("x", [1]))}))
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["known_bits"], "1?")
        _, err, _ = asyncio.run(_call("circuit_deterministic_qubits", {
            "request": _req(("h", [5]))}))
        self.assertTrue(err)
