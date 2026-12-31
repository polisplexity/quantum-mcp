"""circuit_as_pauli: decide si la unitaria es una cadena de Pauli por una fase global."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class AsPauliApiTests(unittest.TestCase):
    def test_h_z_h_es_x(self):
        out = api.circuit_as_pauli(_req(("h", [0]), ("z", [0]), ("h", [0])))
        self.assertTrue(out["is_pauli"])
        self.assertEqual(out["pauli"], "XI")
        self.assertEqual(out["coefficient"], {"real": 1.0, "imag": 0.0})

    def test_fase_global(self):
        # Y.X = -i Z: se conserva la fase exacta, no solo la cadena.
        out = api.circuit_as_pauli(_req(("x", [0]), ("y", [0])))
        self.assertEqual(out["pauli"], "ZI")
        self.assertEqual(out["coefficient"], {"real": 0.0, "imag": -1.0})
        self.assertAlmostEqual(out["phase_radians"], -1.5707963268, places=9)

    def test_dos_qubits_y_identidad(self):
        out = api.circuit_as_pauli(_req(("x", [0]), ("z", [1])))
        self.assertEqual(out["pauli"], "XZ")
        self.assertEqual(api.circuit_as_pauli(_req())["pauli"], "II")

    def test_no_pauli(self):
        for gates in ((("h", [0]),), (("cx", [0, 1]),), (("s", [0]),)):
            out = api.circuit_as_pauli(_req(*gates))
            self.assertFalse(out["is_pauli"], gates)
            self.assertIsNone(out["pauli"])
            self.assertLess(out["best_weight"], 1.0)
            self.assertNotIn("coefficient", out)

    def test_limite_de_qubits(self):
        with self.assertRaises(ValueError):
            api.circuit_as_pauli(_req(("x", [0]), qubits=5))


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class AsPauliMcpTests(unittest.TestCase):
    def test_uso_circuito_como_pauli(self):
        tool = "circuit_as_pauli"
        out = _ok(tool, {"request": _req(("h", [0]), ("z", [0]), ("h", [0]))})
        self.assertTrue(out["is_pauli"])
        self.assertEqual(out["pauli"], "XI")
        # El circuito original y la puerta x sola dan la misma lectura en el simulador.
        original = _req(("h", [0]), ("z", [0]), ("h", [0]))
        simple = _req(("x", [0]))
        self.assertEqual(_ok("circuit_simulate", {"request": original})["counts"],
                         _ok("circuit_simulate", {"request": simple})["counts"])
        self.assertFalse(_ok(tool, {"request": _req(("h", [0]))})["is_pauli"])
        self.assertIn(tool, _ok("circuit_capabilities", {})["operations"])
        _, err, _ = asyncio.run(_call(tool, {"request": {"gates": "x"}}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
