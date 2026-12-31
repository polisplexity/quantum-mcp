"""circuit_order: cuantas repeticiones devuelven el circuito a la identidad. Local."""

import asyncio
import json
import math
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(qubits, gates):
    return {"schema_version": 1, "qubits": qubits, "shots": 10, "seed": 1,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class OrderMcpTests(unittest.TestCase):
    def test_mcp_orden_de_t_uso_orden_repeticiones(self):
        # Oraculo a mano: T gira pi/4, asi que T^8 = I y ningun k menor lo logra.
        _, err, text = asyncio.run(_call("circuit_order",
                                         {"request": _req(1, [("t", (0,))]), "max_order": 16}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["order"], 8)
        self.assertEqual(out["global_phase_radians"], 0.0)

    def test_mcp_cota_corta_no_decide(self):
        _, err, text = asyncio.run(_call("circuit_order",
                                         {"request": _req(1, [("t", (0,))]), "max_order": 7}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertIsNone(out["order"])
        self.assertEqual(out["searched_up_to"], 7)

    def test_mcp_rechaza_entero_falso_y_cota_fuera_de_rango(self):
        for bad in ("8", 8.0, True, 0, 65):
            _, err, _ = asyncio.run(_call("circuit_order",
                                          {"request": _req(1, [("t", (0,))]), "max_order": bad}))
            self.assertTrue(err, bad)


class OrderUnitTests(unittest.TestCase):
    def test_anunciada(self):
        self.assertIn("circuit_order", api.circuit_capabilities()["operations"])

    def test_ordenes_conocidos(self):
        casos = [([("x", (0,))], 1, 2), ([("h", (0,))], 1, 2), ([("s", (0,))], 1, 4),
                 ([("cx", (0, 1))], 2, 2), ([("ccx", (0, 1, 2))], 3, 2), ([], 1, 1)]
        for gates, qubits, esperado in casos:
            with self.subTest(gates=gates):
                self.assertEqual(api.circuit_order(_req(qubits, gates))["order"], esperado)

    def test_fase_global_de_la_potencia(self):
        # Z tras X es iY; (iY)^2 = -I: orden 2 con fase global pi.
        out = api.circuit_order(_req(1, [("x", (0,)), ("z", (0,))]))
        self.assertEqual(out["order"], 2)
        self.assertAlmostEqual(out["global_phase_radians"], math.pi, places=9)

    def test_h_cx_cuatro_qubits_orden_finito(self):
        # un ciclo de 4 swaps encadenados tiene orden 4 (permutacion circular de 4 qubits)
        ring = [("swap", (0, 1)), ("swap", (1, 2)), ("swap", (2, 3))]
        self.assertEqual(api.circuit_order(_req(4, ring))["order"], 4)

    def test_limites(self):
        with self.assertRaises(ValueError):
            api.circuit_order(_req(5, [("x", (0,))]))
        for bad in (0, 65, True, "8"):
            with self.assertRaises(ValueError):
                api.circuit_order(_req(1, [("x", (0,))]), max_order=bad)


if __name__ == "__main__":
    unittest.main()
