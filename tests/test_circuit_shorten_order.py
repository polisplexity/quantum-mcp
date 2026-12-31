"""circuit_shorten_order: busca solo un orden de puertas mas rapido y equivalente."""

import asyncio
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client

# 0:cx(0,1) 1:cx(0,2) 2:cx(2,3); los dos primeros conmutan (mismo control)
CIRCUITO = (("cx", [0, 1]), ("cx", [0, 2]), ("cx", [2, 3]))
TIEMPOS = {"cx": 5}


class AcortarOrdenTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_orden_mas_rapido(self):
        req = _req(*CIRCUITO, qubits=4)
        out = _ok("circuit_shorten_order", {"request": req, "durations": TIEMPOS})
        self.assertTrue(out["improved"])
        self.assertEqual((out["makespan_before"], out["makespan_after"], out["saved"]),
                         (15.0, 10.0, 5.0))
        self.assertEqual(out["swaps"], [{"first": 0, "second": 1, "gates": ["cx", "cx"]}])
        self.assertEqual([g["qubits"] for g in out["request"]["gates"]],
                         [[0, 2], [0, 1], [2, 3]])
        # control negativo: cadena que no conmuta, nada cambia
        cadena = _req(("cx", [0, 1]), ("cx", [1, 2]), ("cx", [2, 3]), qubits=4)
        quieto = _ok("circuit_shorten_order", {"request": cadena, "durations": TIEMPOS})
        self.assertFalse(quieto["improved"])
        self.assertEqual((quieto["saved"], quieto["swaps"], quieto["request"]),
                         (0.0, [], cadena))
        # tiempos ausentes: error por MCP
        _, err, _ = asyncio.run(_call("circuit_shorten_order",
                                      {"request": req, "durations": {}}))
        self.assertTrue(err)

    def test_api_acortar_orden_regresion(self):
        req = _req(*CIRCUITO, qubits=4)
        salida = api.circuit_shorten_order(req, TIEMPOS)
        # el resultado es equivalente y concuerda con circuit_duration
        self.assertTrue(api.circuit_equivalent(req, salida["request"])["equivalent"])
        self.assertEqual(salida["makespan_after"],
                         api.circuit_duration(salida["request"], TIEMPOS)["makespan"])
        # ya rapido: idempotente
        otra = api.circuit_shorten_order(salida["request"], TIEMPOS)
        self.assertFalse(otra["improved"])
        self.assertEqual(otra["request"], salida["request"])
        self.assertIn("circuit_shorten_order", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
