"""circuit_dependencies: grafo explicito de dependencias entre puertas."""

import asyncio
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client

# 0:h(0)  1:x(2)  2:cx(0,1)  3:cx(1,2)
CIRCUITO = (("h", [0]), ("x", [2]), ("cx", [0, 1]), ("cx", [1, 2]))


class DependenciasTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_dependencias_circuito(self):
        out = _ok("circuit_dependencies", {"request": _req(*CIRCUITO, qubits=3)})
        by = {g["index"]: g for g in out["gates"]}
        self.assertEqual(out["roots"], [0, 1])
        self.assertEqual(out["leaves"], [3])
        self.assertEqual(out["edges"], 3)
        self.assertEqual(by[2]["after"], [{"gate": 0, "via": [0]}])
        # cx(1,2) espera a cx(0,1) por el qubit 1 y a x(2) por el qubit 2
        self.assertEqual(by[3]["after"], [{"gate": 1, "via": [2]}, {"gate": 2, "via": [1]}])
        # h(0) y x(2) no se afectan entre si: se pueden reordenar o paralelizar
        self.assertEqual(by[0]["unrelated_to"], [1])
        self.assertEqual(by[1]["unrelated_to"], [0, 2])
        # una puerta de tres qubits y un indice fuera de rango se tratan en MCP
        _, err, _ = asyncio.run(_call("circuit_dependencies", {
            "request": _req(("x", [5]), qubits=2)}))
        self.assertTrue(err)

    def test_api_dependencias_regresion(self):
        # dependencia transitiva: x(0) -> cx(0,1) -> x(1); x(0) y x(1) siguen relacionadas
        cadena = api.circuit_dependencies(_req(("x", [0]), ("cx", [0, 1]), ("x", [1]), qubits=2))
        self.assertEqual(cadena["roots"], [0])
        self.assertTrue(all(g["unrelated_to"] == [] for g in cadena["gates"]))
        self.assertEqual(cadena["edges"], 2)
        # un cx con ambos qubits ya usados por la misma puerta anterior da un solo enlace
        doble = api.circuit_dependencies(_req(("cx", [0, 1]), ("cx", [0, 1]), qubits=2))
        self.assertEqual(doble["gates"][1]["after"], [{"gate": 0, "via": [0, 1]}])
        self.assertEqual(doble["edges"], 1)
        # circuito vacio
        vacio = api.circuit_dependencies(_req(qubits=1))
        self.assertEqual((vacio["gates"], vacio["roots"], vacio["leaves"], vacio["edges"]),
                         ([], [], [], 0))
        # puertas independientes: todas raices y hojas
        libres = api.circuit_dependencies(_req(("x", [0]), ("x", [1]), qubits=2))
        self.assertEqual((libres["roots"], libres["leaves"]), ([0, 1], [0, 1]))
        with self.assertRaises(ValueError):
            api.circuit_dependencies(_req(("x", [3]), qubits=2))
        self.assertIn("circuit_dependencies", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
