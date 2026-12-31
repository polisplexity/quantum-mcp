"""circuit_flatness: que entradas quedan en superposicion uniforme."""

import asyncio
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client


class FlatnessTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_planitud_unitario(self):
        # por MCP stdio: H,H en 2 qubits es plano; H(0) solo no; CX no
        hh = _ok("circuit_flatness", {"request": _req(("h", [0]), ("h", [1]), qubits=2)})
        self.assertTrue(hh["flat"])
        self.assertEqual(hh["uniform_probability"], 0.25)
        self.assertEqual(hh["uniform_inputs"], ["00", "01", "10", "11"])
        h = _ok("circuit_flatness", {"request": _req(("h", [0]), qubits=2)})
        self.assertFalse(h["flat"])
        self.assertEqual(h["uniform_inputs"], [])
        self.assertEqual(h["min_probability"], 0.0)
        self.assertEqual(h["max_probability"], 0.5)
        _, err, _ = asyncio.run(_call("circuit_flatness", {"request": _req(qubits=5)}))
        self.assertTrue(err)

    def test_api_planitud_regresion(self):
        f = lambda n, *g: api.circuit_flatness(_req(*g, qubits=n))
        # identidad: nada es uniforme
        self.assertFalse(f(2)["flat"])
        self.assertEqual(f(2)["max_probability"], 1.0)
        # H,H vuelve a la identidad: la cancelacion se ve en el unitario
        self.assertFalse(f(1, ("h", [0]), ("h", [0]))["flat"])
        # H solo en 1 qubit: plano; con T,S delante sigue plano (fases)
        self.assertTrue(f(1, ("h", [0]))["flat"])
        self.assertTrue(f(1, ("t", [0]), ("s", [0]), ("h", [0]))["flat"])
        # 3 qubits con H en todos: plano con 1/8
        self.assertEqual(f(3, ("h", [0]), ("h", [1]), ("h", [2]))["uniform_probability"], 0.125)
        with self.assertRaises(ValueError):
            api.circuit_flatness(_req(qubits=5))
        self.assertIn("circuit_flatness", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
