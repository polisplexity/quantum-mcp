"""circuit_remove_gates: quitar de una vez todas las puertas que coinciden (MCP stdio, Aer local)."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates):
    return {**api.circuit_example(), "qubits": 2, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class RemoveGatesApiTests(unittest.TestCase):
    def test_quita_por_nombre_y_conserva_orden_e_indices(self):
        r = api.circuit_remove_gates(_req(("h", [0]), ("x", [1]), ("h", [1]), ("x", [0])),
                                     gates=["h"])
        self.assertEqual([m["index"] for m in r["removed"]], [0, 2])
        self.assertEqual(r["kept"], [1, 3])
        self.assertEqual([g["gate"] for g in r["request"]["gates"]], ["x", "x"])
        self.assertEqual(r["request"]["shots"], 81)

    def test_filtros_se_combinan_con_y(self):
        r = api.circuit_remove_gates(_req(("x", [0]), ("x", [1]), ("cx", [0, 1])),
                                     gates=["x"], qubits=[1])
        self.assertEqual([m["index"] for m in r["removed"]], [1])

    def test_rechaza_sin_filtro_sin_coincidencia_y_entradas_invalidas(self):
        c = _req(("x", [0]), ("cx", [0, 1]))
        for kwargs in ({}, {"gates": ["h"]}, {"gates": ["nope"]}, {"qubits": [2]},
                       {"qubits": [True]}, {"gates": []}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                api.circuit_remove_gates(c, **kwargs)

    def test_regresion_remove_gate_sigue_igual(self):
        r = api.circuit_remove_gate(_req(("x", [0]), ("cx", [0, 1])), 0)
        self.assertEqual(r["removed"]["gate"], "x")


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class RemoveGatesMcpTests(unittest.TestCase):
    def test_uso_quitar_puertas_lote(self):
        circuit = _req(("h", [0]), ("x", [1]), ("h", [0]), ("cx", [1, 0]))
        before = _ok("circuit_simulate", {"request": circuit})
        self.assertEqual(before["counts"], {"11": 81})
        out = _ok("circuit_remove_gates", {"request": circuit, "gates": ["h"]})
        self.assertEqual(out["removed_count"], 2)
        self.assertEqual(out["kept"], [1, 3])
        after = _ok("circuit_simulate", {"request": out["request"]})
        self.assertEqual(after["counts"], {"11": 81})
        self.assertIn("circuit_remove_gates", _ok("circuit_capabilities", {})["operations"])
        _, err, _ = asyncio.run(_call("circuit_remove_gates", {"request": circuit}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
