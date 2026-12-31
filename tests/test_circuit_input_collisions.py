"""circuit_input_collisions: entradas que la lectura computacional no distingue."""

import asyncio
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client


class InputCollisionsTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_colisiones_entrada(self):
        # por MCP stdio: H(0) en 2 qubits confunde 00 con 01 y 10 con 11 (bit derecho = qubit 0)
        h = _ok("circuit_input_collisions", {"request": _req(("h", [0]), qubits=2)})
        self.assertEqual(h["groups"], [["00", "01"], ["10", "11"]])
        self.assertEqual(h["distinguishable_classes"], 2)
        self.assertFalse(h["injective"])
        cx = _ok("circuit_input_collisions", {"request": _req(("cx", [0, 1]), qubits=2)})
        self.assertEqual(cx["groups"], [])
        self.assertTrue(cx["injective"])
        _, err, _ = asyncio.run(_call("circuit_input_collisions", {"request": _req(qubits=5)}))
        self.assertTrue(err)

    def test_api_colisiones_regresion(self):
        f = lambda n, *g: api.circuit_input_collisions(_req(*g, qubits=n))
        # identidad e inyectividad
        self.assertTrue(f(2)["injective"])
        # H,H cancela: vuelve a ser inyectivo (se mide el unitario)
        self.assertTrue(f(1, ("h", [0]), ("h", [0]))["injective"])
        # H en 1 qubit: 0 y 1 colisionan
        self.assertEqual(f(1, ("h", [0]))["groups"], [["0", "1"]])
        # H en los dos: todo colisiona en una clase
        self.assertEqual(f(2, ("h", [0]), ("h", [1]))["distinguishable_classes"], 1)
        # una fase no separa entradas
        self.assertFalse(f(1, ("h", [0]), ("z", [0]))["injective"])
        with self.assertRaises(ValueError):
            api.circuit_input_collisions(_req(qubits=5))
        self.assertIn("circuit_input_collisions", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
