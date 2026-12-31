"""fold_hadamards pliega h y h en y (fase global pi), por MCP stdio con Aer local."""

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


def _names(out):
    return [g["gate"] for g in out["request"]["gates"]]


class FoldYDirectTests(unittest.TestCase):
    def test_h_y_h_pasa_a_y_con_verificacion(self):
        out = api.circuit_simplify(_req(("h", [0]), ("y", [0]), ("h", [0])),
                                   fold_hadamards=True, verify=True)
        self.assertEqual(_names(out), ["y"])
        self.assertEqual(out["folded"][0]["into"], "y")
        self.assertIs(out["verified"]["equivalent"], True)

    def test_regresion_x_y_z_siguen_plegando(self):
        self.assertEqual(_names(api.circuit_simplify(
            _req(("h", [0]), ("x", [0]), ("h", [0])), fold_hadamards=True)), ["z"])
        self.assertEqual(_names(api.circuit_simplify(
            _req(("h", [0]), ("z", [0]), ("h", [0])), fold_hadamards=True)), ["x"])

    def test_negativo_h_y_s_no_se_pliega_y_sin_opcion_tampoco(self):
        sin = api.circuit_simplify(_req(("h", [0]), ("y", [0]), ("s", [0])),
                                   fold_hadamards=True)
        self.assertEqual(_names(sin), ["h", "y", "s"])
        off = api.circuit_simplify(_req(("h", [0]), ("y", [0]), ("h", [0])))
        self.assertEqual(_names(off), ["h", "y", "h"])


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class FoldYMcpTests(unittest.TestCase):
    def test_recorrido_mcp_uso_fold_hadamards_y(self):
        circuit = _req(("h", [0]), ("y", [0]), ("h", [0]))
        base = _ok("circuit_simulate", {"request": circuit})
        self.assertEqual(base["counts"], {"01": 81})
        out = _ok("circuit_simplify", {"request": circuit, "fold_hadamards": True,
                                       "verify": True})
        self.assertEqual(_names(out), ["y"])
        self.assertIs(out["verified"]["equivalent"], True)
        after = _ok("circuit_simulate", {"request": out["request"]})
        self.assertEqual(after["counts"], base["counts"])


if __name__ == "__main__":
    unittest.main()
