"""circuit_best_layout: elige que qubit logico va en cual fisico para necesitar menos SWAPs."""

import asyncio
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client

# tres cx entre 0 y 2 sobre una linea 0-1-2: en identidad cada uno cuesta 2 swaps
CIRCUITO = (("cx", [0, 2]), ("cx", [0, 2]), ("cx", [0, 2]))


class MejorDisposicionTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_mejor_disposicion(self):
        req = _req(*CIRCUITO, qubits=3)
        out = _ok("circuit_best_layout", {"request": req, "topology": "line"})
        self.assertTrue(out["improved"])
        self.assertEqual((out["swaps_identity"], out["swaps_best"], out["saved"], out["tried"]),
                         (6, 0, 6, 6))
        self.assertEqual(out["mapping"], [0, 2, 1])
        self.assertEqual([g["qubits"] for g in out["request"]["gates"]], [[0, 1]] * 3)
        # el circuito reetiquetado ya cabe sin SWAPs
        ruta = _ok("circuit_route", {"request": out["request"], "topology": "line"})
        self.assertEqual(ruta["swaps_inserted"], 0)
        # control negativo: ya adyacente, gana la identidad
        pegado = _req(("cx", [0, 1]), ("cx", [1, 2]), qubits=3)
        quieto = _ok("circuit_best_layout", {"request": pegado, "topology": "line"})
        self.assertFalse(quieto["improved"])
        self.assertEqual((quieto["mapping"], quieto["saved"]), ([0, 1, 2], 0))
        # argumentos inválidos: error por MCP
        _, err, _ = asyncio.run(_call("circuit_best_layout", {"request": req}))
        self.assertTrue(err)

    def test_api_mejor_disposicion_regresion(self):
        req = _req(*CIRCUITO, qubits=3)
        salida = api.circuit_best_layout(req, topology="line")
        # equivalente al original salvo el orden de bits (circuit_relabel con ese mapping)
        de_nuevo = api.circuit_relabel(req, salida["mapping"])["request"]
        self.assertEqual(de_nuevo, salida["request"])
        # coincide con enrutar a mano la disposición elegida
        self.assertEqual(api.circuit_route(salida["request"], topology="line")["swaps_inserted"],
                         salida["swaps_best"])
        # estrella: el centro es el qubit 0; cx(1,2) pide 2 swaps y no se puede evitar
        estrella = api.circuit_best_layout(_req(("cx", [1, 2]), qubits=3), topology="star")
        self.assertEqual(estrella["swaps_best"], 0)
        self.assertEqual(estrella["mapping"], [1, 0, 2])  # primer orden lexicográfico sin swaps
        with self.assertRaises(ValueError):
            api.circuit_best_layout(req, coupling_map=[[0, 1]], topology="line")
        with self.assertRaises(ValueError):
            api.circuit_best_layout(_req(("cx", [0, 1]), qubits=7), topology="line")
        self.assertIn("circuit_best_layout", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
