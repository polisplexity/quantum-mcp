"""circuit_directed_check: diagnostica todos los cx frente a un mapa dirigido, sin reescribir."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


CIRCUIT = _req(("h", [0]), ("cx", [0, 1]), ("cx", [2, 1]), ("cx", [0, 2]), ("cz", [1, 0]),
               ("ccx", [0, 1, 2]))
MAP = [[0, 1], [1, 2]]


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class DirectedCheckMcpTests(unittest.TestCase):
    def test_mcp_diagnostico_completo_uso_revisar_mapa_dirigido(self):
        tools, err, text = asyncio.run(_call("circuit_directed_check", {
            "request": CIRCUIT, "directed_map": MAP}))
        self.assertIn("circuit_directed_check", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        # antes: circuit_orient_cx paraba en el primer cx ausente; aqui salen todos de una vez
        self.assertEqual([(r["index"], r["status"]) for r in out["gates"]],
                         [(1, "ok"), (2, "reversed"), (3, "absent"), (4, "ok"),
                          (5, "unsupported")])
        self.assertEqual(out["counts"], {"ok": 2, "reversed": 1, "absent": 1, "unsupported": 1})
        self.assertFalse(out["compatible"])
        self.assertEqual(out["fix"], "circuit_route")
        # el mismo circuito con orient_cx por MCP si falla en el primer problema
        _, err, _ = asyncio.run(_call("circuit_orient_cx", {
            "request": CIRCUIT, "directed_map": MAP}))
        self.assertTrue(err)

    def test_mcp_rechaza_mapa_invalido(self):
        for bad in ([], [[0, 0]], [[0, 5]], [[0, "1"]]):
            _, err, _ = asyncio.run(_call("circuit_directed_check", {
                "request": CIRCUIT, "directed_map": bad}))
            self.assertTrue(err, bad)


class DirectedCheckUnitTests(unittest.TestCase):
    def test_compatible_y_sin_arreglo(self):
        out = api.circuit_directed_check(_req(("h", [0]), ("cx", [0, 1]), ("swap", [2, 1])), MAP)
        self.assertTrue(out["compatible"])
        self.assertIsNone(out["fix"])

    def test_solo_invertidos_apuntan_a_orient_cx_y_se_arreglan(self):
        req = _req(("cx", [1, 0]), ("cx", [2, 1]))
        out = api.circuit_directed_check(req, MAP)
        self.assertEqual(out["counts"]["reversed"], 2)
        self.assertEqual(out["fix"], "circuit_orient_cx")
        fixed = api.circuit_orient_cx(req, MAP)["request"]
        self.assertTrue(api.circuit_directed_check(fixed, MAP)["compatible"])

    def test_ccx_sin_ausentes_sugiere_decompose(self):
        out = api.circuit_directed_check(_req(("ccx", [0, 1, 2])), MAP)
        self.assertEqual(out["fix"], "circuit_decompose")

    def test_no_modifica_la_entrada(self):
        before = json.dumps(CIRCUIT, sort_keys=True)
        api.circuit_directed_check(CIRCUIT, MAP)
        self.assertEqual(json.dumps(CIRCUIT, sort_keys=True), before)

    def test_mapa_invalido(self):
        for bad in ([], [[0, 0]], [[0, 3]], [[0, True]], "01", [[0, 1, 2]], [[0, 1]] * 29):
            with self.assertRaises(ValueError, msg=repr(bad)):
                api.circuit_directed_check(CIRCUIT, bad)

    def test_declarada_en_capacidades(self):
        self.assertIn("circuit_directed_check", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
