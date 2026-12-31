"""circuit_best_layout con restore=false: elegir cables puntuando el enrutado sin restaurar."""

import asyncio
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client

GATES = (("x", [0]), ("cx", [0, 3]), ("cx", [0, 3]), ("cx", [3, 1]))


class BestLayoutNoRestoreTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_distribuir_sin_restaurar(self):
        circuit = _req(*GATES, qubits=4)
        base = _ok("circuit_best_layout", {"request": circuit, "topology": "line"})
        out = _ok("circuit_best_layout", {"request": circuit, "topology": "line",
                                          "restore": False})
        # misma entrada: el coste de la identidad baja de 10 a 4 SWAP al no restaurar
        self.assertEqual(base["swaps_identity"], 10)
        self.assertEqual(out["swaps_identity"], 4)
        self.assertEqual(out["swaps_best"], 0)
        self.assertTrue(out["improved"])
        # el circuito reetiquetado se enruta sin SWAP y es equivalente al original salvo cables
        routed = _ok("circuit_route", {"request": out["request"], "topology": "line",
                                       "restore": False})
        self.assertEqual(routed["swaps_inserted"], 0)
        # controles negativos
        for extra in ({"restore": "no"}, {"restore": False, "share_swaps": True}):
            _, err, _ = asyncio.run(_call("circuit_best_layout", {
                "request": circuit, "topology": "line", **extra}))
            self.assertTrue(err)

    def test_regresion_restore_por_defecto(self):
        circuit = _req(*GATES, qubits=4)
        self.assertEqual(api.circuit_best_layout(circuit, topology="line"),
                         api.circuit_best_layout(circuit, topology="line", restore=True))
        with self.assertRaises(ValueError):
            api.circuit_best_layout(circuit, topology="line", restore=1)


if __name__ == "__main__":
    unittest.main()
