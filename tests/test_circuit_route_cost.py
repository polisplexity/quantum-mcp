"""circuit_route_cost: costo en probabilidad de exito de ajustar un circuito a un mapa, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


# Oraculo a mano: x(0) a 0.001 y cx(0,2) a 0.01 en linea 0-1-2. Antes 0.999*0.99.
# El cx salta por q1: swap(0,1), cx(1,2), swap(0,1) = 2 swaps = 6 cx extra a 0.01.
# Despues 0.999*0.99*0.99^6; errores esperados 0.001 + 0.01 + 6*0.01 = 0.071.
_GATES = (("x", [0]), ("cx", [0, 2]))
_BEFORE = 0.999 * 0.99
_AFTER = _BEFORE * 0.99 ** 6


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class RouteCostMcpTests(unittest.TestCase):
    def test_mcp_costo_de_ruta_uso_route_error_cost(self):
        args = {"request": _req(*_GATES), "one_qubit_error": 0.001,
                "two_qubit_error": 0.01, "topology": "line"}
        tools, err, text = asyncio.run(_call("circuit_route_cost", args))
        self.assertIn("circuit_route_cost", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual((out["swaps_inserted"], out["cx_added"]), (2, 6))
        self.assertAlmostEqual(out["before"]["success_estimate"], _BEFORE, places=11)
        self.assertAlmostEqual(out["after"]["success_estimate"], _AFTER, places=11)
        self.assertAlmostEqual(out["after"]["expected_errors"], 0.071, places=11)
        self.assertAlmostEqual(out["success_drop"], _BEFORE - _AFTER, places=11)
        self.assertEqual(sum(g["gate"] == "swap" for g in out["request"]["gates"]), 2)

    def test_mcp_rechaza_ccx_tasa_invalida_y_sin_mapa(self):
        base = {"request": _req(*_GATES), "one_qubit_error": 0.001,
                "two_qubit_error": 0.01, "topology": "line"}
        ccx = {**base, "request": _req(("ccx", [0, 1, 2]))}
        _, err, _ = asyncio.run(_call("circuit_route_cost", ccx))
        self.assertTrue(err)
        _, err, _ = asyncio.run(_call("circuit_route_cost", {**base, "two_qubit_error": True}))
        self.assertTrue(err)
        nomap = {k: v for k, v in base.items() if k != "topology"}
        _, err, _ = asyncio.run(_call("circuit_route_cost", nomap))
        self.assertTrue(err)


class RouteCostUnitTests(unittest.TestCase):
    def test_circuito_ya_compatible_no_cuesta_nada(self):
        out = api.circuit_route_cost(_req(("cx", [0, 1])), 0.001, 0.01, topology="line")
        self.assertEqual((out["swaps_inserted"], out["success_drop"]), (0, 0.0))
        self.assertEqual(out["before"], out["after"])

    def test_share_swaps_nunca_cuesta_mas(self):
        req = _req(("cx", [0, 2]), ("cx", [0, 2]))
        plain = api.circuit_route_cost(req, 0.001, 0.01, topology="line")
        shared = api.circuit_route_cost(req, 0.001, 0.01, topology="line", share_swaps=True)
        self.assertLess(shared["swaps_inserted"], plain["swaps_inserted"])
        self.assertLess(shared["success_drop"], plain["success_drop"])

    def test_entrada_intacta(self):
        req = _req(*_GATES)
        copia = json.loads(json.dumps(req))
        api.circuit_route_cost(req, 0.001, 0.01, topology="line")
        self.assertEqual(req, copia)

    def test_anunciada(self):
        self.assertIn("circuit_route_cost", json.dumps(api.circuit_capabilities()))


if __name__ == "__main__":
    unittest.main()
