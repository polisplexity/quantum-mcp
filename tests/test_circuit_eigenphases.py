"""circuit_eigenphases: espectro (fases propias) de la unitaria de un circuito."""

import asyncio
import math
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client


class EigenphasesTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_fases_propias(self):
        # por MCP stdio: CX tiene espectro {1,1,1,-1}: tres fases 0 y una pi
        cx = _ok("circuit_eigenphases", {"request": _req(("cx", [0, 1]), qubits=2)})
        self.assertEqual(cx["eigenphases"], [0.0, 0.0, 0.0, round(math.pi, 9)])
        self.assertEqual([(d["phase_radians"], d["multiplicity"]) for d in cx["distinct"]],
                         [(0.0, 3), (round(math.pi, 9), 1)])
        s = _ok("circuit_eigenphases", {"request": _req(("s", [0]), qubits=1)})
        self.assertEqual(s["eigenphases"], [0.0, round(math.pi / 2, 9)])
        # mas de 4 qubits declarados se rechaza
        _, err, _ = asyncio.run(_call("circuit_eigenphases", {"request": _req(qubits=5)}))
        self.assertTrue(err)

    def test_api_fases_propias_regresion(self):
        f = lambda n, *g: api.circuit_eigenphases(_req(*g, qubits=n))
        pi = round(math.pi, 9)
        # identidad: todas 0 con multiplicidad 4
        self.assertEqual(f(2)["distinct"], [{"phase_radians": 0.0, "multiplicity": 4}])
        # Z, X y H tienen espectro {1,-1}
        for gate in ("z", "x", "h"):
            self.assertEqual(f(1, (gate, [0]))["eigenphases"], [0.0, pi], gate)
        # Z,Z es la identidad
        self.assertEqual(f(1, ("z", [0]), ("z", [0]))["eigenphases"], [0.0, 0.0])
        # SWAP: {1,1,1,-1}
        self.assertEqual(f(2, ("swap", [0, 1]))["eigenphases"], [0.0, 0.0, 0.0, pi])
        # T: {1, e^{i pi/4}}; la suma de las fases propias = fase del determinante
        t = f(1, ("t", [0]))["eigenphases"]
        self.assertAlmostEqual(t[1], math.pi / 4, places=9)
        # CCX: un -1 entre ocho
        self.assertEqual(f(3, ("ccx", [0, 1, 2]))["eigenphases"], [0.0] * 7 + [pi])
        with self.assertRaises(ValueError):
            api.circuit_eigenphases(_req(qubits=5))
        self.assertIn("circuit_eigenphases", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
