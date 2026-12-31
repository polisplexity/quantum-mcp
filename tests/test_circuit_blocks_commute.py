"""circuit_blocks_commute: comprobar si dos bloques se pueden ejecutar en cualquier orden."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class BlocksCommuteApiTests(unittest.TestCase):
    def test_z_conmuta_con_cx_por_el_control_y_x_no(self):
        cx = _req(("cx", [0, 1]))
        self.assertTrue(api.circuit_blocks_commute(_req(("z", [0])), cx)["commute"])
        r = api.circuit_blocks_commute(_req(("x", [0])), _req(("h", [0])))
        self.assertFalse(r["commute"])  # XH = HZ: difieren de verdad
        self.assertGreater(r["max_deviation"], 0.1)
        # XZ = -ZX: conmutan salvo fase global, que el criterio ignora (igual que equivalent).
        xz = api.circuit_blocks_commute(_req(("x", [0])), _req(("z", [0])))
        self.assertTrue(xz["commute"])
        self.assertAlmostEqual(abs(xz["global_phase_radians"]), 3.141592653590, places=6)
        self.assertFalse(api.circuit_blocks_commute(_req(("z", [1])), cx)["commute"])

    def test_qubits_disjuntos_y_vacio_conmutan(self):
        self.assertTrue(api.circuit_blocks_commute(_req(("h", [0])), _req(("t", [1])))["commute"])
        self.assertTrue(api.circuit_blocks_commute(_req(), _req(("h", [0])))["commute"])

    def test_rechaza_anchos_distintos_y_entradas_invalidas(self):
        with self.assertRaises(ValueError):
            api.circuit_blocks_commute(_req(("x", [0])), _req(("x", [0]), qubits=3))
        with self.assertRaises(ValueError):
            api.circuit_blocks_commute(_req(("x", [0])), {"qubits": 2})

    def test_regresion_is_inverse_igual(self):
        self.assertTrue(api.circuit_is_inverse(_req(("s", [0])), _req(("sdg", [0])))["inverse"])


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class BlocksCommuteMcpTests(unittest.TestCase):
    def test_uso_bloques_conmutan(self):
        a = _req(("z", [0]))
        b = _req(("cx", [0, 1]))
        self.assertTrue(_ok("circuit_blocks_commute", {"first": a, "second": b})["commute"])
        bad = _ok("circuit_blocks_commute", {"first": _req(("x", [0])), "second": _req(("h", [0]))})
        self.assertFalse(bad["commute"])
        # Cruzado con la simulacion: con CX y X(0) el orden si cambia el resultado medido.
        x, cx = _req(("x", [0])), b
        self.assertFalse(_ok("circuit_blocks_commute", {"first": x, "second": cx})["commute"])
        xy = _ok("circuit_concat", {"first": x, "second": cx})["request"]
        yx = _ok("circuit_concat", {"first": cx, "second": x})["request"]
        self.assertEqual(_ok("circuit_simulate", {"request": xy})["counts"], {"11": 81})
        self.assertEqual(_ok("circuit_simulate", {"request": yx})["counts"], {"01": 81})
        self.assertIn("circuit_blocks_commute", _ok("circuit_capabilities", {})["operations"])
        _, err, _ = asyncio.run(_call("circuit_blocks_commute",
                                      {"first": a, "second": _req(("x", [0]), qubits=3)}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
