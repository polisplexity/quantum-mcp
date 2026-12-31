"""circuit_unitary_factors: grupos de qubits independientes del unitario."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


# cx(0,1) dos veces es la identidad: el cableado conecta 0 y 1 pero no son factores unidos
CANCELA = _req(("cx", [0, 1]), ("cx", [0, 1]), ("h", [2]))


class UnitaryFactorsApiTests(unittest.TestCase):
    def test_cancelacion_deja_todo_independiente(self):
        out = api.circuit_unitary_factors(CANCELA)
        self.assertEqual(out["factors"], [[0], [1], [2]])
        self.assertTrue(out["independent"])
        self.assertEqual(out["entangling_qubits"], [])

    def test_entrelazador_une_su_par(self):
        out = api.circuit_unitary_factors(_req(("cx", [0, 1]), ("h", [2])))
        self.assertEqual(out["factors"], [[0, 1], [2]])
        self.assertEqual(out["entangling_qubits"], [0, 1])

    def test_swap_no_local_une_los_extremos(self):
        out = api.circuit_unitary_factors(_req(("swap", [0, 2]), ("x", [1])))
        self.assertEqual(out["factors"], [[0, 2], [1]])

    def test_todo_conectado_no_es_independiente(self):
        out = api.circuit_unitary_factors(_req(("cx", [0, 1]), ("cx", [1, 2])))
        self.assertEqual(out["factors"], [[0, 1, 2]])
        self.assertFalse(out["independent"])

    def test_difiere_de_componentes_por_cableado(self):
        wiring = api.circuit_components(CANCELA)
        self.assertNotEqual(wiring.get("components"), api.circuit_unitary_factors(CANCELA)["factors"])

    def test_limite_de_qubits_se_rechaza(self):
        with self.assertRaises(ValueError):
            api.circuit_unitary_factors(_req(("h", [0]), qubits=5))
        with self.assertRaises(ValueError):
            api.circuit_unitary_factors(_req(("h", [0]), qubits=1))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class UnitaryFactorsMcpTests(unittest.TestCase):
    def test_uso_factores_unitarios(self):
        tools, err, text = asyncio.run(_call("circuit_unitary_factors", {"request": CANCELA}))
        self.assertFalse(err, text)
        self.assertIn("circuit_unitary_factors", tools)
        out = json.loads(text)
        self.assertEqual(out["factors"], [[0], [1], [2]])
        _, err, _ = asyncio.run(_call("circuit_unitary_factors", {"request": {"qubits": 0}}))
        self.assertTrue(err)
