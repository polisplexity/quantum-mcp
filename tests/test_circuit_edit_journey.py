"""Recorrido de edicion y simulacion por MCP stdio con Aer local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates):
    return {**api.circuit_example(), "qubits": 2, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class EditJourneyTests(unittest.TestCase):
    def test_recorrido_quitar_y_reinsertar_cambia_el_resultado(self):
        circuit = _req(("x", [1]), ("cx", [1, 0]))
        full = _ok("circuit_simulate", {"request": circuit})
        self.assertEqual(full["counts"], {"11": 81})
        removed = _ok("circuit_remove_gate", {"request": circuit, "index": 1})
        self.assertEqual(removed["removed"]["gate"], "cx")
        short = _ok("circuit_simulate", {"request": removed["request"]})
        self.assertEqual(short["counts"], {"10": 81})
        back = _ok("circuit_insert", {"request": removed["request"], "index": 1,
                                      "gates": [removed["removed"]]})
        self.assertEqual(back["request"]["gates"], circuit["gates"])
        again = _ok("circuit_simulate", {"request": back["request"]})
        self.assertEqual(again["counts"], {"11": 81})
        self.assertEqual(again["input_sha256"], full["input_sha256"])

    def test_recorrido_rechaza_indice_booleano_y_fuera_de_rango(self):
        circuit = _req(("x", [1]), ("cx", [1, 0]))
        _, err_bool, _ = asyncio.run(_call("circuit_remove_gate",
                                           {"request": circuit, "index": True}))
        _, err_range, _ = asyncio.run(_call("circuit_remove_gate",
                                            {"request": circuit, "index": 2}))
        self.assertTrue(err_bool)
        self.assertTrue(err_range)


if __name__ == "__main__":
    unittest.main()
