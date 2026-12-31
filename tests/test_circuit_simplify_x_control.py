"""x_control de circuit_simplify: x(c) cx(c,t) x(c) -> cx(c,t) x(t), por API y por MCP stdio."""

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


class XControlApiTests(unittest.TestCase):
    def test_reduce_tres_puertas_a_dos_y_es_equivalente(self):
        circuit = _req(2, ("x", [0]), ("cx", [0, 1]), ("x", [0]))
        out = api.circuit_simplify(circuit, x_control=True, verify=True)
        self.assertEqual([(g["gate"], g["qubits"]) for g in out["request"]["gates"]],
                         [("cx", [0, 1]), ("x", [1])])
        self.assertEqual(out["moved_gates"], 1)
        self.assertEqual(out["gate_count"], 2)
        self.assertIs(out["verified"]["equivalent"], True)

    def test_negativo_sin_la_opcion_no_cambia_nada(self):
        circuit = _req(2, ("x", [0]), ("cx", [0, 1]), ("x", [0]))
        out = api.circuit_simplify(circuit)
        self.assertEqual(out["gate_count"], 3)
        self.assertNotIn("moved", out)

    def test_negativo_x_en_el_objetivo_o_no_vecina_no_se_mueve(self):
        for gates in ((("x", [1]), ("cx", [0, 1]), ("x", [1])),   # cancela por otra regla
                      (("x", [0]), ("h", [0]), ("cx", [0, 1]), ("x", [0]))):
            out = api.circuit_simplify(_req(2, *gates), x_control=True)
            self.assertEqual(out["moved_gates"], 0)

    def test_rechaza_valor_no_booleano(self):
        with self.assertRaises(ValueError):
            api.circuit_simplify(_req(2, ("x", [0])), x_control="yes")

    def test_dos_cx_encadenados_siguen_equivalentes(self):
        circuit = _req(3, ("x", [0]), ("cx", [0, 1]), ("cx", [1, 2]), ("x", [0]))
        out = api.circuit_simplify(circuit, x_control=True, verify=True)
        self.assertIs(out["verified"]["equivalent"], True)
        self.assertEqual(out["gate_count"], 3)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class XControlMcpTests(unittest.TestCase):
    def test_recorrido_uso_x_control(self):
        circuit = _req(2, ("x", [0]), ("cx", [0, 1]), ("x", [0]))
        base = _ok("circuit_simulate", {"request": circuit})
        self.assertEqual(base["counts"], {"10": 81})
        out = _ok("circuit_simplify", {"request": circuit, "x_control": True, "verify": True})
        self.assertEqual(out["moved_gates"], 1)
        self.assertEqual(out["gate_count"], 2)
        self.assertIs(out["verified"]["equivalent"], True)
        after = _ok("circuit_simulate", {"request": out["request"]})
        self.assertEqual(after["counts"], base["counts"])
        plain = _ok("circuit_simplify", {"request": circuit})
        self.assertEqual(plain["gate_count"], 3)


if __name__ == "__main__":
    unittest.main()
