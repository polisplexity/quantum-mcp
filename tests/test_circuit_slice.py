"""circuit_slice: extrae un tramo de puertas de un circuito, local."""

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


ABC = (("h", [0]), ("cx", [0, 1]), ("x", [1]))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class SliceMcpTests(unittest.TestCase):
    def test_mcp_extrae_el_tramo_uso_circuit_slice(self):
        tools, err, text = asyncio.run(_call("circuit_slice", {
            "request": _req(*ABC, seed=9), "start": 1, "stop": 3}))
        self.assertIn("circuit_slice", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(_names(out["request"]), [("cx", [0, 1]), ("x", [1])])
        self.assertEqual((out["gates"], out["gates_total"]), (2, 3))
        self.assertEqual(out["request"]["seed"], 9)

    def test_mcp_rechaza_limites_invalidos(self):
        for start, stop in ((2, 1), (0, 4), (-1, 2), (True, 2), ("0", 2), (0, 2.0)):
            _, err, _ = asyncio.run(_call("circuit_slice", {
                "request": _req(*ABC), "start": start, "stop": stop}))
            self.assertTrue(err, (start, stop))


class SliceUnitTests(unittest.TestCase):
    def test_todo_el_rango_es_identidad(self):
        a = _req(*ABC, seed=4)
        self.assertEqual(api.circuit_slice(a, 0, 3)["request"], a)

    def test_tramo_vacio_es_valido(self):
        out = api.circuit_slice(_req(*ABC), 2, 2)
        self.assertEqual((out["request"]["gates"], out["gates"]), ([], 0))

    def test_cortar_y_concatenar_recupera_el_circuito(self):
        a = _req(*ABC)
        left, right = api.circuit_slice(a, 0, 1)["request"], api.circuit_slice(a, 1, 3)["request"]
        self.assertEqual(api.circuit_concat(left, right)["request"], a)

    def test_no_modifica_la_entrada(self):
        a = _req(*ABC)
        api.circuit_slice(a, 1, 2)
        self.assertEqual(_names(a), [(g, list(q)) for g, q in ABC])

    def test_rechaza_limites_y_entradas_invalidas(self):
        a = _req(*ABC)
        for start, stop in ((2, 1), (0, 4), (-1, 2), (True, 2), (0, 2.0), ("0", 2), (None, 1)):
            with self.assertRaises(ValueError):
                api.circuit_slice(a, start, stop)
        for bad in (None, {"qubits": 2}, "x"):
            with self.assertRaises(Exception):
                api.circuit_slice(bad, 0, 0)


if __name__ == "__main__":
    unittest.main()
