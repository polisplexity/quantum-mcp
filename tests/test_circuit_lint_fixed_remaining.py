"""circuit_lint fix + basis/directed_map: lo que queda tras sanear, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


# x(0) x(0) se cancelan: el saneado conserva los qubits 2 y 3 como 0 y 1.
GATES = (("x", [0]), ("x", [0]), ("h", [2]), ("cx", [3, 2]))


class FixedRemainingUnit(unittest.TestCase):
    def test_sin_fix_no_hay_remanente(self):
        out = api.circuit_lint(_req(*GATES, qubits=4), basis=["x", "cx"])
        self.assertNotIn("fixed_remaining", out)

    def test_fix_sin_basis_ni_mapa_no_hay_remanente(self):
        out = api.circuit_lint(_req(*GATES, qubits=4), fix=True)
        self.assertNotIn("fixed_remaining", out)

    def test_remanente_renumera_el_mapa_y_reevalua_base(self):
        out = api.circuit_lint(_req(*GATES, qubits=4), fix=True, basis=["x", "cx"],
                               directed_map=[[2, 3], [0, 1]])
        self.assertEqual(out["fixed_active"], [2, 3])
        rest = out["fixed_remaining"]
        self.assertEqual(rest["fixed_directed_map"], [[0, 1]])
        self.assertEqual(rest["coupling"]["counts"]["reversed"], 1)  # cx(1,0) frente a [0,1]
        self.assertEqual(rest["coupling"]["fix"], "circuit_orient_cx")
        self.assertEqual(rest["outside_basis"]["outside_counts"], {"h": 1})

    def test_ningun_par_sobrevive_todo_es_ausente(self):
        out = api.circuit_lint(_req(*GATES, qubits=4), fix=True, directed_map=[[0, 1]])
        rest = out["fixed_remaining"]
        self.assertEqual(rest["fixed_directed_map"], [])
        self.assertEqual(rest["coupling"]["counts"]["absent"], 1)
        self.assertFalse(rest["coupling"]["compatible"])
        self.assertEqual(rest["coupling"]["fix"], "circuit_route")
        self.assertNotIn("outside_basis", rest)

    def test_circuito_ya_compatible(self):
        out = api.circuit_lint(_req(("x", [1]), ("cx", [1, 3]), qubits=4), fix=True,
                               basis=["x", "cx"], directed_map=[[1, 3]])
        rest = out["fixed_remaining"]
        self.assertTrue(rest["coupling"]["compatible"])
        self.assertEqual(rest["outside_basis"]["gates"], [])

    def test_basis_invalida_sigue_rechazada(self):
        with self.assertRaises(ValueError):
            api.circuit_lint(_req(*GATES, qubits=4), fix=True, basis=[])


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class FixedRemainingMcp(unittest.TestCase):
    def test_mcp_remanente_tras_fix_uso_lint_fix_remanente(self):
        req = _req(*GATES, qubits=4)
        _, err, text = asyncio.run(_call("circuit_lint", {
            "request": req, "fix": True, "basis": ["x", "cx"],
            "directed_map": [[2, 3]]}))
        self.assertFalse(err, text)
        out = json.loads(text)
        codes = {f["code"] for f in out["findings"]}
        self.assertEqual(codes, {"outside_basis", "coupling_violation", "idle_qubit",
                                 "removable_gates"})
        rest = out["fixed_remaining"]
        self.assertEqual(rest["fixed_directed_map"], [[0, 1]])
        self.assertEqual(rest["coupling"]["counts"]["reversed"], 1)
        self.assertEqual(rest["outside_basis"]["outside_counts"], {"h": 1})
        # el circuito saneado, en su numeracion, es el que se comprueba despues
        _, err2, text2 = asyncio.run(_call("circuit_directed_check", {
            "request": out["fixed"], "directed_map": rest["fixed_directed_map"]}))
        self.assertFalse(err2, text2)
        self.assertEqual(json.loads(text2)["counts"], rest["coupling"]["counts"])
        # error explicito por MCP con basis invalida
        _, err3, _ = asyncio.run(_call("circuit_lint", {"request": req, "fix": True,
                                                       "basis": []}))
        self.assertTrue(err3)


if __name__ == "__main__":
    unittest.main()
