"""x_cz de circuit_simplify: x(t) cz(c,t) x(t) -> cz(c,t) z(c), por API y por MCP stdio."""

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


class XCzApiTests(unittest.TestCase):
    def test_reduce_tres_puertas_a_dos_y_es_equivalente(self):
        out = api.circuit_simplify(_req(2, ("x", [1]), ("cz", [0, 1]), ("x", [1])),
                                   x_cz=True, verify=True)
        self.assertEqual([(g["gate"], g["qubits"]) for g in out["request"]["gates"]],
                         [("cz", [0, 1]), ("z", [0])])
        self.assertEqual(out["crossed_gates"], 1)
        self.assertIs(out["verified"]["equivalent"], True)

    def test_cz_es_simetrico_x_en_el_primer_hilo(self):
        out = api.circuit_simplify(_req(2, ("x", [0]), ("cz", [0, 1]), ("x", [0])),
                                   x_cz=True, verify=True)
        self.assertEqual([(g["gate"], g["qubits"]) for g in out["request"]["gates"]],
                         [("cz", [0, 1]), ("z", [1])])
        self.assertIs(out["verified"]["equivalent"], True)

    def test_negativo_sin_opcion_all_rules_o_no_vecinas(self):
        base = _req(2, ("x", [1]), ("cz", [0, 1]), ("x", [1]))
        self.assertEqual(api.circuit_simplify(base)["gate_count"], 3)
        self.assertNotIn("crossed", api.circuit_simplify(base))
        self.assertEqual(api.circuit_simplify(base, all_rules=True)["gate_count"], 3)
        sep = _req(2, ("x", [1]), ("h", [1]), ("cz", [0, 1]), ("x", [1]))
        self.assertEqual(api.circuit_simplify(sep, x_cz=True)["crossed_gates"], 0)
        with self.assertRaises(ValueError):
            api.circuit_simplify(base, x_cz="yes")

    def test_negativo_con_un_solo_x_no_se_toca(self):
        out = api.circuit_simplify(_req(2, ("x", [1]), ("cz", [0, 1])), x_cz=True)
        self.assertEqual(out["crossed_gates"], 0)
        self.assertEqual(out["gate_count"], 2)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class XCzMcpTests(unittest.TestCase):
    def test_recorrido_uso_simplify_x_cz(self):
        circuit = _req(2, ("h", [0]), ("x", [1]), ("cz", [0, 1]), ("x", [1]), ("h", [0]))
        base = _ok("circuit_simulate", {"request": circuit})
        self.assertEqual(len(base["counts"]), 1)
        out = _ok("circuit_simplify", {"request": circuit, "x_cz": True, "verify": True})
        self.assertEqual(out["crossed_gates"], 1)
        self.assertEqual(out["gate_count"], 4)
        self.assertIs(out["verified"]["equivalent"], True)
        after = _ok("circuit_simulate", {"request": out["request"]})
        self.assertEqual(after["counts"], base["counts"])
        plain = _ok("circuit_simplify", {"request": circuit})
        self.assertEqual(plain["gate_count"], 5)


if __name__ == "__main__":
    unittest.main()
