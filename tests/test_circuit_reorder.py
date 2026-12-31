"""circuit_reorder: aplicar de una vez un orden nuevo de puertas si todas las inversiones conmutan."""

import asyncio
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client

# 0:cx(0,1) 1:cx(0,2) 2:x(0) 3:z(0) 4:h(0)
CIRCUITO = (("cx", [0, 1]), ("cx", [0, 2]), ("x", [0]), ("z", [0]), ("h", [0]))


class ReordenarTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_reordenar_puertas(self):
        req = _req(*CIRCUITO, qubits=3)
        # dos inversiones validas: cx/cx (exacta) y x/z (solo fase global)
        out = _ok("circuit_reorder", {"request": req, "order": [1, 0, 3, 2, 4]})
        self.assertTrue(out["equivalent"])
        self.assertFalse(out["exact"])
        self.assertEqual(out["inverted"], 2)
        self.assertEqual([(g["gate"], g["qubits"]) for g in out["request"]["gates"]],
                         [("cx", [0, 2]), ("cx", [0, 1]), ("z", [0]), ("x", [0]), ("h", [0])])
        # solo la inversion exacta: exact true
        self.assertTrue(_ok("circuit_reorder", {"request": req, "order": [1, 0, 2, 3, 4]})["exact"])
        # z antes de h no se puede invertir: bloquea y deja el circuito igual
        malo = _ok("circuit_reorder", {"request": req, "order": [0, 1, 2, 4, 3]})
        self.assertFalse(malo["equivalent"])
        self.assertEqual(malo["blocking"], [{"first": 3, "second": 4, "gates": ["z", "h"]}])
        self.assertEqual(malo["request"], req)
        # control negativo: no es permutacion
        _, err, _ = asyncio.run(_call("circuit_reorder", {"request": req, "order": [0, 0, 1, 2, 3]}))
        self.assertTrue(err)

    def test_api_reordenar_regresion(self):
        req = _req(*CIRCUITO, qubits=3)
        # identidad: nada invertido; igual que circuit_move_gate para una sola puerta
        ident = api.circuit_reorder(req, [0, 1, 2, 3, 4])
        self.assertEqual((ident["equivalent"], ident["inverted"], ident["request"]), (True, 0, req))
        mover = api.circuit_move_gate(req, 1, 0)
        self.assertEqual(api.circuit_reorder(req, mover["order"])["request"], mover["request"])
        # el resultado equivale al original segun circuit_equivalent
        nuevo = api.circuit_reorder(req, [1, 0, 3, 2, 4])["request"]
        self.assertTrue(api.circuit_equivalent(req, nuevo)["equivalent"])
        # puertas en qubits distintos se invierten sin comprobar nada
        libre = api.circuit_reorder(_req(("x", [0]), ("x", [1]), qubits=2), [1, 0])
        self.assertEqual((libre["equivalent"], libre["inverted"]), (True, 0))
        for malo in ([0], [0, 0], [0, "1"], [True, 0], "01"):
            with self.assertRaises(ValueError):
                api.circuit_reorder(_req(("x", [0]), ("x", [1]), qubits=2), malo)
        self.assertIn("circuit_reorder", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
