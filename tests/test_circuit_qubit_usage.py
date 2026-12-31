"""circuit_qubit_usage: uso por qubit de un circuito, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}



@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class QubitUsageMcpTests(unittest.TestCase):
    def test_mcp_detecta_qubit_ocioso_uso_circuit_qubit_usage(self):
        req = _req(("h", [0]), ("cx", [0, 1]), ("x", [1]))
        tools, err, text = asyncio.run(_call("circuit_qubit_usage", {"request": req}))
        self.assertIn("circuit_qubit_usage", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["idle_qubits"], [2])
        self.assertEqual(out["busiest"], 0)
        self.assertEqual([r["gates"] for r in out["qubits"]], [2, 2, 0])
        self.assertEqual(out["qubits"][1]["first"], 1)
        self.assertEqual(out["qubits"][1]["last"], 2)
        self.assertEqual(out["qubits"][1]["two_qubit"], 1)

    def test_mcp_rechaza_circuito_invalido(self):
        bad = _req(("cx", [0, 5]))
        _, err, _ = asyncio.run(_call("circuit_qubit_usage", {"request": bad}))
        self.assertTrue(err)


class QubitUsageUnitTests(unittest.TestCase):
    def test_circuito_vacio_todo_ocioso_sin_mas_activo(self):
        out = api.circuit_qubit_usage(_req())
        self.assertEqual(out["idle_qubits"], [0, 1, 2])
        self.assertIsNone(out["busiest"])
        self.assertEqual(out["gates_total"], 0)

    def test_empate_gana_el_indice_menor_y_la_entrada_no_cambia(self):
        a = _req(("x", [2]), ("x", [1]))
        before = json.dumps(a)
        out = api.circuit_qubit_usage(a)
        self.assertEqual(out["busiest"], 1)
        self.assertEqual(out["idle_qubits"], [0])
        self.assertEqual(json.dumps(a), before)

    def test_anunciada_en_capacidades(self):
        self.assertIn("circuit_qubit_usage", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
