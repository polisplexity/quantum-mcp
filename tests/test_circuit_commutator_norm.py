"""circuit_commutator_norm: tamano exacto de AB - BA conservando la fase. Local, sin hardware."""

import asyncio
import json
import math
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=1):
    return {**api.circuit_example(), "qubits": qubits, "shots": 64, "seed": 7,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class ConmutadorMcpTests(unittest.TestCase):
    def test_mcp_uso_norma_conmutador(self):
        _, err, text = asyncio.run(_call(
            "circuit_commutator_norm",
            {"first": _req(("x", [0])), "second": _req(("z", [0]))}))
        self.assertFalse(err, text)
        out = json.loads(text)
        # oraculo independiente: XZ - ZX = -2iY, cuyas dos entradas no nulas miden 2
        self.assertAlmostEqual(out["max_entry"], 2.0, places=8)
        self.assertAlmostEqual(out["frobenius"], math.sqrt(8), places=6)
        self.assertFalse(out["commute_exactly"])

    def test_mcp_rechaza_anchos_distintos(self):
        _, err, text = asyncio.run(_call(
            "circuit_commutator_norm",
            {"first": _req(("x", [0])), "second": _req(("x", [0]), qubits=2)}))
        self.assertTrue(err)
        self.assertIn("same qubits", text)


class ConmutadorTests(unittest.TestCase):
    def test_x_y_z_anticonmutan_aunque_conmuten_salvo_fase(self):
        out = api.circuit_commutator_norm(_req(("x", [0])), _req(("z", [0])))
        self.assertFalse(out["commute_exactly"])
        # circuit_blocks_commute perdona la fase: aqui se distingue
        self.assertTrue(api.circuit_blocks_commute(_req(("x", [0])), _req(("z", [0])))["commute"])

    def test_puertas_en_qubits_distintos_conmutan(self):
        out = api.circuit_commutator_norm(_req(("z", [0]), qubits=2), _req(("x", [1]), qubits=2))
        self.assertTrue(out["commute_exactly"])
        self.assertEqual(out["max_entry"], 0.0)
        self.assertEqual(out["frobenius"], 0.0)

    def test_mismo_bloque_conmuta_consigo_mismo_y_h_con_x_no(self):
        h = _req(("h", [0]))
        self.assertTrue(api.circuit_commutator_norm(h, h)["commute_exactly"])
        out = api.circuit_commutator_norm(h, _req(("x", [0])))
        # HX - XH = (Z - ... ) con HX = ZH: diferencia (Z-X)H/... tiene entradas no nulas
        self.assertFalse(out["commute_exactly"])
        self.assertGreater(out["max_entry"], 0.5)

    def test_cx_con_x_en_el_objetivo_conmuta_y_en_el_control_no(self):
        cx = _req(("cx", [0, 1]), qubits=2)
        self.assertTrue(api.circuit_commutator_norm(
            cx, _req(("x", [1]), qubits=2))["commute_exactly"])
        out = api.circuit_commutator_norm(cx, _req(("x", [0]), qubits=2))
        self.assertFalse(out["commute_exactly"])
        self.assertAlmostEqual(out["max_entry"], 1.0, places=8)

    def test_rechazos(self):
        with self.assertRaises(ValueError):
            api.circuit_commutator_norm(_req(("x", [0])), _req(("x", [0]), qubits=2))
        with self.assertRaises(ValueError):
            api.circuit_commutator_norm(_req(("x", [0]), qubits=7), _req(("z", [0]), qubits=7))

    def test_registrada_en_capacidades(self):
        self.assertIn("circuit_commutator_norm", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
