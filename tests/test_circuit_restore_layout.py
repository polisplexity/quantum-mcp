"""circuit_restore_layout: SWAPs que devuelven el layout final de un circuito enrutado."""

import asyncio
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client


class RestoreLayoutTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_restaurar_layout(self):
        cx = _req(("cx", [0, 1]), qubits=2)
        routed = _req(("cx", [0, 1]), ("swap", [0, 1]), qubits=2)
        r = _ok("circuit_restore_layout", {"first": cx, "second": routed})
        self.assertTrue(r["equivalent"])
        self.assertTrue(r["verified"])
        self.assertEqual(r["swaps"], [[0, 1]])
        # el circuito devuelto es exactamente el original (el SWAP final se cancela)
        self.assertTrue(_ok("circuit_equivalent", {"first": cx, "second": r["request"]})
                        ["equivalent"])
        # control negativo: X frente a H no se arregla con SWAPs
        n = _ok("circuit_restore_layout", {"first": _req(("x", [0]), qubits=2),
                                           "second": _req(("h", [0]), qubits=2)})
        self.assertFalse(n["equivalent"])
        self.assertIsNone(n["request"])
        _, err, _ = asyncio.run(_call("circuit_restore_layout",
                                      {"first": _req(qubits=2), "second": _req(qubits=3)}))
        self.assertTrue(err)

    def test_api_restaurar_regresion(self):
        # tres qubits: rotacion de cables que exige dos SWAPs
        base = (("x", [0]), ("cx", [0, 1]), ("cx", [1, 2]))
        rot = base + (("swap", [0, 1]), ("swap", [1, 2]))
        out = api.circuit_restore_layout(_req(*base), _req(*rot))
        self.assertTrue(out["equivalent"])
        self.assertLessEqual(len(out["swaps"]), 2)
        self.assertTrue(api.circuit_equivalent(_req(*base), out["request"])["equivalent"])
        # ya iguales: sin SWAPs
        same = api.circuit_restore_layout(_req(*base), _req(*base))
        self.assertEqual(same["swaps"], [])
        # se conservan los ajustes de la segunda
        second = {**_req(*rot), "shots": 50}
        self.assertEqual(api.circuit_restore_layout(_req(*base), second)["request"]["shots"], 50)
        self.assertIn("circuit_restore_layout", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
