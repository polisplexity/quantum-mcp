"""circuit_route con restore=false: menos SWAP, layout final declarado y verificable."""

import asyncio
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client

# 4 qubits en linea 0-1-2-3: dos CX lejanos seguidos sobre el mismo par
GATES = (("x", [0]), ("cx", [0, 3]), ("cx", [0, 3]), ("cx", [3, 1]))


class RouteNoRestoreTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_enrutar_sin_restaurar(self):
        circuit = _req(*GATES, qubits=4)
        base = _ok("circuit_route", {"request": circuit, "topology": "line"})
        r = _ok("circuit_route", {"request": circuit, "topology": "line",
                                  "restore": False, "verify": True})
        self.assertLess(r["swaps_inserted"], base["swaps_inserted"])
        self.assertTrue(r["compatible_after"])
        self.assertTrue(r["verified"]["equivalent"])
        self.assertNotEqual(r["final_layout"], [0, 1, 2, 3])
        # el layout se deshace con circuit_restore_layout y recupera el circuito original
        fixed = _ok("circuit_restore_layout", {"first": circuit, "second": r["request"]})
        self.assertTrue(fixed["equivalent"])
        # controles negativos: restore no booleano y combinacion con share_swaps
        for extra in ({"restore": "no"}, {"restore": False, "share_swaps": True}):
            _, err, _ = asyncio.run(_call("circuit_route", {
                "request": circuit, "topology": "line", **extra}))
            self.assertTrue(err)

    def test_regresion_restore_por_defecto_y_sin_distancia(self):
        circuit = _req(*GATES, qubits=4)
        self.assertEqual(api.circuit_route(circuit, topology="line"),
                         api.circuit_route(circuit, topology="line", restore=True))
        # sin gates lejanos no se mueve nada y el layout es la identidad
        near = _req(("cx", [0, 1]), ("cx", [1, 2]), qubits=3)
        out = api.circuit_route(near, topology="line", restore=False, verify=True)
        self.assertEqual(out["swaps_inserted"], 0)
        self.assertEqual(out["final_layout"], [0, 1, 2])
        self.assertTrue(out["verified"]["equivalent"])
        # por encima de 4 qubits la verificacion se declara omitida, no aprobada
        big = api.circuit_route(_req(("cx", [0, 4]), qubits=5), topology="line",
                                restore=False, verify=True)
        self.assertIsNone(big["verified"]["equivalent"])


if __name__ == "__main__":
    unittest.main()
