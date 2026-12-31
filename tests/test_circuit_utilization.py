"""circuit_utilization: cuanto del calendario profundidad x qubits se ocupa de verdad."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


# Capas ASAP: cx01 | h0 | cx10 | cx12 -> profundidad 4; casillas ocupadas 2+1+2+2 = 7 de 12.
LINEAR = _req(("cx", [0, 1]), ("h", [0]), ("cx", [1, 0]), ("cx", [1, 2]))
PARALLEL = _req(("h", [0]), ("h", [1]), ("h", [2]))


class UtilizationApiTests(unittest.TestCase):
    def test_ocupacion_calculada_a_mano(self):
        out = api.circuit_utilization(LINEAR)
        self.assertEqual((out["depth"], out["gates"]), (4, 4))
        self.assertEqual(out["utilization"], round(7 / 12, 6))
        self.assertEqual(out["mean_width"], 1.0)
        self.assertEqual([r["gates"] for r in out["per_qubit"]], [3, 3, 1])
        self.assertEqual([r["busy"] for r in out["per_qubit"]], [0.75, 0.75, 0.25])
        self.assertEqual((out["least_busy"], out["most_busy"]), (2, 0))

    def test_circuito_totalmente_paralelo_llena_todo(self):
        out = api.circuit_utilization(PARALLEL)
        self.assertEqual((out["depth"], out["utilization"], out["mean_width"]), (1, 1.0, 3.0))

    def test_sin_puertas_no_inventa_razones(self):
        out = api.circuit_utilization(_req())
        self.assertEqual((out["depth"], out["utilization"], out["mean_width"]), (0, None, None))
        self.assertEqual((out["least_busy"], out["most_busy"]), (None, None))
        self.assertEqual([r["busy"] for r in out["per_qubit"]], [None, None, None])

    def test_rechazos(self):
        with self.assertRaises(ValueError):
            api.circuit_utilization(_req(("cx", [0, 5])))

    def test_regresion_profundidad_como_circuit_resources(self):
        self.assertEqual(api.circuit_utilization(LINEAR)["depth"],
                         api.circuit_resources(LINEAR)["depth"])


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class UtilizationMcpTests(unittest.TestCase):
    def test_uso_utilizacion_calendario(self):
        tools, err, text = asyncio.run(_call("circuit_utilization", {"request": LINEAR}))
        self.assertFalse(err, text)
        self.assertIn("circuit_utilization", tools)
        out = json.loads(text)
        self.assertEqual((out["depth"], out["utilization"]), (4, round(7 / 12, 6)))
        self.assertEqual((out["least_busy"], out["most_busy"]), (2, 0))
        _, err, _ = asyncio.run(_call("circuit_utilization",
                                      {"request": _req(("cx", [0, 5]))}))
        self.assertTrue(err)
