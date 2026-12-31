"""circuit_bloch_vector: vector de Bloch exacto de un qubit (estado reducido)."""

import asyncio
import json
import unittest
from math import sqrt

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class BlochApiTests(unittest.TestCase):
    def test_ejes_conocidos(self):
        cases = [((), (0, 0, 1)), ((("x", [0]),), (0, 0, -1)), ((("h", [0]),), (1, 0, 0)),
                 ((("h", [0]), ("s", [0])), (0, 1, 0))]
        for gates, (x, y, z) in cases:
            out = api.circuit_bloch_vector(_req(*gates), 0)["bloch"]
            self.assertEqual((out["x"], out["y"], out["z"]), (x, y, z), gates)

    def test_orden_de_qubits_y_producto(self):
        out = api.circuit_bloch_vector(_req(("x", [1])), 1)
        self.assertEqual(out["bloch"]["z"], -1.0)
        self.assertEqual(api.circuit_bloch_vector(_req(("x", [1])), 0)["bloch"]["z"], 1.0)
        self.assertTrue(out["pure_on_its_own"])

    def test_bell_es_maximamente_mezclado(self):
        bell = _req(("h", [0]), ("cx", [0, 1]))
        for q in (0, 1):
            out = api.circuit_bloch_vector(bell, q)
            self.assertEqual(out["length"], 0.0)
            self.assertEqual(out["purity"], 0.5)
            self.assertFalse(out["pure_on_its_own"])

    def test_fase_t_en_el_ecuador(self):
        # h y luego t: el vector gira 45 grados en el plano XY, longitud 1
        out = api.circuit_bloch_vector(_req(("h", [0]), ("t", [0])), 0)
        self.assertAlmostEqual(out["bloch"]["x"], sqrt(0.5), places=6)
        self.assertAlmostEqual(out["bloch"]["y"], sqrt(0.5), places=6)
        self.assertEqual(out["bloch"]["z"], 0.0)
        self.assertEqual(out["length"], 1.0)

    def test_entradas_invalidas(self):
        req = _req(("h", [0]))
        for bad in (-1, 2, True, "0", 0.0):
            with self.assertRaises(ValueError, msg=repr(bad)):
                api.circuit_bloch_vector(req, bad)

    def test_anunciada(self):
        self.assertIn("circuit_bloch_vector", json.dumps(api.circuit_capabilities()))


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class BlochMcpTests(unittest.TestCase):
    def test_uso_vector_bloch(self):
        tool = "circuit_bloch_vector"
        out = _ok(tool, {"request": _req(("h", [0]), ("s", [0])), "qubit": 0})
        self.assertEqual(out["bloch"], {"x": 0.0, "y": 1.0, "z": 0.0})
        self.assertTrue(out["pure_on_its_own"])
        bell = _ok(tool, {"request": _req(("h", [0]), ("cx", [0, 1])), "qubit": 1})
        self.assertEqual(bell["length"], 0.0)
        self.assertFalse(bell["pure_on_its_own"])
        # Control: la longitud coincide con la entropia de entrelazamiento (0 vs 1 bit).
        ent = _ok("circuit_entanglement_entropy",
                  {"request": _req(("h", [0]), ("cx", [0, 1])), "qubits": [1]})
        self.assertAlmostEqual(ent["entropy_bits"], 1.0, places=6)
        # Entrada invalida rechazada por el servidor.
        _, err, _ = asyncio.run(_call(tool, {"request": _req(("h", [0])), "qubit": 5}))
        self.assertTrue(err)
