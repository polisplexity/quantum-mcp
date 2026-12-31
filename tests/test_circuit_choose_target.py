"""circuit_choose_target: elige base nativa y disposicion de qubits a la vez para un dispositivo."""

import asyncio
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client

SIN_SWAPS = (("cx", [0, 2]),)
TRIANGULO = (("cx", [0, 2]), ("cx", [0, 1]), ("cx", [1, 2]))


class ElegirDestinoTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_elegir_destino(self):
        bases = [["h", "cz"], ["h", "cx"], ["t"]]
        # cx(0,2) en una linea: la mejor disposicion lo deja sin SWAPs
        out = _ok("circuit_choose_target", {"request": _req(*SIN_SWAPS, qubits=3),
                                            "bases": bases, "topology": "line"})
        por_indice = {o["index"]: o for o in out["options"]}
        self.assertEqual((por_indice[1]["swaps_inserted"], por_indice[1]["two_qubit_gates"],
                          por_indice[1]["gate_count"]), (0, 1, 1))
        self.assertEqual((por_indice[0]["two_qubit_gates"], por_indice[0]["gate_count"]), (1, 3))
        self.assertFalse(por_indice[2]["feasible"])
        self.assertEqual(out["best"], 1)
        # triangulo en una linea: no hay disposicion sin SWAPs; cada SWAP cuesta 3 cx
        tri = _ok("circuit_choose_target", {"request": _req(*TRIANGULO, qubits=3),
                                            "bases": [["h", "cx"]], "topology": "line"})
        op = tri["options"][0]
        self.assertGreater(op["swaps_inserted"], 0)
        self.assertEqual(op["two_qubit_gates"], 3 + 3 * op["swaps_inserted"])
        # control negativo: ninguna base sirve -> best nulo; sin conectividad -> error
        nada = _ok("circuit_choose_target", {"request": _req(*SIN_SWAPS, qubits=3),
                                             "bases": [["t"]], "topology": "line"})
        self.assertIsNone(nada["best"])
        _, err, _ = asyncio.run(_call("circuit_choose_target",
                                      {"request": _req(*SIN_SWAPS, qubits=3), "bases": bases}))
        self.assertTrue(err)

    def test_api_elegir_destino_regresion(self):
        req = _req(*TRIANGULO, qubits=3)
        salida = api.circuit_choose_target(req, [["h", "cx"], ["h", "cz"]], topology="line")
        # coincide con la cadena de operaciones sueltas
        paso = api.circuit_rebase(req, ["h", "cz"])["request"]
        ruta = api.circuit_route(api.circuit_best_layout(paso, topology="line")["request"],
                                 topology="line")
        final = api.circuit_rebase(ruta["request"], ["h", "cz"])
        opcion = salida["options"][1]
        self.assertEqual(opcion["swaps_inserted"], ruta["swaps_inserted"])
        self.assertEqual(opcion["gate_count"], final["gate_count"]["after"])
        with self.assertRaises(ValueError):
            api.circuit_choose_target(req, [], topology="line")
        with self.assertRaises(ValueError):
            api.circuit_choose_target(req, [["h", "cx"]])
        self.assertIn("circuit_choose_target", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
