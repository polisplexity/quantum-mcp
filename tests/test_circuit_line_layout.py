"""circuit_line_layout: colocacion de qubits en una linea (estiramiento de las puertas)."""

import asyncio
import itertools
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=4):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


CROSSED = _req(("cx", [0, 2]), ("cx", [1, 3]))


class LineLayoutApiTests(unittest.TestCase):
    def test_orden_dado_a_mano(self):
        # natural: cx(0,2) estira 2, cx(1,3) estira 2 -> exceso 1+1.
        out = api.circuit_line_layout(CROSSED, [0, 1, 2, 3])
        self.assertEqual((out["excess"], out["max_stretch"], out["searched"]), (2, 2, False))
        self.assertEqual([r["index"] for r in out["far_gates"]], [0, 1])
        good = api.circuit_line_layout(CROSSED, [0, 2, 1, 3])
        self.assertEqual((good["excess"], good["far_gates"], good["identity_excess"]),
                         (0, [], 2))
        self.assertEqual(good["max_stretch"], 1)

    def test_busqueda_encuentra_el_mejor_orden(self):
        out = api.circuit_line_layout(CROSSED)
        self.assertEqual((out["order"], out["excess"], out["candidates"]), ([0, 2, 1, 3], 0, 24))
        self.assertTrue(out["searched"])

    def test_triangulo_no_puede_bajar_de_uno(self):
        tri = _req(("cx", [0, 1]), ("cx", [1, 2]), ("cx", [0, 2]), qubits=3)
        out = api.circuit_line_layout(tri)
        self.assertEqual(out["excess"], 1)
        self.assertEqual(out["order"], [0, 1, 2])  # empate: gana el orden mas bajo

    def test_coincide_con_fuerza_bruta_independiente(self):
        req = _req(("cx", [0, 3]), ("cx", [3, 1]), ("cz", [1, 4]), ("swap", [0, 2]),
                   qubits=5)
        pairs = [g["qubits"] for g in req["gates"]]
        best = min(sum(abs(p.index(a) - p.index(b)) - 1 for a, b in pairs)
                   for p in itertools.permutations(range(5)))
        self.assertEqual(api.circuit_line_layout(req)["excess"], best)

    def test_sin_puertas_multiqubit(self):
        out = api.circuit_line_layout(_req(("h", [0]), qubits=2))
        self.assertEqual((out["excess"], out["max_stretch"], out["far_gates"]), (0, 0, []))

    def test_rechazos(self):
        for bad in ([0, 1, 2], [0, 1, 2, 2], [0, 1, 2, 4], [0, 1, 2, True], "0123", [0.0, 1, 2, 3]):
            with self.assertRaises(ValueError, msg=str(bad)):
                api.circuit_line_layout(CROSSED, bad)
        with self.assertRaises(ValueError):
            api.circuit_line_layout(_req(("cx", [0, 1]), qubits=9))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class LineLayoutMcpTests(unittest.TestCase):
    def test_uso_colocacion_en_linea(self):
        tools, err, text = asyncio.run(_call("circuit_line_layout", {"request": CROSSED}))
        self.assertFalse(err, text)
        self.assertIn("circuit_line_layout", tools)
        out = json.loads(text)
        self.assertEqual((out["order"], out["excess"], out["identity_excess"]),
                         ([0, 2, 1, 3], 0, 2))
        _, err, _ = asyncio.run(_call("circuit_line_layout",
                                      {"request": CROSSED, "order": [0, 1, 1, 3]}))
        self.assertTrue(err)
