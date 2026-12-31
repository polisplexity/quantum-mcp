"""circuit_trace: traza (sin fase global) de la unitaria de un circuito."""

import asyncio
import math
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client


class TraceTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_traza_circuito(self):
        # por MCP stdio: CX de 2 qubits tiene traza 2 (de 4) -> 0.5; H no tiene componente identidad
        cx = _ok("circuit_trace", {"request": _req(("cx", [0, 1]), qubits=2)})
        self.assertAlmostEqual(cx["trace_magnitude"], 2.0, places=9)
        self.assertAlmostEqual(cx["normalized_trace"], 0.5, places=9)
        self.assertFalse(cx["traceless"])
        h = _ok("circuit_trace", {"request": _req(("h", [0]), qubits=1)})
        self.assertEqual((h["normalized_trace"], h["traceless"]), (0.0, True))
        # mas de 4 qubits declarados se rechaza
        _, err, _ = asyncio.run(_call("circuit_trace", {"request": _req(qubits=5)}))
        self.assertTrue(err)

    def test_api_traza_regresion(self):
        f = lambda n, *g: api.circuit_trace(_req(*g, qubits=n))
        self.assertEqual(f(2)["normalized_trace"], 1.0)
        # X y Z sin traza; Z,Z = identidad
        self.assertTrue(f(1, ("x", [0]))["traceless"])
        self.assertTrue(f(1, ("z", [0]))["traceless"])
        self.assertEqual(f(1, ("z", [0]), ("z", [0]))["normalized_trace"], 1.0)
        # T = diag(1, e^{i pi/4}): |1 + e^{i pi/4}| = 2 cos(pi/8); invariante a la fase global
        t = f(1, ("t", [0]))
        self.assertAlmostEqual(t["trace_magnitude"], 2 * math.cos(math.pi / 8), places=9)
        self.assertAlmostEqual(t["normalized_trace"], math.cos(math.pi / 8), places=9)
        # SWAP: traza 2 de 4; la puerta local en un qubit extra de 2 no cambia nada relativo
        self.assertAlmostEqual(f(2, ("swap", [0, 1]))["normalized_trace"], 0.5, places=9)
        # H sobre q0 en 2 qubits: tr = tr(H) * 2 = 0
        self.assertTrue(f(2, ("h", [0]))["traceless"])
        # CCX en 3 qubits: diagonal con seis unos -> 6/8
        self.assertAlmostEqual(f(3, ("ccx", [0, 1, 2]))["normalized_trace"], 0.75, places=9)
        with self.assertRaises(ValueError):
            api.circuit_trace(_req(qubits=5))
        self.assertIn("circuit_trace", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
