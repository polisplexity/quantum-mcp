"""circuit_postselect: resultado exacto al quedarse con las lecturas de un qubit."""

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


class PostselectApiTests(unittest.TestCase):
    def test_bell_correlacion_total(self):
        out = api.circuit_postselect(BELL_REQ, 0, 1)
        self.assertAlmostEqual(out["probability"], 0.5, places=9)
        self.assertEqual(out["conditional"], {"11": 1.0})
        self.assertEqual(out["other_qubits"], [
            {"qubit": 1, "probability_one": 1.0, "deterministic": True}])

    def test_independiente_no_cambia(self):
        req = _req(("h", [0]), ("h", [1]))
        out = api.circuit_postselect(req, 1, 0)
        self.assertAlmostEqual(out["probability"], 0.5, places=9)
        self.assertAlmostEqual(out["other_qubits"][0]["probability_one"], 0.5, places=9)
        self.assertFalse(out["other_qubits"][0]["deterministic"])

    def test_orden_de_bits_q0_a_la_derecha(self):
        req = _req(("x", [0]))
        out = api.circuit_postselect(req, 0, 1)
        self.assertEqual(out["conditional"], {"01": 1.0})
        self.assertAlmostEqual(out["other_qubits"][0]["probability_one"], 0.0)

    def test_evento_imposible_e_invalidos(self):
        with self.assertRaises(ValueError):
            api.circuit_postselect(_req(("x", [0])), 0, 0)
        for q, v in ((2, 0), (-1, 0), (0, 2), (True, 0), (0, True), (0.0, 0)):
            with self.assertRaises(ValueError):
                api.circuit_postselect(BELL_REQ, q, v)

    def test_anunciada(self):
        self.assertIn("circuit_postselect", json.dumps(api.circuit_capabilities()))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class PostselectMcpTests(unittest.TestCase):
    def test_uso_condicionar_lectura(self):
        tools, err, text = asyncio.run(_call("circuit_postselect", {
            "request": BELL_REQ, "qubit": 0, "value": 1}))
        self.assertFalse(err, text)
        self.assertIn("circuit_postselect", tools)
        out = json.loads(text)
        self.assertAlmostEqual(out["probability"], 0.5, places=9)
        self.assertEqual(out["conditional"], {"11": 1.0})
        _, err, text = asyncio.run(_call("circuit_postselect", {
            "request": _req(("x", [0])), "qubit": 0, "value": 0}))
        self.assertTrue(err)
        _, err, text = asyncio.run(_call("circuit_postselect", {
            "request": BELL_REQ, "qubit": "0", "value": 1}))
        self.assertTrue(err)
