"""all_rules de circuit_simplify incluye x_control: x cx x -> cx x, por API y por MCP stdio."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(qubits, *gates):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


class AllRulesXControlApiTests(unittest.TestCase):
    def test_all_rules_mueve_la_x_y_conserva_la_unitaria(self):
        circuit = _req(2, ("x", [0]), ("cx", [0, 1]), ("x", [0]))
        out = api.circuit_simplify(circuit, all_rules=True, verify=True)
        self.assertEqual([(g["gate"], g["qubits"]) for g in out["request"]["gates"]],
                         [("cx", [0, 1]), ("x", [1])])
        self.assertEqual(out["moved_gates"], 1)
        self.assertIs(out["verified"]["equivalent"], True)

    def test_all_rules_converge_tras_el_movimiento(self):
        # x(0) cx(0,1) x(0) x(1) -> cx(0,1) x(1) x(1) -> cx(0,1): la x movida se cancela
        circuit = _req(2, ("x", [0]), ("cx", [0, 1]), ("x", [0]), ("x", [1]))
        out = api.circuit_simplify(circuit, all_rules=True, verify=True)
        self.assertEqual([(g["gate"], g["qubits"]) for g in out["request"]["gates"]],
                         [("cx", [0, 1])])
        self.assertIs(out["verified"]["equivalent"], True)

    def test_negativo_circuito_ya_minimo_no_cambia(self):
        circuit = _req(2, ("h", [0]), ("cx", [0, 1]))
        out = api.circuit_simplify(circuit, all_rules=True)
        self.assertEqual(out["gate_count"], 2)
        self.assertEqual(out["moved_gates"], 0)

    def test_sin_all_rules_la_x_no_se_mueve(self):
        circuit = _req(2, ("x", [0]), ("cx", [0, 1]), ("x", [0]))
        out = api.circuit_simplify(circuit, merge_phases=True)
        self.assertEqual(out["gate_count"], 3)
        self.assertNotIn("moved", out)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class AllRulesXControlMcpTests(unittest.TestCase):
    def test_recorrido_uso_simplify_all_x(self):
        circuit = _req(2, ("x", [0]), ("cx", [0, 1]), ("x", [0]))
        base = _ok("circuit_simulate", {"request": circuit})
        self.assertEqual(base["counts"], {"10": 81})
        out = _ok("circuit_simplify", {"request": circuit, "all_rules": True, "verify": True})
        self.assertEqual(out["moved_gates"], 1)
        self.assertEqual(out["gate_count"], 2)
        self.assertIs(out["verified"]["equivalent"], True)
        after = _ok("circuit_simulate", {"request": out["request"]})
        self.assertEqual(after["counts"], base["counts"])


if __name__ == "__main__":
    unittest.main()
