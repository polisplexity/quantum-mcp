"""circuit_find_gates: localiza por indice las puertas de un circuito, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2, **extra):
    return {**api.circuit_example(), "qubits": qubits, **extra,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


HZX = (("h", [0]), ("z", [0]), ("x", [1]), ("cx", [0, 1]))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class FindMcpTests(unittest.TestCase):
    def test_mcp_localiza_las_puertas_uso_circuit_find_gates(self):
        tools, err, text = asyncio.run(_call("circuit_find_gates", {
            "request": _req(*HZX), "gates": ["x", "cx"], "qubits": [1]}))
        self.assertIn("circuit_find_gates", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual([m["index"] for m in out["matches"]], [2, 3])
        self.assertEqual((out["count"], out["gates_total"]), (2, 4))

    def test_mcp_rechaza_filtros_invalidos(self):
        malos = [{"gates": ["nope"]}, {"gates": "x"}, {"gates": [1]}, {"qubits": [2]},
                 {"qubits": [-1]}, {"qubits": [True]}, {"qubits": ["0"]}, {"qubits": 0}]
        for extra in malos:
            _, err, _ = asyncio.run(_call("circuit_find_gates", {
                "request": _req(*HZX), **extra}))
            self.assertTrue(err, extra)


class FindUnitTests(unittest.TestCase):
    def test_sin_filtros_lista_todo_y_los_filtros_se_combinan_con_y(self):
        a = _req(*HZX)
        self.assertEqual([m["index"] for m in api.circuit_find_gates(a)["matches"]], [0, 1, 2, 3])
        self.assertEqual([m["index"] for m in api.circuit_find_gates(a, ["h", "z"])["matches"]],
                         [0, 1])
        self.assertEqual([m["index"] for m in api.circuit_find_gates(a, None, [1])["matches"]],
                         [2, 3])
        self.assertEqual(api.circuit_find_gates(a, ["h"], [1])["matches"], [])
        self.assertEqual(api.circuit_find_gates(a, [], None)["count"], 0)

    def test_el_indice_sirve_para_editar_y_la_entrada_no_cambia(self):
        a = _req(*HZX)
        before = json.dumps(a)
        index = api.circuit_find_gates(a, ["cx"])["matches"][0]["index"]
        out = api.circuit_replace_gate(a, index, {"gate": "cz", "qubits": [0, 1]})
        self.assertEqual(out["replaced"], {"gate": "cx", "qubits": [0, 1]})
        self.assertEqual(json.dumps(a), before)

    def test_circuito_vacio_da_cero_coincidencias(self):
        out = api.circuit_find_gates(_req())
        self.assertEqual((out["matches"], out["count"], out["gates_total"]), ([], 0, 0))

    def test_anunciada_en_capabilities(self):
        self.assertIn("circuit_find_gates", json.dumps(api.circuit_capabilities()))


if __name__ == "__main__":
    unittest.main()
