"""circuit_is_inverse: comprobar si un bloque deshace a otro (MCP stdio, Aer local)."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class IsInverseApiTests(unittest.TestCase):
    def test_s_y_sdg_son_inversas_y_s_s_no(self):
        s = _req(("s", [0]))
        self.assertTrue(api.circuit_is_inverse(s, _req(("sdg", [0])))["inverse"])
        r = api.circuit_is_inverse(s, _req(("s", [0])))
        self.assertFalse(r["inverse"])
        self.assertGreater(r["max_deviation"], 0.1)

    def test_bloque_de_dos_puertas_en_orden_inverso(self):
        a = _req(("h", [0]), ("cx", [0, 1]))
        self.assertTrue(api.circuit_is_inverse(a, _req(("cx", [0, 1]), ("h", [0])))["inverse"])
        self.assertFalse(api.circuit_is_inverse(a, _req(("h", [0]), ("cx", [0, 1])))["inverse"])

    def test_fase_global_y_vacio(self):
        r = api.circuit_is_inverse(_req(), _req())
        self.assertTrue(r["inverse"])
        self.assertEqual(r["gate_counts"], {"first": 0, "second": 0})

    def test_rechaza_anchos_distintos_y_entradas_invalidas(self):
        with self.assertRaises(ValueError):
            api.circuit_is_inverse(_req(("x", [0])), _req(("x", [0]), qubits=3))
        with self.assertRaises(ValueError):
            api.circuit_is_inverse(_req(("x", [0])), {"qubits": 2})

    def test_regresion_is_identity_igual(self):
        self.assertTrue(api.circuit_is_identity(_req(("x", [0]), ("x", [0])))["identity"])


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class IsInverseMcpTests(unittest.TestCase):
    def test_uso_comprobar_inversa(self):
        a = _req(("h", [0]), ("cx", [0, 1]), ("s", [1]))
        good = _req(("sdg", [1]), ("cx", [0, 1]), ("h", [0]))
        bad = _req(("s", [1]), ("cx", [0, 1]), ("h", [0]))
        self.assertTrue(_ok("circuit_is_inverse", {"first": a, "second": good})["inverse"])
        self.assertFalse(_ok("circuit_is_inverse", {"first": a, "second": bad})["inverse"])
        # Cruzado con la simulacion: a seguida de su inversa devuelve el estado inicial.
        joined = _ok("circuit_concat", {"first": a, "second": good})["request"]
        self.assertEqual(_ok("circuit_simulate", {"request": joined})["counts"], {"00": 81})
        self.assertIn("circuit_is_inverse", _ok("circuit_capabilities", {})["operations"])
        _, err, _ = asyncio.run(_call("circuit_is_inverse",
                                      {"first": a, "second": _req(("x", [0]), qubits=3)}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
