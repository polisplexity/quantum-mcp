"""circuit_entangling_power: cuanto entrelazamiento crea en promedio un circuito de 2 qubits."""

import asyncio
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client


class EntanglingPowerTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_poder_entrelazante(self):
        # por MCP stdio: CX -> 2/9 (maximo); SWAP -> 0 aunque su rango de Schmidt sea 4
        cx = _ok("circuit_entangling_power", {"request": _req(("cx", [0, 1]), qubits=2)})
        self.assertAlmostEqual(cx["entangling_power"], 2 / 9, places=9)
        self.assertTrue(cx["can_entangle"])
        sw = _ok("circuit_entangling_power", {"request": _req(("swap", [0, 1]), qubits=2)})
        self.assertEqual((sw["entangling_power"], sw["can_entangle"]), (0.0, False))
        # solo 2 qubits declarados
        _, err, _ = asyncio.run(_call("circuit_entangling_power", {"request": _req(qubits=3)}))
        self.assertTrue(err)

    def test_api_poder_regresion(self):
        f = lambda *g: api.circuit_entangling_power(_req(*g, qubits=2))["entangling_power"]
        # circuito local o vacio: 0
        self.assertAlmostEqual(f(), 0.0, places=9)
        self.assertAlmostEqual(f(("h", [0]), ("t", [1])), 0.0, places=9)
        # CZ = CX salvo puertas locales: 2/9; las puertas locales no lo cambian
        self.assertAlmostEqual(f(("cz", [0, 1])), 2 / 9, places=9)
        self.assertAlmostEqual(f(("h", [0]), ("t", [1]), ("cx", [1, 0]), ("s", [0])), 2 / 9, places=9)
        # CX, CX = identidad -> 0; tres CX alternados = SWAP -> 0; CX con SWAP (DCNOT) -> 2/9
        self.assertAlmostEqual(f(("cx", [0, 1]), ("cx", [0, 1])), 0.0, places=9)
        self.assertAlmostEqual(f(("cx", [0, 1]), ("cx", [1, 0]), ("cx", [0, 1])), 0.0, places=9)
        self.assertAlmostEqual(f(("swap", [0, 1]), ("cx", [0, 1])), 2 / 9, places=9)
        # el orden de qubits del CX no importa
        self.assertAlmostEqual(f(("cx", [1, 0])), f(("cx", [0, 1])), places=12)
        for n in (1, 3):
            with self.assertRaises(ValueError):
                api.circuit_entangling_power(_req(qubits=n))
        self.assertIn("circuit_entangling_power", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
