"""circuit_is_involution: decide de forma exacta si un circuito es su propia inversa."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class IsInvolutionApiTests(unittest.TestCase):
    def test_autoinversas(self):
        for gates in ((("cx", [0, 1]),), (("h", [0]),), (("x", [0]), ("z", [1])),
                      (("swap", [0, 1]),), (("x", [0]), ("x", [1]), ("swap", [0, 1]))):
            out = api.circuit_is_involution(_req(*gates))
            self.assertTrue(out["involution"], gates)
            self.assertEqual(out["gates"], len(gates))

    def test_no_autoinversas(self):
        for gates in ((("s", [0]),), (("h", [0]), ("x", [0])), (("t", [1]),)):
            self.assertFalse(api.circuit_is_involution(_req(*gates))["involution"], gates)

    def test_fase_global_y_circuito_vacio(self):
        out = api.circuit_is_involution(_req(("y", [0]), ("z", [0]), ("x", [0])))  # XZY = -i... I
        self.assertTrue(out["involution"])  # el circuito es -i·I: dos pasadas dan -I
        self.assertTrue(api.circuit_is_involution(_req())["involution"])

    def test_limite_de_puertas_y_regresion(self):
        big = _req(*([("x", [0])] * 100))
        with self.assertRaises(ValueError):
            api.circuit_is_involution(big)
        self.assertTrue(api.circuit_is_inverse(_req(("h", [0])), _req(("h", [0])))["inverse"])


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class IsInvolutionMcpTests(unittest.TestCase):
    def test_uso_circuito_autoinverso(self):
        self_inv = _req(("x", [0]), ("x", [1]), ("swap", [0, 1]))
        self.assertEqual(_ok("circuit_simulate", {"request": self_inv})["counts"], {"11": 81})
        ok = _ok("circuit_is_involution", {"request": self_inv})
        self.assertTrue(ok["involution"])
        # Dos pasadas por el simulador: el resultado vuelve al estado inicial.
        twice = {**self_inv, "gates": self_inv["gates"] * 2}
        self.assertEqual(_ok("circuit_simulate", {"request": twice})["counts"], {"00": 81})
        bad = _ok("circuit_is_involution", {"request": _req(("s", [0]), ("h", [1]))})
        self.assertFalse(bad["involution"])
        self.assertIn("circuit_is_involution",
                      _ok("circuit_capabilities", {})["operations"])
        _, err, _ = asyncio.run(_call("circuit_is_involution", {"request": {"gates": "x"}}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
