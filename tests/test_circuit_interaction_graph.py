"""circuit_interaction_graph: cuantas veces interactua cada par de qubits."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


# cx(0,1) dos veces, cx(1,2) una vez, h(0) sin pareja.
LINEAR = _req(("cx", [0, 1]), ("h", [0]), ("cx", [1, 0]), ("cx", [1, 2]))
SINGLES = _req(("h", [0]), ("x", [1]))


class InteractionGraphApiTests(unittest.TestCase):
    def test_conteo_por_par_sin_importar_direccion(self):
        out = api.circuit_interaction_graph(LINEAR)
        self.assertEqual(out["pairs"], [{"qubits": [0, 1], "count": 2},
                                        {"qubits": [1, 2], "count": 1}])
        self.assertEqual(out["busiest"], [0, 1])
        self.assertEqual(out["degree"], [1, 2, 1])
        self.assertEqual(out["isolated"], [])

    def test_sin_puertas_de_dos_qubits(self):
        out = api.circuit_interaction_graph(SINGLES)
        self.assertEqual((out["pairs"], out["busiest"], out["isolated"]), ([], None, [0, 1, 2]))

    def test_ccx_cuenta_tres_pares_y_empate_por_menor_par(self):
        out = api.circuit_interaction_graph(_req(("ccx", [2, 0, 1])))
        self.assertEqual([p["qubits"] for p in out["pairs"]], [[0, 1], [0, 2], [1, 2]])
        self.assertEqual(out["busiest"], [0, 1])

    def test_rechazos(self):
        with self.assertRaises(ValueError):
            api.circuit_interaction_graph(_req(("cx", [0, 5])))

    def test_regresion_total_como_circuit_resources(self):
        total = sum(p["count"] for p in api.circuit_interaction_graph(LINEAR)["pairs"])
        self.assertEqual(total, api.circuit_resources(LINEAR)["two_qubit"])


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class InteractionGraphMcpTests(unittest.TestCase):
    def test_uso_grafo_interaccion(self):
        tools, err, text = asyncio.run(_call("circuit_interaction_graph", {"request": LINEAR}))
        self.assertFalse(err, text)
        self.assertIn("circuit_interaction_graph", tools)
        out = json.loads(text)
        self.assertEqual((out["busiest"], out["degree"]), ([0, 1], [1, 2, 1]))
        _, err, _ = asyncio.run(_call("circuit_interaction_graph",
                                      {"request": _req(("cx", [0, 5]))}))
        self.assertTrue(err)
