"""circuit_choose_target con restore=false: costear base y distribucion sin restaurar."""

import asyncio
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client

GATES = (("cx", [1, 2]), ("cx", [3, 2]), ("cx", [0, 2]), ("cx", [0, 3]), ("cx", [0, 1]))
BASES = [["cx", "h", "x"]]


class ChooseTargetNoRestoreTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_elegir_destino_sin_restaurar(self):
        circuit = _req(*GATES, qubits=4)
        args = {"request": circuit, "bases": BASES, "topology": "line"}
        base = _ok("circuit_choose_target", args)["options"][0]
        out = _ok("circuit_choose_target", {**args, "restore": False})["options"][0]
        # misma entrada: sin restaurar baja el coste del destino elegido
        self.assertEqual((base["swaps_inserted"], base["two_qubit_gates"]), (4, 17))
        self.assertEqual((out["swaps_inserted"], out["two_qubit_gates"]), (2, 11))
        # controles negativos
        for extra in ({"restore": "no"}, {"restore": False, "adapt": True}):
            _, err, _ = asyncio.run(_call("circuit_choose_target", {**args, **extra}))
            self.assertTrue(err)

    def test_regresion_restore_por_defecto(self):
        circuit = _req(*GATES, qubits=4)
        self.assertEqual(
            api.circuit_choose_target(circuit, BASES, topology="line"),
            api.circuit_choose_target(circuit, BASES, topology="line", restore=True))
        with self.assertRaises(ValueError):
            api.circuit_choose_target(circuit, BASES, topology="line", restore=1)


if __name__ == "__main__":
    unittest.main()
