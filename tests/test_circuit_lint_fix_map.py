"""circuit_lint fix: mapa de qubits para volver a la anchura original, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class LintFixMapUnit(unittest.TestCase):
    def test_sin_fix_no_hay_mapa(self):
        out = api.circuit_lint(_req(("x", [2]), qubits=4))
        self.assertNotIn("fixed_active", out)

    def test_nada_que_quitar_conserva_todos(self):
        out = api.circuit_lint(_req(("h", [0]), ("cx", [0, 1]), qubits=2), fix=True)
        self.assertEqual(out["fixed_active"], [0, 1])
        self.assertEqual(out["fixed_mapping"], {"0": 0, "1": 1})

    def test_circuito_vacio_o_todo_cancelado_conserva_anchura(self):
        out = api.circuit_lint(_req(("x", [1]), ("x", [1]), qubits=3), fix=True)
        self.assertEqual(out["fixed_active"], [0, 1, 2])
        self.assertEqual(out["fixed_qubits"], 3)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class LintFixMapMcp(unittest.TestCase):
    def test_mcp_lint_fix_expande_a_original_uso_lint_fix_mapa(self):
        req = _req(("x", [2]), ("cx", [2, 3]), ("x", [1]), ("x", [1]), qubits=4)
        _, err, text = asyncio.run(_call("circuit_lint", {"request": req, "fix": True}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["fixed_active"], [2, 3])
        self.assertEqual(out["fixed_mapping"], {"2": 0, "3": 1})
        self.assertEqual(out["fixed_qubits"], 2)
        original = json.loads(asyncio.run(_call("circuit_simulate", {"request": req}))[2])
        fixed = json.loads(asyncio.run(_call("circuit_simulate",
                                             {"request": out["fixed"]}))[2])
        self.assertEqual(set(original["counts"]), {"1100"})
        self.assertEqual(set(fixed["counts"]), {"11"})  # sin el mapa no coincide
        _, err2, text2 = asyncio.run(_call("circuit_expand_counts", {
            "counts": fixed["counts"], "active": out["fixed_active"], "qubits": 4}))
        self.assertFalse(err2, text2)
        self.assertEqual(json.loads(text2)["counts"], original["counts"])


if __name__ == "__main__":
    unittest.main()
