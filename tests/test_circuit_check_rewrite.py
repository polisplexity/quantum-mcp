"""circuit_check_rewrite: aceptar o rechazar una reescritura frente a una tolerancia explicita."""

import asyncio
import math
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client


class CheckRewriteTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_revisar_reescritura(self):
        t_gate = _req(("t", [0]), qubits=1)
        empty = _req(qubits=1)
        # quitar una T cuesta 2 sin(pi/16)=0.3902: cabe en 0.4, no en 0.3
        ok = _ok("circuit_check_rewrite",
                 {"original": t_gate, "rewrite": empty, "tolerance": 0.4})
        self.assertTrue(ok["accepted"])
        self.assertEqual(ok["gates_saved"], 1)
        self.assertAlmostEqual(ok["distance"], 2 * math.sin(math.pi / 16), places=8)
        self.assertAlmostEqual(ok["margin"], 0.4 - ok["distance"], places=8)
        no = _ok("circuit_check_rewrite",
                 {"original": t_gate, "rewrite": empty, "tolerance": 0.3})
        self.assertFalse(no["accepted"])
        self.assertLess(no["margin"], 0)
        # reescritura exacta con tolerancia por defecto 0: S,S -> Z
        exact = _ok("circuit_check_rewrite",
                    {"original": _req(("s", [0]), ("s", [0]), qubits=1),
                     "rewrite": _req(("z", [0]), qubits=1)})
        self.assertTrue(exact["accepted"])
        self.assertEqual(exact["gates_saved"], 1)
        # tolerancia fuera de rango se rechaza
        _, err, _ = asyncio.run(_call("circuit_check_rewrite",
                                      {"original": t_gate, "rewrite": empty,
                                       "tolerance": 3}))
        self.assertTrue(err)

    def test_api_reescritura_regresion(self):
        a, b = _req(("t", [0]), qubits=1), _req(qubits=1)
        for bad in (-0.1, 2.5, float("nan"), float("inf"), True, "0.1", None):
            with self.assertRaises(ValueError):
                api.circuit_check_rewrite(a, b, bad)
        # limite exacto: tolerancia igual a la distancia acepta
        d = api.circuit_worst_case_distance(a, b)["distance"]
        self.assertTrue(api.circuit_check_rewrite(a, b, d)["accepted"])
        # reescritura mas larga: gates_saved negativo
        longer = api.circuit_check_rewrite(b, a, 1.0)
        self.assertEqual(longer["gates_saved"], -1)
        # anchos distintos y mas de 4 qubits se rechazan
        with self.assertRaises(ValueError):
            api.circuit_check_rewrite(_req(qubits=1), _req(qubits=2))
        with self.assertRaises(ValueError):
            api.circuit_check_rewrite(_req(qubits=5), _req(qubits=5))
        self.assertIn("circuit_check_rewrite", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
