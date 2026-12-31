"""circuit_choose_basis: compara bases nativas candidatas y elige la de adaptacion mas barata."""

import asyncio
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client

CIRCUITO = (("swap", [0, 1]), ("cx", [0, 1]))


class ElegirBaseTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_elegir_base(self):
        req = _req(*CIRCUITO, qubits=2)
        bases = [["h", "cz"], ["h", "cx"], ["t"]]
        out = _ok("circuit_choose_basis", {"request": req, "bases": bases})
        por_indice = {o["index"]: o for o in out["options"]}
        # swap -> 3 cx, cx se queda: 4 dos-qubits y 4 puertas en h,cx
        self.assertEqual((por_indice[1]["feasible"], por_indice[1]["two_qubit_gates"],
                          por_indice[1]["gate_count"]), (True, 4, 4))
        # h,cz: los 4 cx pasan a h cz h, mismos 4 dos-qubits pero 12 puertas
        self.assertEqual((por_indice[0]["two_qubit_gates"], por_indice[0]["gate_count"]), (4, 12))
        # sin h ni cz/cx no hay reescritura posible
        self.assertFalse(por_indice[2]["feasible"])
        self.assertIn("cannot be rewritten", por_indice[2]["reason"])
        self.assertEqual(out["best"], 1)
        # control negativo: ninguna base sirve -> best nulo
        nada = _ok("circuit_choose_basis", {"request": req, "bases": [["t"], ["x"]]})
        self.assertIsNone(nada["best"])
        # argumentos invalidos: error por MCP
        _, err, _ = asyncio.run(_call("circuit_choose_basis", {"request": req, "bases": []}))
        self.assertTrue(err)

    def test_api_elegir_base_regresion(self):
        req = _req(*CIRCUITO, qubits=2)
        salida = api.circuit_choose_basis(req, [["h", "cx"], ["h", "cz"]])
        # coincide con circuit_rebase por separado
        solo = api.circuit_rebase(req, ["h", "cz"])
        self.assertEqual(salida["options"][1]["gate_count"], solo["gate_count"]["after"])
        self.assertEqual(salida["options"][1]["depth"], solo["depth"]["after"])
        # una base ya satisfecha no cambia el circuito: gana por menos puertas
        listo = api.circuit_choose_basis(_req(("cx", [0, 1]), qubits=2), [["h", "cz"], ["cx"]])
        self.assertEqual((listo["best"], listo["options"][1]["gate_count"]), (1, 1))
        with self.assertRaises(ValueError):
            api.circuit_choose_basis(req, [])
        with self.assertRaises(ValueError):
            api.circuit_choose_basis(req, [["h"]] * 7)
        with self.assertRaises(ValueError):
            api.circuit_choose_basis(req, ["h"])
        self.assertIn("circuit_choose_basis", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
