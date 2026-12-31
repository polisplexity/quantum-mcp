"""circuit_replace_gate: sustituye una puerta por indice de un circuito, local."""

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


HZX = (("h", [0]), ("z", [0]), ("x", [1]))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class ReplaceMcpTests(unittest.TestCase):
    def test_mcp_sustituye_la_puerta_uso_circuit_replace_gate(self):
        tools, err, text = asyncio.run(_call("circuit_replace_gate", {
            "request": _req(*HZX, seed=9), "index": 1,
            "gate": {"gate": "y", "qubits": [1]}}))
        self.assertIn("circuit_replace_gate", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(_names(out["request"]), [("h", [0]), ("y", [1]), ("x", [1])])
        self.assertEqual(out["replaced"], {"gate": "z", "qubits": [0]})
        self.assertEqual((out["gates"], out["request"]["seed"]), (3, 9))

    def test_mcp_rechaza_entradas_invalidas(self):
        malos = [(3, {"gate": "y", "qubits": [0]}), (-1, {"gate": "y", "qubits": [0]}),
                 (True, {"gate": "y", "qubits": [0]}), ("0", {"gate": "y", "qubits": [0]}),
                 (0, {"gate": "nope", "qubits": [0]}), (0, {"gate": "y", "qubits": [5]}),
                 (0, {"gate": "cx", "qubits": [0]})]
        for index, gate in malos:
            _, err, _ = asyncio.run(_call("circuit_replace_gate", {
                "request": _req(*HZX), "index": index, "gate": gate}))
            self.assertTrue(err, (index, gate))


class ReplaceUnitTests(unittest.TestCase):
    def test_reemplazar_con_la_misma_puerta_es_identidad(self):
        a = _req(*HZX)
        out = api.circuit_replace_gate(a, 2, {"gate": "x", "qubits": [1]})
        self.assertEqual(out["request"], a)

    def test_equivale_a_quitar_e_insertar(self):
        a = _req(*HZX)
        g = {"gate": "y", "qubits": [1]}
        b = api.circuit_remove_gate(a, 0)["request"]
        b = api.circuit_insert(b, 0, [g])["request"]
        self.assertEqual(api.circuit_replace_gate(a, 0, g)["request"], b)

    def test_circuito_vacio_y_indices_malos_no_modifican_la_entrada(self):
        with self.assertRaises(ValueError):
            api.circuit_replace_gate(_req(), 0, {"gate": "x", "qubits": [0]})
        a = _req(*HZX)
        for index in (3, -1, True, 1.0, "0", None):
            with self.assertRaises(ValueError):
                api.circuit_replace_gate(a, index, {"gate": "x", "qubits": [0]})
        with self.assertRaises(ValueError):
            api.circuit_replace_gate(a, 0, "x")
        self.assertEqual(_names(a), [(g, list(q)) for g, q in HZX])

    def test_anunciada_en_capabilities(self):
        self.assertIn("circuit_replace_gate", json.dumps(api.circuit_capabilities()))


if __name__ == "__main__":
    unittest.main()
