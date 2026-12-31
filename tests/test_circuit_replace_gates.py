"""circuit_replace_gates: renombrar de una vez todas las puertas de un tipo (MCP stdio, Aer local)."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates):
    return {**api.circuit_example(), "qubits": 2, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class ReplaceGatesApiTests(unittest.TestCase):
    def test_reemplaza_todas_conserva_cables_orden_y_ajustes(self):
        r = api.circuit_replace_gates(_req(("x", [0]), ("h", [1]), ("x", [1])), "x", "z")
        self.assertEqual([(g["gate"], g["qubits"]) for g in r["request"]["gates"]],
                         [("z", [0]), ("h", [1]), ("z", [1])])
        self.assertEqual([m["index"] for m in r["replaced"]], [0, 2])
        self.assertEqual(r["request"]["shots"], 81)

    def test_filtro_de_qubits_limita_el_cambio(self):
        r = api.circuit_replace_gates(_req(("x", [0]), ("x", [1])), "x", "y", qubits=[1])
        self.assertEqual([g["gate"] for g in r["request"]["gates"]], ["x", "y"])

    def test_dos_qubits_cx_a_cz(self):
        r = api.circuit_replace_gates(_req(("cx", [1, 0])), "cx", "cz")
        self.assertEqual(r["request"]["gates"], [{"gate": "cz", "qubits": [1, 0]}])

    def test_rechaza_entradas_invalidas(self):
        c = _req(("x", [0]), ("cx", [0, 1]))
        for args in (("x", "x"), ("x", "cx"), ("x", "nope"), ("nope", "x"), ("h", "z"),
                     ("x", 1), (None, "z")):
            with self.subTest(args=args), self.assertRaises(ValueError):
                api.circuit_replace_gates(c, *args)
        for qubits in ([2], [True], [1]):
            with self.subTest(qubits=qubits), self.assertRaises(ValueError):
                api.circuit_replace_gates(c, "x", "z", qubits=qubits)

    def test_regresion_replace_gate_sigue_igual(self):
        r = api.circuit_replace_gate(_req(("x", [0])), 0, {"gate": "z", "qubits": [0]})
        self.assertEqual(r["replaced"]["gate"], "x")


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class ReplaceGatesMcpTests(unittest.TestCase):
    def test_uso_reemplazar_puertas_lote(self):
        circuit = _req(("x", [0]), ("x", [1]))
        self.assertEqual(_ok("circuit_simulate", {"request": circuit})["counts"], {"11": 81})
        out = _ok("circuit_replace_gates", {"request": circuit, "old": "x", "new": "z",
                                            "qubits": [0]})
        self.assertEqual(out["replaced_count"], 1)
        after = _ok("circuit_simulate", {"request": out["request"]})
        self.assertEqual(after["counts"], {"10": 81})
        self.assertIn("circuit_replace_gates", _ok("circuit_capabilities", {})["operations"])
        _, err, _ = asyncio.run(_call("circuit_replace_gates",
                                      {"request": circuit, "old": "x", "new": "cx"}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
