"""circuit_remove_gate: quita una puerta por indice de un circuito, local."""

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
class RemoveMcpTests(unittest.TestCase):
    def test_mcp_quita_la_puerta_uso_circuit_remove_gate(self):
        tools, err, text = asyncio.run(_call("circuit_remove_gate", {
            "request": _req(*HZX, seed=9), "index": 1}))
        self.assertIn("circuit_remove_gate", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(_names(out["request"]), [("h", [0]), ("x", [1])])
        self.assertEqual(out["removed"], {"gate": "z", "qubits": [0]})
        self.assertEqual((out["gates"], out["request"]["seed"]), (2, 9))

    def test_mcp_rechaza_indices_invalidos(self):
        for index in (3, -1, True, "0", 1.0):
            _, err, _ = asyncio.run(_call("circuit_remove_gate", {
                "request": _req(*HZX), "index": index}))
            self.assertTrue(err, index)


class RemoveUnitTests(unittest.TestCase):
    def test_quitar_deshace_insertar(self):
        a = _req(("h", [0]), ("x", [1]))
        b = api.circuit_insert(a, 1, [{"gate": "z", "qubits": [0]}])["request"]
        self.assertEqual(api.circuit_remove_gate(b, 1)["request"], a)

    def test_primera_y_ultima(self):
        a = _req(*HZX)
        self.assertEqual(api.circuit_remove_gate(a, 0)["removed"]["gate"], "h")
        self.assertEqual(api.circuit_remove_gate(a, 2)["removed"]["gate"], "x")

    def test_circuito_vacio_se_rechaza(self):
        with self.assertRaises(ValueError):
            api.circuit_remove_gate(_req(), 0)

    def test_indice_n_se_rechaza_y_no_modifica_la_entrada(self):
        a = _req(*HZX)
        for index in (3, -1, True, 1.0, "0", None):
            with self.assertRaises(ValueError):
                api.circuit_remove_gate(a, index)
        self.assertEqual(_names(a), [(g, list(q)) for g, q in HZX])

    def test_anunciada_en_capabilities(self):
        self.assertIn("circuit_remove_gate", json.dumps(api.circuit_capabilities()))


if __name__ == "__main__":
    unittest.main()
