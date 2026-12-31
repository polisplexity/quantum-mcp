"""circuit_insert: inserta puertas en una posicion de un circuito, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2, **extra):
    return {**api.circuit_example(), "qubits": qubits, **extra,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _names(request):
    return [(g["gate"], g["qubits"]) for g in request["gates"]]


HX = (("h", [0]), ("x", [1]))
Z = [{"gate": "z", "qubits": [0]}]


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class InsertMcpTests(unittest.TestCase):
    def test_mcp_inserta_las_puertas_uso_circuit_insert(self):
        tools, err, text = asyncio.run(_call("circuit_insert", {
            "request": _req(*HX, seed=9), "index": 1, "gates": Z}))
        self.assertIn("circuit_insert", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(_names(out["request"]), [("h", [0]), ("z", [0]), ("x", [1])])
        self.assertEqual((out["inserted"], out["gates"]), (1, 3))
        self.assertEqual(out["request"]["seed"], 9)

    def test_mcp_rechaza_indice_y_puertas_invalidas(self):
        casos = ((3, Z), (-1, Z), (True, Z), ("0", Z), (0, [{"gate": "z", "qubits": [5]}]),
                 (0, [{"gate": "nope", "qubits": [0]}]), (0, "z"))
        for index, gates in casos:
            _, err, _ = asyncio.run(_call("circuit_insert", {
                "request": _req(*HX), "index": index, "gates": gates}))
            self.assertTrue(err, (index, gates))


class InsertUnitTests(unittest.TestCase):
    def test_indice_igual_al_numero_de_puertas_agrega_al_final(self):
        out = api.circuit_insert(_req(*HX), 2, Z)
        self.assertEqual(_names(out["request"])[-1], ("z", [0]))

    def test_lista_vacia_es_identidad(self):
        a = _req(*HX, seed=4)
        self.assertEqual(api.circuit_insert(a, 1, [])["request"], a)

    def test_insertar_y_cortar_recupera_el_circuito(self):
        a = _req(*HX)
        b = api.circuit_insert(a, 1, Z)["request"]
        left, right = api.circuit_slice(b, 0, 1)["request"], api.circuit_slice(b, 2, 3)["request"]
        self.assertEqual(api.circuit_concat(left, right)["request"], a)

    def test_no_modifica_la_entrada(self):
        a = _req(*HX)
        api.circuit_insert(a, 0, Z)
        self.assertEqual(_names(a), [(g, list(q)) for g, q in HX])

    def test_rechaza_entradas_invalidas(self):
        a = _req(*HX)
        for index in (3, -1, True, 1.0, "0", None):
            with self.assertRaises(ValueError):
                api.circuit_insert(a, index, Z)
        for gates in ("z", None, [1], [{"gate": "z", "qubits": [9]}],
                      [{"gate": "cx", "qubits": [0]}]):
            with self.assertRaises(ValueError):
                api.circuit_insert(a, 0, gates)


if __name__ == "__main__":
    unittest.main()
