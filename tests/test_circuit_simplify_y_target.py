"""y_target de circuit_simplify: y(t) cx(c,t) y(t) -> cx(c,t) z(c), por API y por MCP stdio."""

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


class YTargetApiTests(unittest.TestCase):
    def test_reduce_tres_puertas_a_dos_y_es_equivalente(self):
        out = api.circuit_simplify(_req(2, ("y", [1]), ("cx", [0, 1]), ("y", [1])),
                                   y_target=True, verify=True)
        self.assertEqual(sorted((g["gate"], tuple(g["qubits"])) for g in out["request"]["gates"]),
                         [("cx", (0, 1)), ("z", (0,))])
        self.assertEqual(out["carried_gates"], 1)
        self.assertIs(out["verified"]["equivalent"], True)

    def test_con_puertas_alrededor_sigue_equivalente(self):
        out = api.circuit_simplify(
            _req(3, ("h", [0]), ("h", [2]), ("y", [1]), ("cx", [0, 1]), ("x", [0]),
                 ("y", [1]), ("cx", [1, 2])), y_target=True, verify=True)
        self.assertEqual(out["carried_gates"], 1)
        self.assertEqual(out["gate_count"], 6)
        self.assertIs(out["verified"]["equivalent"], True)

    def test_negativo_sin_opcion_all_rules_no_vecinas_y_no_booleano(self):
        base = _req(2, ("y", [1]), ("cx", [0, 1]), ("y", [1]))
        self.assertEqual(api.circuit_simplify(base)["gate_count"], 3)
        self.assertNotIn("carried", api.circuit_simplify(base))
        self.assertEqual(api.circuit_simplify(base, all_rules=True)["gate_count"], 3)
        sep = _req(2, ("y", [1]), ("h", [1]), ("cx", [0, 1]), ("y", [1]))
        self.assertEqual(api.circuit_simplify(sep, y_target=True)["carried_gates"], 0)
        ctl = _req(2, ("y", [0]), ("cx", [0, 1]), ("y", [0]))  # y en el control: no aplica
        self.assertEqual(api.circuit_simplify(ctl, y_target=True)["carried_gates"], 0)
        with self.assertRaises(ValueError):
            api.circuit_simplify(base, y_target="yes")


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class YTargetMcpTests(unittest.TestCase):
    def test_recorrido_uso_simplify_y_target(self):
        circuit = _req(2, ("x", [0]), ("y", [1]), ("cx", [0, 1]), ("y", [1]))
        base = _ok("circuit_simulate", {"request": circuit})
        self.assertEqual(len(base["counts"]), 1)
        out = _ok("circuit_simplify", {"request": circuit, "y_target": True, "verify": True})
        self.assertEqual(out["carried_gates"], 1)
        self.assertEqual(out["gate_count"], 3)
        self.assertIs(out["verified"]["equivalent"], True)
        after = _ok("circuit_simulate", {"request": out["request"]})
        self.assertEqual(after["counts"], base["counts"])
        plain = _ok("circuit_simplify", {"request": circuit})
        self.assertEqual(plain["gate_count"], 4)


if __name__ == "__main__":
    unittest.main()
