"""circuit_soft_dependencies: vecinas que comparten qubit pero pueden intercambiarse."""

import asyncio
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client

# 0:cx(0,1) 1:cx(0,2) 2:x(0) 3:z(0) 4:h(0)
CIRCUITO = (("cx", [0, 1]), ("cx", [0, 2]), ("x", [0]), ("z", [0]), ("h", [0]))


class DependenciasBlandasTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_dependencias_blandas(self):
        out = _ok("circuit_soft_dependencies", {"request": _req(*CIRCUITO, qubits=3)})
        self.assertEqual(out["checked"], 4)
        # mismo control: conmutan exactamente; x y z solo difieren en fase global
        self.assertEqual(out["soft"], [
            {"first": 0, "second": 1, "gates": ["cx", "cx"], "exact": True},
            {"first": 2, "second": 3, "gates": ["x", "z"], "exact": False}])
        # control frente a x sobre el mismo qubit, y z frente a h: no se pueden intercambiar
        self.assertEqual([(p["first"], p["second"]) for p in out["hard"]], [(1, 2), (3, 4)])
        # control negativo: puerta fuera de rango rechazada por MCP
        _, err, _ = asyncio.run(_call("circuit_soft_dependencies", {
            "request": _req(("x", [5]), qubits=2)}))
        self.assertTrue(err)

    def test_api_dependencias_blandas_regresion(self):
        # puertas en qubits distintos no se listan; circuito vacio y de una puerta: nada que mirar
        libres = api.circuit_soft_dependencies(_req(("x", [0]), ("x", [1]), qubits=2))
        self.assertEqual((libres["soft"], libres["hard"], libres["checked"]), ([], [], 0))
        self.assertEqual(api.circuit_soft_dependencies(_req(qubits=1))["checked"], 0)
        self.assertEqual(api.circuit_soft_dependencies(_req(("h", [0]), qubits=1))["checked"], 0)
        # concuerda con circuit_commute y con lo que circuit_move_gate acepta
        req = _req(*CIRCUITO, qubits=3)
        for fila in api.circuit_soft_dependencies(req)["soft"]:
            self.assertTrue(api.circuit_commute(req, fila["first"], fila["second"])["swap_equivalent"])
            self.assertTrue(api.circuit_move_gate(req, fila["first"], fila["second"])["moved"])
        for fila in api.circuit_soft_dependencies(req)["hard"]:
            self.assertFalse(api.circuit_move_gate(req, fila["first"], fila["second"])["moved"])
        self.assertIn("circuit_soft_dependencies", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
