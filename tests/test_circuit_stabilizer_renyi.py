"""circuit_stabilizer_renyi: cuanta no-estabilizacion (magia) tiene el estado de salida."""

import asyncio
import math
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client


class StabilizerRenyiTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_magia_estabilizadora(self):
        # por MCP stdio: Bell (Clifford) -> 0; H,T -> log2(4/3); rechazo de 5 qubits
        bell = _ok("circuit_stabilizer_renyi",
                   {"request": _req(("h", [0]), ("cx", [0, 1]), qubits=2)})
        self.assertEqual((bell["m2"], bell["is_stabilizer"], bell["nonzero_paulis"]),
                         (0.0, True, 4))
        t = _ok("circuit_stabilizer_renyi", {"request": _req(("h", [0]), ("t", [0]), qubits=1)})
        self.assertAlmostEqual(t["m2"], math.log2(4 / 3), places=9)
        self.assertFalse(t["is_stabilizer"])
        _, err, _ = asyncio.run(_call("circuit_stabilizer_renyi", {"request": _req(qubits=5)}))
        self.assertTrue(err)

    def test_api_magia_regresion(self):
        # oraculo analitico: T sobre |+>: <I>=1, <X>=<Y>=cos(pi/4) -> suma 1.5, M2=-log2(0.75)
        h_t = api.circuit_stabilizer_renyi(_req(("h", [0]), ("t", [0]), qubits=1))
        self.assertAlmostEqual(h_t["m2"], -math.log2(0.75), places=9)
        self.assertEqual(h_t["nonzero_paulis"], 3)
        # Clifford (S tras H) y circuito vacio: estabilizadores, 2^n cadenas no nulas
        self.assertTrue(api.circuit_stabilizer_renyi(_req(("h", [0]), ("s", [0]), qubits=1))["is_stabilizer"])
        vacio = api.circuit_stabilizer_renyi(_req(qubits=3))
        self.assertEqual((vacio["m2"], vacio["nonzero_paulis"]), (0.0, 8))
        # T sobre |0> solo cambia la fase global: sigue siendo estabilizador
        self.assertTrue(api.circuit_stabilizer_renyi(_req(("t", [0]), qubits=1))["is_stabilizer"])
        # mas T, mas magia no negativa; |T-state| en 2 qubits independientes suma magias (aditiva)
        dos = api.circuit_stabilizer_renyi(_req(("h", [0]), ("t", [0]), ("h", [1]), ("t", [1]), qubits=2))
        self.assertAlmostEqual(dos["m2"], 2 * math.log2(4 / 3), places=9)
        with self.assertRaises(ValueError):
            api.circuit_stabilizer_renyi(_req(qubits=5))
        self.assertIn("circuit_stabilizer_renyi", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
