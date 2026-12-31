"""circuit_controlled: version controlada por un qubit nuevo. Local, sin hardware."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 64, "seed": 7,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class ControlledMcpTests(unittest.TestCase):
    def test_mcp_uso_circuito_controlado(self):
        out = _ok("circuit_controlled", {"request": _req(("x", [0]), ("cx", [0, 1])),
                                          "verify": True})
        self.assertEqual(out["control"], 2)
        self.assertEqual([(g["gate"], g["qubits"]) for g in out["request"]["gates"]],
                         [("cx", [2, 0]), ("ccx", [2, 0, 1])])
        self.assertEqual(out["request"]["qubits"], 3)
        self.assertIs(out["verified"]["controlled_version"], True)

    def test_mcp_rechaza_puerta_sin_forma_controlada(self):
        _, err, text = asyncio.run(_call("circuit_controlled",
                                         {"request": _req(("h", [0]))}))
        self.assertTrue(err)
        self.assertIn("'h'", text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class ControlledPhaseMcpTests(unittest.TestCase):
    def test_mcp_controlado_de_s_y_sdg_uso_controlado_fase(self):
        out = _ok("circuit_controlled", {"request": _req(("s", [0]), ("sdg", [1])),
                                          "verify": True})
        names = [g["gate"] for g in out["request"]["gates"]]
        self.assertEqual(names, ["t", "cx", "tdg", "cx", "t", "tdg", "cx", "t", "cx", "tdg"])
        self.assertIs(out["verified"]["controlled_version"], True)

    def test_mcp_sigue_rechazando_t(self):
        _, err, text = asyncio.run(_call("circuit_controlled", {"request": _req(("t", [0]))}))
        self.assertTrue(err)
        self.assertIn("'t'", text)


class ControlledPhaseUnitTests(unittest.TestCase):
    def test_oraculo_exacto_s_sdg_y_control_incorrecto_falla(self):
        for gate in ("s", "sdg"):
            with self.subTest(gate=gate):
                out = api.circuit_controlled(_req((gate, [1])), verify=True)
                self.assertIs(out["verified"]["controlled_version"], True)
        # s controlada no es sdg controlada: el oraculo debe distinguirlas (fase +-pi/2)
        s_ctrl = api.circuit_controlled(_req(("s", [0])))["request"]
        base_sdg = _req(("sdg", [0]), qubits=3)
        self.assertFalse(api.circuit_is_controlled_version(s_ctrl, base_sdg, 2)["is_controlled_version"])


class ControlledUnitTests(unittest.TestCase):
    def test_anunciada(self):
        self.assertIn("circuit_controlled", api.circuit_capabilities()["operations"])

    def test_oraculo_exacto_de_cada_puerta_soportada(self):
        cases = [("x", [0]), ("y", [1]), ("z", [0]), ("cx", [0, 1]), ("cz", [1, 0]),
                 ("swap", [0, 1])]
        for gate, wires in cases:
            with self.subTest(gate=gate):
                out = api.circuit_controlled(_req((gate, wires)), verify=True)
                self.assertIs(out["verified"]["controlled_version"], True)

    def test_oraculo_independiente_rompe_si_se_cambia_un_control(self):
        out = api.circuit_controlled(_req(("cx", [0, 1])))
        wrong = {**out["request"], "gates": [{"gate": "ccx", "qubits": [2, 1, 0]}]}
        base = {**_req(("cx", [0, 1]), qubits=3)}
        self.assertFalse(api.circuit_is_controlled_version(wrong, base, 2)["is_controlled_version"])

    def test_circuito_mixto_y_limites(self):
        out = api.circuit_controlled(_req(("x", [0]), ("cz", [0, 1]), ("y", [1]), ("swap", [0, 1])),
                                     verify=True)
        self.assertIs(out["verified"]["controlled_version"], True)
        self.assertEqual(out["gate_count"], 1 + 3 + 3 + 3)
        with self.assertRaises(ValueError):
            api.circuit_controlled(_req(("x", [0]), qubits=8))
        with self.assertRaises(ValueError):
            api.circuit_controlled(_req(("ccx", [0, 1, 2]), qubits=3))
        with self.assertRaises(ValueError):
            api.circuit_controlled(_req(("x", [0])), verify="si")
        wide = api.circuit_controlled(_req(("x", [0]), qubits=7), verify=True)
        self.assertIsNone(wide["verified"]["controlled_version"])


if __name__ == "__main__":
    unittest.main()
