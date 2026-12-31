"""circuit_product_blocks: factorizacion exacta en bloques producto. Local, sin hardware."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits, "shots": 64, "seed": 7,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


# Estado de paridad par en 3 qubits: (|000>+|011>+|101>+|110>)/2, sin correlacion por pares.
PARITY = (("h", [0]), ("h", [1]), ("cx", [0, 2]), ("cx", [1, 2]))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class ProductBlocksMcpTests(unittest.TestCase):
    def test_mcp_uso_bloques_producto(self):
        _, err, text = asyncio.run(_call(
            "circuit_product_blocks",
            {"request": _req(("h", [0]), ("cx", [0, 1]), ("h", [2]))}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["blocks"], [[0, 1], [2]])
        self.assertIs(out["is_product"], True)
        self.assertEqual(out["largest_block"], 2)

    def test_mcp_rechaza_circuito_ancho(self):
        _, err, text = asyncio.run(_call("circuit_product_blocks",
                                         {"request": _req(("h", [0]), qubits=7)}))
        self.assertTrue(err)
        self.assertIn("at most 6", text)


class ProductBlocksTests(unittest.TestCase):
    def test_paridad_queda_en_un_bloque_y_coincide_con_grupos_por_pares(self):
        request = _req(*PARITY)
        self.assertEqual(api.circuit_product_blocks(request)["blocks"], [[0, 1, 2]])
        self.assertEqual(api.circuit_correlation_groups(request)["groups"], [[0, 1, 2]])

    def test_producto_total_y_orden_estable(self):
        out = api.circuit_product_blocks(_req(("x", [2]), ("h", [1])))
        self.assertEqual(out["blocks"], [[0], [1], [2]])
        out = api.circuit_product_blocks(_req(("h", [2]), ("cx", [2, 0])))
        self.assertEqual(out["blocks"], [[0, 2], [1]])

    def test_circuito_vacio_y_unico_bloque(self):
        self.assertEqual(api.circuit_product_blocks(_req())["blocks"], [[0], [1], [2]])
        out = api.circuit_product_blocks(
            _req(("h", [0]), ("cx", [0, 1]), ("cx", [1, 2])))
        self.assertEqual(out["blocks"], [[0, 1, 2]])
        self.assertIs(out["is_product"], False)

    def test_entrelazar_y_deshacer_regresa_a_producto(self):
        gates = [("h", [0]), ("cx", [0, 1]), ("cx", [0, 1]), ("h", [0])]
        self.assertEqual(api.circuit_product_blocks(_req(*gates, qubits=2))["blocks"],
                         [[0], [1]])

    def test_registrada_en_capacidades(self):
        self.assertIn("circuit_product_blocks", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
