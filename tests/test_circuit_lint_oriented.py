"""circuit_lint fix con directed_map: entrega el saneado ya orientado cuando solo hay cx invertidas."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


# x(2) x(2) se cancelan (q2 queda ociosa); el saneado es h(0), cx(0,1) en 2 qubits.
GATES = (("x", [2]), ("x", [2]), ("h", [0]), ("cx", [0, 1]))


class LintOrientedUnit(unittest.TestCase):
    def test_solo_invertidas_devuelve_oriented_equivalente(self):
        req = _req(*GATES, qubits=3)
        out = api.circuit_lint(req, fix=True, directed_map=[[1, 0]])
        coupling = out["fixed_remaining"]["coupling"]
        self.assertEqual(coupling["fix"], "circuit_orient_cx")
        self.assertEqual(coupling["flipped_gates"], 1)
        oriented = coupling["oriented"]
        self.assertTrue(api.circuit_directed_check(oriented, [[1, 0]])["compatible"])
        self.assertTrue(api.circuit_equivalent(out["fixed"], oriented)["equivalent"])

    def test_ya_compatible_no_agrega_oriented(self):
        out = api.circuit_lint(_req(*GATES, qubits=3), fix=True, directed_map=[[0, 1]])
        coupling = out["fixed_remaining"]["coupling"]
        self.assertTrue(coupling["compatible"])
        self.assertNotIn("oriented", coupling)

    def test_ausente_no_agrega_oriented(self):
        req = _req(("h", [0]), ("cx", [0, 2]), qubits=3)
        out = api.circuit_lint(req, fix=True, directed_map=[[0, 1], [1, 2]])
        coupling = out["fixed_remaining"]["coupling"]
        self.assertEqual(coupling["fix"], "circuit_route")
        self.assertNotIn("oriented", coupling)


class LintRoutedUnit(unittest.TestCase):
    def test_ausente_devuelve_routed_equivalente(self):
        req = _req(("h", [0]), ("h", [1]), ("cx", [0, 2]), qubits=3)
        out = api.circuit_lint(req, fix=True, directed_map=[[0, 1], [1, 2]])
        coupling = out["fixed_remaining"]["coupling"]
        self.assertEqual(coupling["fix"], "circuit_route")
        self.assertEqual(coupling["swaps_inserted"], 2)
        self.assertTrue(api.circuit_coupling_check(
            coupling["routed"], coupling_map=[[0, 1], [1, 2]])["compatible"])
        self.assertTrue(api.circuit_equivalent(out["fixed"], coupling["routed"])["equivalent"])

    def test_inalcanzable_deja_solo_la_pista(self):
        req = _req(("h", [1]), ("h", [2]), ("cx", [0, 3]), qubits=4)
        out = api.circuit_lint(req, fix=True, directed_map=[[0, 1], [2, 3]])
        coupling = out["fixed_remaining"]["coupling"]
        self.assertEqual(coupling["fix"], "circuit_route")
        self.assertNotIn("routed", coupling)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class LintRoutedMcp(unittest.TestCase):
    def test_mcp_lint_fix_entrega_routed_uso_lint_ruteado(self):
        req = _req(("h", [0]), ("h", [1]), ("cx", [0, 2]), qubits=3)
        _, err, text = asyncio.run(_call("circuit_lint", {
            "request": req, "fix": True, "directed_map": [[0, 1], [1, 2]]}))
        self.assertFalse(err, text)
        coupling = json.loads(text)["fixed_remaining"]["coupling"]
        self.assertEqual(coupling["swaps_inserted"], 2)
        # coincide con circuit_route aparte y sale compatible con el mapa, por MCP
        _, err2, text2 = asyncio.run(_call("circuit_route", {
            "request": json.loads(text)["fixed"], "coupling_map": [[0, 1], [1, 2]]}))
        self.assertFalse(err2, text2)
        self.assertEqual(json.loads(text2)["request"], coupling["routed"])
        self.assertTrue(json.loads(text2)["compatible_after"])


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class LintOrientedMcp(unittest.TestCase):
    def test_mcp_lint_fix_entrega_oriented_uso_lint_orientado(self):
        req = _req(*GATES, qubits=3)
        _, err, text = asyncio.run(_call("circuit_lint", {
            "request": req, "fix": True, "directed_map": [[1, 0]]}))
        self.assertFalse(err, text)
        out = json.loads(text)
        coupling = out["fixed_remaining"]["coupling"]
        self.assertEqual(coupling["flipped_gates"], 1)
        # coincide con circuit_orient_cx llamado aparte sobre el saneado
        _, err2, text2 = asyncio.run(_call("circuit_orient_cx", {
            "request": out["fixed"], "directed_map": out["fixed_remaining"]["fixed_directed_map"]}))
        self.assertFalse(err2, text2)
        self.assertEqual(json.loads(text2)["request"], coupling["oriented"])
        # y el circuito orientado sale compatible con el mapa, por MCP
        _, err3, text3 = asyncio.run(_call("circuit_directed_check", {
            "request": coupling["oriented"], "directed_map": [[1, 0]]}))
        self.assertFalse(err3, text3)
        self.assertTrue(json.loads(text3)["compatible"])


if __name__ == "__main__":
    unittest.main()
