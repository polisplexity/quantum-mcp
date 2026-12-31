"""circuit_layers: planificacion del circuito en capas paralelas, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class LayersMcpTests(unittest.TestCase):
    def test_mcp_agrupa_en_capas_uso_layer_schedule(self):
        circuit = _req(("h", [0]), ("h", [1]), ("cx", [0, 1]), ("x", [2]), ("cx", [1, 2]))
        tools, err, text = asyncio.run(_call("circuit_layers", {"request": circuit}))
        self.assertIn("circuit_layers", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        # antes: solo se conocia la profundidad total; ahora se ve que puertas comparten capa
        self.assertEqual([[g["index"] for g in layer] for layer in out["layers"]],
                         [[0, 1, 3], [2], [4]])
        self.assertEqual(out["depth"], 3)
        self.assertEqual(out["max_width"], 3)
        # control negativo: no coincide con una capa por puerta
        self.assertNotEqual(out["depth"], len(circuit["gates"]))

    def test_mcp_rechaza_circuito_invalido(self):
        _, err, _ = asyncio.run(_call("circuit_layers", {
            "request": _req(("cx", [0, 0]))}))
        self.assertTrue(err)


class LayersUnitTests(unittest.TestCase):
    def test_coincide_con_la_profundidad_de_validate(self):
        circuit = _req(("h", [0]), ("cx", [0, 1]), ("cx", [1, 2]), ("h", [0]), ("x", [2]))
        self.assertEqual(api.circuit_layers(circuit)["depth"],
                         api.circuit_validate(circuit)["resources"]["depth"])

    def test_dependencia_en_serie_una_puerta_por_capa(self):
        out = api.circuit_layers(_req(("h", [0]), ("t", [0]), ("s", [0])))
        self.assertEqual(out["depth"], 3)
        self.assertEqual(out["max_width"], 1)

    def test_circuito_vacio(self):
        out = api.circuit_layers(_req())
        self.assertEqual((out["layers"], out["depth"], out["max_width"]), ([], 0, 0))

    def test_declarada_en_capacidades(self):
        self.assertIn("circuit_layers", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
