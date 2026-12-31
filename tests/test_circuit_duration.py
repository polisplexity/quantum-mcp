"""circuit_duration: calendario ASAP con tiempos reales por tipo de puerta."""

import asyncio
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client

T = {"x": 1, "t": 10, "cx": 5}
# capa critica (profundidad): x x x cx; ponderada por tiempo: t cx
LENTA = (("x", [0]), ("x", [0]), ("x", [0]), ("t", [1]), ("cx", [0, 1]))


class DuracionTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_duracion_circuito(self):
        out = _ok("circuit_duration", {"request": _req(*LENTA, qubits=2), "durations": T,
                                       "coherence_time": 20})
        self.assertEqual(out["makespan"], 15)  # t (10) + cx (5), no x x x cx (8)
        self.assertEqual(out["critical_path"], [3, 4])
        self.assertEqual([(r["start"], r["end"]) for r in out["schedule"]],
                         [(0, 1), (1, 2), (2, 3), (0, 10), (10, 15)])
        self.assertEqual([r["idle"] for r in out["per_qubit"]], [7, 0])
        self.assertEqual(out["makespan_over_coherence"], 0.75)
        self.assertTrue(out["within_coherence"])
        # el calendario por capas no distingue: profundidad 4 pero la ruta lenta es otra
        self.assertEqual(_ok("circuit_layers", {"request": _req(*LENTA, qubits=2)})["depth"], 4)
        stricter = _ok("circuit_duration", {"request": _req(*LENTA, qubits=2),
                                            "durations": T, "coherence_time": 15})
        self.assertFalse(stricter["within_coherence"])
        # falta el tiempo de una puerta usada y un tiempo booleano se rechazan en MCP
        for bad in ({"x": 1, "t": 10}, {**T, "cx": True}, {**T, "cx": 0}):
            _, err, _ = asyncio.run(_call("circuit_duration", {
                "request": _req(*LENTA, qubits=2), "durations": bad}))
            self.assertTrue(err)

    def test_api_duracion_regresion(self):
        simple = api.circuit_duration(_req(("x", [0]), ("x", [0]), qubits=1), {"x": 2.5})
        self.assertEqual((simple["makespan"], simple["critical_path"]), (5, [0, 1]))
        self.assertNotIn("within_coherence", simple)
        # circuito vacio: sin tiempo ni ruta
        vacio = api.circuit_duration(_req(qubits=1), {})
        self.assertEqual((vacio["makespan"], vacio["critical_path"]), (0, []))
        self.assertEqual(vacio["per_qubit"][0]["idle_share"], 0.0)
        # un qubit ocioso cuya espera sola alcanza la coherencia
        wait = api.circuit_duration(
            _req(("x", [0]), ("x", [0]), ("x", [1]), qubits=2), {"x": 4}, coherence_time=4)
        self.assertEqual(wait["idle_exceeds_coherence"], [1])
        # tipos de puerta de sobra se ignoran; los usados deben estar
        api.circuit_duration(_req(("x", [0]), qubits=1), {"x": 1, "cx": 3})
        for bad in ({}, {"x": -1}, {"x": float("nan")}, {"x": float("inf")}, {"x": "1"}):
            with self.assertRaises(ValueError):
                api.circuit_duration(_req(("x", [0]), qubits=1), bad)
        with self.assertRaises(ValueError):
            api.circuit_duration(_req(("x", [0]), qubits=1), {"x": 1}, coherence_time=0)
        self.assertIn("circuit_duration", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
