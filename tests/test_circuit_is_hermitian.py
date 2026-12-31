"""circuit_is_hermitian: decide de forma exacta si la unitaria es igual a su adjunta (fase incluida)."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class IsHermitianApiTests(unittest.TestCase):
    def test_hermitianas(self):
        for gates in ((("h", [0]),), (("cx", [0, 1]),), (("x", [0]), ("z", [1])),
                      (("swap", [0, 1]),), (("cz", [0, 1]),)):
            out = api.circuit_is_hermitian(_req(*gates))
            self.assertTrue(out["hermitian"], gates)
            self.assertEqual(out["gate_count"], len(gates))
        self.assertTrue(api.circuit_is_hermitian(_req())["hermitian"])

    def test_no_hermitianas(self):
        for gates in ((("s", [0]),), (("t", [1]),), (("h", [0]), ("x", [0])),
                      (("cx", [0, 1]), ("cx", [1, 0]))):
            out = api.circuit_is_hermitian(_req(*gates))
            self.assertFalse(out["hermitian"], gates)
            self.assertGreater(out["max_deviation"], 1e-6)

    def test_fase_global_no_se_perdona(self):
        # y z x = -i·I: autoinversa salvo fase, pero no hermitiana.
        gates = (("y", [0]), ("z", [0]), ("x", [0]))
        self.assertTrue(api.circuit_is_involution(_req(*gates))["involution"])
        self.assertFalse(api.circuit_is_hermitian(_req(*gates))["hermitian"])

    def test_limite_de_qubits(self):
        with self.assertRaises(ValueError):
            api.circuit_is_hermitian(_req(("x", [0]), qubits=5))


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class IsHermitianMcpTests(unittest.TestCase):
    def test_uso_circuito_hermitiano(self):
        herm = _req(("h", [0]), ("cx", [0, 1]), ("cx", [0, 1]), ("h", [0]))
        self.assertTrue(_ok("circuit_is_hermitian", {"request": _req(("h", [0]))})["hermitian"])
        self.assertTrue(_ok("circuit_is_hermitian", {"request": herm})["hermitian"])
        # Un circuito hermitiano repetido dos veces es la identidad (simulador: vuelve a 00).
        x0 = _req(("x", [0]), ("x", [1]), ("swap", [0, 1]))
        self.assertTrue(_ok("circuit_is_hermitian", {"request": x0})["hermitian"])
        self.assertEqual(_ok("circuit_simulate", {"request": x0})["counts"], {"11": 81})
        twice = {**x0, "gates": x0["gates"] * 2}
        self.assertEqual(_ok("circuit_simulate", {"request": twice})["counts"], {"00": 81})
        bad = _ok("circuit_is_hermitian", {"request": _req(("s", [0]), ("h", [1]))})
        self.assertFalse(bad["hermitian"])
        self.assertIn("circuit_is_hermitian",
                      _ok("circuit_capabilities", {})["operations"])
        _, err, _ = asyncio.run(_call("circuit_is_hermitian", {"request": {"gates": "x"}}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
