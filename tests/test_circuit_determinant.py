"""circuit_determinant: fase del determinante de la unitaria de un circuito."""

import asyncio
import math
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client


class DeterminantTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_determinante(self):
        # por MCP stdio: det X = -1 (fase pi, no especial); S,S,S,S es la identidad (especial)
        x = _ok("circuit_determinant", {"request": _req(("x", [0]), qubits=1)})
        self.assertEqual(x["determinant_phase_radians"], round(math.pi, 9))
        self.assertFalse(x["special_unitary"])
        s4 = _ok("circuit_determinant",
                 {"request": _req(*[("s", [0])] * 4, qubits=1)})
        self.assertTrue(s4["special_unitary"])
        self.assertEqual(s4["determinant_phase_radians"], 0.0)
        # S seguida de Z: det = i * (-1) = -i
        sz = _ok("circuit_determinant", {"request": _req(("s", [0]), ("z", [0]), qubits=1)})
        self.assertEqual(sz["determinant_phase_radians"], round(-math.pi / 2, 9))
        # mas de 4 qubits declarados se rechaza
        _, err, _ = asyncio.run(_call("circuit_determinant", {"request": _req(qubits=5)}))
        self.assertTrue(err)

    def test_api_determinante_regresion(self):
        f = lambda n, *g: api.circuit_determinant(_req(*g, qubits=n))
        pi = round(math.pi, 9)
        self.assertTrue(f(2)["special_unitary"])
        # CX y CCX intercambian filas: determinante -1
        self.assertEqual(f(2, ("cx", [0, 1]))["determinant_phase_radians"], pi)
        self.assertEqual(f(3, ("ccx", [0, 1, 2]))["determinant_phase_radians"], pi)
        # T: det e^{i pi/4}; la fase SU corrige la fase global (-pi/8 en 1 qubit)
        t = f(1, ("t", [0]))
        self.assertAlmostEqual(t["determinant_phase_radians"], math.pi / 4, places=9)
        self.assertAlmostEqual(t["su_phase_radians"], -math.pi / 8, places=9)
        # coherente con la suma de fases propias (modulo 2 pi)
        eig = api.circuit_eigenphases(_req(("t", [0]), ("h", [0]), qubits=1))["eigenphases"]
        det = api.circuit_determinant(_req(("t", [0]), ("h", [0]), qubits=1))
        diff = (sum(eig) - det["determinant_phase_radians"]) / (2 * math.pi)
        self.assertAlmostEqual(diff, round(diff), places=6)
        with self.assertRaises(ValueError):
            api.circuit_determinant(_req(qubits=5))
        self.assertIn("circuit_determinant", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
