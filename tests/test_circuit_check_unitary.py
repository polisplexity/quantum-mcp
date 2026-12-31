"""circuit_check_unitary: contrasta un circuito con una matriz unitaria objetivo."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

S = 0.7071067811865476
H = [[[S, 0], [S, 0]], [[S, 0], [-S, 0]]]
NEG_H = [[[-v for v in e] for e in row] for row in H]


def _req(*gates, qubits=1):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class CheckUnitaryApiTests(unittest.TestCase):
    def test_hadamard_coincide(self):
        out = api.circuit_check_unitary(_req(("h", [0])), H)
        self.assertTrue(out["matches"])
        self.assertTrue(out["matches_up_to_phase"])
        self.assertTrue(out["target_is_unitary"])

    def test_fase_global_solo_hasta_fase(self):
        out = api.circuit_check_unitary(_req(("h", [0])), NEG_H)
        self.assertFalse(out["matches"])
        self.assertTrue(out["matches_up_to_phase"])
        self.assertAlmostEqual(abs(out["global_phase_radians"]), 3.141592653590, places=9)

    def test_matriz_distinta_no_coincide(self):
        x = [[[0, 0], [1, 0]], [[1, 0], [0, 0]]]
        out = api.circuit_check_unitary(_req(("h", [0])), x)
        self.assertFalse(out["matches"])
        self.assertFalse(out["matches_up_to_phase"])
        self.assertEqual(len(out["worst_entry"]), 2)

    def test_objetivo_no_unitario_se_avisa(self):
        out = api.circuit_check_unitary(_req(("h", [0])), [[[1, 0], [1, 0]], [[1, 0], [1, 0]]])
        self.assertFalse(out["target_is_unitary"])
        self.assertFalse(out["matches"])

    def test_dos_qubits_cx(self):
        cx = [[[1, 0], [0, 0], [0, 0], [0, 0]], [[0, 0], [0, 0], [0, 0], [1, 0]],
              [[0, 0], [0, 0], [1, 0], [0, 0]], [[0, 0], [1, 0], [0, 0], [0, 0]]]
        out = api.circuit_check_unitary(_req(("cx", [0, 1]), qubits=2), cx)
        self.assertTrue(out["matches"], out)
        swapped = api.circuit_check_unitary(_req(("cx", [1, 0]), qubits=2), cx)
        self.assertFalse(swapped["matches_up_to_phase"])

    def test_entradas_invalidas(self):
        req = _req(("h", [0]))
        for bad in ([[[1, 0]]], [[[1, 0], [0, 0]], [[0, 0]]], [[[True, 0], [0, 0]], [[0, 0], [1, 0]]],
                    [[[1], [0, 0]], [[0, 0], [1, 0]]], "H",
                    [[[float("nan"), 0], [0, 0]], [[0, 0], [1, 0]]]):
            with self.assertRaises(ValueError):
                api.circuit_check_unitary(req, bad)
        with self.assertRaises(ValueError):
            api.circuit_check_unitary(req, H, tolerance=0.0)
        with self.assertRaises(ValueError):
            api.circuit_check_unitary(req, H, tolerance=0.5)

    def test_anunciada(self):
        self.assertIn("circuit_check_unitary", json.dumps(api.circuit_capabilities()))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CheckUnitaryMcpTests(unittest.TestCase):
    def test_uso_verificar_matriz_objetivo(self):
        tools, err, text = asyncio.run(_call("circuit_check_unitary", {
            "request": _req(("h", [0])), "matrix": NEG_H}))
        self.assertFalse(err, text)
        self.assertIn("circuit_check_unitary", tools)
        out = json.loads(text)
        self.assertFalse(out["matches"])
        self.assertTrue(out["matches_up_to_phase"])
        _, err, text = asyncio.run(_call("circuit_check_unitary", {
            "request": _req(("h", [0])), "matrix": [[[1, 0]]]}))
        self.assertTrue(err)
