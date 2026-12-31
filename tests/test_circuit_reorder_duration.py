"""circuit_reorder_duration: cuanto tiempo ahorra un orden nuevo de puertas, si es valido."""

import asyncio
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client

# 0:cx(0,1) 1:cx(0,2) 2:cx(2,3); los dos primeros comparten control y conmutan
CIRCUITO = (("cx", [0, 1]), ("cx", [0, 2]), ("cx", [2, 3]))
TIEMPOS = {"cx": 5}


class ReordenarDuracionTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_ahorro_por_reorden(self):
        req = _req(*CIRCUITO, qubits=4)
        out = _ok("circuit_reorder_duration",
                  {"request": req, "order": [1, 0, 2], "durations": TIEMPOS})
        self.assertTrue(out["equivalent"])
        self.assertEqual((out["makespan_before"], out["makespan_after"], out["saved"]),
                         (15.0, 10.0, 5.0))
        self.assertEqual([g["qubits"] for g in out["request"]["gates"]],
                         [[0, 2], [0, 1], [2, 3]])
        # el orden original no ahorra nada
        igual = _ok("circuit_reorder_duration",
                    {"request": req, "order": [0, 1, 2], "durations": TIEMPOS})
        self.assertEqual(igual["saved"], 0.0)
        # control negativo: invertir cx(0,2) y cx(2,3) no conmuta, sin tiempos y circuito igual
        malo = _ok("circuit_reorder_duration",
                   {"request": req, "order": [0, 2, 1], "durations": TIEMPOS})
        self.assertFalse(malo["equivalent"])
        self.assertIsNone(malo["makespan_after"])
        self.assertEqual(malo["request"], req)
        # tiempos que faltan: error por MCP
        _, err, _ = asyncio.run(_call("circuit_reorder_duration",
                                      {"request": req, "order": [1, 0, 2], "durations": {}}))
        self.assertTrue(err)

    def test_api_reordenar_duracion_regresion(self):
        req = _req(*CIRCUITO, qubits=4)
        salida = api.circuit_reorder_duration(req, [1, 0, 2], TIEMPOS)
        self.assertEqual(salida["makespan_before"], api.circuit_duration(req, TIEMPOS)["makespan"])
        self.assertEqual(salida["makespan_after"],
                         api.circuit_duration(salida["request"], TIEMPOS)["makespan"])
        # un orden mas lento da ahorro negativo: el original ya era el rapido
        lento = _req(("cx", [0, 2]), ("cx", [0, 1]), ("cx", [2, 3]), qubits=4)
        self.assertEqual(api.circuit_reorder_duration(lento, [1, 0, 2], TIEMPOS)["saved"], -5.0)
        with self.assertRaises(ValueError):
            api.circuit_reorder_duration(req, [0, 0, 1], TIEMPOS)
        self.assertIn("circuit_reorder_duration", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
