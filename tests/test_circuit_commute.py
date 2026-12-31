"""circuit_commute: decide si dos puertas de un circuito se pueden intercambiar, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CommuteMcpTests(unittest.TestCase):
    def test_mcp_decide_si_dos_puertas_conmutan_uso_circuit_commute(self):
        # oraculo a mano: z en el control de un cx conmuta; x en el control no
        req = _req(("z", [0]), ("cx", [0, 1]), ("x", [0]))
        tools, err, text = asyncio.run(_call("circuit_commute",
                                             {"request": req, "first": 0, "second": 1}))
        self.assertIn("circuit_commute", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual((out["disjoint"], out["commute"], out["swap_equivalent"]),
                         (False, True, True))
        _, err, text = asyncio.run(_call("circuit_commute",
                                         {"request": req, "first": 1, "second": 2}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual((out["commute"], out["swap_equivalent"]), (False, False))

    def test_mcp_rechaza_posicion_fuera_de_rango(self):
        req = _req(("h", [0]), ("t", [1]))
        _, err, _ = asyncio.run(_call("circuit_commute",
                                      {"request": req, "first": 0, "second": 5}))
        self.assertTrue(err)


class CommuteUnitTests(unittest.TestCase):
    def test_disjuntas_siempre_conmutan(self):
        out = api.circuit_commute(_req(("h", [0]), ("t", [2])), 0, 1)
        self.assertEqual((out["disjoint"], out["commute"]), (True, True))

    def test_x_y_z_anticonmutan_pero_se_pueden_reordenar(self):
        out = api.circuit_commute(_req(("x", [0]), ("z", [0])), 0, 1)
        self.assertEqual((out["commute"], out["swap_equivalent"]), (False, True))

    def test_x_en_el_objetivo_de_cx_conmuta_y_h_no(self):
        req = _req(("cx", [0, 1]), ("x", [1]), ("h", [1]))
        self.assertTrue(api.circuit_commute(req, 0, 1)["commute"])
        self.assertFalse(api.circuit_commute(req, 0, 2)["swap_equivalent"])

    def test_mismas_puertas_conmutan_y_orden_de_indices_no_importa(self):
        req = _req(("t", [0]), ("s", [0]))
        self.assertTrue(api.circuit_commute(req, 0, 1)["commute"])
        self.assertTrue(api.circuit_commute(req, 1, 0)["commute"])

    def test_dos_cx_con_control_compartido_y_ccx(self):
        req = _req(("cx", [0, 1]), ("cx", [0, 2]), ("ccx", [0, 1, 2]))
        self.assertTrue(api.circuit_commute(req, 0, 1)["commute"])
        self.assertFalse(api.circuit_commute(req, 0, 2)["commute"])  # cx cambia q1, control del ccx

    def test_entradas_invalidas(self):
        req = _req(("h", [0]), ("t", [1]))
        for first, second in ((0, 0), (-1, 1), (0, 2), (True, 1), (0.0, 1), ("0", 1)):
            with self.assertRaises(ValueError):
                api.circuit_commute(req, first, second)


if __name__ == "__main__":
    unittest.main()
