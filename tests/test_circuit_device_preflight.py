"""circuit_device_preflight: informe de aptitud para un dispositivo antes de compilar."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

BASIS = ["h", "cx"]
DIRECTED = [[0, 1], [1, 2]]


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class PreflightApiTests(unittest.TestCase):
    def test_circuito_listo(self):
        out = api.circuit_device_preflight(_req(("h", [0]), ("cx", [0, 1])), BASIS, DIRECTED)
        self.assertTrue(out["ready"])
        self.assertEqual(out["issues"], [])
        self.assertIsNone(out["next_step"])

    def test_lista_todos_los_problemas_sin_parar(self):
        req = _req(("x", [0]), ("cx", [1, 0]), ("cx", [0, 2]), ("h", [1]), ("cx", [1, 2]))
        out = api.circuit_device_preflight(req, BASIS, DIRECTED, max_two_qubit=2)
        self.assertFalse(out["ready"])
        self.assertEqual(out["counts"], {"basis": 1, "connectivity": 2, "limits": 1})
        self.assertEqual([i["index"] for i in out["issues"] if i["kind"] == "connectivity"], [1, 2])
        self.assertEqual(out["next_step"], "circuit_compile_for_device")

    def test_solo_limites_no_recomienda_compilar(self):
        req = _req(("h", [0]), ("cx", [0, 1]), ("cx", [1, 2]))
        out = api.circuit_device_preflight(req, BASIS, DIRECTED, max_depth=2)
        self.assertEqual(out["counts"], {"basis": 0, "connectivity": 0, "limits": 1})
        self.assertIsNone(out["next_step"])

    def test_entradas_invalidas(self):
        req = _req(("h", [0]))
        for kwargs in ({"basis": [], "directed_map": DIRECTED},
                       {"basis": ["nope"], "directed_map": DIRECTED},
                       {"basis": BASIS, "directed_map": []},
                       {"basis": BASIS, "directed_map": [[0, 7]]},
                       {"basis": BASIS, "directed_map": DIRECTED, "max_depth": -1},
                       {"basis": BASIS, "directed_map": DIRECTED, "max_depth": True}):
            with self.assertRaises(ValueError, msg=kwargs):
                api.circuit_device_preflight(req, **kwargs)


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class PreflightMcpTests(unittest.TestCase):
    def test_uso_preflight_dispositivo(self):
        tool = "circuit_device_preflight"
        req = _req(("x", [0]), ("cx", [1, 0]), ("cx", [0, 2]))
        args = {"request": req, "basis": BASIS, "directed_map": DIRECTED}
        out = _ok(tool, args)
        self.assertFalse(out["ready"])
        self.assertEqual(out["counts"]["basis"], 1)
        self.assertEqual(out["counts"]["connectivity"], 2)
        self.assertEqual(out["next_step"], "circuit_compile_for_device")
        # Tras compilar con la herramienta indicada, el informe queda en verde.
        compiled = _ok("circuit_compile_for_device",
                       {"request": {**req, "gates": [g for g in req["gates"] if g["gate"] != "x"]},
                        "directed_map": DIRECTED, "basis": BASIS})["request"]
        again = _ok(tool, {"request": compiled, "basis": BASIS, "directed_map": DIRECTED})
        self.assertTrue(again["ready"], again)
        self.assertIn(tool, _ok("circuit_capabilities", {})["operations"])
        _, err, _ = asyncio.run(_call(tool, {"request": req, "basis": [], "directed_map": DIRECTED}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
