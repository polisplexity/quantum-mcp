"""circuit_worst_case_distance: distancia de norma de operador entre dos circuitos."""

import asyncio
import math
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client


class WorstCaseDistanceTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_distancia_peor_caso(self):
        # por MCP stdio: S frente al circuito vacio, 2 sin(pi/8); Z frente al vacio, sqrt(2)
        s = _ok("circuit_worst_case_distance",
                {"first": _req(("s", [0]), qubits=1), "second": _req(qubits=1)})
        self.assertAlmostEqual(s["distance"], 2 * math.sin(math.pi / 8), places=8)
        self.assertFalse(s["equivalent"])
        z = _ok("circuit_worst_case_distance",
                {"first": _req(("z", [0]), qubits=1), "second": _req(qubits=1)})
        self.assertAlmostEqual(z["distance"], math.sqrt(2), places=8)
        # S,S es Z: distancia 0 y equivalentes
        ss = _ok("circuit_worst_case_distance",
                 {"first": _req(("s", [0]), ("s", [0]), qubits=1),
                  "second": _req(("z", [0]), qubits=1)})
        self.assertEqual(ss["distance"], 0.0)
        self.assertTrue(ss["equivalent"])
        # anchos distintos se rechazan
        _, err, _ = asyncio.run(_call("circuit_worst_case_distance",
                                      {"first": _req(qubits=1), "second": _req(qubits=2)}))
        self.assertTrue(err)

    def test_api_distancia_regresion(self):
        f = lambda n, a, b: api.circuit_worst_case_distance(_req(*a, qubits=n),
                                                            _req(*b, qubits=n))
        # T frente al vacio: 2 sin(pi/16); simetrica
        t = f(1, [("t", [0])], [])
        self.assertAlmostEqual(t["distance"], 2 * math.sin(math.pi / 16), places=8)
        self.assertAlmostEqual(f(1, [], [("t", [0])])["distance"], t["distance"], places=8)
        # nunca por encima de 2 y X frente al vacio vale sqrt(2)
        self.assertAlmostEqual(f(1, [("x", [0])], [])["distance"], math.sqrt(2), places=8)
        # dos qubits: CX frente al vacio (autovalores 1,1,1,-1): arco de pi
        self.assertAlmostEqual(f(2, [("cx", [0, 1])], [])["distance"], math.sqrt(2), places=8)
        # la fase global se ignora: H,Z,H,X es -I... equivale al vacio
        self.assertTrue(f(1, [("h", [0]), ("z", [0]), ("h", [0]), ("x", [0])], [])["equivalent"])
        # coherente con fidelidad de proceso: mayor distancia, menor fidelidad
        fid_t = api.circuit_process_fidelity(_req(("t", [0]), qubits=1), _req(qubits=1))
        fid_z = api.circuit_process_fidelity(_req(("z", [0]), qubits=1), _req(qubits=1))
        self.assertGreater(fid_t["process_fidelity"], fid_z["process_fidelity"])
        self.assertLess(t["distance"], f(1, [("z", [0])], [])["distance"])
        with self.assertRaises(ValueError):
            f(5, [], [])
        with self.assertRaises(ValueError):
            api.circuit_worst_case_distance(_req(qubits=1), _req(qubits=2))
        self.assertIn("circuit_worst_case_distance", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
