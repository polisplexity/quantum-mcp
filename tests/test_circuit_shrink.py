"""circuit_shrink: buscar una reescritura mas corta dentro de una tolerancia de peor caso."""

import asyncio
import math
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client

T_COST = 2 * math.sin(math.pi / 16)


class ShrinkTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_acortar_circuito(self):
        # T(0), X(1), T(1): quitar una T cuesta 0.3902, quitar las dos ~0.765
        circuit = _req(("t", [0]), ("x", [1]), ("t", [1]), qubits=2)
        loose = _ok("circuit_shrink", {"request": circuit, "tolerance": 0.4})
        self.assertEqual(loose["gates_before"], 3)
        self.assertEqual(loose["gates_after"], 2)
        self.assertEqual(loose["removed"][0]["index"], 0)  # empate: la posicion mas baja
        self.assertEqual(loose["kept"], [1, 2])
        self.assertAlmostEqual(loose["distance"], T_COST, places=8)
        self.assertIsNotNone(loose["next_removal"])
        self.assertGreater(loose["next_removal"]["distance"], 0.4)
        # el circuito devuelto esta de verdad a esa distancia del original (veredicto aparte)
        check = _ok("circuit_check_rewrite", {"original": circuit,
                                              "rewrite": loose["request"], "tolerance": 0.4})
        self.assertTrue(check["accepted"])
        # tolerancia menor que una T: no se quita nada
        tight = _ok("circuit_shrink", {"request": circuit, "tolerance": 0.3})
        self.assertEqual(tight["removed"], [])
        self.assertEqual(tight["gates_after"], 3)
        self.assertEqual(tight["distance"], 0.0)
        # tolerancia fuera de rango se rechaza por MCP
        _, err, _ = asyncio.run(_call("circuit_shrink", {"request": circuit, "tolerance": 3}))
        self.assertTrue(err)

    def test_api_acortar_regresion(self):
        one_t = _req(("t", [0]), qubits=1)
        for bad in (-0.1, 2.5, float("nan"), float("inf"), True, "0.1", None):
            with self.assertRaises(ValueError):
                api.circuit_shrink(one_t, bad)
        # limite exacto: tolerancia igual al coste acepta quitar la puerta
        exact = api.circuit_shrink(one_t, T_COST + 1e-9)
        self.assertEqual(exact["gates_after"], 0)
        # circuito vacio: nada que quitar
        empty = api.circuit_shrink(_req(qubits=1), 1.0)
        self.assertEqual((empty["removed"], empty["next_removal"]), ([], None))
        # una puerta que no cambia la unitaria se quita con tolerancia 0 (S,S,S,S = I)
        quad = api.circuit_shrink(_req(*[("s", [0])] * 4, qubits=1), 0.0)
        self.assertEqual(quad["gates_after"], 4)  # una sola retirada nunca es exacta: heuristica
        self.assertIn("circuit_shrink", api.circuit_capabilities()["operations"])
        # mas de 4 qubits y mas de 24 puertas se rechazan
        with self.assertRaises(ValueError):
            api.circuit_shrink(_req(qubits=5), 0.1)
        with self.assertRaises(ValueError):
            api.circuit_shrink(_req(*[("t", [0])] * 25, qubits=1), 0.1)


if __name__ == "__main__":
    unittest.main()
